#!/usr/bin/env python3
"""Run the frozen 16-capture rawburst 0.1.9 READY/GO source-state screen."""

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
sys.path.insert(0, str(ROOT / "tools"))

from install_raw32_matched_receivers import (  # noqa: E402
    _hash, _read_json, _source_status, _write_json,
)
from install_rawburst019_prepare_go_receivers import (  # noqa: E402
    INSTALL_SCHEMA, _identities, _ports, _receiver_status, _repo_path,
    _safe_final, _validate_plan,
)
from sdr8266.rawburst019 import (  # noqa: E402
    capture_raw32_019_port, probe_rawburst019_duplicate_go,
    probe_rawburst019_rejections,
)
from sdr8266.rawburst_replay import read_raw32  # noqa: E402
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402

PREREG_SCHEMA = "sdr8266-rawburst019-ready-go-preregistration/1"
RUN_SCHEMA = "sdr8266-rawburst019-ready-go-run-order/1"
SAMPLE_RATE_HZ = 40_000_000
SAMPLE_COUNT = 2048
PREFILL = 0x5AA


def _source_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    canonical = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest().upper()


def _verify_schedule(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) != 16:
        raise ValueError("frozen 0.1.9 schedule must contain exactly 16 captures")
    rows: list[dict[str, Any]] = []
    for index, raw in enumerate(value, start=1):
        if (not isinstance(raw, dict) or raw.get("sequence") != index or
                raw.get("block") not in {1, 2, 3, 4} or
                raw.get("receiver_alias") not in {"A", "C"} or
                raw.get("prefill") != "0x5AA" or
                raw.get("source_mode") not in {"bounded-active", "source-off"} or
                not isinstance(raw.get("pair_id"), str) or
                raw.get("pair_order") not in {"on-first", "off-first"}):
            raise ValueError(f"invalid 0.1.9 schedule row {index}")
        rows.append(raw)
    pairs: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        pairs.setdefault(row["pair_id"], []).append(row)
    if len(pairs) != 8:
        raise ValueError("schedule must have exactly eight matched active/off pairs")
    for pair_id, members in pairs.items():
        if (len(members) != 2 or
                {item["source_mode"] for item in members} != {"bounded-active", "source-off"} or
                members[1]["sequence"] != members[0]["sequence"] + 1 or
                len({(item["receiver_alias"], item["block"], item["prefill"])
                     for item in members}) != 1):
            raise ValueError(f"pair {pair_id} is not matched and adjacent")
        order = members[0]["pair_order"]
        observed = [item["source_mode"] for item in members]
        expected = (["bounded-active", "source-off"] if order == "on-first" else
                    ["source-off", "bounded-active"])
        if observed != expected or members[1]["pair_order"] != order:
            raise ValueError(f"pair {pair_id} order differs from its frozen counterbalance")
    for alias in ("A", "C"):
        selected = [row for row in rows if row["receiver_alias"] == alias]
        on_first_pairs = {
            row["pair_id"] for row in selected if row["pair_order"] == "on-first"
        }
        if (len(selected) != 8 or
                sum(row["source_mode"] == "bounded-active" for row in selected) != 4 or
                len(on_first_pairs) != 2):
            raise ValueError(f"receiver {alias} does not have four pairs with balanced order")
    return rows


def _capture_matches_frozen_profile(
    receipt: dict[str, Any], *, active: bool, expected_payload_sha256: str,
) -> bool:
    """Check that strict replay metadata matches its scheduled source condition."""
    return (
        receipt.get("payload_sha256") == expected_payload_sha256 and
        receipt.get("sample_count") == SAMPLE_COUNT and
        receipt.get("channel") == 1 and
        receipt.get("device", {}).get("version") == "0.1.9" and
        receipt.get("receiver_preparation", {}).get("prefill") == f"{PREFILL:X}" and
        receipt.get("source_off_control") is (not active)
    )


