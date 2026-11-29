#!/usr/bin/env python3
"""Generate and qualify deterministic synthetic ASK frame-profile captures."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.ask import (
    ASK_FRAME_PROFILE_NAMES,
    ASK_FRAME_PROFILES,
    FIXED_FRAME,
    decode_ask_frame,
    synthesize_ask_capture,
)
from sdr8266.formats import write_cf32


def _portable(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def run(output_dir: Path, receipt_path: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    sample_rate_hz = 35_700.0
    bad_crc = FIXED_FRAME[:-1] + bytes((FIXED_FRAME[-1] ^ 0x80,))
    one_sync_bit_error = bytes((FIXED_FRAME[0], FIXED_FRAME[1] ^ 0x01, *FIXED_FRAME[2:]))
    rng = np.random.default_rng(8266)
    cases = [
        {
            "name": "nominal-fixed-frame",
            "profile_id": 0,
            "frame": ASK_FRAME_PROFILES[0],
            "expected_frame": ASK_FRAME_PROFILES[0],
            "iq": synthesize_ask_capture(
                sample_rate_hz, frame=ASK_FRAME_PROFILES[0], frame_start_s=0.004, carrier_hz=7200.0,
                phase_rad=0.7, noise_rms=0.006, seed=8266,
            ),
            "expected": "fixed-frame-pass",
        },
        {
            "name": "fixed-profile-1-sequence-2-payload-3c",
            "profile_id": 1,
            "frame": ASK_FRAME_PROFILES[1],
            "expected_frame": ASK_FRAME_PROFILES[1],
            "iq": synthesize_ask_capture(
                sample_rate_hz, frame=ASK_FRAME_PROFILES[1], noise_rms=0.005, seed=8270,
            ),
            "expected": "fixed-frame-pass",
        },
        {
            "name": "fixed-profile-2-sequence-3-payload-96",
            "profile_id": 2,
            "frame": ASK_FRAME_PROFILES[2],
            "expected_frame": ASK_FRAME_PROFILES[2],
            "iq": synthesize_ask_capture(
                sample_rate_hz, frame=ASK_FRAME_PROFILES[2], noise_rms=0.005, seed=8271,
            ),
            "expected": "fixed-frame-pass",
        },
        {
            "name": "clock-offset-negative-carrier",
            "profile_id": 0,
            "frame": FIXED_FRAME,
            "expected_frame": FIXED_FRAME,
            "iq": synthesize_ask_capture(
                sample_rate_hz, frame=FIXED_FRAME, frame_start_s=0.003, symbol_duration_s=0.03060,
                carrier_hz=-11_000.0, phase_rad=-1.3, noise_rms=0.010, seed=8267,
            ),
            "expected": "fixed-frame-pass",
        },
        {
            "name": "crc-corrupted",
            "profile_id": 0,
            "frame": bad_crc,
            "expected_frame": FIXED_FRAME,
            "iq": synthesize_ask_capture(
                sample_rate_hz, frame=bad_crc, noise_rms=0.001, seed=8268,
            ),
            "expected": "crc-rejected",
        },
        {
            "name": "one-sync-bit-error-exact-profile-and-crc",
            "profile_id": 0,
            "frame": one_sync_bit_error,
            "expected_frame": FIXED_FRAME,
            "iq": synthesize_ask_capture(
                sample_rate_hz, frame=one_sync_bit_error, noise_rms=0.0005, seed=8273,
            ),
            "expected": "one-sync-error-pass",
        },
        {
            "name": "crc-valid-wrong-profile",
            "profile_id": 1,
            "frame": ASK_FRAME_PROFILES[1],
            "expected_frame": ASK_FRAME_PROFILES[0],
            "iq": synthesize_ask_capture(
                sample_rate_hz, frame=ASK_FRAME_PROFILES[1], noise_rms=0.001, seed=8272,
            ),
            "expected": "crc-valid-profile-mismatch",
        },
        {
            "name": "truncated-before-frame-end",
            "profile_id": 0,
            "frame": FIXED_FRAME,
            "expected_frame": FIXED_FRAME,
            "iq": synthesize_ask_capture(
                sample_rate_hz, sample_count=2200, noise_rms=0.001, seed=8269,
            ),
            "expected": "incomplete-not-pass",
        },
        {
            "name": "noise-only-baseline",
            "profile_id": 0,
            "frame": FIXED_FRAME,
            "expected_frame": FIXED_FRAME,
            "iq": (rng.normal(0.0, 0.0005, 4096)
                   + 1j * rng.normal(0.0, 0.0005, 4096)),
            "expected": "no-valid-frame",
        },
    ]

    results: list[dict[str, Any]] = []
    for case in cases:
        capture_path = output_dir / f"{case['name']}.cf32"
        metadata_path = capture_path.with_suffix(capture_path.suffix + ".json")
        write_cf32(capture_path, case["iq"], sample_rate_hz, {
            "capture_mode": "synthetic-fixed-ask-frame-profile",
            "claim_class": "DERIVED/SIMULATED",
            "case": case["name"],
            "frame_profile_id": case["profile_id"],
            "frame_profile_name": ASK_FRAME_PROFILE_NAMES[case["profile_id"]],
            "transmitted_frame_hex": case["frame"].hex(),
            "expected_frame_hex": case["expected_frame"].hex(),
            "gap_count": 0,
            "dropped_samples": 0,
            "rf_hardware_used": False,
        })
        start = time.perf_counter()
        decoded = decode_ask_frame(
            case["iq"], sample_rate_hz, expected_frame=case["expected_frame"],
        )
        decoded["host_decode_latency_s"] = time.perf_counter() - start
        expected = case["expected"]
        if expected == "fixed-frame-pass":
            matched = (decoded["result"] == "PASS"
                       and decoded["decoded_bytes"] == case["frame"][1:].hex())
        elif expected == "crc-rejected":
            matched = decoded["result"] != "PASS" and not decoded["crc_valid"]
        elif expected == "crc-valid-profile-mismatch":
            matched = (decoded["result"] == "INCONCLUSIVE" and decoded["crc_valid"]
                       and not decoded["expected_frame_match"])
        elif expected == "one-sync-error-pass":
            matched = (decoded["result"] == "PASS" and decoded["crc_valid"]
                       and decoded["expected_frame_match"] and decoded["sync_errors"] == 1)
        elif expected == "incomplete-not-pass":
            matched = decoded["result"] != "PASS"
        else:
            matched = decoded["result"] != "PASS" and not decoded["crc_valid"]
        results.append({
            "case": case["name"],
            "expected_observation": expected,
            "expected_observation_matched": bool(matched),
            "decoder": decoded,
            "sample_count": int(case["iq"].size),
            "capture_duration_s": float(case["iq"].size / sample_rate_hz),
            "capture_file": _portable(capture_path),
            "capture_sha256": hashlib.sha256(capture_path.read_bytes()).hexdigest(),
            "metadata_file": _portable(metadata_path),
            "metadata_sha256": hashlib.sha256(metadata_path.read_bytes()).hexdigest(),
        })

    receipt = {
        "schema": "sdr8266-fixed-ask-frame-profile-qualification-v1",
        "claim_class": "DERIVED/SIMULATED",
        "result": "PASS" if all(row["expected_observation_matched"] for row in results) else "FAIL",
        "fixed_frame_hex": FIXED_FRAME.hex(),
        "profile_frames": {str(key): value.hex() for key, value in ASK_FRAME_PROFILES.items()},
        "sample_rate_hz": sample_rate_hz,
        "cases": results,
        "scope": (
            "All data are deterministic synthetic complex samples. This qualifies the host-side "
            "fixed ASK/OOK-envelope decoder, profile identity and CRC behavior only; it is not physical RF evidence."
        ),
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    receipt["receipt_file"] = _portable(receipt_path)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist" / "ask-frame")
    parser.add_argument("--receipt", type=Path, default=ROOT / "dist" / "ask-frame-qualification.json")
    args = parser.parse_args()
    receipt = run(args.output_dir, args.receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
