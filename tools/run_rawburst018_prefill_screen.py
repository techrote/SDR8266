#!/usr/bin/env python3
"""Run the frozen 32-capture rawburst 0.1.8 prefill/source-state screen."""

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
    _hash, _read_json, _repo_file, _source_status, _write_json,
)
from install_rawburst018_prefill_receivers import (  # noqa: E402
    _identities, _ports, _receiver_status, _safe_final,
)
from sdr8266.rawburst018_analysis import (  # noqa: E402
    REQUIRED_BUILD_FLAGS, REQUIRED_IMPLEMENTATION_FILES, _validate_target_build_source,
)
from sdr8266.rawburst018 import capture_raw32_018_port  # noqa: E402
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402

SCHEDULE_SCHEMA = "sdr8266-rawburst018-prefill-run-order/1"
PREREG_SCHEMA = "sdr8266-rawburst018-prefill-preregistration/1"


def _repository_path(path: Path, label: str) -> Path:
    """Resolve one evidence path and reject anything outside the checkout."""
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc
    return resolved


def _validate_schedule(schedule: Any) -> list[dict[str, Any]]:
    if not isinstance(schedule, list) or len(schedule) != 32:
        raise ValueError("0.1.8 schedule must contain exactly 32 ordered captures")
    rows: list[dict[str, Any]] = []
    for index, item in enumerate(schedule, start=1):
        if (not isinstance(item, dict) or item.get("sequence") != index or
                item.get("block") not in {1, 2, 3, 4} or
                item.get("receiver_alias") not in {"A", "C"} or
                item.get("prefill") not in {"0x5AA", "0xA55"} or
                item.get("source_mode") not in {"source-off", "bounded-active"} or
                not isinstance(item.get("pair_id"), str) or
                item.get("pair_order") not in {"off-first", "on-first"}):
            raise ValueError(f"invalid 0.1.8 schedule row {index}")
        rows.append(item)
    for block in range(1, 5):
        selected = [row for row in rows if row["block"] == block]
        if len(selected) != 8:
            raise ValueError(f"block {block} must contain all eight factorial conditions")
        expected_cells = {
            (receiver, prefill)
            for receiver in ("A", "C")
            for prefill in ("0x5AA", "0xA55")
        }
        observed_cells = {
            (row["receiver_alias"], row["prefill"])
            for row in selected
        }
        if observed_cells != expected_cells:
            raise ValueError(f"block {block} does not contain each receiver/prefill cell exactly once")
        pairs: dict[str, list[dict[str, Any]]] = {}
        for row in selected:
            expected_pair_id = f"B{block}-{row['receiver_alias']}-{row['prefill']}"
            if row["pair_id"] != expected_pair_id:
                raise ValueError(f"block {block} pair ID does not bind its receiver/prefill cell")
            pairs.setdefault(row["pair_id"], []).append(row)
        if len(pairs) != 4:
            raise ValueError(f"block {block} must contain four matched active/off pairs")
        for pair_id, members in pairs.items():
            if (len(members) != 2 or
                    {row["source_mode"] for row in members} != {"source-off", "bounded-active"} or
                    len({(row["receiver_alias"], row["prefill"], row["block"])
                         for row in members}) != 1 or
                    len({row["pair_order"] for row in members}) != 1):
                raise ValueError(f"pair {pair_id} does not match one receiver/prefill off/on cell")
            ordered = sorted(members, key=lambda row: row["sequence"])
            expected = (["bounded-active", "source-off"]
                        if ordered[0]["pair_order"] == "on-first"
                        else ["source-off", "bounded-active"])
            if [row["source_mode"] for row in ordered] != expected:
                raise ValueError(f"pair {pair_id} order differs from its preregistered counterbalance")
            if ordered[1]["sequence"] != ordered[0]["sequence"] + 1:
                raise ValueError(f"pair {pair_id} is not adjacent in the frozen run order")
    return rows


