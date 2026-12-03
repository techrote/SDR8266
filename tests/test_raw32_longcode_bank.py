from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "python"))

from sdr8266.pilot import FIXED_VECTOR_PILOT_CODE_BITS  # noqa: E402
from sdr8266.raw32_longcode_bank import (  # noqa: E402
    ACK_TO_GO_MIN_NS,
    BANK_ROWS,
    CODE_BITS,
    CORRELATION_THRESHOLD,
    METADATA_BYTES,
    PAYLOAD_BYTES,
    ROW_PERIOD_US,
    SAMPLES_PER_ROW,
    SOURCE_STATE_SCHEMA,
    _LONG_CODE_TX_PROFILE_021,
    _SOURCE_OFF_PROFILE_018,
    _crc32,
    _crc32_value,
    analyze_bank,
    build_synthetic_qualification,
    matched_code_correlation,
    row_q_values,
)
from sdr8266.rawburst018 import _expected_prefill_crc32  # noqa: E402


def _word(a: int, b: int, opaque: int) -> bytes:
    value = ((opaque & 0xFFF) << 20) | ((b & 0x3FF) << 10) | (a & 0x3FF)
    return struct.pack("<I", value)


def _raw_payload(row_q: list[float] | None = None) -> bytes:
    if row_q is None:
        row_q = [0.2 + 0.5 * int(bit) for bit in CODE_BITS] + [0.37]
    if len(row_q) != BANK_ROWS:
        raise ValueError("test fixture needs 32 row levels")
    output = bytearray()
    for row, level in enumerate(row_q):
        a = round(float(level) * 512)
        for sample in range(SAMPLES_PER_ROW):
            opaque = (0x123 + row + sample) & 0xFFF
            b = ((sample * 13 + row * 7) % 120) - 60
            output.extend(_word(a, b, opaque))
    return bytes(output)


def _direct_row_oracle(payload: bytes) -> list[float]:
    result = []
    for row in range(BANK_ROWS):
        squares = []
        for sample in range(SAMPLES_PER_ROW):
            offset = (row * SAMPLES_PER_ROW + sample) * 4
            word = int.from_bytes(payload[offset:offset + 4], "little")
            a = word & 0x3FF
            b = (word >> 10) & 0x3FF
            if a >= 512:
                a -= 1024
            if b >= 512:
                b -= 1024
            squares.append(a * a + b * b)
        result.append(math.sqrt(sum(squares) / SAMPLES_PER_ROW) / 512.0)
    return result


def _row_marker(sequence: int, index: int) -> int:
    return ((0x5AA << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))) ^ index


