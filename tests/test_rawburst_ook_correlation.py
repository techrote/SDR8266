from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "python"))
sys.path.insert(0, str(REPO))

from tests.test_rawburst_offset import _capture_receipt
from tools.analyze_rawburst_ook_correlation import qualify
from tools.run_rawburst_ook_correlation import (
    BLOCK_COUNT, CONDITIONS, CONDITION_BY_ID, make_preregistration,
    run_scan, validate_preregistration, write_preregistration,
)


def _decorate_receipt(receipt_path: Path, *, tx: int, rx: int,
                      symbol: int, block: int, condition_id: str,
                      iq: np.ndarray) -> dict[str, Any]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    gate = symbol
    receipt["source_pll_offset_units_requested"] = tx
    receipt["receiver_pll_offset_units_requested"] = rx
    receipt["source_control"] = {
        "start": {
            "source_pll_offset_units_requested": tx,
            "target_symbol_index": symbol,
            "target_symbol_gate_expected": gate,
            "start_ack": (
                "TX_STARTING mode=fixed-ook-frame frame_profile_id=0 "
                "frame_hex=55d301a5f5 "
                + (f"pll_offset_units={tx}" if tx else "")
            ),
            "initial_firmware": {"version": "0.1.19"},
        },
        "capture_gate_check": {
            "tx_active_readback": True,
            "tone_gate_register_readback": True,
            "pattern_mode": "fixed-ook-frame",
            "pattern_symbol_index": symbol,
            "pattern_gate_expected": gate,
            "ask_code_readback": 63,
            "remaining_us_lower_bound_at_host_reply": 25000,
        },
        "capture_timing": {
            "source_finish_after_data_header": True,
            "data_header_to_source_stop_complete_ms": 0.4,
        },
        "finish": {
            "stop_ack": (
                "TX_STOPPED reason=operator-stop radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                "previous_active=1 tx_mode=fixed-ook-frame "
                f"frame_bits_started={symbol + 1} "
                f"previous_pll_offset_units={tx} "
                f"pll_offset_center_restore_issued={int(tx != 0)}"
            ),
            "shutdown_checks_passed": True,
            "pll_offset_center_restore_verified": True,
            "final_firmware": {
                "radio": "off", "tx_pll_offset_units": 0,
                "tx_pll_offset_center_restore_issued": tx != 0,
            },
        },
    }
    receipt["receiver_pll_center_restore_issued"] = rx != 0
    receipt["payload_sha256"] = hashlib.sha256(
        Path(receipt["payload_file"]).read_bytes()).hexdigest().upper()
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    return receipt


def _synthetic_run(root: Path, *, correlated: bool) -> Path:
    plan = make_preregistration("2026-11-29T20:00:00Z")
    plan_path = root / "preregistration.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    rng = np.random.default_rng(8266)
    sequence: list[dict[str, Any]] = []
    block_metrics: dict[str, dict[int, np.ndarray]] = {}
    for plan_row in plan["sequence"]:
        condition = CONDITION_BY_ID[plan_row["condition_id"]]
        symbol = int(plan_row["source_symbol_index"])
        condition_id = str(plan_row["condition_id"])
        shared = block_metrics.setdefault(plan_row["pair_id"], {})
        if symbol not in shared:
            base = (0.2 + 0.12j) + (
                rng.normal(0, 0.025, 2048) + 1j * rng.normal(0, 0.025, 2048)
            )
            shared[0] = base
            is_plus = condition_id.startswith("plus6")
            if correlated and is_plus:
                tone = 0.12 * np.exp(2j * np.pi * 0.037 * np.arange(2048))
                shared[1] = base + tone
            else:
                shared[1] = base.copy()
        iq = shared[symbol]
        receipt_path = _capture_receipt(
            root, f"cap-{plan_row['capture_index']:03d}",
            int(condition["tx"]), iq, int(condition["rx"]),
        )
        receipt = _decorate_receipt(
            receipt_path,
            tx=int(condition["tx"]), rx=int(condition["rx"]),
            symbol=symbol, block=int(plan_row["block_index"]),
            condition_id=condition_id, iq=iq,
        )
        sequence.append({
            **plan_row,
            "source_pll_offset_units_requested": condition["tx"],
            "receiver_pll_offset_units_requested": condition["rx"],
            "capture_result": "PASS",
            "capture_receipt_file": receipt_path.as_posix(),
            "payload_sha256": receipt["payload_sha256"],
        })
    run = {
        "claim_class": "PHYSICAL", "experiment": plan["experiment"],
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS",
        "preregistration_file": plan_path.as_posix(),
        "sample_count": plan["sample_count"],
        "sample_rate_hz_user_supplied": plan["sample_rate_hz_user_supplied"],
        "sample_rate_is_physical_measurement": False,
        "capture_count": 96, "sequence": sequence,
    }
    run_path = root / "scan-run.json"
    run_path.write_text(json.dumps(run), encoding="utf-8")
    return run_path


