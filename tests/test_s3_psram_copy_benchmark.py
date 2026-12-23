import importlib.util
import io
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "specimens" / "s3-psram-probe" / "run_copy_benchmark.py"
SPEC = importlib.util.spec_from_file_location("s3_psram_copy_benchmark", MODULE_PATH)
BENCH = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(BENCH)


def trial_record(trial, path, permuted=False, destination_rotation=0, source_rotation=0):
    operations, dma_operations = {
        "cpu_frame": (1099, 0),
        "dma_frame": (1099, 1099),
        "dma_frame_aligned_destination": (1099, 1099),
        "dma_frame_phase28_destination": (1099, 1099),
        "dma_frame_phasecycle_gap_destination": (1099, 1099),
        "dma_batch8": (140, 137),
    }[path]
    record = {
        "type": "trial",
        "trial": trial,
        "path": path,
        "destination_mapping": ("source_frame_i_plus_1_mod_1098_to_slot_i_plus_8_mod_1098_at_1084_byte_stride"
                                if source_rotation == 1 and destination_rotation == 8 else
                                "source_frame_i_to_slot_i_plus_1_mod_1098_at_1084_byte_stride"
                                if destination_rotation == 1 else
                                "source_frame_i_to_slot_i_plus_8_mod_1098_at_1084_byte_stride"
                                if destination_rotation == 8 else
                                "sequential_1084_byte_stride_phase_cycling_psram_destination"
                                if path == "dma_frame_phasecycle_gap_destination" else
                                "sequential_1056_byte_stride_phase28_psram_destination"
                                if path == "dma_frame_phase28_destination" else
                                "sequential_1056_byte_stride_aligned_psram_destination"
                                if path == "dma_frame_aligned_destination" else
                                "source_frame_i_to_slot_7i_mod_1098" if permuted else "sequential"),
        "result": "PASS",
        "bytes": BENCH.EXPECTED_BYTES,
        **({"destination_span_bytes": BENCH.ALIGNED_DESTINATION_SPAN_BYTES}
           if path in {"dma_frame_aligned_destination", "dma_frame_phase28_destination"} else {}),
        **({"destination_span_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES}
           if path == "dma_frame_phasecycle_gap_destination" else {}),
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
        "expected_crc32": (BENCH.expected_phasecycle_gap_mapped_crc32_hex(destination_rotation, source_rotation)
                           if destination_rotation or source_rotation
                           else BENCH.expected_crc32_hex(permuted)),
        "actual_crc32": (BENCH.expected_phasecycle_gap_mapped_crc32_hex(destination_rotation, source_rotation)
                         if destination_rotation or source_rotation
                         else BENCH.expected_crc32_hex(permuted)),
        "data_errors": 0,
        "application_callbacks": 1099 * (trial + 1),
        "semaphore_give_failures": 0,
        "guards_ok": True,
        **({"prefix_canary_errors": 0, "trailing_canary_errors": 0,
            "first_prefix_canary_error_offset": 0xFFFFFFFF,
            "first_trailing_canary_error_offset": 0xFFFFFFFF}
           if path in {"dma_frame_phase28_destination", "dma_frame_phasecycle_gap_destination"} else {}),
        "radio_initialized": False,
    }
    return record


def valid_trials(mode="cpu-batch", *, reinstall_backlog4=False, channelreset_backlog4=False, channelreset_each_backlog4=False):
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
    elif mode == "frame-backlog1":
        trial_count = BENCH.FRAME_BACKLOG1_TRIALS
        order = (("dma_frame",),)
    elif mode == "frame-backlog2":
        trial_count = BENCH.FRAME_BACKLOG2_TRIALS
        order = (("dma_frame",),)
    elif mode == "aligned-destination-1052":
        trial_count = BENCH.ALIGNED_DESTINATION_TRIALS
        order = (("dma_frame_aligned_destination",),)
    elif mode == "phase28-destination-1052":
        trial_count = BENCH.PHASE28_DESTINATION_TRIALS
        order = (("dma_frame_phase28_destination",),)
    elif mode == "phasecycle-gap32-1084":
        trial_count = BENCH.PHASECYCLE_GAP_DESTINATION_TRIALS
        order = (("dma_frame_phasecycle_gap_destination",),)
    elif mode == "phasecycle-gap32-rotate1-1084":
        trial_count = BENCH.PHASECYCLE_GAP_ROTATE1_DESTINATION_TRIALS
        order = (("dma_frame_phasecycle_gap_destination",),)
    elif mode == "phasecycle-gap32-rotate8-1084":
        trial_count = BENCH.PHASECYCLE_GAP_ROTATE8_DESTINATION_TRIALS
        order = (("dma_frame_phasecycle_gap_destination",),)
    elif mode == "phasecycle-gap32-source1-rotate8-1084":
        trial_count = (BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS
                       if channelreset_each_backlog4 else
                       BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS
                       if channelreset_backlog4 else
                       BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS
                       if reinstall_backlog4 else BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS)
        order = (("dma_frame_phasecycle_gap_destination",),)
    else:
        trial_count = BENCH.FRAME_PERMUTE_TRIALS
        order = (("dma_frame",),)
    for trial in range(trial_count):
        for path in order[trial % len(order)]:
            record = trial_record(
                trial, path, permuted=mode == "frame-permute" and trial == 1,
                destination_rotation=(
                    1 if mode == "phasecycle-gap32-rotate1-1084" and trial > 0 else
                    8 if mode in {"phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"} and trial > 0 else 0),
                source_rotation=1 if mode == "phasecycle-gap32-source1-rotate8-1084" and trial > 0 else 0)
            if mode == "frame-reinstall" and path == "dma_frame":
                record["application_callbacks"] = 1099
            records.append(record)
    return records


def reset_interval_trial_record(trial, reset_interval):
    record = trial_record(
        trial, "dma_frame_phasecycle_gap_destination", destination_rotation=0, source_rotation=0)
    if trial == 0:
        metrics = {
            "operations": BENCH.FULL_FRAME_COUNT + 1,
            "bytes": BENCH.EXPECTED_BYTES,
            "mapping_cycle_operations": BENCH.FULL_FRAME_COUNT + 1,
            "full_mapping_cycles": 1,
            "partial_cycle_operations": 0,
            "unique_payload_bytes": BENCH.EXPECTED_BYTES,
        }
    else:
        metrics = BENCH.phasecycle_gap_interval_metrics(reset_interval)
    record.update({
        "operations": metrics["operations"],
        "dma_operations": metrics["operations"],
        "bytes": metrics["bytes"],
        "mapping_cycle_operations": metrics["mapping_cycle_operations"],
        "full_mapping_cycles": metrics["full_mapping_cycles"],
        "partial_cycle_operations": metrics["partial_cycle_operations"],
        "unique_payload_bytes": metrics["unique_payload_bytes"],
        "application_callbacks": BENCH.FULL_FRAME_COUNT + 1 + trial * reset_interval,
    })
    callbacks = record["application_callbacks"]
    snapshot = valid_gdma_snapshot(callbacks, raw_status=True, freeze_frame=True)
    snapshot.update({
        "rx_descriptor_error_count": 0,
        "rx_eof_descriptor_error_coincident_count": 0,
        "last_rx_descriptor_error_raw_intr_status": 0,
        "last_rx_descriptor_error_masked_intr_status": 0,
    })
    record["gdma_snapshot"] = snapshot
    return record


def valid_reset_interval_setup(reset_interval):
    metrics = BENCH.phasecycle_gap_interval_metrics(reset_interval)
    return {
        "type": "setup",
        "mode": "frame_phasecycle_gap_source1_rotate8_destination",
        "trials": BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS,
        "bytes": metrics["bytes"],
        "operations": reset_interval,
        "baseline_operations": BENCH.FULL_FRAME_COUNT + 1,
        "reset_interval_operations": reset_interval,
        "mapping_cycle_operations": metrics["mapping_cycle_operations"],
        "full_mapping_cycles": metrics["full_mapping_cycles"],
        "partial_cycle_operations": metrics["partial_cycle_operations"],
        "unique_payload_bytes": metrics["unique_payload_bytes"],
        "destination_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES,
        "destination_stride_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE,
        "destination_origin_mod32": 24,
        "destination_prefix_canary_bytes": 56,
        "destination_prefix_guard_bytes": 32,
        "destination_prefix_alignment_padding_bytes": 24,
        "destination_trailing_guard_bytes": 32,
        "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 88,
        "state_bytes": 20_000,
        "source_period_bytes": BENCH.SOURCE_PERIOD,
        "frame_dma_install_us": 500,
        "frame_dma_backlog": 4,
        "batch_dma_install_us": 0,
        "internal_free_after_dma_install": 200_000,
        "psram_largest_after_alloc": 500_000,
        "radio_initialized": False,
    }


def selective_reset_record(channel="RX"):
    selected_mask = 1 if channel == "RX" else 2
    rx_result, tx_result = ((0, -2_147_483_648) if channel == "RX"
                            else (-2_147_483_648, 0))
    return {
        "type": "channel_reset", "result": "PASS", "after_trial": 0,
        "selected_channel": channel, "selected_mask": selected_mask,
        "rx_reset_disposition": "ATTEMPTED" if channel == "RX" else "NOT_ATTEMPTED",
        "tx_reset_disposition": "ATTEMPTED" if channel == "TX" else "NOT_ATTEMPTED",
        "rx_reset_result": rx_result, "tx_reset_result": tx_result,
        "handle_rx_start_attempts_before": 1099,
        "handle_tx_start_attempts_before": 1099,
        "handle_rx_eof_before": 1099, "handle_tx_eof_before": 1099,
        "application_callbacks_before": 1099,
        "fsm_state_before": 1, "fsm_state_after": 1,
        "radio_initialized": False,
        "rx_pending_raw_before": 0, "rx_pending_masked_before": 0,
        "tx_pending_raw_before": 0, "tx_pending_masked_before": 0,
        "rx_pending_raw_after": 0, "rx_pending_masked_after": 0,
        "tx_pending_raw_after": 0, "tx_pending_masked_after": 0,
    }


def boundary_selective_reset_record(channel="RX"):
    selected_mask = 1 if channel == "RX" else 2
    rx_result, tx_result = ((0, -2_147_483_648) if channel == "RX"
                            else (-2_147_483_648, 0))
    record = {
        "type": "boundary_reset", "result": "PASS",
        "current_start_attempt": 1755, "trial": 1, "operation_index": 655,
        "snapshot_error_before": 0, "snapshot_error_after": 0,
        "selected_reset_channel": channel, "selected_mask": selected_mask,
        "reset_api_attempted": True, "reset_api_calls": 1,
        "rx_reset_disposition": "ATTEMPTED" if channel == "RX" else "NOT_ATTEMPTED",
        "tx_reset_disposition": "ATTEMPTED" if channel == "TX" else "NOT_ATTEMPTED",
        "reset_error": 0, "rx_reset_result": rx_result, "tx_reset_result": tx_result,
        "reset_selected_mask": selected_mask,
        "application_callbacks_before": 1754, "application_callbacks_after": 1754,
        "semaphore_give_failures_before": 0, "semaphore_give_failures_after": 0,
        "dma_may_be_active_before": False, "dma_may_be_active_after": False,
        "fsm_state_before": 1, "fsm_state_after": 1,
        "radio_initialized": False,
    }
    for field in ("rx_start_attempts", "tx_start_attempts", "rx_normal_eof", "tx_eof"):
        record[f"{field}_before"] = 1754
        record[f"{field}_after"] = 1754
    for field in ("rx_abnormal_eof", "rx_descriptor_errors", "tx_descriptor_errors",
                  "rx_start_failures", "tx_start_failures"):
        record[f"{field}_before"] = 0
        record[f"{field}_after"] = 0
    for field in ("rx_pending_raw", "tx_pending_raw"):
        # TX raw status 9 is a documented idle residue; the enabled mask is zero.
        value = 9 if field == "tx_pending_raw" else 0
        record[f"{field}_before"] = value
        record[f"{field}_after"] = value
    for field in ("rx_pending_masked", "tx_pending_masked"):
        record[f"{field}_before"] = 0
        record[f"{field}_after"] = 0
    return record


def boundary_selective_snapshot(attempt, channel="RX"):
    prior = attempt - 1
    snapshot = selective_gdma_snapshot(
        prior_completions=prior,
        register_snapshot_start_attempt=prior,
        fsm_state=1)
    snapshot["tx_pending_raw_intr_status"] = 9
    return {
        "type": "boundary_snapshot",
        "current_start_attempt": attempt,
        "global_prior_completions": prior,
        "trial": 1,
        "operation_index": attempt - 1100,
        "reset_mode": "BOUNDARY_SELECTIVE",
        "selected_reset_channel": channel,
        "gdma_snapshot": snapshot,
        "radio_initialized": False,
    }


def boundary_internal_canary_record(channel="RX"):
    crc = BENCH.expected_boundary_internal_canary_crc32_hex()
    return {
        "type": "boundary_internal_canary", "result": "PASS",
        "selected_reset_channel": channel, "global_start_attempt": 1755,
        "bytes": BENCH.FRAME_BYTES, "source_memory": "internal_dma",
        "destination_memory": "internal_dma", "callbacks_before": 1754,
        "callbacks_after": 1755, "semaphore_give_failures_after": 0,
        "data_errors": 0, "expected_crc32": crc, "actual_crc32": crc,
        "submit_cycles": 147, "radio_initialized": False,
    }


def no_reset_checkpoint_record():
    return {
        "type": "no_reset_checkpoint", "result": "PASS", "after_trial": 0,
        "reset_mode": "NONE", "selected_channel": "NONE", "selected_mask": 0,
        "reset_api_attempted": False, "reset_api_calls": 0,
        "rx_reset_disposition": "NOT_ATTEMPTED", "tx_reset_disposition": "NOT_ATTEMPTED",
        "rx_reset_result": -2_147_483_648, "tx_reset_result": -2_147_483_648,
        "handle_rx_start_attempts_before": 1099, "handle_tx_start_attempts_before": 1099,
        "handle_rx_eof_before": 1099, "handle_tx_eof_before": 1099,
        "application_callbacks_before": 1099, "fsm_state_before": 1,
        "handle_rx_start_attempts_after": 1099, "handle_tx_start_attempts_after": 1099,
        "handle_rx_eof_after": 1099, "handle_tx_eof_after": 1099,
        "application_callbacks_after": 1099, "fsm_state_after": 1,
        "rx_abnormal_eof_before": 0, "rx_abnormal_eof_after": 0,
        "rx_descriptor_errors_before": 0, "rx_descriptor_errors_after": 0,
        "tx_descriptor_errors_before": 0, "tx_descriptor_errors_after": 0,
        "rx_start_failures_before": 0, "rx_start_failures_after": 0,
        "tx_start_failures_before": 0, "tx_start_failures_after": 0,
        "semaphore_give_failures": 0, "radio_initialized": False,
    }


def selective_gdma_snapshot(*, prior_completions, start_attempts=None,
                            register_snapshot_start_attempt=None, fsm_state=1):
    snapshot = valid_gdma_snapshot(prior_completions, raw_status=True, freeze_frame=True)
    snapshot.update({
        "rx_descriptor_error_count": 0,
        "rx_eof_descriptor_error_coincident_count": 0,
        "last_rx_descriptor_error_raw_intr_status": 0,
        "last_rx_descriptor_error_masked_intr_status": 0,
        "rx_start_attempt_count": prior_completions if start_attempts is None else start_attempts,
        "tx_start_attempt_count": prior_completions if start_attempts is None else start_attempts,
        "register_snapshot_start_attempt": (prior_completions if register_snapshot_start_attempt is None
                                             else register_snapshot_start_attempt),
        "fsm_state": fsm_state,
    })
    return snapshot


def selective_boundary_snapshot(attempt, channel="RX"):
    expected = ({
        "global_prior_completions": 1754,
        "unreset_channel_prior_completions": 1754,
        "selected_channel_prior_completions": 655,
        "unreset_channel_pending_attempt_age": 1755,
        "selected_channel_pending_attempt_age": 656,
    } if attempt == 1755 else {
        "global_prior_completions": 2853,
        "unreset_channel_prior_completions": 2853,
        "selected_channel_prior_completions": 1754,
        "unreset_channel_pending_attempt_age": 2854,
        "selected_channel_pending_attempt_age": 1755,
    })
    return {
        "type": "boundary_snapshot", "current_start_attempt": attempt,
        "trial": 1, "operation_index": attempt - 1100,
        "selected_reset_channel": channel, **expected,
        "gdma_snapshot": selective_gdma_snapshot(
            prior_completions=attempt - 1,
            register_snapshot_start_attempt=attempt - 1),
        "radio_initialized": False,
    }


def no_reset_boundary_snapshot(attempt):
    return {
        "type": "boundary_snapshot", "current_start_attempt": attempt,
        "global_prior_completions": attempt - 1,
        "trial": 1, "operation_index": attempt - 1100, "reset_mode": "NONE",
        "gdma_snapshot": selective_gdma_snapshot(
            prior_completions=attempt - 1,
            register_snapshot_start_attempt=attempt - 1),
        "radio_initialized": False,
    }


def boundary_canary_no_reset_snapshot(attempt):
    record = no_reset_boundary_snapshot(attempt)
    record["operation_index"] = attempt - 1100 - (1 if attempt == 2854 else 0)
    return record


def boundary_no_reset_checkpoint_record(stage):
    callbacks = 1754 if stage == "before" else 1755
    snapshot = selective_gdma_snapshot(
        prior_completions=callbacks,
        register_snapshot_start_attempt=callbacks,
        fsm_state=1)
    snapshot.update({"rx_link_parked": 1, "tx_link_parked": 1})
    return {
        "type": "boundary_no_reset_checkpoint", "stage": stage,
        "result": "PASS", "global_start_attempt": 1755,
        "reset_mode": "NONE", "selected_reset_channel": "NONE",
        "selected_mask": 0, "reset_api_attempted": False, "reset_api_calls": 0,
        "snapshot_error": 0, "expected_callbacks": callbacks,
        "application_callbacks": callbacks, "semaphore_give_failures": 0,
        "dma_may_be_active": False, "fsm_state": 1,
        "rx_link_parked": 1, "tx_link_parked": 1,
        "radio_initialized": False, "gdma_snapshot": snapshot,
    }


def selective_pre_start_snapshots(timeout_attempt):
    slots = []
    for attempt in (1752, 1755, 1757, 2854):
        valid = attempt <= timeout_attempt
        slots.append({
            "valid": valid,
            "completed_start_attempts_before": attempt - 1 if valid else 0,
            "current_start_attempt": attempt if valid else 0,
            "fsm_state": 2 if valid else 0,
            "rx_raw_intr_status": 0, "rx_masked_intr_status": 0,
            "tx_raw_intr_status": 0, "tx_masked_intr_status": 0,
            "rx_success_eof_desc_addr": "0x3FC92000" if valid else "0x0",
            "rx_error_eof_desc_addr": "0x3FC92020" if valid else "0x0",
            "tx_eof_desc_addr": "0x3FC93000" if valid else "0x0",
            "rx_intr_enable": 0, "tx_intr_enable": 0,
            "rx_fifo_status": 0, "tx_fifo_status": 0,
            "extmem_reject_raw": 0, "extmem_reject_status": 0,
            "extmem_reject_interrupt_enable": 0, "extmem_reject_address": "0x0",
            "rx_link_head_addr": "0x3FC92040" if valid else "0x0",
            "tx_link_head_addr": "0x3FC93040" if valid else "0x0",
            "rx_prefetched_desc_addr": 0, "tx_prefetched_desc_addr": 0,
            "rx_link_parked": 0, "tx_link_parked": 0,
            "rx_mount_result": 0, "tx_mount_result": 0,
        })
    return slots


def selective_timeout_record(attempt, channel="RX"):
    operation = attempt - 1100
    completed = attempt - 1
    slot = operation % (BENCH.FULL_FRAME_COUNT + 1)
    destination_offset = slot * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE
    source_offset = (slot * BENCH.FRAME_BYTES) % BENCH.SOURCE_PERIOD
    snapshot = selective_gdma_snapshot(
        prior_completions=completed, start_attempts=attempt,
        register_snapshot_start_attempt=attempt, fsm_state=2)
    snapshot["pre_start_snapshots"] = selective_pre_start_snapshots(attempt)
    completed_mapped_operations = operation
    return {
        "type": "error", "stage": "dma_completion_timeout", "trial": 1,
        "operation_index": operation, "path": "dma_frame_phasecycle_gap_destination",
        "destination_slot": slot, "src_offset": source_offset,
        "dst_offset": destination_offset, "dst_address": "0x3D000000",
        "dst_phase_mod32": (24 + destination_offset) % 32,
        "bytes": BENCH.FRAME_BYTES, "application_callbacks": completed,
        "semaphore_give_failures": 0, "callback_timeout_ms": 5000,
        "heap_samples": [[1, op, 280_000, 240_000]
                         for op in [0, *range(128, completed_mapped_operations + 1, 128)]],
        "gdma_snapshot": snapshot, "radio_initialized": False,
    }


def valid_channel_reset_record(after_trial, total):
    return {
        "type": "channel_reset", "result": "PASS", "after_trial": after_trial,
        "rx_reset_result": 0, "tx_reset_result": 0,
        "handle_rx_start_attempts_before": total,
        "handle_tx_start_attempts_before": total,
        "handle_rx_eof_before": total, "handle_tx_eof_before": total,
        "application_callbacks_before": total,
        "fsm_state_before": 1, "fsm_state_after": 1,
        "radio_initialized": False,
        "rx_pending_raw_before": 0, "rx_pending_masked_before": 0,
        "tx_pending_raw_before": 0, "tx_pending_masked_before": 0,
        "rx_pending_raw_after": 0, "rx_pending_masked_after": 0,
        "tx_pending_raw_after": 0, "tx_pending_masked_after": 0,
    }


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


def valid_gdma_snapshot(completions, raw_status=False, freeze_frame=False):
    snapshot = {
        "snapshot_error": 0,
        "rx_normal_eof_count": completions,
        "rx_abnormal_eof_count": 0,
        "rx_descriptor_error_count": 0,
        "tx_eof_count": completions,
        "tx_descriptor_error_count": 0,
        "last_rx_eof_desc_addr": "0x3FC90000",
        "last_tx_eof_desc_addr": "0x3FC91000",
        "last_rx_eof_flags": 1,
        "rx_start_attempt_count": completions,
        "rx_start_failure_count": 0,
        "last_rx_start_result": 0,
        "tx_start_attempt_count": completions,
        "tx_start_failure_count": 0,
        "last_tx_start_result": 0,
        "fsm_idle_to_run_wait_cas_success_count": completions,
        "fsm_idle_to_run_wait_cas_failure_count": 0,
        "fsm_run_to_idle_wait_cas_success_count": completions,
        "fsm_run_to_idle_wait_cas_failure_count": 0,
        "fsm_run_wait_to_run_transition_count": completions,
        "fsm_run_wait_to_idle_transition_count": 0,
        "fsm_idle_wait_to_idle_transition_count": completions,
        "fsm_state": 0,
    }
    if raw_status:
        snapshot.update({
            "last_rx_eof_raw_intr_status": 10,
            "last_rx_eof_masked_intr_status": 10,
            "last_rx_descriptor_error_raw_intr_status": 10,
            "last_rx_descriptor_error_masked_intr_status": 10,
            "rx_eof_descriptor_error_coincident_count": completions,
            "last_tx_eof_raw_intr_status": 1,
            "last_tx_eof_masked_intr_status": 1,
            "last_tx_descriptor_error_raw_intr_status": 0,
            "last_tx_descriptor_error_masked_intr_status": 0,
            "tx_eof_descriptor_error_coincident_count": 0,
            "rx_pending_raw_intr_status": 0,
            "rx_pending_masked_intr_status": 0,
            "tx_pending_raw_intr_status": 0,
            "tx_pending_masked_intr_status": 0,
        })
        snapshot["rx_descriptor_error_count"] = completions
    if freeze_frame:
        snapshot.update({
            "rx_current_link_head_addr": "0x3FC92000",
            "tx_current_link_head_addr": "0x3FC93000",
            "rx_prefetched_desc_addr": "0x3FC92020",
            "tx_prefetched_desc_addr": "0x3FC93020",
            "rx_link_parked": 0,
            "tx_link_parked": 0,
            "rx_mount_result": 0,
            "tx_mount_result": 0,
        })
    return snapshot


class S3PsramCopyBenchmarkTests(unittest.TestCase):
    def test_v4160_plus_87_timeout_signature_is_exact_and_radio_off(self):
        signature = BENCH.BOUNDARY_DUAL_RESET_V4160_TIMEOUT_SIGNATURES[1753]
        record = {
            **signature,
            "type": "error",
            "stage": "dma_completion_timeout",
            "trial": 1,
            "radio_initialized": False,
        }
        self.assertTrue(BENCH.boundary_dual_reset_v4160_timeout_matches(
            record, current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_v4160_timeout_matches(
            {**record, "dst_address": "0x3C0DD17E"}, current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_v4160_timeout_matches(
            {**record, "dst_phase_mod32": 30}, current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_v4160_timeout_matches(
            {**record, "radio_initialized": True}, current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_v4160_timeout_matches(
            record, current_start_attempt=1754))

    def test_v418_runtime_timeout_is_derived_from_reported_effective_base(self):
        setup = {
            "destination_allocation_shift_slack_bytes": 117,
            "destination_base_shift_selection": "runtime_operator_command",
            "mapped_trial_1_destination_base_address": "0x3c000100",
        }
        address = int(setup["mapped_trial_1_destination_base_address"], 16) + 706768
        record = {
            "operation_index": 652,
            "destination_slot": 652,
            "src_offset": 12624,
            "dst_offset": 706768,
            "dst_address": f"0x{address:x}",
            "dst_phase_mod32": address % 32,
            "application_callbacks": 1751,
            "type": "error",
            "stage": "dma_completion_timeout",
            "trial": 1,
            "radio_initialized": False,
        }
        self.assertTrue(BENCH.boundary_dual_reset_runtime_phase_address_timeout_matches(
            record, setup, current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_runtime_phase_address_timeout_matches(
            {**record, "dst_address": "0x3c0dd17d"}, setup, current_start_attempt=1753))
        self.assertTrue(BENCH.boundary_dual_reset_runtime_phase_address_timeout_matches(
            {**record, "dst_address": record["dst_address"].upper()}, setup,
            current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_runtime_phase_address_timeout_matches(
            {**record, "dst_phase_mod32": (address + 1) % 32}, setup, current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_runtime_phase_address_timeout_matches(
            record, {**setup, "destination_allocation_shift_slack_bytes": 87},
            current_start_attempt=1753))
        self.assertFalse(BENCH.boundary_dual_reset_runtime_phase_address_timeout_matches(
            record, setup, current_start_attempt=1754))

    def test_uart_event_capture_is_flushable_and_reports_compact_progress(self):
        stream = io.StringIO()
        BENCH.append_uart_event(stream, 'MCOPY {"type":"boundary_snapshot"}', 10.0, 11.25)
        event = json.loads(stream.getvalue())
        self.assertEqual(event, {
            "elapsed_seconds": 1.25,
            "line": 'MCOPY {"type":"boundary_snapshot"}',
        })
        self.assertEqual(BENCH.mcopy_progress_text({
            "type": "boundary_snapshot",
            "current_start_attempt": 1755,
            "selected_reset_channel": "RX",
            "large_snapshot": {"not": "printed"},
        }), "boundary_snapshot current_start_attempt=1755 selected_reset_channel=RX")

    def test_uart_no_progress_deadline_is_bounded_and_positive(self):
        self.assertFalse(BENCH.no_progress_expired(69.9, 10.0, 60.0))
        self.assertTrue(BENCH.no_progress_expired(70.0, 10.0, 60.0))
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            BENCH.no_progress_expired(10.0, 10.0, 0.0)

    def test_uart_stack_overflow_is_classified_as_a_device_fault(self):
        self.assertEqual(
            BENCH.classify_uart_fault("***ERROR*** A stack overflow in task main has been detected."),
            "DEVICE_TASK_STACK_OVERFLOW",
        )
        self.assertIsNone(BENCH.classify_uart_fault("Rebooting..."))

    def test_task_stack_watermarks_are_bytes_and_radio_disabled(self):
        BENCH.validate_task_stack_watermark({
            "type": "stack_watermark", "stage": "before_boundary_snapshot",
            "current_start_attempt": 1755, "free_bytes": 2184,
            "radio_initialized": False,
        })
        with self.assertRaisesRegex(ValueError, "invalid task stack-watermark"):
            BENCH.validate_task_stack_watermark({
                "type": "stack_watermark", "stage": "after_trial",
                "trial": 0, "free_bytes": "2184", "radio_initialized": False,
            })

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
        backlog1_setup = {**backlog2_setup, "mode": "frame_backlog1",
                          "frame_dma_backlog": 1}
        BENCH.validate_setup(backlog1_setup, "frame-backlog1")
        with self.assertRaisesRegex(ValueError, "only its no-burst"):
            BENCH.validate_setup({**backlog1_setup, "frame_dma_backlog": 2}, "frame-backlog1")

        aligned_setup = {
            **backlog2_setup,
            "mode": "aligned_psram",
            "trials": BENCH.ALIGNED_PSRAM_TRIALS,
            "bytes": BENCH.ALIGNED_PSRAM_TOTAL_BYTES,
            "operations": BENCH.ALIGNED_PSRAM_OPERATIONS,
            "destination_bytes": BENCH.ALIGNED_PSRAM_RING_BYTES,
        }
        BENCH.validate_setup(aligned_setup, "aligned-psram")
        with self.assertRaisesRegex(ValueError, "fixed-size destination ring"):
            BENCH.validate_setup({**aligned_setup, "destination_bytes": 1024}, "aligned-psram")

        aligned_destination_setup = {
            **backlog2_setup,
            "mode": "frame_aligned_destination",
            "trials": BENCH.ALIGNED_DESTINATION_TRIALS,
            "bytes": BENCH.EXPECTED_BYTES,
            "operations": BENCH.FULL_FRAME_COUNT + 1,
            "destination_bytes": BENCH.ALIGNED_DESTINATION_SPAN_BYTES,
            "destination_stride_bytes": BENCH.ALIGNED_DESTINATION_STRIDE,
        }
        BENCH.validate_setup(aligned_destination_setup, "aligned-destination-1052")
        with self.assertRaisesRegex(ValueError, "1,056-byte-stride"):
            BENCH.validate_setup({**aligned_destination_setup, "destination_stride_bytes": 1052},
                                 "aligned-destination-1052")

        phase28_setup = {
            **aligned_destination_setup,
            "mode": "frame_phase28_destination",
            "destination_origin_mod32": 28,
        }
        BENCH.validate_setup(phase28_setup, "phase28-destination-1052")
        with self.assertRaisesRegex(ValueError, "fixed-phase"):
            BENCH.validate_setup({**phase28_setup, "destination_origin_mod32": 0},
                                 "phase28-destination-1052")

        gap_setup = {
            **backlog2_setup,
            "mode": "frame_phasecycle_gap_destination",
            "trials": BENCH.PHASECYCLE_GAP_DESTINATION_TRIALS,
            "bytes": BENCH.EXPECTED_BYTES,
            "operations": BENCH.FULL_FRAME_COUNT + 1,
            "destination_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES,
            "destination_stride_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE,
            "destination_origin_mod32": 0,
            "destination_prefix_canary_bytes": 32,
            "destination_prefix_guard_bytes": 32,
            "destination_prefix_alignment_padding_bytes": 0,
            "destination_trailing_guard_bytes": 32,
            "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 64,
        }
        BENCH.validate_setup(gap_setup, "phasecycle-gap32-1084")
        with self.assertRaisesRegex(ValueError, "1,084-byte-stride"):
            BENCH.validate_setup({**gap_setup, "destination_stride_bytes": 1052},
                                 "phasecycle-gap32-1084")
        rotate_setup = {
            **gap_setup,
            "mode": "frame_phasecycle_gap_rotate1_destination",
            "trials": BENCH.PHASECYCLE_GAP_ROTATE1_DESTINATION_TRIALS,
        }
        BENCH.validate_setup(rotate_setup, "phasecycle-gap32-rotate1-1084")
        rotate8_setup = {
            **rotate_setup,
            "mode": "frame_phasecycle_gap_rotate8_destination",
            "trials": BENCH.PHASECYCLE_GAP_ROTATE8_DESTINATION_TRIALS,
        }
        BENCH.validate_setup(rotate8_setup, "phasecycle-gap32-rotate8-1084")
        source1_rotate8_setup = {
            **rotate8_setup,
            "mode": "frame_phasecycle_gap_source1_rotate8_destination",
            "trials": BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS,
        }
        BENCH.validate_setup(source1_rotate8_setup, "phasecycle-gap32-source1-rotate8-1084")
        source1_rotate8_origin4_setup = {
            **source1_rotate8_setup,
            "destination_origin_mod32": 4,
            "destination_prefix_canary_bytes": 36,
            "destination_prefix_alignment_padding_bytes": 4,
            "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 68,
        }
        BENCH.validate_setup(source1_rotate8_origin4_setup,
                             "phasecycle-gap32-source1-rotate8-1084",
                             destination_origin_mod32=4)
        with self.assertRaisesRegex(ValueError, "phase-cycle gap setup"):
            BENCH.validate_setup(source1_rotate8_origin4_setup,
                                 "phasecycle-gap32-source1-rotate8-1084")
        source1_rotate8_origin8_setup = {
            **source1_rotate8_setup,
            "destination_origin_mod32": 8,
            "destination_prefix_canary_bytes": 40,
            "destination_prefix_alignment_padding_bytes": 8,
            "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 72,
        }
        BENCH.validate_setup(source1_rotate8_origin8_setup,
                             "phasecycle-gap32-source1-rotate8-1084",
                             destination_origin_mod32=8)
        source1_rotate8_origin24_setup = {
            **source1_rotate8_setup,
            "destination_origin_mod32": 24,
            "destination_prefix_canary_bytes": 56,
            "destination_prefix_alignment_padding_bytes": 24,
            "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 88,
        }
        BENCH.validate_setup(source1_rotate8_origin24_setup,
                             "phasecycle-gap32-source1-rotate8-1084",
                             destination_origin_mod32=24)
        BENCH.validate_setup({**source1_rotate8_origin24_setup,
                              "trials": BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS,
                              "frame_dma_backlog": 4},
                             "phasecycle-gap32-source1-rotate8-1084",
                             destination_origin_mod32=24,
                             reinstall_backlog4_control=True)
        BENCH.validate_setup({**source1_rotate8_origin24_setup,
                              "trials": BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS,
                              "frame_dma_backlog": 4},
                             "phasecycle-gap32-source1-rotate8-1084",
                             destination_origin_mod32=24,
                             channelreset_backlog4_control=True)
        BENCH.validate_setup({**source1_rotate8_origin24_setup,
                              "trials": BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS,
                              "frame_dma_backlog": 4},
                             "phasecycle-gap32-source1-rotate8-1084",
                             destination_origin_mod32=24,
                             channelreset_each_backlog4_control=True)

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
        BENCH.validate_info({
            "type": "info",
            "profile": BENCH.DIAGNOSTIC_PROFILE,
            "cpu_mhz": 240,
            "psram_mhz": 40,
            "psram_initialized": True,
            "psram_bytes": 2_097_152,
            "radio_initialized": False,
        }, BENCH.DIAGNOSTIC_PROFILE)
        BENCH.validate_info({
            "type": "info",
            "profile": BENCH.RAW_STATUS_PROFILE,
            "cpu_mhz": 240,
            "psram_mhz": 40,
            "psram_initialized": True,
            "psram_bytes": 2_097_152,
            "radio_initialized": False,
        }, BENCH.RAW_STATUS_PROFILE)

    def test_v420_transaction_geometry_requires_exact_firmware_profile(self):
        info = {
            "type": "info",
            "profile": BENCH.V420_TRANSACTION_GEOMETRY_PROFILE,
            "cpu_mhz": 240,
            "psram_mhz": 40,
            "psram_initialized": True,
            "psram_bytes": 2_097_152,
            "radio_initialized": False,
        }
        BENCH.validate_info(info, BENCH.V420_TRANSACTION_GEOMETRY_PROFILE)
        info["profile"] = BENCH.V420_PROFILE
        with self.assertRaisesRegex(ValueError, "firmware, PSRAM, CPU, or radio state"):
            BENCH.validate_info(info, BENCH.V420_TRANSACTION_GEOMETRY_PROFILE)

    def test_instrumented_profile_must_match_mode_and_driver_variant(self):
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.DIAGNOSTIC_PROFILE, "frame-backlog2", driver_instrumentation=True,
            raw_status_instrumentation=False, freeze_frame_instrumentation=False),
            BENCH.DIAGNOSTIC_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.RAW_STATUS_PROFILE, "frame-backlog2", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=False),
            BENCH.RAW_STATUS_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_PROFILE, "frame-backlog2", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True),
            BENCH.FREEZE_FRAME_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.ALIGNED_PSRAM_PROFILE, "aligned-psram", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True),
            BENCH.ALIGNED_PSRAM_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_PROFILE, "frame-backlog2", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True), BENCH.FREEZE_FRAME_RX_NULL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_PROFILE, "aligned-psram", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True), BENCH.FREEZE_FRAME_RX_NULL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE, "frame-backlog2",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE, "aligned-psram",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE, "frame-backlog2",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE, "aligned-psram",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_BACKLOG_CONTROL_PROFILE, "frame-backlog1",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_backlog_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_BACKLOG_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL_PROFILE,
            "aligned-destination-1052", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_aligned_destination_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASE28_GUARD_CONTROL_PROFILE,
            "phase28-destination-1052", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phase28_destination_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASE28_GUARD_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL_PROFILE,
            "phasecycle-gap32-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL_PROFILE,
            "phasecycle-gap32-rotate1-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL_PROFILE,
            "phasecycle-gap32-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL_PROFILE,
            "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL_PROFILE,
            "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL_PROFILE,
            "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL_PROFILE,
            "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL_PROFILE,
            "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL_PROFILE,
            "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL_PROFILE)
        self.assertEqual(BENCH.validate_build_profile(
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL_PROFILE,
            "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True,
            rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation=True),
            BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL_PROFILE)
        with self.assertRaisesRegex(ValueError, "requires source-one rotate-eight mode"):
            BENCH.validate_build_profile(
                BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL_PROFILE,
                "phasecycle-gap32-rotate8-1084", driver_instrumentation=True,
                raw_status_instrumentation=True, freeze_frame_instrumentation=True,
                rx_null_termination_instrumentation=True,
                rx_null_live_status_instrumentation=True,
                rx_null_extmem_status_instrumentation=True,
                rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation=True)
        with self.assertRaisesRegex(ValueError, "matched backlog-control"):
            BENCH.validate_build_profile(
                BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE, "frame-backlog1",
                driver_instrumentation=True, raw_status_instrumentation=True,
                freeze_frame_instrumentation=True, rx_null_termination_instrumentation=True,
                rx_null_live_status_instrumentation=True,
                rx_null_extmem_status_instrumentation=True)
        with self.assertRaisesRegex(ValueError, "requires freeze-frame"):
            BENCH.validate_build_profile(
                BENCH.PROFILE, "aligned-psram", driver_instrumentation=False,
                raw_status_instrumentation=False, freeze_frame_instrumentation=False)
        with self.assertRaisesRegex(ValueError, "matching instrumented firmware profile"):
            BENCH.validate_build_profile(
                BENCH.FREEZE_FRAME_PROFILE, "aligned-psram", driver_instrumentation=True,
                raw_status_instrumentation=True, freeze_frame_instrumentation=True)
        with self.assertRaisesRegex(ValueError, "RX null-termination build receipt"):
            BENCH.validate_build_profile(
                BENCH.FREEZE_FRAME_PROFILE, "frame-backlog2", driver_instrumentation=True,
                raw_status_instrumentation=True, freeze_frame_instrumentation=True,
                rx_null_termination_instrumentation=True)


    def test_v4160_shift87_profile_matches_boundary_dual_reset_order(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL_PROFILE
        options = {
            "driver_instrumentation": True,
            "raw_status_instrumentation": True,
            "freeze_frame_instrumentation": True,
            "rx_null_termination_instrumentation": True,
            "rx_null_live_status_instrumentation": True,
            "rx_null_extmem_status_instrumentation": True,
            "boundary_selective_reset_control_instrumentation": True,
            "boundary_state_snapshot_control_instrumentation": True,
            "boundary_dual_reset_order_control_instrumentation": True,
        }
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)

        setup = valid_reset_interval_setup(BENCH.BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS)
        setup.update({
            "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
            "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 175,
            "reset_mode": "BOUNDARY_DUAL_ORDER",
            "reset_sequence_order": "RX-TX",
            "reset_events_planned": 2,
            "boundary_reset_attempt": 1755,
            "boundary_reset_completed_copies": 1754,
            "boundary_internal_canary_bytes": BENCH.FRAME_BYTES,
            "boundary_internal_canary_reset_api_calls": 2,
            "global_boundary_attempts": [1755, 2854],
            "post_reset_destination_rotation": 3,
            "destination_rotation_scope": "post_canary_only",
            "post_canary_destination_base_shift_bytes": 87,
            "destination_base_shift_scope": "mapped_trial_1_only",
        })
        BENCH.validate_setup(
            setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
            selected_reset_channel="RX", boundary_selective_reset_control=True,
            boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX",
            boundary_dual_reset_extended_epoch=True, post_reset_destination_rotation=3,
            destination_rotation_scope="post_canary_only",
            post_canary_destination_base_shift_bytes=87)

    def test_v417_runtime_shift_profile_requires_fixed_allocation_slack(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL_PROFILE
        options = {
            "driver_instrumentation": True,
            "raw_status_instrumentation": True,
            "freeze_frame_instrumentation": True,
            "rx_null_termination_instrumentation": True,
            "rx_null_live_status_instrumentation": True,
            "rx_null_extmem_status_instrumentation": True,
            "boundary_selective_reset_control_instrumentation": True,
            "boundary_state_snapshot_control_instrumentation": True,
            "boundary_dual_reset_order_control_instrumentation": True,
        }
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)
        source = (ROOT / "specimens" / "s3-psram-probe" / "main" / "copy_benchmark.c").read_text(encoding="utf-8")
        # Target the v4.17 setup record; v4.20 also emits this field for its own mapping.
        rotation_field = source.index(r'printf(",\"post_reset_destination_rotation\":3,\"destination_rotation_scope\":\"post_canary_only')
        rotation_condition_start = source.rfind("#if defined", 0, rotation_field)
        rotation_condition = source[rotation_condition_start:rotation_field]
        self.assertIn(
            "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_"
            "BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL",
            rotation_condition)
        operation_rotation = source.index("const unsigned operation_rotation")
        operation_condition_start = source.index("#if defined", operation_rotation)
        operation_condition_end = source.index(
            "#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_"
            "BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL)",
            operation_condition_start)
        self.assertIn(
            "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_"
            "BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL",
            source[operation_condition_start:operation_condition_end])
        reset_interval_helper = source.index("static bool trial_frame_dma_reset_interval")
        runtime_shift_branch = source.index(
            "const size_t mapped_destination_base_shift_bytes = state->post_canary_destination_base_shift_bytes",
            reset_interval_helper)
        runtime_inner_if = source.rfind("#if defined", reset_interval_helper, runtime_shift_branch)
        pointer_guard_if = source.rfind("#if defined", reset_interval_helper, runtime_inner_if)
        pointer_guard = source[pointer_guard_if:runtime_inner_if]
        self.assertIn(
            "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_"
            "BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL",
            pointer_guard)
        for static_shift in (52, 84, 85, 86, 87):
            self.assertIn(
                "POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT{}_CONTROL".format(static_shift),
                pointer_guard)

        for shift in (84, 85, 86, 87):
            with self.subTest(shift=shift):
                setup = valid_reset_interval_setup(BENCH.BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS)
                setup.update({
                    "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
                    "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 175,
                    "reset_mode": "BOUNDARY_DUAL_ORDER",
                    "reset_sequence_order": "RX-TX",
                    "reset_events_planned": 2,
                    "boundary_reset_attempt": 1755,
                    "boundary_reset_completed_copies": 1754,
                    "boundary_internal_canary_bytes": BENCH.FRAME_BYTES,
                    "boundary_internal_canary_reset_api_calls": 2,
                    "global_boundary_attempts": [1755, 2854],
                    "post_reset_destination_rotation": 3,
                    "destination_rotation_scope": "post_canary_only",
                    "post_canary_destination_base_shift_bytes": shift,
                    "destination_base_shift_scope": "mapped_trial_1_only",
                    "destination_allocation_shift_slack_bytes": 87,
                    "destination_base_shift_selection": "runtime_operator_command",
                })
                BENCH.validate_setup(
                    setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                    selected_reset_channel="RX", boundary_selective_reset_control=True,
                    boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX",
                    boundary_dual_reset_extended_epoch=True, post_reset_destination_rotation=3,
                    destination_rotation_scope="post_canary_only",
                    post_canary_destination_base_shift_bytes=shift,
                    runtime_destination_base_shift_control=True)

        setup["destination_allocation_shift_slack_bytes"] = 86
        with self.assertRaisesRegex(ValueError, "fixed \\+87-byte allocation slack"):
            BENCH.validate_setup(
                setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                selected_reset_channel="RX", boundary_selective_reset_control=True,
                boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX",
                boundary_dual_reset_extended_epoch=True, post_reset_destination_rotation=3,
                destination_rotation_scope="post_canary_only",
                post_canary_destination_base_shift_bytes=87,
                runtime_destination_base_shift_control=True)

    def test_v418_equal_phase_runtime_offsets_require_reported_base_and_117_byte_reserve(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL_PROFILE
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True, rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            boundary_selective_reset_control_instrumentation=True,
            boundary_state_snapshot_control_instrumentation=True,
            boundary_dual_reset_order_control_instrumentation=True), profile)
        for shift in (84, 85, 116, 117):
            with self.subTest(shift=shift):
                setup = valid_reset_interval_setup(BENCH.BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS)
                setup.update({
                    "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
                    "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 205,
                    "reset_mode": "BOUNDARY_DUAL_ORDER",
                    "reset_sequence_order": "RX-TX",
                    "reset_events_planned": 2,
                    "boundary_reset_attempt": 1755,
                    "boundary_reset_completed_copies": 1754,
                    "boundary_internal_canary_bytes": BENCH.FRAME_BYTES,
                    "boundary_internal_canary_reset_api_calls": 2,
                    "global_boundary_attempts": [1755, 2854],
                    "post_reset_destination_rotation": 3,
                    "destination_rotation_scope": "post_canary_only",
                    "post_canary_destination_base_shift_bytes": shift,
                    "destination_base_shift_scope": "mapped_trial_1_only",
                    "destination_allocation_shift_slack_bytes": 117,
                    "destination_base_shift_selection": "runtime_operator_command",
                    "mapped_trial_1_destination_base_address": "0x3c000100",
                })
                BENCH.validate_setup(
                    setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                    selected_reset_channel="RX", boundary_selective_reset_control=True,
                    boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX",
                    boundary_dual_reset_extended_epoch=True, post_reset_destination_rotation=3,
                    destination_rotation_scope="post_canary_only",
                    post_canary_destination_base_shift_bytes=shift,
                    runtime_destination_base_shift_control=True,
                    runtime_destination_base_shift_slack_bytes=117,
                    runtime_destination_base_address_required=True)
        with self.assertRaisesRegex(ValueError, r"v4\.18/v4\.19 setup must report"):
            BENCH.validate_setup(
                {**setup, "mapped_trial_1_destination_base_address": None},
                "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                selected_reset_channel="RX", boundary_selective_reset_control=True,
                boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX",
                boundary_dual_reset_extended_epoch=True, post_reset_destination_rotation=3,
                destination_rotation_scope="post_canary_only",
                post_canary_destination_base_shift_bytes=117,
                runtime_destination_base_shift_control=True,
                runtime_destination_base_shift_slack_bytes=117,
                runtime_destination_base_address_required=True)

    def test_v419_runtime_phase_sweep_accepts_all_34_offsets_with_fixed_reserve(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL_PROFILE
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True, rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            boundary_selective_reset_control_instrumentation=True,
            boundary_state_snapshot_control_instrumentation=True,
            boundary_dual_reset_order_control_instrumentation=True), profile)
        observed_phases = set()
        for shift in range(84, 118):
            with self.subTest(shift=shift):
                setup = valid_reset_interval_setup(BENCH.BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS)
                effective_base = 0x3C000100 + shift
                setup.update({
                    "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
                    "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 205,
                    "reset_mode": "BOUNDARY_DUAL_ORDER",
                    "reset_sequence_order": "RX-TX",
                    "reset_events_planned": 2,
                    "boundary_reset_attempt": 1755,
                    "boundary_reset_completed_copies": 1754,
                    "boundary_internal_canary_bytes": BENCH.FRAME_BYTES,
                    "boundary_internal_canary_reset_api_calls": 2,
                    "global_boundary_attempts": [1755, 2854],
                    "post_reset_destination_rotation": 3,
                    "destination_rotation_scope": "post_canary_only",
                    "post_canary_destination_base_shift_bytes": shift,
                    "destination_base_shift_scope": "mapped_trial_1_only",
                    "destination_allocation_shift_slack_bytes": 117,
                    "destination_base_shift_selection": "runtime_operator_command",
                    "mapped_trial_1_destination_base_address": f"0x{effective_base:x}",
                })
                observed_phases.add((effective_base + 706768) % 32)
                BENCH.validate_setup(
                    setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                    selected_reset_channel="RX", boundary_selective_reset_control=True,
                    boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX",
                    boundary_dual_reset_extended_epoch=True, post_reset_destination_rotation=3,
                    destination_rotation_scope="post_canary_only",
                    post_canary_destination_base_shift_bytes=shift,
                    runtime_destination_base_shift_control=True,
                    runtime_destination_base_shift_slack_bytes=117,
                    runtime_destination_base_address_required=True)
        self.assertEqual(observed_phases, set(range(32)))
        with self.assertRaisesRegex(ValueError, "registered profile"):
            BENCH.validate_setup(
                {**setup, "post_canary_destination_base_shift_bytes": 118},
                "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                selected_reset_channel="RX", boundary_selective_reset_control=True,
                boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX",
                boundary_dual_reset_extended_epoch=True, post_reset_destination_rotation=3,
                destination_rotation_scope="post_canary_only",
                post_canary_destination_base_shift_bytes=118,
                runtime_destination_base_shift_control=True,
                runtime_destination_base_shift_slack_bytes=117,
                runtime_destination_base_address_required=True)

    def test_channelrecreate_groupkeeper_profile_and_lifecycle_validation(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL_PROFILE
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True,
            rx_null_termination_instrumentation=True, rx_null_live_status_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation=True), profile)
        with self.assertRaisesRegex(ValueError, "requires source-one rotate-eight mode"):
            BENCH.validate_build_profile(
                profile, "phasecycle-gap32-rotate8-1084", driver_instrumentation=True,
                raw_status_instrumentation=True, freeze_frame_instrumentation=True,
                rx_null_termination_instrumentation=True, rx_null_live_status_instrumentation=True,
                rx_null_extmem_status_instrumentation=True,
                rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation=True)

        groupkeeper_setup = {
            "type": "setup",
            "mode": "frame_phasecycle_gap_source1_rotate8_destination",
            "trials": BENCH.PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS,
            "bytes": BENCH.EXPECTED_BYTES,
            "operations": BENCH.FULL_FRAME_COUNT + 1,
            "destination_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES,
            "destination_stride_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE,
            "destination_origin_mod32": 24,
            "destination_prefix_canary_bytes": 56,
            "destination_prefix_guard_bytes": 32,
            "destination_prefix_alignment_padding_bytes": 24,
            "destination_trailing_guard_bytes": 32,
            "destination_allocation_bytes": BENCH.PHASECYCLE_GAP_DESTINATION_SPAN_BYTES + 88,
            "source_period_bytes": 67_328,
            "radio_initialized": False,
            "state_bytes": 1,
            "internal_free_after_dma_install": 1,
            "psram_largest_after_alloc": 1,
            "frame_dma_install_us": 1,
            "batch_dma_install_us": 0,
            "frame_dma_backlog": 4,
        }
        BENCH.validate_setup(groupkeeper_setup, "phasecycle-gap32-source1-rotate8-1084",
                             destination_origin_mod32=24,
                             channelrecreate_backlog4_control=True)

        def record(after_trial, *, keeper_pair=8, group_init=4, alloc_result=None):
            total = 1099 * (after_trial + 1)
            old_pair = 8 + after_trial
            new_pair = old_pair + 1
            event = {
                "type": "channel_recreate", "result": "PASS", "after_trial": after_trial,
                "api_result": 0, "radio_initialized": False, "fsm_state_before": 1,
                "channel_generation": after_trial + 1,
                "rx_disconnect_result": 0, "tx_disconnect_result": 0,
                "rx_delete_result": 0, "tx_delete_result": 0,
                "rx_create_result": 0, "tx_create_result": 0,
                "rx_connect_result": 0, "tx_connect_result": 0,
                "rx_strategy_result": 0, "tx_strategy_result": 0,
                "rx_transfer_result": 0, "tx_transfer_result": 0,
                "rx_callback_result": 0, "tx_callback_result": 0,
                "old_rx_group_id": 3, "old_tx_group_id": 3,
                "old_rx_pair_id": old_pair, "old_tx_pair_id": old_pair,
                "new_rx_group_id": 3, "new_tx_group_id": 3,
                "new_rx_pair_id": new_pair, "new_tx_pair_id": new_pair,
                "old_m2m_trigger_instance_id": 7, "new_m2m_trigger_instance_id": 8,
                "old_m2m_trigger_bus_id": -1, "new_m2m_trigger_bus_id": -1,
                "handle_rx_start_attempts_before": total,
                "handle_tx_start_attempts_before": total,
                "handle_rx_eof_before": total, "handle_tx_eof_before": total,
                "application_callbacks_before": total,
                "keeper_alloc_result": (0 if after_trial == 0 else -2_147_483_648)
                                      if alloc_result is None else alloc_result,
                "keeper_query_result": 0, "keeper_group_id": 3, "keeper_pair_id": keeper_pair,
                "group_ref_count_before": 1, "group_ref_count_after": 1,
                "group_init_count_before": group_init, "group_init_count_after": group_init,
                "group_deinit_count_before": 2, "group_deinit_count_after": 2,
            }
            return event

        first = record(0)
        BENCH.validate_channel_recreate_record(first, expected_after_trial=0)
        state = BENCH.validate_channel_recreate_groupkeeper_record(
            first, expected_after_trial=0, previous=None)
        second = record(1)
        BENCH.validate_channel_recreate_record(second, expected_after_trial=1)
        state = BENCH.validate_channel_recreate_groupkeeper_record(
            second, expected_after_trial=1, previous=state)
        third = record(2)
        BENCH.validate_channel_recreate_record(third, expected_after_trial=2)
        state = BENCH.validate_channel_recreate_groupkeeper_record(
            third, expected_after_trial=2, previous=state)
        self.assertEqual(state["keeper_group_id"], 3)
        self.assertEqual(state["keeper_pair_id"], 8)
        BENCH.validate_channel_recreate_event_order(
            ["trial:0", "channel_recreate", "trial:1", "channel_recreate",
             "trial:2", "channel_recreate", "trial:3"], trial_count=4)
        with self.assertRaisesRegex(ValueError, "only between"):
            BENCH.validate_channel_recreate_event_order(
                ["trial:0", "channel_recreate", "trial:1", "channel_recreate",
                 "trial:2", "channel_recreate", "trial:3", "channel_recreate"], trial_count=4)
        with self.assertRaisesRegex(ValueError, "distinct pair"):
            BENCH.validate_channel_recreate_groupkeeper_record(
                record(0, keeper_pair=9), expected_after_trial=0, previous=None)
        with self.assertRaisesRegex(ValueError, "init/deinit lifecycle"):
            BENCH.validate_channel_recreate_groupkeeper_record(
                {**record(0), "group_init_count_after": 5}, expected_after_trial=0, previous=None)
        with self.assertRaisesRegex(ValueError, "distinct pair"):
            BENCH.validate_channel_recreate_groupkeeper_record(
                {**record(0), "group_deinit_count_before": 0xFFFFFFFF},
                expected_after_trial=0, previous=None)
        with self.assertRaisesRegex(ValueError, "distinct pair"):
            BENCH.validate_channel_recreate_groupkeeper_record(
                {**record(0), "old_rx_group_id": 4}, expected_after_trial=0, previous=None)
        with self.assertRaisesRegex(ValueError, "allocated once"):
            BENCH.validate_channel_recreate_groupkeeper_record(
                record(1, alloc_result=0), expected_after_trial=1, previous=None)

    def test_aligned_reference_uses_distinct_full_index_patterns(self):
        ring = BENCH.expected_aligned_psram_ring()
        blocks = [ring[i * BENCH.ALIGNED_PSRAM_COPY_BYTES:(i + 1) * BENCH.ALIGNED_PSRAM_COPY_BYTES]
                  for i in range(BENCH.ALIGNED_PSRAM_RING_SLOTS)]
        self.assertEqual(BENCH.aligned_sample_byte(0), 0x00)
        self.assertEqual([BENCH.aligned_sample_byte(i) for i in range(8)],
                         [0x00, 0xC0, 0x81, 0xDD, 0xD1, 0x3E, 0xBB, 0xE6])
        self.assertEqual(len(set(blocks)), BENCH.ALIGNED_PSRAM_RING_SLOTS)
        self.assertEqual(BENCH.expected_aligned_psram_crc32_hex(), "1193C5A9")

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
            "backlog": 1,
            "internal_free": 295_900, "internal_largest": 245_760,
            "radio_initialized": False,
        })
        with self.assertRaisesRegex(ValueError, "fresh no-burst DMA handle"):
            BENCH.validate_reinstall_record(None)

    def test_reinstall_event_must_separate_the_two_copy_trials(self):
        BENCH.validate_reinstall_event_order(["trial:0", "reinstall", "trial:1"])
        with self.assertRaisesRegex(ValueError, "reinstalled between"):
            BENCH.validate_reinstall_event_order(["trial:0", "trial:1", "reinstall"])

    def test_backlog2_reinstall_control_accepts_four_trials_with_new_handle_counters(self):
        records = valid_trials("phasecycle-gap32-source1-rotate8-1084")
        for record in records:
            record["application_callbacks"] = 1099 * max(1, record["trial"])
        summary = BENCH.validate_trials(
            records, "phasecycle-gap32-source1-rotate8-1084", handle_reinstall_control=True)
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        BENCH.validate_reinstall_record({
            "type": "reinstall", "result": "PASS", "install_us": 620, "backlog": 2,
            "internal_free": 294_000, "internal_largest": 241_000,
            "radio_initialized": False,
        }, expected_backlog=2)
        BENCH.validate_reinstall_event_order(
            ["trial:0", "reinstall", "trial:1", "trial:2", "trial:3"], trial_count=4)
        records[1]["application_callbacks"] = 2198
        with self.assertRaisesRegex(ValueError, "callback accounting"):
            BENCH.validate_trials(
                records, "phasecycle-gap32-source1-rotate8-1084", handle_reinstall_control=True)

    def test_reinstall_each_control_requires_fresh_handle_counters_for_every_trial(self):
        records = valid_trials("phasecycle-gap32-source1-rotate8-1084")
        for record in records:
            record["application_callbacks"] = 1099
        summary = BENCH.validate_trials(
            records, "phasecycle-gap32-source1-rotate8-1084", reinstall_each_trial_control=True)
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        BENCH.validate_reinstall_event_order(
            ["trial:0", "reinstall", "trial:1", "reinstall", "trial:2", "reinstall", "trial:3"],
            trial_count=4, reinstall_each_trial=True)
        with self.assertRaisesRegex(ValueError, "reinstalled between"):
            BENCH.validate_reinstall_event_order(
                ["trial:0", "reinstall", "trial:1", "trial:2", "reinstall", "trial:3"],
                trial_count=4, reinstall_each_trial=True)
        records[2]["application_callbacks"] = 2198
        with self.assertRaisesRegex(ValueError, "callback accounting"):
            BENCH.validate_trials(
                records, "phasecycle-gap32-source1-rotate8-1084", reinstall_each_trial_control=True)

    def test_backlog4_reinstall_control_crosses_per_object_reuse_estimate(self):
        records = valid_trials("phasecycle-gap32-source1-rotate8-1084", reinstall_backlog4=True)
        for record in records:
            record["application_callbacks"] = 1099 * max(1, record["trial"])
        summary = BENCH.validate_trials(
            records, "phasecycle-gap32-source1-rotate8-1084",
            handle_reinstall_control=True, reinstall_backlog4_control=True)
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 5)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        BENCH.validate_heap_samples(valid_heap_samples(5), expected_trials=5)
        BENCH.validate_reinstall_record({
            "type": "reinstall", "result": "PASS", "install_us": 640, "backlog": 4,
            "internal_free": 281_000, "internal_largest": 229_000,
            "radio_initialized": False,
        }, expected_backlog=4)
        BENCH.validate_reinstall_event_order(
            ["trial:0", "reinstall", "trial:1", "trial:2", "trial:3", "trial:4"],
            trial_count=5)
        records[-1]["application_callbacks"] = 3297
        with self.assertRaisesRegex(ValueError, "callback accounting"):
            BENCH.validate_trials(
                records, "phasecycle-gap32-source1-rotate8-1084",
                handle_reinstall_control=True, reinstall_backlog4_control=True)

    def test_backlog4_channel_reset_control_preserves_handle_trial_accounting(self):
        records = valid_trials("phasecycle-gap32-source1-rotate8-1084", channelreset_backlog4=True)
        summary = BENCH.validate_trials(
            records, "phasecycle-gap32-source1-rotate8-1084", channelreset_backlog4_control=True)
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 5)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        BENCH.validate_heap_samples(valid_heap_samples(5), expected_trials=5)
        BENCH.validate_channel_reset_event_order(
            ["trial:0", "channel_reset", "trial:1", "trial:2", "trial:3", "trial:4"],
            trial_count=5)
        with self.assertRaisesRegex(ValueError, "reset once"):
            BENCH.validate_channel_reset_event_order(
                ["trial:0", "trial:1", "channel_reset", "trial:2", "trial:3", "trial:4"],
                trial_count=5)

        reset = {
            "type": "channel_reset", "result": "PASS", "after_trial": 0,
            "rx_reset_result": 0, "tx_reset_result": 0,
            "handle_rx_start_attempts_before": 1099,
            "handle_tx_start_attempts_before": 1099,
            "handle_rx_eof_before": 1099, "handle_tx_eof_before": 1099,
            "application_callbacks_before": 1099, "fsm_state_before": 1,
            "radio_initialized": False,
        }
        reset.update({
            "fsm_state_after": 1,
            "rx_pending_raw_before": 0, "rx_pending_masked_before": 0,
            "tx_pending_raw_before": 0, "tx_pending_masked_before": 0,
            "rx_pending_raw_after": 0, "rx_pending_masked_after": 0,
            "tx_pending_raw_after": 0, "tx_pending_masked_after": 0,
        })
        BENCH.validate_channel_reset_record(reset, expected_after_trial=0)
        with self.assertRaisesRegex(ValueError, "unsafe"):
            BENCH.validate_channel_reset_record({**reset, "radio_initialized": True}, expected_after_trial=0)
        with self.assertRaisesRegex(ValueError, "unsafe"):
            BENCH.validate_channel_reset_record({**reset, "handle_tx_eof_before": 1098}, expected_after_trial=0)

    def test_device_done_record_is_distinct_from_intertrial_reset(self):
        done = {"type": "done", "mode": "frame_phasecycle_gap_source1_rotate8_destination",
                "trials": 4, "radio_initialized": False}
        self.assertEqual(BENCH.validate_done_record(
            done, expected_mode="frame_phasecycle_gap_source1_rotate8_destination",
            expected_trials=4, observed_trials=4), "PASS")
        self.assertEqual(BENCH.validate_done_record(
            {**done, "result": "FAIL"},
            expected_mode="frame_phasecycle_gap_source1_rotate8_destination",
            expected_trials=4, observed_trials=4), "FAIL")
        for invalid in ({**done, "trials": 3}, {**done, "mode": "wrong"},
                        {**done, "radio_initialized": True}):
            with self.assertRaisesRegex(ValueError, "complete, verified"):
                BENCH.validate_done_record(
                    invalid, expected_mode="frame_phasecycle_gap_source1_rotate8_destination",
                    expected_trials=4, observed_trials=4)
        with self.assertRaisesRegex(ValueError, "complete, verified"):
            BENCH.validate_done_record(
                done, expected_mode="frame_phasecycle_gap_source1_rotate8_destination",
                expected_trials=4, observed_trials=1)

    def test_backlog4_channel_reset_each_epoch_control(self):
        records = valid_trials("phasecycle-gap32-source1-rotate8-1084", channelreset_each_backlog4=True)
        summary = BENCH.validate_trials(
            records, "phasecycle-gap32-source1-rotate8-1084", channelreset_each_backlog4_control=True)
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        BENCH.validate_heap_samples(valid_heap_samples(4), expected_trials=4)
        order = ["trial:0", "channel_reset", "trial:1", "channel_reset",
                 "trial:2", "channel_reset", "trial:3"]
        BENCH.validate_channel_reset_each_event_order(order, trial_count=4)
        with self.assertRaisesRegex(ValueError, "after each completed epoch"):
            BENCH.validate_channel_reset_each_event_order(
                ["trial:0", "trial:1", "channel_reset", "trial:2", "channel_reset", "trial:3"],
                trial_count=4)

        for trial_index in range(3):
            total = 1099 * (trial_index + 1)
            reset = {
                "type": "channel_reset", "result": "PASS", "after_trial": trial_index,
                "rx_reset_result": 0, "tx_reset_result": 0,
                "handle_rx_start_attempts_before": total,
                "handle_tx_start_attempts_before": total,
                "handle_rx_eof_before": total, "handle_tx_eof_before": total,
                "application_callbacks_before": total,
                "fsm_state_before": 1, "fsm_state_after": 1,
                "radio_initialized": False,
                "rx_pending_raw_before": 0, "rx_pending_masked_before": 0,
                "tx_pending_raw_before": 0, "tx_pending_masked_before": 0,
                "rx_pending_raw_after": 0, "rx_pending_masked_after": 0,
                "tx_pending_raw_after": 0, "tx_pending_masked_after": 0,
            }
            BENCH.validate_channel_reset_record(reset, expected_after_trial=trial_index)
            with self.assertRaisesRegex(ValueError, "unsafe"):
                BENCH.validate_channel_reset_record(
                    {**reset, "fsm_state_after": 2}, expected_after_trial=trial_index)
            with self.assertRaisesRegex(ValueError, "unsafe"):
                BENCH.validate_channel_reset_record(
                    {**reset, "rx_pending_masked_after": None}, expected_after_trial=trial_index)

    def test_reset_interval_metrics_and_setup_accept_only_1754_or_1755(self):
        self.assertEqual(BENCH.phasecycle_gap_interval_metrics(1754), {
            "operations": 1754, "bytes": 1_845_064,
            "mapping_cycle_operations": 1099, "full_mapping_cycles": 1,
            "partial_cycle_operations": 655, "unique_payload_bytes": 1_156_004,
        })
        self.assertEqual(BENCH.phasecycle_gap_interval_metrics(1755), {
            "operations": 1755, "bytes": 1_846_116,
            "mapping_cycle_operations": 1099, "full_mapping_cycles": 1,
            "partial_cycle_operations": 656, "unique_payload_bytes": 1_156_004,
        })
        for interval in BENCH.RESET_INTERVAL_CHOICES:
            BENCH.validate_setup(
                valid_reset_interval_setup(interval), "phasecycle-gap32-source1-rotate8-1084",
                destination_origin_mod32=24,
                channelreset_interval_backlog4_control=True,
                reset_interval=interval)
        with self.assertRaisesRegex(ValueError, "1754 or 1755"):
            BENCH.phasecycle_gap_interval_metrics(1753)
        with self.assertRaisesRegex(ValueError, "reset-interval setup does not match"):
            BENCH.validate_setup(
                {**valid_reset_interval_setup(1754), "partial_cycle_operations": 654},
                "phasecycle-gap32-source1-rotate8-1084",
                destination_origin_mod32=24,
                channelreset_interval_backlog4_control=True,
                reset_interval=1754)

    def test_reset_interval_profile_build_identity_is_pinned(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL_PROFILE
        manifest_path = (ROOT / "specimens" / "s3-psram-probe" / "patches" /
                         BENCH.CHANNELRESET_INTERVAL_GDMA_MANIFEST_NAME)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["variant"], BENCH.CHANNELRESET_INTERVAL_GDMA_MANIFEST_VARIANT)
        self.assertIn("3.5.0", manifest["profile"])
        patch_path = ROOT / "specimens" / "s3-psram-probe" / "patches" / manifest["patch_file"]
        self.assertEqual(BENCH.sha256_bytes(patch_path.read_bytes()), manifest["patch_sha256"])
        self.assertIn("next_start_attempt == 1757 || next_start_attempt == 2854",
                      patch_path.read_text(encoding="utf-8"))
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084",
            driver_instrumentation=True,
            raw_status_instrumentation=True,
            freeze_frame_instrumentation=True,
            rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation=True),
            profile)
        with self.assertRaisesRegex(ValueError, "unexpected profile"):
            BENCH.validate_build_profile(
                "wrong-profile", "phasecycle-gap32-source1-rotate8-1084",
                driver_instrumentation=True,
                raw_status_instrumentation=True,
                freeze_frame_instrumentation=True,
                rx_null_extmem_status_instrumentation=True,
                rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation=True)

    def test_v36_selective_profile_setup_and_build_identity_are_exact(self):
        self.assertEqual(BENCH.resolve_reset_interval(
            None, interval_reset_profile=False, selective_reset_profile=True), 1755)
        self.assertEqual(BENCH.resolve_reset_interval(
            1754, interval_reset_profile=True, selective_reset_profile=False), 1754)
        with self.assertRaisesRegex(ValueError, "cannot be combined"):
            BENCH.resolve_reset_interval(
                1755, interval_reset_profile=False, selective_reset_profile=True)
        with self.assertRaisesRegex(ValueError, "requires the reset-interval"):
            BENCH.resolve_reset_interval(
                1754, interval_reset_profile=False, selective_reset_profile=False)

        setup = valid_reset_interval_setup(BENCH.SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS)
        setup.update({
            "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
            "selective_epoch_operations": BENCH.SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS,
            "selective_reset_channel": "RX",
            "reset_events_planned": 1,
            "unreset_channel_boundary_attempt": 1755,
            "selected_channel_boundary_attempt": 2854,
        })
        with self.assertRaisesRegex(ValueError, "setup does not match"):
            BENCH.validate_setup(
                setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=0,
                channelreset_selective_backlog4_control=True, selected_reset_channel="RX")
        BENCH.validate_setup(
            setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
            channelreset_selective_backlog4_control=True, selected_reset_channel="RX")
        with self.assertRaisesRegex(ValueError, "selected channel RX or TX"):
            BENCH.validate_setup(
                setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                channelreset_selective_backlog4_control=True)
        runner_source = (ROOT / "specimens" / "s3-psram-probe" /
                         "run_copy_benchmark.py").read_text(encoding="utf-8")
        origin24_dispatch = runner_source.split("destination_origin_mod32=24 if (", 1)[1].split(") else", 1)[0]
        self.assertIn(
            "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation",
            origin24_dispatch)

        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL_PROFILE
        manifest_path = (ROOT / "specimens" / "s3-psram-probe" / "patches" /
                         BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_NAME)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        patch_path = ROOT / "specimens" / "s3-psram-probe" / "patches" / manifest["patch_file"]
        self.assertEqual(manifest["variant"], BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT)
        self.assertEqual(BENCH.sha256_bytes(patch_path.read_bytes()), manifest["patch_sha256"])
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation=True),
            profile)
        with self.assertRaisesRegex(ValueError, "unexpected profile"):
            BENCH.validate_build_profile(
                "wrong-profile", "phasecycle-gap32-source1-rotate8-1084",
                driver_instrumentation=True, raw_status_instrumentation=True,
                freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
                rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation=True)

    def test_v36_selective_reset_reports_chosen_and_unattempted_channels(self):
        for channel in ("RX", "TX"):
            record = selective_reset_record(channel)
            BENCH.validate_selective_channel_reset_record(record, selected_channel=channel)
            peer = "tx_reset_result" if channel == "RX" else "rx_reset_result"
            record[peer] = 0
            with self.assertRaisesRegex(ValueError, "exactly the selected channel reset"):
                BENCH.validate_selective_channel_reset_record(record, selected_channel=channel)

    def test_v36_completed_selective_epoch_crosses_both_boundaries_without_causal_claim(self):
        mode = "phasecycle-gap32-source1-rotate8-1084"
        records = [reset_interval_trial_record(0, 1755), reset_interval_trial_record(1, 1755)]
        summary = BENCH.validate_trials(
            records, mode, driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, channelreset_selective_backlog4_control=True)
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 2)
        self.assertEqual(summary["gdma_diagnostics"]["status"], "PASS")
        heap = []
        for trial, final in enumerate((1099, 1755)):
            operations = [0, *range(128, final, 128), final]
            heap.append({"type": "heap_samples", "trial": trial,
                         "heap_samples": [[trial, op, 280_000, 240_000] for op in operations]})
        BENCH.validate_heap_samples(heap, expected_trials=2, final_operations=[1099, 1755])
        order = ["trial:0", "channel_reset", "boundary_snapshot:1755",
                 "boundary_snapshot:2854", "trial:1"]
        BENCH.validate_selective_reset_event_order(
            order, selected_channel="RX", boundary_attempts=[1755, 2854])
        with self.assertRaisesRegex(ValueError, "preregistered baseline/reset/boundary"):
            BENCH.validate_selective_reset_event_order(
                ["trial:0", "channel_reset", "trial:1"],
                selected_channel="RX", boundary_attempts=[1755, 2854])

    def test_v36_only_exact_channel_age_timeout_signatures_are_inconclusive(self):
        baseline = reset_interval_trial_record(0, 1755)
        reset = selective_reset_record("TX")
        for attempt in (1755, 2854):
            boundaries = [selective_boundary_snapshot(1755, "TX")]
            if attempt == 2854:
                boundaries.append(selective_boundary_snapshot(2854, "TX"))
            timeout = selective_timeout_record(attempt, "TX")
            if attempt == 2854:
                self.assertEqual(timeout["src_offset"], 15_780)
            BENCH.validate_selective_boundary_timeout(
                timeout, selected_channel="TX", current_start_attempt=attempt,
                completed_trials=[baseline], reset_records=[reset],
                boundary_snapshots=boundaries)
            order = ["trial:0", "channel_reset", "boundary_snapshot:1755"]
            if attempt == 2854:
                order.append("boundary_snapshot:2854")
            order.append(f"selective_boundary_timeout:{attempt}")
            BENCH.validate_selective_reset_event_order(
                order, selected_channel="TX",
                boundary_attempts=[1755] if attempt == 1755 else [1755, 2854],
                timed_out_attempt=attempt)
            receipt = {"dma_channel_resets": [reset]}
            BENCH.mark_selective_boundary_timeout_outcome(
                receipt, timeout, selected_channel="TX", current_start_attempt=attempt)
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["copy_integrity_result"], "INCONCLUSIVE")
            self.assertIn("shared M2M trigger", receipt["causal_attribution"])

            for field, value in (("application_callbacks", attempt - 2),
                                 ("operation_index", timeout["operation_index"] - 1),
                                 ("stage", "dma_submit")):
                with self.assertRaises(ValueError):
                    BENCH.validate_selective_boundary_timeout(
                        {**timeout, field: value}, selected_channel="TX",
                        current_start_attempt=attempt, completed_trials=[baseline],
                        reset_records=[reset], boundary_snapshots=boundaries)

    def test_v37_no_reset_setup_checkpoint_and_profile_are_exact(self):
        setup = valid_reset_interval_setup(BENCH.SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS)
        setup.update({
            "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
            "selective_epoch_operations": BENCH.SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS,
            "selective_reset_channel": "NONE",
            "reset_events_planned": 0,
            "global_boundary_attempts": [1755, 2854],
        })
        BENCH.validate_setup(
            setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
            channelreset_selective_backlog4_control=True,
            selected_reset_channel="NONE", no_reset_control=True)
        bad_setup = dict(setup, reset_events_planned=1)
        with self.assertRaisesRegex(ValueError, "setup does not match"):
            BENCH.validate_setup(
                bad_setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                channelreset_selective_backlog4_control=True,
                selected_reset_channel="NONE", no_reset_control=True)
        with self.assertRaisesRegex(ValueError, "NONE requires v3.7"):
            BENCH.validate_setup(
                setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                channelreset_selective_backlog4_control=True, selected_reset_channel="NONE")

        v37 = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL_PROFILE
        self.assertEqual(BENCH.validate_build_profile(
            v37, "phasecycle-gap32-source1-rotate8-1084",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation=True,
            no_reset_control_instrumentation=True), v37)
        self.assertIsNone(BENCH.validate_no_reset_checkpoint(no_reset_checkpoint_record()))

    def test_v37_no_reset_checkpoint_rejects_any_reset_attempt_or_nonidle_state(self):
        for field, value in (
                ("reset_api_attempted", True), ("reset_api_calls", 1),
                ("rx_reset_disposition", "ATTEMPTED"), ("rx_reset_result", 0),
                ("tx_reset_result", 0), ("handle_tx_eof_after", 1098),
                ("application_callbacks_after", 1098), ("fsm_state_after", 2),
                ("rx_abnormal_eof_after", 1), ("tx_descriptor_errors_before", 1),
                ("rx_start_failures_after", 1), ("semaphore_give_failures", 1)):
            record = no_reset_checkpoint_record()
            record[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                BENCH.validate_no_reset_checkpoint(record)

    def test_v37_no_reset_epoch_timeout_is_inconclusive_with_global_only_boundaries(self):
        baseline = reset_interval_trial_record(0, BENCH.SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS)
        checkpoint = no_reset_checkpoint_record()
        for attempt in (1755, 2854):
            boundaries = [no_reset_boundary_snapshot(1755)]
            if attempt == 2854:
                boundaries.append(no_reset_boundary_snapshot(2854))
            timeout = selective_timeout_record(attempt)
            BENCH.validate_selective_boundary_timeout(
                timeout, selected_channel="NONE", current_start_attempt=attempt,
                completed_trials=[baseline], reset_records=[], boundary_snapshots=boundaries,
                no_reset_records=[checkpoint])
            order = ["trial:0", "no_reset_checkpoint", "boundary_snapshot:1755"]
            if attempt == 2854:
                order.append("boundary_snapshot:2854")
            order.append(f"no_reset_boundary_timeout:{attempt}")
            BENCH.validate_selective_reset_event_order(
                order, selected_channel="NONE",
                boundary_attempts=[1755] if attempt == 1755 else [1755, 2854],
                timed_out_attempt=attempt)
            receipt = {"dma_channel_resets": []}
            BENCH.mark_selective_boundary_timeout_outcome(
                receipt, timeout, selected_channel="NONE", current_start_attempt=attempt)
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["experiment_outcome"], "NO_RESET_BOUNDARY_TIMEOUT")
            self.assertEqual(receipt["no_reset_disposition"], f"STALLED_AT_ATTEMPT_{attempt}")
            self.assertIsNone(receipt.get("selective_reset_disposition"))
            self.assertEqual(receipt["summary"]["channel_reset_events"], 0)

            with self.assertRaisesRegex(ValueError, "zero reset records"):
                BENCH.validate_selective_boundary_timeout(
                    timeout, selected_channel="NONE", current_start_attempt=attempt,
                    completed_trials=[baseline], reset_records=[selective_reset_record("RX")],
                    boundary_snapshots=boundaries, no_reset_records=[checkpoint])
            bad_boundary = dict(boundaries[-1], selected_reset_channel="RX")
            with self.assertRaisesRegex(ValueError, "mislabels channel selection"):
                BENCH.validate_no_reset_boundary_snapshot(
                    bad_boundary, current_start_attempt=attempt)
            with self.assertRaisesRegex(ValueError, "no-reset event order"):
                BENCH.validate_selective_reset_event_order(
                    ["trial:0", "channel_reset", "boundary_snapshot:1755"],
                    selected_channel="NONE", boundary_attempts=[1755])

    def test_v37_firmware_gates_none_and_skips_reset_api_in_that_branch(self):
        source = (ROOT / "specimens" / "s3-psram-probe" / "main" /
                  "copy_benchmark.c").read_text(encoding="utf-8")
        no_reset_macro = "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL"
        branch = source.index(f"#ifdef {no_reset_macro}\n    if (state->selective_reset_mask == 0u)")
        reset_api = source.index("esp_async_memcpy_gdma_reset_one_channel(", branch)
        self.assertLess(branch, reset_api)
        self.assertIn('"reset_api_attempted\\":false,\\"reset_api_calls\\":0', source)
        self.assertIn('"selective_reset_channel\\":\\"NONE\\",\\"reset_events_planned\\":0', source)
        self.assertIn('"reset_mode\\":\\"NONE\\"', source)
        self.assertIn("FRAMEGAP8SRC1SNONE", source)
        self.assertIn("no_reset_unsupported", source)
        runner_source = (ROOT / "specimens" / "s3-psram-probe" /
                         "run_copy_benchmark.py").read_text(encoding="utf-8")
        self.assertIn('if selected_reset_channel == "NONE"', runner_source)

    def test_v37_wrapper_admits_only_valid_no_reset_boundary_timeout(self):
        source = (ROOT / "specimens" / "s3-psram-probe" /
                  "run_copy_benchmark.ps1").read_text(encoding="utf-8")
        branch = source.index(
            "} elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and\n"
            "        $benchmarkReceipt.experiment_outcome -eq 'NO_RESET_BOUNDARY_TIMEOUT'")
        generic_failure = source.index(
            "} elseif ($benchmarkDisposition -ne 'PASS' -or $benchmarkExitCode -ne 0)", branch)
        self.assertLess(branch, generic_failure)
        for required in (
                "$benchmarkReceipt.expected_boundary_timeout -eq $true",
                "$benchmarkReceipt.no_reset_boundary_timeout_attempt -in @(1755,2854)",
                "$benchmarkReceipt.selected_reset_channel -eq 'NONE'",
                "@($benchmarkReceipt.dma_channel_resets).Count -eq 0",
                "@($benchmarkReceipt.no_reset_checkpoints).Count -eq 1",
                "$noResetControlBuild"):
            self.assertIn(required, source[branch:generic_failure])

    def test_v38_wrapper_requires_explicit_rx_or_tx_reset_channel(self):
        source = (ROOT / "specimens" / "s3-psram-probe" /
                  "run_copy_benchmark.ps1").read_text(encoding="utf-8")
        guard = source.split(
            "if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation -and",
            1)[1].split("if ($SelectiveResetChannel -eq 'NONE')", 1)[0]
        self.assertIn("$PSBoundParameters.ContainsKey('SelectiveResetChannel')", guard)
        self.assertIn("$SelectiveResetChannel -notin @('RX','TX')", guard)
        self.assertIn("requires an explicit RX or TX arm", guard)

    def test_v37_version_and_info_identity_precede_shared_v36_macro(self):
        source = (ROOT / "specimens" / "s3-psram-probe" / "main" /
                  "copy_benchmark.c").read_text(encoding="utf-8")
        no_reset_macro = "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL"
        selective_macro = "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL"
        version_section = source.split('} else if (!strncmp(line, "VERSION?", 8)) {', 1)[1].split(
            '} else if (!strncmp(line, "INFO?", 5)) {', 1)[0]
        info_section = source.split('} else if (!strncmp(line, "INFO?", 5)) {', 1)[1].split(
            '} else if (!strncmp(line, "CAPS", 4)) {', 1)[0]
        for section, v37_identity, v36_identity in (
                (version_section,
                 "3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control",
                 "3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control"),
                (info_section,
                 "s3-quad-psram-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control",
                 "s3-quad-psram-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control")):
            self.assertLess(section.index(f"#elif defined({no_reset_macro})"),
                            section.index(f"#elif defined({selective_macro})"))
            self.assertIn(v37_identity, section)
            self.assertIn(v36_identity, section)

    def test_v36_firmware_has_two_trials_exact_commands_and_no_prefix_fallthrough(self):
        source = (ROOT / "specimens" / "s3-psram-probe" / "main" /
                  "copy_benchmark.c").read_text(encoding="utf-8")
        selective_macro = "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL"
        boundary_macro = "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL"
        trial_branch = source.split("static unsigned mode_trial_count(copy_mode_t mode)", 1)[1].split(
            "static const char *mode_name", 1)[0]
        self.assertIn(f"defined({selective_macro})", trial_branch)
        self.assertIn(f"defined({boundary_macro})", trial_branch)
        self.assertIn("return 2u;", trial_branch)
        dispatch_guard = source.index('!strncmp(line, "FRAMEGAP8SRC1SRX"')
        broad_dispatch = source.index('!strncmp(line, "COPYBENCH", 9)')
        self.assertLess(dispatch_guard, broad_dispatch)
        self.assertIn('strcmp(line, "FRAMEGAP8SRC1SRX") != 0', source)
        self.assertIn('strcmp(line, "FRAMEGAP8SRC1STX") != 0', source)
        self.assertIn('origin24-selective-channelreset-backlog4-control\\",\"\n#elif defined', source)
        self.assertIn(r'\"current_start_attempt\"', source)
        self.assertNotIn(r'\"next_global_start_attempt\"', source)

    def test_reset_interval_epochs_use_fixed_source0_destination0_and_dynamic_callbacks(self):
        mode = "phasecycle-gap32-source1-rotate8-1084"
        for interval in BENCH.RESET_INTERVAL_CHOICES:
            records = [reset_interval_trial_record(trial, interval) for trial in range(4)]
            summary = BENCH.validate_trials(
                records, mode, driver_instrumentation=True,
                raw_status_instrumentation=True, freeze_frame_instrumentation=True,
                channelreset_interval_backlog4_control=True, reset_interval=interval)
            values = summary["dma_frame_phasecycle_gap_destination"]
            self.assertEqual(values["elapsed_us"]["count"], 4)
            self.assertTrue(values["all_guards_and_contents_pass"])
            self.assertEqual(values["crc32_values"], [BENCH.expected_phasecycle_gap_mapped_crc32_hex(0, 0)])
            self.assertEqual(summary["gdma_diagnostics"]["status"], "PASS")
            self.assertEqual([item["application_callbacks"] for item in records],
                             [1099, 1099 + interval, 1099 + 2 * interval, 1099 + 3 * interval])
            self.assertEqual([item["operations"] for item in records], [1099, interval, interval, interval])
            self.assertEqual([item["bytes"] for item in records],
                             [1_156_004, *([BENCH.phasecycle_gap_interval_metrics(interval)["bytes"]] * 3)])

            bad_mapping = [dict(item) for item in records]
            bad_mapping[2]["destination_mapping"] = "source_frame_i_to_slot_i_plus_8_mod_1098_at_1084_byte_stride"
            with self.assertRaisesRegex(ValueError, "mapping, integrity or workload"):
                BENCH.validate_trials(
                    bad_mapping, mode, driver_instrumentation=True,
                    raw_status_instrumentation=True, freeze_frame_instrumentation=True,
                    channelreset_interval_backlog4_control=True, reset_interval=interval)
            bad_traffic = [dict(item) for item in records]
            bad_traffic[1]["bytes"] += 1
            with self.assertRaisesRegex(ValueError, "mapping, integrity or workload"):
                BENCH.validate_trials(
                    bad_traffic, mode, driver_instrumentation=True,
                    raw_status_instrumentation=True, freeze_frame_instrumentation=True,
                    channelreset_interval_backlog4_control=True, reset_interval=interval)

    def test_reset_interval_bracket_requires_three_dynamic_cumulative_resets(self):
        for interval in BENCH.RESET_INTERVAL_CHOICES:
            cumulative = [1099, 1099 + interval, 1099 + 2 * interval]
            resets = [valid_channel_reset_record(index, total)
                      for index, total in enumerate(cumulative)]
            for index, reset in enumerate(resets):
                BENCH.validate_channel_reset_record(
                    reset, expected_after_trial=index,
                    expected_counter_total=cumulative[index])
            order = ["trial:0", "channel_reset", "trial:1", "channel_reset",
                     "trial:2", "channel_reset", "trial:3"]
            BENCH.validate_channel_reset_each_event_order(order, trial_count=4)
            with self.assertRaisesRegex(ValueError, "after each completed epoch"):
                BENCH.validate_channel_reset_each_event_order(
                    ["trial:0", "channel_reset", "trial:1", "trial:2",
                     "channel_reset", "trial:3"], trial_count=4)
            with self.assertRaisesRegex(ValueError, "unsafe GDMA channel reset"):
                BENCH.validate_channel_reset_record(
                    {**resets[1], "application_callbacks_before": cumulative[1] - 1},
                    expected_after_trial=1, expected_counter_total=cumulative[1])

    def test_1755_reset_interval_expected_boundary_timeout_is_exact_and_scoped(self):
        snapshot = valid_gdma_snapshot(2853, raw_status=True, freeze_frame=True)
        snapshot.update({
            "register_snapshot_start_attempt": 2854,
            "rx_start_attempt_count": 2854, "tx_start_attempt_count": 2854,
            "rx_descriptor_error_count": 0, "rx_eof_descriptor_error_coincident_count": 0,
            "last_rx_descriptor_error_raw_intr_status": 0,
            "last_rx_descriptor_error_masked_intr_status": 0,
            "fsm_state": 2,
        })
        partial_operations = [0, *range(128, 1754, 128)]
        timeout = {
            "type": "error", "stage": "dma_completion_timeout", "trial": 1,
            "path": "dma_frame_phasecycle_gap_destination", "operation_index": 1754,
            "destination_slot": 655, "src_offset": 15_780, "dst_offset": 710_020,
            "dst_address": "0x3D000000", "dst_phase_mod32": 28, "bytes": 1052,
            "application_callbacks": 2853, "semaphore_give_failures": 0,
            "callback_timeout_ms": 5000,
            "heap_samples": [[1, operation, 280_000, 240_000]
                             for operation in partial_operations],
            "gdma_snapshot": snapshot, "radio_initialized": False,
        }
        BENCH.validate_reset_interval_boundary_timeout(
            timeout, reset_interval=1755,
            completed_trials=[reset_interval_trial_record(0, 1755)],
            reset_records=[valid_channel_reset_record(0, 1099)])
        with self.assertRaisesRegex(ValueError, "only admissible in the 1,755-operation arm"):
            BENCH.validate_reset_interval_boundary_timeout(
                timeout, reset_interval=1754,
                completed_trials=[reset_interval_trial_record(0, 1754)],
                reset_records=[valid_channel_reset_record(0, 1099)])
        for field, value in (("operation_index", 1753), ("application_callbacks", 2852),
                             ("dst_offset", 710_019)):
            with self.assertRaisesRegex(ValueError, "preregistered reset-interval boundary"):
                BENCH.validate_reset_interval_boundary_timeout(
                    {**timeout, field: value}, reset_interval=1755,
                    completed_trials=[reset_interval_trial_record(0, 1755)],
                    reset_records=[valid_channel_reset_record(0, 1099)])
        bad_snapshot = {**snapshot, "rx_start_attempt_count": 2853}
        with self.assertRaisesRegex(ValueError, "one-submit-ahead stall"):
            BENCH.validate_reset_interval_boundary_timeout(
                {**timeout, "gdma_snapshot": bad_snapshot}, reset_interval=1755,
                completed_trials=[reset_interval_trial_record(0, 1755)],
                reset_records=[valid_channel_reset_record(0, 1099)])
        with self.assertRaisesRegex(ValueError, "one-submit-ahead stall"):
            BENCH.validate_reset_interval_boundary_timeout(
                {**timeout, "gdma_snapshot": {**snapshot, "register_snapshot_start_attempt": 1757}},
                reset_interval=1755,
                completed_trials=[reset_interval_trial_record(0, 1755)],
                reset_records=[valid_channel_reset_record(0, 1099)])

    def test_expected_boundary_receipt_exposes_wrapper_admission_fields(self):
        timeout = {"type": "error", "stage": "dma_completion_timeout", "trial": 1}
        receipt = {
            "experiment_outcome": None,
            "expected_boundary_timeout": False,
            "expected_boundary_timeout_record": None,
        }
        BENCH.mark_expected_boundary_timeout_outcome(receipt, timeout)
        self.assertEqual(receipt["experiment_outcome"], "expected_boundary_timeout")
        self.assertIs(receipt["expected_boundary_timeout"], True)
        self.assertIs(receipt["expected_boundary_timeout_record"], timeout)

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

    def test_backlog1_mode_validates_same_four_sequential_spools(self):
        records = valid_trials("frame-backlog1")
        summary = BENCH.validate_trials(records, "frame-backlog1")
        self.assertEqual(summary["dma_frame"]["elapsed_us"]["count"], BENCH.FRAME_BACKLOG1_TRIALS)
        self.assertTrue(summary["dma_frame"]["all_guards_and_contents_pass"])
        BENCH.validate_heap_samples(valid_heap_samples(BENCH.FRAME_BACKLOG1_TRIALS),
                                    BENCH.FRAME_BACKLOG1_TRIALS)

    def test_instrumented_backlog2_checks_driver_events_and_detects_error_callbacks(self):
        records = valid_trials("frame-backlog2")
        for item in records:
            item["gdma_snapshot"] = valid_gdma_snapshot(item["application_callbacks"])
        summary = BENCH.validate_trials(records, "frame-backlog2", driver_instrumentation=True)
        self.assertEqual(summary["dma_frame"]["elapsed_us"]["count"], BENCH.FRAME_BACKLOG2_TRIALS)
        self.assertEqual(summary["gdma_diagnostics"]["status"], "PASS")

        records[2]["gdma_snapshot"]["rx_descriptor_error_count"] = 1
        anomalous = BENCH.validate_trials(records, "frame-backlog2", driver_instrumentation=True)
        self.assertEqual(anomalous["gdma_diagnostics"]["status"], "ANOMALY")
        self.assertEqual(anomalous["gdma_diagnostics"]["rx_descriptor_error_counts"][2], 1)
        result = {"result": "FAIL"}
        BENCH.apply_run_disposition(result, anomalous, driver_instrumentation=True)
        self.assertEqual(result["copy_integrity_result"], "PASS")
        self.assertEqual(result["gdma_diagnostic_status"], "ANOMALY")
        self.assertEqual(result["result"], "INCONCLUSIVE")

        result = {"result": "FAIL"}
        BENCH.apply_run_disposition(result, summary, driver_instrumentation=True)
        self.assertEqual(result["result"], "PASS")

    def test_raw_status_snapshot_verifies_error_bit_cooccurrence_and_pending_views(self):
        snapshot = valid_gdma_snapshot(4, raw_status=True)
        BENCH.validate_gdma_snapshot(snapshot, raw_status=True)
        self.assertEqual(snapshot["rx_descriptor_error_count"], snapshot["rx_normal_eof_count"])
        self.assertEqual(snapshot["rx_eof_descriptor_error_coincident_count"], 4)

        snapshot["last_rx_descriptor_error_raw_intr_status"] = 2
        with self.assertRaisesRegex(ValueError, "raw descriptor-error bit"):
            BENCH.validate_gdma_snapshot(snapshot, raw_status=True)

        snapshot = valid_gdma_snapshot(4, raw_status=True)
        snapshot["rx_eof_descriptor_error_coincident_count"] = 5
        with self.assertRaisesRegex(ValueError, "co-occurrence count exceeds"):
            BENCH.validate_gdma_snapshot(snapshot, raw_status=True)

    def test_raw_status_summary_reports_per_irq_coincidence(self):
        records = valid_trials("frame-backlog2")
        for item in records:
            item["gdma_snapshot"] = valid_gdma_snapshot(item["application_callbacks"], raw_status=True)
        summary = BENCH.validate_trials(
            records, "frame-backlog2", driver_instrumentation=True, raw_status_instrumentation=True)
        diag = summary["gdma_diagnostics"]
        self.assertEqual(diag["status"], "ANOMALY")
        self.assertEqual(diag["rx_eof_descriptor_error_coincident_counts"], [1099, 2198, 3297, 4396])
        self.assertEqual(diag["rx_descriptor_error_and_suc_eof_coincide_each_time"], [True] * 4)

    def test_freeze_frame_snapshot_validates_cursors_park_and_mount_results(self):
        snapshot = valid_gdma_snapshot(4, raw_status=True, freeze_frame=True)
        BENCH.validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)
        snapshot["rx_mount_result"] = -1
        BENCH.validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)

        del snapshot["rx_prefetched_desc_addr"]
        with self.assertRaisesRegex(ValueError, "missing rx_prefetched_desc_addr"):
            BENCH.validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)

        snapshot = valid_gdma_snapshot(4, raw_status=True, freeze_frame=True)
        snapshot["tx_link_parked"] = 2
        with self.assertRaisesRegex(ValueError, "invalid tx_link_parked"):
            BENCH.validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)

    def test_v422_transaction_geometry_checks_the_cache_split(self):
        destination = 0x3C0DD17C
        stash = 0x3FC80000
        geometry = {
            "valid": True,
            "current_start_attempt": 1752,
            "source_addr": "0x3C000000",
            "destination_addr": f"0x{destination:08X}",
            "stash_addr": f"0x{stash:08X}",
            "transfer_length": 1052,
            "cache_line_size": 32,
            "tx_data_node_count": 1,
            "rx_data_node_count": 1,
            "rx_link_item_count": 4,
            "rx_head_dma_addr": f"0x{stash:08X}",
            "rx_head_recovery_addr": f"0x{destination:08X}",
            "rx_head_length": 4,
            "rx_body_dma_addr": f"0x{destination + 4:08X}",
            "rx_body_recovery_addr": f"0x{destination + 4:08X}",
            "rx_body_length": 1024,
            "rx_tail_dma_addr": f"0x{stash + 32:08X}",
            "rx_tail_recovery_addr": f"0x{destination + 1028:08X}",
            "rx_tail_length": 24,
            "rx_mount_result": 0,
            "tx_mount_result": 0,
        }
        snapshot = valid_gdma_snapshot(1752, raw_status=True, freeze_frame=True)
        snapshot["transaction_geometry"] = geometry
        BENCH.validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True,
                                     transaction_geometry=True)

        geometry["rx_head_length"] = 1
        with self.assertRaisesRegex(ValueError, "head/body/tail lengths"):
            BENCH.validate_transaction_geometry(geometry)

    def test_aligned_psram_mode_validates_ring_crc_callbacks_and_snapshot(self):
        record = trial_record(0, "dma_frame")
        expected_crc = BENCH.expected_aligned_psram_crc32_hex()
        record.update({
            "path": "dma_aligned_psram",
            "destination_mapping": "sequential_32_slot_aligned_psram_ring",
            "bytes": BENCH.ALIGNED_PSRAM_TOTAL_BYTES,
            "operations": BENCH.ALIGNED_PSRAM_OPERATIONS,
            "dma_operations": BENCH.ALIGNED_PSRAM_OPERATIONS,
            "destination_bytes": BENCH.ALIGNED_PSRAM_RING_BYTES,
            "copy_bytes": BENCH.ALIGNED_PSRAM_COPY_BYTES,
            "expected_crc32": expected_crc,
            "actual_crc32": expected_crc,
            "application_callbacks": BENCH.ALIGNED_PSRAM_OPERATIONS,
            "gdma_snapshot": valid_gdma_snapshot(BENCH.ALIGNED_PSRAM_OPERATIONS,
                                                  raw_status=True, freeze_frame=True),
        })
        summary = BENCH.validate_trials(
            [record], "aligned-psram", driver_instrumentation=True,
            raw_status_instrumentation=True, freeze_frame_instrumentation=True)
        self.assertEqual(summary["dma_aligned_psram"]["crc32_values"], [expected_crc])
        completed = [0, *range(128, BENCH.ALIGNED_PSRAM_OPERATIONS, 128),
                     BENCH.ALIGNED_PSRAM_OPERATIONS]
        aligned_heap = [{
            "type": "heap_samples", "trial": 0,
            "heap_samples": [[0, operation, 280_000, 240_000] for operation in completed],
        }]
        BENCH.validate_heap_samples(aligned_heap, 1, BENCH.ALIGNED_PSRAM_OPERATIONS)
        aligned_heap[0]["heap_samples"].append(aligned_heap[0]["heap_samples"][-1])
        with self.assertRaisesRegex(ValueError, "incomplete heap sample"):
            BENCH.validate_heap_samples(aligned_heap, 1, BENCH.ALIGNED_PSRAM_OPERATIONS)

    def test_aligned_destination_mode_validates_strided_span_and_four_trials(self):
        records = valid_trials("aligned-destination-1052")
        summary = BENCH.validate_trials(records, "aligned-destination-1052")
        self.assertEqual(summary["dma_frame_aligned_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_aligned_destination"]["all_guards_and_contents_pass"])
        records[2]["destination_span_bytes"] -= 4
        with self.assertRaisesRegex(ValueError, "destination span"):
            BENCH.validate_trials(records, "aligned-destination-1052")

    def test_phase28_destination_mode_validates_fixed_phase_and_three_segment_trials(self):
        records = valid_trials("phase28-destination-1052")
        summary = BENCH.validate_trials(records, "phase28-destination-1052")
        self.assertEqual(summary["dma_frame_phase28_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_phase28_destination"]["all_guards_and_contents_pass"])
        records[2]["destination_mapping"] = "sequential_1056_byte_stride_aligned_psram_destination"
        with self.assertRaisesRegex(ValueError, "mapping, integrity"):
            BENCH.validate_trials(records, "phase28-destination-1052")

    def test_phasecycle_gap_mode_preserves_phase_sequence_and_checks_guards(self):
        records = valid_trials("phasecycle-gap32-1084")
        summary = BENCH.validate_trials(records, "phasecycle-gap32-1084")
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        records[2]["destination_mapping"] = "sequential"
        with self.assertRaisesRegex(ValueError, "mapping, integrity"):
            BENCH.validate_trials(records, "phasecycle-gap32-1084")

        records = valid_trials("phasecycle-gap32-1084")
        records[0]["first_prefix_canary_error_offset"] = 2
        with self.assertRaisesRegex(ValueError, "guard canary telemetry"):
            BENCH.validate_trials(records, "phasecycle-gap32-1084")

    def test_phasecycle_gap_rotate1_control_changes_slot_order_after_control_trial(self):
        records = valid_trials("phasecycle-gap32-rotate1-1084")
        summary = BENCH.validate_trials(records, "phasecycle-gap32-rotate1-1084")
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        self.assertEqual(records[0]["destination_mapping"],
                         "sequential_1084_byte_stride_phase_cycling_psram_destination")
        self.assertEqual(records[1]["destination_mapping"],
                         "source_frame_i_to_slot_i_plus_1_mod_1098_at_1084_byte_stride")

        records = valid_trials("phasecycle-gap32-rotate1-1084")
        records[2]["destination_mapping"] = "sequential_1084_byte_stride_phase_cycling_psram_destination"
        with self.assertRaisesRegex(ValueError, "mapping, integrity"):
            BENCH.validate_trials(records, "phasecycle-gap32-rotate1-1084")

    def test_phasecycle_gap_rotate8_preserves_early_phase_and_rotates_targets(self):
        records = valid_trials("phasecycle-gap32-rotate8-1084")
        summary = BENCH.validate_trials(records, "phasecycle-gap32-rotate8-1084")
        self.assertEqual(summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 4)
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        self.assertEqual((8 * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE) % 32, 0)
        self.assertEqual((1098 * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE) % 32, 24)
        self.assertEqual((8 * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE -
                          1098 * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE) % 32, 8)
        self.assertEqual(records[0]["destination_mapping"],
                         "sequential_1084_byte_stride_phase_cycling_psram_destination")
        self.assertEqual(records[1]["destination_mapping"],
                         "source_frame_i_to_slot_i_plus_8_mod_1098_at_1084_byte_stride")

        records = valid_trials("phasecycle-gap32-rotate8-1084")
        records[2]["expected_crc32"] = BENCH.expected_crc32_hex(False)
        with self.assertRaisesRegex(ValueError, "mapping, integrity"):
            BENCH.validate_trials(records, "phasecycle-gap32-rotate8-1084")

    def test_phasecycle_gap_source1_rotate8_keeps_destination_and_changes_source(self):
        records = valid_trials("phasecycle-gap32-source1-rotate8-1084")
        summary = BENCH.validate_trials(records, "phasecycle-gap32-source1-rotate8-1084")
        self.assertTrue(summary["dma_frame_phasecycle_gap_destination"]["all_guards_and_contents_pass"])
        self.assertEqual(records[0]["destination_mapping"],
                         "sequential_1084_byte_stride_phase_cycling_psram_destination")
        self.assertEqual(records[1]["destination_mapping"],
                         "source_frame_i_plus_1_mod_1098_to_slot_i_plus_8_mod_1098_at_1084_byte_stride")
        operation = 657
        self.assertEqual((operation + 8) % BENCH.FULL_FRAME_COUNT, 665)
        self.assertEqual(((operation + 1) * BENCH.FRAME_BYTES) % BENCH.SOURCE_PERIOD, 18_936)
        self.assertEqual(((operation + 1) * BENCH.FRAME_BYTES) % BENCH.SOURCE_PERIOD,
                         ((operation * BENCH.FRAME_BYTES) % BENCH.SOURCE_PERIOD) + BENCH.FRAME_BYTES)
        self.assertEqual((operation * BENCH.FRAME_BYTES) % BENCH.SOURCE_PERIOD, 17_884)

        records = valid_trials("phasecycle-gap32-source1-rotate8-1084")
        records[1]["expected_crc32"] = BENCH.expected_crc32_hex(False)
        with self.assertRaisesRegex(ValueError, "mapping, integrity"):
            BENCH.validate_trials(records, "phasecycle-gap32-source1-rotate8-1084")

    def test_timeout_diagnostic_snapshot_requires_complete_schema(self):
        BENCH.validate_gdma_snapshot(valid_gdma_snapshot(1))
        snapshot = valid_gdma_snapshot(1)
        del snapshot["tx_eof_count"]
        with self.assertRaisesRegex(ValueError, "missing tx_eof_count"):
            BENCH.validate_gdma_snapshot(snapshot)
        snapshot = valid_gdma_snapshot(1)
        snapshot["snapshot_error"] = False
        with self.assertRaisesRegex(ValueError, "lacks a successful"):
            BENCH.validate_gdma_snapshot(snapshot)
        snapshot = valid_gdma_snapshot(1)
        snapshot["last_rx_eof_desc_addr"] = "0xnot-hex"
        with self.assertRaisesRegex(ValueError, "invalid last_rx_eof_desc_addr"):
            BENCH.validate_gdma_snapshot(snapshot)
        snapshot = valid_gdma_snapshot(1)
        snapshot["rx_normal_eof_count"] = 1 << 32
        with self.assertRaisesRegex(ValueError, "out-of-range rx_normal_eof_count"):
            BENCH.validate_gdma_snapshot(snapshot)
        snapshot = valid_gdma_snapshot(1)
        snapshot["last_tx_eof_desc_addr"] = "0x100000000"
        with self.assertRaisesRegex(ValueError, "out-of-range last_tx_eof_desc_addr"):
            BENCH.validate_gdma_snapshot(snapshot)

    def test_reinstall_mode_has_two_sequential_spools(self):
        summary = BENCH.validate_trials(valid_trials("frame-reinstall"), "frame-reinstall")
        self.assertEqual(summary["dma_frame"]["elapsed_us"]["count"], BENCH.FRAME_REINSTALL_TRIALS)
        self.assertTrue(summary["dma_frame"]["all_guards_and_contents_pass"])

    def test_v38_boundary_profile_setup_and_build_identity_are_exact(self):
        setup = valid_reset_interval_setup(BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)
        setup.update({
            "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
            "boundary_selective_reset_channel": "TX",
            "reset_events_planned": 1,
            "boundary_reset_attempt": 1755,
            "boundary_reset_completed_copies": 1754,
            "global_boundary_attempts": [1755, 2854],
        })
        BENCH.validate_setup(
            setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
            selected_reset_channel="TX", boundary_selective_reset_control=True)
        with self.assertRaisesRegex(ValueError, "setup does not match"):
            BENCH.validate_setup(
                {**setup, "boundary_reset_attempt": 1754},
                "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                selected_reset_channel="TX", boundary_selective_reset_control=True)
        with self.assertRaisesRegex(ValueError, "requires RX or TX"):
            BENCH.validate_setup(
                setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                boundary_selective_reset_control=True)

        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL_PROFILE
        options = dict(
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            boundary_selective_reset_control_instrumentation=True)
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)
        with self.assertRaisesRegex(ValueError, "unexpected profile"):
            BENCH.validate_build_profile("wrong-profile", "phasecycle-gap32-source1-rotate8-1084", **options)

    def test_v39_boundary_state_snapshot_profile_requires_two_parked_register_snapshots(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL_PROFILE
        options = dict(
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            boundary_selective_reset_control_instrumentation=True,
            boundary_state_snapshot_control_instrumentation=True)
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)
        with self.assertRaisesRegex(ValueError, "matching firmware profile|unexpected profile"):
            BENCH.validate_build_profile(
                BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL_PROFILE,
                "phasecycle-gap32-source1-rotate8-1084", **options)

        base = {
            "type": "boundary_reset_hw_snapshot", "valid": True, "snapshot_error": 0,
            "radio_initialized": False, "rx_pending_raw": 0, "rx_pending_masked": 0,
            "tx_pending_raw": 9, "tx_pending_masked": 0,
            "rx_link_parked": 1, "tx_link_parked": 1,
        }
        hex_fields = (
            "rx_success_eof_addr", "rx_error_eof_addr", "tx_eof_addr",
            "rx_intr_enable", "tx_intr_enable", "rx_fifo_status", "tx_fifo_status",
            "extmem_reject_raw", "extmem_reject_status", "extmem_reject_interrupt_enable",
            "extmem_reject_address", "rx_link_head_addr", "tx_link_head_addr",
            "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
        )
        before = {**base, "stage": "before", **{field: "0x1" for field in hex_fields}}
        after = {**base, "stage": "after", **{field: "0x2" for field in hex_fields}}
        BENCH.validate_boundary_reset_hw_snapshots([before, after])
        for broken in (
                {**before, "valid": False},
                {**before, "rx_link_parked": 0},
                {**after, "tx_link_parked": 0},
                {**after, "rx_fifo_status": "not-hex"}):
            rows = [before, after]
            rows[0 if broken["stage"] == "before" else 1] = broken
            with self.subTest(stage=broken["stage"]), self.assertRaises(ValueError):
                BENCH.validate_boundary_reset_hw_snapshots(rows)
        with self.assertRaisesRegex(ValueError, "one pre-reset and one post-reset"):
            BENCH.validate_boundary_reset_hw_snapshots([before])

    def test_v40_internal_canary_profile_and_pass_record_are_strict(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL_PROFILE
        options = dict(
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            boundary_selective_reset_control_instrumentation=True,
            boundary_state_snapshot_control_instrumentation=True,
            boundary_internal_canary_control_instrumentation=True)
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)
        with self.assertRaisesRegex(ValueError, "requires the v3.9 guarded state snapshots"):
            BENCH.validate_build_profile(
                profile, "phasecycle-gap32-source1-rotate8-1084",
                **{**options, "boundary_state_snapshot_control_instrumentation": False})
        with self.assertRaisesRegex(ValueError, "matching firmware profile|unexpected profile"):
            BENCH.validate_build_profile(
                BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL_PROFILE,
                "phasecycle-gap32-source1-rotate8-1084", **options)

        for channel in ("RX", "TX"):
            record = boundary_internal_canary_record(channel)
            BENCH.validate_boundary_internal_canary_record(record, selected_channel=channel)
            for field, value in (
                    ("selected_reset_channel", "TX" if channel == "RX" else "RX"),
                    ("global_start_attempt", 1756), ("bytes", BENCH.FRAME_BYTES - 1),
                    ("callbacks_after", 1754), ("semaphore_give_failures_after", 1),
                    ("actual_crc32", "00000000"), ("submit_cycles", 0),
                    ("radio_initialized", True)):
                with self.subTest(channel=channel, field=field), self.assertRaises(ValueError):
                    BENCH.validate_boundary_internal_canary_record(
                        {**record, field: value}, selected_channel=channel)

    def test_v40_failed_canary_records_are_classified_and_fail_closed(self):
        common = {
            "type": "boundary_internal_canary", "global_start_attempt": 1755,
            "selected_reset_channel": "RX", "bytes": BENCH.FRAME_BYTES,
            "radio_initialized": False,
        }
        failures = [
            {**common, "result": "NOT_RUN", "reason": "precondition",
             "callbacks_before": 1754, "buffers_internal": False,
             "dma_may_be_active": False},
            {**common, "result": "SUBMIT_ERROR", "source_memory": "internal_dma",
             "destination_memory": "internal_dma", "submit_error": -1,
             "callbacks_before": 1754},
            {**common, "result": "TIMEOUT", "source_memory": "internal_dma",
             "destination_memory": "internal_dma", "callbacks_before": 1754,
             "callbacks_after": 1754, "semaphore_give_failures_after": 0,
             "submit_cycles": 147, "dma_may_be_active": True},
            {**common, "result": "FAIL", "source_memory": "internal_dma",
             "destination_memory": "internal_dma", "callbacks_before": 1754,
             "callbacks_after": 1755, "semaphore_give_failures_after": 0,
             "submit_cycles": 147, "data_errors": 1,
             "expected_crc32": "12345678", "actual_crc32": "87654321"},
        ]
        for record in failures:
            BENCH.validate_boundary_internal_canary_failure_record(
                record, selected_channel="RX")

        for record in (
                {**failures[0], "radio_initialized": 1},
                {**failures[0], "buffers_internal": True},
                {**failures[1], "submit_error": 0},
                {**failures[2], "dma_may_be_active": False},
                {**failures[3], "data_errors": 0, "expected_crc32": "12345678",
                 "actual_crc32": "12345678"},
                {**failures[1], "destination_memory": "psram"},
                {**failures[1], "selected_reset_channel": "TX"}):
            with self.subTest(record=record), self.assertRaises(ValueError):
                BENCH.validate_boundary_internal_canary_failure_record(
                    record, selected_channel="RX")

    def test_v40_canary_event_order_and_mapped_timeout_offsets(self):
        canary = boundary_internal_canary_record("TX")
        baseline = reset_interval_trial_record(0, BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)
        reset = boundary_selective_reset_record("TX")
        for attempt in (1756, 2854):
            boundaries = [boundary_selective_snapshot(1755, "TX")]
            if attempt == 2854:
                second = boundary_selective_snapshot(2854, "TX")
                second["operation_index"] = 2854 - 1101
                boundaries.append(second)
            timeout = selective_timeout_record(attempt, "TX")
            operation = attempt - 1101
            slot = operation % (BENCH.FULL_FRAME_COUNT + 1)
            timeout.update({
                "operation_index": operation, "destination_slot": slot,
                "src_offset": (slot * BENCH.FRAME_BYTES) % BENCH.SOURCE_PERIOD,
                "dst_offset": slot * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE,
                "dst_phase_mod32": (24 + slot * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE) % 32,
            })
            if attempt == 1756:
                # The internal canary occupies the post-reset attempt before
                # mapped work resumes, so the immediate mapped timeout uses
                # the still-current 1,755 register-snapshot tag.
                timeout["gdma_snapshot"]["register_snapshot_start_attempt"] = 1755
            BENCH.validate_boundary_selective_reset_timeout(
                timeout, selected_channel="TX", current_start_attempt=attempt,
                completed_trials=[baseline], boundary_reset_records=[reset],
                boundary_snapshots=boundaries, internal_canary_records=[canary],
                internal_canary=True)
            if attempt == 1756:
                stale_tag = dict(timeout)
                stale_tag["gdma_snapshot"] = {
                    **timeout["gdma_snapshot"],
                    "register_snapshot_start_attempt": 1756,
                }
                with self.assertRaisesRegex(ValueError, "exactly one submitted but incomplete"):
                    BENCH.validate_boundary_selective_reset_timeout(
                        stale_tag, selected_channel="TX", current_start_attempt=attempt,
                        completed_trials=[baseline], boundary_reset_records=[reset],
                        boundary_snapshots=boundaries,
                        internal_canary_records=[canary], internal_canary=True)
            order = ["trial:0", "boundary_snapshot:1755", "boundary_reset",
                     "boundary_internal_canary"]
            if attempt == 2854:
                order.append("boundary_snapshot:2854")
            order.append(f"boundary_reset_timeout:{attempt}")
            BENCH.validate_boundary_selective_reset_event_order(
                order, timed_out_attempt=attempt, internal_canary=True)

        BENCH.validate_boundary_selective_reset_event_order(
            ["trial:0", "boundary_snapshot:1755", "boundary_reset",
             "boundary_internal_canary", "boundary_snapshot:2854", "trial:1"],
            internal_canary=True)
        with self.assertRaisesRegex(ValueError, "event order"):
            BENCH.validate_boundary_selective_reset_event_order(
                ["trial:0", "boundary_snapshot:1755", "boundary_reset",
                 "boundary_snapshot:2854", "trial:1"], internal_canary=True)

    def test_v41_profile_setup_selector_and_backlog_are_distinct(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL_PROFILE
        options = dict(
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            boundary_internal_canary_no_reset_control_instrumentation=True)
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)
        with self.assertRaisesRegex(ValueError, "distinct no-reset boundary profile"):
            BENCH.validate_build_profile(
                profile, "phasecycle-gap32-source1-rotate8-1084",
                **{**options, "boundary_selective_reset_control_instrumentation": True})
        with self.assertRaisesRegex(ValueError, "matching firmware profile|unexpected profile"):
            BENCH.validate_build_profile("wrong-profile", "phasecycle-gap32-source1-rotate8-1084", **options)

        BENCH.validate_reset_channel_selection(
            "NONE", selective_channelreset_profile=False, no_reset_profile=False,
            boundary_selective_reset_profile=False,
            boundary_internal_canary_no_reset_profile=True)
        with self.assertRaisesRegex(ValueError, "requires --selective-reset-channel NONE"):
            BENCH.validate_reset_channel_selection(
                "RX", selective_channelreset_profile=False, no_reset_profile=False,
                boundary_selective_reset_profile=False,
                boundary_internal_canary_no_reset_profile=True)

        setup = valid_reset_interval_setup(BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)
        setup.update({
            "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
            "reset_mode": "NONE", "selected_reset_channel": "NONE",
            "reset_events_planned": 0,
            "boundary_internal_canary_bytes": BENCH.FRAME_BYTES,
            "boundary_internal_canary_reset_api_calls": 0,
            "global_boundary_attempts": [1755, 2854],
        })
        BENCH.validate_setup(
            setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
            selected_reset_channel="NONE",
            boundary_internal_canary_no_reset_control=True)
        with self.assertRaisesRegex(ValueError, "only its no-burst"):
            BENCH.validate_setup(
                {**setup, "frame_dma_backlog": 1},
                "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                selected_reset_channel="NONE",
                boundary_internal_canary_no_reset_control=True)

        c_source = (ROOT / "specimens" / "s3-psram-probe" / "main" /
                    "copy_benchmark.c").read_text(encoding="utf-8")
        backlog_branch = c_source.split("state->frame_dma_backlog = frame_mode", 1)[1].split("#else", 1)[0]
        self.assertIn("ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)", backlog_branch)
        self.assertIn('"boundary_internal_canary_reset_api_calls\\":0', c_source)

    def test_v41_no_reset_checkpoints_and_boundary_snapshots_are_strict(self):
        for stage in ("before", "after_canary"):
            checkpoint = boundary_no_reset_checkpoint_record(stage)
            BENCH.validate_boundary_no_reset_checkpoint(checkpoint, stage=stage)
            for field, value in (
                    ("reset_api_attempted", True), ("reset_api_calls", 1),
                    ("selected_mask", 1), ("selected_reset_channel", "RX"),
                    ("radio_initialized", True), ("fsm_state", 2)):
                with self.subTest(stage=stage, field=field), self.assertRaises(ValueError):
                    BENCH.validate_boundary_no_reset_checkpoint(
                        {**checkpoint, field: value}, stage=stage)

        for attempt, expected_operation in ((1755, 655), (2854, 1753)):
            snapshot = boundary_canary_no_reset_snapshot(attempt)
            BENCH.validate_no_reset_boundary_snapshot(
                snapshot, current_start_attempt=attempt, internal_canary=True)
            self.assertEqual(snapshot["operation_index"], expected_operation)
            broken = dict(snapshot, operation_index=expected_operation + 1)
            with self.assertRaisesRegex(ValueError, "incorrect global progress"):
                BENCH.validate_no_reset_boundary_snapshot(
                    broken, current_start_attempt=attempt, internal_canary=True)

        canary = boundary_internal_canary_record("NONE")
        BENCH.validate_boundary_internal_canary_record(canary, selected_channel="NONE")
        for field, value in (("selected_reset_channel", "RX"), ("callbacks_after", 1754),
                             ("radio_initialized", True)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                BENCH.validate_boundary_internal_canary_record(
                    {**canary, field: value}, selected_channel="NONE")

        failures = (
            {"type": "boundary_internal_canary", "result": "NOT_RUN",
             "reason": "precondition", "selected_reset_channel": "NONE",
             "global_start_attempt": 1755, "bytes": BENCH.FRAME_BYTES,
             "callbacks_before": 1754, "buffers_internal": False,
             "dma_may_be_active": False, "radio_initialized": False},
            {"type": "boundary_internal_canary", "result": "SUBMIT_ERROR",
             "selected_reset_channel": "NONE", "global_start_attempt": 1755,
             "bytes": BENCH.FRAME_BYTES, "source_memory": "internal_dma",
             "destination_memory": "internal_dma", "submit_error": -1,
             "callbacks_before": 1754, "radio_initialized": False},
        )
        for failure in failures:
            BENCH.validate_boundary_internal_canary_failure_record(
                failure, selected_channel="NONE")

    def test_v41_no_reset_canary_event_order_timeout_and_completed_callback_accounting(self):
        baseline = reset_interval_trial_record(0, BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)
        checkpoints = [boundary_no_reset_checkpoint_record("before"),
                      boundary_no_reset_checkpoint_record("after_canary")]
        canary = boundary_internal_canary_record("NONE")
        for attempt in (1756, 2854):
            operation = attempt - 1101
            boundaries = [boundary_canary_no_reset_snapshot(1755)]
            if attempt == 2854:
                boundaries.append(boundary_canary_no_reset_snapshot(2854))
            timeout = selective_timeout_record(attempt, "NONE")
            slot = operation % (BENCH.FULL_FRAME_COUNT + 1)
            timeout.update({
                "operation_index": operation, "destination_slot": slot,
                "src_offset": (slot * BENCH.FRAME_BYTES) % BENCH.SOURCE_PERIOD,
                "dst_offset": slot * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE,
                "dst_phase_mod32": (24 + slot * BENCH.PHASECYCLE_GAP_DESTINATION_STRIDE) % 32,
                "heap_samples": [[1, op, 280_000, 240_000]
                                 for op in [0, *range(128, operation + 1, 128)]],
            })
            if attempt == 1756:
                timeout["gdma_snapshot"]["register_snapshot_start_attempt"] = 1755
            BENCH.validate_selective_boundary_timeout(
                timeout, selected_channel="NONE", current_start_attempt=attempt,
                completed_trials=[baseline], reset_records=[],
                boundary_snapshots=boundaries, no_reset_records=checkpoints,
                internal_canary_records=[canary], internal_canary=True)
            attempts = [1755] if attempt == 1756 else [1755, 2854]
            expected_order = ["trial:0", "boundary_snapshot:1755",
                              "boundary_no_reset_checkpoint:before", "boundary_internal_canary",
                              "boundary_no_reset_checkpoint:after_canary"]
            if attempt == 2854:
                expected_order.append("boundary_snapshot:2854")
            expected_order.append(f"no_reset_internal_canary_timeout:{attempt}")
            BENCH.validate_boundary_no_reset_canary_event_order(
                expected_order, boundary_attempts=attempts, timed_out_attempt=attempt)

        BENCH.validate_boundary_no_reset_canary_event_order(
            ["trial:0", "boundary_snapshot:1755", "boundary_no_reset_checkpoint:before",
             "boundary_internal_canary", "boundary_no_reset_checkpoint:after_canary",
             "boundary_snapshot:2854", "trial:1"], boundary_attempts=[1755, 2854])
        BENCH.validate_boundary_no_reset_canary_event_order(
            ["trial:0", "boundary_snapshot:1755", "boundary_no_reset_checkpoint:before",
             "boundary_internal_canary"], boundary_attempts=[1755], canary_failed=True)
        with self.assertRaisesRegex(ValueError, "event order"):
            BENCH.validate_boundary_no_reset_canary_event_order(
                ["trial:0", "boundary_snapshot:1755", "boundary_internal_canary"],
                boundary_attempts=[1755], canary_failed=True)

        completed = reset_interval_trial_record(1, BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)
        completed["application_callbacks"] += 1
        summary = BENCH.validate_trials(
            [baseline, completed], "phasecycle-gap32-source1-rotate8-1084",
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True,
            channelreset_selective_backlog4_control=True,
            boundary_internal_canary=True)
        self.assertEqual(
            summary["dma_frame_phasecycle_gap_destination"]["elapsed_us"]["count"], 2)
        heap = []
        for trial, final in enumerate((1099, BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)):
            operations = [0, *range(128, final, 128), final]
            heap.append({"type": "heap_samples", "trial": trial,
                         "heap_samples": [[trial, op, 280_000, 240_000] for op in operations]})
        BENCH.validate_heap_samples(heap, expected_trials=2, final_operations=[1099, 1755])

    def test_v38_cli_channel_selector_is_admitted_only_by_its_profile(self):
        for channel in ("RX", "TX"):
            BENCH.validate_reset_channel_selection(
                channel, selective_channelreset_profile=False, no_reset_profile=False,
                boundary_selective_reset_profile=True)
        with self.assertRaisesRegex(ValueError, "v3.8 requires"):
            BENCH.validate_reset_channel_selection(
                None, selective_channelreset_profile=False, no_reset_profile=False,
                boundary_selective_reset_profile=True)
        with self.assertRaisesRegex(ValueError, "v3.8 boundary reset cannot be combined"):
            BENCH.validate_reset_channel_selection(
                "RX", selective_channelreset_profile=True, no_reset_profile=False,
                boundary_selective_reset_profile=True)
        with self.assertRaisesRegex(ValueError, "requires a selective-reset build profile"):
            BENCH.validate_reset_channel_selection(
                "TX", selective_channelreset_profile=False, no_reset_profile=False,
                boundary_selective_reset_profile=False)
        BENCH.validate_reset_channel_selection(
            "RX", selective_channelreset_profile=True, no_reset_profile=False,
            boundary_selective_reset_profile=False)
        BENCH.validate_reset_channel_selection(
            "NONE", selective_channelreset_profile=True, no_reset_profile=True,
            boundary_selective_reset_profile=False)

    def test_v38_distinct_profile_uses_the_exact_v36_patch_manifest(self):
        manifest_path = ROOT / "specimens" / "s3-psram-probe" / "patches" / BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_NAME
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        build = {
            "gdma_instrumentation_variant": BENCH.BOUNDARY_SELECTIVE_RESET_GDMA_VARIANT,
            "gdma_instrumentation_base_commit": manifest["base_commit"],
            "gdma_instrumentation_patch_sha256": manifest["patch_sha256"],
            "gdma_instrumentation_patch_file": manifest["patch_file"],
            "gdma_instrumentation_source_sha256": manifest["patched_files_sha256_lf_normalized"],
        }
        BENCH.validate_gdma_patch_identity(
            build, manifest,
            expected_variant=BENCH.BOUNDARY_SELECTIVE_RESET_GDMA_VARIANT,
            expected_manifest_variant=BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT)
        with self.assertRaisesRegex(ValueError, "pinned GDMA patch identity"):
            BENCH.validate_gdma_patch_identity(
                {**build, "gdma_instrumentation_variant": BENCH.SELECTIVE_CHANNELRESET_GDMA_VARIANT},
                manifest, expected_variant=BENCH.BOUNDARY_SELECTIVE_RESET_GDMA_VARIANT,
                expected_manifest_variant=BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT)

    def test_v421_prefers_v37_geometry_manifest_over_parent_reset_manifest(self):
        manifest_path = ROOT / "specimens" / "s3-psram-probe" / "patches" / BENCH.TRANSACTION_GEOMETRY_GDMA_MANIFEST_NAME
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        build = {
            "gdma_instrumentation_variant": BENCH.BOUNDARY_DUAL_RESET_ORDER_GDMA_VARIANT,
            "gdma_instrumentation_base_commit": manifest["base_commit"],
            "gdma_instrumentation_patch_sha256": manifest["patch_sha256"],
            "gdma_instrumentation_patch_file": manifest["patch_file"],
            "gdma_instrumentation_source_sha256": manifest["patched_files_sha256_lf_normalized"],
        }
        expected_manifest_variant = BENCH.select_gdma_patch_manifest_variant(
            transaction_geometry_profile=True,
            boundary_dual_reset_order_profile=True,
            default_variant=BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT)
        BENCH.validate_gdma_patch_identity(
            build, manifest,
            expected_variant=BENCH.BOUNDARY_DUAL_RESET_ORDER_GDMA_VARIANT,
            expected_manifest_variant=expected_manifest_variant)
        self.assertEqual(
            expected_manifest_variant,
            BENCH.TRANSACTION_GEOMETRY_GDMA_MANIFEST_VARIANT)
        self.assertEqual(
            BENCH.select_gdma_patch_manifest_variant(
                transaction_geometry_profile=False,
                boundary_dual_reset_order_profile=True,
                default_variant=BENCH.TRANSACTION_GEOMETRY_GDMA_MANIFEST_VARIANT),
            BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT)

    def test_v420_transaction_geometry_profile_uses_distinct_v37_identity(self):
        self.assertNotEqual(BENCH.V420_PROFILE, BENCH.V420_TRANSACTION_GEOMETRY_PROFILE)
        self.assertIn(BENCH.V420_TRANSACTION_GEOMETRY_PROFILE,
                      BENCH.RUNTIME_EXTENDED_EPOCH_PROFILES)
        self.assertEqual(
            BENCH.select_gdma_patch_manifest_variant(
                transaction_geometry_profile=True,
                boundary_dual_reset_order_profile=True,
                default_variant=BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT),
            BENCH.TRANSACTION_GEOMETRY_GDMA_MANIFEST_VARIANT)

    def test_v38_boundary_snapshot_accepts_raw_idle_residue_and_rejects_bad_guards(self):
        for channel in ("RX", "TX"):
            for attempt in (1755, 2854):
                record = boundary_selective_snapshot(attempt, channel)
                BENCH.validate_boundary_selective_reset_snapshot(
                    record, selected_channel=channel, current_start_attempt=attempt)
                self.assertEqual(record["gdma_snapshot"]["tx_pending_raw_intr_status"], 9)

        base = boundary_selective_snapshot(1755, "RX")
        mutations = (
            ("operation_index", 654),
            ("global_prior_completions", 1753),
            ("selected_reset_channel", "TX"),
            ("reset_mode", "NONE"),
            ("radio_initialized", 0),
        )
        for field, value in mutations:
            with self.subTest(field=field), self.assertRaises(ValueError):
                BENCH.validate_boundary_selective_reset_snapshot(
                    {**base, field: value}, selected_channel="RX", current_start_attempt=1755)
        for field, value in (
                ("fsm_state", 2), ("rx_start_attempt_count", 1753),
                ("rx_normal_eof_count", 1753), ("rx_abnormal_eof_count", 1),
                ("rx_descriptor_error_count", 1), ("rx_pending_masked_intr_status", 1),
                ("tx_pending_masked_intr_status", 1), ("snapshot_error", -1)):
            broken = boundary_selective_snapshot(1755, "RX")
            broken["gdma_snapshot"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                BENCH.validate_boundary_selective_reset_snapshot(
                    broken, selected_channel="RX", current_start_attempt=1755)

    def test_v38_boundary_reset_requires_exact_single_channel_pre_and_post_guards(self):
        for channel in ("RX", "TX"):
            BENCH.validate_boundary_selective_reset_record(
                boundary_selective_reset_record(channel), selected_channel=channel)

        mutations = (
            ("result", "FAIL"), ("current_start_attempt", 1754),
            ("operation_index", 654), ("reset_api_calls", 2),
            ("reset_api_attempted", False), ("reset_error", -1),
            ("snapshot_error_before", -1), ("snapshot_error_after", -1),
            ("application_callbacks_before", 1753), ("application_callbacks_after", 1755),
            ("semaphore_give_failures_after", 1), ("dma_may_be_active_before", True),
            ("dma_may_be_active_after", True), ("fsm_state_before", 2),
            ("fsm_state_after", 2), ("rx_start_attempts_before", 1753),
            ("tx_start_attempts_after", 1753), ("rx_normal_eof_before", 1753),
            ("tx_eof_after", 1753), ("rx_abnormal_eof_after", 1),
            ("rx_descriptor_errors_before", 1), ("tx_descriptor_errors_after", 1),
            ("rx_start_failures_before", 1), ("tx_start_failures_after", 1),
            ("rx_pending_masked_before", 1), ("tx_pending_masked_after", 1),
            ("rx_reset_result", -1), ("tx_reset_result", 0),
            ("selected_mask", 3), ("reset_selected_mask", 3),
            ("radio_initialized", True),
        )
        for field, value in mutations:
            record = boundary_selective_reset_record("RX")
            record[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                BENCH.validate_boundary_selective_reset_record(record, selected_channel="RX")

        malformed_types = (
            ("reset_api_calls", True), ("application_callbacks_after", True),
            ("dma_may_be_active_after", 0), ("radio_initialized", 0),
        )
        for field, value in malformed_types:
            record = boundary_selective_reset_record("TX")
            record[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                BENCH.validate_boundary_selective_reset_record(record, selected_channel="TX")

    def test_v38_timeout_at_either_boundary_is_inconclusive_and_fail_closed(self):
        baseline = reset_interval_trial_record(0, BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)
        reset = boundary_selective_reset_record("TX")
        for attempt in (1755, 2854):
            boundaries = [boundary_selective_snapshot(1755, "TX")]
            if attempt == 2854:
                boundaries.append(boundary_selective_snapshot(2854, "TX"))
            timeout = selective_timeout_record(attempt, "TX")
            BENCH.validate_boundary_selective_reset_timeout(
                timeout, selected_channel="TX", current_start_attempt=attempt,
                completed_trials=[baseline], boundary_reset_records=[reset],
                boundary_snapshots=boundaries)
            expected_order = ["trial:0", "boundary_snapshot:1755", "boundary_reset"]
            if attempt == 2854:
                expected_order.append("boundary_snapshot:2854")
            expected_order.append(f"boundary_reset_timeout:{attempt}")
            BENCH.validate_boundary_selective_reset_event_order(
                expected_order, timed_out_attempt=attempt)
            receipt = {}
            BENCH.mark_boundary_selective_reset_timeout(
                receipt, timeout, selected_channel="TX", current_start_attempt=attempt)
            self.assertEqual(receipt["result"], "INCONCLUSIVE")
            self.assertEqual(receipt["copy_integrity_result"], "INCONCLUSIVE")
            self.assertEqual(receipt["experiment_outcome"],
                             f"BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_{attempt}")
            finalized = {
                "boundary_reset_disposition": "RESET_AT_ATTEMPT_1755",
                "boundary_reset_timeout_attempt": attempt,
                "device_event_order": expected_order,
                "heap_samples": valid_heap_samples(1),
                "expected_boundary_timeout_record": timeout,
                "summary": receipt["summary"],
            }
            BENCH.finalize_boundary_selective_reset_timeout(finalized)
            self.assertEqual(finalized["device_completion_result"], "STALLED_AFTER_BOUNDARY_RESET")
            self.assertEqual(finalized["completed_mapped_operations_before_timeout"],
                             timeout["operation_index"])
            self.assertEqual(finalized["errors"] if "errors" in finalized else [], [])
            malformed_order = dict(finalized, device_event_order=expected_order[:-1])
            with self.assertRaisesRegex(ValueError, "event order"):
                BENCH.finalize_boundary_selective_reset_timeout(malformed_order)

            with self.assertRaisesRegex(ValueError, "one guarded reset"):
                BENCH.validate_boundary_selective_reset_timeout(
                    timeout, selected_channel="TX", current_start_attempt=attempt,
                    completed_trials=[baseline], boundary_reset_records=[],
                    boundary_snapshots=boundaries)
            if attempt == 2854:
                with self.assertRaisesRegex(ValueError, "complete preregistered boundary snapshots"):
                    BENCH.validate_boundary_selective_reset_timeout(
                        timeout, selected_channel="TX", current_start_attempt=attempt,
                        completed_trials=[baseline], boundary_reset_records=[reset],
                        boundary_snapshots=boundaries[:1])
            for field, value in (("operation_index", timeout["operation_index"] - 1),
                                 ("application_callbacks", attempt - 2),
                                 ("stage", "dma_submit")):
                with self.subTest(attempt=attempt, field=field), self.assertRaises(ValueError):
                    BENCH.validate_boundary_selective_reset_timeout(
                        {**timeout, field: value}, selected_channel="TX",
                        current_start_attempt=attempt, completed_trials=[baseline],
                        boundary_reset_records=[reset], boundary_snapshots=boundaries)

    def test_v38_success_event_order_and_firmware_dispatch_stay_distinct(self):
        mode = "phasecycle-gap32-source1-rotate8-1084"
        trials = [reset_interval_trial_record(0, 1755), reset_interval_trial_record(1, 1755)]
        BENCH.validate_trials(
            trials, mode, driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, channelreset_selective_backlog4_control=True)
        for attempt in (1755, 2854):
            BENCH.validate_boundary_selective_reset_snapshot(
                boundary_selective_snapshot(attempt, "RX"),
                selected_channel="RX", current_start_attempt=attempt)
        BENCH.validate_boundary_selective_reset_record(
            boundary_selective_reset_record("RX"), selected_channel="RX")
        BENCH.validate_boundary_selective_reset_event_order(
            ["trial:0", "boundary_snapshot:1755", "boundary_reset",
             "boundary_snapshot:2854", "trial:1"])
        for bad_order in (
                ["trial:0", "boundary_reset", "boundary_snapshot:1755"],
                ["trial:0", "boundary_snapshot:1755", "boundary_reset", "trial:1"],
                ["trial:0", "boundary_snapshot:1755", "boundary_reset",
                 "boundary_snapshot:2854", "channel_reset", "trial:1"]):
            with self.subTest(order=bad_order), self.assertRaisesRegex(ValueError, "event order"):
                BENCH.validate_boundary_selective_reset_event_order(bad_order)

        source = (ROOT / "specimens" / "s3-psram-probe" / "main" /
                  "copy_benchmark.c").read_text(encoding="utf-8")
        macro = "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL"
        dma_copy = source.split("static bool dma_copy(", 1)[1].split("static bool trial_frame_dma(", 1)[0]
        self.assertLess(dma_copy.index("boundary_snapshot"),
                        dma_copy.index("reset_selected_channel_at_boundary"))
        self.assertLess(dma_copy.index("reset_selected_channel_at_boundary"),
                        dma_copy.index("esp_async_memcpy("))
        self.assertIn(f"defined({macro})", source)
        self.assertIn("COPYBENCH_V38_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL", source)
        self.assertIn(r'\"boundary_reset_attempt\":1755,\"boundary_reset_completed_copies\":1754', source)
        self.assertIn(r'\"type\":\"boundary_reset\",\"result\":\"%s\"', source)
        post_trial_reset = source.split("#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL) || \\", 1)[1].split("#endif", 1)[0]
        self.assertNotIn(macro, post_trial_reset)

        runner_source = (ROOT / "specimens" / "s3-psram-probe" /
                         "run_copy_benchmark.py").read_text(encoding="utf-8")
        self.assertIn("boundary_reset_records", runner_source)
        self.assertIn("--boundary-selective-reset-control-instrumentation", runner_source)
        self.assertIn("boundary_reset_hw_snapshot", runner_source)
        self.assertIn("--boundary-state-snapshot-control-instrumentation", runner_source)

    def test_v42_dual_reset_profile_setup_and_ordered_records_are_strict(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL_PROFILE
        options = dict(
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            boundary_selective_reset_control_instrumentation=True,
            boundary_state_snapshot_control_instrumentation=True,
            boundary_dual_reset_order_control_instrumentation=True)
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)
        with self.assertRaisesRegex(ValueError, "guarded state snapshots"):
            BENCH.validate_build_profile(
                profile, "phasecycle-gap32-source1-rotate8-1084",
                **{**options, "boundary_state_snapshot_control_instrumentation": False})
        with self.assertRaisesRegex(ValueError, "unexpected profile"):
            BENCH.validate_build_profile("wrong-profile", "phasecycle-gap32-source1-rotate8-1084", **options)

        setup = valid_reset_interval_setup(BENCH.BOUNDARY_SELECTIVE_RESET_OPERATIONS)
        setup.update({
            "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
            "reset_mode": "BOUNDARY_DUAL_ORDER",
            "reset_sequence_order": "RX-TX",
            "reset_events_planned": 2,
            "boundary_reset_attempt": 1755,
            "boundary_reset_completed_copies": 1754,
            "boundary_internal_canary_bytes": BENCH.FRAME_BYTES,
            "boundary_internal_canary_reset_api_calls": 2,
            "global_boundary_attempts": [1755, 2854],
        })
        BENCH.validate_setup(
            setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
            selected_reset_channel="RX", boundary_selective_reset_control=True,
            boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX")
        with self.assertRaisesRegex(ValueError, "matching reset-order selector"):
            BENCH.validate_setup(
                setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
                selected_reset_channel="TX", boundary_selective_reset_control=True,
                boundary_dual_reset_order_control=True, boundary_dual_reset_order="RX-TX")

        for order in ("RX-TX", "TX-RX"):
            channels = order.split("-")
            for step, channel in enumerate(channels, start=1):
                record = boundary_selective_reset_record(channel)
                record.update(reset_sequence_order=order, reset_sequence_step=step)
                BENCH.validate_boundary_dual_reset_record(
                    record, reset_order=order, reset_step=step)
                with self.assertRaisesRegex(ValueError, "ordered step identity"):
                    BENCH.validate_boundary_dual_reset_record(
                        {**record, "reset_sequence_step": 3},
                        reset_order=order, reset_step=step)

    def test_v42_boundary_snapshots_hardware_and_event_order_are_exact(self):
        hex_fields = (
            "rx_success_eof_addr", "rx_error_eof_addr", "tx_eof_addr",
            "rx_intr_enable", "tx_intr_enable", "rx_fifo_status", "tx_fifo_status",
            "extmem_reject_raw", "extmem_reject_status", "extmem_reject_interrupt_enable",
            "extmem_reject_address", "rx_link_head_addr", "tx_link_head_addr",
            "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
        )
        stages = ("before_step1", "after_step1", "before_step2", "after_step2")
        hardware = [{
            "type": "boundary_reset_hw_snapshot", "stage": stage,
            "valid": True, "snapshot_error": 0, "radio_initialized": False,
            "rx_pending_raw": 0, "rx_pending_masked": 0,
            "tx_pending_raw": 9, "tx_pending_masked": 0,
            "rx_link_parked": 1, "tx_link_parked": 1,
            **{field: "0x1" for field in hex_fields},
        } for stage in stages]
        BENCH.validate_boundary_dual_reset_hw_snapshots(hardware)
        with self.assertRaisesRegex(ValueError, "four hardware snapshots"):
            BENCH.validate_boundary_dual_reset_hw_snapshots(hardware[:3])
        with self.assertRaisesRegex(ValueError, "both links parked"):
            malformed = [dict(row) for row in hardware]
            malformed[2]["rx_link_parked"] = 0
            BENCH.validate_boundary_dual_reset_hw_snapshots(malformed)

        for order in ("RX-TX", "TX-RX"):
            channels = order.split("-")
            for attempt in (1755, 2854):
                channel = channels[0] if attempt == 1755 else channels[1]
                snapshot = boundary_selective_snapshot(attempt, channel)
                snapshot.update({
                    "reset_mode": "BOUNDARY_DUAL_ORDER",
                    "reset_sequence_order": order,
                    "first_reset_channel": channels[0],
                    "selected_reset_channel": channel,
                    "selected_mask": 1 if channel == "RX" else 2,
                })
                if attempt == 2854:
                    snapshot["operation_index"] = attempt - 1101
                BENCH.validate_boundary_dual_reset_snapshot(
                    snapshot, reset_order=order, current_start_attempt=attempt)

            completed = ["trial:0", "boundary_snapshot:1755", "boundary_reset:1",
                         "boundary_reset:2", "boundary_internal_canary",
                         "boundary_snapshot:2854", "trial:1"]
            BENCH.validate_boundary_dual_reset_event_order(completed)
            BENCH.validate_boundary_dual_reset_event_order(
                completed[:-1] + ["boundary_dual_reset_timeout:2854"],
                timed_out_attempt=2854)
            canary_failed = completed[:5]
            BENCH.validate_boundary_dual_reset_event_order(canary_failed, canary_failed=True)
            with self.assertRaisesRegex(ValueError, "event order"):
                BENCH.validate_boundary_dual_reset_event_order(
                    ["trial:0", "boundary_snapshot:1755", "boundary_reset:2",
                     "boundary_reset:1", "boundary_internal_canary"], canary_failed=True)

    def test_v42_ordered_profile_uses_pinned_v36_patch_and_command_tokens(self):
        manifest_path = ROOT / "specimens" / "s3-psram-probe" / "patches" / BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_NAME
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        build = {
            "gdma_instrumentation_variant": BENCH.BOUNDARY_DUAL_RESET_ORDER_GDMA_VARIANT,
            "gdma_instrumentation_base_commit": manifest["base_commit"],
            "gdma_instrumentation_patch_sha256": manifest["patch_sha256"],
            "gdma_instrumentation_patch_file": manifest["patch_file"],
            "gdma_instrumentation_source_sha256": manifest["patched_files_sha256_lf_normalized"],
        }
        BENCH.validate_gdma_patch_identity(
            build, manifest,
            expected_variant=BENCH.BOUNDARY_DUAL_RESET_ORDER_GDMA_VARIANT,
            expected_manifest_variant=BENCH.SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT)
        source = (ROOT / "specimens" / "s3-psram-probe" / "main" / "copy_benchmark.c").read_text(encoding="utf-8")
        self.assertIn("FRAMEGAP8SRC1DRXTX", source)
        self.assertIn("FRAMEGAP8SRC1DTXRX", source)
        self.assertIn(r'\"reset_sequence_order\":\"%s\",\"reset_sequence_step\":%u', source)

    def test_v43_extended_dual_reset_epoch_is_bounded_and_reproducible(self):
        profile = BENCH.FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL_PROFILE
        options = dict(
            driver_instrumentation=True, raw_status_instrumentation=True,
            freeze_frame_instrumentation=True, rx_null_extmem_status_instrumentation=True,
            boundary_selective_reset_control_instrumentation=True,
            boundary_state_snapshot_control_instrumentation=True,
            boundary_dual_reset_order_control_instrumentation=True)
        self.assertEqual(BENCH.validate_build_profile(
            profile, "phasecycle-gap32-source1-rotate8-1084", **options), profile)
        metrics = BENCH.phasecycle_gap_interval_metrics(5920)
        self.assertEqual(metrics["operations"], 5920)
        self.assertEqual(metrics["full_mapping_cycles"], 5)
        self.assertEqual(metrics["partial_cycle_operations"], 425)
        self.assertEqual(5920 - 655, BENCH.BOUNDARY_DUAL_RESET_POST_CANARY_OPERATIONS)

        setup = valid_reset_interval_setup(5920)
        setup.update({
            "trials": BENCH.SELECTIVE_CHANNELRESET_TRIALS,
            "reset_mode": "BOUNDARY_DUAL_ORDER",
            "reset_sequence_order": "TX-RX",
            "reset_events_planned": 2,
            "boundary_reset_attempt": 1755,
            "boundary_reset_completed_copies": 1754,
            "boundary_internal_canary_bytes": BENCH.FRAME_BYTES,
            "boundary_internal_canary_reset_api_calls": 2,
            "global_boundary_attempts": [1755, 2854],
        })
        BENCH.validate_setup(
            setup, "phasecycle-gap32-source1-rotate8-1084", destination_origin_mod32=24,
            selected_reset_channel="TX", boundary_selective_reset_control=True,
            boundary_dual_reset_order_control=True, boundary_dual_reset_order="TX-RX",
            boundary_dual_reset_extended_epoch=True)

        prefix = ["trial:0", "boundary_snapshot:1755", "boundary_reset:1",
                  "boundary_reset:2", "boundary_internal_canary"]
        for attempt in (1756, 1757, 2853, 2854, 4000, 7020):
            order = [*prefix]
            if attempt >= 2854:
                order.append("boundary_snapshot:2854")
            order.append(f"boundary_dual_reset_timeout:{attempt}")
            BENCH.validate_boundary_dual_reset_event_order(
                order, timed_out_attempt=attempt, extended_epoch=True)
        with self.assertRaisesRegex(ValueError, "registered mapped-operation boundaries"):
            BENCH.validate_boundary_dual_reset_event_order(
                [*prefix, "boundary_dual_reset_timeout:7021"],
                timed_out_attempt=7021, extended_epoch=True)

        source = (ROOT / "specimens" / "s3-psram-probe" / "main" / "copy_benchmark.c").read_text(encoding="utf-8")
        self.assertIn("#define MAX_OPS 6144u", source)
        self.assertIn("#define MAX_HEAP_SAMPLES 50u", source)
        self.assertIn("FRAMEGAP8SRC1E5920RXTX", source)
        self.assertIn("FRAMEGAP8SRC1E5920TXRX", source)


if __name__ == "__main__":
    unittest.main()