def _bank_fixture(directory: Path, *, row_q: list[float] | None = None) -> tuple[Path, Path, Path]:
    if row_q is None:
        row_q = [0.2 + 0.5 * int(bit) for bit in CODE_BITS] + [0.37]
    payload_path = directory / "bank.raw32"
    metadata_path = directory / "bank.metadata.bin"
    receipt_path = directory / "bank.bank.json"
    payload = _raw_payload(row_q)

    metadata = bytearray()
    rows = []
    for row in range(BANK_ROWS):
        scheduled = 1_000 + row * ROW_PERIOD_US
        start = scheduled + 10
        end = start + 60
        elapsed = 1_400 + row
        status = ((SAMPLES_PER_ROW + 1) << 16) | SAMPLES_PER_ROW
        changed = SAMPLES_PER_ROW
        metadata.extend(struct.pack("<IIIII", start, end, elapsed, status, changed))
        rows.append({
            "row": row,
            "start_us": start,
            "capture_end_us": end,
            "elapsed_cycles": elapsed,
            "status_word": status,
            "changed": changed,
            "expected_start_us": scheduled,
            "lateness_us": 10,
        })
    metadata = bytes(metadata)
    payload_path.write_bytes(payload)
    metadata_path.write_bytes(metadata)

    first_seq = 1
    prefill_crc = _expected_prefill_crc32("5AA", 2048, first_seq)
    bank_info = {
        "firmware": "sdr8266-rawburst",
        "version": "BANK32-0.1.2",
        "chip": "ESP8266EX",
        "cpu_mhz": 80,
        "flash_bytes": 4_194_304,
        "radio": "off",
        "rx_pll_offset_readback_available": False,
        "encoding": "CAP20-LSB20-S10",
        "raw32_capable": True,
        "raw32_encoding": "raw32-le-u32",
        "max_samples": 2_048,
        "raw32_bank_longcode_profile": True,
        "raw32_bank_capable": True,
        "raw32_bank_rows": 32,
        "raw32_bank_samples_per_row": 64,
        "raw32_bank_first_us": 1000,
        "raw32_bank_period_us": 100000,
        "raw32_bank_metadata_bytes": 640,
        "raw32_bank_time_sync": True,
        "serial_baud": 115200,
        "serial_format": "8N1",
        "rx_pll_offset_units": 0,
        "map_safe": True,
        "heap_free": 12_000,
    }
    payload_crc = _crc32(payload)
    metadata_crc = _crc32(metadata)
    receipt = {
        "schema": "sdr8266-raw32-bank-capture/1",
        "result": "PASS",
        "error": None,
        "go_attempted": True,
        "nonce": "1A2B3C4D",
        "files": {
            "payload": str(payload_path),
            "metadata": str(metadata_path),
            "receipt": str(receipt_path),
        },
        "bank_profile": {
            "version": "BANK32-0.1.2",
            "time_sync": True,
            "longcode_profile": True,
            "rows": 32,
            "samples_per_row": 64,
            "metadata_bytes": 640,
            "payload_bytes": 8192,
            "first_us": 1000,
            "period_us": 100000,
            "max_row_lateness_us": 1000,
        },
        "initial_info": dict(bank_info),
        "final_info": {"chip": "ESP8266EX", "radio": "off"},
        "host_timing_scope": "host serial command/delivery only; not a shared RF or sample clock",
        "device_timing_scope": "reported micros/CCOUNT describe CPU scheduling only",
        "ready": {
            "nonce": "1A2B3C4D", "first_seq": first_seq, "rows": 32,
            "samples": 64, "prefill": "5AA", "prefill_words": 2048,
            "prefill_mismatches": 0, "prefill_crc32": f"{prefill_crc:08X}",
            "lease_ms": 1500,
        },
        "start": {
            "nonce": "1A2B3C4D", "first_seq": first_seq, "rows": 32,
            "samples": 64, "first_us": 1000, "period_us": 100000,
        },
        "data": {
            "first_seq": first_seq, "rows": 32, "samples": 64,
            "metadata_bytes": 640, "payload_bytes": 8192,
            "metadata_crc32": metadata_crc, "payload_crc32": payload_crc,
            "prefill": "5AA",
        },
        "end": {
            "rows": 32, "changed": 2048, "outside": 0, "guard": 0,
            "radio_off": 1, "prefill_words": 2048, "prefill_mismatches": 0,
            "prefill_crc32": prefill_crc, "missed_deadlines": 0,
            "lease_ok": 1, "acquisition_us": rows[-1]["start_us"] + 1_000,
            "max_lateness_us": 10, "metadata_start_lateness_us_max": 10,
        },
        "integrity": {
            "metadata_crc32": "PASS", "payload_crc32": "PASS",
            "row_count": "PASS", "row_status": "PASS",
            "changed_count": "PASS", "prefill_marker": "PASS",
            "schedule_lateness": "PASS", "firmware_end_gates": "PASS",
        },
        "radio_off_verified": True,
        "payload_sha256": __import__("hashlib").sha256(payload).hexdigest().upper(),
        "metadata_sha256": __import__("hashlib").sha256(metadata).hexdigest().upper(),
        "payload_crc32_host": payload_crc,
        "metadata_crc32_host": metadata_crc,
        "rows": rows,
        "host_timing": {
            "go_write_start_monotonic_ns": 200_000_000,
            "go_write_complete_monotonic_ns": 200_001_000,
            "bankstart_line_received_monotonic_ns": 210_000_000,
        },
    }
    # Verify the fixture itself changes all 64 words in each row, as the bank
    # sidecar requires. Upper 12 bits deliberately differ from the 5AA marker.
    for row in range(BANK_ROWS):
        for sample in range(SAMPLES_PER_ROW):
            (word,) = struct.unpack_from("<I", payload, (row * SAMPLES_PER_ROW + sample) * 4)
            if word == _row_marker(first_seq + row, sample):
                raise AssertionError("test payload unexpectedly equals a marker")
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload_path, metadata_path, receipt_path


