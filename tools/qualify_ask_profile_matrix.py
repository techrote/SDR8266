#!/usr/bin/env python3
"""Revalidate the preregistered three-profile ESP8266 ASK capture matrix offline."""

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

from sdr8266.askreplay import replay_ask_capture  # noqa: E402


def profile_result(active_exact: int, baseline_exact: int, integrity_pass: bool) -> str:
    """Apply the preregistered per-profile three-repeat outcome rule."""
    if not integrity_pass:
        return "INCONCLUSIVE"
    if baseline_exact > 0 or active_exact == 0:
        return "FAIL"
    if active_exact == 3 and baseline_exact == 0:
        return "PASS"
    return "INCONCLUSIVE"


def validate_schedule(blocks: Any) -> list[tuple[int, int]]:
    if not isinstance(blocks, list) or len(blocks) != 3:
        raise ValueError("preregistration must contain exactly three balanced blocks")
    flattened: list[tuple[int, int]] = []
    for block_index, block in enumerate(blocks, start=1):
        if (not isinstance(block, list) or len(block) != 3
                or any(not isinstance(value, int) or isinstance(value, bool) for value in block)
                or sorted(block) != [0, 1, 2]):
            raise ValueError("each schedule block must contain profile IDs 0, 1 and 2 exactly once")
        flattened.extend((block_index, profile_id) for profile_id in block)
    return flattened


