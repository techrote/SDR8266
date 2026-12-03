"""Integrity-first analysis for the TX 0.1.21 three-state RAW32 screen.

This module deliberately does not modify the shared RAW32 replay validator:
the latter supports source-off and active captures, while this experiment has
the additional PHY-prepared ARM-only control.  All three conditions are
validated here against the same payload, READY/GO/END and source-control gates.
"""

from __future__ import annotations

import hashlib
import json
import math
import zlib
from pathlib import Path
from typing import Any

import numpy as np

from .rawburst import decode_raw32
from .rawburst_replay import (
    CAP20_CONVENTION,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
    _raw32_prefill_crc32,
)
from .tx021_reference import analyze_raw32_bytes

CONDITIONS = ("source-off", "arm-only", "bounded-active")
SAMPLE_COUNT = 2048
Q_THRESHOLD = 0.16
_INTERNAL_PATH_FIELDS = frozenset({
    "payload_path", "capture_sidecar_path", "failure_receipt_path",
})
SCHEDULE_FIELDS = (
    "sequence", "block", "permutation", "position_in_block",
    "condition_position_in_receiver_block", "receiver_order_position",
    "receiver_alias", "receiver_identity_sha256", "condition", "prefill",
    "nonce", "payload", "channel", "sample_count",
    "sample_rate_hz_user_supplied", "source_alias", "source_identity_sha256",
)


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"receipt must be a JSON object: {path}")
    return value


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _schedule_row_sha256(row: dict[str, Any]) -> str:
    schedule_row = {key: row[key] for key in SCHEDULE_FIELDS if key in row}
    return hashlib.sha256(json.dumps(
        schedule_row, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")).hexdigest().upper()


def _report_row(row: dict[str, Any]) -> dict[str, Any]:
    """Drop local-only Path objects while retaining relative evidence paths."""
    return {key: value for key, value in row.items()
            if key not in _INTERNAL_PATH_FIELDS}


def read_tx021_raw32(payload_path: str | Path, *, expected_condition: str,
                     expected_source_identity: str | None = None,
                     expected_receiver_identity: str | None = None,
                     expected_nonce: str | None = None,
                     expected_prefill: str | None = None
                     ) -> tuple[np.ndarray, dict[str, Any]]:
    """Validate one complete row and compute fixed full-record code metrics."""
    if expected_condition not in CONDITIONS:
        raise ValueError("expected_condition must be source-off, arm-only, or bounded-active")
    src = Path(payload_path)
    if src.suffix.lower() != ".raw32":
        raise ValueError("TX 0.1.21 analysis accepts only .raw32 payloads")
    sidecar = Path(f"{src}.capture.json")
    if not sidecar.is_file():
        raise ValueError(f"capture sidecar is required: {sidecar.name}")
    receipt = _json(sidecar)
    _require(receipt.get("result") == "PASS", "capture sidecar result must be PASS")
    _require(receipt.get("tx021_condition") == expected_condition,
             "capture sidecar condition differs from the frozen schedule")
    _require(receipt.get("sample_count") == SAMPLE_COUNT and
             receipt.get("received_sample_count") == SAMPLE_COUNT,
             "capture must contain exactly 2,048 received RAW32 words")
    _require(receipt.get("encoding") == RAW32_ENCODING and
             receipt.get("complex_convention") == CAP20_CONVENTION and
             receipt.get("normalization") == RAW32_NORMALIZATION,
             "capture encoding or reviewed signed-10-bit convention differs")
    _require(receipt.get("sample_rate_is_physical_measurement") is False,
             "sample rate must remain labeled unmeasured")
    _require(receipt.get("radio_state_after_capture") == "off",
             "receiver must report radio-off after capture")
    device = receipt.get("device")
    _require(isinstance(device, dict) and
             device.get("firmware") == "sdr8266-rawburst" and
             device.get("version") == "0.1.9" and
             device.get("chip") == "ESP8266EX" and
             device.get("cpu_mhz") == 80 and
             device.get("flash_bytes") == 4_194_304 and
             device.get("raw32_capable") is True and
             device.get("raw32_encoding") == RAW32_ENCODING and
             device.get("raw32_prepare_go") is True and
             device.get("raw32_ready_lease_ms") == 1500,
             "receiver identity is not the pinned RAWBURST 0.1.9 PREPARE/GO profile")
    if expected_source_identity is not None:
        _require(receipt.get("source_port_usb_identity_sha256") == expected_source_identity,
                 "source USB identity differs from the frozen Board B identity")
    if expected_receiver_identity is not None:
        _require(receipt.get("capture_port_usb_identity_sha256") == expected_receiver_identity,
                 "receiver USB identity differs from the frozen Board C identity")

    checks = receipt.get("capture_end_checks")
    _require(isinstance(checks, dict) and checks.get("changed") == SAMPLE_COUNT and
             checks.get("outside") == 0 and checks.get("guard") == 0 and
             checks.get("radio_off") == 1,
             "RAW32 END count, outside, guard or radio-off check failed")
    integrity = receipt.get("capture_integrity_gates")
    _require(isinstance(integrity, dict) and
             all(integrity.get(key) is True for key in (
                 "firmware_success_path", "crc32_match", "exact_sample_count",
                 "outside_buffer_zero", "guard_zero",
                 "target_unwritten_and_overrun_error_gates_passed", "radio_off")),
             "capture integrity gates are incomplete")

    protocol = receipt.get("raw32_prepare_go")
    _require(isinstance(protocol, dict), "RAWBURST 0.1.9 PREPARE/GO receipt is missing")
    ready = protocol.get("ready")
    ready_wire = protocol.get("ready_wire_fields")
    end_wire = protocol.get("end_wire_fields")
    sequence = receipt.get("capture_sequence")
    _require(isinstance(ready, dict) and ready.get("result") == "READY" and
             isinstance(ready_wire, dict) and isinstance(end_wire, dict) and
             isinstance(sequence, int) and not isinstance(sequence, bool) and sequence > 0,
             "complete RAWBURST 0.1.9 READY/END records are required")
    prefill = ready.get("prefill")
    nonce = ready.get("nonce")
    _require(prefill in {"5AA", "A55"} and isinstance(nonce, str) and len(nonce) == 8,
             "READY record has an invalid prefill or nonce")
    if expected_nonce is not None:
        _require(nonce == expected_nonce, "READY nonce differs from the frozen schedule")
    if expected_prefill is not None:
        _require(prefill == expected_prefill,
                 "READY prefill differs from the frozen schedule")
    expected_prefill_crc = f"{_raw32_prefill_crc32(prefill, sequence):08X}"
    _require(ready.get("sequence") == sequence and ready.get("sample_count") == SAMPLE_COUNT and
             ready.get("prefill_crc32") == expected_prefill_crc and
             ready.get("prefill_crc32_host_expected") == expected_prefill_crc and
             ready.get("prefill_readback_words") == SAMPLE_COUNT and
             ready.get("prefill_readback_mismatches") == 0,
             "host READY validation and full-buffer prefill readback do not pass")
    _require(protocol.get("go_attempted") is True and
             protocol.get("go_write_complete") is True and
             protocol.get("trailer_sequence") == sequence and
             protocol.get("trailer_nonce") == nonce and
             ready_wire == {
                 "seq": str(sequence), "nonce": nonce, "count": str(SAMPLE_COUNT),
                 "prefill": prefill, "crc32": expected_prefill_crc,
                 "lease_ms": "1500", "prefill_words": "2048",
                 "prefill_mismatches": "0",
             } and
             end_wire.get("seq") == str(sequence) and end_wire.get("nonce") == nonce and
             end_wire.get("changed") == str(SAMPLE_COUNT) and
             end_wire.get("outside") == "0" and end_wire.get("guard") == "0" and
             end_wire.get("radio_off") == "1" and
             end_wire.get("prefill") == prefill and
             end_wire.get("prefill_words") == "2048" and
             end_wire.get("prefill_mismatches") == "0" and
             end_wire.get("prefill_crc32") == expected_prefill_crc,
             "one-shot GO token or END trailer does not match READY")

    payload = src.read_bytes()
    reference = analyze_raw32_bytes(payload, sample_count=SAMPLE_COUNT)
    expected_bytes = SAMPLE_COUNT * 4
    _require(len(payload) == expected_bytes and
             receipt.get("payload_bytes") == expected_bytes,
             "RAW32 payload must have exactly 8,192 bytes")
    crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    digest = hashlib.sha256(payload).hexdigest().upper()
    _require(receipt.get("payload_crc32_expected", "").upper() == crc and
             receipt.get("payload_crc32_actual", "").upper() == crc,
             "payload CRC-32 does not match the full four-byte RAW32 words")
    _require(receipt.get("payload_sha256", "").upper() == digest,
             "payload SHA-256 does not match the capture sidecar")
    _require(reference["payload_sha256"] == digest and
             reference["payload_crc32"] == crc and
             reference["payload_bytes"] == len(payload),
             "independent standard-library SHA/CRC/length checks do not match acquisition integrity")

    iq, decode = decode_raw32(payload, SAMPLE_COUNT)
    # decode_raw32 returns complex64.  Promote each component before squaring:
    # promoting only np.mean's accumulator leaves float32-rounded magnitudes.
    i64 = iq.real.astype(np.float64)
    q64 = iq.imag.astype(np.float64)
    q_rms = float(np.sqrt(np.mean(i64 * i64 + q64 * q64, dtype=np.float64)))
    mean_complex = np.mean(iq, dtype=np.complex128)
    metrics = {
        "condition": expected_condition,
        "sample_count": SAMPLE_COUNT,
        "mean_complex_magnitude": float(abs(mean_complex)),
        "mean_i": float(np.mean(iq.real, dtype=np.float64)),
        "mean_q": float(np.mean(iq.imag, dtype=np.float64)),
        "rms_magnitude": q_rms,
        "q_rms": q_rms,
        "q_rms_stdlib_reference": reference["q_rms"],
        "q_reference_difference": q_rms - reference["q_rms"],
        "payload_sha256": digest,
        "payload_crc32": crc,
        "reference_payload_sha256": reference["payload_sha256"],
        "reference_payload_crc32": reference["payload_crc32"],
        "reference_implementation": reference["implementation"],
        "decode_diagnostics": decode,
        "interpretation": (
            "dimensionless low-20-bit signed 10-bit A/B code-domain metric; "
            "upper 12 word bits are opaque; not calibrated RF amplitude"),
    }
    _require(all(math.isfinite(metrics[key]) for key in (
        "mean_complex_magnitude", "mean_i", "mean_q", "rms_magnitude",
        "q_rms", "q_rms_stdlib_reference", "q_reference_difference")),
        "computed code-domain metric is not finite")
    _require(math.isclose(metrics["q_rms"], metrics["q_rms_stdlib_reference"],
                          rel_tol=1e-12, abs_tol=1e-15),
             "NumPy q differs from independent standard-library RAW32 reference")
    numpy_class = (metrics["q_rms"] <= Q_THRESHOLD if expected_condition in
                   {"source-off", "arm-only"} else metrics["q_rms"] > Q_THRESHOLD)
    reference_class = (metrics["q_rms_stdlib_reference"] <= Q_THRESHOLD
                       if expected_condition in {"source-off", "arm-only"}
                       else metrics["q_rms_stdlib_reference"] > Q_THRESHOLD)
    _require(numpy_class == reference_class,
             "NumPy and independent standard-library q threshold classifications differ")
    metrics["reference_threshold_classification"] = "PASS" if reference_class else "COUNTEREXAMPLE"
    return iq, {"metrics": metrics, "receipt": receipt}


def _validate_source_condition(receipt: dict[str, Any], condition: str) -> None:
    commands = receipt.get("tx021_commands")
    _require(isinstance(commands, list), "TX source command trace is missing")
    control = receipt.get("source_control", {})
    start = control.get("start", {}) if isinstance(control, dict) else {}
    finish = control.get("finish", {}) if isinstance(control, dict) else {}
    post = receipt.get("source_post_capture_status")
    stop = receipt.get("tx021_stop_receipt")
    _require(isinstance(post, dict) and post.get("result") == "PASS" and
             post.get("radio_off_verified") is True,
             "TX source post-capture radio-off check failed")
    if condition == "source-off":
        statuses = receipt.get("source_off_status", {})
        before = statuses.get("before_receiver_init", {})
        prepared = statuses.get("after_receiver_prepare", {})
        after = statuses.get("after_capture", {})
        _require(receipt.get("source_off_control") is True and
                 statuses.get("radio_off_verified") is True and
                 before.get("radio_off_verified") is True and
                 before.get("firmware", {}).get("radio") == "off" and
                 prepared.get("radio_off_verified") is True and
                 after.get("result") == "PASS" and
                 after.get("radio_off_verified") is True and
                 after.get("firmware", {}).get("radio") == "off" and
                 receipt.get("source_state_gate", {}).get("result") == "PASS" and
                 not any(str(command).startswith("TX ARM") or
                         str(command).startswith("TX START") for command in commands),
                 "source-off control requires three off checks and no ARM/START")
    elif condition == "arm-only":
        crosscheck = receipt.get("tx021_arm_info_crosscheck")
        gate = receipt.get("tx021_live_gate_readback")
        _require(receipt.get("source_arm_commanded_by_capture_host") is True and
                 receipt.get("source_rf_stimulus_commanded_by_capture_host") is False and
                 receipt.get("tx_start_command_sent") is False and
                 isinstance(start, dict) and
                 start.get("condition") == "armed-but-never-started" and
                 start.get("tx_start_command_sent") is False and
                 isinstance(crosscheck, dict) and crosscheck.get("result") == "PASS" and
                 crosscheck.get("register_readback_matches_arm_ack") is True and
                 crosscheck.get("gate_off_readback") is True and
                 isinstance(gate, dict) and gate.get("active") is False and
                 gate.get("gate") is False and
                 receipt.get("tx021_arm_ack") is not None and
                 sum(str(command).startswith("TX ARM") for command in commands) == 1 and
                 not any(str(command).startswith("TX START") for command in commands) and
                 commands.count("TX ESTOP") == 1 and commands.count("TX GATE?") >= 1,
                 "ARM-only control lacks matching fresh INFO and live gate-off checks or sent TX START")
        _require(isinstance(finish, dict) and
                 finish.get("radio_off_verified") is True and
                 isinstance(stop, dict) and stop.get("radio_off_verified") is True,
                 "ARM-only source ESTOP/final-off receipt is missing")
    else:
        gate = control.get("capture_gate_check", {}) if isinstance(control, dict) else {}
        admission = control.get("capture_gate_go_admission", {}) if isinstance(control, dict) else {}
        _require(receipt.get("source_rf_stimulus_commanded_by_capture_host") is True and
                 receipt.get("tx_start_command_sent") is True and
                 isinstance(start, dict) and start.get("bounded_pulse_ms") == 30 and
                 isinstance(gate, dict) and gate.get("tx_active_readback") is True and
                 gate.get("tone_gate_register_readback") is True and
                 isinstance(admission, dict) and admission.get("result") == "PASS" and
                 isinstance(admission.get("estimated_remaining_after_go_line_us"), int) and
                 admission["estimated_remaining_after_go_line_us"] >= 10_000 and
                 sum(str(command).startswith("TX ARM") for command in commands) == 1 and
                 sum(str(command).startswith("TX START") for command in commands) == 1 and
                 commands.count("TX ESTOP") == 1 and commands.count("TX GATE?") >= 1 and
                 isinstance(finish, dict) and finish.get("radio_off_verified") is True and
                 isinstance(stop, dict) and stop.get("radio_off_verified") is True,
                 "bounded-active lacks fixed pulse, gate/GO margin, or stop/off checks")


def _control_evidence_missing(receipt: dict[str, Any], condition: str) -> bool:
    """Distinguish absent source receipts (not run) from contradictory evidence."""
    if (not isinstance(receipt.get("source_post_capture_status"), dict) or
            not isinstance(receipt.get("tx021_commands"), list)):
        return True
    if condition == "source-off":
        statuses = receipt.get("source_off_status")
        return (receipt.get("source_off_control") is None or
                not isinstance(statuses, dict) or
                not all(isinstance(statuses.get(key), dict) for key in (
                    "before_receiver_init", "after_receiver_prepare", "after_capture")) or
                not isinstance(receipt.get("source_state_gate"), dict) or
                not isinstance(receipt.get("source_post_capture_status"), dict))
    control = receipt.get("source_control")
    if not isinstance(control, dict):
        return True
    if not isinstance(control.get("start"), dict) or not isinstance(control.get("finish"), dict):
        return True
    if not isinstance(receipt.get("tx021_commands"), list):
        return True
    if condition == "arm-only":
        return (not isinstance(receipt.get("tx021_arm_info_crosscheck"), dict) or
                not isinstance(receipt.get("tx021_live_gate_readback"), dict) or
                receipt.get("tx021_arm_ack") is None or
                not isinstance(receipt.get("tx021_stop_receipt"), dict) or
                receipt.get("source_arm_commanded_by_capture_host") is None or
                receipt.get("tx_start_command_sent") is None)
    return (not isinstance(control.get("capture_gate_check"), dict) or
            not isinstance(control.get("capture_gate_go_admission"), dict) or
            not isinstance(receipt.get("tx021_stop_receipt"), dict) or
            receipt.get("tx_start_command_sent") is None)


def _validate_campaign_binding(row: dict[str, Any], receipt: dict[str, Any],
                               payload_path: Path, run_record: dict[str, Any], *,
                               verify_payload_hash: bool
                               ) -> None:
    """Check the frozen row, payload, sidecar and PASS run record as one chain."""
    condition = row["condition"]
    expected_sidecar = Path(f"{payload_path}.capture.json")
    expected_sidecar_sha = hashlib.sha256(expected_sidecar.read_bytes()).hexdigest().upper()
    run_payload_sha = run_record.get("payload_sha256")
    _require(isinstance(run_payload_sha, str) and len(run_payload_sha) == 64,
             "run-order payload hash is missing or malformed")
    if verify_payload_hash:
        expected_payload_sha = hashlib.sha256(payload_path.read_bytes()).hexdigest().upper()
        _require(run_payload_sha.upper() == expected_payload_sha,
                 "run-order payload hash does not match RAW32 bytes")
    else:
        expected_payload_sha = run_payload_sha.upper()
    expected_payload_path = row.get("expected_run_payload_path")
    expected_sidecar_path = (f"{expected_payload_path}.capture.json"
                             if isinstance(expected_payload_path, str) else None)
    _require(run_record.get("result") == "PASS",
             "run-order row is missing PASS status")
    _require(run_payload_sha.upper() == expected_payload_sha,
             "run-order payload hash does not match the capture binding")
    _require(run_record.get("capture_sidecar_sha256", "").upper() == expected_sidecar_sha,
             "run-order sidecar hash does not match capture sidecar")
    _require(run_record.get("planned_schedule_row_sha256") == _schedule_row_sha256(row),
             "run-order planned schedule-row hash differs from frozen row")
    _require(expected_payload_path is not None and
             run_record.get("payload") == expected_payload_path and
             run_record.get("capture_sidecar") == expected_sidecar_path,
             "run-order payload or sidecar path differs from frozen destination")
    for key in ("sequence", "block", "condition", "receiver_alias", "prefill", "nonce",
                "source_identity_sha256"):
        if key in row:
            _require(run_record.get(key) == row[key],
                     f"run-order {key} differs from frozen row")
    if "permutation" in row:
        _require(run_record.get("permutation") == row["permutation"],
                 "run-order permutation differs from frozen row")
    if "receiver_identity_sha256" in row:
        _require(run_record.get("receiver_identity_sha256") == row["receiver_identity_sha256"],
                 "run-order receiver identity differs from frozen row")

    binding = receipt.get("campaign_row_binding")
    _require(isinstance(binding, dict) and
             binding.get("schema") == "sdr8266-tx021-capture-row-binding/1",
             "capture sidecar row binding is missing")
    expected_binding = {
        "preregistration_sha256": row.get("preregistration_sha256"),
        "global_sequence": row["sequence"],
        "block": row["block"],
        "permutation": row.get("permutation"),
        "position_in_block": row["position_in_block"],
        "receiver_order_position": row.get("receiver_order_position"),
        "receiver_alias": row.get("receiver_alias", "C"),
        "receiver_identity_sha256": row.get("receiver_identity_sha256"),
        "source_identity_sha256": row.get("source_identity_sha256"),
        "condition": condition,
        "prefill": row["prefill"],
        "planned_host_nonce": row["nonce"],
        "payload_path": expected_payload_path,
        "payload_sha256": expected_payload_sha,
        "planned_schedule_row_sha256": _schedule_row_sha256(row),
        "firmware_capture_sequence": receipt.get("capture_sequence"),
        "firmware_sequence_is_separate_from_global_sequence": True,
    }
    for key, expected in expected_binding.items():
        _require(binding.get(key) == expected,
                 f"sidecar campaign row binding {key} differs from frozen schedule")
    _require(receipt.get("capture_port_usb_identity_sha256") ==
             row.get("receiver_identity_sha256"),
             "sidecar capture identity differs from scheduled receiver")
    _require(receipt.get("source_port_usb_identity_sha256") ==
             row.get("source_identity_sha256"),
             "sidecar source identity differs from scheduled source")


def _failed_capture_attempt(row: dict[str, Any], run_record: dict[str, Any]
                            ) -> dict[str, Any] | None:
    """Validate a failure receipt's frozen-row link and return its readable attempt.

    A failed row is never eligible for RAW32 metrics. Its control trace can
    still be evaluated when the durable failure receipt binds it to the exact
    planned schedule row and preserves the capture helper's readable receipt.
    """
    failure_path = row.get("failure_receipt_path")
    expected_failure_path = row.get("expected_failure_path")
    if not isinstance(failure_path, Path) or not failure_path.is_file():
        return None
    _require(isinstance(expected_failure_path, str) and
             run_record.get("failure_sidecar") == expected_failure_path,
             "run-order failure receipt path differs from the planned destination")
    failure_sha = hashlib.sha256(failure_path.read_bytes()).hexdigest().upper()
    _require(run_record.get("failure_sidecar_sha256") == failure_sha,
             "run-order failure receipt hash differs from preserved failure evidence")
    failure = _json(failure_path)
    planned = {key: row[key] for key in SCHEDULE_FIELDS if key in row}
    _require(failure.get("schema") == "sdr8266-tx021-row-failure/1" and
             failure.get("result") == "FAIL" and
             failure.get("preregistration_sha256") == row.get("preregistration_sha256") and
             failure.get("global_sequence") == row.get("sequence") and
             failure.get("planned_row") == planned and
             failure.get("planned_schedule_row_sha256") == _schedule_row_sha256(row),
             "failure receipt does not bind the exact frozen schedule row")
    for key in ("sequence", "block", "condition", "receiver_alias", "receiver_identity_sha256",
                "source_identity_sha256", "prefill", "nonce"):
        if key in row:
            _require(run_record.get(key) == row[key],
                     f"failed run-order row {key} differs from frozen schedule")

    expected_capture_sidecar = row.get("expected_capture_sidecar_path")
    capture_path = failure.get("capture_sidecar")
    capture_sha = failure.get("capture_sidecar_sha256")
    if (isinstance(expected_capture_sidecar, str) and capture_path == expected_capture_sidecar
            and isinstance(capture_sha, str)):
        _require(run_record.get("capture_sidecar") == expected_capture_sidecar and
                 run_record.get("capture_sidecar_sha256") == capture_sha,
                 "failed run-order row does not bind its capture sidecar hash")
        source_sidecar = row.get("capture_sidecar_path")
        if not isinstance(source_sidecar, Path) or not source_sidecar.is_file():
            return None
        _require(hashlib.sha256(source_sidecar.read_bytes()).hexdigest().upper() == capture_sha,
                 "failure receipt capture-sidecar hash differs from preserved receipt")
        attempt = _json(source_sidecar)
    else:
        _require(run_record.get("capture_sidecar") is None and
                 run_record.get("capture_sidecar_sha256") is None,
                 "failed run-order row claims an unlinked capture sidecar")
        attempt = failure.get("capture_attempt")
        if not isinstance(attempt, dict):
            return None
    _require(attempt.get("tx021_condition") == row.get("condition"),
             "capture failure attempt condition differs from frozen row")
    source_id = attempt.get("source_port_usb_identity_sha256",
                            attempt.get("source_usb_identity_sha256"))
    receiver_id = attempt.get("capture_port_usb_identity_sha256",
                              attempt.get("receiver_usb_identity_sha256"))
    _require(source_id == row.get("source_identity_sha256") and
             receiver_id == row.get("receiver_identity_sha256"),
             "capture failure attempt identities differ from frozen row")
    prepare_go = attempt.get("raw32_prepare_go")
    if not isinstance(prepare_go, dict):
        return None
    _require(prepare_go.get("nonce") == row.get("nonce") and
             prepare_go.get("prefill") == row.get("prefill"),
             "failure PREPARE metadata nonce or prefill differs from the frozen row")
    ready_fields = prepare_go.get("ready_wire_fields")
    ready_record = prepare_go.get("ready")
    if not isinstance(ready_fields, dict):
        # A planned token alone does not prove PREPARE completed; do not infer
        # row-specific source attribution from a pre-PREPARE failure.
        return None
    _require(ready_fields.get("nonce") == row.get("nonce") and
             ready_fields.get("prefill") == row.get("prefill"),
             "failure READY nonce or prefill differs from the frozen row")
    if isinstance(ready_record, dict):
        _require(ready_record.get("nonce") == row.get("nonce") and
                 ready_record.get("prefill") == row.get("prefill"),
                 "failure READY record nonce or prefill differs from the frozen row")
    end_fields = prepare_go.get("end_wire_fields")
    if isinstance(end_fields, dict):
        _require(end_fields.get("nonce") == row.get("nonce") and
                 end_fields.get("prefill") == row.get("prefill"),
                 "failure END token nonce or prefill differs from the frozen row")
    if prepare_go.get("trailer_nonce") is not None:
        _require(prepare_go.get("trailer_nonce") == row.get("nonce"),
                 "failure END trailer nonce differs from the frozen row")
    return attempt


def analyze_rows(rows: list[dict[str, Any]], *, expected_source_identity: str | None = None,
                 expected_receiver_identity: str | None = None) -> dict[str, Any]:
    """Validate acquisition and source controls independently, then apply fixed q screen."""
    integrity_valid: list[dict[str, Any]] = []
    integrity_failures: list[dict[str, Any]] = []
    integrity_not_run: list[dict[str, Any]] = []
    source_state_failures: list[dict[str, Any]] = []
    source_state_not_run: list[dict[str, Any]] = []
    analysis_valid: list[dict[str, Any]] = []
    threshold_counterexamples: list[dict[str, Any]] = []
    for row in rows:
        sequence = row.get("sequence")
        condition = row.get("condition")
        run_record = row.get("run_record")
        if not isinstance(run_record, dict):
            integrity_not_run.append({
                "sequence": sequence, "condition": condition,
                "reason": "no PASS/hash-bound run-order record for this scheduled row"})
            source_state_not_run.append({
                "sequence": sequence, "condition": condition,
                "reason": "no run-order record binds source evidence to the scheduled row"})
            row["source_state_result"] = "NOT-RUN"
            continue
        if run_record.get("result") != "PASS":
            integrity_not_run.append({
                "sequence": sequence, "condition": condition,
                "reason": "failed or incomplete row has no PASS acquisition record"})
            try:
                failed_attempt = _failed_capture_attempt(row, run_record)
            except (Exception, KeyError, TypeError) as exc:
                row["source_state_result"] = "FAIL"
                source_state_failures.append({
                    "sequence": sequence, "condition": condition,
                    "error": f"{type(exc).__name__}: {exc}"})
                continue
            if failed_attempt is None:
                row["source_state_result"] = "NOT-RUN"
                source_state_not_run.append({
                    "sequence": sequence, "condition": condition,
                    "reason": "no readable failure capture/control receipt"})
                continue
            try:
                _validate_source_condition(failed_attempt, condition)
                row["source_state_result"] = "PASS"
            except (Exception, KeyError, TypeError) as exc:
                if _control_evidence_missing(failed_attempt, condition):
                    row["source_state_result"] = "NOT-RUN"
                    source_state_not_run.append({
                        "sequence": sequence, "condition": condition,
                        "reason": f"{type(exc).__name__}: {exc}"})
                else:
                    row["source_state_result"] = "FAIL"
                    source_state_failures.append({
                        "sequence": sequence, "condition": condition,
                        "error": f"{type(exc).__name__}: {exc}"})
            continue
        payload_path = Path(row.get("payload_path", row["payload"]))
        sidecar = Path(f"{payload_path}.capture.json")
        receipt: dict[str, Any] | None = None
        try:
            receipt = _json(sidecar)
            _validate_campaign_binding(row, receipt, payload_path, run_record,
                                       verify_payload_hash=False)
        except (Exception, KeyError, TypeError) as exc:
            if receipt is None:
                row["source_state_result"] = "NOT-RUN"
                source_state_not_run.append({
                    "sequence": sequence, "condition": condition,
                    "payload": str(row.get("payload")),
                    "reason": f"{type(exc).__name__}: {exc}"})
            else:
                row["source_state_result"] = "FAIL"
                source_state_failures.append({
                    "sequence": sequence, "condition": condition,
                    "payload": str(row.get("payload")),
                    "error": f"{type(exc).__name__}: {exc}"})
        if receipt is not None and row.get("source_state_result") is None:
            try:
                _validate_source_condition(receipt, condition)
                row["source_state_result"] = "PASS"
            except (Exception, KeyError, TypeError) as exc:
                if _control_evidence_missing(receipt, condition):
                    row["source_state_result"] = "NOT-RUN"
                    source_state_not_run.append({
                        "sequence": sequence, "condition": condition,
                        "payload": str(row.get("payload")),
                        "reason": f"{type(exc).__name__}: {exc}"})
                else:
                    row["source_state_result"] = "FAIL"
                    source_state_failures.append({
                        "sequence": sequence, "condition": condition,
                        "payload": str(row.get("payload")),
                        "error": f"{type(exc).__name__}: {exc}"})

        try:
            if receipt is None:
                receipt = _json(sidecar)
            _validate_campaign_binding(row, receipt, payload_path, run_record,
                                       verify_payload_hash=True)
            _iq, analysis = read_tx021_raw32(
                payload_path, expected_condition=condition,
                expected_source_identity=expected_source_identity,
                expected_receiver_identity=expected_receiver_identity,
                expected_nonce=row.get("nonce"), expected_prefill=row.get("prefill"))
            validated_row = {
                **_report_row(row), **analysis["metrics"], "integrity_result": "PASS"}
            integrity_valid.append(validated_row)
            if row.get("source_state_result") == "PASS":
                validated_row["threshold_classification"] = "PENDING"
                analysis_valid.append(validated_row)
        except (Exception, KeyError, TypeError) as exc:
            integrity_failures.append({
                "sequence": sequence, "condition": condition,
                "payload": str(row.get("payload")),
                "error": f"{type(exc).__name__}: {exc}"})

    # Threshold eligibility requires both independent gates. A valid source
    # control with corrupt bytes remains source-state PASS but cannot enter q.
    analysis_valid = [row for row in integrity_valid
                      if row.get("source_state_result") == "PASS"]
    for validated_row in analysis_valid:
        condition = validated_row["condition"]
        q = float(validated_row["q_rms"])
        expected_pass = (q <= Q_THRESHOLD if condition in {"source-off", "arm-only"}
                         else q > Q_THRESHOLD)
        validated_row["threshold_classification"] = (
            "PASS" if expected_pass else "COUNTEREXAMPLE")
        if not expected_pass:
            threshold_counterexamples.append({
                "sequence": validated_row.get("sequence"),
                "block": validated_row.get("block"),
                "condition": condition, "q_rms": q,
                "threshold": Q_THRESHOLD,
                "rule": "controls <= threshold; bounded-active > threshold"})

    by_block: dict[int, dict[str, dict[str, Any]]] = {}
    for row in analysis_valid:
        by_block.setdefault(int(row["block"]), {})[row["condition"]] = row
    paired: list[dict[str, Any]] = []
    for block in sorted(by_block):
        members = by_block[block]
        if set(members) != set(CONDITIONS):
            continue
        off = members["source-off"]
        arm = members["arm-only"]
        active = members["bounded-active"]
        paired.append({
            "block": block,
            "q_source_off": off["q_rms"],
            "q_arm_only": arm["q_rms"],
            "q_bounded_active": active["q_rms"],
            "arm_only_minus_source_off_q": arm["q_rms"] - off["q_rms"],
            "bounded_active_minus_arm_only_q": active["q_rms"] - arm["q_rms"],
            "mean_complex_magnitude": {
                "source_off": off["mean_complex_magnitude"],
                "arm_only": arm["mean_complex_magnitude"],
                "bounded_active": active["mean_complex_magnitude"],
            },
        })
    complete = (len(rows) == 18 and len(integrity_valid) == 18 and
                len(analysis_valid) == 18 and not integrity_failures and
                not integrity_not_run and not source_state_failures and
                not source_state_not_run and len(paired) == 6)
    overall = ("FAIL" if threshold_counterexamples else
               "PASS" if complete else "INCONCLUSIVE")
    integrity_complete = (len(rows) == 18 and len(integrity_valid) == 18 and
                         not integrity_failures and not integrity_not_run)
    source_pass_count = sum(row.get("source_state_result") == "PASS" for row in rows)
    source_complete = (len(rows) == 18 and source_pass_count == 18 and
                       not source_state_failures and not source_state_not_run)
    threshold_result = ("FAIL" if threshold_counterexamples else
                        "PASS" if complete else "INCONCLUSIVE")
    return {
        "schema": "sdr8266-tx021-source-state-analysis/2",
        "result": overall,
        "research_disposition": overall,
        "acquisition_integrity": "PASS" if integrity_complete else (
            "FAIL" if integrity_failures else "NOT-RUN"),
        "integrity_valid_row_count": len(integrity_valid),
        "integrity_invalid_rows": integrity_failures,
        "integrity_not_run_rows": integrity_not_run,
        "source_state_validation": (
            "FAIL" if source_state_failures else
            "PASS" if source_complete else "INCONCLUSIVE"),
        "source_state_failed_rows": source_state_failures,
        "source_state_not_run_rows": source_state_not_run,
        "analysis_eligible_row_count": len(analysis_valid),
        "complete_block_count": len(paired),
        "paired_blocks_descriptive": paired,
        "primary_detector": {
            "metric": "q=sqrt(mean((A/512)^2+(B/512)^2)) over all 2,048 decoded words",
            "threshold": Q_THRESHOLD,
            "rule": "each valid source-off and ARM-only q <= 0.16; each valid bounded-active q > 0.16",
            "result": threshold_result,
            "counterexamples": threshold_counterexamples,
            "classification_counts": {
                condition: sum(item["condition"] == condition for item in analysis_valid)
                for condition in CONDITIONS},
        },
        "descriptive_metrics": {
            "q_by_condition": {
                condition: [item["q_rms"] for item in analysis_valid
                            if item["condition"] == condition]
                for condition in CONDITIONS},
            "mean_complex_magnitude_by_condition": {
                condition: [item["mean_complex_magnitude"] for item in analysis_valid
                            if item["condition"] == condition]
                for condition in CONDITIONS},
            "paired_deltas": paired,
            "role": "descriptive only; no paired delta determines the primary result",
        },
        "metrics": integrity_valid,
        "analysis_eligible_metrics": analysis_valid,
        "calibrated_interpretation": "NOT-CALIBRATED",
        "calibration_scope": (
            "code-domain relative screen only; no absolute RF interpretation, RF sample-clock "
            "calibration, power, frequency or ambient-RF determination"),
        "prior_art_interpretation": (
            "The fixed 0.16 threshold was proposed from PR #21 0.1.8 data and its retrospective "
            "application to four existing Board C 0.1.9 OFF/ACTIVE pairs. Those data are prior art, "
            "not validation or a fully unseen classifier test."),
    }
