import argparse
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import plan_v440_state_registers_1752 as plan  # noqa: E402
import plan_v4403_post_result_ceil_delay as plan_v4403  # noqa: E402
import plan_v4404_post_result_state_only as plan_v4404  # noqa: E402
import run_op651_prefix_crossover as runner  # noqa: E402
import summarize_v440_state_registers_1752 as summary  # noqa: E402
import summarize_v4404_post_result_state_only as summary_v4404  # noqa: E402


def state_register_args(**overrides):
    values = {
        "fixed_target_address": runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
        "matched_predecessor": False,
        "local_history_order": None,
        "history_window": "head",
        "runtime_history_window_crossover": False,
        "runtime_history_window_prestart_1752_crossover": False,
        "runtime_history_window_poststart_1752_crossover": False,
        "runtime_history_window_pretx_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_start_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_unlock_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_return_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover": False,
        "runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover": False,
        "runtime_history_window_descriptor_ownership_1752_crossover": False,
        "runtime_history_window_state_registers_1752_crossover": True,
        "runtime_history_window_state_registers_1752_compact_caps_crossover": False,
        "tx_pre_unlock_observer": "disabled",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class V440StateRegisterTests(unittest.TestCase):
    def test_v440_profile_is_distinct_and_requires_exact_observer_off_mode(self):
        self.assertEqual(
            runner.selected_profile(state_register_args()),
            (
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_CAPS_TOKEN,
                True,
            ),
        )
        for history in ("early", "late"):
            with self.subTest(history=history):
                self.assertEqual(
                    runner.selected_profile(state_register_args(history_window=history))[0],
                    runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_PROFILE,
                )
        with self.assertRaisesRegex(ValueError, "observer disabled"):
            runner.selected_profile(state_register_args(tx_pre_unlock_observer="enabled"))
        with self.assertRaisesRegex(ValueError, "registered operation-652 target"):
            runner.selected_profile(state_register_args(fixed_target_address=0x3C0DE4FC))

    def test_receipt_flags_inherit_descriptor_capture_without_enabling_observer(self):
        flags = runner.history_control_flags(state_register_args())
        self.assertTrue(flags["runtime_history_window_state_registers_1752_control"])
        self.assertTrue(flags["runtime_history_window_descriptor_ownership_1752_control"])
        self.assertTrue(flags["runtime_history_window_tx_pre_unlock_rx_fifo_1752_control"])
        self.assertFalse(flags["runtime_history_window_tx_pre_unlock_observer_ab_1752_control"])

    def test_v4401_selects_compact_caps_profile_and_build_flag(self):
        args = state_register_args(
            runtime_history_window_state_registers_1752_crossover=False,
            runtime_history_window_state_registers_1752_compact_caps_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN,
                True,
            ),
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_state_registers_1752_control"])
        self.assertTrue(flags["runtime_history_window_state_registers_1752_compact_caps_control"])
        self.assertEqual(plan.PROFILE, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_PROFILE)
        self.assertIn("4.40.1", plan.IMAGE.name)
        with self.assertRaisesRegex(ValueError, "select only one"):
            runner.selected_profile(state_register_args(
                runtime_history_window_state_registers_1752_compact_caps_crossover=True,
            ))

    def test_v4401_compact_caps_accepts_only_the_registered_workload(self):
        caps = " ".join(sorted(runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS))
        runner.validate_compact_v4401_capabilities(
            caps, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN
        )
        with self.assertRaisesRegex(ValueError, "unexpected=.*E5920"):
            runner.validate_compact_v4401_capabilities(
                caps + " E5920", runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN
            )
        with self.assertRaisesRegex(ValueError, "token does not match"):
            runner.validate_compact_v4401_capabilities(caps, "COPYBENCH_V4400_WRONG")

    def test_v4402_post_result_profile_and_exact_caps_are_registered(self):
        args = state_register_args(
            runtime_history_window_state_registers_1752_crossover=False,
            runtime_history_window_state_registers_1752_compact_caps_crossover=False,
            runtime_history_window_state_registers_1752_post_result_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_TOKEN,
                True,
            ),
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_state_registers_1752_post_result_snapshots_control"])
        self.assertTrue(flags["runtime_history_window_descriptor_ownership_1752_control"])
        caps = " ".join(sorted(runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_WORDS))
        runner.validate_v4402_post_result_capabilities(
            caps, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_TOKEN
        )
        with self.assertRaisesRegex(ValueError, "unexpected=.*E5920"):
            runner.validate_v4402_post_result_capabilities(
                caps + " E5920", runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_TOKEN
            )
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
            "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control"
        )
        self.assertEqual(
            runner.flash.COPYBENCH_INFO_PROFILES[capability],
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_PROFILE,
        )

    def test_v4403_deadline_safe_post_result_profile_is_distinct(self):
        args = state_register_args(
            runtime_history_window_state_registers_1752_crossover=False,
            runtime_history_window_state_registers_1752_compact_caps_crossover=False,
            runtime_history_window_state_registers_1752_post_result_crossover=False,
            runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_TOKEN,
                True,
            ),
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_state_registers_1752_post_result_snapshots_control"])
        self.assertTrue(flags["runtime_history_window_state_registers_1752_post_result_ceil_delay_control"])
        caps = " ".join(sorted(runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_WORDS))
        runner.validate_v4403_post_result_capabilities(
            caps, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_TOKEN
        )
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
            "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
            "post-result-ceil-delay-v3.18-control"
        )
        self.assertEqual(
            runner.flash.COPYBENCH_INFO_PROFILES[capability],
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_PROFILE,
        )

    def test_v4403_plan_preserves_early_v4402_failure_and_uses_exact_new_image(self):
        args = state_register_args(
            runtime_history_window_state_registers_1752_crossover=False,
            runtime_history_window_state_registers_1752_post_result_crossover=False,
            runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover=True,
        )
        profile, caps_token, radio_off = runner.selected_profile(args)
        self.assertEqual(profile, plan_v4403.PROFILE)
        self.assertEqual(caps_token, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_TOKEN)
        self.assertTrue(radio_off)
        self.assertEqual(plan_v4403.image_sha256(), "21130AB2845E7272AE386D567ABB7076A40ED7D01A0FAE2BCBF2CD4B10817AA2")
        current = plan_v4403.build_plan()
        self.assertEqual(current["physical_status"], "READY_FOR_CAPTURE")
        self.assertEqual(current["physical_target_calibration"]["result"], "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION")
        self.assertEqual([board["dma_trials"] for board in current["physical_target_calibration"]["boards"]], [0, 0])
        self.assertTrue(all(board["restore_radio_off_verified"] for board in current["physical_target_calibration"]["boards"]))
        self.assertEqual(current["predecessor_failure"]["observed_elapsed_us"], 989694)
        self.assertTrue(current["predecessor_failure"]["radio_off_restored"])
        calibration = (SPECIMEN / "calibrate_v4403_post_result_ceil_delay.ps1").read_text(encoding="utf-8")
        campaign = (SPECIMEN / "run_v4403_post_result_ceil_delay_campaign.ps1").read_text(encoding="utf-8")
        self.assertIn("--runtime-history-window-state-registers-1752-post-result-ceil-delay-crossover", calibration)
        self.assertIn("post_result_ceil_delay_compile_definition_verified -ne $true", calibration)
        self.assertIn("post_result_version_identity_corrected_compile_definition_verified -ne $true", calibration)
        self.assertNotIn("--runtime-history-window-state-registers-1752-post-result-crossover'", calibration)
        self.assertIn(plan_v4403.IMAGE_SHA256, campaign)
        self.assertIn("$plan.physical_target_calibration.result -ne 'PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION'", campaign)

    def test_v4404_state_only_post_result_profile_is_distinct_and_compact(self):
        args = state_register_args(
            runtime_history_window_state_registers_1752_crossover=False,
            runtime_history_window_state_registers_1752_compact_caps_crossover=False,
            runtime_history_window_state_registers_1752_post_result_crossover=False,
            runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover=False,
            runtime_history_window_state_registers_1752_post_result_state_only_crossover=True,
        )
        self.assertEqual(
            runner.selected_profile(args),
            (
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_TOKEN,
                True,
            ),
        )
        flags = runner.history_control_flags(args)
        self.assertTrue(flags["runtime_history_window_state_registers_1752_post_result_state_only_control"])
        caps = " ".join(sorted(runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_WORDS))
        runner.validate_v4404_post_result_state_only_capabilities(
            caps, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_TOKEN
        )
        with self.assertRaisesRegex(ValueError, "v4.40.4 state-only CAPS words"):
            runner.validate_v4404_post_result_state_only_capabilities(
                caps + " EXTRA", runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_TOKEN
            )
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
            "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
            "post-result-ceil-delay-state-only-v3.18-control"
        )
        self.assertEqual(
            runner.flash.COPYBENCH_INFO_PROFILES[capability],
            runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_PROFILE,
        )
        with patch.object(sys, "argv", [
            "flash_s3_app.py", "--board-id", "S3-A", "--board-manifest", "manifest.json",
            "--identity-map", "identity.json", "--image", "candidate.bin", "--sha256", "0" * 64,
            "--capability-mode", capability, "--output", "receipt.json",
        ]):
            parsed = runner.flash.parse_args()
        self.assertEqual(parsed.capability_mode, capability)
        with self.assertRaisesRegex(ValueError, "either the v4.40.3 full-snapshot or v4.40.4 state-only"):
            runner.selected_profile(state_register_args(
                runtime_history_window_state_registers_1752_crossover=False,
                runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover=True,
                runtime_history_window_state_registers_1752_post_result_state_only_crossover=True,
            ))

    def test_v4404_plan_retains_v4403_physical_timeout_and_compact_telemetry_response(self):
        self.assertEqual(plan_v4404.IMAGE_SHA256, "53AC2FE1860B692047E8CEF0BCAA07D1025DA55C11880057B37C6EE07131DB21")
        self.assertIn("state-only", plan_v4404.PROFILE)
        source = (SPECIMEN / "plan_v4404_post_result_state_only.py").read_text(encoding="utf-8")
        self.assertIn('"completed_callbacks": 1751', source)
        self.assertIn("truncated and concatenated", source)
        self.assertIn("CAPTURE_STOPPED_AFTER_RESTORED_FAILURE", source)
        calibrator = (SPECIMEN / "calibrate_v4404_post_result_state_only.ps1").read_text(encoding="utf-8")
        self.assertIn("post_result_state_only_compile_definition_verified -ne $true", calibrator)
        self.assertIn("--runtime-history-window-state-registers-1752-post-result-state-only-crossover", calibrator)

    def test_v4404_state_only_events_keep_order_deadlines_and_raw_word_decodes(self):
        snapshot = {
            "snapshot_error": 0,
            "rx_state_register_raw": "0xA5C12340",
            "rx_state_desc_addr_low18": "0x12340",
            "tx_state_register_raw": "0x5A034560",
            "tx_state_desc_addr_low18": "0x34560",
        }
        for index, requested_ms in enumerate(runner.POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS):
            item = {
                "type": "post_result_gdma_snapshot",
                "sample_index": index,
                "requested_elapsed_ms": requested_ms,
                "actual_elapsed_us": requested_ms * 1000,
                "capture_result": "OK",
                "gdma_snapshot": snapshot,
                "radio_initialized": False,
            }
            runner.validate_post_result_gdma_snapshot(item, index)
        invalid = {**snapshot, "rx_state_desc_addr_low18": "0x12341"}
        with self.assertRaisesRegex(ValueError, "low18 address disagrees"):
            runner.validate_post_result_gdma_snapshot(
                {
                    "type": "post_result_gdma_snapshot", "sample_index": 0,
                    "requested_elapsed_ms": 0, "actual_elapsed_us": 0,
                    "capture_result": "OK", "gdma_snapshot": invalid,
                    "radio_initialized": False,
                },
                0,
            )

    def test_v4404_summary_validates_the_runner_recorded_history_ack(self):
        receipt = {
            "configuration": {"history_order": "early"},
            "operation_651_history_ack": "OP651HISTORY OK mode=early",
        }
        summary_v4404.validate_history_receipt(receipt, "early", "fixture")
        with self.assertRaisesRegex(ValueError, "device history acknowledgement mismatch"):
            summary_v4404.validate_history_receipt(
                {**receipt, "operation_651_history_ack": "OP651HISTORY OK mode=late"},
                "early", "fixture",
            )

    def test_v4404_summary_renders_pass_and_timeout_rows(self):
        state = {
            "rx": {"raw": "0x0002CB28", "current_descriptor_addr_low18": "0x2CB28"},
            "tx": {"raw": "0x0002CAE8", "current_descriptor_addr_low18": "0x2CAE8"},
        }
        common = {
            "history_window": "early",
            "trial_count": 2,
            "post_result_samples": [{"states": state}],
        }
        summary = {
            "physical_disposition": "MIXED",
            "capture_cells": 2,
            "completed_copy_trials": 3,
            "completed_copy_integrity": "PASS_ALL_CRC_GUARDS_AND_ERROR_COUNTS",
            "completed_copy_rate_bytes_per_second": {"min": 1, "median": 2, "max": 3},
            "timeout_cells": [{"cell": "head-r1"}],
            "image_sha256": "IMAGE",
            "build_receipt_sha256": "BUILD",
            "radio_scope": "radio-off fixture",
            "interpretation_limits": [],
            "cells": [
                {**common, "board_id": "S3-A", "cell": "early-r1", "disposition": "PASS_PREFIX_RESTORED", "terminal_error": None},
                {
                    **common,
                    "board_id": "S3-B",
                    "cell": "head-r1",
                    "history_window": "head",
                    "disposition": "INCONCLUSIVE_RESTORED",
                    "terminal_error": {
                        "operation_index": 652,
                        "completed_callbacks": 1751,
                        "expected_callbacks": 1752,
                    },
                },
            ],
        }
        markdown = summary_v4404.render_markdown(summary, "JSONHASH")
        self.assertIn("| 2 | — | 0x0002CB28 / 0x2CB28", markdown)
        self.assertIn("| 2 | 652 / 1751/1752 | 0x0002CB28 / 0x2CB28", markdown)
        self.assertIn("|---|---|---|---|---|---|---|---|", markdown)

    def test_v4402_post_result_events_require_all_four_ordered_radio_off_snapshots(self):
        snapshot = {
            "snapshot_error": 0,
            "rx_state_register_raw": "0xA5C12340",
            "rx_state_desc_addr_low18": "0x12340",
            "tx_state_register_raw": "0x5A034560",
            "tx_state_desc_addr_low18": "0x34560",
        }
        events = []
        for index, requested_ms in enumerate(runner.POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS):
            event = {
                "type": "post_result_gdma_snapshot",
                "sample_index": index,
                "requested_elapsed_ms": requested_ms,
                "actual_elapsed_us": requested_ms * 1000,
                "capture_result": "OK",
                "gdma_snapshot": snapshot,
                "radio_initialized": False,
            }
            runner.validate_post_result_gdma_snapshot(event, index)
            events.append(event)
        self.assertEqual([event["requested_elapsed_ms"] for event in events], [0, 10, 100, 1000])
        with self.assertRaisesRegex(ValueError, "missing, duplicated, or out of order"):
            runner.validate_post_result_gdma_snapshot(events[2], 1)
        with self.assertRaisesRegex(ValueError, "outside the registered schedule"):
            runner.validate_post_result_gdma_snapshot(events[-1], len(events))
        invalid = {**events[1], "actual_elapsed_us": 9999}
        with self.assertRaisesRegex(ValueError, "invalid or early"):
            runner.validate_post_result_gdma_snapshot(invalid, 1)

    def test_runner_requires_raw_state_words_and_validates_only_low18_decode(self):
        snapshot = {
            "snapshot_error": 0,
            "rx_state_register_raw": "0xA5C12340",
            "rx_state_desc_addr_low18": "0x12340",
            "tx_state_register_raw": "0x5A034560",
            "tx_state_desc_addr_low18": "0x34560",
        }
        runner.validate_state_register_snapshot(snapshot)
        summary_state = summary.validate_state_register_snapshot(snapshot, "unit")
        self.assertEqual(summary_state["rx"]["raw"], "0xA5C12340")
        self.assertEqual(summary_state["rx"]["current_descriptor_addr_low18"], "0x12340")
        invalid = {**snapshot, "tx_state_desc_addr_low18": "0x34561"}
        with self.assertRaisesRegex(ValueError, "disagrees"):
            runner.validate_state_register_snapshot(invalid)
        with self.assertRaisesRegex(ValueError, "disagrees"):
            summary.validate_state_register_snapshot(invalid, "unit")

    def test_preregistration_has_counterbalanced_radio_off_twelve_cell_design(self):
        current = plan.build_plan()
        self.assertEqual(current["factorial_design"]["capture_cells"], 12)
        calibration = current["physical_target_calibration"]
        self.assertEqual(calibration["result"], "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION")
        self.assertEqual([board["dma_trials"] for board in calibration["boards"]], [0, 0])
        self.assertTrue(all(board["restore_radio_off_verified"] for board in calibration["boards"]))
        self.assertEqual(current["fixed_operation_652_address"], "0x3c0ee4fc")
        self.assertIn("compact-caps", current["candidate_profile"])
        self.assertEqual(current["radio_scope"], "radio disabled; no RF receive or transmit; internal-memory-to-quad-PSRAM GDMA only")
        self.assertEqual(len(set(current["factorial_design"]["schedule"]["S3-A"])), 6)
        self.assertEqual(len(set(current["factorial_design"]["schedule"]["S3-B"])), 6)

    def test_campaign_points_to_existing_v440_calibration_script(self):
        text = (SPECIMEN / "run_v440_state_registers_1752_campaign.ps1").read_text(encoding="utf-8")
        self.assertIn("calibrate_v440_state_registers_1752.ps1", text)
        self.assertTrue((SPECIMEN / "calibrate_v440_state_registers_1752.ps1").is_file())


if __name__ == "__main__":
    unittest.main()
