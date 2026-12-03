from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from analyze_rawburst_rxlo_controlled_scan import analyze_run, summarize_source_pairs
from run_rawburst_rxlo_controlled_scan import (
    EXPECTED_RX_OFFSETS,
    build_schedule,
    build_condition_orders,
    create_preregistration,
    random_offset_blocks,
    run_scan,
    validate_preregistration,
    validate_source_capture_timing,
    _final_safe_off_verified,
)


SAMPLE_COUNT = 2048
UNIT_CYCLES = 976.5625 / 40_000_000.0


def _pack_cap20(iq: np.ndarray) -> bytes:
    packed = 0
    for index, value in enumerate(iq):
        a = int(np.clip(np.rint(value.real * 512), -512, 511)) & 0x3FF
        b = int(np.clip(np.rint(-value.imag * 512), -512, 511)) & 0x3FF
        packed |= ((b << 10) | a) << (20 * index)
    return packed.to_bytes((20 * len(iq) + 7) // 8, "little")


def _rx_info() -> dict:
    return {
        "firmware": "sdr8266-rawburst", "version": "0.1.3",
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": 80, "map_safe": True, "radio": "off",
        "channel": 0, "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
    }


def _tx_status() -> dict:
    firmware = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": 80, "radio": "off", "channel": 0,
        "center_mhz": 0, "tx_pll_offset_units": 0,
        "tone_gate_off_readback": True, "manual_mode_off_readback": True,
        "pbus_teardown_ok": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "shutdown_checks_passed": True,
    }
    return {"result": "PASS", "action": "status", "firmware": firmware,
            "radio_off_verified": True, "shutdown_checks_passed": True}


class ControlledRxloDesignTests(unittest.TestCase):
    def test_design_has_four_balanced_randomized_blocks_and_24_captures(self) -> None:
        blocks = random_offset_blocks(82661130)
        orders = build_condition_orders()
        schedule = build_schedule(blocks, orders)

        self.assertEqual(len(blocks), 4)
        self.assertTrue(all(set(block) == set(EXPECTED_RX_OFFSETS) for block in blocks))
        self.assertEqual(len(schedule), 24)
        self.assertEqual(sum(row["condition"] == "source_on" for row in schedule), 12)
        self.assertEqual(sum(row["condition"] == "source_off" for row in schedule), 12)
        for offset in EXPECTED_RX_OFFSETS:
            rows = [row for row in schedule
                    if row["receiver_pll_offset_units_requested"] == offset]
            self.assertEqual(len(rows), 8)
            self.assertEqual(sum(row["condition"] == "source_on" for row in rows), 4)
            self.assertEqual(sum(row["condition"] == "source_off" for row in rows), 4)
            self.assertEqual({row["relative_tx_to_rx_pll_offset_units_requested"]
                              for row in rows}, {-offset})

    def test_seed_is_deterministic_and_condition_order_is_counterbalanced(self) -> None:
        self.assertEqual(random_offset_blocks(82661130), random_offset_blocks(82661130))
        self.assertNotEqual(random_offset_blocks(82661130), random_offset_blocks(82661131))
        plan = create_preregistration(seed=82661130)
        validate_preregistration(plan)
        for offset in EXPECTED_RX_OFFSETS:
            orders = [plan["method"]["condition_order_by_pair"][f"b{block:02d}-rx{offset:+03d}"]
                      for block in range(1, 5)]
            self.assertEqual(sum(order[0] == "source_on" for order in orders), 2)

    def test_schedule_drift_is_rejected_before_hardware(self) -> None:
        plan = create_preregistration(seed=82661130)
        altered = copy.deepcopy(plan)
        altered["method"]["schedule"][0]["condition"] = "source_off"

        with self.assertRaisesRegex(ValueError, "method.*changed"):
            validate_preregistration(altered)

    def test_source_profile_and_stop_criteria_are_frozen(self) -> None:
        plan = create_preregistration(seed=82661130)
        altered = copy.deepcopy(plan)
        altered["method"]["source_profile"]["pulse_duration_ms"] = 31

        with self.assertRaisesRegex(ValueError, "fixed profiles"):
            validate_preregistration(altered)

    def test_analysis_thresholds_are_frozen(self) -> None:
        plan = create_preregistration(seed=82661130)
        altered = copy.deepcopy(plan)
        altered["gates"]["source_association_screen"][
            "minimum_median_active_minus_off_lag1_coherence"] = 0.1

        with self.assertRaisesRegex(ValueError, "gates or fixed thresholds"):
            validate_preregistration(altered)

    def test_top_level_question_hypothesis_and_restore_record_are_frozen(self) -> None:
        plan = create_preregistration(seed=82661130)
        for field in ("question", "hypothesis", "devices", "restoration", "limits"):
            with self.subTest(field=field):
                altered = copy.deepcopy(plan)
                if isinstance(altered[field], dict):
                    altered[field]["tampered"] = True
                elif isinstance(altered[field], list):
                    altered[field].append("tampered")
                else:
                    altered[field] += " tampered"
                with self.assertRaisesRegex(ValueError, "question, hypothesis, devices"):
                    validate_preregistration(altered)