def _verify_plan(preregistration: Path, plan: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], list[dict[str, Any]]]:
    if plan.get("schema") != PREREG_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires the frozen NOT-RUN 0.1.9 preregistration")
    files = plan.get("implementation_file_sha256")
    if not isinstance(files, dict) or not files:
        raise ValueError("preregistration has no implementation source hashes")
    for relative, expected in files.items():
        path = _repo_path(ROOT / relative, "implementation source")
        if not path.is_file() or _source_hash(path) != expected:
            raise ValueError(f"preregistered implementation source changed: {relative}")
    _validate_plan(preregistration, plan, live=True)
    ports, identities = _ports(plan), _identities(plan)
    rows = _verify_schedule(plan.get("schedule"))

    collection_ref = plan["preflight_collection_receipt"]
    collection_path = _repo_path(ROOT / collection_ref["file"], "preflight collection")
    if not collection_path.is_file() or _hash(collection_path) != collection_ref["sha256"]:
        raise ValueError("fresh preflight collection hash changed")
    collection = _read_json(collection_path)
    if (collection.get("result") != "PASS" or
            collection.get("selected_ports") != ports or
            collection.get("usb_identity_sha256_by_alias") != identities or
            collection.get("all_devices_radio_off_verified") is not True):
        raise ValueError("fresh preflight collection differs from the frozen A/B/C device map")
    preflight = plan.get("preflight_receipts")
    if not isinstance(preflight, dict) or set(preflight) != set("ABC"):
        raise ValueError("all three fresh board status receipts must be frozen")
    for alias, item in preflight.items():
        path = _repo_path(ROOT / item["file"], f"Board {alias} preflight")
        if not path.is_file() or _hash(path) != item["sha256"]:
            raise ValueError(f"Board {alias} preflight hash changed")
        receipt = _read_json(path)
        if (receipt.get("result") != "PASS" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("port") != ports[alias] or
                receipt.get("usb_identity_sha256") != identities[alias] or
                receipt.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} fresh identity/off receipt does not bind the plan")
    return ports, identities, rows


def _verify_installation(path: Path, preregistration: Path,
                         plan: dict[str, Any], ports: dict[str, str],
                         identities: dict[str, str]) -> dict[str, Any]:
    receipt = _read_json(path)
    target = plan["artifacts"]["rawburst019_target"]
    if (receipt.get("schema") != INSTALL_SCHEMA or receipt.get("result") != "PASS" or
            receipt.get("preregistration_sha256") != _hash(preregistration) or
            receipt.get("ports") != ports or
            receipt.get("usb_identity_sha256_by_alias") != identities or
            receipt.get("installation_order") != ["A", "C"] or
            receipt.get("target_image_sha256") != target["image_sha256"] or
            receipt.get("all_devices_radio_off_verified") is not True or
            receipt.get("installed_profiles_verified") is not True):
        raise ValueError("installation checkpoint does not pass exact image, identity and safe-off gates")
    steps = receipt.get("steps", [])
    if [step.get("board_alias") for step in steps] != ["A", "C"]:
        raise ValueError("installation did not verify both A and C target images")
    for alias, step in zip(("A", "C"), steps):
        status = step.get("post_install_status", {})
        flash = step.get("flash", {})
        if (step.get("result") != "PASS" or step.get("usb_identity_sha256") != identities[alias] or
                flash.get("image_sha256") != target["image_sha256"] or
                flash.get("readback_sha256") != target["image_sha256"] or
                status.get("firmware", {}).get("version") != "0.1.9" or
                status.get("radio_off_verified") is not True):
            raise ValueError(f"Board {alias} target write/readback or profile check failed")
    final = receipt.get("status_snapshots", {}).get("installed", {})
    for alias in ("A", "C"):
        state = final.get(alias, {})
        if (state.get("usb_identity_sha256") != identities[alias] or
                state.get("firmware", {}).get("version") != "0.1.9" or
                state.get("host_baud") != 115200 or
                state.get("radio_off_verified") is not True):
            raise ValueError(f"installed Board {alias} status snapshot is absent or invalid")
    return receipt


