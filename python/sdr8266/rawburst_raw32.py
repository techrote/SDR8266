"""Diagnostic summaries for the opaque upper bits of finite RAW32 captures."""

from __future__ import annotations

import hashlib
import statistics
from pathlib import Path
from typing import Any

from .rawburst_replay import read_raw32


PRE_CAPTURE_SENTINEL_UPPER12 = 0x5AA


def summarize_raw32_capture(path: str | Path) -> dict[str, Any]:
    """Validate one RAW32 payload and describe, without thresholding, its upper bits."""
    _iq, metadata = read_raw32(path)
    receipt = metadata["source_capture_receipt"]
    device = receipt["device"]
    if (device.get("firmware") != "sdr8266-rawburst" or
            device.get("version") != "0.1.7" or
            device.get("raw32_capable") is not True or
            device.get("raw32_encoding") != "raw32-le-u32"):
        raise ValueError("RAW32 diagnostic requires the capability-advertising firmware 0.1.7 profile")
    if receipt.get("sample_count") != receipt.get("received_sample_count"):
        raise ValueError("RAW32 sample count was not received exactly")
    if receipt.get("capture_integrity_gates", {}).get("radio_off") is not True:
        raise ValueError("RAW32 capture did not pass its target radio-off gate")

    decode = metadata["decode"]
    source_control = receipt.get("source_control")
    source_start = source_control.get("start") if isinstance(source_control, dict) else None
    source_finish = source_control.get("finish") if isinstance(source_control, dict) else None
    source_gated = bool(
        isinstance(source_start, dict) and
        "mode=rawburst-window" in str(source_start.get("start_ack", "")) and
        isinstance(source_control.get("capture_gate_check"), dict) and
        source_control["capture_gate_check"].get("tone_gate_register_readback") is True and
        isinstance(source_finish, dict) and
        source_finish.get("shutdown_checks_passed") is True
    )
    return {
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "capture_sequence": metadata["capture_sequence"],
        "payload_file": Path(path).name,
        "payload_sha256": metadata["source_payload_sha256"],
        "sample_count": receipt["sample_count"],
        "firmware_version": device["version"],
        "cpu_mhz": device["cpu_mhz"],
        "serial_baud": receipt["serial_baud"],
        "source_gate_and_stop_verified": source_gated,
        "capture_integrity": "PASS",
        "upper_word_bits": {
            "bit_range": "20..31",
            "interpretation": "opaque transported bits; not asserted to be sample extension or ADC data",
            "pre_capture_sentinel_upper12": f"0x{PRE_CAPTURE_SENTINEL_UPPER12:03X}",
            "sentinel_match_count": decode[
                "pre_capture_sentinel_upper_twelve_bits_match_count"],
            "sentinel_match_fraction": decode[
                "pre_capture_sentinel_upper_twelve_bits_match_fraction"],
            "nonzero_word_count": decode["upper_twelve_bits_nonzero_words"],
            "value_histogram": decode["upper_twelve_bits_value_histogram"],
            "set_count_by_bit_lsb_first": decode[
                "upper_twelve_bits_set_count_by_bit"],
            "threshold_applied": False,
        },
        "source_interpretation": (
            "Owned bounded source callbacks and firmware gate/stop readbacks were recorded; "
            "this diagnostic makes no source-association or calibrated RF claim."
        ),
    }


def summarize_raw32_sentinel_batch(paths: list[str | Path]) -> dict[str, Any]:
    """Summarize individual captures; each capture, not each word, is a replicate."""
    if not paths:
        raise ValueError("at least one RAW32 capture is required")
    captures = [summarize_raw32_capture(path) for path in paths]
    fractions = [item["upper_word_bits"]["sentinel_match_fraction"]
                 for item in captures]
    counts = [item["upper_word_bits"]["sentinel_match_count"]
              for item in captures]
    return {
        "schema": "sdr8266-raw32-upper-sentinel-batch/1",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "capture_count": len(captures),
        "replicate_unit": "capture; sample words within a capture are not independent replicates",
        "sentinel": {
            "value": f"0x{PRE_CAPTURE_SENTINEL_UPPER12:03X}",
            "capture_level_match_count_median": statistics.median(counts),
            "capture_level_match_fraction_median": statistics.median(fractions),
            "capture_level_match_fraction_min": min(fractions),
            "capture_level_match_fraction_max": max(fractions),
            "threshold_applied": False,
        },
        "captures": captures,
        "interpretation_limit": (
            "A transported upper-word pattern can be compared with the known pre-capture sentinel. "
            "The values do not establish ADC width, RF amplitude, frequency, source association, "
            "or a general 32-bit I/Q representation."
        ),
    }