class SourceControlAnalysisTests(unittest.TestCase):
    def test_active_source_timing_requires_host_gap_and_remaining_gate_margin(self) -> None:
        receipt = {
            "source_control": {
                "capture_gate_check": {"remaining_us_lower_bound_at_host_reply": 2500},
                "capture_timing": {"gate_readback_reply_to_cap20_write_ms": 1.0},
            },
        }
        result = validate_source_capture_timing(receipt)
        self.assertEqual(result["remaining_lower_bound_at_cap20_host_write_us"], 1500)
        self.assertFalse(result["internal_rf_acquisition_trigger_overlap_observed"])

        receipt["source_control"]["capture_timing"][
            "gate_readback_reply_to_cap20_write_ms"] = 1.001
        with self.assertRaisesRegex(ValueError, "timing failed"):
            validate_source_capture_timing(receipt)

    def test_active_source_timing_rejects_missing_or_stale_gate_margin(self) -> None:
        receipt = {
            "source_control": {
                "capture_gate_check": {"remaining_us_lower_bound_at_host_reply": 2499},
                "capture_timing": {"gate_readback_reply_to_cap20_write_ms": 1.0},
            },
        }
        with self.assertRaisesRegex(ValueError, "timing failed"):
            validate_source_capture_timing(receipt)
        receipt["source_control"]["capture_timing"].clear()
        with self.assertRaisesRegex(ValueError, "missing a finite host gate"):
            validate_source_capture_timing(receipt)

    def test_final_safe_off_requires_both_expected_profiles(self) -> None:
        postflight = {
            "receiver": {"radio_off_verified": True, "matched_profile": True},
            "source": {"radio_off_verified": True, "shutdown_checks_passed": True},
        }
        self.assertTrue(_final_safe_off_verified(postflight))
        postflight["receiver"]["matched_profile"] = False
        self.assertFalse(_final_safe_off_verified(postflight))

    def test_phase_subtraction_is_unavailable_below_sham_coherence_floor(self) -> None:
        pairs = {
            f"pair-{index}": {
                "source_on": {"receiver_pll_offset_units_requested": 6,
                              "lag1_coherence": 0.95,
                              "phase_slope_cycles_per_sample": 0.1},
                "source_off": {"receiver_pll_offset_units_requested": 6,
                               "lag1_coherence": 0.3,
                               "phase_slope_cycles_per_sample": -0.1},
            }
            for index in range(12)
        }
        rows, gate = summarize_source_pairs(pairs)
        self.assertEqual(gate["result"], "PASS")
        self.assertEqual(gate["active_coherence_greater_than_off_count"], 12)
        self.assertEqual(gate["phase_valid_pair_count"], 0)
        self.assertTrue(all(row["active_minus_off_phase_slope_cycles_per_sample"] is None
                            for row in rows))

    def test_association_gate_rejects_small_or_inconsistent_coherence_contrast(self) -> None:
        pairs = {
            f"pair-{index}": {
                "source_on": {"receiver_pll_offset_units_requested": -6,
                              "lag1_coherence": 0.65 if index < 5 else 0.75,
                              "phase_slope_cycles_per_sample": 0.01},
                "source_off": {"receiver_pll_offset_units_requested": -6,
                               "lag1_coherence": 0.70,
                               "phase_slope_cycles_per_sample": 0.0},
            }
            for index in range(12)
        }
        _, gate = summarize_source_pairs(pairs)
        self.assertEqual(gate["result"], "FAIL")
        self.assertEqual(gate["active_coherence_greater_than_off_count"], 7)


