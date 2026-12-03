from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from sdr8266 import uart_sync_diagnostic as diag
sys.path.insert(0, str(ROOT / "tools"))
from analyze_uart_sync_diagnostic import analyze as analyze_receipt  # noqa: E402


def _reply(length: int, receive_us: int, send_us: int) -> str:
    prefix = b"R" + struct.pack("<II", receive_us & 0xFFFFFFFF,
                                send_us & 0xFFFFFFFF)
    padding = bytes(0xA0 | ((index - 9) & 0x1F)
                    for index in range(9, length))
    return (prefix + padding).hex().upper()


def _plan(seed: int = 8266) -> dict:
    return {
        "schema": diag.PLAN_SCHEMA,
        "result": "NOT-RUN",
        "schedule_seed": seed,
        "schedule": diag.make_schedule(seed),
        "analysis_plan": diag.EXPECTED_ANALYSIS_PLAN,
        "scope": diag.EXPECTED_SCOPE,
    }


def _complete_run(plan: dict, fixed_path_ns: int = 150_000) -> dict:
    cells = []
    sequence_by_session: dict[tuple[str, int], int] = {}
    for cell in plan["schedule"]:
        key = (cell["board"], cell["baud"])
        sequence = sequence_by_session.get(key, 0)
        exchanges = []
        for repeat_index in range(1, diag.EXCHANGES_PER_CELL_BLOCK + 1):
            sequence += 1
            device_receive = sequence * 10_000
            device_service_us = 50
            device_send = device_receive + device_service_us
            # Request airtime and adapter/driver delay form a fixed intercept;
            # only the response's 8N1 airtime changes with reply length.
            request_and_path_ns = fixed_path_ns + (5 * 10 * 1_000_000_000) // cell["baud"]
            response_wire_ns = (cell["reply_bytes"] * 10 * 1_000_000_000) // cell["baud"]
            host_send = sequence * 10_000_000
            host_elapsed = device_service_us * 1_000 + request_and_path_ns + response_wire_ns
            exchanges.append({
                "repeat_index": repeat_index,
                "command": "SYNC\\n",
                "host_send_perf_counter_ns": host_send,
                "host_receive_perf_counter_ns": host_send + host_elapsed,
                "reply_hex": _reply(cell["reply_bytes"], device_receive, device_send),
            })
        sequence_by_session[key] = sequence
        cells.append({**cell, "length_ack": f"LEN {cell['reply_bytes']}",
                      "exchanges": exchanges})
    return {
        "schema": diag.RUN_SCHEMA,
        "result": "PASS",
        "schedule_result": "PASS",
        "restoration_result": "PASS",
        "schedule": plan["schedule"],
        "cells": cells,
        "target_tx_commands_sent": False,
        "capture_started": False,
    }