def _load_json(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value, raw


def _exact_decode(replay: dict[str, Any], metric: str) -> bool:
    decode = replay.get("all_decodes", {}).get(metric, {})
    return decode.get("result") == "PASS" and decode.get("fixed_frame_match") is True


def analyze(preregistration_path: Path, run_prefix: str, output_path: Path) -> dict[str, Any]:
    preregistration_path = preregistration_path.resolve()
    output_path = output_path.resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite profile-matrix analysis: {output_path}")
    if not run_prefix or Path(run_prefix).name != run_prefix:
        raise ValueError("run prefix must be a non-empty filename prefix")

    preregistration, preregistration_bytes = _load_json(preregistration_path)
    if (preregistration.get("experiment") != "SDR8266-E4-ASK-PROFILE-REPEATABILITY-001"
            or preregistration.get("claim_class") != "PREREGISTERED"):
        raise ValueError("preregistration does not describe this fixed-profile experiment")
    schedule = validate_schedule(preregistration.get("schedule", {}).get("block_profile_order"))
    if preregistration.get("schedule", {}).get("planned_total_captures") != 18:
        raise ValueError("preregistration must require exactly 18 RX captures")

    link_dir = ROOT / "evidence" / "physical" / "link"
    captures: list[dict[str, Any]] = []
    profile_rows: dict[int, list[dict[str, Any]]] = {0: [], 1: [], 2: []}
    hash_chain = hashlib.sha256()
    all_integrity = True
    all_shutdown = True

    for block_index, profile_id in schedule:
        aggregate_path = link_dir / f"{run_prefix}-block{block_index:02d}-frame{profile_id}.ask-link.json"
        aggregate, aggregate_bytes = _load_json(aggregate_path)
        hash_chain.update(hashlib.sha256(aggregate_bytes).digest())
        if (aggregate.get("claim_class") != "PHYSICAL"
                or aggregate.get("mission") != "SDR8266-LINK-001"
                or aggregate.get("frame_profile_id") != profile_id
                or aggregate.get("receiver_capture_integrity") != "PASS"):
            raise ValueError(f"physical aggregate identity/integrity check failed: {aggregate_path.name}")
        if len(aggregate.get("active_captures", [])) != 1 or len(aggregate.get("baseline_captures", [])) != 1:
            raise ValueError(f"each planned trial must link one active and one baseline capture: {aggregate_path.name}")

        controls = aggregate.get("source_controls", [])
        control = controls[0] if len(controls) == 1 else {}
        final_info = control.get("final_info", {})
        source_ok = (
            aggregate.get("automatic_frame_completion") == "PASS"
            and aggregate.get("source_shutdown_checks") == "PASS"
            and control.get("frame_complete_verified") is True
            and control.get("start_verified") is True
            and control.get("stop_verified") is True
            and control.get("pll_offset_center_restore_verified") is True
            and final_info.get("radio") == "off"
            and final_info.get("shutdown_checks_passed") is True
            and final_info.get("tone_gate_off_readback") is True
            and final_info.get("wifi_off_readback") is True
        )
        all_shutdown = all_shutdown and source_ok

        pair: dict[str, Any] = {
            "block_index": block_index,
            "frame_profile_id": profile_id,
            "frame_profile_name": aggregate.get("frame_profile_name"),
            "aggregate_receipt": aggregate_path.relative_to(ROOT).as_posix(),
            "aggregate_sha256": hashlib.sha256(aggregate_bytes).hexdigest(),
            "source_shutdown": "PASS" if source_ok else "FAIL",
            "captures": {},
        }
        for state, capture_key in (("baseline", "baseline_captures"), ("active", "active_captures")):
            capture_path = (ROOT / aggregate[capture_key][0]).resolve()
            try:
                capture_path.relative_to(link_dir.resolve())
            except ValueError as exc:
                raise ValueError("capture receipt path escaped the physical link evidence directory") from exc
            sidecar, _ = _load_json(capture_path)
            replay = replay_ask_capture(capture_path, expected_profile_id=profile_id)
            rx_radio_off = sidecar.get("firmware", {}).get("radio") == "off"
            integrity_ok = (
                replay.get("capture_integrity") == "PASS"
                and replay.get("receiver_sample_count") == preregistration[
                    "receiver_configuration"]["sample_count"]
                and replay.get("receiver_window_k") == preregistration[
                    "receiver_configuration"]["window_k"]
                and rx_radio_off
            )
            all_integrity = all_integrity and integrity_ok
            exact_e4 = _exact_decode(replay, "e4_raw_register")
            exact_cf32 = _exact_decode(replay, "complex_iq_magnitude")
            crc_exact = exact_e4 or exact_cf32
            pair["captures"][state] = {
                "capture_receipt": capture_path.relative_to(ROOT).as_posix(),
                "capture_receipt_sha256": replay.get("input_files", {}).get(
                    "capture_receipt", {}).get("sha256"),
                "capture_integrity": "PASS" if integrity_ok else "FAIL",
                "receiver_radio_off": rx_radio_off,
                "offline_replay_result": replay.get("result"),
                "e4_exact_profile_crc": exact_e4,
                "complex_iq_magnitude_exact_profile_crc": exact_cf32,
                "any_exact_profile_crc": crc_exact,
                "selected_metric": replay.get("selected_metric"),
                "expected_frame_hex": replay.get("expected_frame_hex"),
            }
            for name, item in replay.get("input_files", {}).items():
                digest = item.get("sha256")
                if isinstance(digest, str) and len(digest) == 64:
                    hash_chain.update(bytes.fromhex(digest))

        profile_rows[profile_id].append(pair)
        captures.append(pair)

    by_profile: dict[str, Any] = {}
    for profile_id, rows in profile_rows.items():
        active_exact = sum(row["captures"]["active"]["e4_exact_profile_crc"] for row in rows)
        baseline_exact = sum(row["captures"]["baseline"]["any_exact_profile_crc"] for row in rows)
        integrity_ok = all(
            row["source_shutdown"] == "PASS"
            and row["captures"]["active"]["capture_integrity"] == "PASS"
            and row["captures"]["baseline"]["capture_integrity"] == "PASS"
            for row in rows
        )
        by_profile[str(profile_id)] = {
            "profile_name": rows[0]["frame_profile_name"] if rows else None,
            "planned_repeats": len(rows),
            "active_e4_exact_profile_crc": active_exact,
            "radio_off_baseline_any_exact_profile_crc": baseline_exact,
            "all_capture_integrity_and_source_shutdown_pass": integrity_ok,
            "result": profile_result(active_exact, baseline_exact, integrity_ok),
        }

    dispositions = [row["result"] for row in by_profile.values()]
    matrix_result = "PASS" if all(value == "PASS" for value in dispositions) else (
        "FAIL" if any(value == "FAIL" for value in dispositions) else "INCONCLUSIVE"
    )
    report = {
        "mission": preregistration.get("mission"),
        "experiment": preregistration["experiment"],
        "claim_class": "DERIVED-PHYSICAL-REPLAY",
        "input_claim_class": "PHYSICAL",
        "result": matrix_result,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "preregistration_file": preregistration_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": hashlib.sha256(preregistration_bytes).hexdigest(),
        "run_prefix": run_prefix,
        "capture_count": len(captures) * 2,
        "unique_capture_receipts": len(captures) * 2,
        "capture_integrity_result": "PASS" if all_integrity else "FAIL",
        "source_shutdown_result": "PASS" if all_shutdown else "FAIL",
        "replay_capture_hash_chain_sha256": hash_chain.hexdigest().upper(),
        "profiles": by_profile,
        "trials": captures,
        "interpretation": (
            "This is one finite two-board repeatability campaign for three immutable ASK profiles. "
            "The scalar E4 estimator recovers the expected fixed frame/sequence/payload/CRC in the "
            "reported profile counts; CF32 magnitude is tabulated independently. Radio-off controls "
            "are re-decoded against each expected profile. The result does not establish arbitrary "
            "payloads, continuous links, calibrated RF frequency/power/sensitivity/bandwidth, spectrum, "
            "EIRP or regulatory compliance."
        ),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run-prefix", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    preregistration = args.preregistration if args.preregistration.is_absolute() else ROOT / args.preregistration
    output = args.output if args.output.is_absolute() else ROOT / args.output
    try:
        report = analyze(preregistration, args.run_prefix, output)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "capture_count": report["capture_count"],
        "capture_integrity_result": report["capture_integrity_result"],
        "source_shutdown_result": report["source_shutdown_result"],
        "profiles": report["profiles"],
        "output": output.resolve().relative_to(ROOT).as_posix(),
    }, indent=2))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
