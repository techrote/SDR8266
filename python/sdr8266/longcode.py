"""Fail-closed controller for the fixed, bounded 31-chip ESP8266 pilot."""

from __future__ import annotations

import json
import hashlib
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

from .artifacts import append_suffix
from .formats import read_cf32
from .codedpilot_qualification import E4_SIGNED_CORRELATION_MINIMUM
from .pilot import (
    FIXED_VECTOR_PILOT_CODE_BITS,
    FIXED_VECTOR_PILOT_START_SEARCH_S,
    FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
    analyze_e4_code_sequence,
    analyze_complex_code_sequence,
    analyze_iq_magnitude_code_sequence,
)
from .rxwire import (
    MAX_RX_PLL_OFFSET_UNITS,
    RX_GAIN_PROFILES,
    RX_GAIN_PROFILE_FIXED,
    RX_PLL_OFFSET_UNIT_HZ,
    capture_rx,
)
from .serialbench import DEFAULT_BAUD, _connect, validate_candidate
from .txcontrol import (
    CustomTxCaptureError,
    _ARM_COMMAND,
    _ESTOP_COMMAND,
    _public_info,
    _read_line,
    _read_tx_info,
    _safe_shutdown,
    _shutdown_fields_passed,
    _shutdown_response_passed,
)


_START_COMMAND = b"TX START LONG_CODE_PILOT\n"
_STOP_REASON_PREFIX = "TX_STOPPED reason=long-code-pilot-complete radio=off shutdown_checks_passed=1 "
_ABSOLUTE_CORRELATION_MINIMUM = 0.80
_ACTIVE_BASELINE_MARGIN_MINIMUM = 0.20
_E4_ACTIVE_BASELINE_MARGIN_MINIMUM = 0.20
_E4_SYMBOL_WINDOW_FRACTION = 0.60
_REQUIRED_TX_FIRMWARE = "sdr8266-tx-fixed-2412"
_MINIMUM_TX_VERSION = (0, 1, 14)
_REQUIRED_CAPABILITY = "fixed-long-code-pilot"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _evidence_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(_REPO_ROOT).as_posix()
    except ValueError:
        return path.name


def _long_code_start_verified(line: str) -> bool:
    prefix = (
        f"TX_STARTING mode=fixed-long-code-pilot code_bits={FIXED_VECTOR_PILOT_CODE_BITS} "
        "symbols=31 symbol_ms=100 total_ms=3100 ask_mark=32 ask_space=63 "
        "space_gate=on gate=ASK max_symbol_lateness_us=5000 "
        "sdk_timer_gate_deadline_ms=3300 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
        "analog_scale_return_code="
    )
    return line.startswith(prefix) and line.endswith(" measured_rf_power=false")


def _long_code_completion_passed(line: str) -> bool:
    if not (line.startswith(_STOP_REASON_PREFIX) and _shutdown_fields_passed(line)):
        return False
    fields = dict(token.split("=", 1) for token in line.split() if "=" in token)
    try:
        return (
            fields.get("tx_mode") == "fixed-long-code-pilot"
            and fields.get("long_code_pilot_bits") == FIXED_VECTOR_PILOT_CODE_BITS
            and fields.get("long_code_pilot_symbols") == "31"
            and fields.get("previous_active") == "1"
            and fields.get("previous_gate_active") == "1"
            and fields.get("frame_bits_started") == "31"
            and fields.get("frame_symbol_updates") == "30"
            and int(fields.get("frame_max_symbol_lateness_us", "-1")) <= 5000
        )
    except ValueError:
        return False


def _analyze(
    prefix: Path,
    capture_receipt: dict[str, Any],
    *,
    iq_magnitude_envelope: bool = False,
) -> dict[str, Any]:
    iq, metadata = read_cf32(append_suffix(prefix, ".cf32"))
    analyzer = analyze_iq_magnitude_code_sequence if iq_magnitude_envelope else analyze_complex_code_sequence
    fit = analyzer(iq, float(metadata["sample_rate_hz"]), FIXED_VECTOR_PILOT_CODE_BITS)
    capture_receipt["long_code_pilot_analysis"] = fit
    return fit