class UartSyncDiagnosticAnalysisTests(unittest.TestCase):
    def test_schedule_is_balanced_and_counterbalances_baud_order(self) -> None:
        schedule = diag.make_schedule(8266)
        self.assertEqual(len(schedule), 54)
        self.assertEqual({cell["exchange_count"] for cell in schedule}, {6})
        self.assertEqual({cell["reply_bytes"] for cell in schedule}, {9, 41, 73})
        for board in diag.BOARDS:
            board_cells = [cell for cell in schedule if cell["board"] == board]
            self.assertEqual(len(board_cells), 18)
            for baud in diag.BAUDS:
                for block in diag.BLOCKS:
                    group = [cell for cell in board_cells
                             if cell["baud"] == baud and cell["block"] == block]
                    self.assertEqual({cell["reply_bytes"] for cell in group}, {9, 41, 73})
        self.assertEqual(diag.EXPECTED_BAUD_ORDER["A"], (115200, 460800))
        self.assertEqual(diag.EXPECTED_BAUD_ORDER["B"], (460800, 115200))

    def test_8n1_prediction_is_ten_bits_per_byte(self) -> None:
        self.assertAlmostEqual(diag.expected_slope_ns_per_byte(115200), 86_805.5556, places=3)
        self.assertAlmostEqual(diag.expected_slope_ns_per_byte(460800), 21_701.3889, places=3)
        with self.assertRaises(ValueError):
            diag.expected_slope_ns_per_byte(921600)

    def test_synthetic_complete_run_passes_integrity_slope_and_clock_gates(self) -> None:
        plan = _plan()
        result = diag.analyze_run(plan, _complete_run(plan))
        self.assertEqual(result["integrity_gate"], "PASS")
        self.assertEqual(result["serialization_model_gate"], "PASS")
        self.assertEqual(result["diagnostic_clock_map_gate"], "PASS")
        self.assertTrue(result["transport_budget_met_in_diagnostic_image"])
        self.assertTrue(result["subsequent_source_screen_requires_own_session_clock_map"])
        self.assertEqual(len(result["serialization_slopes"]), 18)
        self.assertTrue(all(item["result"] == "PASS"
                            for item in result["serialization_slopes"]))
        self.assertEqual(len(result["clock_maps"]), 18)

    def test_long_fixed_path_can_fail_clock_gate_without_erasing_slope_pass(self) -> None:
        plan = _plan()
        result = diag.analyze_run(plan, _complete_run(plan, fixed_path_ns=3_000_000))
        self.assertEqual(result["serialization_model_gate"], "PASS")
        self.assertEqual(result["diagnostic_clock_map_gate"], "NO-GO")
        self.assertFalse(result["transport_budget_met_in_diagnostic_image"])
        self.assertTrue(result["subsequent_source_screen_requires_own_session_clock_map"])

    def test_incomplete_run_does_not_claim_slope_or_clock_pass(self) -> None:
        plan = _plan()
        run = _complete_run(plan)
        run["result"] = "FAIL"
        run["schedule_result"] = "STOPPED_FIRST_FAILURE"
        result = diag.analyze_run(plan, run)
        self.assertEqual(result["result"], "INCOMPLETE")
        self.assertEqual(result["integrity_gate"], "INCONCLUSIVE")
        self.assertEqual(result["serialization_model_gate"], "NOT-RUN")

    def test_complete_measurement_with_failed_restoration_is_not_overall_pass(self) -> None:
        plan = _plan()
        run = _complete_run(plan)
        run["restoration_result"] = "FAIL"

        result = diag.analyze_run(plan, run)

        self.assertEqual(result["measurement_result"], "PASS")
        self.assertEqual(result["restoration_gate"], "FAIL")
        self.assertEqual(result["result"], "FAIL_RESTORATION")

    def test_bad_padding_and_length_ack_are_rejected(self) -> None:
        plan = _plan()
        run = _complete_run(plan)
        cell_index = next(index for index, item in enumerate(run["cells"])
                          if item["reply_bytes"] > 9)
        frame = bytes.fromhex(run["cells"][cell_index]["exchanges"][0]["reply_hex"])
        run["cells"][cell_index]["exchanges"][0]["reply_hex"] = (
            frame[:-1] + b"X").hex()
        with self.assertRaisesRegex(ValueError, "padding"):
            diag.analyze_run(plan, run)

        run = _complete_run(plan)
        run["cells"][0]["length_ack"] = "LEN 41"
        with self.assertRaisesRegex(ValueError, "acknowledgement"):
            diag.analyze_run(plan, run)

    def test_plan_schedule_edit_and_rf_action_are_rejected(self) -> None:
        plan = _plan()
        plan["schedule"][0]["schedule_index"] = 99
        with self.assertRaisesRegex(ValueError, "schedule"):
            diag.analyze_run(plan, _complete_run(_plan()))

        plan = _plan()
        run = _complete_run(plan)
        run["target_tx_commands_sent"] = True
        with self.assertRaisesRegex(ValueError, "RF/capture"):
            diag.analyze_run(plan, run)


class UartSyncDiagnosticProvenanceTests(unittest.TestCase):
    def _write_inputs(self, directory: Path) -> tuple[Path, Path, dict, dict]:
        plan = _plan()
        plan["boards"] = {
            board: {"usb_identity_sha256": board * 64} for board in "ABC"
        }
        plan_path = directory / "preregistration.json"
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        run = _complete_run(plan)
        run["preregistration_file"] = plan_path.relative_to(ROOT).as_posix()
        run["preregistration_sha256"] = hashlib.sha256(plan_path.read_bytes()).hexdigest().upper()
        run["usb_identity_sha256_by_alias"] = {
            board: board * 64 for board in "ABC"
        }
        run_path = directory / "run.json"
        run_path.write_text(json.dumps(run), encoding="utf-8")
        return plan_path, run_path, plan, run

    def test_analyzer_accepts_run_bound_to_plan_and_all_three_identities(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            plan_path, run_path, _plan_data, _run_data = self._write_inputs(Path(directory))
            receipt = analyze_receipt(plan_path, run_path, Path(directory) / "analysis.json")

            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["analysis"]["restoration_gate"], "PASS")

    def test_analyzer_rejects_wrong_plan_hash_and_board_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            root = Path(directory)
            plan_path, run_path, _plan_data, run = self._write_inputs(root)
            run["preregistration_sha256"] = "0" * 64
            run_path.write_text(json.dumps(run), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not bound"):
                analyze_receipt(plan_path, run_path, root / "wrong-plan.json")

            run["preregistration_sha256"] = hashlib.sha256(
                plan_path.read_bytes()).hexdigest().upper()
            run["usb_identity_sha256_by_alias"]["C"] = "F" * 64
            run_path.write_text(json.dumps(run), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "fingerprints"):
                analyze_receipt(plan_path, run_path, root / "wrong-device.json")


if __name__ == "__main__":
    unittest.main()
