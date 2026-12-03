#!/usr/bin/env python3
"""Run the frozen eight-capture RAW32 0.1.9 acquisition diagnostic once."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from install_raw32_matched_receivers import (  # noqa: E402
    _hash, _read_json, _source_status, _write_json,
)
from preregister_rawburst019_acqdiag import _validate_schedule  # noqa: E402
from rawburst019_acqdiag_common import (  # noqa: E402
    INSTALL_SCHEMA, RUN_SCHEMA, _identities, _ports, all_off, receiver_status,
    status_all_off, validate_plan,
)
from sdr8266.rawburst019 import (  # noqa: E402
    capture_raw32_019_port, probe_rawburst019_duplicate_go,
    probe_rawburst019_rejections,
)
from sdr8266.rawburst_replay import read_raw32  # noqa: E402


def _checkpoint(path: Path, receipt: dict[str, Any]) -> None:
    receipt["updated_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(path, receipt)


def _capture_matches(receipt: dict[str, Any], row: dict[str, Any],
                     expected_payload_sha256: str, *,
                     receiver_identity: str, source_identity: str) -> bool:
    active = row["source_mode"] == "bounded-active"
    return (
        receipt.get("payload_sha256") == expected_payload_sha256 and
        receipt.get("capture_port_usb_identity_sha256") == receiver_identity and
        receipt.get("source_port_usb_identity_sha256") == source_identity and
        receipt.get("sample_count") == 2048 and
        receipt.get("channel") == 1 and
        receipt.get("device", {}).get("version") == "0.1.9" and
        receipt.get("receiver_preparation", {}).get("prefill") == "5AA" and
        receipt.get("receiver_pll_offset_units_requested") == row["receiver_pll_offset_units"] and
        receipt.get("source_pll_offset_units_requested") == 0 and
        receipt.get("source_off_control") is (not active)
    )


def run(preregistration: Path, installation_checkpoint: Path,
        output_dir: Path) -> dict[str, Any]:
    preregistration = preregistration.resolve()
    installation_checkpoint = installation_checkpoint.resolve()
    output_dir = output_dir.resolve()
    for path, label in ((preregistration, "preregistration"),
                        (installation_checkpoint, "installation checkpoint"),
                        (output_dir, "output directory")):
        path.relative_to(ROOT.resolve())
    plan = _read_json(preregistration)
    ports, identities = validate_plan(preregistration, plan, live=True)
    install = _read_json(installation_checkpoint)
    if (install.get("schema") != INSTALL_SCHEMA or install.get("result") != "PASS" or
            install.get("preregistration_sha256") != _hash(preregistration) or
            install.get("target_image_sha256") != plan["artifacts"]["rawburst019_target"]["image_sha256"] or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("installed_profiles_verified") is not True or
            install.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation checkpoint does not prove this target image and safe-off profile")
    schedule = plan["schedule"]
    _validate_schedule(schedule)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("refusing to run into a nonempty output directory")
    output_dir.mkdir(parents=True, exist_ok=True)

    run_path = output_dir / "run-order.json"
    if run_path.exists():
        raise FileExistsError("refusing to overwrite a one-shot run-order receipt")
    receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA, "mission": "SDR8266-RX-001", "result": "RUNNING",
        "scientific_disposition": "NOT-ANALYZED",
        "created_utc": datetime.now(timezone.utc).isoformat(), "phase": "PREFLIGHT",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": _hash(installation_checkpoint),
        "ports": ports, "usb_identity_sha256_by_alias": identities,
        "target_image_sha256": plan["artifacts"]["rawburst019_target"]["image_sha256"],
        "implementation_file_sha256": plan["implementation_file_sha256"],
        "expected_schedule": schedule, "captures": [], "completed_sequence_count": 0,
        "protocol_safety_probes": {}, "failure": None,
        "interpretation_boundary": plan["interpretation_boundary"],
    }
    _checkpoint(run_path, receipt)

    failure: dict[str, Any] | None = None
    try:
        for alias, version, baud in (("A", "0.1.3", 115200), ("C", "0.1.9", 115200)):
            receiver_status(alias, ports[alias], identities[alias], version=version, baud=baud)
        source_before = _source_status(ports["B"], action="status", identity_sha256=identities["B"])
        if source_before.get("result") != "PASS" or source_before.get("radio_off_verified") is not True:
            raise RuntimeError("Board B was not verified radio-off before the diagnostic")
        receipt["initial_status"] = {"A": "PASS", "B": source_before, "C": "PASS"}

        receipt["phase"] = "NEGATIVE-GO-PROBES"
        _checkpoint(run_path, receipt)
        rejection = probe_rawburst019_rejections(
            ports["C"], expected_usb_identity_sha256=identities["C"],
            prefill=0x5AA, lease_overrun_ms=100)
        if rejection.get("result") != "PASS" or rejection.get("valid_go_sent") is not False:
            raise RuntimeError("wrong-nonce/expired-token probes did not pass with zero valid GO")
        receipt["protocol_safety_probes"]["wrong_nonce_and_expired_token"] = rejection

        for row in schedule:
            seq = row["sequence"]
            receipt["phase"] = f"CAPTURE-{seq:02d}"
            _checkpoint(run_path, receipt)
            capture_path = output_dir / f"capture-{seq:02d}-C-rx{row['receiver_pll_offset_units']}-{row['source_mode']}.raw32"
            sidecar_path = Path(f"{capture_path}.capture.json")
            receiver_before = receiver_status(
                "C", ports["C"], identities["C"], version="0.1.9", baud=115200)
            source_before = _source_status(
                ports["B"], action="status", identity_sha256=identities["B"])
            if source_before.get("radio_off_verified") is not True:
                raise RuntimeError("Board B was not radio-off before the capture row")
            active = row["source_mode"] == "bounded-active"
            source_label = (
                "Board B TX 0.1.18 bounded 30 ms channel-1 RAWBURST_WINDOW"
                if active else
                "Board B independently verified radio-off control; ambient RF uncharacterized"
            )
            capture_receipt = capture_raw32_019_port(
                ports["C"], capture_path, prefill=0x5AA, channel=1,
                sample_count=2048, sample_rate_hz=40_000_000,
                source_label=source_label, baud=115200, timeout_s=10.0,
                receiver_usb_identity_sha256=identities["C"],
                source_port=ports["B"], source_usb_identity_sha256=identities["B"],
                source_pll_offset_units=0,
                receiver_pll_offset_units=row["receiver_pll_offset_units"],
                source_active=active)
            if capture_receipt.get("result") != "PASS" or not sidecar_path.is_file():
                raise RuntimeError("capture function or sidecar did not report PASS")
            _iq, replay_metadata = read_raw32(capture_path)
            checked = replay_metadata["source_capture_receipt"]
            payload_hash = _hash(capture_path)
            if not _capture_matches(
                    checked, row, payload_hash,
                    receiver_identity=identities["C"], source_identity=identities["B"]):
                raise RuntimeError("capture receipt differs from the frozen acquisition condition/profile")
            if active:
                control = checked.get("source_control", {})
                admission = control.get("capture_gate_go_admission", {})
                finish = control.get("finish", {})
                if (control.get("capture_gate_check", {}).get("tx_active_readback") is not True or
                        admission.get("result") != "PASS" or
                        admission.get("estimated_remaining_after_go_line_us", 0) < 10_000 or
                        finish.get("shutdown_checks_passed") is not True):
                    raise RuntimeError("active row source gate, GO margin or shutdown check failed")
            elif checked.get("source_state_gate", {}).get("result") != "PASS":
                raise RuntimeError("source-off control status gate did not pass")

            receiver_after = receiver_status(
                "C", ports["C"], identities["C"], version="0.1.9", baud=115200)
            source_after = _source_status(
                ports["B"], action="status", identity_sha256=identities["B"])
            if source_after.get("radio_off_verified") is not True:
                raise RuntimeError("Board B source was not radio-off after the capture row")
            capture_row = {
                **row,
                "receiver_pll_offset_units_requested": row["receiver_pll_offset_units"],
                "source_pll_offset_units_requested": 0,
                "receiver_alias": "C", "receiver_port": ports["C"],
                "receiver_usb_identity_sha256": identities["C"],
                "source_alias": "B", "source_port": ports["B"],
                "source_usb_identity_sha256": identities["B"],
                "payload_file": capture_path.name, "payload_sha256": payload_hash,
                "capture_receipt_file": sidecar_path.name,
                "capture_receipt_sha256": _hash(sidecar_path),
                "capture_result": capture_receipt,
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
            if seq == 1:
                ready = checked["raw32_prepare_go"]["ready"]
                duplicate = probe_rawburst019_duplicate_go(
                    ports["C"], expected_usb_identity_sha256=identities["C"],
                    sequence=ready["sequence"], nonce=ready["nonce"])
                if duplicate.get("result") != "PASS" or duplicate.get("radio_off_verified") is not True:
                    raise RuntimeError("duplicate GO was not rejected radio-off")
                receipt["protocol_safety_probes"]["duplicate_consumed_token"] = duplicate
            _checkpoint(run_path, receipt)
    except (Exception, KeyboardInterrupt) as exc:
        failure = {
            "type": type(exc).__name__, "message": str(exc),
            "phase": receipt.get("phase"),
            "completed_sequence_count": receipt.get("completed_sequence_count", 0),
        }
        receipt["failure"] = failure
        receipt["partial_evidence"] = [
            {"file": path.name, "sha256": _hash(path)}
            for path in output_dir.glob("capture-*") if path.is_file()
        ]

    receipt["phase"] = "FINAL-SAFE-OFF"
    final = status_all_off(ports, identities, receiver_c_version="0.1.9", receiver_c_baud=115200)
    receipt["final_status"] = final
    receipt["all_devices_radio_off_verified"] = all_off(final)
    receipt["failure"] = failure
    receipt["scientific_disposition"] = "NOT-ANALYZED"
    receipt["result"] = (
        "PASS" if failure is None and len(receipt["captures"]) == len(schedule) and all_off(final)
        else "FAIL"
    )
    receipt["phase"] = "COMPLETE"
    _checkpoint(run_path, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = run(args.preregistration, args.installation_checkpoint, args.output_dir)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": receipt["result"], "phase": receipt["phase"],
        "completed_sequence_count": receipt["completed_sequence_count"],
        "all_devices_radio_off_verified": receipt.get("all_devices_radio_off_verified"),
        "run_order": str((args.output_dir / "run-order.json").resolve()),
    }, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
