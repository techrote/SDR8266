"""Offline v4.20 matrix and receipt checks. All addresses are synthetic."""
import importlib.util
from pathlib import Path
import unittest

if __package__:
    from .test_s3_psram_copy_benchmark import BENCH, reset_interval_trial_record, valid_gdma_snapshot, valid_reset_interval_setup
else:
    from test_s3_psram_copy_benchmark import BENCH, reset_interval_trial_record, valid_gdma_snapshot, valid_reset_interval_setup


def geometry(cell, trial):
    stride = cell.stride if trial else 1084
    span = 1098 * stride + 908
    return {
        "destination_stride_bytes": stride, "logical_destination_span_bytes": span,
        "destination_span_bytes": span, "destination_guard_offset_bytes": span,
        "destination_capacity_bytes": 1192238, "destination_base_shift_bytes": cell.shift if trial else 0,
        "destination_rotation_before_boundary": cell.pre_rotation if trial else 0,
        "destination_rotation_after_boundary": 3 if trial else 0,
        "destination_mapping": ("runtime_stride_pre_rotation_then_three_slot_post_boundary_rotation" if trial
                                else "sequential_1084_byte_stride_phase_cycling_psram_baseline"),
    }


def setup_for(cell):
    setup = valid_reset_interval_setup(5920)
    setup.update({
        "trials": 2, "destination_bytes": 1192238, "destination_stride_bytes": cell.stride,
        "destination_allocation_bytes": 1192443, "destination_allocation_capacity_bytes": 1192443,
        "trial0_destination_stride_bytes": 1084, "trial0_logical_destination_span_bytes": 1191140,
        "mapped_trial1_logical_destination_span_bytes": 1098 * cell.stride + 908,
        "mapped_trial_1_destination_base_address": f"0x{0x3C000018 + cell.shift:08X}",
        "mapped_trial_1_destination_base_phase_mod32": (24 + cell.shift) % 32,
        "runtime_destination_stride_rotation_control": True, "destination_base_shift_bytes": cell.shift,
        "pre_boundary_destination_rotation": cell.pre_rotation, "post_reset_destination_rotation": 3,
        "post_reset_destination_rotation_start_operation": 655, "reset_mode": "BOUNDARY_DUAL_ORDER",
        "destination_rotation_scope": "runtime_pre_boundary_and_post_reset",
        "reset_sequence_order": "RX-TX", "reset_events_planned": 2,
        "boundary_reset_attempt": 1755, "boundary_reset_completed_copies": 1754,
        "boundary_internal_canary_bytes": 1052, "boundary_internal_canary_reset_api_calls": 2,
        "global_boundary_attempts": [1755, 2854],
    })
    return setup


def bench_trial(cell, index):
    rec = reset_interval_trial_record(index, 5920)
    rec.update(geometry(cell, index))
    crc = BENCH.expected_phasecycle_gap_mapped_crc32_hex(3 if index else 0)
    rec.update(expected_crc32=crc, actual_crc32=crc)
    if index:
        rec["application_callbacks"] += 1
        rec["gdma_snapshot"] = valid_gdma_snapshot(7020, raw_status=True, freeze_frame=True)
    return rec