def _tx_status_fixture(version: str) -> dict[str, object]:
    info: dict[str, object] = {
        "type": "info",
        "firmware": "sdr8266-tx-fixed-2412",
        "version": version,
        "protocol": 1,
        "chip": "ESP8266EX",
        "flash_bytes": 4_194_304,
        "capabilities": (
            "fixed-toneburst,rawburst-window,fixed-ook-frame,fixed-ask-frame,"
            "fixed-ask-frame-profiles-0-1-2,fixed-envelope-pilot,"
            "fixed-envelope-pilot-10101010,fixed-envelope-pilot-11001100,"
            "fixed-long-code-pilot"
        ),
        "radio": "off",
        "channel": 0,
        "center_mhz": 0,
        "ask": 63,
        "apwr_code": 32,
        "tx_pll_offset_units": 0,
        "shutdown_checks_passed": True,
        "tone_gate_off_readback": True,
        "pbus_teardown_ok": True,
        "manual_mode_off_readback": True,
        "wifi_off_readback": True,
        "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }
    if version == "0.1.21":
        info["tx_clock_readback_available"] = False
    return {
        "result": "PASS",
        "claim_class": "PHYSICAL",
        "device_alias": "Board B",
        "action": "status",
        "firmware": info,
        "radio_off_verified": True,
        "shutdown_checks_passed": True,
        "tx_clock_readback_available": False,
    }


def _source_state_fixture(directory: Path, condition: str) -> Path:
    version = "0.1.18" if condition == "source-off" else "0.1.21"
    profile = dict(_SOURCE_OFF_PROFILE_018 if version == "0.1.18"
                   else _LONG_CODE_TX_PROFILE_021)
    arm_ack = (
        "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 "
        "radio=armed tx_clock_disable_issued=1 tx_clock_readback_available=false "
        "arm_tone_register_readback=0x00030400 arm_tone_gate_off_readback=1 "
        "phy_xtal_selector_sampled=1 requested_offset_helper_called=false"
    )
    response = (
        f"TX_STARTING mode=fixed-long-code-pilot code_bits={CODE_BITS} "
        "symbols=31 symbol_ms=100 total_ms=3100 ask_mark=32 ask_space=63 "
        "space_gate=on gate=ASK max_symbol_lateness_us=5000 "
        "sdk_timer_gate_deadline_ms=3300 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
        "analog_scale_return_code=0 measured_rf_power=false"
    )
    active_done = (
            "TX_STOPPED reason=long-code-pilot-complete radio=off "
            "shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 "
            "manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 "
            "tx_clock_readback=false previous_active=1 previous_gate_active=1 "
            "tx_mode=fixed-long-code-pilot frame_profile_id=0 frame_bits_started=31 "
            "frame_symbol_updates=30 frame_max_symbol_lateness_us=80 pilot_pattern_bits=none "
            f"long_code_pilot_bits={CODE_BITS} long_code_pilot_symbols=31 "
            "previous_pll_offset_units=0 pll_offset_center_restore_issued=0"
    )
    arm_only_done = (
        "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
        "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
        "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
        "previous_active=0 previous_gate_active=0 tx_mode=none frame_profile_id=0 "
        "frame_bits_started=0 frame_symbol_updates=0 frame_max_symbol_lateness_us=0 "
        "pilot_pattern_bits=none long_code_pilot_bits=none long_code_pilot_symbols=0 "
        "previous_pll_offset_units=0 pll_offset_center_restore_issued=0"
    )
    source_state: dict[str, object] = {
        "schema": SOURCE_STATE_SCHEMA,
        "condition": condition,
        "result": "PASS",
        "board_alias": "B",
        "port": "COM24",
        "usb_identity_sha256": "A" * 64,
        "firmware_profile": profile,
        "installed_image_readback": (
            "NOT-READ; status identifies firmware/version only"
            if version == "0.1.18" else None
        ),
        "installed_image_readback_sha256": (
            None if version == "0.1.18" else profile["image_sha256"]
        ),
        "status_before": _tx_status_fixture(version),
        "status_after": _tx_status_fixture(version),
        "arm_command_attempted": condition != "source-off",
        "arm_command": None if condition == "source-off" else "TX ARM LOW_POWER_ISM_2412",
        "arm_ack": None if condition == "source-off" else arm_ack,
        "start_command_attempted": condition == "bounded-active",
        "start_command": "TX START LONG_CODE_PILOT" if condition == "bounded-active" else None,
        "start_ack": response if condition == "bounded-active" else None,
        "stop_command_attempted": condition == "arm-only",
        "stop_command": "TX ESTOP" if condition == "arm-only" else None,
        "done_ack": (
            active_done if condition == "bounded-active" else
            arm_only_done if condition == "arm-only" else None
        ),
        "natural_completion": condition == "bounded-active",
        "tone_gate_off_readback": True,
        "tx_clock_readback": False,
        "tx_clock_disable_issued": True,
        "wifi_off_readback": True,
        "shutdown_checks_passed": True,
        "radio_off_verified": True,
        "host_timing": {
            "arm_command_write_start_monotonic_ns": 100_000_000 if condition != "source-off" else None,
            "arm_command_write_complete_monotonic_ns": 101_000_000 if condition != "source-off" else None,
            "arm_ack_received_monotonic_ns": 105_000_000 if condition != "source-off" else None,
            "start_command_write_start_monotonic_ns": 180_000_000 if condition == "bounded-active" else None,
            "start_command_write_complete_monotonic_ns": 181_000_000 if condition == "bounded-active" else None,
            "start_ack_received_monotonic_ns": 185_000_000 if condition == "bounded-active" else None,
        },
    }
    path = directory / "source-state.json"
    path.write_text(json.dumps(source_state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


class Raw32LongCodeBankTests(unittest.TestCase):
    def test_fixed_code_source_matches_the_analyzer(self) -> None:
        self.assertEqual(CODE_BITS, FIXED_VECTOR_PILOT_CODE_BITS)
        self.assertEqual(len(CODE_BITS), 31)

    def test_row_q_matches_independent_direct_byte_oracle(self) -> None:
        payload = _raw_payload()
        self.assertEqual(len(payload), PAYLOAD_BYTES)
        actual = row_q_values(payload)
        expected = _direct_row_oracle(payload)
        self.assertEqual(len(actual), BANK_ROWS)
        for observed, oracle in zip(actual, expected):
            self.assertTrue(math.isclose(observed, oracle, rel_tol=1e-15, abs_tol=1e-15))
        with self.assertRaisesRegex(ValueError, "2,048"):
            row_q_values(payload[:-4])

    def test_prefill_crc_hex_parser_requires_eight_uppercase_digits(self) -> None:
        self.assertEqual(_crc32_value("DEADBEEF", "prefill CRC"), 0xDEADBEEF)
        with self.assertRaisesRegex(ValueError, "unsigned 32-bit value"):
            _crc32_value("deadbeef", "prefill CRC")

    def test_exact_polarities_score_and_row_31_is_a_guard(self) -> None:
        positive = [2.0 if bit == "1" else 0.25 for bit in CODE_BITS] + [1_000_000.0]
        inverse = [0.25 if bit == "1" else 2.0 for bit in CODE_BITS] + [-1_000_000.0]
        for values in (positive, inverse):
            score = matched_code_correlation(values)
            self.assertEqual(score["score_gate"], "ABOVE-THRESHOLD")
            self.assertAlmostEqual(score["absolute_correlation"], 1.0)
            self.assertFalse(score["guard_row_used"])
        constant = matched_code_correlation([0.5] * 32)
        self.assertIsNone(constant["absolute_correlation"])
        self.assertEqual(constant["score_gate"], "NOT-SCORED")

    def test_no_alignment_search_and_unrelated_pattern_stays_below_gate(self) -> None:
        bits = [int(bit) for bit in CODE_BITS]
        shifted = bits[1:] + bits[:1]
        unrelated = [float(bit) for bit in shifted] + [0.5]
        score = matched_code_correlation(unrelated)
        self.assertLess(score["absolute_correlation"], CORRELATION_THRESHOLD)
        self.assertEqual(score["row_mapping"], "rows 0..30 map directly to chips 0..30; no alignment search")

    def test_valid_future_profile_analyzes_but_does_not_claim_source_association(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state = _source_state_fixture(directory, "bounded-active")
            report = analyze_bank(
                payload, metadata, receipt, condition="bounded-active",
                source_state_path=source_state,
            )
            self.assertEqual(report["result"], "PASS")
            self.assertEqual(report["metric"]["score_gate"], "ABOVE-THRESHOLD")
            self.assertEqual(report["source_state_eligibility"]["result"], "PASS")
            self.assertTrue(report["source_state_eligibility"]["natural_done_verified"])
            self.assertEqual(report["physical_detection"], "INCONCLUSIVE")
            self.assertIn("single capture", report["scientific_disposition"])
            self.assertEqual(report["metric"]["row_q_values"][-1]["role"], "guard")
            self.assertFalse(report["metric"]["guard_row_used"])

    def test_source_off_requires_positive_board_b_off_snapshots_and_no_events(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state_path = _source_state_fixture(directory, "source-off")
            report = analyze_bank(payload, metadata, receipt, condition="source-off",
                                  source_state_path=source_state_path)
            self.assertEqual(report["source_state_eligibility"]["result"], "PASS")
            self.assertEqual(report["source_state_eligibility"]["firmware_version"], "0.1.18")
            self.assertFalse(report["source_state_eligibility"]["active_event_present"])

            state = json.loads(source_state_path.read_text(encoding="utf-8"))
            state["start_command_attempted"] = True
            state["start_command"] = "TX START LONG_CODE_PILOT"
            source_state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no ARM/START/DONE"):
                analyze_bank(payload, metadata, receipt, condition="source-off",
                             source_state_path=source_state_path)

    def test_control_state_required_and_active_event_file_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            with self.assertRaisesRegex(ValueError, "required for every condition"):
                analyze_bank(payload, metadata, receipt, condition="source-off")

            source_state_path = _source_state_fixture(directory, "source-off")
            state = json.loads(source_state_path.read_text(encoding="utf-8"))
            state["active_event"] = {"schema": "active-event/1", "start_ack": "TX_STARTING ..."}
            source_state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "separate active-event"):
                analyze_bank(payload, metadata, receipt, condition="source-off",
                             source_state_path=source_state_path)

            legacy_event_path = directory / "legacy-active-event.json"
            legacy_event_path.write_text(json.dumps({
                "schema": "sdr8266-raw32-longcode-source-event/1",
                "command": "TX START LONG_CODE_PILOT",
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "source state schema"):
                analyze_bank(payload, metadata, receipt, condition="bounded-active",
                             source_state_path=legacy_event_path)

    def test_arm_only_requires_gate_off_arm_ack_estop_and_no_start(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state_path = _source_state_fixture(directory, "arm-only")
            report = analyze_bank(payload, metadata, receipt, condition="arm-only",
                                  source_state_path=source_state_path)
            self.assertEqual(report["source_state_eligibility"]["result"], "PASS")
            self.assertTrue(report["source_state_eligibility"]["arm_ack_gate_off_verified"])
            self.assertFalse(report["source_state_eligibility"]["start_command_attempted"])

            state = json.loads(source_state_path.read_text(encoding="utf-8"))
            state["start_command_attempted"] = True
            state["start_command"] = "TX START LONG_CODE_PILOT"
            source_state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ARM-only requires|no TX START|no TX START"):
                analyze_bank(payload, metadata, receipt, condition="arm-only",
                             source_state_path=source_state_path)

            state = json.loads(_source_state_fixture(directory, "arm-only").read_text(encoding="utf-8"))
            state["arm_ack"] = state["arm_ack"].replace(
                "arm_tone_gate_off_readback=1", "arm_tone_gate_off_readback=0"
            )
            source_state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ARM command/ACK"):
                analyze_bank(payload, metadata, receipt, condition="arm-only",
                             source_state_path=source_state_path)

    def test_active_rejects_wrong_board_version_schedule_or_final_off(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state_path = _source_state_fixture(directory, "bounded-active")
            base_state = json.loads(source_state_path.read_text(encoding="utf-8"))
            cases = (
                ("board_alias", "C", "Board B"),
                ("firmware_profile", {**_LONG_CODE_TX_PROFILE_021, "version": "0.1.18"}, "registered Board B TX profile"),
                ("firmware_profile", {**_LONG_CODE_TX_PROFILE_021, "channel": 6}, "registered Board B TX profile"),
                ("radio_off_verified", False, "safe state"),
            )
            for field, bad_value, message in cases:
                state = json.loads(json.dumps(base_state))
                state[field] = bad_value
                source_state_path.write_text(json.dumps(state), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    analyze_bank(payload, metadata, receipt, condition="bounded-active",
                                 source_state_path=source_state_path)

            state = json.loads(json.dumps(base_state))
            state["start_ack"] = state["start_ack"].replace(CODE_BITS, "0" * 31)
            source_state_path.write_text(json.dumps(state), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "fixed 31-chip profile"):
                analyze_bank(payload, metadata, receipt, condition="bounded-active",
                             source_state_path=source_state_path)

    def test_start_go_rejects_bad_ack_to_go_interval(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state_path = _source_state_fixture(directory, "bounded-active")
            source = json.loads(source_state_path.read_text(encoding="utf-8"))
            source["host_timing"]["start_ack_received_monotonic_ns"] = 199_000_000
            source_state_path.write_text(json.dumps(source), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "10..50 ms"):
                analyze_bank(payload, metadata, receipt, condition="bounded-active",
                             source_state_path=source_state_path)

    def test_start_write_to_go_uses_90ms_ceiling_and_bankstart_uses_15ms_guard(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state_path = _source_state_fixture(directory, "bounded-active")
            state = json.loads(source_state_path.read_text(encoding="utf-8"))
            state["host_timing"]["start_command_write_start_monotonic_ns"] = 120_000_000
            state["host_timing"]["start_command_write_complete_monotonic_ns"] = 121_000_000
            source_state_path.write_text(json.dumps(state), encoding="utf-8")
            report = analyze_bank(payload, metadata, receipt, condition="bounded-active",
                                  source_state_path=source_state_path)
            self.assertEqual(report["source_state_eligibility"]["source_write_to_go_ms"], 80.0)

            too_late = json.loads(source_state_path.read_text(encoding="utf-8"))
            too_late["host_timing"]["start_command_write_start_monotonic_ns"] = 109_000_000
            too_late["host_timing"]["start_command_write_complete_monotonic_ns"] = 110_000_000
            source_state_path.write_text(json.dumps(too_late), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "derived 90 ms ceiling"):
                analyze_bank(payload, metadata, receipt, condition="bounded-active",
                             source_state_path=source_state_path)

            source_state_path = _source_state_fixture(directory, "bounded-active")
            bank = json.loads(receipt.read_text(encoding="utf-8"))
            bank["host_timing"]["bankstart_line_received_monotonic_ns"] = 216_000_000
            receipt.write_text(json.dumps(bank), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "write-to-BANKSTART.*15 ms"):
                analyze_bank(payload, metadata, receipt, condition="bounded-active",
                             source_state_path=source_state_path)

    def test_bounded_active_requires_exact_natural_done_counters_and_lateness(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state_path = _source_state_fixture(directory, "bounded-active")
            original = json.loads(source_state_path.read_text(encoding="utf-8"))
            rejected_done_lines = (
                ("frame_bits_started=31", "frame_bits_started=30"),
                ("frame_symbol_updates=30", "frame_symbol_updates=29"),
                ("frame_max_symbol_lateness_us=80", "frame_max_symbol_lateness_us=5001"),
            )
            for old, new in rejected_done_lines:
                state = json.loads(json.dumps(original))
                state["done_ack"] = state["done_ack"].replace(old, new)
                source_state_path.write_text(json.dumps(state), encoding="utf-8")
                with self.subTest(field=old), self.assertRaisesRegex(
                    ValueError, "finish naturally"
                ):
                    analyze_bank(payload, metadata, receipt, condition="bounded-active",
                                 source_state_path=source_state_path)

    def test_start_go_requires_successful_exact_source_completion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _payload, _metadata, receipt_path = _bank_fixture(directory)
            source_path = _source_state_fixture(directory, "bounded-active")
            source = json.loads(source_path.read_text(encoding="utf-8"))
            bank_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            source["done_ack"] = source["done_ack"].replace(
                "reason=long-code-pilot-complete", "reason=long-code-pilot-hard-timeout"
            )
            source_path.write_text(json.dumps(source), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "finish naturally"):
                analyze_bank(_payload, _metadata, receipt_path,
                             condition="bounded-active", source_state_path=source_path)

    def test_rejects_tampered_payload_and_wrong_bank_period(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state = _source_state_fixture(directory, "source-off")
            original = payload.read_bytes()
            payload.write_bytes(original[:-1] + bytes([original[-1] ^ 0x01]))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                analyze_bank(payload, metadata, receipt, condition="source-off",
                             source_state_path=source_state)

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            payload, metadata, receipt = _bank_fixture(directory)
            source_state = _source_state_fixture(directory, "source-off")
            sidecar = json.loads(receipt.read_text(encoding="utf-8"))
            sidecar["bank_profile"]["period_us"] = 3_000
            receipt.write_text(json.dumps(sidecar), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "period_us"):
                analyze_bank(payload, metadata, receipt, condition="source-off",
                             source_state_path=source_state)

    def test_saved_synthetic_receipt_reproduces_exactly(self) -> None:
        saved_path = REPO_ROOT / "evidence/derived/raw32-longcode-bank-synthetic-qualification-20261202.json"
        self.assertTrue(saved_path.is_file(), "generate the deterministic receipt before this test")
        expected = json.loads(saved_path.read_text(encoding="utf-8"))
        actual = build_synthetic_qualification(repo_root=REPO_ROOT)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["physical_detection"], "NOT-RUN")
        self.assertEqual(actual["result"], "PASS")
        self.assertEqual(actual["metric"]["threshold"], 0.80)
        self.assertFalse(actual["gates"]["q_0_16_per_row_used"])
        self.assertFalse(actual["gates"]["crc_claim"])
        self.assertEqual(len(actual["results_by_class"]), 7)
        for skew_class in (
            "positive-timing-skew-minus-5000ppm",
            "positive-timing-skew-plus-5000ppm",
        ):
            self.assertGreaterEqual(
                actual["results_by_class"][skew_class]["positive_pass_rate"], 0.99
            )
            edge_cases = actual["results_by_class"][skew_class]["timing_edge_cases"]
            self.assertEqual(
                {item["case"] for item in edge_cases},
                {"phase-minimum", "phase-maximum"}
                | ({"source-chip-transition"} if "minus" in skew_class else set()),
            )
            self.assertTrue(all(item["sampled_fixed_code_exactly"] for item in edge_cases))
            self.assertTrue(all(item["above_frozen_threshold"] for item in edge_cases))
        self.assertEqual(
            actual["synthetic_model"]["timing_skew_model"]["row0_phase_after_chip0_ms"],
            [20.0, 67.5],
        )
        self.assertIn("was measured", actual["synthetic_model"]["timing_skew_model"]["interpretation"])
        examples = actual["synthetic_model"]["unrelated_balanced_code_examples"]
        self.assertEqual(len(examples), 3)
        self.assertTrue(all(item["same_mark_count_as_target"] for item in examples))
        self.assertTrue(all(
            item["absolute_binary_code_correlation_to_target"] < CORRELATION_THRESHOLD
            for item in examples
        ))


if __name__ == "__main__":
    unittest.main()
