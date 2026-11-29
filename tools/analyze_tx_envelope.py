#!/usr/bin/env python3
"""Reproduce a coarse active/baseline burst-envelope analysis from CF32 files."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Sequence

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import read_cf32
from sdr8266.txenvelope import analyze_e4_envelope_groups, analyze_envelope_groups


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
        if int(metadata.get("sample_count", 0)) < 1:
            raise ValueError(f"capture sample count must be positive: {path}")
        window_k = metadata.get("estimator_window_k")
        if not isinstance(window_k, int) or not 8 <= window_k <= 12:
            raise ValueError(f"capture must include valid estimator window k metadata: {path}")
        if int(metadata.get("sequence_gaps", 0)) != 0 or int(metadata.get("crc_errors", 0)) != 0:
            raise ValueError(f"capture integrity failed: {path}")
        metadata["input_file"] = path.resolve().relative_to(ROOT).as_posix()
        metadata["input_sha256"] = sha256_file(path)
        metadata["sidecar_file"] = sidecar.resolve().relative_to(ROOT).as_posix()
        metadata["sidecar_sha256"] = sha256_file(sidecar)
        group.append((iq, metadata))
    return group


def load_e4_group(
    iq_group: Sequence[tuple[object, dict[str, object]]],
) -> list[tuple[object, dict[str, object]]]:
    group = []
    for _, iq_metadata in iq_group:
        iq_path = ROOT / str(iq_metadata["input_file"])
        e4_path = iq_path.with_suffix(".e4u32")
        sidecar = e4_path.with_suffix(e4_path.suffix + ".json")
        if not e4_path.is_file() or not sidecar.is_file():
            raise ValueError(f"paired E4 series or metadata is missing: {e4_path}")
        raw = e4_path.read_bytes()
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        samples = np.frombuffer(raw, dtype="<u4").copy()
        if metadata.get("format") != "SDR8266-E4U32-v1":
            raise ValueError(f"unsupported E4 format: {e4_path}")
        if metadata.get("endianness") != "little" or metadata.get("raw_file") != e4_path.name:
            raise ValueError(f"E4 byte order or filename metadata mismatch: {e4_path}")
        if not samples.size or metadata.get("sample_count") != int(samples.size):
            raise ValueError(f"E4 sample count mismatch: {e4_path}")
        if metadata.get("paired_iq_file") != iq_path.name:
            raise ValueError(f"E4 series does not identify paired CF32 file: {e4_path}")
        if metadata.get("raw_sha256") != hashlib.sha256(raw).hexdigest():
            raise ValueError(f"E4 raw SHA-256 mismatch: {e4_path}")
        stride = int(metadata.get("iq_sample_stride", 0))
        source_count = int(metadata.get("raw_acquisition_sample_count", 0))
        if stride < 1 or source_count != samples.size * stride:
            raise ValueError(f"E4 source count/stride mismatch: {e4_path}")
        for field in ("device_alias", "estimator_window_k", "sample_decimation",
                      "requested_pll_offset_units"):
            if metadata.get(field) != iq_metadata.get(field):
                raise ValueError(f"E4 and CF32 {field} values do not match: {e4_path}")
        sample_rate = float(metadata["e4_sample_rate_hz_derived"])
        iq_rate = float(iq_metadata["sample_rate_hz"])
        if not np.isfinite(sample_rate) or sample_rate <= 0:
            raise ValueError(f"E4 derived sample rate is invalid: {e4_path}")
        if not np.isclose(sample_rate * stride, iq_rate, rtol=1e-6, atol=1e-6):
            raise ValueError(f"E4 cadence does not match paired CF32 cadence: {e4_path}")
        metadata["sample_rate_hz_derived"] = sample_rate
        metadata["sample_stride"] = stride
        metadata["capture_mode"] = iq_metadata.get("capture_mode")
        metadata["claim_class"] = iq_metadata.get("claim_class")
        metadata["input_file"] = e4_path.resolve().relative_to(ROOT).as_posix()
        metadata["sidecar_file"] = sidecar.resolve().relative_to(ROOT).as_posix()
        metadata["raw_sha256_verified"] = metadata["raw_sha256"]
        metadata["sidecar_sha256_verified"] = hashlib.sha256(sidecar.read_bytes()).hexdigest()
        group.append((samples, metadata))
    return group


def analyze(baseline_paths: Sequence[Path], active_paths: Sequence[Path]) -> dict[str, object]:
    baseline = load_group(baseline_paths)
    active = load_group(active_paths)
    all_metadata = [metadata for _, metadata in baseline + active]
    for field in ("sample_count", "estimator_window_k", "sample_decimation"):
        values = {metadata.get(field) for metadata in all_metadata}
        if len(values) != 1:
            raise ValueError(f"baseline and active captures must share {field}")
    receiver_identities = {
        (metadata.get("device_alias"),
         (metadata.get("firmware") or {}).get("firmware"),
         (metadata.get("firmware") or {}).get("version"))
        for metadata in all_metadata
    }
    if len(receiver_identities) != 1:
        raise ValueError("baseline and active captures must use the same receiver identity")
    device_alias, firmware_name, firmware_version = next(iter(receiver_identities))
    receiver_firmware = all_metadata[0].get("firmware") or {}
    source_labels = sorted({str(metadata.get("owned_source_label", "")) for _, metadata in active})
    source_labels = [label for label in source_labels if label]
    result = analyze_envelope_groups(baseline, active)
    all_iq_paths = [Path(str(metadata["input_file"]))
                    for _, metadata in baseline + active]
    e4_paths = [ROOT / path.with_suffix(".e4u32") for path in all_iq_paths]
    e4_sidecars = [path.with_suffix(path.suffix + ".json") for path in e4_paths]
    e4_presence = [path.is_file() and sidecar.is_file()
                   for path, sidecar in zip(e4_paths, e4_sidecars)]
    e4_any_present = [path.exists() or sidecar.exists()
                      for path, sidecar in zip(e4_paths, e4_sidecars)]
    if any(e4_any_present) and not all(e4_presence):
        raise ValueError("E4 series must be present for every baseline and active CF32 capture")
    if all(e4_presence):
        e4_baseline = load_e4_group(baseline)
        e4_active = load_e4_group(active)
        e4_result = analyze_e4_envelope_groups(e4_baseline, e4_active)
        result["e4_envelope_analysis"] = e4_result
        result["e4_inputs"] = {
            "baseline": [metadata["input_file"] for _, metadata in e4_baseline],
            "active": [metadata["input_file"] for _, metadata in e4_active],
        }
    else:
        result["e4_envelope_analysis"] = None
    result.update({
        "mission": "SDR8266-TX-001",
        "experiment": "posthoc-fixed-toneburst-estimator-envelope",
        "receiver": {
            "device_alias": device_alias,
            "firmware": firmware_name,
            "version": firmware_version,
            "chip": receiver_firmware.get("chip"),
            "cpu_mhz": receiver_firmware.get("cpu_mhz"),
        },
        "source_descriptions": source_labels,
        "capture_configuration": {
            "sample_count": all_metadata[0].get("sample_count"),
            "estimator_window_k": all_metadata[0].get("estimator_window_k"),
            "sample_decimation": all_metadata[0].get("sample_decimation"),
        },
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
            "e4_result": ((report["e4_envelope_analysis"] or {}).get("result")),
            "e4_active_high_segments": [
                row["high_segments"] for row in
                (report["e4_envelope_analysis"] or {}).get("active_captures", [])
            ],
            "rf_gate_timing_conclusion": report["rf_gate_timing_conclusion"],
        }, indent=2))
    except Exception as exc:
        print(json.dumps({"result": "FAIL", "failure": str(exc)}), file=sys.stderr)
        return 2
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
