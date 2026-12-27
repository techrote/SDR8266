"""Independent layout and content oracle for the v4.22-v4.28 op-651 prefix tests."""

from __future__ import annotations

from dataclasses import dataclass
import re
import zlib


FULL_FRAME_COUNT = 1098
FRAME_BYTES = 1052
SOURCE_PERIOD = 67_328
PREFIX_OPERATION_COUNT = 653
PREFIX_LAST_OPERATION = PREFIX_OPERATION_COUNT - 1
BASELINE_OPERATION_COUNT = FULL_FRAME_COUNT + 1
ALLOWED_TUPLES = {(84, 1084, 0), (84, 1085, 4)}
FIXED_TARGET_ADDRESS = 0x3C0DE4FC
FIXED_TARGET_CAPACITY_BYTES = 1_197_432
FIXED_TARGET_TUPLES = {
    (5076, 1084, 0),
    (740, 1084, 4),
    (4424, 1085, 0),
    (84, 1085, 4),
}
MATCHED_PREDECESSOR_TUPLES = {
    (5076, 1084, 0, 0),
    (740, 1084, 4, 0),
    (4424, 1085, 0, 1),
    (84, 1085, 4, 1),
}
LOCAL_HISTORY_ORDER_TUPLE = (5068, 1084, 0, 0)
HISTORY_WINDOW_RELOCATION_TUPLE = (5068, 1084, 0, 0)


@dataclass(frozen=True)
class CacheSplit:
    head: int
    body: int
    tail: int

    def as_list(self) -> list[int]:
        return [self.head, self.body, self.tail]


@dataclass(frozen=True)
class Op651Layout:
    mapped_base: int
    bias: int
    op651_address: int
    op652_address: int
    op651_split: CacheSplit
    op652_split: CacheSplit
    gap_before_op652: int
    history_order: str | None = None