class ControlledRxloMockRunTests(unittest.TestCase):
    def _capture_fn(self, receiver_port, payload_path, **kwargs):
        payload_path = Path(payload_path)
        payload_path.parent.mkdir(parents=True, exist_ok=True)
        rx_offset = kwargs["receiver_pll_offset_units"]
        source_off = kwargs.get("source_off_control", False)
        if source_off:
            iq = np.full(SAMPLE_COUNT, 0.2 + 0.1j, dtype=np.complex128)
        else:
            marker = "block="
            label = kwargs["source_label"]
            block = int(label.split(marker, 1)[1].split(" ", 1)[0])
            # Larger near-offset phase spread and a stable far control exercise the registered analysis.
            frequency = -rx_offset * UNIT_CYCLES
            jitter = ((0.00020 if block % 2 == 1 else -0.00020)
                      if abs(rx_offset) == 6 else
                      (0.000005 if block % 2 == 1 else -0.000005))
            iq = 0.55 * np.exp(2j * np.pi * (frequency + jitter) * np.arange(SAMPLE_COUNT))
        payload = _pack_cap20(iq)
        payload_path.write_bytes(payload)
        crc = f"{zlib.crc32(payload) & 0xffffffff:08X}"
        active = not source_off
        sidecar = {
            "result": "PASS", "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "device": {"firmware": "sdr8266-rawburst", "version": "0.1.3",
                       "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304},
            "payload_file": payload_path.resolve().as_posix(),
            "payload_bytes": len(payload), "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "payload_crc32_actual": crc, "payload_crc32_expected": crc,
            "sample_count": SAMPLE_COUNT, "received_sample_count": SAMPLE_COUNT,
            "source_pll_offset_units_requested": 0,
            "source_rf_stimulus_commanded_by_capture_host": active,
            "source_off_control": source_off,
            "receiver_pll_offset_units_requested": rx_offset,
            "receiver_pll_offset_hardware_readback": False,
            "receiver_pll_offset_init_ack": (
                f"INIT ok rx_pll_offset_units={rx_offset} pll_offset_readback=false"),
            "receiver_pll_center_restore_issued": True,
            "radio_state_after_capture": "off",
            "capture_integrity_gates": {
                "crc32_match": True, "exact_sample_count": True, "guard_zero": True,
                "outside_buffer_zero": True,
                "target_unwritten_and_overrun_error_gates_passed": True, "radio_off": True,
            },
            "capture_end_checks": {"changed": SAMPLE_COUNT, "guard": 0, "outside": 0,
                                   "radio_off": 1},
        }
        if active:
            sidecar["source_control"] = {
                "capture_gate_check": {
                    "tx_active_readback": True,
                    "tone_gate_register_readback": True,
                    "pulse_duration_ms": 30,
                    "remaining_us_lower_bound_at_host_reply": 20_000,
                },
                "start": {"start_ack": "TX_STARTING sdk_timer_gate_deadline_ms=100 pulse_ms=30"},
                "finish": {
                    "stop_ack": "TX_STOPPED previous_active=1 previous_gate_active=1",
                    "shutdown_checks_passed": True,
                    "pll_offset_center_restore_verified": True,
                },
                "capture_timing": {
                    "gate_readback_reply_to_cap20_write_ms": 0.5,
                },
            }
        receipt_path = payload_path.with_suffix(payload_path.suffix + ".capture.json")
        receipt_path.write_text(json.dumps(sidecar), encoding="utf-8")
        return {"result": "PASS", "payload_sha256": sidecar["payload_sha256"]}

    def test_full_mock_run_and_analysis_keep_safety_and_science_gates_separate(self) -> None:
        plan = create_preregistration(seed=82661130)
        info = _rx_info()
        status_calls = []

        def status_fn(port, alias, action):
            status_calls.append((port, alias, action))
            return _tx_status()

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan_path = root / "preregistration.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            output_dir = root / "run-001"
            with patch("run_rawburst_rxlo_controlled_scan._git_snapshot", return_value={
                "commit": "a" * 40, "branch": "campaign/initial-implementation",
                "working_tree_clean": True,
            }):
                summary = run_scan(
                    "COM21", "COM24", plan_path, output_dir,
                    identify_fn=lambda port, baud: info,
                    capture_fn=self._capture_fn,
                    source_status_fn=status_fn,
                )
            self.assertEqual(summary["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
            self.assertTrue(summary["final_safe_off_verified"])
            self.assertEqual(summary["capture_count_completed"], 24)
            self.assertEqual(summary["source_on_events_completed"], 12)
            self.assertEqual(len(status_calls), 50)

            report = analyze_run(output_dir / "run-order.json",
                                 output_dir / "run-summary.json", plan_path)

        self.assertEqual(report["result"], "INCONCLUSIVE")
        self.assertEqual(report["gates"]["acquisition_integrity"], "PASS")
        self.assertEqual(report["gates"]["bounded_tx_gate_start_stop_and_shutdown"], "PASS")
        self.assertEqual(report["gates"]["source_gate_admission_timing_margin"], "PASS")
        self.assertEqual(report["gates"]["source_off_control_markers_and_status"], "PASS")
        self.assertEqual(report["gates"]["paired_source_association_coherence"], "PASS")
        self.assertEqual(report["experiment_screen_disposition"], "SUPPORTED")
        self.assertEqual(report["source_association"]["phase_valid_pair_count"], 0)
        self.assertEqual(report["method"]["source_on_pulses"], 12)


if __name__ == "__main__":
    unittest.main()
