from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from verify_raw32_tx_arm_probe import (  # noqa: E402
    _assert_safe_info,
    _empty_queue_check,
    _prefix_completion_shares_chunk,
    capture_bytes,
    parse_fields,
    verify,
)


class IndependentArmProbeVerifierTests(unittest.TestCase):
    def test_raw_field_parser_rejects_duplicate_and_incomplete_tokens(self) -> None:
        self.assertEqual(parse_fields(
            b"TX_ARMED channel=1 center_mhz=2412\r\n", b"TX_ARMED "),
            {"channel": "1", "center_mhz": "2412"})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_fields(
                b"TX_ARMED channel=1 channel=2\r\n", b"TX_ARMED ")
        with self.assertRaisesRegex(ValueError, "malformed"):
            parse_fields(b"TX_ARMED channel\r\n", b"TX_ARMED ")

    def test_capture_reconstruction_includes_overread_suffix(self) -> None:
        capture = {
            "schema": "sdr8266-serial-line-capture/2",
            "raw_bytes_hex": b"OK\n".hex(),
            "raw_bytes_length": 3,
            "trailing_bytes_hex": b"NEXT".hex(),
            "chunks": [{
                "data_hex": b"OK\nNEXT".hex(),
                "requested_bytes": 7,
                "read_source": "serial",
                "start_monotonic_ns": 10,
                "complete_monotonic_ns": 20,
            }],
        }
        raw, trailing, _chunks = capture_bytes(capture, label="fixture")
        self.assertEqual(raw, b"OK\n")
        self.assertEqual(trailing, b"NEXT")
        capture["chunks"][0]["data_hex"] = b"OK\n".hex()
        with self.assertRaisesRegex(ValueError, "raw and trailing"):
            capture_bytes(capture, label="tampered fixture")

    def test_historical_prefix_completion_is_bound_to_read_boundary(self) -> None:
        prefix = b"TX_ARMED channel=1 center_mhz=24"
        starts_in_prior, completes_with_remainder = (
            _prefix_completion_shares_chunk(
                [{"data_hex": (prefix + b"12").hex()}], prefix))
        self.assertFalse(starts_in_prior)
        self.assertTrue(completes_with_remainder)

        chunks = [
            {"data_hex": b"T".hex()},
            {"data_hex": b"X_ARMED channel=1 center_mhz=2412 rest".hex()},
        ]
        starts_in_prior, completes_with_remainder = (
            _prefix_completion_shares_chunk(chunks, prefix))
        self.assertTrue(starts_in_prior)
        self.assertTrue(completes_with_remainder)

        starts_in_prior, completes_with_remainder = (
            _prefix_completion_shares_chunk(
                [{"data_hex": prefix[:-1].hex()},
                 {"data_hex": (prefix[-1:]).hex()}], prefix))
        self.assertTrue(starts_in_prior)
        self.assertFalse(completes_with_remainder)

        starts_in_prior, completes_with_remainder = (
            _prefix_completion_shares_chunk(
                [{"data_hex": prefix.hex()}, {"data_hex": ""},
                 {"data_hex": b"later".hex()}], prefix))
        self.assertFalse(starts_in_prior)
        self.assertFalse(completes_with_remainder)

    def test_safe_info_requires_all_readback_and_shutdown_flags(self) -> None:
        info = {
            "type": "info", "firmware": "sdr8266-tx-fixed-2412",
            "version": "0.1.24", "protocol": 1, "chip": "ESP8266EX",
            "cpu_mhz": 80, "flash_bytes": 4_194_304, "radio": "off",
            "channel": 0, "center_mhz": 0, "tx_pll_offset_units": 0,
            "tx_window_ms": 0, "tx_clock_readback": False,
            "tx_clock_readback_available": False,
            "shutdown_checks_passed": True, "tone_gate_off_readback": True,
            "pbus_teardown_ok": True, "manual_mode_off_readback": True,
            "wifi_off_readback": True, "tx_clock_disable_issued": True,
        }
        _assert_safe_info(info, version="0.1.24")
        for key in ("shutdown_checks_passed", "tone_gate_off_readback",
                    "pbus_teardown_ok", "manual_mode_off_readback",
                    "wifi_off_readback", "tx_clock_disable_issued"):
            damaged = dict(info)
            damaged[key] = False
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "centered/off"):
                _assert_safe_info(damaged, version="0.1.24")

    def test_queue_guard_requires_exact_empty_snapshot_and_time_order(self) -> None:
        guard = {
            "pushback_bytes": 0, "serial_driver_bytes_waiting": 0,
            "total_observed_bytes_waiting": 0, "observed_monotonic_ns": 10,
            "scope": "instantaneous host queue check; bytes arriving afterward are not covered",
        }
        self.assertTrue(_empty_queue_check(guard, before_ns=10))
        self.assertFalse(_empty_queue_check(guard, before_ns=9))
        for field in ("pushback_bytes", "serial_driver_bytes_waiting",
                      "total_observed_bytes_waiting"):
            damaged = dict(guard)
            damaged[field] = 1
            self.assertFalse(_empty_queue_check(damaged))
        damaged = dict(guard)
        damaged["scope"] = "entirely empty future"
        self.assertFalse(_empty_queue_check(damaged))

    def test_saved_run_independently_replays_ack_stop_restore_and_timing(self) -> None:
        run_dir = ROOT / "evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z"
        receipt = verify(
            run_dir / "preregistration.json",
            run_dir / "run.json")
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["arm_response"]["raw_bytes_length"], 281)
        self.assertEqual(receipt["commands"]["arm_count"], 1)
        self.assertEqual(receipt["commands"]["start_count"], 0)
        timing = receipt["host_timing_context"]
        self.assertEqual(timing["first_nonempty_read_call_wait_ns"], 246_195_000)
        self.assertFalse(timing["first_read_call_exceeded_prior_per_read_timeout"])
        self.assertTrue(timing["first_chunk_total_elapsed_exceeded_prior_timeout"])
        self.assertTrue(timing["historical_prefix_started_in_prior_chunk"])
        self.assertTrue(
            timing["historical_prefix_completion_and_remainder_shared_one_chunk"])
        self.assertEqual(timing["first_post_prefix_nonempty_serial_read_wait_ns"], 22_000)
        self.assertEqual(
            receipt["gates"]["primary_arm_timing_matches_raw_chunk_replay"], "PASS")
        self.assertFalse(timing["inter_byte_wait_after_historical_prefix_measured"])


if __name__ == "__main__":
    unittest.main()