class RuntimeMappingTests(unittest.TestCase):
    def test_all_six_selectors_match_plan_and_both_trial_spans(self):
        path = Path(BENCH.__file__).with_name("plan_v420_stride_rotation_matrix.py")
        spec = importlib.util.spec_from_file_location("v420_plan", path)
        plan = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(plan)
        allowed = {(row["shift"], row["stride"], row["pre_rotation"]) for row in plan.MATRIX}
        for shift in (84, 87):
            for stride in (1084, 1085):
                for rotation in range(6):
                    with self.subTest(shift=shift, stride=stride, rotation=rotation):
                        if (shift, stride, rotation) not in allowed:
                            with self.assertRaises(ValueError):
                                BENCH.select_runtime_map(shift, stride, rotation)
                            continue
                        cell = BENCH.select_runtime_map(shift, stride, rotation)
                        self.assertEqual(cell.command, f"DSTMAP {shift} {stride} {rotation}")
                        self.assertEqual(cell.acknowledgement, f"DSTMAP OK shift={shift} stride={stride} pre_rotation={rotation}")
                        BENCH.validate_setup(setup_for(cell), "phasecycle-gap32-source1-rotate8-1084",
                                             destination_origin_mod32=24, boundary_dual_reset_order_control=True,
                                             boundary_selective_reset_control=True,
                                             boundary_dual_reset_extended_epoch=True, boundary_dual_reset_order="RX-TX",
                                             selected_reset_channel="RX", runtime_map=cell)
                        records = [bench_trial(cell, i) for i in (0, 1)]
                        BENCH.validate_trials(records, "phasecycle-gap32-source1-rotate8-1084",
                                              boundary_dual_reset_extended_epoch=True,
                                              boundary_dual_reset_destination_rotation=3,
                                              channelreset_selective_backlog4_control=True,
                                              boundary_internal_canary=True, runtime_map=cell)
        with self.assertRaises(ValueError):
            BENCH.select_runtime_map(84, 1084, False)

    def test_v421_phase_preserving_rotation_has_four_exact_cells(self):
        allowed = {(84, 1084, 0), (84, 1084, 8), (87, 1084, 0), (87, 1084, 8)}
        for shift in (84, 87):
            for rotation in (0, 8):
                cell = BENCH.select_runtime_map(shift, 1084, rotation, allow_v421=True)
                self.assertIn(tuple(cell), allowed)
                self.assertEqual(cell.span, 1098 * 1084 + 908)
                self.assertEqual((8 * 1084) % 32, 0)
                if rotation == 8:
                    with self.assertRaises(ValueError):
                        BENCH.select_runtime_map(shift, 1084, rotation)
        for cell in ((84, 1084, 1), (87, 1084, 9), (84, 1085, 4), (83, 1084, 8)):
            with self.subTest(cell=cell), self.assertRaises(ValueError):
                BENCH.select_runtime_map(*cell, allow_v421=True)

    def test_duplicate_wire_key_is_rejected_even_when_values_agree(self):
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            BENCH.unique_map_record([("post_reset_destination_rotation", 3), ("post_reset_destination_rotation", 3)])

    def test_unverified_mapped_bytes_or_guards_block_completion(self):
        cell = BENCH.select_runtime_map(84, 1085, 4)
        for key, value in (("actual_crc32", "00000000"), ("guards_ok", False), ("data_errors", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                BENCH.validate_trials(
                    [bench_trial(cell, 0), {**bench_trial(cell, 1), key: value}],
                    "phasecycle-gap32-source1-rotate8-1084", channelreset_selective_backlog4_control=True,
                    boundary_dual_reset_extended_epoch=True, boundary_dual_reset_destination_rotation=3,
                    boundary_internal_canary=True, runtime_map=cell)

    def test_geometry_rejects_wrong_origin_guard_and_baseline_rotation(self):
        cell = BENCH.select_runtime_map(87, 1085, 5)
        for name, value in (("mapped_trial_1_destination_base_address", "0x3C000077"),
                            ("destination_allocation_capacity_bytes", 1191345),
                            ("mapped_trial1_logical_destination_span_bytes", 1191140)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                BENCH.validate_map_setup({**setup_for(cell), name: value}, cell)
        for index, name, value in ((1, "destination_guard_offset_bytes", 1191140),
                                    (0, "destination_rotation_before_boundary", 5)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                BENCH.validate_map_trial({**bench_trial(cell, index), name: value}, cell)

    def test_timeout_checks_full_address_and_tail_with_no_integrity_promotion(self):
        cell = BENCH.select_runtime_map(84, 1085, 4)
        # Slots cover the preregistered window, rotation switch, tail, and next cycle.
        for i, slot in ((652, 656), (653, 657), (655, 658), (1098, 1098), (1099, 3)):
            addr = 0x3C000018 + 84 + slot * 1085
            rec = {
                "type": "error", "stage": "dma_completion_timeout", "trial": 1, "operation_index": i,
                "path": "dma_frame_phasecycle_gap_destination", "destination_slot": slot,
                "src_offset": ((i % 1099) * 1052) % 67328, "dst_offset": slot * 1085,
                "dst_address": f"0x{addr:X}", "dst_phase_mod32": addr % 32,
                "bytes": 908 if i == 1098 else 1052, "callback_timeout_ms": 5000, "radio_initialized": False,
                "gdma_snapshot": valid_gdma_snapshot(1099 + i, raw_status=True, freeze_frame=True),
            }
            result = {"setup": setup_for(cell), "trials": [bench_trial(cell, 0)],
                      "device_event_order": ["trial:0"], "boundary_reset_records": [], "boundary_internal_canaries": []}
            BENCH.record_map_timeout(result, rec, cell)
            self.assertEqual(result["copy_integrity_result"], "INCONCLUSIVE")
            self.assertEqual(result["experiment_outcome"], "V420_DMA_COMPLETION_TIMEOUT")
            self.assertEqual(result["summary"]["in_primary_window"], i in (652, 653))
            with self.assertRaises(ValueError):
                BENCH.record_map_timeout(result, {**rec, "dst_address": f"0x{addr + 32:X}"}, cell)
            self.assertEqual(result["result"], "INCONCLUSIVE")

    def test_v421_timeout_remains_inconclusive_and_is_profile_labeled(self):
        cell = BENCH.select_runtime_map(84, 1084, 8, allow_v421=True)
        operation, slot = 652, 660
        address = 0x3C000018 + cell.shift + slot * cell.stride
        record = {
            "type": "error", "stage": "dma_completion_timeout", "trial": 1,
            "operation_index": operation, "path": "dma_frame_phasecycle_gap_destination",
            "destination_slot": slot, "src_offset": ((operation % 1099) * 1052) % 67328,
            "dst_offset": slot * cell.stride, "dst_address": f"0x{address:X}",
            "dst_phase_mod32": address % 32, "bytes": 1052, "callback_timeout_ms": 5000,
            "radio_initialized": False,
            "gdma_snapshot": valid_gdma_snapshot(1099 + operation, raw_status=True, freeze_frame=True),
        }
        result = {"setup": setup_for(cell), "trials": [bench_trial(cell, 0)],
                  "device_event_order": ["trial:0"], "boundary_reset_records": [],
                  "boundary_internal_canaries": [],
                  "runtime_phase_preserving_rotation_1084_control_instrumentation": True}
        BENCH.record_map_timeout(result, record, cell)
        self.assertEqual(result["experiment_outcome"], "V421_DMA_COMPLETION_TIMEOUT")
        self.assertEqual(result["copy_integrity_result"], "INCONCLUSIVE")
        self.assertEqual(result["result"], "INCONCLUSIVE")