def _supports_tx_long_code(info: dict[str, Any]) -> bool:
    if info.get("firmware") != _REQUIRED_TX_FIRMWARE:
        return False
    version = info.get("version")
    if not isinstance(version, str):
        return False
    parts = version.split(".")
    if len(parts) != 3 or any(not part.isascii() or not part.isdigit() for part in parts):
        return False
    return tuple(int(part) for part in parts) >= _MINIMUM_TX_VERSION


def _analyze_e4(prefix: Path, capture_receipt: dict[str, Any]) -> dict[str, Any]:
    raw_path = append_suffix(prefix, ".e4u32")
    metadata_path = append_suffix(prefix, ".e4u32.json")
    receipt_series = capture_receipt.get("e4_series")
    if not isinstance(receipt_series, dict):
        raise ValueError("receiver did not retain a paired E4 series receipt")
    raw = raw_path.read_bytes()
    sidecar_bytes = metadata_path.read_bytes()
    raw_hash = hashlib.sha256(raw).hexdigest()
    metadata_hash = hashlib.sha256(sidecar_bytes).hexdigest()
    if (receipt_series.get("raw_sha256") != raw_hash
            or receipt_series.get("metadata_sha256") != metadata_hash):
        raise ValueError("E4 raw data or metadata hash does not match the capture receipt")
    if len(raw) % 4:
        raise ValueError("E4 raw data is not a whole number of little-endian u32 values")
    metadata = json.loads(sidecar_bytes.decode("utf-8"))
    values = np.frombuffer(raw, dtype="<u4").copy()
    sample_rate_hz = float(metadata.get("e4_sample_rate_hz_derived", 0.0))
    if (metadata.get("format") != "SDR8266-E4U32-v1"
            or metadata.get("endianness") != "little"
            or metadata.get("raw_file") != raw_path.name
            or metadata.get("paired_iq_file") != append_suffix(prefix, ".cf32").name
            or metadata.get("sample_count") != int(values.size)
            or metadata.get("raw_sha256") != raw_hash
            or receipt_series.get("sample_count") != int(values.size)
            or not math.isfinite(sample_rate_hz)
            or sample_rate_hz <= 0):
        raise ValueError("E4 format, pairing, count, hash, or sample-rate metadata is inconsistent")
    iq_sample_rate_hz = float(capture_receipt.get("measurements", {}).get(
        "sample_rate_hz_observed_median", 0.0,
    ))
    stride = int(metadata.get("iq_sample_stride", 0))
    if (stride < 1 or not math.isfinite(iq_sample_rate_hz)
            or not math.isclose(sample_rate_hz * stride, iq_sample_rate_hz,
                                rel_tol=1e-6, abs_tol=1e-6)):
        raise ValueError("paired E4 and IQ sample cadences do not agree")
    fit = analyze_e4_code_sequence(
        values,
        sample_rate_hz,
        FIXED_VECTOR_PILOT_CODE_BITS,
        window_fraction=_E4_SYMBOL_WINDOW_FRACTION,
    )
    capture_receipt["e4_code_integrity"] = "PASS"
    capture_receipt["e4_long_code_pilot_analysis"] = fit
    return fit


