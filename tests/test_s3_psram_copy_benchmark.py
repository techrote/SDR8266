import importlib.util
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "specimens" / "s3-psram-probe" / "run_copy_benchmark.py"
SPEC = importlib.util.spec_from_file_location("s3_psram_copy_benchmark", MODULE_PATH)
BENCH = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(BENCH)


def trial_record(trial, path, permuted=False):
    operations, dma_operations = {
        "cpu_frame": (1099, 0),
        "dma_frame": (1099, 1099),
        "dma_batch8": (140, 137),
    }[path]
    record = {
        "type": "trial",
        "trial": trial,
        "path": path,
        "destination_mapping": "source_frame_i_to_slot_7i_mod_1098" if permuted else "sequential",
        "result": "PASS",
        "bytes": BENCH.EXPECTED_BYTES,
        "operations": operations,
        "dma_operations": dma_operations,
        "elapsed_us": 50_000,
        "bytes_per_second": 23_120_080,
        "latency_p50_cycles": 100,
        "latency_p95_cycles": 120,
        "latency_max_cycles": 140,
        "submission_p50_cycles": 0 if path == "cpu_frame" else 40,
        "submission_p95_cycles": 0 if path == "cpu_frame" else 50,
        "submission_max_cycles": 0 if path == "cpu_frame" else 60,
        "staging_p50_cycles": 20 if path == "dma_batch8" else 0,
        "staging_p95_cycles": 30 if path == "dma_batch8" else 0,
        "staging_max_cycles": 40 if path == "dma_batch8" else 0,
        "tail_cpu_cycles": 300 if path == "dma_batch8" else 0,
        "expected_crc32": BENCH.expected_crc32_hex(permuted),
        "actual_crc32": BENCH.expected_crc32_hex(permuted),
        "data_errors": 0,
        "application_callbacks": 1099 * (trial + 1),
        "semaphore_give_failures": 0,
        "guards_ok": True,
        "radio_initialized": False,
    }
    return record


def valid_trials(mode="cpu-batch"):
    records = []
    if mode == "cpu-batch":
        trial_count = BENCH.TRIALS
        order = BENCH.ORDER
    elif mode == "frame-repeat":
        trial_count = BENCH.FRAME_REPEAT_TRIALS
        order = (("dma_frame",),)
    elif mode == "frame-reinstall":
        trial_count = BENCH.FRAME_REINSTALL_TRIALS
        order = (("dma_frame",),)
    elif mode == "frame-backlog2":
        trial_count = BENCH.FRAME_BACKLOG2_TRIALS
        order = (("dma_frame",),)
    else:
        trial_count = BENCH.FRAME_PERMUTE_TRIALS
        order = (("dma_frame",),)
    for trial in range(trial_count):
        for path in order[trial % len(order)]:
            record = trial_record(trial, path, permuted=mode == "frame-permute" and trial == 1)
            if mode == "frame-reinstall" and path == "dma_frame":
                record["application_callbacks"] = 1099
            records.append(record)
    return records


def valid_heap_samples(trial_count=BENCH.FRAME_PERMUTE_TRIALS):
    operations = [0, *range(128, 1099, 128), 1099]
    return [
        {
            "type": "heap_samples",
            "trial": trial,
            "heap_samples": [[trial, completed, 280_000, 240_000] for completed in operations],
        }
        for trial in range(trial_count)
    ]


