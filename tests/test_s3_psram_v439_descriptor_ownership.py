import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import run_op651_prefix_crossover as runner  # noqa: E402
import plan_v439_descriptor_ownership_1752 as plan  # noqa: E402


def descriptor_args(**overrides):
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
        "runtime_history_window_descriptor_ownership_1752_crossover": True,
        "tx_pre_unlock_observer": "disabled",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class V439DescriptorOwnershipTests(unittest.TestCase):
    def test_selects_v439_and_requires_disabled_stage3_observer(self):
        self.assertEqual(
            runner.selected_profile(descriptor_args()),
            (
                runner.RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_PROFILE,
                runner.RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_CAPS_TOKEN,
                True,
            ),
        )
        for history in ("early", "late"):
            with self.subTest(history=history):
                self.assertEqual(
                    runner.selected_profile(descriptor_args(history_window=history))[0],
                    runner.RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_PROFILE,
                )
        with self.assertRaisesRegex(ValueError, "requires --tx-pre-unlock-observer disabled"):
            runner.selected_profile(descriptor_args(tx_pre_unlock_observer="enabled"))
        with self.assertRaisesRegex(ValueError, "requires --tx-pre-unlock-observer disabled"):
            runner.selected_profile(descriptor_args(tx_pre_unlock_observer=None))

    def test_rejects_wrong_target_and_mixed_capture_modes(self):
        with self.assertRaisesRegex(ValueError, "registered operation-652 target"):
            runner.selected_profile(descriptor_args(fixed_target_address=0x3C0DE4FC))
        with self.assertRaisesRegex(ValueError, "distinct from prior crossover modes"):
            runner.selected_profile(descriptor_args(
                runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover=True
            ))
        with self.assertRaisesRegex(ValueError, "distinct from prior crossover modes"):
            runner.selected_profile(descriptor_args(
                runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover=True
            ))

    def test_receipt_flags_keep_v439_distinct_and_inherit_history_stages(self):
        flags = runner.history_control_flags(descriptor_args())
        self.assertTrue(flags["runtime_history_window_descriptor_ownership_1752_control"])
        self.assertTrue(flags["runtime_history_window_tx_pre_unlock_rx_fifo_1752_control"])
        self.assertTrue(flags["runtime_history_window_tx_pre_return_rx_fifo_1752_control"])
        self.assertFalse(flags["runtime_history_window_tx_pre_unlock_observer_ab_1752_control"])

    def test_v439_build_receipt_requires_descriptor_compile_definition(self):
        class Args:
            fixed_target_address = runner.RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS
            matched_predecessor = False
            local_history_order = None
            history_window = "head"
            runtime_history_window_crossover = False
            runtime_history_window_prestart_1752_crossover = False
            runtime_history_window_poststart_1752_crossover = False
            runtime_history_window_pretx_rx_fifo_1752_crossover = False
            runtime_history_window_tx_start_rx_fifo_1752_crossover = False
            runtime_history_window_tx_unlock_rx_fifo_1752_crossover = False
            runtime_history_window_tx_return_rx_fifo_1752_crossover = False
            runtime_history_window_tx_pre_return_rx_fifo_1752_crossover = False
            runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover = False
            runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover = False
            runtime_history_window_descriptor_ownership_1752_crossover = True
            tx_pre_unlock_observer = "disabled"

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            image = temp / "v439.bin"
            payload = b"radio-off descriptor ownership profile fixture"
            image.write_bytes(payload)
            receipt = temp / "build.json"
            record = {
                "profile": runner.RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_PROFILE,
                "artifact": image.name,
                "sha256": hashlib.sha256(payload).hexdigest().upper(),
                "target": "esp32s3",
                "radio_initialization": "absent",
                "psram_mode": "quad",
                "psram_clock_mhz": 40,
                "op651_prefix_crossover_control_instrumentation": True,
                "op651_prefix_crossover_compile_definition_verified": True,
                "op651_prefix_crossover_ack_polling_control_instrumentation": True,
                "op651_prefix_crossover_ack_polling_compile_definition_verified": True,
                "op651_fixed_target_crossover_control_instrumentation": True,
                "op651_fixed_target_crossover_compile_definition_verified": True,
                "op651_matched_predecessor_crossover_control_instrumentation": True,
                "op651_matched_predecessor_crossover_compile_definition_verified": True,
                "runtime_stride_rotation_1084_1085_control_instrumentation": True,
                "transaction_geometry_instrumentation": True,
                "transaction_geometry_compile_definition_verified": True,
                "op651_history_window_relocation_control_instrumentation": True,
                "op651_history_window_relocation_compile_definition_verified": True,
                "op651_runtime_history_window_crossover_control_instrumentation": True,
                "op651_runtime_history_window_crossover_compile_definition_verified": True,
                "op651_runtime_history_window_prestart_1752_control_instrumentation": True,
                "op651_runtime_history_window_prestart_1752_compile_definition_verified": True,
                "op651_runtime_history_window_poststart_1752_control_instrumentation": True,
                "op651_runtime_history_window_poststart_1752_compile_definition_verified": True,
                "op651_runtime_history_window_pre_tx_rx_fifo_1752_control_instrumentation": True,
                "op651_runtime_history_window_pre_tx_rx_fifo_1752_compile_definition_verified": True,
                "op651_runtime_history_window_tx_start_rx_fifo_1752_control_instrumentation": True,
                "op651_runtime_history_window_tx_start_rx_fifo_1752_compile_definition_verified": True,
                "op651_runtime_history_window_tx_unlock_rx_fifo_1752_control_instrumentation": True,
                "op651_runtime_history_window_tx_unlock_rx_fifo_1752_compile_definition_verified": True,
                "op651_runtime_history_window_tx_return_rx_fifo_1752_control_instrumentation": True,
                "op651_runtime_history_window_tx_return_rx_fifo_1752_compile_definition_verified": True,
                "op651_runtime_history_window_tx_pre_return_rx_fifo_1752_control_instrumentation": True,
                "op651_runtime_history_window_tx_pre_return_rx_fifo_1752_compile_definition_verified": True,
                "op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_control_instrumentation": True,
                "op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_compile_definition_verified": True,
                "op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_control_instrumentation": True,
                "op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_compile_definition_verified": True,
                "op651_runtime_history_window_descriptor_ownership_1752_control_instrumentation": True,
                "op651_runtime_history_window_descriptor_ownership_1752_compile_definition_verified": True,
            }
            receipt.write_text(json.dumps(record), encoding="utf-8")
            args = Args()
            args.image = image
            args.build_receipt = receipt
            _, image_hash = runner.validate_build(args)
            self.assertEqual(image_hash, hashlib.sha256(payload).hexdigest().upper())

            record["op651_runtime_history_window_descriptor_ownership_1752_compile_definition_verified"] = False
            receipt.write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "v4.39 descriptor-ownership build"):
                runner.validate_build(args)

    def test_plan_has_twelve_radio_off_cells_and_requires_fresh_target_calibration(self):
        result = plan.build_plan()
        self.assertEqual(result["factorial_design"]["capture_cells"], 12)
        self.assertEqual(result["factorial_design"]["boards"], ["S3-A", "S3-B"])
        self.assertEqual(result["factorial_design"]["history_windows"], ["head", "early", "late"])
        self.assertEqual(
            result["physical_target_calibration"]["result"],
            "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION",
        )
        self.assertEqual(result["physical_status"], "CAPTURE_COMPLETE")
        self.assertEqual(
            result["physical_disposition"],
            "MIXED: 8 PASS_PREFIX_RESTORED; 4 INCONCLUSIVE_RESTORED",
        )
        self.assertTrue(result["descriptor_capture"]["software_link_list_bases_are_not_dma_heads"])
        self.assertIn("no hardware freeze", result["descriptor_capture"]["active_capture"])
        self.assertEqual(result["physical_status"], "CAPTURE_COMPLETE")


if __name__ == "__main__":
    unittest.main()
