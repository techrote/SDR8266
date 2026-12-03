#!/usr/bin/env python3
"""Execute the frozen eight-capture RAW32 0.1.9 Board A/C screen once."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from preregister_rawburst019_acqdiag_v2 import expected_schedule  # noqa: E402
from rawburst019_acqdiag_v2_common import (  # noqa: E402
    RUN_SCHEMA, all_off, read_json, receiver_status, safe_all_off,
    sha256, source_status, validate_plan, write_checkpoint,
)
from sdr8266.rawburst019 import (  # noqa: E402
    capture_raw32_019_port, probe_rawburst019_duplicate_go,
    probe_rawburst019_rejections,
)
from sdr8266.rawburst_replay import read_raw32  # noqa: E402

SAMPLE_COUNT = 2048
PREFILL = 0x5AA
REQUIRED_GO_MARGIN_US = 10_000


def _write_capture_sidecar(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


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
            "mode=rawburst-window" in start.get("start_ack", "") and
            "pulse_ms=30" in start.get("start_ack", "") and
            "sdk_timer_gate_deadline_ms=100" in start.get("start_ack", "") and
            "channel=1" in start.get("start_ack", "") and
            "center_mhz=2412" in start.get("start_ack", "") and
            "tone_k=0" in start.get("start_ack", "") and
            "ask=63" in start.get("start_ack", "") and
            "apwr_code=32" in start.get("start_ack", "") and
            "measured_rf_power=false" in start.get("start_ack", "") and
            start.get("source_pll_offset_units_requested") == 0 and
            admission.get("result") == "PASS" and
            isinstance(estimate, int) and not isinstance(estimate, bool) and
            isinstance(required, int) and not isinstance(required, bool) and
            required == REQUIRED_GO_MARGIN_US and estimate >= required and
            finish.get("shutdown_checks_passed") is True and
            finish.get("pll_offset_center_restore_verified") is True and
            "TX_STOPPED" in finish.get("stop_ack", "") and
            "reason=rawburst-window-complete" in finish.get("stop_ack", "") and
            "tx_mode=rawburst-window" in finish.get("stop_ack", "") and
            finish.get("final_firmware", {}).get("radio") == "off" and
            finish.get("final_firmware", {}).get("shutdown_checks_passed") is True
        )
    off = checked.get("source_off_status", {})
    return (
        checked.get("source_state_gate", {}).get("result") == "PASS" and
        off.get("radio_off_verified") is True and
        off.get("before_receiver_init", {}).get("radio") == "off" and
        off.get("after_receiver_prepare", {}).get("radio") == "off" and
        off.get("after_capture", {}).get("radio_off_verified") is True
    )


def _validate_capture(checked: dict[str, Any], row: dict[str, Any], *,
                      receiver_identity: str, source_identity: str,
                      payload_hash: str) -> None:
    active = row["source_mode"] == "bounded-active"
    if (checked.get("result") != "PASS" or
            checked.get("payload_sha256") != payload_hash or
            checked.get("capture_port_usb_identity_sha256") != receiver_identity or
            checked.get("source_port_usb_identity_sha256") != source_identity or
            checked.get("sample_count") != SAMPLE_COUNT or
            checked.get("channel") != 1 or
            checked.get("device", {}).get("version") != "0.1.9" or
            checked.get("receiver_preparation", {}).get("prefill") != "5AA" or
            checked.get("receiver_pll_offset_units_requested") != 0 or
            checked.get("source_pll_offset_units_requested") != 0 or
            checked.get("source_off_control") is not (not active)):
        raise ValueError(f"sequence {row['sequence']} receipt/profile differs from frozen row")
    if not _source_state_passes(checked, active=active):
        raise ValueError(f"sequence {row['sequence']} source gate/admission/stop or off-state failed")


def run(preregistration: Path, installation_checkpoint: Path,
        output_dir: Path) -> dict[str, Any]:
    preregistration, installation_checkpoint, output_dir = (
        preregistration.resolve(), installation_checkpoint.resolve(), output_dir.resolve())
    plan = read_json(preregistration)
    ports, identities = validate_plan(preregistration, plan, live=True)
    expected_run = (ROOT / plan["outputs"]["run_order"]).resolve()
    if output_dir != expected_run.parent:
        raise ValueError("output directory must be the preregistered unique v2 run path")
    expected_install = (ROOT / plan["outputs"]["installation_checkpoint"]).resolve()
    if installation_checkpoint != expected_install:
        raise ValueError("installation checkpoint path differs from the frozen output map")
    install = read_json(installation_checkpoint)
    target = plan["artifacts"]["rawburst019_target"]
    restore_hashes = {alias: plan["artifacts"][f"restore_{alias}"]["image_sha256"]
                      for alias in ("A", "C")}
    if (install.get("schema") != "sdr8266-rawburst019-acqdiag-v2-installation/1" or
            install.get("result") != "PASS" or
            install.get("preregistration_sha256") != sha256(preregistration) or
            install.get("target_image_sha256") != target["image_sha256"] or
            install.get("restore_image_sha256_by_alias") != restore_hashes or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            [row.get("board_alias") for row in install.get("steps", [])] != ["A", "C"] or
            install.get("installed_profiles_verified") is not True or
            install.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation checkpoint does not prove the exact image and safe-off profiles")

    schedule = plan["schedule"]
    if schedule != expected_schedule():
        raise ValueError("schedule differs from the fixed v2 A/C sequence")
    if output_dir.exists():
        raise FileExistsError("refusing to rerun a v2 physical batch into an existing output directory")
    output_dir.mkdir(parents=True)
    run_path = output_dir / "run-order.json"
    receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "mission": plan["mission"],
        "result": "RUNNING",
        "scientific_disposition": "NOT-ANALYZED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PREFLIGHT",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": sha256(preregistration),
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": sha256(installation_checkpoint),
        "target_image_sha256": target["image_sha256"],
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "expected_schedule": schedule,
        "captures": [],
        "completed_sequence_count": 0,
        "protocol_safety_probes": {},
        "failure": None,
        "interpretation_boundary": plan["interpretation_boundary"],
    }
    write_checkpoint(run_path, receipt)
    failure: dict[str, Any] | None = None
    active_event_attempts = 0
    active_event_acknowledged = 0
    try:
        initial_receivers = {}
        for alias in ("A", "C"):
            initial_receivers[alias] = receiver_status(
                alias, ports[alias], identities[alias], version="0.1.9", baud=115200)
        tx_before = source_status(ports["B"], identities["B"], action="status")
        if (tx_before.get("result") != "PASS" or
                tx_before.get("radio_off_verified") is not True):
            raise RuntimeError("Board B was not positively verified stopped/radio-off before run")
        receipt["initial_status"] = {
            "A": initial_receivers["A"], "B": tx_before, "C": initial_receivers["C"]}
        write_checkpoint(run_path, receipt)

        first_receiver = schedule[0]["receiver_alias"]
        probe = probe_rawburst019_rejections(
            ports[first_receiver], expected_usb_identity_sha256=identities[first_receiver],
            prefill=PREFILL, lease_overrun_ms=100)
        if probe.get("result") != "PASS" or probe.get("valid_go_sent") is not False:
            raise RuntimeError("wrong-nonce/expired-lease probes failed or sent valid GO")
        receipt["protocol_safety_probes"]["wrong_nonce_and_expired_lease"] = probe
        write_checkpoint(run_path, receipt)

        for row in schedule:
            alias = row["receiver_alias"]
            sequence = row["sequence"]
            active = row["source_mode"] == "bounded-active"
            if active:
                active_event_attempts += 1
                if active_event_attempts > 4:
                    raise RuntimeError("frozen plan exceeds four bounded TX events")
            receiver_before = receiver_status(
                alias, ports[alias], identities[alias], version="0.1.9", baud=115200)
            source_before = source_status(ports["B"], identities["B"], action="status")
            if source_before.get("radio_off_verified") is not True:
                raise RuntimeError("Board B was not radio-off immediately before capture")

            payload = output_dir / f"capture-{sequence:02d}-{alias}-{row['source_mode']}.raw32"
            sidecar = Path(f"{payload}.capture.json")
            capture_result = capture_raw32_019_port(
                ports[alias], payload, prefill=PREFILL, channel=1,
                sample_count=SAMPLE_COUNT, sample_rate_hz=40_000_000,
                source_label=(
                    "Board B TX 0.1.18 bounded 30 ms RAWBURST_WINDOW"
                    if active else
                    "Board B independently status-verified radio-off; ambient RF uncharacterized"),
                baud=115200, timeout_s=10.0,
                receiver_usb_identity_sha256=identities[alias],
                source_port=ports["B"], source_usb_identity_sha256=identities["B"],
                source_pll_offset_units=0, receiver_pll_offset_units=0,
                source_active=active)
            if capture_result.get("result") != "PASS" or not sidecar.is_file():
                raise RuntimeError(f"sequence {sequence} capture or sidecar did not PASS")

            sidecar_data = read_json(sidecar)
            sidecar_data["payload_file"] = payload.name
            sidecar_data["receipt_file"] = sidecar.name
            _write_capture_sidecar(sidecar, sidecar_data)
            _iq, replay = read_raw32(payload)
            checked = replay["source_capture_receipt"]
            payload_hash = sha256(payload)
            _validate_capture(
                checked, row, receiver_identity=identities[alias],
                source_identity=identities["B"], payload_hash=payload_hash)

            receiver_after = receiver_status(
                alias, ports[alias], identities[alias], version="0.1.9", baud=115200)
            source_after = source_status(ports["B"], identities["B"], action="status")
            if (receiver_after.get("radio_off_verified") is not True or
                    source_after.get("radio_off_verified") is not True):
                raise RuntimeError(f"sequence {sequence} did not finish with RX/TX radio-off")
            if active:
                active_event_acknowledged += 1

            capture_row = {
                **row,
                "receiver_port": ports[alias],
                "receiver_usb_identity_sha256": identities[alias],
                "source_alias": "B",
                "source_port": ports["B"],
                "source_usb_identity_sha256": identities["B"],
                "payload_file": payload.name,
                "payload_sha256": payload_hash,
                "capture_receipt_file": sidecar.name,
                "capture_receipt_sha256": sha256(sidecar),
                "capture_result": sidecar_data,
                "receipt_profile": {
                    "sample_count": checked["sample_count"],
                    "channel": checked["channel"],
                    "firmware_version": checked["device"]["version"],
                    "prefill": checked["receiver_preparation"]["prefill"],
                    "source_off_control": checked["source_off_control"],
                },
                "receiver_status_before": receiver_before,
                "receiver_status_after": receiver_after,
                "source_status_before": source_before,
                "source_status_after": source_after,
                "result": "PASS",
            }
            receipt["captures"].append(capture_row)
            receipt["completed_sequence_count"] = len(receipt["captures"])
            if sequence == 1:
                ready = checked["raw32_prepare_go"]["ready"]
                duplicate = probe_rawburst019_duplicate_go(
                    ports[alias], expected_usb_identity_sha256=identities[alias],
                    sequence=ready["sequence"], nonce=ready["nonce"])
                if duplicate.get("result") != "PASS" or duplicate.get("radio_off_verified") is not True:
                    raise RuntimeError("duplicate consumed token was not rejected radio-off")
                receipt["protocol_safety_probes"]["duplicate_consumed_token"] = duplicate
            receipt["phase"] = f"CAPTURE-{sequence:02d}"
            write_checkpoint(run_path, receipt)
    except (Exception, KeyboardInterrupt) as exc:
        failure = {
            "type": type(exc).__name__, "message": str(exc),
            "phase": receipt.get("phase"),
            "completed_sequence_count": receipt.get("completed_sequence_count", 0),
        }
        receipt["failure"] = failure
        try:
            receipt["partial_evidence"] = [
                {"file": item.name, "sha256": sha256(item)}
                for item in output_dir.glob("capture-*") if item.is_file()]
        except (Exception, KeyboardInterrupt) as evidence_exc:
            receipt["partial_evidence_error"] = {
                "type": type(evidence_exc).__name__, "message": str(evidence_exc)}

    receipt["phase"] = "FINAL-SAFE-OFF"
    final = safe_all_off(ports, identities)
    receipt["final_status"] = final
    receipt["all_devices_radio_off_verified"] = all_off(final)
    receipt["failure"] = failure
    receipt["active_event_count"] = active_event_acknowledged
    receipt["active_event_count_scope"] = (
        "Completed bounded-active capture rows with passing source start/gate/stop and post-capture off receipts; not independent RF measurement.")
    receipt["active_event_attempt_count"] = active_event_attempts
    receipt["scientific_disposition"] = "NOT-ANALYZED"
    receipt["result"] = (
        "PASS" if failure is None and len(receipt["captures"]) == len(schedule) and
        active_event_acknowledged == 4 and all_off(final) else "FAIL")
    receipt["phase"] = "COMPLETE"
    write_checkpoint(run_path, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args.preregistration, args.installation_checkpoint, args.output_dir)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": result["result"],
        "completed_sequence_count": result["completed_sequence_count"],
        "active_event_count": result.get("active_event_count"),
        "all_devices_radio_off_verified": result.get("all_devices_radio_off_verified"),
        "run_order": str((args.output_dir / "run-order.json").resolve()),
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
