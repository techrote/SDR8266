#!/usr/bin/env python3
"""Reproduce a coarse active/baseline burst-envelope analysis from CF32 files."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import read_cf32
from sdr8266.txenvelope import analyze_envelope_groups


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_group(paths: Sequence[Path]) -> list[tuple[object, dict[str, object]]]:
    group = []
    for path in paths:
        iq, metadata = read_cf32(path)
        sidecar = path.with_suffix(path.suffix + ".json")
        if metadata.get("sample_count") != 4096:
            raise ValueError(f"expected a 4096-result capture: {path}")
        if metadata.get("estimator_window_k") != 10:
            raise ValueError(f"expected k=10 capture metadata: {path}")
        if int(metadata.get("sequence_gaps", 0)) != 0 or int(metadata.get("crc_errors", 0)) != 0:
            raise ValueError(f"capture integrity failed: {path}")
        metadata["input_file"] = path.resolve().relative_to(ROOT).as_posix()
        metadata["input_sha256"] = sha256_file(path)
        metadata["sidecar_file"] = sidecar.resolve().relative_to(ROOT).as_posix()
        metadata["sidecar_sha256"] = sha256_file(sidecar)
        group.append((iq, metadata))
    return group


def analyze(baseline_paths: Sequence[Path], active_paths: Sequence[Path]) -> dict[str, object]:
    baseline = load_group(baseline_paths)
    active = load_group(active_paths)
    result = analyze_envelope_groups(baseline, active)
    result.update({
        "mission": "SDR8266-TX-001",
        "experiment": "posthoc-fixed-toneburst-estimator-envelope",
        "receiver": "Board A RX IQ_EST 0.1.3",
        "source": "Board B TX toneburst 0.1.1, fixed channel 1 / 2412 MHz",
        "inputs": {
            "baseline": [metadata["input_file"] for _, metadata in baseline],
            "active": [metadata["input_file"] for _, metadata in active],
        },
        "limits": [
            "CF32 contains uncalibrated ESP8266 IQ_EST window means, not raw ADC samples.",
            "Estimator/AGC temporal response has not been characterized independently.",
            "No RF power, spectrum, or physical gate waveform was measured.",
        ],
    })
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="append", required=True, type=Path)
    parser.add_argument("--active", action="append", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = analyze(args.baseline, args.active)
        output = args.output if args.output.is_absolute() else ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(json.dumps({
            "result": report["result"],
            "report_file": output.resolve().relative_to(ROOT).as_posix(),
            "threshold_dimensionless": report["threshold_dimensionless"],
            "active_high_segments": [row["high_segments"] for row in report["active_captures"]],
            "rf_gate_timing_conclusion": report["rf_gate_timing_conclusion"],
        }, indent=2))
    except Exception as exc:
        print(json.dumps({"result": "FAIL", "failure": str(exc)}), file=sys.stderr)
        return 2
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