def _validate_receiver(status: dict[str, Any], alias: str,
                       identity: str, baud: int) -> None:
    info = status.get("firmware", {})
    if (status.get("result") != "PASS" or status.get("device_alias") != f"Board {alias}" or
            status.get("usb_identity_sha256") != identity or status.get("host_baud") != baud or
            status.get("radio_off_verified") is not True or
            info.get("firmware") != "sdr8266-rawburst" or info.get("version") != "0.1.9" or
            info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
            info.get("cpu_mhz") != 80 or info.get("serial_baud") != baud or
            info.get("map_safe") is not True or info.get("channel") != 0 or
            info.get("rx_pll_offset_units") != 0 or info.get("radio") != "off" or
            info.get("raw32_prepare_go") is not True or
            info.get("raw32_ready_lease_ms") != 1500):
        raise RuntimeError(f"Board {alias} did not pass the 0.1.9 centered/off radio status gate")


def _validate_source(status: dict[str, Any], identity: str) -> None:
    info = status.get("firmware", {})
    if (status.get("result") != "PASS" or status.get("usb_identity_sha256") != identity or
            status.get("radio_off_verified") is not True or
            status.get("shutdown_checks_passed") is not True or
            info.get("firmware") != "sdr8266-tx-fixed-2412" or info.get("version") != "0.1.18" or
            info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
            info.get("cpu_mhz") != 80 or info.get("radio") != "off" or
            info.get("channel") != 0 or info.get("center_mhz") != 0 or
            info.get("tone_gate_off_readback") is not True or
            info.get("tx_clock_readback") is not False or
            info.get("wifi_off_readback") is not True):
        raise RuntimeError("Board B did not pass the stopped TX 0.1.18 status gate")


