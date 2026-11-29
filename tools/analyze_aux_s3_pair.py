#!/usr/bin/env python3
"""Hash-check and summarize counter-ordered COM12-to-dual-S3 snapshots."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import statistics

from capture_aux_s3_pair import summarize_native, utc_now

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECEIVERS = ("rx16", "rx27")


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def portable(path: pathlib.Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def verify_run(folder: pathlib.Path) -> tuple[dict, dict]:
    receipt_path = folder / "receipt.json"
    hashes_path = folder / "artifact-hashes.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    hashes = json.loads(hashes_path.read_text(encoding="utf-8"))
    if receipt.get("schema") != "sdr8266-aux-dual-s3-capture/1":
        raise ValueError(f"Unsupported capture receipt in {folder}")
    if receipt.get("status") != "CAPTURE COMPLETE" or receipt.get("cleanup", {}).get("status") != "PASS":
        raise ValueError(f"Capture or radio-off cleanup is not verified in {folder}")
    for name, expected in hashes.items():
        file = folder / name
        if not file.is_file() or digest(file) != expected:
            raise ValueError(f"Artifact hash mismatch: {folder.name}/{name}")
    idle_postflight = receipt["cleanup"].get("read_only_metal_info", {})
    if idle_postflight.get("app_idle_verified") is not True and not all(
            item.get("app_idle_verified") is True
            for item in receipt["cleanup"]["watchdog_reset"].values()):
        raise ValueError(f"A receiver's idle postflight did not pass in {folder}")
    if ("reason=frame-complete" not in receipt.get("source_stop", "")
            or "shutdown_checks_passed=1" not in receipt.get("source_stop", "")
            or "radio=off" not in receipt.get("source_stop", "")):
        raise ValueError(f"COM12 frame completion/shutdown evidence missing in {folder}")
    source_checks = receipt.get("source_checks") or [
        {"info": receipt.get("source_preflight", {})}]
    if not source_checks or any(
            item.get("info", {}).get("radio") != "off"
            or item.get("info", {}).get("shutdown_checks_passed") is not True
            for item in source_checks):
        raise ValueError(f"COM12 radio-off preflight missing before a cohort in {folder}")
    source_postflight = receipt.get("source_postflight", [])
    if isinstance(source_postflight, dict):
        source_postflight = [source_postflight]
    if len(source_postflight) != 1 or source_postflight[0].get("radio") != "off":
        raise ValueError(f"COM12 radio-off postflight missing in {folder}")

    for cohort in ("baseline", "active"):
        for rx in RECEIVERS:
            child = receipt[cohort]["receivers"][rx]
            snapshot = child["snapshot"]
            header, run_end = snapshot["header"], child["run_end"]
            if (snapshot.get("crc_verified") is not True or header.get("sample_count") != 16380
                    or header.get("raw_bytes") != 65520 or header.get("registers_restored") is not True
                    or header.get("tail_canary_ok") is not True or run_end.get("ok") is not True
                    or run_end.get("transfer_failures_delta") != 0):
                raise ValueError(f"Snapshot/capture integrity failed for {cohort}/{rx} in {folder}")
            raw = folder / snapshot["file"]
            calculated = summarize_native(raw)
            recorded = receipt["snapshots"][f"{cohort}_{rx}"]
            if not math.isclose(calculated["complex_rms_code"], recorded["complex_rms_code"], rel_tol=1e-12):
                raise ValueError(f"Recorded RMS differs from raw samples for {cohort}/{rx} in {folder}")
    return receipt, hashes


def summarize(folders: list[pathlib.Path]) -> dict:
    if len(folders) < 2:
        raise ValueError("At least two counter-ordered sessions are required")
    rows = []
    ratios = {name: [] for name in RECEIVERS}
    for folder in folders:
        receipt, hashes = verify_run(folder)
        row = {"receipt": portable(folder / "receipt.json"),
               "receipt_sha256": hashes["receipt.json"],
               "started_utc": receipt["started_utc"],
               "run_order": receipt.get("run_order", "baseline-active")}
        row["receivers"] = {}
        for name in RECEIVERS:
            baseline = summarize_native(folder / receipt["baseline"]["receivers"][name]["snapshot"]["file"])
            active = summarize_native(folder / receipt["active"]["receivers"][name]["snapshot"]["file"])
            ratio = active["complex_rms_code"] / baseline["complex_rms_code"] if baseline["complex_rms_code"] else None
            if ratio is None or ratio <= 0:
                raise ValueError(f"Invalid RMS comparison for {name} in {folder}")
            ratios[name].append(ratio)
            row["receivers"][name] = {
                "baseline_complex_rms_code": baseline["complex_rms_code"],
                "active_complex_rms_code": active["complex_rms_code"],
                "active_to_baseline_ratio": ratio,
                "direction_positive": active["complex_rms_code"] > baseline["complex_rms_code"],
                "sample_sha256": {
                    "baseline": hashes[receipt["baseline"]["receivers"][name]["snapshot"]["file"]],
                    "active": hashes[receipt["active"]["receivers"][name]["snapshot"]["file"]]}}
        rows.append(row)
    result = {"schema": "sdr8266-aux-dual-s3-analysis/1", "claim_class": "DERIVED-DESCRIPTIVE",
        "created_utc": utc_now(), "sessions": rows,
        "per_receiver": {}, "physical_capture_integrity": "PASS",
        "source_frame_completion_and_shutdown": "PASS",
        "receiver_radio_off_postflight": "PASS",
        "source_attribution": "INCONCLUSIVE",
        "limitations": ["Only one snapshot per condition per session; no frame decode was attempted.",
            "Session order was counterbalanced but not preregistered or randomized.",
            "Source-off baseline code RMS varied substantially between sessions.",
            "Native code magnitude is uncalibrated and does not establish RF power, sensitivity, bandwidth, spectrum, EIRP or compliance.",
            "The configured 16 MS/s value is not an independently measured sample cadence; snapshots are finite bursts, not a continuous stream."]}
    for name in RECEIVERS:
        values = ratios[name]
        result["per_receiver"][name] = {"ratios_active_over_baseline": values,
            "all_directions_positive": all(value > 1 for value in values),
            "positive_pairs": sum(value > 1 for value in values), "pairs": len(values),
            "median_ratio": statistics.median(values), "minimum_ratio": min(values),
            "maximum_ratio": max(values)}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=pathlib.Path, action="append", required=True,
                        help="capture folder; repeat for counter-ordered sessions")
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    result = summarize([path.resolve() for path in args.session])
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": portable(output), "source_attribution": result["source_attribution"],
                      "per_receiver": result["per_receiver"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
