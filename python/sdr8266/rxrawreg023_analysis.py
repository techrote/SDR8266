"""Independent one-shot analysis for RX raw-register 0.2.3 CCOUNT telemetry."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

PLAN_ID = "RXRAWREG-023-RADIOOFF-LOCAL-001"
IMAGE_SHA256 = "E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88"
CPU_MHZ = 160
SERIAL_BAUD = 460800
HOST_GATE_NS = 200_000_000
MAJORITY_THRESHOLD = 0.5
U32_MOD = 1 << 32
U32_MASK = U32_MOD - 1
U32_HALF = 1 << 31
_RX_END = re.compile(
    r"RX_END radio=off timing=ccount-v1 cpu_mhz=(\d+) "
    r"last_iq_ccount=(\d+) off_entry_ccount=(\d+) "
    r"off_return_ccount=(\d+) pre_header_ccount=(\d+)\Z"
)


def _read_object(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value, raw


def _forward_delta(start: int, end: int, label: str) -> int:
    delta = (end - start) & U32_MASK
    if delta == 0 or delta >= U32_HALF:
        raise ValueError(f"{label} CCOUNT delta is zero or ambiguous/backward")
    return delta


def _host_gate(receipt: dict[str, Any], name: str) -> str:
    host = receipt.get("host_gate")
    if not isinstance(host, dict) or host.get("limit_ns") != HOST_GATE_NS:
        raise ValueError("capture receipt does not bind the fixed 200 ms host gates")
    result = host.get(name)
    elapsed = host.get(f"{name}_elapsed_ns")
    if result == "NOT-OBSERVED" and elapsed is None:
        return "INCONCLUSIVE"
    if (result not in {"PASS", "FAIL"} or isinstance(elapsed, bool)
            or not isinstance(elapsed, int) or elapsed < 0):
        raise ValueError(f"capture receipt has invalid {name} gate evidence")
    expected = "PASS" if elapsed <= HOST_GATE_NS else "FAIL"
    if result != expected:
        raise ValueError(f"recorded {name} gate result disagrees with its fixed limit")
    return expected


def analyze_one_shot(capture_path: str | Path,
                     replay_path: str | Path) -> dict[str, Any]:
    """Cross-check one saved capture/replay pair and apply the frozen ratio rule."""
    capture_path = Path(capture_path).resolve()
    replay_path = Path(replay_path).resolve()
    capture, capture_raw = _read_object(capture_path)
    replay, replay_raw = _read_object(replay_path)
    capture_sha = hashlib.sha256(capture_raw).hexdigest().upper()
    replay_sha = hashlib.sha256(replay_raw).hexdigest().upper()

    if capture.get("schema") != "sdr8266-iqest-raw-register-023-capture-v1":
        raise ValueError("capture receipt is not the pinned .2.3 schema")
    identity = capture.get("firmware_identity_expected")
    profile = capture.get("capture_profile")
    if (not isinstance(identity, dict)
            or identity.get("version") != "0.2.3-rawreg"
            or identity.get("image_sha256") != IMAGE_SHA256
            or identity.get("cpu_mhz") != CPU_MHZ
            or identity.get("serial_baud") != SERIAL_BAUD
            or not isinstance(profile, dict)
            or profile != {
                "channel": 1,
                "sample_count": 64,
                "window_k": 11,
                "decimation": 16,
                "pll_offset_units": 0,
            }):
        raise ValueError("capture image or fixed receiver profile differs from the frozen plan")
    provenance = capture.get("host_execution_provenance")
    if (not isinstance(provenance, dict)
            or provenance.get("experiment_id") != PLAN_ID
            or provenance.get("verification_result") != "PASS"):
        raise ValueError("capture receipt lacks a passing one-shot source-freeze provenance")
    counts = provenance.get("execution_counts")
    if counts != {"capture_attempts": 1, "retries": 0, "tx_commands": 0}:
        raise ValueError("capture execution ledger is not exactly one attempt, no retry, no TX")

    if (replay.get("schema") != "sdr8266-iqest-raw-register-023-replay-v1"
            or replay.get("result") != "PASS"
            or replay.get("capture_receipt_sha256", "").upper() != capture_sha
            or replay.get("raw_wire_sha256") != capture.get("raw_wire_sha256")):
        raise ValueError("offline replay does not bind this exact capture receipt and wire")
    wire_name = capture.get("raw_wire_file")
    if not isinstance(wire_name, str) or Path(wire_name).name != wire_name:
        raise ValueError("capture receipt has an unsafe raw wire filename")
    wire_path = capture_path.parent / wire_name
    wire = wire_path.read_bytes()
    wire_sha = hashlib.sha256(wire).hexdigest()
    if (wire_sha.upper() != str(capture.get("raw_wire_sha256", "")).upper()
            or len(wire) != capture.get("raw_wire_bytes")):
        raise ValueError("raw wire bytes or digest differ from the capture receipt")
    terminal_line = capture.get("rx_end_line")
    if not isinstance(terminal_line, str):
        raise ValueError("capture has no retained RX_END line")
    terminal_wire = terminal_line.encode("ascii") + b"\n"
    if not wire.endswith(terminal_wire):
        raise ValueError("RX_END line is not the exact end of the retained raw wire")
    match = _RX_END.fullmatch(terminal_line)
    if match is None:
        raise ValueError("RX_END does not match the frozen CCOUNT telemetry grammar")
    cpu_mhz, last_iq, off_entry, off_return, pre_header = map(int, match.groups())
    ccounts = (last_iq, off_entry, off_return, pre_header)
    if cpu_mhz != CPU_MHZ or any(value < 0 or value > U32_MASK for value in ccounts):
        raise ValueError("RX_END CPU or CCOUNT value differs from the supported profile")
    intervals = {
        "last_iq_to_radio_off_entry": _forward_delta(
            last_iq, off_entry, "last-IQ to radio-off entry"),
        "radio_off_call": _forward_delta(off_entry, off_return, "radio-off call"),
        "radio_off_return_to_pre_header": _forward_delta(
            off_return, pre_header, "radio-off return to pre-header"),
    }
    total = sum(intervals.values())
    if total >= U32_HALF:
        raise ValueError("last-IQ to pre-header CCOUNT span is ambiguous")
    diagnostic = replay.get("raw_register_timing_diagnostic")
    if diagnostic != capture.get("raw_register_timing_diagnostic"):
        raise ValueError("replay and capture terminal telemetry differ")
    replay_sample_timing = replay.get("receiver_sample_timing")
    if (not isinstance(replay_sample_timing, dict)
            or replay_sample_timing.get("last_iq_ccount_u32") != last_iq):
        raise ValueError("replay IQ timing does not end at the RX_END final-IQ CCOUNT")

    gate_status = {
        "rx_accept": _host_gate(capture, "rx_accept"),
        "rx_begin": _host_gate(capture, "rx_begin"),
    }
    capture_result = capture.get("result")
    capture_failure = capture.get("failure")
    quiet = capture.get("post_terminal_quiet_check")
    stats = capture.get("frame_stats")
    acquisition_integrity = bool(
        capture.get("capture_data_status") == "COMPLETE"
        and "failure" in capture and capture_failure is None
        and capture.get("terminal_acknowledgment_received") is True
        and isinstance(quiet, dict) and quiet.get("result") == "PASS"
        and quiet.get("window_ns") == 25_000_000
        and capture.get("partial_observation_tail_bytes") == 0
        and capture.get("partial_observation_tail_discarded_bytes") == 0
        and isinstance(stats, dict) and stats.get("expected") == 27
        and stats.get("valid") == 27
        and all(stats.get(key) == 0 for key in (
            "crc_errors", "sequence_gaps", "duplicate_or_reordered",
            "malformed", "resync_bytes"))
        and replay.get("result") == "PASS"
    )
    radio_off_ratio = intervals["radio_off_call"] / total
    classification = (
        "RADIO_OFF_MAJORITY" if radio_off_ratio > MAJORITY_THRESHOLD
        else "RADIO_OFF_NOT_MAJORITY"
    )
    local_timing_status = "PASS" if replay.get("result") == "PASS" else "FAIL"
    gate_failure = "FAIL" in gate_status.values()
    gate_inconclusive = "INCONCLUSIVE" in gate_status.values()
    capture_receipt_state = "FAIL"
    if (capture_result in {"PASS", "FAIL", "INCONCLUSIVE"}
            and "failure" in capture
            and (capture_failure is None or isinstance(capture_failure, dict))):
        if capture_result == "PASS":
            consistent = (capture_failure is None and acquisition_integrity
                          and all(value == "PASS" for value in gate_status.values()))
        elif capture_result == "FAIL":
            consistent = gate_failure or capture_failure is not None or not acquisition_integrity
        else:
            consistent = (gate_inconclusive or capture_failure is not None
                          or not acquisition_integrity)
        if consistent:
            capture_receipt_state = "PASS"
    if (not acquisition_integrity or local_timing_status == "FAIL" or gate_failure
            or capture_receipt_state == "FAIL"):
        overall = "FAIL"
    elif gate_inconclusive:
        overall = "INCONCLUSIVE"
    else:
        overall = "PASS"

    return {
        "schema": "sdr8266-rxrawreg-023-one-shot-analysis-v1",
        "experiment_id": PLAN_ID,
        "result": overall,
        "acquisition_integrity": "PASS" if acquisition_integrity else "FAIL",
        "capture_receipt_state": capture_receipt_state,
        "host_gates": gate_status,
        "receiver_local_timing": local_timing_status,
        "primary_metric": {
            "radio_off_call_cycles": intervals["radio_off_call"],
            "last_iq_to_pre_header_cycles": total,
            "radio_off_fraction": radio_off_ratio,
            "majority_threshold": MAJORITY_THRESHOLD,
            "classification": classification,
        },
        "intervals": {
            "cycles": intervals,
            "nominal_milliseconds_at_160_mhz": {
                key: value / (CPU_MHZ * 1000)
                for key, value in intervals.items()
            },
            "clock_caveat": (
                "Nominal CPU-setting conversion only. CCOUNT does not calibrate "
                "CPU frequency, RF/sample rate, PLL scale or a shared clock."
            ),
        },
        "provenance": {
            "capture_receipt_sha256": capture_sha,
            "replay_receipt_sha256": replay_sha,
            "raw_wire_sha256": wire_sha.upper(),
            "source_commit": provenance.get("git_head"),
            "source_freeze_sha256": provenance.get("source_freeze_sha256"),
            "plan_sha256": provenance.get("plan_sha256"),
        },
        "interpretation_limits": [
            "One capture describes this Board C session only; it does not establish reproducibility.",
            "The prior 0.2.2 host-gate overrun used different firmware and baud and is not causally explained by this result.",
            "Source association, calibrated RF output, RF/sample rate, propagation, ceiling, rail and cable effects were not tested.",
        ],
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("refusing to overwrite one-shot analysis output")
    try:
        result = analyze_one_shot(args.capture, args.replay)
    except Exception as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
