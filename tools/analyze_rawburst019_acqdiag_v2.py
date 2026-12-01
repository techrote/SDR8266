#!/usr/bin/env python3
"""Analyze the completed matched Board A/C RAW32 v2 acquisition screen."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from preregister_rawburst019_acqdiag_v2 import expected_schedule  # noqa: E402
from rawburst019_acqdiag_v2_common import (  # noqa: E402
    ANALYSIS_SCHEMA, INSTALL_SCHEMA, RESTORE_SCHEMA, RUN_SCHEMA, all_off,
    read_json, run_file, sha256,
)
from sdr8266.rawburst019_acqdiag_v2 import analyze_pair_rows, capture_metrics  # noqa: E402
from sdr8266.rawburst_replay import read_raw32  # noqa: E402


def _source_state_passes(checked: dict[str, Any], *, active: bool) -> bool:
    if active:
        source = checked.get("source_control", {})
        start = source.get("start", {})
        gate = source.get("capture_gate_check", {})
        admission = source.get("capture_gate_go_admission", {})
        finish = source.get("finish", {})
        estimate = admission.get("estimated_remaining_after_go_line_us")
        required = admission.get("required_remaining_after_go_line_us")
        return (
            gate.get("pulse_duration_ms") == 30 and
            gate.get("tx_active_readback") is True and
            gate.get("tone_gate_register_readback") is True and
            "pulse_ms=30" in start.get("start_ack", "") and
            "channel=1" in start.get("start_ack", "") and
            "center_mhz=2412" in start.get("start_ack", "") and
            "ask=63" in start.get("start_ack", "") and
            "apwr_code=32" in start.get("start_ack", "") and
            start.get("source_pll_offset_units_requested") == 0 and
            admission.get("result") == "PASS" and
            isinstance(estimate, int) and not isinstance(estimate, bool) and
            isinstance(required, int) and not isinstance(required, bool) and
            required == 10_000 and estimate >= required and
            finish.get("shutdown_checks_passed") is True and
            "TX_STOPPED" in finish.get("stop_ack", "") and
            finish.get("final_firmware", {}).get("radio") == "off"
        )
    off = checked.get("source_off_status", {})
    return (
        checked.get("source_state_gate", {}).get("result") == "PASS" and
        off.get("radio_off_verified") is True and
        off.get("before_receiver_init", {}).get("radio") == "off" and
        off.get("after_receiver_prepare", {}).get("radio") == "off" and
        off.get("after_capture", {}).get("radio_off_verified") is True
    )


def analyze(preregistration: Path, installation_checkpoint: Path,
            run_order_path: Path, restoration: Path, output: Path) -> dict[str, Any]:
    preregistration, installation_checkpoint = preregistration.resolve(), installation_checkpoint.resolve()
    run_order_path, restoration, output = run_order_path.resolve(), restoration.resolve(), output.resolve()
    plan = read_json(preregistration)
    install = read_json(installation_checkpoint)
    run = read_json(run_order_path)
    restored = read_json(restoration)
    plan_hash = sha256(preregistration)
    install_hash = sha256(installation_checkpoint)
    schedule = expected_schedule()
    ports = plan["device_scope"]["selected_ports"]
    identities = plan["usb_identity_sha256_by_alias"]

    if (install.get("schema") != INSTALL_SCHEMA or install.get("result") != "PASS" or
            install.get("preregistration_sha256") != plan_hash or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("target_image_sha256") != plan["artifacts"]["rawburst019_target"]["image_sha256"] or
            install.get("restore_image_sha256_by_alias") != {
                alias: plan["artifacts"][f"restore_{alias}"]["image_sha256"]
                for alias in ("A", "C")} or
            install.get("installed_profiles_verified") is not True or
            install.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation receipt does not pass the bound v2 plan/off gate")
    if (run.get("schema") != RUN_SCHEMA or run.get("result") != "PASS" or
            run.get("preregistration_sha256") != plan_hash or
            run.get("installation_checkpoint_sha256") != install_hash or
            run.get("expected_schedule") != schedule or
            run.get("completed_sequence_count") != 8 or len(run.get("captures", [])) != 8 or
            run.get("active_event_count") != 4 or
            run.get("protocol_safety_probes", {}).get("wrong_nonce_and_expired_lease", {}).get("result") != "PASS" or
            run.get("protocol_safety_probes", {}).get("duplicate_consumed_token", {}).get("result") != "PASS" or
            run.get("ports") != ports or
            run.get("usb_identity_sha256_by_alias") != identities or
            run.get("all_devices_radio_off_verified") is not True):
        raise ValueError("run order is partial or differs from frozen plan, install or identities")
    if (restored.get("schema") != RESTORE_SCHEMA or
            restored.get("result") != "PASS" or
            restored.get("preregistration_sha256") != plan_hash or
            restored.get("installation_checkpoint_sha256") != install_hash or
            restored.get("run_order_sha256") != sha256(run_order_path) or
            restored.get("ports") != ports or
            restored.get("usb_identity_sha256_by_alias") != identities or
            restored.get("restored_profile_verified_by_alias") != {"A": True, "C": True} or
            restored.get("restored_profile_verified") is not True or
            restored.get("all_devices_radio_off_verified") is not True):
        raise ValueError("restoration receipt does not prove exact A/C restoration and all-board off")
    restore_steps = {row.get("board_alias"): row for row in restored.get("steps", [])}
    if set(restore_steps) != {"A", "C"}:
        raise ValueError("restoration receipt must contain exact A/C image readbacks")
    for alias in ("A", "C"):
        artifact = plan["artifacts"][f"restore_{alias}"]
        step = restore_steps[alias]
        flash = step.get("flash", {})
        if (step.get("result") != "PASS" or
                step.get("image_sha256") != artifact["image_sha256"] or
                flash.get("image_sha256") != artifact["image_sha256"] or
                flash.get("readback_sha256") != artifact["image_sha256"] or
                flash.get("readback_bytes") != artifact["image_bytes"] or
                flash.get("readback_sha256_check") != "PASS"):
            raise ValueError(f"Board {alias} restoration readback differs from its exact image")

    run_dir = run_order_path.parent.resolve()
    capture_rows: list[dict[str, Any]] = []
    for sequence, (expected, row) in enumerate(zip(schedule, run["captures"]), start=1):
        if not isinstance(row, dict) or any(row.get(key) != value for key, value in expected.items()):
            raise ValueError(f"capture row {sequence} differs from the frozen schedule")
        alias, active = expected["receiver_alias"], expected["source_mode"] == "bounded-active"
        if (row.get("receiver_port") != ports[alias] or
                row.get("receiver_usb_identity_sha256") != identities[alias] or
                row.get("source_alias") != "B" or
                row.get("source_port") != ports["B"] or
                row.get("source_usb_identity_sha256") != identities["B"]):
            raise ValueError(f"capture row {sequence} device identity differs from frozen plan")
        payload_path = run_file(row.get("payload_file", ""), run_dir=run_dir,
                                label=f"capture {sequence} payload")
        sidecar_path = run_file(row.get("capture_receipt_file", ""), run_dir=run_dir,
                                label=f"capture {sequence} sidecar")
        if (sha256(payload_path) != row.get("payload_sha256") or
                sha256(sidecar_path) != row.get("capture_receipt_sha256")):
            raise ValueError(f"capture row {sequence} payload or sidecar SHA mismatch")
        sidecar = read_json(sidecar_path)
        if (sidecar.get("payload_file") != payload_path.name or
                sidecar.get("receipt_file") != sidecar_path.name or
                row.get("capture_result") != sidecar or
                sidecar.get("capture_port_usb_identity_sha256") != identities[alias] or
                sidecar.get("source_port_usb_identity_sha256") != identities["B"]):
            raise ValueError(f"capture row {sequence} normalized sidecar path/identity mismatch")
        result = row.get("capture_result", {})
        if (result.get("result") != "PASS" or
                result.get("payload_file") != payload_path.name or
                result.get("receipt_file") != sidecar_path.name):
            raise ValueError(f"capture row {sequence} execution result is not bound to its files")
        iq, replay = read_raw32(payload_path)
        checked = replay["source_capture_receipt"]
        if (checked.get("result") != "PASS" or
                checked.get("source_off_control") is not (not active) or
                checked.get("capture_port_usb_identity_sha256") != identities[alias] or
                checked.get("source_port_usb_identity_sha256") != identities["B"] or
                checked.get("sample_count") != expected["sample_count"] or
                checked.get("channel") != expected["channel"] or
                checked.get("receiver_pll_offset_units_requested") != 0 or
                checked.get("source_pll_offset_units_requested") != 0 or
                checked.get("receiver_preparation", {}).get("prefill") != "5AA" or
                not _source_state_passes(checked, active=active)):
            raise ValueError(f"capture row {sequence} failed strict replay or source-state validation")
        metrics = capture_metrics(iq)
        capture_rows.append({
            "sequence": sequence,
            "pair_id": expected["pair_id"],
            "receiver_alias": alias,
            "source_mode": expected["source_mode"],
            "metrics": metrics,
        })

    content = analyze_pair_rows(capture_rows)
    content["gates"].update({
        "acquisition_integrity": "PASS",
        "source_state_validation": "PASS",
    })
    content.update({
        "analysis_result": "PASS",
        "schema": ANALYSIS_SCHEMA,
        "preregistration_sha256": plan_hash,
        "installation_checkpoint_sha256": install_hash,
        "run_order_sha256": sha256(run_order_path),
        "restoration_sha256": sha256(restoration),
        "capture_count": len(capture_rows),
        "captures": capture_rows,
    })
    if output != (ROOT / plan["outputs"]["analysis"]).resolve():
        raise ValueError("analysis output path differs from the frozen v2 output map")
    if output.exists():
        raise FileExistsError("refusing to overwrite the v2 analysis receipt")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(content, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--restoration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = analyze(args.preregistration, args.installation_checkpoint,
                         args.run_order, args.restoration, args.output)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "analysis_result": result["analysis_result"],
        "scientific_disposition": result["scientific_disposition"],
        "receiver_results": {key: value["result"]
                             for key, value in result["receiver_results"].items()},
        "analysis": str(args.output.resolve()),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