class S3PsramCopyBenchmarkTests(unittest.TestCase):
    def test_setup_enforces_single_mode_specific_dma_handle(self):
        setup = {
            "type": "setup",
            "mode": "cpu_batch",
            "trials": BENCH.TRIALS,
            "bytes": BENCH.EXPECTED_BYTES,
            "state_bytes": 13_272,
            "source_period_bytes": 67_328,
            "frame_dma_install_us": 0,
            "frame_dma_backlog": 0,
            "batch_dma_install_us": 568,
            "internal_free_after_dma_install": 296_480,
            "psram_largest_after_alloc": 933_888,
            "radio_initialized": False,
        }
        BENCH.validate_setup(setup, "cpu-batch")
        with self.assertRaisesRegex(ValueError, "only its burst-enabled"):
            BENCH.validate_setup({**setup, "frame_dma_install_us": 100}, "cpu-batch")

        frame_setup = {**setup, "mode": "frame_repeat", "trials": BENCH.FRAME_REPEAT_TRIALS,
                       "frame_dma_install_us": 554, "frame_dma_backlog": 1, "batch_dma_install_us": 0}
        BENCH.validate_setup(frame_setup, "frame-repeat")

        permute_setup = {**setup, "mode": "frame_permute", "trials": BENCH.FRAME_PERMUTE_TRIALS,
                         "frame_dma_install_us": 539, "frame_dma_backlog": 1, "batch_dma_install_us": 0}
        BENCH.validate_setup(permute_setup, "frame-permute")

        reinstall_setup = {**setup, "mode": "frame_reinstall", "trials": BENCH.FRAME_REINSTALL_TRIALS,
                           "frame_dma_install_us": 539, "frame_dma_backlog": 1, "batch_dma_install_us": 0}
        BENCH.validate_setup(reinstall_setup, "frame-reinstall")

        backlog2_setup = {**setup, "mode": "frame_backlog2", "trials": BENCH.FRAME_BACKLOG2_TRIALS,
                          "frame_dma_install_us": 600, "frame_dma_backlog": 2, "batch_dma_install_us": 0}
        BENCH.validate_setup(backlog2_setup, "frame-backlog2")
        with self.assertRaisesRegex(ValueError, "only its no-burst"):
            BENCH.validate_setup({**backlog2_setup, "frame_dma_backlog": 1}, "frame-backlog2")

    def test_plain_safeinfo_line_is_not_parsed_as_json(self):
        class SerialLine:
            def readline(self):
                return b"SAFEINFO radio=off wifi_initialized=0\n"

        line, payload = BENCH.parse_line(SerialLine(), "SAFEINFO ", structured=False)
        self.assertEqual(line, "SAFEINFO radio=off wifi_initialized=0")
        self.assertIsNone(payload)

    def test_structured_copybench_line_is_parsed_as_json(self):
        expected = {"type": "info", "radio_initialized": False}

        class SerialLine:
            def readline(self):
                return f"MCOPY {json.dumps(expected)}\n".encode()

        line, payload = BENCH.parse_line(SerialLine(), "MCOPY ")
        self.assertTrue(line.startswith("MCOPY "))
        self.assertEqual(payload, expected)

    def test_malformed_structured_line_is_preserved_in_error(self):
        class SerialLine:
            def readline(self):
                return b"MCOPY {broken}\n"

        with self.assertRaisesRegex(ValueError, "MCOPY "):
            BENCH.parse_line(SerialLine(), "MCOPY ")

    def test_expected_firmware_and_quad_psram_state_is_required(self):
        BENCH.validate_info({
            "type": "info",
            "profile": BENCH.PROFILE,
            "cpu_mhz": 240,
            "psram_mhz": 40,
            "psram_initialized": True,
            "psram_bytes": 2_097_152,
            "radio_initialized": False,
        })
        with self.assertRaisesRegex(ValueError, "firmware, PSRAM, CPU, or radio state"):
            BENCH.validate_info({
                "type": "info",
                "profile": BENCH.PROFILE,
                "cpu_mhz": 240,
                "psram_mhz": 40,
                "psram_initialized": True,
                "psram_bytes": 2_097_152,
                "radio_initialized": True,
            })

    def test_valid_rotated_trials_are_summarized_by_path(self):
        summary = BENCH.validate_trials(valid_trials(), "cpu-batch")
        self.assertEqual(set(summary), {"cpu_frame", "dma_batch8"})
        self.assertEqual(summary["cpu_frame"]["elapsed_us"]["count"], BENCH.TRIALS)
        self.assertTrue(summary["dma_batch8"]["all_guards_and_contents_pass"])

    def test_per_frame_repeat_mode_has_its_own_two_run_plan(self):
        summary = BENCH.validate_trials(valid_trials("frame-repeat"), "frame-repeat")
        self.assertEqual(set(summary), {"dma_frame"})
        self.assertEqual(summary["dma_frame"]["elapsed_us"]["count"], BENCH.FRAME_REPEAT_TRIALS)

    def test_permuted_second_spool_has_an_independent_expected_crc(self):
        self.assertEqual(BENCH.expected_crc32_hex(False), "76505282")
        self.assertNotEqual(BENCH.expected_crc32_hex(True), BENCH.expected_crc32_hex(False))
        summary = BENCH.validate_trials(valid_trials("frame-permute"), "frame-permute")
        self.assertTrue(summary["dma_frame"]["all_guards_and_contents_pass"])

    def test_wrong_trial_order_is_rejected(self):
        records = valid_trials("cpu-batch")
        records[0], records[1] = records[1], records[0]
        with self.assertRaisesRegex(ValueError, "preregistered trial stream"):
            BENCH.validate_trials(records, "cpu-batch")

    def test_reordered_trial_groups_are_rejected(self):
        records = valid_trials("cpu-batch")
        reordered = records[2:4] + records[0:2] + records[4:]
        with self.assertRaisesRegex(ValueError, "preregistered trial stream"):
            BENCH.validate_trials(reordered, "cpu-batch")

    def test_content_crc_failure_is_rejected(self):
        records = valid_trials("cpu-batch")
        records[0]["actual_crc32"] = "00000000"
        with self.assertRaisesRegex(ValueError, "integrity or workload"):
            BENCH.validate_trials(records, "cpu-batch")

    def test_incomplete_trial_set_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "expected 24 trial records"):
            BENCH.validate_trials(valid_trials("cpu-batch")[:-1], "cpu-batch")

    def test_wrong_destination_permutation_is_rejected(self):
        records = valid_trials("frame-permute")
        records[1]["destination_mapping"] = "sequential"
        with self.assertRaisesRegex(ValueError, "mapping, integrity or workload"):
            BENCH.validate_trials(records, "frame-permute")

    def test_permuted_run_requires_bounded_heap_series_for_both_spools(self):
        BENCH.validate_heap_samples(valid_heap_samples())
        with self.assertRaisesRegex(ValueError, "all 2 trials"):
            BENCH.validate_heap_samples(valid_heap_samples()[:1])

    def test_reinstall_receipt_requires_fresh_handle_and_heap_state(self):
        BENCH.validate_reinstall_record({
            "type": "reinstall", "result": "PASS", "install_us": 600,
            "internal_free": 295_900, "internal_largest": 245_760,
            "radio_initialized": False,
        })
        with self.assertRaisesRegex(ValueError, "fresh no-burst DMA handle"):
            BENCH.validate_reinstall_record(None)

    def test_reinstall_event_must_separate_the_two_copy_trials(self):
        BENCH.validate_reinstall_event_order(["trial:0", "reinstall", "trial:1"])
        with self.assertRaisesRegex(ValueError, "reinstalled between"):
            BENCH.validate_reinstall_event_order(["trial:0", "trial:1", "reinstall"])

    def test_backlog2_mode_validates_four_sequential_spools_and_heap_series(self):
        records = valid_trials("frame-backlog2")
        summary = BENCH.validate_trials(records, "frame-backlog2")
        self.assertEqual(summary["dma_frame"]["elapsed_us"]["count"], BENCH.FRAME_BACKLOG2_TRIALS)
        self.assertTrue(summary["dma_frame"]["all_guards_and_contents_pass"])
        BENCH.validate_heap_samples(valid_heap_samples(BENCH.FRAME_BACKLOG2_TRIALS),
                                    BENCH.FRAME_BACKLOG2_TRIALS)
        records[2]["application_callbacks"] -= 1
        with self.assertRaisesRegex(ValueError, "callback accounting"):
            BENCH.validate_trials(records, "frame-backlog2")

    def test_reinstall_mode_has_two_sequential_spools(self):
        summary = BENCH.validate_trials(valid_trials("frame-reinstall"), "frame-reinstall")
        self.assertEqual(summary["dma_frame"]["elapsed_us"]["count"], BENCH.FRAME_REINSTALL_TRIALS)
        self.assertTrue(summary["dma_frame"]["all_guards_and_contents_pass"])


if __name__ == "__main__":
    unittest.main()
