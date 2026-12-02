"""Format-agnostic inspection of validated RAW32 transport words."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
from typing import Any, Sequence

from .rawburst_replay import read_raw32

MAX_CAPTURE_COUNT = 64


def _read_validated_words(path: Path) -> tuple[list[int], dict[str, Any], str]:
    """Validate the normal RAW32 receipt, then read the exact transported words.

    The replay reader verifies the capture sidecar, payload length, CRC, digest,
    and target-reported radio-off gate. Re-reading the small finite payload is
    intentional: the inspector needs opaque 32-bit words rather than the
    signed-lane replay values. Hashing again prevents a file change between the
    validation read and this word-preserving read from entering the report.
    """
    _iq, metadata = read_raw32(path)
    payload = path.read_bytes()
    payload_sha256 = hashlib.sha256(payload).hexdigest().upper()
    if payload_sha256 != metadata.get("source_payload_sha256"):
        raise ValueError("RAW32 payload changed after validated replay read")
    if len(payload) % 4:
        raise ValueError("RAW32 payload does not contain complete 32-bit words")
    words = [word[0] for word in struct.iter_unpack("<I", payload)]
    if len(words) != metadata.get("sample_count"):
        raise ValueError("RAW32 word count changed after validated replay read")

    receipt_path = Path(f"{path}.capture.json")
    receipt_bytes = receipt_path.read_bytes()
    try:
        receipt = json.loads(receipt_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("RAW32 capture receipt changed after validated replay read") from exc
    if receipt != metadata.get("source_capture_receipt"):
        raise ValueError("RAW32 capture receipt changed after validated replay read")
    receipt_sha256 = hashlib.sha256(receipt_bytes).hexdigest().upper()
    return words, metadata, receipt_sha256


def _run_structure(words: Sequence[int]) -> dict[str, Any]:
    runs: list[dict[str, Any]] = []
    start = 0
    for index in range(1, len(words) + 1):
        if index == len(words) or words[index] != words[start]:
            runs.append({
                "start_word_index": start,
                "length": index - start,
                "word_hex": f"0x{words[start]:08X}",
            })
            start = index
    longest = max(runs, key=lambda item: (item["length"], -item["start_word_index"]))
    repeated = [item for item in runs if item["length"] > 1]
    top_runs = sorted(repeated, key=lambda item: (-item["length"], item["start_word_index"]))[:16]
    return {
        "run_count": len(runs),
        "repeated_adjacent_word_pairs": sum(item["length"] - 1 for item in repeated),
        "longest_equal_word_run": longest["length"],
        "longest_run_start_word_index": longest["start_word_index"],
        "longest_run_word_hex": longest["word_hex"],
        "longest_repeated_runs": top_runs,
    }


def _inspect_one(path: str | Path, capture_index: int) -> dict[str, Any]:
    source = Path(path)
    words, metadata, receipt_sha256 = _read_validated_words(source)
    count = len(words)
    histogram = Counter(words)
    bit_planes = []
    for bit in range(32):
        set_count = sum((word >> bit) & 1 for word in words)
        transitions = sum(
            ((left ^ right) >> bit) & 1
            for left, right in zip(words, words[1:])
        )
        bit_planes.append({
            "bit_index_lsb0": bit,
            "set_count": set_count,
            "set_fraction": set_count / count,
            "transitions_between_adjacent_word_indices": transitions,
        })

    receipt = metadata["source_capture_receipt"]
    device = receipt.get("device", {})
    ordered_histogram = sorted(histogram.items())
    source_off_control = receipt.get("source_off_control")
    source_commanded = receipt.get("source_rf_stimulus_commanded_by_capture_host")
    return {
        "capture_index": capture_index,
        "payload_file": source.name,
        "payload_sha256": metadata["source_payload_sha256"],
        "capture_receipt_file": Path(f"{source.name}.capture.json").name,
        "capture_receipt_sha256": receipt_sha256,
        "capture_sequence": metadata.get("capture_sequence"),
        "sample_count": count,
        "firmware_profile": {
            "chip": device.get("chip"),
            "firmware": device.get("firmware"),
            "version": device.get("version"),
            "cpu_mhz": device.get("cpu_mhz"),
        },
        "declared_capture_condition_flags": {
            "source_off_control": source_off_control if isinstance(source_off_control, bool) else None,
            "source_rf_stimulus_commanded_by_capture_host": (
                source_commanded if isinstance(source_commanded, bool) else None
            ),
        },
        "transport_words": {
            "word_bits": 32,
            "byte_order": "little-endian",
            "distinct_word_count": len(histogram),
            "histogram": [
                {"word_hex": f"0x{word:08X}", "count": word_count,
                 "fraction": word_count / count}
                for word, word_count in ordered_histogram
            ],
            "bit_planes_lsb_first": bit_planes,
            "repeated_word_runs": _run_structure(words),
        },
    }


def _pairwise_distribution(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    left = {int(item["word_hex"], 16): item["count"]
            for item in a["transport_words"]["histogram"]}
    right = {int(item["word_hex"], 16): item["count"]
             for item in b["transport_words"]["histogram"]}
    left_n = a["sample_count"]
    right_n = b["sample_count"]
    support = left.keys() | right.keys()
    total_variation = 0.5 * sum(
        abs(left.get(word, 0) / left_n - right.get(word, 0) / right_n)
        for word in support
    )
    bit_differences = [
        abs(x["set_fraction"] - y["set_fraction"])
        for x, y in zip(a["transport_words"]["bit_planes_lsb_first"],
                        b["transport_words"]["bit_planes_lsb_first"])
    ]
    return {
        "capture_a_index": a["capture_index"],
        "capture_a": a["payload_file"],
        "capture_b_index": b["capture_index"],
        "capture_b": b["payload_file"],
        "firmware_profile_matches": a["firmware_profile"] == b["firmware_profile"],
        "declared_capture_condition_flags_match": (
            a["declared_capture_condition_flags"] ==
            b["declared_capture_condition_flags"]
        ),
        "word_distribution_total_variation": total_variation,
        "maximum_bit_plane_set_fraction_difference": max(bit_differences),
        "bit_plane_set_fraction_absolute_differences_lsb_first": bit_differences,
    }


def inspect_raw32_captures(paths: Sequence[str | Path]) -> dict[str, Any]:
    """Inspect one or more receipt-validated RAW32 captures without decoding lanes."""
    if not paths:
        raise ValueError("at least one RAW32 capture is required")
    if len(paths) > MAX_CAPTURE_COUNT:
        raise ValueError(f"at most {MAX_CAPTURE_COUNT} RAW32 captures can be compared at once")
    captures = [_inspect_one(path, index) for index, path in enumerate(paths)]
    duplicate_payloads: dict[str, list[str]] = {}
    for capture in captures:
        duplicate_payloads.setdefault(capture["payload_sha256"], []).append(
            capture["payload_file"])
    duplicate_groups = [
        {"payload_sha256": digest, "captures": [
            {"capture_index": capture["capture_index"],
             "payload_file": capture["payload_file"]}
            for capture in captures if capture["payload_sha256"] == digest
        ]}
        for digest, files in sorted(duplicate_payloads.items()) if len(files) > 1
    ]
    pairwise = [
        _pairwise_distribution(captures[left], captures[right])
        for left in range(len(captures))
        for right in range(left + 1, len(captures))
    ]
    replay_source = Path(read_raw32.__code__.co_filename)
    return {
        "schema": "sdr8266-raw32-word-inspection/1",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "implementation_sha256": {
            "raw32_inspector_module": hashlib.sha256(
                Path(__file__).read_bytes()).hexdigest().upper(),
            "rawburst_replay_validator": hashlib.sha256(
                replay_source.read_bytes()).hexdigest().upper(),
        },
        "capture_count": len(captures),
        "replicate_unit": "capture; words within a capture are not independent replicates",
        "analysis_scope": (
            "Exact validated little-endian transport words, bit occupancy, adjacent-index "
            "transitions, repeated-word runs, and empirical word-distribution contrasts."
        ),
        "pairwise_context_note": (
            "Every input pair is compared mechanically. Firmware profiles and limited "
            "source-control flags are exposed per capture and per pair, but the inspector "
            "does not establish that the rest of the acquisition conditions match."
        ),
        "interpretation_limit": (
            "This report makes no claim about sample meaning, analog source, physical timing, "
            "units, calibration, or receiver performance. Pairwise metrics compare empirical "
            "word distributions only; word indices are not aligned across captures."
        ),
        "duplicate_payload_groups": duplicate_groups,
        "captures": captures,
        "pairwise_distribution_contrasts": pairwise,
        "thresholds_applied": False,
    }


def validate_report_destination(output_path: str | Path,
                                capture_paths: Sequence[str | Path]) -> Path:
    """Reject report destinations that resolve to an input payload or sidecar."""
    target = Path(output_path).resolve()
    protected = set()
    for capture in capture_paths:
        source = Path(capture).resolve()
        protected.add(source)
        protected.add(Path(f"{capture}.capture.json").resolve())
    if target in protected:
        raise ValueError("report output must not replace an input payload or capture receipt")
    return target
