from __future__ import annotations

import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import preregister_raw32_gain_step as gain_plan  # noqa: E402
import run_raw32_gain_step as gain_runner  # noqa: E402
from sdr8266.rawburst_gain_step_capture import (  # noqa: E402
    GAIN_VERSION,
    _parse_gain_init_fields,
    _validate_info as validate_gain_info,
    _verify_gain_profile,
)
from verify_raw32_gain_step import _verify_source_smoke  # noqa: E402


def _gain_info(gain_index: int = 0, *, verified: bool = False) -> dict[str, object]:
    info: dict[str, object] = {
        "firmware": "sdr8266-rawburst",
        "version": GAIN_VERSION,
        "chip": "ESP8266EX",
        "flash_bytes": 4_194_304,
        "cpu_mhz": 80,
        "serial_baud": 115200,
        "serial_format": "8N1",
        "map_safe": True,
        "heap_free": 30_000,
        "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
        "encoding": "CAP20-LSB20-S10",
        "raw32_capable": True,
        "raw32_encoding": "raw32-le-u32",
        "max_samples": 2048,
        "raw32_bank_capable": True,
        "raw32_bank_rows": 32,
        "raw32_bank_samples_per_row": 64,
        "raw32_bank_first_us": 1000,
        "raw32_bank_period_us": 100000,
        "raw32_bank_metadata_bytes": 640,
        "raw32_bank_time_sync": True,
        "raw32_bank_longcode_profile": True,
        "raw32_gain_steps": True,
        "gain_profile_index": gain_index,
        "gain_profile_readback_verified": verified,
        "radio": "off",
        "channel": 0,
        "gain_pbus_b2_a1": 454,
        "gain_pbus_b3_a1": 0,
        "gain_pbus_b3_a2": 6 + 8 * gain_index,
        "gain_layout": 50462976,
    }
    return info


def _source_smoke() -> dict[str, object]:
    source_info = {
        "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.21",
        "protocol": 1,
        "chip": "ESP8266EX",
        "flash_bytes": 4_194_304,
        "cpu_mhz": 80,
        "radio": "off",
        "channel": 0,
        "center_mhz": 0,
        "tx_pll_offset_units": 0,
        "ask": 63,
        "apwr_code": 32,
        "capabilities": "fixed-long-code-pilot",
        "tone_gate_off_readback": True,
        "tx_clock_readback": False,
        "tx_clock_disable_issued": True,
        "wifi_off_readback": True,
        "shutdown_checks_passed": True,
    }
    profiles = []
    for index in (0, 1, 2):
        profiles.append({
            "gain_index": index,
            "result": "PASS",
            "capture_started": False,
            "tx_started": False,
            "off_ack": "OFF ok",
            "init": (f"INIT ok channel=1 rx_pll_offset_units=0 pll_offset_readback=false "
                     f"gain_profile_index={index} gain_profile_readback_verified=true "
                     f"gain_pbus_b2_a1=454 gain_pbus_b3_a1=0 "
                     f"gain_pbus_b3_a2={6 + 8 * index} gain_layout=50462976"),
            "final_info": _gain_info(index, verified=True),
        })
    return {
        "result": "PASS",
        "capture_started": False,
        "tx_started": False,
        "profiles": profiles,
        "source_before": {"firmware": source_info},
        "source_after": {"firmware": dict(source_info)},
    }