def capture_long_code_pilot(
    source_port: str,
    receiver_port: str,
    source_alias: str,
    receiver_alias: str,
    output_prefix: str | Path,
    *,
    repeats: int = 3,
    sample_count: int = 4096,
    receiver_window_k: int = 12,
    receiver_gain_profile: str = RX_GAIN_PROFILE_FIXED,
    receiver_pll_offset_units: int | None = None,
    receiver_low_if_hz: int | None = None,
    receiver_low_if_decimation: int = 256,
) -> dict[str, Any]:
    """Capture matched off/on pairs for the fixed bounded 31-chip ASK code."""
    if source_alias.casefold() == receiver_alias.casefold():
        raise ValueError("TX source and receiver must use distinct board aliases")
    if source_port.casefold() == receiver_port.casefold():
        raise ValueError("TX source and receiver must use distinct serial ports")
    if isinstance(repeats, bool) or not isinstance(repeats, int) or not 1 <= repeats <= 3:
        raise ValueError("repeat count must be in 1..3")
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or not 2048 <= sample_count <= 4096:
        raise ValueError("receiver sample count must be in 2048..4096 for the 31-chip code")
    if (isinstance(receiver_window_k, bool) or not isinstance(receiver_window_k, int)
            or not 8 <= receiver_window_k <= 12):
        raise ValueError("receiver estimator window k must be an integer in 8..12")
    low_if = receiver_low_if_hz is not None
    if low_if and (isinstance(receiver_low_if_hz, bool)
                   or not isinstance(receiver_low_if_hz, int)
                   or not 20_000 <= receiver_low_if_hz <= 400_000):
        raise ValueError("receiver low-IF frequency must be an integer in 20000..400000 Hz")
    if (isinstance(receiver_low_if_decimation, bool)
            or not isinstance(receiver_low_if_decimation, int)
            or not 32 <= receiver_low_if_decimation <= 512):
        raise ValueError("receiver low-IF CIC decimation must be an integer in 32..512")
    if low_if and sample_count != 4096:
        raise ValueError("low-IF long-code capture requires 4096 output samples to fit the full start search")
    if receiver_pll_offset_units is None:
        receiver_pll_offset_units = 0 if low_if else 8
    if receiver_gain_profile not in RX_GAIN_PROFILES:
        raise ValueError(f"receiver gain profile must be one of {RX_GAIN_PROFILES}")
    if (not isinstance(receiver_pll_offset_units, int)
            or isinstance(receiver_pll_offset_units, bool)
            or abs(receiver_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"receiver PLL offset units must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    if low_if and receiver_pll_offset_units != 0:
        raise ValueError("low-IF supplies its own receiver LO offset; PLL offset units must be zero")

    prefix = Path(output_prefix)
    comparison_path = append_suffix(prefix, ".long-code-pilot.json")
    capture_prefixes = [
        prefix.with_name(f"{prefix.name}-{role}-{index:02d}")
        for index in range(1, repeats + 1)
        for role in ("baseline", "active")
    ]
    if comparison_path.exists():
        raise FileExistsError(f"refusing to overwrite existing evidence: {comparison_path}")
    for capture_prefix in capture_prefixes:
        for suffix in (".capture.json", ".cf32", ".cf32.json", ".e4u32",
                       ".e4u32.json", ".s26wire", ".partial.s26wire"):
            candidate = append_suffix(capture_prefix, suffix)
            if candidate.exists():
                raise FileExistsError(f"refusing to overwrite existing evidence: {candidate}")

    validate_candidate(source_port)
    validate_candidate(receiver_port)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    baseline_receipts: list[dict[str, Any]] = []
    active_receipts: list[dict[str, Any]] = []
    source_controls: list[dict[str, Any]] = []
    baseline_fits: list[dict[str, Any]] = []
    active_fits: list[dict[str, Any]] = []
    baseline_e4_fits: list[dict[str, Any]] = []
    active_e4_fits: list[dict[str, Any]] = []

    with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as source_ser:
        initial_info = _read_tx_info(source_ser)
        if not _supports_tx_long_code(initial_info):
            raise RuntimeError("long-code pilot requires fixed TX firmware 0.1.14 or later")
        if _REQUIRED_CAPABILITY not in str(initial_info.get("capabilities", "")).split(","):
            raise RuntimeError("TX firmware does not advertise fixed-long-code-pilot")
        if not _safe_shutdown(initial_info):
            raise RuntimeError("TX specimen must report radio=off before the long-code experiment")
        if initial_info.get("chip") != "ESP8266EX":
            raise RuntimeError("long-code pilot is restricted to the identified ESP8266EX specimen")
        if initial_info.get("ask") != 63 or initial_info.get("apwr_code") != 32:
            raise RuntimeError("long-code pilot requires fixed ASK63 / APWR32 controls")

        for index in range(1, repeats + 1):
            baseline_prefix = prefix.with_name(f"{prefix.name}-baseline-{index:02d}")
            baseline = capture_rx(
                receiver_port,
                receiver_alias,
                channel=1,
                sample_count=sample_count,
                window_k=receiver_window_k,
                owned_source_label=(
                    f"{source_alias} verified radio-off; fixed 31-chip code baseline; "
                    + (f"receiver channel 1 / 2412 MHz at {receiver_low_if_hz} Hz low IF"
                       if low_if else
                       f"receiver channel 1 / 2412 MHz at RX PLL offset {receiver_pll_offset_units}")
                ),
                output_prefix=baseline_prefix,
                timeout_s=25.0 if low_if else 8.0,
                prepare_receiver=True,
                decimation=1 if low_if else 16,
                gain_profile=receiver_gain_profile,
                pll_offset_units=receiver_pll_offset_units,
                low_if_hz=receiver_low_if_hz,
                low_if_decimation=receiver_low_if_decimation,
            )
            baseline["transmitter_state_verified_off"] = True
            baseline["receipt_file"] = _evidence_path(append_suffix(baseline_prefix, ".capture.json"))
            baseline_fits.append(_analyze(
                baseline_prefix, baseline, iq_magnitude_envelope=low_if,
            ))
            if not low_if:
                baseline_e4_fits.append(_analyze_e4(baseline_prefix, baseline))
            append_suffix(baseline_prefix, ".capture.json").write_text(
                json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8",
            )
            baseline_receipts.append(baseline)

            source_control: dict[str, Any] = {
                "device_alias": source_alias,
                "firmware": None,
                "arm_command_sent": False,
                "arm_response": None,
                "start_command_sent": False,
                "start_response": None,
                "start_ack_received_monotonic_s": None,
                "completion_response": None,
                "completion_verified": False,
                "estop_command_sent": False,
                "estop_response": None,
                "stop_verified": False,
                "final_info": None,
                "configuration": {
                    "band_scope": "2.4 GHz ISM only",
                    "channel": 1,
                    "center_frequency_hz": 2_412_000_000,
                    "code_bits": FIXED_VECTOR_PILOT_CODE_BITS,
                    "symbol_count": 31,
                    "symbol_duration_s": FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
                    "active_duration_s": len(FIXED_VECTOR_PILOT_CODE_BITS) * FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
                    "hard_gate_deadline_ms": 3300,
                    "max_symbol_lateness_us": 5000,
                    "ask_mark": 32,
                    "ask_space": 63,
                    "apwr_code": 32,
                    "power_codes_calibrated": False,
                    "absolute_rf_power_measured": False,
                    "receiver_sample_count": sample_count,
                    "receiver_window_k": receiver_window_k,
                    "receiver_sampling_method": (
                        "low-if-iq-magnitude-envelope" if low_if else "iq-est-complex"
                    ),
                    "receiver_decimation": 1 if low_if else 16,
                    "receiver_low_if_hz": receiver_low_if_hz,
                    "receiver_low_if_decimation": receiver_low_if_decimation if low_if else None,
                    "receiver_gain_profile": receiver_gain_profile,
                    "receiver_pll_offset_units": receiver_pll_offset_units,
                    "receiver_pll_offset_hz_requested": (
                        receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
                    ),
                },
            }
            source_controls.append(source_control)
            active_prefix = prefix.with_name(f"{prefix.name}-active-{index:02d}")
            active_receipt: dict[str, Any] | None = None
            capture_error: Exception | None = None

            def start_source() -> None:
                current_info = _read_tx_info(source_ser)
                source_control["firmware"] = _public_info(current_info)
                if not _safe_shutdown(current_info):
                    raise RuntimeError("TX source did not remain radio-off before arm")
                if not _supports_tx_long_code(current_info):
                    raise RuntimeError("TX fixed long-code firmware identity/version changed before arm")
                if _REQUIRED_CAPABILITY not in str(current_info.get("capabilities", "")).split(","):
                    raise RuntimeError("TX capability changed before arm; no source command sent")
                source_ser.reset_input_buffer()
                source_control["arm_command_sent"] = True
                source_ser.write(_ARM_COMMAND)
                source_control["arm_response"] = _read_line(
                    source_ser, 3.0, "TX_ARMED ",
                )
                if source_control["arm_response"] != (
                    "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                    "arm_ms=5000 radio=armed"
                ):
                    raise RuntimeError(f"long-code source arm was not verified: {source_control['arm_response']!r}")
                source_control["start_command_sent"] = True
                source_ser.write(_START_COMMAND)
                source_control["start_response"] = _read_line(
                    source_ser, 2.0, "TX_STARTING ",
                )
                if not _long_code_start_verified(source_control["start_response"] or ""):
                    raise RuntimeError(f"long-code pilot start was not verified: {source_control['start_response']!r}")
                source_control["start_ack_received_monotonic_s"] = time.monotonic()

            try:
                active_receipt = capture_rx(
                    receiver_port,
                    receiver_alias,
                    channel=1,
                    sample_count=sample_count,
                    window_k=receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} fixed 31-chip ASK code at 2412 MHz; "
                        + (f"receiver low IF {receiver_low_if_hz} Hz; " if low_if else
                           f"RX PLL offset {receiver_pll_offset_units}; ")
                        + "bounded 2.4 GHz ISM experiment"
                    ),
                    output_prefix=active_prefix,
                    timeout_s=25.0 if low_if else 8.0,
                    prepare_receiver=True,
                    before_capture=start_source,
                    decimation=1 if low_if else 16,
                    gain_profile=receiver_gain_profile,
                    pll_offset_units=receiver_pll_offset_units,
                    low_if_hz=receiver_low_if_hz,
                    low_if_decimation=receiver_low_if_decimation,
                )
            except Exception as exc:
                capture_error = exc
            finally:
                if source_control["arm_command_sent"]:
                    try:
                        source_control["completion_response"] = _read_line(
                            source_ser, 4.0, "TX_STOPPED ",
                        )
                        source_control["completion_verified"] = _long_code_completion_passed(
                            source_control["completion_response"] or "",
                        )
                        if not _shutdown_fields_passed(source_control["completion_response"] or ""):
                            source_control["estop_command_sent"] = True
                            source_ser.write(_ESTOP_COMMAND)
                            source_control["estop_response"] = _read_line(
                                source_ser, 2.0, "TX_STOPPED ",
                            )
                        final_info = _read_tx_info(source_ser)
                        source_control["final_info"] = _public_info(final_info)
                        line_safe = (
                            _shutdown_fields_passed(source_control["completion_response"] or "")
                            or _shutdown_response_passed(source_control["estop_response"] or "")
                        )
                        source_control["stop_verified"] = line_safe and _safe_shutdown(final_info)
                    except Exception as stop_error:
                        source_control["stop_failure"] = {
                            "type": type(stop_error).__name__,
                            "message": str(stop_error),
                        }
                        try:
                            source_ser.reset_input_buffer()
                            source_control["estop_command_sent"] = True
                            source_ser.write(_ESTOP_COMMAND)
                            source_control["estop_response"] = _read_line(
                                source_ser, 2.0, "TX_STOPPED ",
                            )
                            final_info = _read_tx_info(source_ser)
                            source_control["final_info"] = _public_info(final_info)
                            source_control["stop_verified"] = (
                                _shutdown_response_passed(source_control["estop_response"] or "")
                                and _safe_shutdown(final_info)
                            )
                        except Exception as estop_error:
                            source_control["estop_failure"] = {
                                "type": type(estop_error).__name__,
                                "message": str(estop_error),
                            }

            if capture_error is not None:
                raise CustomTxCaptureError(
                    f"long-code active capture {index} failed: {capture_error}",
                    baseline_receipts,
                    source_control,
                    capture_error,
                ) from capture_error
            assert active_receipt is not None
            active_receipt["transmission_control"] = source_control
            active_receipt["receipt_file"] = _evidence_path(
                append_suffix(active_prefix, ".capture.json"),
            )
            active_fit = _analyze(
                active_prefix, active_receipt, iq_magnitude_envelope=low_if,
            )
            if not low_if:
                active_e4_fit = _analyze_e4(active_prefix, active_receipt)
                active_e4_fits.append(active_e4_fit)
            append_suffix(active_prefix, ".capture.json").write_text(
                json.dumps(active_receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8",
            )
            active_receipts.append(active_receipt)
            active_fits.append(active_fit)
            if not source_control["stop_verified"] or not source_control["completion_verified"]:
                raise CustomTxCaptureError(
                    f"long-code source {index} failed completion/shutdown checks; further radio attempts are blocked",
                    baseline_receipts,
                    source_control,
                )

    pair_results = []
    for index, (baseline, active) in enumerate(zip(baseline_fits, active_fits), start=1):
        active_score = float(active["absolute_correlation"])
        baseline_score = float(baseline["absolute_correlation"])
        margin = active_score - baseline_score
        detected = (
            active_score >= _ABSOLUTE_CORRELATION_MINIMUM
            and margin >= _ACTIVE_BASELINE_MARGIN_MINIMUM
        )
        pair: dict[str, Any] = {
            "pair": index,
            "active_absolute_correlation": active_score,
            "baseline_absolute_correlation": baseline_score,
            "active_minus_baseline_correlation": margin,
            "active_start_offset_s": active["start_offset_s"],
            "active_observed_symbol_duration_s": active["observed_symbol_duration_s"],
            "pattern_detected": detected,
        }
        if not low_if:
            baseline_e4 = baseline_e4_fits[index - 1]
            active_e4 = active_e4_fits[index - 1]
            active_e4_score = float(active_e4["signed_correlation"])
            baseline_e4_score = float(baseline_e4["signed_correlation"])
            e4_margin = active_e4_score - baseline_e4_score
            e4_detected = (
                active_e4_score >= E4_SIGNED_CORRELATION_MINIMUM
                and e4_margin >= _E4_ACTIVE_BASELINE_MARGIN_MINIMUM
            )
            pair.update({
                "e4_active_signed_correlation": active_e4_score,
                "e4_baseline_signed_correlation": baseline_e4_score,
                "e4_active_minus_baseline_signed_correlation": e4_margin,
                "e4_active_start_offset_s": active_e4["start_offset_s"],
                "e4_active_observed_symbol_duration_s": active_e4["observed_symbol_duration_s"],
                "e4_pattern_detected": e4_detected,
            })
        pair_results.append(pair)

    capture_integrity = all(
        item.get("result") == "PASS"
        and item.get("frame_stats", {}).get("crc_errors") == 0
        and item.get("frame_stats", {}).get("sequence_gaps") == 0
        for item in baseline_receipts + active_receipts
    )
    if low_if:
        e4_integrity = all(
            item.get("e4_series") is not None
            and item.get("frame_stats", {}).get("e4_expected")
            == item.get("frame_stats", {}).get("e4_valid")
            for item in baseline_receipts + active_receipts
        )
    else:
        e4_integrity = all(
            item.get("e4_code_integrity") == "PASS"
            for item in baseline_receipts + active_receipts
        )
    source_stops = all(item.get("stop_verified") for item in source_controls)
    source_completions = all(item.get("completion_verified") for item in source_controls)
    complex_detection = bool(pair_results) and all(item["pattern_detected"] for item in pair_results)
    e4_detection = (not low_if and bool(pair_results)
                    and all(item["e4_pattern_detected"] for item in pair_results))
    metric_name = "low_if_iq_magnitude_envelope" if low_if else "complex_iq"
    if not capture_integrity or not e4_integrity or not source_stops or not source_completions:
        result = "FAIL"
    elif complex_detection or e4_detection:
        result = "PASS"
    else:
        result = "INCONCLUSIVE"

    comparison = {
        "mission": "SDR8266-RX-001 / SDR8266-TX-001",
        "claim_class": "PHYSICAL",
        "result": result,
        "device_alias": receiver_alias,
        "source_device_alias": source_alias,
        "receiver_firmware": active_receipts[-1].get("firmware"),
        "source_firmware": source_controls[-1].get("firmware"),
        "receiver_channel": 1,
        "source_channel": 1,
        "source_center_frequency_hz": 2_412_000_000,
        "fixed_code_bits": FIXED_VECTOR_PILOT_CODE_BITS,
        "symbol_count": len(FIXED_VECTOR_PILOT_CODE_BITS),
        "symbol_duration_s": FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
        "active_duration_s": len(FIXED_VECTOR_PILOT_CODE_BITS) * FIXED_VECTOR_PILOT_SYMBOL_DURATION_S,
        "hard_gate_deadline_ms": 3300,
        "receiver_sample_count": sample_count,
        "receiver_window_k": receiver_window_k,
        "receiver_sampling_method": (
            "low-if-iq-magnitude-envelope" if low_if else "iq-est-complex"
        ),
        "receiver_sample_decimation": receiver_low_if_decimation if low_if else 16,
        "receiver_low_if_hz": receiver_low_if_hz,
        "receiver_gain_profile": receiver_gain_profile,
        "receiver_pll_offset_units": receiver_pll_offset_units,
        "receiver_pll_offset_hz_requested": receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
        "baseline_captures": [item["receipt_file"] for item in baseline_receipts],
        "active_captures": [item["receipt_file"] for item in active_receipts],
        "receiver_capture_integrity": "PASS" if capture_integrity else "FAIL",
        "e4_capture_integrity": "PASS" if e4_integrity else "FAIL",
        "fixed_code_detection": "PASS" if complex_detection or e4_detection else "INCONCLUSIVE",
        "fixed_code_detection_by_metric": {
            metric_name: "PASS" if complex_detection else "INCONCLUSIVE",
            "e4_raw_register": (
                "NOT_RUN" if low_if else
                "PASS" if e4_detection else "INCONCLUSIVE"
            ),
        },
        "pattern_detection_thresholds": {
            metric_name: {
                "absolute_correlation_minimum": _ABSOLUTE_CORRELATION_MINIMUM,
                "active_minus_baseline_correlation_minimum": _ACTIVE_BASELINE_MARGIN_MINIMUM,
                "symbol_window_fraction": 0.40,
                "start_search_s": [0.0, FIXED_VECTOR_PILOT_START_SEARCH_S] if low_if else [0.0, 0.020],
                "polarity": "phase-rotation-invariant magnitude; absolute envelope polarity",
            },
            **({} if low_if else {"e4_raw_register": {
                "signed_correlation_minimum": E4_SIGNED_CORRELATION_MINIMUM,
                "active_minus_baseline_signed_correlation_minimum": _E4_ACTIVE_BASELINE_MARGIN_MINIMUM,
                "start_search_s": [0.0, FIXED_VECTOR_PILOT_START_SEARCH_S],
                "symbol_window_fraction": _E4_SYMBOL_WINDOW_FRACTION,
                "polarity": "mark-high-positive",
            }}),
            "all_pairs_required": True,
        },
        "pilot_completion": "PASS" if source_completions else "FAIL",
        "source_shutdown_checks": "PASS" if source_stops else "FAIL",
        "source_controls": source_controls,
        "pair_results": pair_results,
        "scope": (
            "The ESP8266 source issued one fixed 31-chip maximal-length ASK code at channel 1 / 2412 MHz. "
            "The source requires explicit ARM and START, starts radio-off, and has a 3.3 s hard gate for a "
            "3.1 s schedule. The receiver compares matched radio-off captures with bounded active captures. "
            + ("Low-IF CF32 is reduced to its magnitude envelope and fit over a 0.5 s timing search; E4 is "
               "retained for transfer integrity but is not used for code detection. " if low_if else
               "The host tests a phase-invariant complex-I/Q detector and a signed mark-high E4 register detector. ")
            + "ASK 32/63 and APWR code 32 are uncalibrated controls; this does not measure RF amplitude, "
            "spectrum, sensitivity, frequency accuracy, EIRP or compliance."
        ),
    }
    comparison_path.write_text(json.dumps(comparison, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    comparison["receipt_file"] = _evidence_path(comparison_path)
    return comparison
