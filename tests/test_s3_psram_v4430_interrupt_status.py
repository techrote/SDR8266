import argparse
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))

import run_op651_prefix_crossover as runner  # noqa: E402


def interrupt_status_snapshot():
    return {
        "rx_start_attempt_count": 1752,
        "rx_normal_eof_count": 1751,
        "rx_abnormal_eof_count": 0,
        "rx_pending_raw_intr_status": 33,
        "rx_pending_masked_intr_status": 0,
        "rx_live_intr_enable": 14,
        "last_rx_eof_raw_intr_status": 35,
        "last_rx_eof_masked_intr_status": 2,
        "tx_start_attempt_count": 1752,
        "tx_eof_count": 1751,
        "tx_pending_raw_intr_status": 9,
        "tx_pending_masked_intr_status": 0,
        "tx_live_intr_enable": 6,
        "last_tx_eof_raw_intr_status": 9,
        "last_tx_eof_masked_intr_status": 0,
    }


class V4430InterruptStatusTests(unittest.TestCase):
    def test_campaign_runner_binds_capture_to_build_receipt_and_plan_image(self):
        campaign = (SPECIMEN / "run_v4430_gdma_interrupt_status_campaign.ps1").read_text(encoding="utf-8")
        self.assertIn("$candidateBuildReceipt.sha256.ToUpperInvariant() -ne $candidateImageSha256", campaign)
        self.assertIn("$plan.candidate_image_sha256 -ne $candidateImageSha256", campaign)
        self.assertIn("$plan.candidate_profile -ne $candidateBuildReceipt.profile", campaign)
        self.assertIn("$plan.physical_target_calibration.result -ne 'PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION'", campaign)
        self.assertNotIn("2486B09FF2588BCA0DB8A00142C238DE49848F49E41009B4CE9C65F4895BFF53", campaign)

    def test_selects_exact_profile_and_caps_contract(self):
        args = argparse.Namespace(
            fixed_target_address=runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS,
            matched_predecessor=False,
            local_history_order=None,
            history_window="head",
            runtime_history_window_state_registers_1752_post_result_interrupt_status_crossover=True,
            tx_pre_unlock_observer="disabled",
        )
        profile, token, fixed = runner.selected_profile(args)
        self.assertEqual(profile, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_PROFILE)
        self.assertEqual(token, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_TOKEN)
        self.assertTrue(fixed)
        caps = " ".join(sorted(runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_WORDS))
        runner.validate_v4430_post_result_interrupt_status_capabilities(caps, token)
        with self.assertRaisesRegex(ValueError, "CAPS token"):
            runner.validate_v4430_post_result_interrupt_status_capabilities(
                caps, runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_TOKEN
            )

    def test_pending_interrupt_masks_match_raw_status_and_enable(self):
        snapshot = interrupt_status_snapshot()
        runner.validate_post_result_interrupt_status(snapshot)
        malformed = dict(snapshot, rx_pending_masked_intr_status=1)
        with self.assertRaisesRegex(ValueError, "raw & enable"):
            runner.validate_post_result_interrupt_status(malformed)

    def test_eof_callback_counters_cannot_exceed_start_attempts(self):
        snapshot = interrupt_status_snapshot()
        snapshot["rx_normal_eof_count"] = 1752
        snapshot["rx_abnormal_eof_count"] = 1
        with self.assertRaisesRegex(ValueError, "exceed RX start attempts"):
            runner.validate_post_result_interrupt_status(snapshot)
        snapshot = interrupt_status_snapshot()
        snapshot["tx_eof_count"] = 1753
        with self.assertRaisesRegex(ValueError, "exceeds TX start attempts"):
            runner.validate_post_result_interrupt_status(snapshot)

    def test_status_fields_are_bounded_uint32(self):
        snapshot = interrupt_status_snapshot()
        snapshot["rx_pending_raw_intr_status"] = -1
        with self.assertRaisesRegex(ValueError, "not a uint32"):
            runner.validate_post_result_interrupt_status(snapshot)


if __name__ == "__main__":
    unittest.main()
