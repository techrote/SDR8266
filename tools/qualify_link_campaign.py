#!/usr/bin/env python3
"""Generate and replay a deterministic multi-frame synthetic BPSK campaign."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.digital import HEADER, PREAMBLE, channel, encode_frame
from sdr8266.formats import write_cf32
from sdr8266.linkreplay import replay_link_capture


def _portable(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def _scenarios(seed: int) -> list[dict[str, Any]]:
    return [
        {
            "case": "positive-cfo-phase-and-timing",
            "sequence": 0x82660000,
            "payload": bytes(range(24)),
            "treatment": "normal",
            "channel": {"snr_db": 32.0, "cfo_hz": 360.0, "phase_rad": 1.1,
                        "timing_offset_samples": 3, "seed": seed},
        },
        {
            "case": "negative-cfo-low-snr",
            "sequence": 0x82660001,
            "payload": b"seeded lower-SNR payload",
            "treatment": "normal",
            "channel": {"snr_db": 18.0, "cfo_hz": -420.0, "phase_rad": -0.4,
                        "timing_offset_samples": 7, "seed": seed + 1},
        },
        {
            "case": "deep-fade-erasure",
            "sequence": 0x82660002,
            "payload": bytes((index * 17 + 3) & 0xFF for index in range(19)),
            "treatment": "erasure",
            "channel": {"snr_db": None, "cfo_hz": 0.0, "phase_rad": 0.0,
                        "timing_offset_samples": 0, "seed": seed + 2},
        },
        {
            "case": "payload-symbol-corruption",
            "sequence": 0x82660003,
            "payload": b"CRC catches this symbol flip",
            "treatment": "crc-corruption",
            "channel": {"snr_db": 35.0, "cfo_hz": 12.0, "phase_rad": 2.2,
                        "timing_offset_samples": 2, "seed": seed + 3},
        },
        {
            "case": "small-cfo-near-phase-wrap",
            "sequence": 0x82660004,
            "payload": b"small residual carrier offset",
            "treatment": "normal",
            "channel": {"snr_db": 22.0, "cfo_hz": 0.4, "phase_rad": 1.2,
                        "timing_offset_samples": 5, "seed": seed + 4},
        },
        {
            "case": "bounded-large-cfo",
            "sequence": 0x82660005,
            "payload": b"inside configured CFO search bound",
            "treatment": "normal",
            "channel": {"snr_db": 28.0, "cfo_hz": 600.0, "phase_rad": -2.0,
                        "timing_offset_samples": 6, "seed": seed + 5},
        },
    ]


def _make_received(case: dict[str, Any], sample_rate_hz: float,
                   samples_per_symbol: int) -> np.ndarray:
    tx = encode_frame(case["payload"], case["sequence"], samples_per_symbol,
                      sample_rate_hz)
    treatment = case["treatment"]
    if treatment == "erasure":
        return np.zeros(tx.size, dtype=np.complex128)
    if treatment == "crc-corruption":
        tx = tx.copy()
        payload_bit = 9
        symbol = len(PREAMBLE) * 8 + HEADER.size * 8 + payload_bit
        start = symbol * samples_per_symbol
        tx[start:start + samples_per_symbol] *= -1.0
    impairment = case["channel"]
    return channel(tx, sample_rate_hz, impairment["snr_db"], impairment["cfo_hz"],
                   impairment["phase_rad"], impairment["timing_offset_samples"],
                   impairment["seed"])


def _sequences(frames: list[dict[str, Any]]) -> dict[str, int]:
    observed = [frame["sequence"] for frame in frames if frame["frame_detected"]
                and isinstance(frame["sequence"], int)]
    gaps = duplicates = out_of_order = 0
    for previous, current in zip(observed, observed[1:]):
        delta = (current - previous) & 0xFFFFFFFF
        if delta == 0:
            duplicates += 1
        elif delta < 0x80000000:
            gaps += max(0, delta - 1)
        else:
            out_of_order += 1
    return {
        "observed_sequences": len(observed),
        "missing_sequence_count": gaps,
        "duplicate_sequence_count": duplicates,
        "out_of_order_sequence_count": out_of_order,
    }


def run_campaign(output_dir: Path, receipt_path: Path, sample_rate_hz: float = 24000.0,
                 samples_per_symbol: int = 8, seed: int = 8266) -> dict[str, Any]:
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample rate must be positive and finite")
    if (not isinstance(samples_per_symbol, int) or isinstance(samples_per_symbol, bool)
            or not 2 <= samples_per_symbol <= 128):
        raise ValueError("samples per symbol must be an integer in 2..128")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")

    output_dir.mkdir(parents=True, exist_ok=True)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    frames: list[dict[str, Any]] = []
    for index, case in enumerate(_scenarios(seed)):
        sequence = case["sequence"]
        capture = _make_received(case, sample_rate_hz, samples_per_symbol)
        capture_path = output_dir / f"frame-{index:02d}-seq-{sequence:08x}.cf32"
        sidecar_path = capture_path.with_suffix(capture_path.suffix + ".json")
        replay_path = capture_path.with_suffix(capture_path.suffix + ".replay.json")
        payload_hash = hashlib.sha256(case["payload"]).hexdigest()
        channel_metadata = dict(case["channel"])
        write_cf32(capture_path, capture, sample_rate_hz, {
            "capture_mode": "synthetic-bpsk-link-campaign",
            "claim_class": "DERIVED/SIMULATED",
            "case": case["case"],
            "sequence": sequence,
            "payload_bytes": len(case["payload"]),
            "payload_sha256": payload_hash,
            "treatment": case["treatment"],
            "channel": channel_metadata,
            "gap_count": 0,
            "dropped_samples": 0,
            "rf_or_hardware_used": False,
        })
        replay = replay_link_capture(
            capture_path,
            samples_per_symbol=samples_per_symbol,
            expected_payload=case["payload"],
            expected_sequence=sequence,
        )

        treatment = case["treatment"]
        if treatment == "normal":
            expected_observation = (replay["result"] == "PASS" and replay["crc_valid"]
                                    and replay["payload_length_matches"]
                                    and replay["payload_ber"] == 0.0)
        elif treatment == "erasure":
            expected_observation = (not replay["frame_detected"] and not replay["crc_valid"]
                                    and replay["payload_bits_unavailable"]
                                    == len(case["payload"]) * 8)
        else:
            expected_observation = (replay["frame_detected"] and replay["sequence_matches"]
                                    and not replay["crc_valid"]
                                    and replay["payload_bit_denominator"] == 0
                                    and replay["payload_bits_unavailable"]
                                    == len(case["payload"]) * 8)

        replay["case"] = case["case"]
        replay["treatment"] = treatment
        replay["expected_observation_matched"] = bool(expected_observation)
        replay["channel"] = channel_metadata
        replay["replay_receipt_file"] = _portable(replay_path)
        replay_path.write_text(json.dumps(replay, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8")
        frames.append({
            "case": case["case"],
            "treatment": treatment,
            "sequence_expected": sequence,
            "payload_bytes_expected": len(case["payload"]),
            "payload_sha256_expected": payload_hash,
            "expected_observation_matched": bool(expected_observation),
            "frame_detected": replay["frame_detected"],
            "sequence": replay["sequence"],
            "sequence_matches": replay["sequence_matches"],
            "crc_valid": replay["crc_valid"],
            "payload_matches": replay["expected_payload_matches"],
            "payload_bit_errors": replay["payload_bit_errors"],
            "payload_bit_denominator": replay["payload_bit_denominator"],
            "payload_bits_unavailable": replay["payload_bits_unavailable"],
            "frame_sample_offset": replay["frame_sample_offset"],
            "estimated_cfo_hz": replay["estimated_cfo_hz"],
            "host_decode_latency_s": replay["host_decode_latency_s"],
            "capture_file": _portable(capture_path),
            "capture_sha256": hashlib.sha256(capture_path.read_bytes()).hexdigest(),
            "metadata_file": _portable(sidecar_path),
            "metadata_sha256": hashlib.sha256(sidecar_path.read_bytes()).hexdigest(),
            "replay_receipt_file": _portable(replay_path),
            "replay_receipt_sha256": hashlib.sha256(replay_path.read_bytes()).hexdigest(),
            "sample_count": int(capture.size),
            "capture_duration_s": float(capture.size / sample_rate_hz),
            "channel": channel_metadata,
        })

    sequence_stats = _sequences(frames)
    frame_count = len(frames)
    detected_count = sum(bool(frame["frame_detected"]) for frame in frames)
    crc_valid_count = sum(bool(frame["crc_valid"]) for frame in frames)
    errors = sum(not bool(frame["expected_observation_matched"]) for frame in frames)
    bit_errors = sum(int(frame["payload_bit_errors"] or 0) for frame in frames)
    bit_denominator = sum(int(frame["payload_bit_denominator"] or 0) for frame in frames)
    unavailable_bits = sum(int(frame["payload_bits_unavailable"] or 0) for frame in frames)
    offered_bits = sum(frame["payload_bytes_expected"] * 8 for frame in frames)
    delivered_bits = sum(
        frame["payload_bytes_expected"] * 8
        for frame in frames if frame["crc_valid"] and frame["payload_matches"]
    )
    total_duration_s = sum(float(frame["capture_duration_s"]) for frame in frames)
    intentional_erasure_count = sum(frame["treatment"] == "erasure" for frame in frames)
    intentional_crc_failure_count = sum(
        frame["treatment"] == "crc-corruption" for frame in frames
    )
    all_expected = all(frame["expected_observation_matched"] for frame in frames)
    sequence_accounting_pass = (
        sequence_stats["missing_sequence_count"] == intentional_erasure_count
        and sequence_stats["duplicate_sequence_count"] == 0
        and sequence_stats["out_of_order_sequence_count"] == 0
    )
    result = "PASS" if all_expected and sequence_accounting_pass else "FAIL"
    report: dict[str, Any] = {
        "schema": "sdr8266-link-campaign-v1",
        "mission": "SDR8266-LINK-001",
        "result": result,
        "claim_class": "NATIVE-EXECUTED / DERIVED-SIMULATED",
        "rf_or_hardware_used": False,
        "configuration": {
            "sample_rate_hz": sample_rate_hz,
            "samples_per_symbol": samples_per_symbol,
            "max_cfo_cycles_per_symbol": 0.25,
            "seed": seed,
            "frame_count": frame_count,
        },
        "accounting": {
            "frames_expected": frame_count,
            "frames_detected": detected_count,
            "frames_crc_valid": crc_valid_count,
            "frames_failed_or_intentionally_erased": frame_count - crc_valid_count,
            "expected_classification_mismatches": errors,
            "intentional_erasures": intentional_erasure_count,
            "intentional_crc_failures": intentional_crc_failure_count,
            "frame_detection_rate": detected_count / frame_count,
            "crc_valid_frame_rate": crc_valid_count / frame_count,
            "frame_error_rate": (frame_count - crc_valid_count) / frame_count,
            **sequence_stats,
            "payload_bits_offered": offered_bits,
            "payload_bit_errors_on_crc_valid_comparisons": bit_errors,
            "payload_bit_denominator_on_crc_valid_comparisons": bit_denominator,
            "payload_ber_on_crc_valid_comparisons": (
                bit_errors / bit_denominator if bit_denominator else None
            ),
            "payload_bits_unavailable_for_ber": unavailable_bits,
            "offered_payload_rate_bps_over_capture_slots": offered_bits / total_duration_s,
            "crc_valid_payload_goodput_bps_over_capture_slots": delivered_bits / total_duration_s,
            "aggregate_capture_duration_s": total_duration_s,
            "host_decode_latency_s_total": sum(
                float(frame["host_decode_latency_s"]) for frame in frames
            ),
        },
        "gates": {
            "expected_normal_frames_decode_exactly": all(
                frame["expected_observation_matched"]
                for frame in frames if frame["treatment"] == "normal"
            ),
            "intentional_erasure_is_not_counted_as_bit_errors": all(
                frame["expected_observation_matched"]
                for frame in frames if frame["treatment"] == "erasure"
            ),
            "intentional_crc_failure_is_detected_and_unavailable": all(
                frame["expected_observation_matched"]
                for frame in frames if frame["treatment"] == "crc-corruption"
            ),
            "sequence_gap_and_integrity_counters_match_treatments": sequence_accounting_pass,
        },
        "frames": frames,
        "scope": (
            "Six separate synthetic CF32 frame captures exercise noise, positive and negative CFO, "
            "phase, timing offsets, one whole-frame erasure and one CRC-detected symbol corruption. "
            "Frames are replayed individually and then aggregated by sequence; no continuous-stream "
            "synchronizer or physical link is qualified. BER is conditional on CRC-valid payload bits; "
            "erased and CRC-failed bits are reported as unavailable. Throughput is calculated over "
            "synthetic frame capture slots, and decode latency is host execution time, not RF latency."
        ),
    }
    receipt_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "research" / "fixtures" / "link-campaign")
    parser.add_argument("--receipt", type=Path,
                        default=ROOT / "evidence" / "offline" / "link-campaign.json")
    parser.add_argument("--sample-rate", type=float, default=24000.0)
    parser.add_argument("--sps", type=int, default=8)
    parser.add_argument("--seed", type=int, default=8266)
    args = parser.parse_args()
    report = run_campaign(args.output_dir, args.receipt, args.sample_rate, args.sps,
                          args.seed)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