def _verify_plan(path: Path, plan: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], list[dict[str, Any]]]:
    if plan.get("schema") != PREREG_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("run requires the frozen NOT-RUN 0.1.8 preregistration")
    identities, ports = _identities(plan), _ports(plan)
    schedule = _validate_schedule(plan.get("schedule"))
    files = plan.get("implementation_file_sha256")
    if (not isinstance(files, dict) or
            set(files) != REQUIRED_IMPLEMENTATION_FILES):
        raise ValueError("preregistration does not bind the complete required implementation hash set")
    for relative, expected in files.items():
        source = _repo_file(relative)
        canonical = source.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if not source.is_file() or hashlib.sha256(canonical.encode("utf-8")).hexdigest().upper() != expected:
            raise ValueError(f"preregistered implementation source changed: {relative}")
    preflights = plan.get("preflight_receipts")
    if not isinstance(preflights, dict) or set(preflights) != set("ABC"):
        raise ValueError("preregistration must bind all three Board A/B/C preflight receipts")
    for alias, item in preflights.items():
        receipt = _repo_file(item["file"])
        if not receipt.is_file() or _hash(receipt) != item["sha256"]:
            raise ValueError(f"fresh identity/off receipt changed: {item['file']}")
        recorded = _read_json(receipt)
        if (recorded.get("device_alias") != f"Board {alias}" or
                recorded.get("port") != ports[alias] or
                recorded.get("usb_identity_sha256") != identities[alias] or
                recorded.get("result") != "PASS" or
                recorded.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} preflight receipt does not bind the frozen safe-off profile")
    collection_ref = plan.get("preflight_collection_receipt")
    if not isinstance(collection_ref, dict):
        raise ValueError("preregistration is missing its whole-enumeration preflight receipt")
    collection_path = _repo_file(collection_ref.get("file", ""))
    if not collection_path.is_file() or _hash(collection_path) != collection_ref.get("sha256"):
        raise ValueError("preflight collection enumeration receipt changed")
    collection = _read_json(collection_path)
    if (collection.get("result") != "PASS" or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("selected_ports") != ports or
            collection.get("usb_identity_sha256_by_alias") != identities):
        raise ValueError("whole-enumeration receipt differs from the frozen A/B/C safe-off device map")
    artifacts = plan.get("artifacts")
    if (not isinstance(artifacts, dict) or
            not {"rawburst018_target", "restore_A", "restore_C"}.issubset(artifacts)):
        raise ValueError("preregistration must bind the target and both exact receiver restore artifacts")
    for name in ("rawburst018_target", "restore_A", "restore_C"):
        item = artifacts[name]
        image, receipt = _repo_file(item["image_file"]), _repo_file(item["receipt_file"])
        if (not image.is_file() or not receipt.is_file() or
                _hash(image) != item["image_sha256"] or
                _hash(receipt) != item["receipt_sha256"]):
            raise ValueError("preregistered 0.1.8 or restore artifact hash changed")
        build = _read_json(receipt)
        if (build.get("result") != "PASS" or
                build.get("sha256") != item["image_sha256"] or
                image.stat().st_size != item.get("image_bytes")):
            raise ValueError(f"preregistered artifact {name} does not match its passing build receipt")
        if name == "rawburst018_target":
            _validate_target_build_source(build, files, name)
            if not set(REQUIRED_BUILD_FLAGS).issubset(build.get("build_flags", [])):
                raise ValueError("rawburst 0.1.8 build receipt omits required RAW32 selector flags")
    map_ref = plan.get("raw32_map_receipt", {})
    map_path = _repo_file(map_ref.get("file", ""))
    if not map_path.is_file() or _hash(map_path) != map_ref.get("sha256"):
        raise ValueError("preregistered linked map receipt failed")
    map_receipt = _read_json(map_path)
    target = plan.get("artifacts", {}).get("rawburst018_target", {})
    target_build = _read_json(_repo_file(target.get("receipt_file", "")))
    settings = target_build.get("settings", {})
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("elf_sha256") != target_build.get("elf_sha256") or
            target_build.get("linked_map_receipt_sha256") != map_ref.get("sha256") or
            target_build.get("specimen") != "rx-rawburst-raw32-prefill-0.1.8" or
            target.get("image_sha256") != plan.get("target_image_sha256") or
            settings.get("cpu_hz") != "80000000L" or
            settings.get("runtime_serial_baud") != "115200" or
            settings.get("max_samples") != 2048 or
            settings.get("raw32_encoding") != "raw32-le-u32" or
            settings.get("prefill_readback_words") != 2048):
        raise ValueError("0.1.8 target profile differs from the frozen 80 MHz/115200 build")
    for alias in "ABC":
        validate_candidate_fingerprint(ports[alias], identities[alias])
    return identities, ports, schedule