class RawBurstOokCorrelationTests(unittest.TestCase):
    def test_plan_balances_states_and_randomizes_conditions_by_block(self) -> None:
        plan = make_preregistration("2026-11-29T20:00:00Z")
        validate_preregistration(plan)
        self.assertEqual(len(plan["sequence"]), 96)
        for block in range(1, BLOCK_COUNT + 1):
            rows = [row for row in plan["sequence"] if row["block_index"] == block]
            self.assertEqual(len(rows), 8)
            self.assertEqual({row["condition_id"] for row in rows},
                             {condition["condition_id"] for condition in CONDITIONS})
            self.assertEqual([row["source_symbol_index"] for row in rows[::2]],
                             [0 if block % 2 else 1] * 4)
            self.assertEqual([row["source_symbol_index"] for row in rows[1::2]],
                             [1 if block % 2 else 0] * 4)
        self.assertNotEqual(
            [row["condition_id"] for row in plan["sequence"][:8]],
            [row["condition_id"] for row in plan["sequence"][8:16]],
        )

    def test_preregistration_writer_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "preregistration.json"
            write_preregistration(path)
            with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
                write_preregistration(path)

    def test_runner_retains_all_pairs_and_requests_the_registered_symbols(self) -> None:
        calls: list[dict[str, Any]] = []

        def capture(port: str, output_path: Path, **kwargs: Any) -> dict[str, Any]:
            calls.append({"port": port, **kwargs})
            output_path.write_bytes(b"fixture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS", "payload_sha256": f"sha-{len(calls)}"}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan_path = root / "plan.json"
            write_preregistration(plan_path)
            run = run_scan("COM24", "COM21", plan_path, root / "run", capture_fn=capture)
        self.assertEqual(run["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
        self.assertEqual(len(calls), 96)
        self.assertTrue(all(row["port"] == "COM24" and row["source_port"] == "COM21"
                            for row in calls))
        self.assertEqual([row["source_symbol_index"] for row in calls[:8]],
                         [0, 1, 0, 1, 0, 1, 0, 1])

    def test_analyzer_detects_preregistered_plus6_source_association(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run_path = _synthetic_run(root, correlated=True)
            report = qualify(run_path, root / "analysis.json")
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["capture_integrity_result"], "PASS")
        self.assertEqual(report["capture_count"], 96)
        self.assertEqual(report["pair_count"], 48)
        self.assertEqual(report["conditions"]["plus6_tx6_rx0"][
            "positive_centered_rms_delta_pairs"], 12)
        self.assertEqual(report["relative_setting_specificity"],
                         "PASS_SOURCE_CORRELATED_PLUS6_PATTERN_SPECIFICITY_IN_CODE_DOMAIN")

    def test_analyzer_does_not_call_flat_off_on_data_a_plus6_response(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run_path = _synthetic_run(root, correlated=False)
            report = qualify(run_path, root / "analysis.json")
        self.assertEqual(report["result"], "INCONCLUSIVE")
        self.assertEqual(report["source_correlated_plus6_response"], "NOT_ESTABLISHED")
        self.assertEqual(report["relative_setting_specificity"],
                         "NOT_OBSERVED_AT_BOTH_PLUS6_SETTINGS")

    def test_analyzer_rejects_payload_hash_damage(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run_path = _synthetic_run(root, correlated=True)
            run = json.loads(run_path.read_text(encoding="utf-8"))
            payload_path = Path(json.loads(
                Path(run["sequence"][0]["capture_receipt_file"]).read_text()
            )["payload_file"])
            payload_path.write_bytes(payload_path.read_bytes() + b"x")
            with self.assertRaisesRegex(ValueError, "payload hash mismatch"):
                qualify(run_path, root / "analysis.json")


if __name__ == "__main__":
    unittest.main()
