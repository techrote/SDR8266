#!/usr/bin/env python3
"""Replay training-only complex ASK decoding on the fixed 2026-11-29 matrix."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.ask import get_ask_frame_profile  # noqa: E402
from sdr8266.askiq import analyze_link_receipt  # noqa: E402
from sdr8266.askiq_train import decode_complex_ask_training  # noqa: E402
from sdr8266.askreplay import replay_ask_capture  # noqa: E402
from sdr8266.formats import read_cf32  # noqa: E402


DEFAULT_MATRIX = Path(
    "evidence/physical/link/ask-profile-matrix-20261129T2210Z.analysis.json"
)
EXPECTED_RUN_PREFIX = "ask-profile-matrix-20261129T2210Z"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _repo_file(value: Any, parent: Path, description: str) -> Path:
    if not isinstance(value, str):
        raise ValueError(f"{description} must be a path string")
    path = (ROOT / value).resolve()
    if path != ROOT and ROOT not in path.parents:
        raise ValueError(f"{description} escapes the repository")
    if path.parent != parent:
        raise ValueError(f"{description} must remain beside its pair receipt")
    return path


def _load_capture(capture_path: Path, expected_sha256: str,
                  profile_id: int) -> tuple[dict[str, Any], Any, dict[str, Any]]:
    if _sha256(capture_path).lower() != expected_sha256.lower():
        raise ValueError(f"capture receipt hash mismatch: {capture_path.name}")
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    if capture.get("claim_class") != "PHYSICAL":
        raise ValueError(f"capture is not marked PHYSICAL: {capture_path.name}")
    replay = replay_ask_capture(capture_path, expected_profile_id=profile_id)
    if replay.get("capture_integrity") != "PASS" or replay.get("hardware_accessed") is not False:
        raise ValueError(f"hash-checked physical replay failed: {capture_path.name}")

    cf32_name = capture.get("complex_file")
    cf32_hash = capture.get("complex_sha256")
    metadata_name = capture.get("metadata_file")
    metadata_hash = capture.get("metadata_sha256")
    if not isinstance(cf32_name, str) or Path(cf32_name).name != cf32_name:
        raise ValueError("CF32 filename must be a local basename")
    if not isinstance(metadata_name, str) or Path(metadata_name).name != metadata_name:
        raise ValueError("CF32 metadata filename must be a local basename")
    cf32_path = capture_path.parent / cf32_name
    metadata_path = capture_path.parent / metadata_name
    if _sha256(cf32_path).lower() != str(cf32_hash).lower():
        raise ValueError(f"CF32 hash mismatch: {cf32_path.name}")
    if _sha256(metadata_path).lower() != str(metadata_hash).lower():
        raise ValueError(f"CF32 metadata hash mismatch: {metadata_path.name}")
    iq, metadata = read_cf32(cf32_path)
    if iq.size != capture.get("received_samples"):
        raise ValueError(f"CF32 sample count differs from capture receipt: {capture_path.name}")
    measured_rate = capture.get("measurements", {}).get("sample_rate_hz_observed_median")
    if measured_rate is None or float(metadata["sample_rate_hz"]) != float(measured_rate):
        raise ValueError(f"CF32 cadence metadata differs from capture receipt: {capture_path.name}")
    return capture, iq, replay


def _load_matrix(matrix_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if matrix_path.name != f"{EXPECTED_RUN_PREFIX}.analysis.json":
        raise ValueError(f"expected the retained {EXPECTED_RUN_PREFIX} analysis receipt")
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    if (matrix.get("claim_class") != "DERIVED-PHYSICAL-REPLAY"
            or matrix.get("result") != "PASS"
            or matrix.get("capture_integrity_result") != "PASS"
            or matrix.get("run_prefix") != EXPECTED_RUN_PREFIX
            or matrix.get("capture_count") != 18
            or matrix.get("unique_capture_receipts") != 18):
        raise ValueError("retained ASK matrix does not have the expected integrity-passed schema")
    trials = matrix.get("trials")
    if not isinstance(trials, list) or len(trials) != 9:
        raise ValueError("retained ASK matrix must contain exactly nine active/off trials")
    observed = {(trial.get("block_index"), trial.get("frame_profile_id")) for trial in trials}
    if observed != {(block, profile) for block in range(1, 4) for profile in range(3)}:
        raise ValueError("retained matrix is missing or duplicates a block/profile cell")
    return matrix, trials


def replay_matrix(matrix_path: Path) -> dict[str, Any]:
    matrix_path = matrix_path.resolve()
    if matrix_path != ROOT and ROOT not in matrix_path.parents:
        raise ValueError("matrix receipt must be inside the repository")
    matrix, trials = _load_matrix(matrix_path)
    prereg_path = (ROOT / matrix["preregistration_file"]).resolve()
    if prereg_path.parent != matrix_path.parent:
        raise ValueError("preregistration receipt must remain beside the matrix receipt")
    if _sha256(prereg_path).lower() != str(matrix["preregistration_sha256"]).lower():
        raise ValueError("matrix preregistration hash mismatch")

    outputs: list[dict[str, Any]] = []
    active_exact = baseline_exact = active_crc = baseline_crc = 0
    capture_paths: set[str] = set()
    for trial in trials:
        profile_id = trial.get("frame_profile_id")
        expected_frame = get_ask_frame_profile(profile_id)
        pair_path = (ROOT / trial["aggregate_receipt"]).resolve()
        if pair_path.parent != matrix_path.parent:
            raise ValueError("pair receipt must remain beside the matrix receipt")
        if _sha256(pair_path).lower() != str(trial.get("aggregate_sha256")).lower():
            raise ValueError(f"pair receipt hash mismatch: {pair_path.name}")
        pair = json.loads(pair_path.read_text(encoding="utf-8"))
        if (pair.get("claim_class") != "PHYSICAL"
                or pair.get("frame_profile_id") != profile_id
                or pair.get("result") != "PASS"
                or pair.get("receiver_capture_integrity") != "PASS"
                or pair.get("source_shutdown_checks") != "PASS"):
            raise ValueError(f"physical pair receipt failed its bound checks: {pair_path.name}")
        if len(pair.get("active_captures", [])) != 1 or len(pair.get("baseline_captures", [])) != 1:
            raise ValueError("each trial must link exactly one active and one baseline capture")

        # Independently rerun the repository's established hash/replay checker
        # before applying the new decoder.
        integrity = analyze_link_receipt(pair_path)
        if integrity.get("result") != "PASS" or integrity.get("pair_count") != 1:
            raise ValueError(f"established pair replay failed: {pair_path.name}")

        captures = trial.get("captures", {})
        if (not isinstance(captures, dict)
                or captures.get("active", {}).get("capture_integrity") != "PASS"
                or captures.get("baseline", {}).get("capture_integrity") != "PASS"
                or captures.get("baseline", {}).get("receiver_radio_off") is not True
                or trial.get("source_shutdown") != "PASS"):
            raise ValueError(f"aggregate capture/source status is not passed: {pair_path.name}")
        active_path = _repo_file(
            pair["active_captures"][0], pair_path.parent, "active capture receipt",
        )
        baseline_path = _repo_file(
            pair["baseline_captures"][0], pair_path.parent, "baseline capture receipt",
        )
        active_rel = str(captures["active"].get("capture_receipt", "")).replace("\\", "/")
        baseline_rel = str(captures["baseline"].get("capture_receipt", "")).replace("\\", "/")
        if (active_path.relative_to(ROOT).as_posix() != active_rel
                or baseline_path.relative_to(ROOT).as_posix() != baseline_rel):
            raise ValueError("pair and matrix capture bindings disagree")
        active_info = captures["active"]
        baseline_info = captures["baseline"]
        active_capture, active_iq, active_replay = _load_capture(
            active_path, active_info["capture_receipt_sha256"], profile_id,
        )
        baseline_capture, baseline_iq, baseline_replay = _load_capture(
            baseline_path, baseline_info["capture_receipt_sha256"], profile_id,
        )
        if active_capture.get("device_alias") != baseline_capture.get("device_alias"):
            raise ValueError("matched pair does not use the same receiver alias")
        active_rate = float(active_capture["measurements"]["sample_rate_hz_observed_median"])
        baseline_rate = float(baseline_capture["measurements"]["sample_rate_hz_observed_median"])
        active_result = decode_complex_ask_training(
            active_iq, active_rate, baseline_iq=baseline_iq,
            expected_frame=expected_frame,
        )
        baseline_result = decode_complex_ask_training(
            baseline_iq, baseline_rate, baseline_iq=baseline_iq,
            expected_frame=expected_frame,
        )
        expected_hex = expected_frame.hex()
        active_match = active_result.get("decoded_bytes") == expected_hex
        baseline_match = baseline_result.get("decoded_bytes") == expected_hex
        active_exact += int(active_match)
        baseline_exact += int(baseline_match)
        active_crc += int(active_result.get("crc_valid") is True)
        baseline_crc += int(baseline_result.get("crc_valid") is True)
        capture_paths.update((active_path.as_posix(), baseline_path.as_posix()))
        outputs.append({
            "label": f"block{trial['block_index']:02d}-profile{profile_id}",
            "profile_id": profile_id,
            "profile_name": trial.get("frame_profile_name"),
            "expected_frame_hex": expected_hex,
            "active_capture": active_path.relative_to(ROOT).as_posix(),
            "active_capture_sha256": _sha256(active_path),
            "active_capture_integrity": active_replay.get("capture_integrity"),
            "active_existing_e4_result": active_replay.get("all_decodes", {}).get(
                "e4_raw_register", {},
            ).get("result"),
            "active_existing_cf32_magnitude_result": active_replay.get("all_decodes", {}).get(
                "complex_iq_magnitude", {},
            ).get("result"),
            "active_training_decoder": active_result,
            "active_exact_profile_crc": bool(active_match),
            "baseline_capture": baseline_path.relative_to(ROOT).as_posix(),
            "baseline_capture_sha256": _sha256(baseline_path),
            "baseline_capture_integrity": baseline_replay.get("capture_integrity"),
            "baseline_existing_e4_result": baseline_replay.get("all_decodes", {}).get(
                "e4_raw_register", {},
            ).get("result"),
            "baseline_existing_cf32_magnitude_result": baseline_replay.get("all_decodes", {}).get(
                "complex_iq_magnitude", {},
            ).get("result"),
            "baseline_training_decoder": baseline_result,
            "baseline_exact_profile_crc": bool(baseline_match),
        })

    return {
        "mission": "SDR8266-ASKIQ-TRAIN-001",
        "schema": "sdr8266-askiq-training-replay-v1",
        "claim_class": "DERIVED-PHYSICAL-REPLAY",
        "hardware_accessed": False,
        "capture_integrity": "PASS",
        "matrix_receipt": matrix_path.relative_to(ROOT).as_posix(),
        "matrix_receipt_sha256": _sha256(matrix_path),
        "matrix_replay_capture_hash_chain_sha256": matrix.get("replay_capture_hash_chain_sha256"),
        "preregistration_receipt": prereg_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _sha256(prereg_path),
        "pair_count": len(outputs),
        "unique_capture_receipts": len(capture_paths),
        "decoder_search": {
            "training_bytes_hex": "55d3",
            "training_symbols": 16,
            "held_out_symbols": 24,
            "period_search": "121 points across nominal ±3%; integer start sample scan",
            "phase_fit": "quadratic phase fit from training mark-symbol means only",
            "threshold_and_complex_direction": "training symbols only",
            "payload_used_for_fit": False,
        },
        "disposition": {
            "active_crc_valid": f"{active_crc}/{len(outputs)}",
            "active_exact_profile_crc": f"{active_exact}/{len(outputs)}",
            "baseline_crc_valid": f"{baseline_crc}/{len(outputs)}",
            "baseline_exact_profile_crc": f"{baseline_exact}/{len(outputs)}",
            "all_active_exact": active_exact == len(outputs),
            "no_baseline_exact": baseline_exact == 0,
            "interpretation": (
                "Offline replay of a pre-existing physical matrix; these counts do not "
                "independently establish source attribution or general IQ_EST semantics."
            ),
        },
        "pairs": outputs,
        "limitations": [
            "IQ_EST codes are windowed estimator outputs, not established raw ADC samples.",
            "The baseline complex mean is used as a paired DC estimate.",
            "The quadratic phase model is estimated from training marks and extrapolated over the held-out frame tail.",
            "CRC-valid searches across many candidate starts can yield false positives; exact-profile controls and training-gate diagnostics are preserved per pair.",
            "This retrospective corpus was not reserved as a held-out confirmation set for a new physical experiment.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-analysis", type=Path, default=ROOT / DEFAULT_MATRIX,
                        help="hash-linked nine-pair 2026-11-29 analysis receipt")
    args = parser.parse_args()
    matrix = args.matrix_analysis if args.matrix_analysis.is_absolute() else ROOT / args.matrix_analysis
    try:
        result = replay_matrix(matrix)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"offline replay failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