def run(preregistration: Path, installation_checkpoint: Path,
        output_dir: Path) -> dict[str, Any]:
    preregistration = _repo_path(preregistration, "preregistration")
    installation_checkpoint = _repo_path(installation_checkpoint, "installation checkpoint")
    output_dir = _repo_path(output_dir, "run output directory")
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite run evidence: {output_dir}")
    plan = _read_json(preregistration)
    ports, identities, schedule = _verify_plan(preregistration, plan)
    installation = _verify_installation(
        installation_checkpoint, preregistration, plan, ports, identities)
    profile = plan["receiver_profile_during_run"]
    output_dir.mkdir(parents=True)

    entries: list[dict[str, Any]] = []
    protocol_probes: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    initial: dict[str, Any] = {}
    try:
        for alias in ("A", "C"):
            initial[alias] = _receiver_status(
                alias, ports[alias], identities[alias], version="0.1.9", baud=115200)
            _validate_receiver(initial[alias], alias, identities[alias], 115200)
        initial["B"] = _source_status(
            ports["B"], action="status", identity_sha256=identities["B"])
        _validate_source(initial["B"], identities["B"])

        probe_source_before = _source_status(
            ports["B"], action="status", identity_sha256=identities["B"])
        _validate_source(probe_source_before, identities["B"])
        rejection_probe = probe_rawburst019_rejections(
            ports["A"], expected_usb_identity_sha256=identities["A"],
            prefill=PREFILL)
        probe_receiver_after = _receiver_status(
            "A", ports["A"], identities["A"], version="0.1.9", baud=115200)
        _validate_receiver(probe_receiver_after, "A", identities["A"], 115200)
        probe_source_after = _source_status(
            ports["B"], action="status", identity_sha256=identities["B"])
        _validate_source(probe_source_after, identities["B"])
        protocol_probes.append({
            "type": "wrong-nonce-and-expired-ready-rejection",
            "result": rejection_probe["result"],
            "receiver_status_before": initial["A"],
            "source_status_before": probe_source_before,
            "probe": rejection_probe,
            "receiver_status_after": probe_receiver_after,
            "source_status_after": probe_source_after,
            "valid_go_sent": False,
        })

        for row in schedule:
            sequence = row["sequence"]
            alias = row["receiver_alias"]
            receiver_port = ports[alias]
            source_port = ports["B"]
            active = row["source_mode"] == "bounded-active"
            output = output_dir / (
                f"capture-{sequence:02d}-{alias}-b{row['block']}-"
                f"{row['source_mode']}.raw32")
            try:
                validate_candidate_fingerprint(receiver_port, identities[alias])
                validate_candidate_fingerprint(source_port, identities["B"])
                receiver_before = _receiver_status(
                    alias, receiver_port, identities[alias], version="0.1.9", baud=115200)
                _validate_receiver(receiver_before, alias, identities[alias], 115200)
                source_before = _source_status(
                    source_port, action="status", identity_sha256=identities["B"])
                _validate_source(source_before, identities["B"])

                receipt = capture_raw32_019_port(
                    receiver_port, output, prefill=PREFILL, channel=1,
                    sample_count=profile["sample_count"],
                    sample_rate_hz=profile["sample_rate_hz_user_supplied"],
                    source_label=(
                        "Board B TX 0.1.18 bounded 30 ms channel-1 RAWBURST_WINDOW"
                        if active else
                        "Board B independently verified radio-off control; ambient RF uncharacterized"),
                    baud=115200, timeout_s=10.0,
                    receiver_usb_identity_sha256=identities[alias],
                    source_port=source_port,
                    source_usb_identity_sha256=identities["B"],
                    source_pll_offset_units=0, receiver_pll_offset_units=0,
                    source_active=active)
                sidecar = output.with_suffix(output.suffix + ".capture.json")
                _iq, metadata = read_raw32(output)
                checked_receipt = metadata["source_capture_receipt"]
                if (receipt.get("result") != "PASS" or
                        not _capture_matches_frozen_profile(
                            checked_receipt, active=active,
                            expected_payload_sha256=_hash(output))):
                    raise RuntimeError("capture receipt differs from the frozen 0.1.9 condition/profile")
                if active:
                    control = checked_receipt.get("source_control", {})
                    finish = control.get("finish", {})
                    admission = control.get("capture_gate_go_admission", {})
                    if (not isinstance(control.get("start"), dict) or
                            control.get("capture_gate_check", {}).get("tx_active_readback") is not True or
                            admission.get("result") != "PASS" or
                            admission.get("estimated_remaining_after_go_line_us", 0) < 10_000 or
                            finish.get("shutdown_checks_passed") is not True):
                        raise RuntimeError("active source start, gate, GO margin or shutdown evidence failed")
                elif checked_receipt.get("source_state_gate", {}).get("result") != "PASS":
                    raise RuntimeError("source-off control status gate did not pass")

                receiver_after = _receiver_status(
                    alias, receiver_port, identities[alias], version="0.1.9", baud=115200)
                source_after = _source_status(
                    source_port, action="status", identity_sha256=identities["B"])
                _validate_receiver(receiver_after, alias, identities[alias], 115200)
                _validate_source(source_after, identities["B"])
                if not sidecar.is_file():
                    raise RuntimeError("capture receipt sidecar is missing")

                entries.append({
                    **row,
                    "receiver_port_at_preflight": receiver_port,
                    "receiver_usb_identity_sha256": identities[alias],
                    "source_alias": "B",
                    "source_port_at_preflight": source_port,
                    "source_usb_identity_sha256": identities["B"],
                    "receiver_status_before": receiver_before,
                    "source_status_before": source_before,
                    "receiver_status_after": receiver_after,
                    "source_status_after": source_after,
                    "capture_encoding": "raw32-le-u32",
                    "sample_count": SAMPLE_COUNT,
                    "channel": 1,
                    "baud": 115200,
                    "result": "PASS",
                    "payload_file": output.name,
                    "payload_sha256": _hash(output),
                    "capture_receipt_file": sidecar.name,
                    "capture_receipt_sha256": _hash(sidecar),
                    "capture_sequence": checked_receipt.get("capture_sequence"),
                    "rawburst_prepare_go": checked_receipt.get("raw32_prepare_go"),
                    "capture_integrity_gates": checked_receipt.get("capture_integrity_gates"),
                    "source_state_gate": checked_receipt.get("source_state_gate"),
                })
                if sequence == 1:
                    duplicate_source_before = _source_status(
                        source_port, action="status", identity_sha256=identities["B"])
                    _validate_source(duplicate_source_before, identities["B"])
                    duplicate_probe = probe_rawburst019_duplicate_go(
                        receiver_port,
                        expected_usb_identity_sha256=identities[alias],
                        sequence=int(checked_receipt["raw32_prepare_go"]["trailer_sequence"]),
                        nonce=str(checked_receipt["raw32_prepare_go"]["trailer_nonce"]))
                    duplicate_receiver_after = _receiver_status(
                        alias, receiver_port, identities[alias],
                        version="0.1.9", baud=115200)
                    _validate_receiver(duplicate_receiver_after, alias, identities[alias], 115200)
                    duplicate_source_after = _source_status(
                        source_port, action="status", identity_sha256=identities["B"])
                    _validate_source(duplicate_source_after, identities["B"])
                    protocol_probes.append({
                        "type": "consumed-token-duplicate-go-rejection",
                        "sequence": sequence,
                        "result": duplicate_probe["result"],
                        "source_status_before": duplicate_source_before,
                        "probe": duplicate_probe,
                        "receiver_status_after": duplicate_receiver_after,
                        "source_status_after": duplicate_source_after,
                        "valid_go_sent": False,
                    })
            except (Exception, KeyboardInterrupt) as exc:
                preserved = {}
                if output.is_file():
                    preserved["payload_file"] = output.name
                    preserved["payload_sha256"] = _hash(output)
                sidecar = output.with_suffix(output.suffix + ".capture.json")
                if sidecar.is_file():
                    preserved["capture_receipt_file"] = sidecar.name
                    preserved["capture_receipt_sha256"] = _hash(sidecar)
                failure = {
                    "sequence": sequence, "phase": "capture-or-postflight",
                    "receiver_alias": alias, "source_mode": row["source_mode"],
                    "type": type(exc).__name__, "message": str(exc),
                    "preserved_partial_evidence": preserved,
                    "capture_recovery": getattr(exc, "capture_recovery", None),
                }
                break
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"phase": "preflight", "type": type(exc).__name__, "message": str(exc)}

    final = _safe_final(ports, identities)
    all_off = all(final.get(alias, {}).get("radio_off_verified") is True for alias in "ABC")
    complete = len(entries) == len(schedule)
    result = "PASS" if complete and failure is None and all_off else "FAIL"
    run_order = {
        "schema": RUN_SCHEMA,
        "mission": "SDR8266-RX-001",
        "result": result,
        "scientific_disposition": "NOT-ANALYZED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": _hash(installation_checkpoint),
        "target_image_sha256": plan["target_image_sha256"],
        "raw32_map_receipt_sha256": plan["raw32_map_receipt"]["sha256"],
        "implementation_file_sha256": plan["implementation_file_sha256"],
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "expected_schedule": schedule,
        "captures": entries,
        "completed_sequence_count": len(entries),
        "protocol_safety_probes": protocol_probes,
        "initial_status": initial,
        "final_status": final,
        "all_devices_radio_off_verified": all_off,
        "failure": failure,
        "interpretation_boundary": (
            "Run-order completion establishes per-capture integrity and source controls only. The separate "
            "preregistered pair metric is dimensionless lower20 code RMS; no shared sample clock, absolute RF "
            "calibration, exact RF/sample overlap, or generic I/Q interpretation is claimed."),
    }
    _write_json(output_dir / "run-order.json", run_order)
    return run_order


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(args.preregistration, args.installation_checkpoint, args.output_dir)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