def split_geometry(address: int, length: int = FRAME_BYTES, cache_line: int = 32) -> CacheSplit:
    if address < 0 or length <= 0 or cache_line <= 0:
        raise ValueError("address, transfer length, and cache line must be positive")
    phase = address % cache_line
    head = 0 if phase == 0 else min(cache_line - phase, length)
    body = ((length - head) // cache_line) * cache_line
    return CacheSplit(head, body, length - head - body)


def validate_cell(shift: int, stride: int, pre_rotation: int, bias: int,
                  *, fixed_target: bool = False,
                  matched_predecessor: bool = False,
                  history_order: str | None = None) -> None:
    if type(shift) is not int or type(stride) is not int or type(pre_rotation) is not int or type(bias) is not int:
        raise ValueError("operation-651 cell values must be integers")
    cell = (shift, stride, pre_rotation)
    if history_order is not None:
        if history_order in {"grouped", "alternating"}:
            expected_tuple = LOCAL_HISTORY_ORDER_TUPLE
        elif history_order in {"early", "late", "head"}:
            expected_tuple = HISTORY_WINDOW_RELOCATION_TUPLE
        else:
            raise ValueError("history schedule must be grouped/alternating (v4.26), early/late (v4.27), or head (v4.28)")
        if (shift, stride, pre_rotation, bias) != expected_tuple:
            raise ValueError("local history controls accept only 5068/1084/0 with bias zero")
    elif matched_predecessor:
        if (shift, stride, pre_rotation, bias) not in MATCHED_PREDECESSOR_TUPLES:
            raise ValueError("matched-predecessor control accepts only its four preregistered tuples")
    elif fixed_target:
        if cell not in FIXED_TARGET_TUPLES:
            raise ValueError("fixed-target control accepts only the four preregistered stride/rotation tuples")
        if bias != 0:
            raise ValueError("fixed-target control requires operation-651 bias zero")
    else:
        if cell not in ALLOWED_TUPLES:
            raise ValueError("operation-651 prefix control accepts only the two preregistered tuples")
        allowed_biases = {0, -1} if stride == 1084 else {0, 1}
        if bias not in allowed_biases:
            raise ValueError("operation-651 bias is not preregistered for this tuple")


def layout_for_base(mapped_base: int, shift: int, stride: int,
                    pre_rotation: int, bias: int, *,
                    fixed_target: bool = False,
                    matched_predecessor: bool = False,
                    history_order: str | None = None,
                    fixed_target_address: int = FIXED_TARGET_ADDRESS) -> Op651Layout:
    validate_cell(shift, stride, pre_rotation, bias,
                  fixed_target=fixed_target,
                  matched_predecessor=matched_predecessor,
                  history_order=history_order)
    if type(mapped_base) is not int or not 0x3C000000 <= mapped_base <= 0x3FFFFFFF:
        raise ValueError("mapped base must be a 32-bit ESP32-S3 external-memory address")
    slot651 = (651 + pre_rotation) % FULL_FRAME_COUNT
    slot652 = (652 + pre_rotation) % FULL_FRAME_COUNT
    address651 = mapped_base + slot651 * stride + _history_extra_before_slot(slot651, history_order) + bias
    address652 = mapped_base + slot652 * stride + _history_extra_before_slot(slot652, history_order)
    gap = address652 - (address651 + FRAME_BYTES)
    if gap < 0 or address651 < mapped_base or address652 + FRAME_BYTES > mapped_base + FULL_FRAME_COUNT * stride:
        raise ValueError("operation-651 intervention overlaps a neighboring write or exceeds the epoch span")
    layout = Op651Layout(
        mapped_base=mapped_base,
        bias=bias,
        op651_address=address651,
        op652_address=address652,
        op651_split=split_geometry(address651),
        op652_split=split_geometry(address652),
        gap_before_op652=gap,
        history_order=history_order,
    )
    if layout.op652_address % 32 != 28 or layout.op652_split.as_list() != [4, 1024, 24]:
        raise ValueError("the preregistered target operation 652 must retain its measured phase-28 split")
    if (fixed_target or matched_predecessor) and layout.op652_address != fixed_target_address:
        raise ValueError(
            f"operation 652 moved from fixed target 0x{fixed_target_address:08x} "
            f"to 0x{layout.op652_address:08x}"
        )
    return layout


def sample_byte(offset: int) -> int:
    word = offset & 0xFFFFFFFF
    return (word * 73 + (word >> 3) * 19 + 0x5A) & 0xFF


def expected_prefix_crc32() -> str:
    crc = 0
    for operation in range(PREFIX_OPERATION_COUNT):
        source_offset = (operation * FRAME_BYTES) % SOURCE_PERIOD
        frame = bytes(sample_byte(source_offset + index) for index in range(FRAME_BYTES))
        crc = zlib.crc32(frame, crc)
    return f"{crc & 0xFFFFFFFF:08X}"


def expected_baseline_crc32() -> str:
    crc = 0
    for operation in range(FULL_FRAME_COUNT):
        source_offset = (operation * FRAME_BYTES) % SOURCE_PERIOD
        frame = bytes(sample_byte(source_offset + index) for index in range(FRAME_BYTES))
        crc = zlib.crc32(frame, crc)
    tail_offset = (FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD
    tail = bytes(sample_byte(tail_offset + index) for index in range(908))
    crc = zlib.crc32(tail, crc)
    return f"{crc & 0xFFFFFFFF:08X}"


def expected_host_go_command(layout: Op651Layout) -> str:
    history = f"history={layout.history_order} " if layout.history_order else ""
    return (
        f"OP651GO {history}bias={layout.bias} base=0x{layout.mapped_base:08x} "
        f"op651=0x{layout.op651_address:08x} op652=0x{layout.op652_address:08x} "
        f"split651={layout.op651_split.head}/{layout.op651_split.body}/{layout.op651_split.tail} "
        f"split652={layout.op652_split.head}/{layout.op652_split.body}/{layout.op652_split.tail} "
        f"gap={layout.gap_before_op652}"
    )


def validate_layout_event(record: dict, *, shift: int, stride: int,
                          pre_rotation: int, bias: int,
                          fixed_target: bool = False,
                          matched_predecessor: bool = False,
                          history_order: str | None = None,
                          fixed_target_address: int = FIXED_TARGET_ADDRESS) -> Op651Layout:
    """Validate the device's live allocation address before authorizing DMA."""
    validate_cell(shift, stride, pre_rotation, bias,
                  fixed_target=fixed_target,
                  matched_predecessor=matched_predecessor,
                  history_order=history_order)
    base_text = record.get("mapped_base_address")
    if not isinstance(base_text, str) or not base_text.startswith("0x"):
        raise ValueError("operation-651 layout lacks a hexadecimal mapped base address")
    try:
        mapped_base = int(base_text, 16)
    except ValueError as error:
        raise ValueError("operation-651 layout has an invalid mapped base address") from error
    layout = layout_for_base(mapped_base, shift, stride, pre_rotation, bias,
                             fixed_target=fixed_target,
                             matched_predecessor=matched_predecessor,
                             history_order=history_order,
                             fixed_target_address=fixed_target_address)
    expected = {
        "type": "op651_layout",
        "mapped_base_address": f"0x{mapped_base:08x}",
        "destination_base_shift_bytes": shift,
        "destination_stride_bytes": stride,
        "pre_boundary_rotation": pre_rotation,
        "operation_651_bias_bytes": bias,
        "operation_651_address": f"0x{layout.op651_address:08x}",
        "operation_652_address": f"0x{layout.op652_address:08x}",
        "operation_651_rx_split": layout.op651_split.as_list(),
        "operation_652_rx_split": layout.op652_split.as_list(),
        "gap_before_operation_652_bytes": layout.gap_before_op652,
        "host_ack_required": True,
        "radio_initialized": False,
    }
    if history_order is not None:
        expected["history_order"] = history_order
    for key, value in expected.items():
        if type(record.get(key)) is not type(value) or record[key] != value:
            raise ValueError(f"operation-651 layout {key}: expected {value!r}, received {record.get(key)!r}")
    return layout


def validate_prefix_setup(record: dict, *, shift: int, stride: int,
                          pre_rotation: int, bias: int,
                          fixed_target: bool = False,
                          matched_predecessor: bool = False,
                          history_order: str | None = None) -> int:
    """Validate the radio-off, pre-DMA prefix setup and return its live base."""
    validate_cell(shift, stride, pre_rotation, bias,
                  fixed_target=fixed_target,
                  matched_predecessor=matched_predecessor,
                  history_order=history_order)
    allocation_bytes = (FIXED_TARGET_CAPACITY_BYTES
                        if fixed_target or matched_predecessor else 1_192_443)
    expected = {
        "type": "setup",
        "mode": "frame_phasecycle_gap_source1_rotate8_destination",
        "trials": 2,
        "bytes": PREFIX_OPERATION_COUNT * FRAME_BYTES,
        "operations": PREFIX_OPERATION_COUNT,
        "destination_bytes": 1_192_238,
        "destination_stride_bytes": stride,
        "destination_origin_mod32": 24,
        "destination_prefix_canary_bytes": 56,
        "destination_prefix_guard_bytes": 32,
        "destination_prefix_alignment_padding_bytes": 24,
        "destination_trailing_guard_bytes": 32,
        "destination_allocation_bytes": allocation_bytes,
        "source_period_bytes": SOURCE_PERIOD,
        "radio_initialized": False,
        "runtime_destination_stride_rotation_control": True,
        "destination_base_shift_bytes": shift,
        "trial0_destination_stride_bytes": 1084,
        "pre_boundary_destination_rotation": pre_rotation,
        "post_reset_destination_rotation": 3,
        "post_reset_destination_rotation_start_operation": 655,
        "destination_rotation_scope": "runtime_pre_boundary_and_post_reset",
        "destination_allocation_capacity_bytes": allocation_bytes,
        "trial0_logical_destination_span_bytes": FULL_FRAME_COUNT * 1084 + 908,
        "mapped_trial1_logical_destination_span_bytes": FULL_FRAME_COUNT * stride + 908,
        "op651_prefix_crossover": True,
        "baseline_operations": BASELINE_OPERATION_COUNT,
        "mapped_prefix_operations": PREFIX_OPERATION_COUNT,
        "operation_651_bias_bytes": bias,
        "reset_events_planned": 0,
        "global_mapped_attempt_range": [1100, 1752],
        "next_boundary_start_attempt": 1755,
        "boundary_reached": False,
        "frame_dma_backlog": 4,
        "batch_dma_install_us": 0,
    }
    for key, value in expected.items():
        if type(record.get(key)) is not type(value) or record[key] != value:
            raise ValueError(f"operation-651 setup {key}: expected {value!r}, received {record.get(key)!r}")
    for key in ("state_bytes", "frame_dma_install_us", "internal_free_after_dma_install",
                "psram_largest_after_alloc"):
        if type(record.get(key)) is not int or record[key] <= 0:
            raise ValueError(f"operation-651 setup {key} must be a positive integer")
    base_text = record.get("mapped_trial_1_destination_base_address")
    if not isinstance(base_text, str) or not re.fullmatch(r"0x[0-9a-fA-F]{8}", base_text):
        raise ValueError("operation-651 setup lacks its live ESP32-S3 mapped base address")
    mapped_base = int(base_text, 16)
    if mapped_base % 32 != (24 + shift) % 32:
        raise ValueError("operation-651 live base disagrees with its origin and mapped shift")
    if record.get("mapped_trial_1_destination_base_phase_mod32") != mapped_base % 32:
        raise ValueError("operation-651 setup reports an inconsistent mapped base phase")
    return mapped_base


def validate_prefix_baseline_trial(record: dict) -> None:
    expected_crc = expected_baseline_crc32()
    expected = {
        "type": "trial",
        "trial": 0,
        "result": "PASS",
        "operations": BASELINE_OPERATION_COUNT,
        "dma_operations": BASELINE_OPERATION_COUNT,
        "bytes": FULL_FRAME_COUNT * FRAME_BYTES + 908,
        "destination_stride_bytes": 1084,
        "destination_rotation_before_boundary": 0,
        "destination_base_shift_bytes": 0,
        "data_errors": 0,
        "guards_ok": True,
        "application_callbacks": BASELINE_OPERATION_COUNT,
        "semaphore_give_failures": 0,
        "radio_initialized": False,
    }
    for key, value in expected.items():
        if type(record.get(key)) is not type(value) or record[key] != value:
            raise ValueError(f"operation-651 baseline {key}: expected {value!r}, received {record.get(key)!r}")
    if record.get("expected_crc32") != expected_crc or record.get("actual_crc32") != expected_crc:
        raise ValueError("operation-651 baseline CRC differs from the independent deterministic oracle")


def validate_host_ack_event(record: dict, command: str) -> None:
    expected = {
        "type": "op651_ack",
        "command": command,
        "verified": True,
        "radio_initialized": False,
    }
    for key, value in expected.items():
        if type(record.get(key)) is not type(value) or record[key] != value:
            raise ValueError(f"operation-651 host-ack {key}: expected {value!r}, received {record.get(key)!r}")


def verify_prefix_trial(record: dict, *, shift: int, stride: int,
                        pre_rotation: int, bias: int,
                        fixed_target: bool = False,
                        matched_predecessor: bool = False,
                        history_order: str | None = None,
                        runtime_history_window_crossover: bool = False) -> None:
    """Require a real 653-copy, checked prefix; never promote it to a full epoch."""
    validate_cell(shift, stride, pre_rotation, bias,
                  fixed_target=fixed_target,
                  matched_predecessor=matched_predecessor,
                  history_order=history_order)
    expected_bytes = PREFIX_OPERATION_COUNT * FRAME_BYTES
    crc = expected_prefix_crc32()
    expected = {
        "type": "trial",
        "trial": 1,
        "result": "PASS",
        "operations": PREFIX_OPERATION_COUNT,
        "dma_operations": PREFIX_OPERATION_COUNT,
        "bytes": expected_bytes,
        "verified_prefix": True,
        "verified_through_operation_index": PREFIX_LAST_OPERATION,
        "complete_mapped_epoch": False,
        "operation_651_bias_bytes": bias,
        "destination_stride_bytes": stride,
        "destination_base_shift_bytes": shift,
        "destination_rotation_before_boundary": pre_rotation,
        "planned_destination_rotation_after_boundary": 3,
        "destination_mapping": ("runtime_op651_three_window_verified_prefix"
                                if runtime_history_window_crossover else
                                ("runtime_op651_head_pitch_window_verified_prefix"
                                 if history_order == "head" else
                                 ("runtime_op651_local_history_order_verified_prefix"
                                  if history_order is not None else
                                  "runtime_op651_one_byte_crossover_verified_prefix"))),
        "expected_crc32": crc,
        "actual_crc32": crc,
        "data_errors": 0,
        "guards_ok": True,
        "prefix_canary_errors": 0,
        "trailing_canary_errors": 0,
        "application_callbacks": BASELINE_OPERATION_COUNT + PREFIX_OPERATION_COUNT,
        "semaphore_give_failures": 0,
        "boundary_reached": False,
        "boundary_reset_calls": 0,
        "boundary_canary_count": 0,
        "radio_initialized": False,
    }
    for key, value in expected.items():
        if type(record.get(key)) is not type(value) or record[key] != value:
            raise ValueError(f"operation-651 prefix trial {key}: expected {value!r}, received {record.get(key)!r}")
    if history_order is not None and record.get("history_order") != history_order:
        raise ValueError("operation-651 prefix trial history order differs from the selected local history")


def _history_extra_before_slot(slot: int, history_order: str | None) -> int:
    if history_order is None:
        return 0
    if history_order in {"early", "late", "head"}:
        first = 0 if history_order == "head" else (100 if history_order == "early" else 620)
        return max(0, min(slot, first + 16) - (first + 8))
    end = min(slot, 636)
    if history_order == "grouped":
        return max(0, min(end, 636) - 628)
    return sum(1 for step in range(620, end) if (step - 620) & 1)

