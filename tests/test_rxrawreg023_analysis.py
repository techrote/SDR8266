from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxrawreg023_analysis import analyze_one_shot


class RxRawreg023OneShotAnalysisTests(unittest.TestCase):
    def _pair(self, *, ccounts=(100, 110, 210, 260),
              begin_elapsed_ns=100_000_000, tail=b""):
        temporary = tempfile.TemporaryDirectory()
        root = Path(temporary.name)
        wire_path = root / "capture.s26wire"
        last_iq, off_entry, off_return, pre_header = ccounts
        terminal = (
            "RX_END radio=off timing=ccount-v1 cpu_mhz=160 "
            f"last_iq_ccount={last_iq} off_entry_ccount={off_entry} "
            f"off_return_ccount={off_return} pre_header_ccount={pre_header}"
        )
        wire = b"synthetic-frame-prefix" + terminal.encode("ascii") + b"\n" + tail
        wire_path.write_bytes(wire)
        capture = {
            "schema": "sdr8266-iqest-raw-register-023-capture-v1",
            "result": "PASS" if begin_elapsed_ns <= 200_000_000 else "FAIL",
            "failure": None,
            "capture_data_status": "COMPLETE",
            "firmware_identity_expected": {
                "version": "0.2.3-rawreg",
                "image_sha256": "E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88",
                "cpu_mhz": 160,
                "serial_baud": 460800,
            },
            "capture_profile": {
                "channel": 1,
                "sample_count": 64,
                "window_k": 11,
                "decimation": 16,
                "pll_offset_units": 0,
            },
            "host_execution_provenance": {
                "experiment_id": "RXRAWREG-023-RADIOOFF-LOCAL-001",
                "verification_result": "PASS",
                "git_head": "a" * 40,
                "source_freeze_sha256": "b" * 64,
                "plan_sha256": "c" * 64,
                "execution_counts": {
                    "capture_attempts": 1,
                    "retries": 0,
                    "tx_commands": 0,
                },
            },
            "host_gate": {
                "limit_ns": 200_000_000,
                "rx_accept": "PASS",
                "rx_accept_elapsed_ns": 100_000_000,
                "rx_begin": "PASS" if begin_elapsed_ns <= 200_000_000 else "FAIL",
                "rx_begin_elapsed_ns": begin_elapsed_ns,
            },
            "post_terminal_quiet_check": {"result": "PASS", "window_ns": 25_000_000},
            "partial_observation_tail_bytes": 0,
            "partial_observation_tail_discarded_bytes": 0,
            "frame_stats": {
                "expected": 27,
                "valid": 27,
                "crc_errors": 0,
                "sequence_gaps": 0,
                "duplicate_or_reordered": 0,
                "malformed": 0,
                "resync_bytes": 0,
            },
            "terminal_acknowledgment_received": True,
            "rx_end_line": terminal,
            "raw_wire_file": wire_path.name,
            "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
            "raw_wire_bytes": len(wire),
            "raw_register_timing_diagnostic": {"line": terminal},
        }
        capture_path = root / "capture.capture.json"
        capture_raw = (json.dumps(capture, sort_keys=True, indent=2) + "\n").encode()
        capture_path.write_bytes(capture_raw)
        replay = {
            "schema": "sdr8266-iqest-raw-register-023-replay-v1",
            "result": "PASS",
            "capture_receipt_sha256": hashlib.sha256(capture_raw).hexdigest(),
            "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
            "raw_register_timing_diagnostic": {"line": terminal},
            "receiver_sample_timing": {"last_iq_ccount_u32": last_iq},
        }
        replay_path = root / "capture.replay.json"
        replay_path.write_text(json.dumps(replay), encoding="utf-8")
        return temporary, capture_path, replay_path

    def test_primary_ratio_uses_radio_off_call_over_local_cleanup_span(self) -> None:
        temporary, capture_path, replay_path = self._pair()
        self.addCleanup(temporary.cleanup)
        result = analyze_one_shot(capture_path, replay_path)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["acquisition_integrity"], "PASS")
        self.assertAlmostEqual(result["primary_metric"]["radio_off_fraction"], 100 / 160)
        self.assertEqual(result["primary_metric"]["classification"], "RADIO_OFF_MAJORITY")

    def test_wrap_safe_submajority_result_and_host_gate_are_separate(self) -> None:
        temporary, capture_path, replay_path = self._pair(
            ccounts=(0xFFFFFFF0, 0xFFFFFFFA, 0x10, 0x20),
            begin_elapsed_ns=200_000_001,
        )
        self.addCleanup(temporary.cleanup)
        result = analyze_one_shot(capture_path, replay_path)
        self.assertEqual(result["acquisition_integrity"], "PASS")
        self.assertEqual(result["receiver_local_timing"], "PASS")
        self.assertEqual(result["host_gates"]["rx_begin"], "FAIL")
        self.assertEqual(result["result"], "FAIL")
        self.assertAlmostEqual(result["primary_metric"]["radio_off_fraction"], 22 / 48)
        self.assertEqual(result["primary_metric"]["classification"], "RADIO_OFF_NOT_MAJORITY")

    def test_replay_must_bind_exact_capture_and_wire(self) -> None:
        temporary, capture_path, replay_path = self._pair()
        self.addCleanup(temporary.cleanup)
        replay = json.loads(replay_path.read_text(encoding="utf-8"))
        replay["capture_receipt_sha256"] = "0" * 64
        replay_path.write_text(json.dumps(replay), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "exact capture receipt"):
            analyze_one_shot(capture_path, replay_path)

    def test_trailing_wire_bytes_fail_terminal_integrity(self) -> None:
        temporary, capture_path, replay_path = self._pair(tail=b"TAIL")
        self.addCleanup(temporary.cleanup)
        with self.assertRaisesRegex(ValueError, "exact end"):
            analyze_one_shot(capture_path, replay_path)

    def test_zero_ccount_interval_is_rejected(self) -> None:
        temporary, capture_path, replay_path = self._pair(
            ccounts=(100, 100, 210, 260)
        )
        self.addCleanup(temporary.cleanup)
        with self.assertRaisesRegex(ValueError, "zero or ambiguous"):
            analyze_one_shot(capture_path, replay_path)

    def test_execution_ledger_rejects_retry_or_transmit(self) -> None:
        temporary, capture_path, replay_path = self._pair()
        self.addCleanup(temporary.cleanup)
        capture = json.loads(capture_path.read_text(encoding="utf-8"))
        capture["host_execution_provenance"]["execution_counts"]["tx_commands"] = 1
        capture_path.write_text(json.dumps(capture), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "exactly one attempt, no retry, no TX"):
            analyze_one_shot(capture_path, replay_path)

    def test_close_failure_after_verified_terminal_cannot_pass_acquisition(self) -> None:
        temporary, capture_path, replay_path = self._pair()
        self.addCleanup(temporary.cleanup)
        capture = json.loads(capture_path.read_text(encoding="utf-8"))
        capture["result"] = "FAIL"
        capture["failure"] = {
            "stage": "serial connection close", "type": "OSError",
            "message": "connection close failed after RX_END", "timed_out": False,
        }
        capture_path.write_text(json.dumps(capture, sort_keys=True, indent=2) + "\n",
                                encoding="utf-8")
        replay = json.loads(replay_path.read_text(encoding="utf-8"))
        replay["capture_receipt_sha256"] = hashlib.sha256(capture_path.read_bytes()).hexdigest()
        replay_path.write_text(json.dumps(replay, sort_keys=True, indent=2) + "\n",
                               encoding="utf-8")

        result = analyze_one_shot(capture_path, replay_path)

        self.assertEqual(result["capture_receipt_state"], "PASS")
        self.assertEqual(result["acquisition_integrity"], "FAIL")
        self.assertEqual(result["result"], "FAIL")


if __name__ == "__main__":
    unittest.main()