def _verify_installation(path: Path, preregistration: Path,
                         plan: dict[str, Any], identities: dict[str, str],
                         ports: dict[str, str]) -> dict[str, Any]:
    install = _read_json(path)
    artifact = plan["artifacts"]["rawburst018_target"]
    if (install.get("schema") != "sdr8266-rawburst018-prefill-installation/1" or
            install.get("result") != "PASS" or
            install.get("preregistration_sha256") != _hash(preregistration) or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("installation_order") != ["A", "C"] or
            install.get("target_image_sha256") != artifact["image_sha256"] or
            install.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation receipt does not pass the exact frozen identity/off profile")
    steps = install.get("steps", [])
    if [row.get("board_alias") for row in steps] != ["A", "C"]:
        raise ValueError("installation did not flash A then C")
    for row, alias, other, other_version, other_baud in (
            (steps[0], "A", "C", "0.1.5", 460800),
            (steps[1], "C", "A", "0.1.8", 115200)):
        if (row.get("usb_identity_sha256") != identities[alias] or
                row.get("flash", {}).get("image_sha256") != artifact["image_sha256"] or
                row.get("flash", {}).get("readback_sha256") != artifact["image_sha256"] or
                row.get("post_install_status", {}).get("firmware", {}).get("version") != "0.1.8" or
                row.get("post_install_status", {}).get("radio_off_verified") is not True or
                row.get("other_receiver_status", {}).get("usb_identity_sha256") != identities[other] or
                row.get("other_receiver_status", {}).get("host_baud") != other_baud or
                row.get("other_receiver_status", {}).get("firmware", {}).get("version") != other_version):
            raise ValueError(f"installation step for Board {alias} failed identity/readback gates")
    for alias in ("A", "C"):
        state = install.get("status_snapshots", {}).get("final", {}).get(alias, {})
        if (state.get("usb_identity_sha256") != identities[alias] or
                state.get("firmware", {}).get("version") != "0.1.8" or
                state.get("radio_off_verified") is not True):
            raise ValueError(f"installation final Board {alias} profile/off status is absent")
    return install


def _check_source_state(status: dict[str, Any], identity: str) -> None:
    info = status.get("firmware", {})
    if (status.get("result") != "PASS" or
            status.get("usb_identity_sha256") != identity or
            status.get("radio_off_verified") is not True or
            info.get("firmware") != "sdr8266-tx-fixed-2412" or
            info.get("version") != "0.1.18" or
            info.get("chip") != "ESP8266EX" or
            info.get("flash_bytes") != 4_194_304 or
            info.get("channel") != 0 or info.get("center_mhz") != 0 or
            info.get("tx_pll_offset_units") != 0 or
            info.get("tone_gate_off_readback") is not True or
            info.get("tx_clock_readback") is not False or
            info.get("wifi_off_readback") is not True or
            info.get("shutdown_checks_passed") is not True):
        raise RuntimeError("Board B failed the identified TX 0.1.18 radio-off/source-stop readbacks")


def run(preregistration: Path, installation_receipt_path: Path,
        output_dir: Path) -> dict[str, Any]:
    # Validate all input and output locations before fingerprint checks or I/O.
    preregistration = _repository_path(preregistration, "preregistration")
    installation_receipt_path = _repository_path(
        installation_receipt_path, "installation receipt")
    output_dir = _repository_path(output_dir, "run output directory")
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite run directory: {output_dir}")
    plan = _read_json(preregistration)
    identities, ports, schedule = _verify_plan(preregistration, plan)
    installation = _verify_installation(
        installation_receipt_path, preregistration, plan, identities, ports)
    receiver_profile = plan["receiver_profile_during_run"]
    output_dir.mkdir(parents=True)

    entries: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    initial: dict[str, Any] = {}
    try:
        for alias in ("A", "C"):
            initial[alias] = _receiver_status(
                alias, ports[alias], identities[alias], version="0.1.8", baud=115200)
        initial["B"] = _source_status(
            ports["B"], action="status", identity_sha256=identities["B"])
        _check_source_state(initial["B"], identities["B"])
        for row in schedule:
            sequence = int(row["sequence"])
            alias = str(row["receiver_alias"])
            receiver_port = ports[alias]
            source_port = ports["B"]
            output = output_dir / (
                f"capture-{sequence:02d}-{alias}-{row['prefill'][2:]}-"
                f"{row['source_mode']}.raw32")
            try:
                validate_candidate_fingerprint(receiver_port, identities[alias])
                validate_candidate_fingerprint(source_port, identities["B"])
                receiver_before = _receiver_status(
                    alias, receiver_port, identities[alias], version="0.1.8", baud=115200)
                source_before = _source_status(
                    source_port, action="status", identity_sha256=identities["B"])
                _check_source_state(source_before, identities["B"])
                is_active = row["source_mode"] == "bounded-active"
                receipt = capture_raw32_018_port(
                    receiver_port, output,
                    prefill=int(str(row["prefill"]), 16),
                    channel=receiver_profile["channel"],
                    sample_count=receiver_profile["sample_count"],
                    sample_rate_hz=receiver_profile["sample_rate_hz_user_supplied"],
                    source_label=(
                        "Board B TX 0.1.18 fixed 30 ms 2412 MHz RAWBURST_WINDOW"
                        if is_active else
                        "registered Board B source-off control; ambient RF uncharacterized"),
                    baud=receiver_profile["serial_baud"],
                    timeout_s=receiver_profile["timeout_s"],
                    receiver_usb_identity_sha256=identities[alias],
                    source_port=source_port if is_active else None,
                    source_usb_identity_sha256=identities["B"] if is_active else None,
                    source_off_control=not is_active,
                    source_pll_offset_units=receiver_profile["source_pll_offset_units"],
                    receiver_pll_offset_units=receiver_profile["receiver_pll_offset_units"],
                )
                sidecar = output.with_suffix(output.suffix + ".capture.json")
                source_after = _source_status(
                    source_port, action="status", identity_sha256=identities["B"])
                _check_source_state(source_after, identities["B"])
                receiver_after = _receiver_status(
                    alias, receiver_port, identities[alias], version="0.1.8", baud=115200)
                if (receipt.get("raw32_prefill_requested") != row["prefill"] or
                        receipt.get("sample_count") != receiver_profile["sample_count"] or
                        receipt.get("channel") != receiver_profile["channel"] or
                        receipt.get("capture_port_usb_identity_sha256") != identities[alias] or
                        receipt.get("source_port_usb_identity_sha256") !=
                        (identities["B"] if is_active else None) or
                        receipt.get("source_off_control") is not (not is_active) or
                        receipt.get("prefill_readback", {}).get("result") != "PASS"):
                    raise RuntimeError("0.1.8 capture receipt differs from preregistered condition/profile")
                control = receipt.get("source_control")
                stop_verified = (
                    isinstance(control, dict) and
                    control.get("finish", {}).get("shutdown_checks_passed") is True)
                if is_active and not stop_verified:
                    raise RuntimeError("active source capture lacks explicit stop/shutdown readback")
                if not sidecar.is_file() or receipt.get("result") != "PASS":
                    raise RuntimeError("0.1.8 capture did not produce its complete sidecar/payload")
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
                    "channel": receiver_profile["channel"],
                    "sample_count": receiver_profile["sample_count"],
                    "baud": receiver_profile["serial_baud"],
                    "capture_encoding": "raw32",
                    "result": "PASS",
                    "payload_file": output.name,
                    "payload_sha256": _hash(output),
                    "capture_receipt_file": sidecar.name,
                    "capture_receipt_sha256": _hash(sidecar),
                    "capture_sequence": receipt.get("capture_sequence"),
                    "source_stop_verified": stop_verified if is_active else None,
                    "capture_end_checks": receipt.get("capture_end_checks"),
                    "prefill_readback": receipt.get("prefill_readback"),
                })
            except (Exception, KeyboardInterrupt) as exc:
                failure = {
                    "sequence": sequence,
                    "phase": "capture-or-postflight",
                    "receiver_alias": alias,
                    "source_mode": row["source_mode"],
                    "type": type(exc).__name__,
                    "message": str(exc),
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
        "schema": SCHEDULE_SCHEMA, "mission": "SDR8266-RX-001",
        "result": result, "scientific_disposition": "DESCRIPTIVE_ONLY" if result == "PASS" else "NOT-QUALIFIED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": preregistration.resolve().relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "installation_receipt_file": installation_receipt_path.resolve().relative_to(ROOT).as_posix(),
        "installation_receipt_sha256": _hash(installation_receipt_path),
        "raw32_map_receipt_sha256": plan["raw32_map_receipt"]["sha256"],
        "target_image_sha256": plan["target_image_sha256"],
        "usb_identity_sha256_by_alias": identities,
        "implementation_file_sha256": plan["implementation_file_sha256"],
        "expected_schedule": schedule,
        "captures": entries,
        "completed_sequence_count": len(entries),
        "initial_status": initial,
        "final_status": final,
        "all_devices_radio_off_verified": all_off,
        "failure": failure,
        "interpretation_boundary": (
            "Transport and pre-arm buffer readback are independent of capture-word meaning. "
            "Source-on/off histogram contrasts are descriptive; no absolute sample rate, RF frequency, "
            "amplitude, ADC-width or generic complex-I/Q interpretation is inferred."),
    }
    _write_json(output_dir / "run-order.json", run_order)
    return run_order


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(args.preregistration, args.installation_receipt, args.output_dir)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