class Raw32GainStepScheduleTests(unittest.TestCase):
    def test_schedule_is_seed_deterministic_and_has_exact_schema(self):
        first = gain_plan.expected_schedule(0x8266)
        second = gain_plan.expected_schedule(0x8266)

        self.assertEqual(first, second)
        self.assertEqual(len(first), 36)
        self.assertTrue(all(set(row) == {
            "sequence", "block", "capture_id", "gain_index", "condition"
        } for row in first))
        self.assertEqual([row["sequence"] for row in first], list(range(1, 37)))
        self.assertEqual([row["capture_id"] for row in first],
                         [f"GS{index:02d}" for index in range(1, 37)])

    def test_each_randomized_block_contains_all_nine_gain_condition_cells(self):
        schedule = gain_plan.expected_schedule(0x20261202)
        expected = {(gain, state) for gain in gain_plan.GAINS
                    for state in gain_plan.CONDITIONS}

        for block in range(1, 5):
            rows = [row for row in schedule if row["block"] == block]
            self.assertEqual(len(rows), 9)
            self.assertEqual({(row["gain_index"], row["condition"]) for row in rows},
                             expected)

        for gain in gain_plan.GAINS:
            for condition in gain_plan.CONDITIONS:
                self.assertEqual(sum(row["gain_index"] == gain and
                                     row["condition"] == condition
                                     for row in schedule), 4)

    def test_commanded_active_exposure_is_fixed_at_twelve_starts(self):
        schedule = gain_plan.expected_schedule(123)
        self.assertEqual(sum(row["condition"] == "bounded-active" for row in schedule), 12)
        self.assertEqual(gain_plan.COMMAND_GATE_ON_CAP_MS, 37_200)
        self.assertEqual(gain_plan.ACTIVE_EVENTS * gain_plan.ACTIVE_DURATION_MS,
                         gain_plan.COMMAND_GATE_ON_CAP_MS)

    def test_schedule_validation_rejects_mutation_and_imbalanced_cell(self):
        schedule = gain_plan.expected_schedule(1)
        schedule[0], schedule[1] = schedule[1], schedule[0]
        with self.assertRaisesRegex(ValueError, "deterministic seeded"):
            gain_plan.validate_schedule(schedule, 1)

        malformed = gain_plan.expected_schedule(1)
        malformed[0]["gain_index"] = 2
        with self.assertRaisesRegex(ValueError, "deterministic seeded"):
            gain_plan.validate_schedule(malformed, 1)

    def test_seed_rejects_bool_negative_and_overflow(self):
        for seed in (True, -1, 2**64):
            with self.subTest(seed=seed):
                with self.assertRaises(ValueError):
                    gain_plan.expected_schedule(seed)

    def test_seed_accepts_full_unsigned_64_bit_range(self):
        schedule = gain_plan.expected_schedule(2**64 - 1)
        self.assertEqual(len(schedule), 36)
        gain_plan.validate_schedule(schedule, 2**64 - 1)

    def test_gain_candidate_info_accepts_off_boot_default_and_exact_profile_readback(self):
        profile = validate_gain_info(_gain_info(), baud=115200)
        self.assertEqual(profile["version"], GAIN_VERSION)
        _verify_gain_profile({
            "gain_profile_index": "2",
            "gain_profile_readback_verified": "true",
            "gain_pbus_b2_a1": "454",
            "gain_pbus_b3_a1": "0",
            "gain_pbus_b3_a2": "22",
            "gain_layout": "50462976",
        }, 2, label="test INIT")

    def test_init_parser_preserves_digit_rich_profile_field_names(self):
        fields = _parse_gain_init_fields(
            "INIT ok channel=1 rx_pll_offset_units=0 pll_offset_readback=false "
            "gain_profile_index=2 gain_profile_readback_verified=true "
            "gain_pbus_b2_a1=454 gain_pbus_b3_a1=0 "
            "gain_pbus_b3_a2=22 gain_layout=50462976")
        _verify_gain_profile(fields, 2, label="test INIT parser")

    def test_init_parser_rejects_duplicate_gain_fields(self):
        with self.assertRaisesRegex(RuntimeError, "duplicate fields"):
            _parse_gain_init_fields(
                "INIT ok gain_profile_index=1 gain_profile_index=2")

    def test_gain_candidate_info_rejects_bad_readback_and_unverified_nonzero_boot(self):
        bad = _gain_info(1, verified=True)
        bad["gain_pbus_b3_a2"] = 6
        with self.assertRaisesRegex(RuntimeError, "readback differs"):
            validate_gain_info(bad, baud=115200)

        unverified = _gain_info(1, verified=False)
        with self.assertRaisesRegex(RuntimeError, "unverified boot-default"):
            validate_gain_info(unverified, baud=115200)

    def test_installation_smoke_requires_all_three_gain_profiles_and_source_off(self):
        _verify_source_smoke({"receiver_gain_profile_smoke": _source_smoke(),
                              "receiver_gain_profile_smoke_result": "PASS"})

        incomplete = _source_smoke()
        incomplete["profiles"] = incomplete["profiles"][:2]
        with self.assertRaisesRegex(ValueError, "exactly indices"):
            _verify_source_smoke({"receiver_gain_profile_smoke": incomplete,
                                  "receiver_gain_profile_smoke_result": "PASS"})

    def test_installation_smoke_rejects_source_status_change(self):
        smoke = _source_smoke()
        smoke["source_after"]["firmware"]["radio"] = "armed"
        with self.assertRaisesRegex(ValueError, "Board B source must stay"):
            _verify_source_smoke({"receiver_gain_profile_smoke": smoke,
                                  "receiver_gain_profile_smoke_result": "PASS"})

    def test_cli_fails_completed_capture_set_when_restore_failed_even_if_radios_are_off(self):
        result = {
            "result": "CAPTURED_ALL_36",
            "restoration_result": "FAIL",
            "all_restored": False,
            "all_restored_radios_off": True,
        }
        with patch.object(sys, "argv", ["run_raw32_gain_step.py", "--plan", "plan.json"]), \
             patch.object(gain_runner, "run", return_value=result), \
             redirect_stdout(StringIO()):
            exit_code = gain_runner.main()
        self.assertNotEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()
