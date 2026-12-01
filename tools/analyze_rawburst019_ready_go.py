#!/usr/bin/env python3
"""Hash-check and analyze one completed rawburst 0.1.9 READY/GO run."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_analysis import analyze as analyze_metrics  # noqa: E402
from sdr8266.rawburst_replay import read_raw32  # noqa: E402

RUN_SCHEMA = "sdr8266-rawburst019-ready-go-run-order/1"
PLAN_SCHEMA = "sdr8266-rawburst019-ready-go-preregistration/1"


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _repo_path(path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc
    return resolved


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _checked_status(status: dict[str, Any], *, alias: str,
                    identity: str, version: str, baud: int) -> bool:
    info = status.get("firmware", {})
    if alias == "B":
        return (
            status.get("result") == "PASS" and
            status.get("usb_identity_sha256") == identity and
            status.get("radio_off_verified") is True and
            status.get("shutdown_checks_passed") is True and
            info.get("firmware") == "sdr8266-tx-fixed-2412" and
            info.get("version") == version and info.get("radio") == "off" and
            info.get("channel") == 0 and info.get("center_mhz") == 0 and
            info.get("tone_gate_off_readback") is True and
            info.get("tx_clock_readback") is False and
            info.get("wifi_off_readback") is True)
    return (
        status.get("result") == "PASS" and
        status.get("device_alias") == f"Board {alias}" and
        status.get("usb_identity_sha256") == identity and
        status.get("host_baud") == baud and
        status.get("radio_off_verified") is True and
        info.get("firmware") == "sdr8266-rawburst" and
        info.get("version") == version and info.get("cpu_mhz") == 80 and
        info.get("serial_baud") == baud and info.get("radio") == "off" and
        info.get("channel") == 0 and info.get("rx_pll_offset_units") == 0 and
        info.get("map_safe") is True)


def analyze(preregistration: Path, run_order_path: Path,
            output_path: Path) -> dict[str, Any]:
    preregistration = _repo_path(preregistration, "preregistration")
    run_order_path = _repo_path(run_order_path, "run order")
    output_path = _repo_path(output_path, "analysis output")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite analysis receipt: {output_path}")
    plan, run_order = _read_json(preregistration), _read_json(run_order_path)
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("analysis requires the frozen 0.1.9 preregistration")
    if (run_order.get("schema") != RUN_SCHEMA or run_order.get("result") != "PASS" or
            run_order.get("scientific_disposition") != "NOT-ANALYZED" or
            run_order.get("preregistration_sha256") != _hash(preregistration) or
            run_order.get("completed_sequence_count") != 16 or
            run_order.get("all_devices_radio_off_verified") is not True or
            run_order.get("expected_schedule") != plan.get("schedule")):
        raise ValueError("analysis requires the complete, safe-off run matching this exact schedule")

    ports, identities = run_order.get("ports"), run_order.get("usb_identity_sha256_by_alias")
    if (ports != plan["device_scope"]["selected_ports"] or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            identities != {
                "A": plan["receivers"]["A"]["usb_identity_sha256"],
                "B": plan["source_profile"]["usb_identity_sha256"],
                "C": plan["receivers"]["C"]["usb_identity_sha256"],
            }):
        raise ValueError("run order does not bind the frozen device map")

    implementation_hashes = plan.get("implementation_file_sha256")
    if run_order.get("implementation_file_sha256") != implementation_hashes:
        raise ValueError("run order and preregistration implementation hash maps differ")
    for relative, expected in implementation_hashes.items():
        path = _repo_path(ROOT / relative, "implementation source")
        text = path.read_text(encoding="utf-8")
        digest = hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode()).hexdigest().upper()
        if digest != expected:
            raise ValueError(f"preregistered implementation source changed: {relative}")

    installation_path = _repo_path(
        ROOT / run_order["installation_checkpoint_file"], "installation checkpoint")
    if _hash(installation_path) != run_order.get("installation_checkpoint_sha256"):
        raise ValueError("installation checkpoint hash changed after the run")
    installation = _read_json(installation_path)
    if (installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != _hash(preregistration) or
            installation.get("target_image_sha256") != plan["target_image_sha256"] or
            installation.get("usb_identity_sha256_by_alias") != identities or
            installation.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation checkpoint does not pass frozen target/identity/safe-off gates")

    final = run_order.get("final_status", {})
    for alias in "ABC":
        version, baud = (("0.1.9", 115200) if alias in {"A", "C"} else ("0.1.18", 115200))
        if not _checked_status(final.get(alias, {}), alias=alias,
                              identity=identities[alias], version=version, baud=baud):
            raise ValueError(f"final Board {alias} status does not verify the frozen radio-off state")

    rows = run_order.get("captures")
    schedule = plan.get("schedule")
    if not isinstance(rows, list) or len(rows) != 16:
        raise ValueError("completed run must contain exactly 16 capture records")
    captures_for_analysis: list[dict[str, Any]] = []
    capture_audit: list[dict[str, Any]] = []
    source_gate_pass = True
    for expected, row in zip(schedule, rows):
        if any(row.get(key) != value for key, value in expected.items()):
            raise ValueError(f"run-order row {expected['sequence']} differs from preregistered schedule")
        if row.get("result") != "PASS":
            raise ValueError(f"capture {expected['sequence']} does not report PASS")
        alias, mode = expected["receiver_alias"], expected["source_mode"]
        if not _checked_status(row.get("receiver_status_before", {}), alias=alias,
                               identity=identities[alias], version="0.1.9", baud=115200):
            raise ValueError(f"capture {expected['sequence']} receiver preflight failed")
        if not _checked_status(row.get("receiver_status_after", {}), alias=alias,
                               identity=identities[alias], version="0.1.9", baud=115200):
            raise ValueError(f"capture {expected['sequence']} receiver postflight failed")
        if not _checked_status(row.get("source_status_before", {}), alias="B",
                               identity=identities["B"], version="0.1.18", baud=115200):
            raise ValueError(f"capture {expected['sequence']} source preflight failed")
        if not _checked_status(row.get("source_status_after", {}), alias="B",
                               identity=identities["B"], version="0.1.18", baud=115200):
            raise ValueError(f"capture {expected['sequence']} source postflight failed")

        payload_path = _repo_path(run_order_path.parent / row["payload_file"], "capture payload")
        sidecar_path = _repo_path(
            run_order_path.parent / row["capture_receipt_file"], "capture sidecar")
        if (not payload_path.is_file() or not sidecar_path.is_file() or
                _hash(payload_path) != row.get("payload_sha256") or
                _hash(sidecar_path) != row.get("capture_receipt_sha256")):
            raise ValueError(f"capture {expected['sequence']} payload or sidecar hash changed")
        _iq, metadata = read_raw32(payload_path)
        receipt = metadata["source_capture_receipt"]
        if (receipt.get("capture_sequence") != row.get("capture_sequence") or
                receipt.get("capture_sequence") != metadata.get("capture_sequence") or
                receipt.get("device", {}).get("version") != "0.1.9" or
                receipt.get("sample_count") != 2048 or receipt.get("channel") != 1 or
                receipt.get("receiver_preparation", {}).get("prefill") != "5AA" or
                receipt.get("capture_port_usb_identity_sha256") != identities[alias] or
                receipt.get("source_off_control") is not (mode == "source-off")):
            raise ValueError(f"capture {expected['sequence']} payload sidecar differs from registered condition")
        if mode == "bounded-active":
            control = receipt.get("source_control", {})
            gate = control.get("capture_gate_check", {})
            admission = control.get("capture_gate_go_admission", {})
            finish = control.get("finish", {})
            if (receipt.get("source_port_usb_identity_sha256") != identities["B"] or
                    not isinstance(control.get("start"), dict) or
                    gate.get("tx_active_readback") is not True or
                    gate.get("tone_gate_register_readback") is not True or
                    admission.get("result") != "PASS" or
                    not isinstance(admission.get("estimated_remaining_after_go_line_us"), int) or
                    admission.get("estimated_remaining_after_go_line_us", 0) < 10_000 or
                    finish.get("shutdown_checks_passed") is not True):
                source_gate_pass = False
                raise ValueError(f"capture {expected['sequence']} active source gate/stop evidence failed")
        else:
            state_gate = receipt.get("source_state_gate", {})
            off = receipt.get("source_off_status", {})
            if (state_gate.get("result") != "PASS" or
                    off.get("radio_off_verified") is not True or
                    off.get("before_receiver_init", {}).get("radio") != "off" or
                    off.get("after_receiver_prepare", {}).get("radio") != "off" or
                    off.get("after_capture", {}).get("result") != "PASS"):
                source_gate_pass = False
                raise ValueError(f"capture {expected['sequence']} source-off status gate failed")
        captures_for_analysis.append({
            **expected, "payload": payload_path.read_bytes(),
        })
        capture_audit.append({
            "sequence": expected["sequence"],
            "payload_file": payload_path.relative_to(ROOT).as_posix(),
            "payload_sha256": _hash(payload_path),
            "capture_receipt_file": sidecar_path.relative_to(ROOT).as_posix(),
            "capture_receipt_sha256": _hash(sidecar_path),
            "capture_sequence": receipt["capture_sequence"],
            "capture_integrity": "PASS",
            "source_gate": "PASS",
        })

    result = analyze_metrics(captures_for_analysis,
                             acquisition_integrity_gate="PASS",
                             source_command_gate="PASS" if source_gate_pass else "FAIL")
    receipt = {
        **result,
        "analysis_stage": "OFFLINE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "run_order_file": run_order_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": _hash(run_order_path),
        "installation_checkpoint_sha256": _hash(installation_path),
        "capture_audit": capture_audit,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(output_path.name + ".tmp")
    temporary.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(output_path)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = analyze(args.preregistration, args.run_order, args.output)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
