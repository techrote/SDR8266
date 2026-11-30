#!/usr/bin/env python3
"""Offline rehearsal of the cross-family IQS/source schedule.

This consumes an existing COM16 IQS1 artifact and receipt, validates their
framing and terminal counters, then replays the draft COM24 protocol against a
mock endpoint on one simulated monotonic clock. It has no serial dependency
and cannot enumerate or access physical devices.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[5]
PLAN_DIR = Path(__file__).resolve().parents[1]
FIXTURE = (
    ROOT
    / "evidence/physical/auxiliary/s3-rabbit-hole-20261130/rate-sweep/"
    / "com16-iqs-8b_125ksps_baud2000000.iqs"
)
FIXTURE_RECEIPT = (
    FIXTURE.parent / "com16-iqs-baud2000000-experiment.json"
)
IQS_HEADER = struct.Struct("<4sIQHBBHBB")
U32 = struct.Struct("<I")
REPORT_FIELDS = (
    "status detail units pairs elapsed_us late_max work_max frames drops "
    "abandoned ffts stopped_by_host"
).split()


@dataclass(frozen=True)
class Frame:
    offset: int
    size: int
    sequence: int
    sample_index: int
    count: int
    bits: int
    flags: int
    decimation: int
    gain: int
    shift: int
    crc_ok: bool


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def parse_frames(data: bytes) -> list[Frame]:
    frames: list[Frame] = []
    cursor = 0
    while cursor < len(data):
        offset = cursor
        if len(data) - cursor < IQS_HEADER.size:
            raise ValueError(f"truncated IQS1 header at byte {cursor}")
        header = data[cursor : cursor + IQS_HEADER.size]
        magic, seq, index, count, bits, flags, decimation, gain, shift = IQS_HEADER.unpack(header)
        if magic != b"IQS1" or count == 0 or bits not in (4, 8, 16):
            raise ValueError(f"invalid IQS1 header at byte {cursor}: {header.hex()}")
        payload_size = count if bits == 4 else count * 2 if bits == 8 else count * 4
        frame_size = IQS_HEADER.size + payload_size + U32.size
        if len(data) - cursor < frame_size:
            raise ValueError(f"truncated IQS1 frame at byte {cursor}")
        payload_start = cursor + IQS_HEADER.size
        payload_end = payload_start + payload_size
        payload = data[payload_start:payload_end]
        expected_crc = U32.unpack_from(data, payload_end)[0]
        actual_crc = zlib.crc32(header + payload) & 0xFFFFFFFF
        frames.append(
            Frame(
                offset=offset,
                size=frame_size,
                sequence=seq,
                sample_index=index,
                count=count,
                bits=bits,
                flags=flags,
                decimation=decimation,
                gain=gain,
                shift=shift,
                crc_ok=expected_crc == actual_crc,
            )
        )
        cursor += frame_size
    return frames


def validate_stream(
    frames: list[Frame], receipt: dict[str, Any], *, require_exact_receipt: bool
) -> dict[str, Any]:
    errors: list[str] = []
    crc_errors = sum(not frame.crc_ok for frame in frames)
    sequence_gaps = sum(
        right.sequence != left.sequence + 1 for left, right in zip(frames, frames[1:])
    )
    sample_gaps = sum(
        right.sample_index != left.sample_index + left.count
        for left, right in zip(frames, frames[1:])
    )
    gap_flags = sum(bool(frame.flags & 1) for frame in frames)
    drop_flags = sum(bool(frame.flags & 2) for frame in frames)
    wrong_config = sum(
        frame.bits != 8 or frame.decimation != 128 or frame.shift != 7
        for frame in frames
    )
    if crc_errors:
        errors.append("iqs_crc_error")
    if sequence_gaps:
        errors.append("iqs_sequence_gap")
    if sample_gaps:
        errors.append("iqs_sample_index_gap")
    if gap_flags:
        errors.append("iqs_gap_flag")
    if drop_flags:
        errors.append("iqs_drop_flag")
    if wrong_config:
        errors.append("iqs_frame_configuration_mismatch")

    report = receipt["iqs_stream"]["device_report"]
    reconstructed_line = "IQSEND " + " ".join(str(report[name]) for name in REPORT_FIELDS)
    parsed_report = dict(zip(REPORT_FIELDS, map(int, reconstructed_line.split()[1:])))
    if parsed_report["status"] != 0:
        errors.append("device_terminal_status_nonzero")
    if parsed_report["frames"] != len(frames):
        errors.append("device_terminal_frame_count_mismatch")
    if parsed_report["drops"] or parsed_report["abandoned"] or parsed_report["stopped_by_host"]:
        errors.append("device_terminal_drop_or_abort_counter_nonzero")
    if require_exact_receipt:
        expected_frames = receipt["iqs_stream"]["frames_received"]
        expected_pairs = receipt["iqs_stream"]["samples_received"]
        if len(frames) != expected_frames:
            errors.append("receipt_frame_count_mismatch")
        if sum(frame.count for frame in frames) != expected_pairs:
            errors.append("receipt_sample_count_mismatch")

    return {
        "valid": not errors,
        "errors": errors,
        "frame_count": len(frames),
        "complex_pairs": sum(frame.count for frame in frames),
        "first_sequence": frames[0].sequence if frames else None,
        "last_sequence": frames[-1].sequence if frames else None,
        "first_sample_index": frames[0].sample_index if frames else None,
        "last_sample_index": (
            frames[-1].sample_index + frames[-1].count - 1 if frames else None
        ),
        "crc_errors": crc_errors,
        "sequence_gap_events": sequence_gaps,
        "sample_index_gap_events": sample_gaps,
        "gap_flag_frames": gap_flags,
        "drop_flag_frames": drop_flags,
        "configuration_mismatch_frames": wrong_config,
        "terminal_report": {
            "source": receipt["iqs_stream"].get(
                "terminal_report_source",
                "existing physical run JSON receipt; raw IQSEND line was not retained",
            ),
            "reconstructed_line": reconstructed_line,
            "parsed_status": parsed_report["status"],
            "parsed_frames": parsed_report["frames"],
            "parsed_drops": parsed_report["drops"],
            "parsed_abandoned": parsed_report["abandoned"],
            "parsed_stopped_by_host": parsed_report["stopped_by_host"],
        },
    }


def mutate_frame(data: bytes, frame_index: int, *, crc: bool = False, gap: bool = False) -> bytes:
    changed = bytearray(data)
    frames = parse_frames(data)
    frame = frames[frame_index]
    if crc:
        changed[frame.offset + frame.size - 1] ^= 1
    if gap:
        sequence_offset = frame.offset + 4
        struct.pack_into("<I", changed, sequence_offset, frame.sequence + 2)
        payload_end = frame.offset + frame.size - U32.size
        crc_value = zlib.crc32(changed[frame.offset:payload_end]) & 0xFFFFFFFF
        U32.pack_into(changed, payload_end, crc_value)
    return bytes(changed)


class SimClock:
    """One deterministic monotonic clock shared by frames and source commands."""

    def __init__(self, frames: list[Frame], total_bytes: int, wall_ms: float):
        self.now_ms = 0.0
        self.frames = frames
        self.next_frame = 0
        self.frame_times: list[float] = []
        cumulative = 0
        for frame in frames:
            cumulative += frame.size
            self.frame_times.append(cumulative / total_bytes * wall_ms)
        self.received: list[Frame] = []
        self.receipt_times: list[float] = []

    def pump_until(self, target_ms: float) -> None:
        while self.next_frame < len(self.frames) and self.frame_times[self.next_frame] <= target_ms:
            self.received.append(self.frames[self.next_frame])
            self.receipt_times.append(self.frame_times[self.next_frame])
            self.next_frame += 1
        self.now_ms = max(self.now_ms, target_ms)


def wire_ms(byte_count: int, baud: int) -> float:
    return byte_count * 10_000.0 / baud


def extend_fixture(data: bytes, frames: list[Frame], target_pairs: int) -> bytes:
    """Append synthetic, correctly framed IQS1 records to exercise a longer window."""
    current_pairs = sum(frame.count for frame in frames)
    if not frames or current_pairs >= target_pairs:
        return data
    last = frames[-1]
    payload_start = last.offset + IQS_HEADER.size
    payload_end = last.offset + last.size - U32.size
    template = data[payload_start:payload_end]
    out = bytearray(data)
    sequence = last.sequence + 1
    sample_index = last.sample_index + last.count
    while current_pairs < target_pairs:
        count = min(512, target_pairs - current_pairs)
        payload_len = count * 2
        repeats = (payload_len + len(template) - 1) // len(template)
        payload = (template * repeats)[:payload_len]
        header = IQS_HEADER.pack(
            b"IQS1", sequence, sample_index, count, 8, 0, 128, last.gain, 7
        )
        crc = U32.pack(zlib.crc32(header + payload) & 0xFFFFFFFF)
        out.extend(header)
        out.extend(payload)
        out.extend(crc)
        current_pairs += count
        sample_index += count
        sequence += 1
    return bytes(out)


def make_synthetic_window(
    data: bytes,
    frames: list[Frame],
    receipt: dict[str, Any],
    duration_ms: int,
) -> tuple[bytes, list[Frame], dict[str, Any], float]:
    """Build a labeled parser fixture extension; no synthetic part is physical data."""
    output_rate = receipt["iqs_stream"]["output_rate_hz"]
    target_pairs = output_rate * duration_ms // 1000
    extended_data = extend_fixture(data, frames, target_pairs)
    extended_frames = parse_frames(extended_data)
    extended_receipt = json.loads(json.dumps(receipt))
    stream = extended_receipt["iqs_stream"]
    old_duration = stream["duration_ms"]
    stream["duration_ms"] = duration_ms
    stream["samples_received"] = sum(frame.count for frame in extended_frames)
    stream["frames_received"] = len(extended_frames)
    stream["first_sample_index"] = extended_frames[0].sample_index
    stream["last_sample_index"] = (
        extended_frames[-1].sample_index + extended_frames[-1].count - 1
    )
    report = stream["device_report"]
    report["frames"] = len(extended_frames)
    report["pairs"] = receipt["iqs_stream"]["input_rate_hz"] * duration_ms // 1000
    report["elapsed_us"] = duration_ms * 1000
    report["units"] = round(report["units"] * duration_ms / old_duration)
    stream["artifact_sha256"] = sha256(extended_data)
    stream["terminal_report_source"] = (
        "synthetic terminal counters generated for parser rehearsal; not a physical IQSEND report"
    )
    measured_goodput = len(data) / (
        receipt["iqs_stream"]["host_stream_wall_seconds"]
    )
    modeled_wall_ms = len(extended_data) / measured_goodput * 1000.0
    return extended_data, extended_frames, extended_receipt, modeled_wall_ms


def reader_integrity_error(frames: list[Frame]) -> str | None:
    for index, frame in enumerate(frames):
        if not frame.crc_ok:
            return f"crc_error_frame_{index}"
        if frame.flags & 1:
            return f"gap_flag_frame_{index}"
        if frame.flags & 2:
            return f"drop_flag_frame_{index}"
        if index:
            previous = frames[index - 1]
            if frame.sequence != previous.sequence + 1:
                return f"sequence_gap_before_frame_{index}"
            if frame.sample_index != previous.sample_index + previous.count:
                return f"sample_index_gap_before_frame_{index}"
    return None


def no_start_after_estop(commands: list[dict[str, Any]]) -> bool:
    try:
        estop_index = next(
            index for index, event in enumerate(commands) if event.get("command") == "TX_ESTOP"
        )
    except StopIteration:
        return False
    return not any(
        event.get("command") == "TX_START" for event in commands[estop_index + 1 :]
    )


class MockSource:
    def __init__(self, clock: SimClock, timing: dict[str, Any], fault: str | None = None):
        self.clock = clock
        self.timing = timing
        self.fault = fault
        self.starts = 0
        self.potential_bounded_starts = 0
        self.arm_command_writes = 0
        self.start_command_writes = 0
        self.estop_count = 0
        self.commands: list[dict[str, Any]] = []
        self.safe_off = True
        self.armed = False
        self.gate_active = False
        self.abort_latched = False

    def command(self, name: str, duration_ms: float, *, starts_tx: bool = False) -> bool:
        start = self.clock.now_ms
        if starts_tx and self.abort_latched:
            self.commands.append(
                {"command": name, "send_ms": round(start, 6), "result": "BLOCKED_ABORT_LATCH"}
            )
            return False
        if name == "TX_ARM" and self.fault == "TX_ARM_ACK_LOST":
            self.arm_command_writes += 1
            self.armed = True
            self.safe_off = False
            timeout_ms = self.timing["arm_ack_timeout_ms"]
            self.clock.pump_until(start + timeout_ms)
            self.commands.append(
                {
                    "command": name,
                    "send_ms": round(start, 6),
                    "command_written": True,
                    "ack_result": "TIMEOUT",
                    "ack_timeout_ms": timeout_ms,
                    "radio_may_be_armed": True,
                    "gate_active": False,
                }
            )
            self.emergency_stop("arm_ack_lost_no_start")
            return False
        if starts_tx and self.fault == "TX_START_ACK_LOST":
            self.start_command_writes += 1
            self.potential_bounded_starts += 1
            self.armed = True
            self.gate_active = True
            self.safe_off = False
            pulse_start = start
            timeout_ms = self.timing["start_ack_timeout_ms"]
            self.clock.pump_until(start + timeout_ms)
            self.commands.append(
                {
                    "command": name,
                    "send_ms": round(start, 6),
                    "command_written": True,
                    "ack_result": "TIMEOUT_AMBIGUOUS",
                    "ack_timeout_ms": timeout_ms,
                    "actual_start_count": "unknown",
                    "potential_bounded_start_count": 1,
                    "maximum_pulse_ms": 30,
                }
            )
            self.emergency_stop("start_ack_lost_possible_pulse", pulse_start_ms=pulse_start)
            return False
        if self.fault == name:
            self.commands.append(
                {
                    "command": name,
                    "send_ms": round(start, 6),
                    "command_written": False,
                    "result": "INJECTED_FAILURE_BEFORE_WRITE",
                }
            )
            return False
        if name == "TX_ARM":
            self.arm_command_writes += 1
        if starts_tx:
            self.start_command_writes += 1
        self.clock.pump_until(start + duration_ms)
        self.commands.append(
            {
                "command": name,
                "send_ms": round(start, 6),
                "command_written": True,
                "reply_ms": round(self.clock.now_ms, 6),
            }
        )
        if name == "TX_ARM":
            self.armed = True
            self.safe_off = False
        if starts_tx:
            self.starts += 1
            self.potential_bounded_starts += 1
            self.armed = True
            self.gate_active = True
            self.safe_off = False
        return True

    def emergency_stop(self, reason: str, *, pulse_start_ms: float | None = None) -> None:
        sent_ms = self.clock.now_ms
        self.abort_latched = True
        self.estop_count += 1
        self.commands.append(
            {
                "command": "TX_ESTOP",
                "send_ms": round(sent_ms, 6),
                "reason": reason,
                "command_written": True,
                "immediate_safe_off_action": True,
                "potential_pulse_elapsed_ms": (
                    None if pulse_start_ms is None else round(sent_ms - pulse_start_ms, 6)
                ),
                "potential_pulse_upper_bound_ms": 30 if pulse_start_ms is not None else 0,
            }
        )
        self.gate_active = False
        self.armed = False
        self.safe_off = True
        ack_ms = wire_ms(self.timing["stop_ack_bytes"], self.timing["baud"])
        self.clock.pump_until(self.clock.now_ms + ack_ms)
        self.commands.append(
            {"command": "TX_ESTOP_ACK", "reply_ms": round(self.clock.now_ms, 6), "radio": "off"}
        )
        query_ms = self.timing["gate_query_rtt_ms"]
        self.clock.pump_until(self.clock.now_ms + query_ms)
        self.commands.append(
            {
                "command": "TX_GATE_FINAL_OFF",
                "reply_ms": round(self.clock.now_ms, 6),
                "rtt_ms": query_ms,
                "fields": {
                    "active": 0,
                    "gate": 0,
                    "pulse_index": 0,
                    "remaining_us": 0,
                },
                "verified": self.safe_off and not self.armed and not self.gate_active,
            }
        )

    def advance_with_reader(
        self,
        duration_ms: float,
        integrity_check,
        *,
        stage: str,
        pulse_start_ms: float | None = None,
    ) -> tuple[bool, str | None]:
        target_ms = self.clock.now_ms + duration_ms
        while (
            self.clock.next_frame < len(self.clock.frames)
            and self.clock.frame_times[self.clock.next_frame] <= target_ms
        ):
            self.clock.pump_until(self.clock.frame_times[self.clock.next_frame])
            stream_error = integrity_check()
            if stream_error is not None:
                frame_index = None
                fault_received_ms = None
                try:
                    frame_index = int(stream_error.rsplit("_", 1)[1])
                    fault_received_ms = self.clock.receipt_times[frame_index]
                except ValueError:
                    pass
                except IndexError:
                    pass
                self.commands.append(
                    {
                        "event": "IQS_READER_ERROR_DURING_ACTIVE_WINDOW",
                        "stage": stage,
                        "detected_at_ms": round(self.clock.now_ms, 6),
                        "error": stream_error,
                        "fault_frame_index": frame_index,
                        "fault_frame_received_ms": (
                            None if fault_received_ms is None else round(fault_received_ms, 6)
                        ),
                        "tx_start_already_written": pulse_start_ms is not None,
                    }
                )
                self.emergency_stop(
                    f"iqs_integrity_fault_during_{stage}",
                    pulse_start_ms=pulse_start_ms,
                )
                return False, stream_error
        self.clock.pump_until(target_ms)
        return True, None

    def off_check(self, label: str) -> bool:
        ok = self.safe_off
        rtt = self.timing["gate_query_rtt_ms"]
        self.command(f"{label}:TG_OFF", rtt)
        return ok

    def off_window(self) -> bool:
        if not self.off_check("OFF_PRE"):
            return False
        self.clock.pump_until(self.clock.now_ms + self.timing["off_window_ms"])
        return self.off_check("OFF_POST")

    def bounded_on(
        self,
        live_rtt_ms: float,
        integrity_check,
    ) -> tuple[bool, str]:
        if not self.off_check("ON_PRE"):
            return False, "source_not_off_before_arm"
        arm_command_ms = (
            wire_ms(self.timing["arm_ack_bytes"], self.timing["baud"])
            + self.timing["phy_start_delay_ms"]
        )
        if not self.command("TX_ARM", arm_command_ms, starts_tx=False):
            return False, (
                "arm_ack_lost_after_write_estop_verified"
                if self.fault == "TX_ARM_ACK_LOST"
                else "arm_command_failed_before_start"
            )
        self.commands[-1]["ack_fields"] = {
            "channel": 1,
            "center_mhz": 2412,
            "tone_k": 0,
            "ask_code": 63,
            "apwr_code": 32,
            "radio": "armed",
        }
        stream_error = integrity_check()
        if stream_error is not None:
            try:
                fault_index = int(stream_error.rsplit("_", 1)[1])
                fault_received_ms = self.clock.receipt_times[fault_index]
            except (ValueError, IndexError):
                fault_index = None
                fault_received_ms = None
            arm_command = self.commands[-1]
            self.commands.append(
                {
                    "event": "IQS_READER_ERROR_AFTER_ARM_BEFORE_START",
                    "detected_at_ms": round(self.clock.now_ms, 6),
                    "error": stream_error,
                    "fault_frame_index": fault_index,
                    "fault_frame_received_ms": (
                        None if fault_received_ms is None else round(fault_received_ms, 6)
                    ),
                    "arm_command_send_ms": arm_command.get("send_ms"),
                    "arm_ack_received_ms": arm_command.get("reply_ms"),
                    "fault_arrived_during_arm_response": (
                        fault_received_ms is not None
                        and arm_command.get("send_ms", float("inf"))
                        < fault_received_ms
                        < arm_command.get("reply_ms", float("-inf"))
                    ),
                    "tx_start_written": False,
                }
            )
            self.emergency_stop("iqs_integrity_fault_while_arm_ack_pending")
            return False, "iqs_integrity_during_arm_estop_verified"
        if not self.command("TX_START", wire_ms(self.timing["start_ack_bytes"], self.timing["baud"]), starts_tx=True):
            return False, (
                "start_ack_lost_after_write_possible_bounded_pulse_estop_verified"
                if self.fault == "TX_START_ACK_LOST"
                else "start_command_failed_before_write"
            )
        self.commands[-1]["ack_fields"] = {
            "pulse_ms": 30,
            "sdk_timer_deadline_ms": 100,
            "channel": 1,
            "center_mhz": 2412,
            "tone_k": 0,
            "ask_code": 63,
            "apwr_code": 32,
            "measured_rf_power": False,
        }

        pulse_start = self.clock.now_ms
        live_ok = (
            live_rtt_ms <= 10.0
            and 30.0 - live_rtt_ms >= 20.0
            and not self.fault == "LIVE_TG"
        )
        live_read_ok, live_stream_error = self.advance_with_reader(
            live_rtt_ms,
            integrity_check,
            stage="active_tg_wait",
            pulse_start_ms=pulse_start,
        )
        if not live_read_ok:
            return False, f"iqs_integrity_during_active_tg_wait:{live_stream_error}"
        self.commands.append(
            {
                "command": "TX_GATE_ACTIVE",
                "reply_ms": round(self.clock.now_ms, 6),
                "rtt_ms": live_rtt_ms,
                "fields": {
                    "active": 1,
                    "gate": 1,
                    "pulse_index": 0,
                    "remaining_us": max(0, round((30.0 - live_rtt_ms) * 1000)),
                },
                "valid": live_ok,
            }
        )
        if not live_ok:
            # A real TG check is post-START. At most this one bounded pulse may
            # have begun; no later pulse is permitted after a failed live gate.
            self.emergency_stop("live_gate_check_failed", pulse_start_ms=pulse_start)
            return False, "live_gate_check_failed_after_one_bounded_start"

        pulse_end = pulse_start + 30.0
        pulse_read_ok, pulse_stream_error = self.advance_with_reader(
            max(0.0, pulse_end - self.clock.now_ms),
            integrity_check,
            stage="active_pulse",
            pulse_start_ms=pulse_start,
        )
        if not pulse_read_ok:
            return False, f"iqs_integrity_during_active_pulse:{pulse_stream_error}"
        auto_stop_ms = wire_ms(
            self.timing["automatic_stop_bytes"], self.timing["baud"]
        )
        self.clock.pump_until(self.clock.now_ms + auto_stop_ms)
        self.gate_active = False
        self.armed = False
        self.safe_off = True
        self.commands.append(
            {"command": "TX_STOPPED_AUTO", "reply_ms": round(self.clock.now_ms, 6), "gate_off": True}
        )
        if not self.command("TX_STOP", wire_ms(self.timing["stop_ack_bytes"], self.timing["baud"])):
            return False, "operator_stop_failed"
        if not self.off_check("ON_POST"):
            return False, "source_not_off_after_stop"
        return True, "bounded_pulse_complete"


def simulate(
    *,
    frames: list[Frame],
    receipt: dict[str, Any],
    plan: dict[str, Any],
    total_bytes: int,
    wall_ms: float,
    timing: dict[str, Any],
    source_fault: str | None = None,
    live_tg_rtt_ms: float | None = None,
    pre_start_delay_ms: float = 0.0,
    cutoff_ms: float = 1300.0,
    session_duration_ms: float = 1500.0,
    frame_wall_ms: float | None = None,
) -> dict[str, Any]:
    clock = SimClock(frames, total_bytes, wall_ms)
    source = MockSource(clock, timing, source_fault)
    pair_orders = plan["paired_design"]["randomization"]["pair_order"]
    readiness_frames = 8
    baseline_ms = 100.0
    stream_wall_ms = (
        float(receipt["iqs_stream"]["host_stream_wall_seconds"]) * 1000.0
        if frame_wall_ms is None
        else frame_wall_ms
    )
    timeline = {
        "start_ms": 0.0,
        "iqs_configured": True,
        "ready_at_ms": None,
        "baseline_end_ms": None,
        "projected_operation_end_ms": None,
        "projected_guarded_end_ms": None,
        "operation_end_ms": None,
        "fixture_end_ms": round(stream_wall_ms, 6),
        "session_duration_ms": session_duration_ms,
    }
    reason: str | None = None
    source_starts_before_abort: int | None = None
    clock.pump_until(0.0)
    while len(clock.received) < readiness_frames and clock.next_frame < len(frames):
        clock.pump_until(clock.frame_times[clock.next_frame])
        newly_received = clock.received[-1]
        if not newly_received.crc_ok or newly_received.flags & 3:
            reason = "bad_iqs_integrity_before_readiness"
            break
        if len(clock.received) > 1:
            previous = clock.received[-2]
            if newly_received.sequence != previous.sequence + 1:
                reason = "iqs_sequence_gap_before_readiness"
                break
            if newly_received.sample_index != previous.sample_index + previous.count:
                reason = "iqs_sample_gap_before_readiness"
                break
    if reason is None and len(clock.received) < readiness_frames:
        reason = "fewer_than_8_complete_iqs_frames"
    if reason is None:
        timeline["ready_at_ms"] = round(clock.now_ms, 6)
        # Match the live runner: eight frames and the 100 ms source-off
        # baseline overlap; TX admission waits for both conditions, not an
        # additional 100 ms after the eighth frame.
        clock.pump_until(max(clock.now_ms, baseline_ms))
        timeline["baseline_end_ms"] = round(clock.now_ms, 6)
        if pre_start_delay_ms:
            clock.pump_until(clock.now_ms + pre_start_delay_ms)
        schedule_duration = 0.0
        for pair in pair_orders:
            for condition in pair["order"]:
                schedule_duration += timing["active_event_ms"] if condition == "ON" else timing["off_event_ms"]
            schedule_duration += timing["transition_per_pair_ms"]
        projected_end = clock.now_ms + schedule_duration
        timeline["projected_operation_end_ms"] = round(projected_end, 6)
        timeline["projected_guarded_end_ms"] = round(projected_end + 200.0, 6)
        if projected_end > cutoff_ms or projected_end + 200.0 > session_duration_ms:
            reason = "schedule_and_guard_would_exceed_admission_budget_before_first_start"
        elif not source.safe_off:
            reason = "source_not_safe_off_at_admission"
        else:
            failed_live_case = False
            for pair in pair_orders:
                for condition in pair["order"]:
                    # Pump all due stream data before each controlled source event.
                    clock.pump_until(clock.now_ms)
                    stream_error = reader_integrity_error(clock.received)
                    if stream_error is not None:
                        reason = "iqs_integrity_failure_during_schedule"
                        failed_live_case = True
                        break
                    if condition == "OFF":
                        if not source.off_window():
                            reason = "off_window_safe_state_failure"
                            failed_live_case = True
                            break
                    else:
                        rtt = live_tg_rtt_ms if live_tg_rtt_ms is not None else timing["gate_query_rtt_ms"]
                        ok, detail = source.bounded_on(
                            rtt,
                            integrity_check=lambda: reader_integrity_error(clock.received),
                        )
                        if not ok:
                            reason = detail
                            failed_live_case = True
                            source_starts_before_abort = source.potential_bounded_starts
                            break
                if failed_live_case:
                    break
                clock.pump_until(clock.now_ms + timing["transition_per_pair_ms"])
            timeline["operation_end_ms"] = round(clock.now_ms, 6)
            if reason is None:
                if clock.now_ms > cutoff_ms:
                    reason = "schedule_completed_after_cutoff"
                elif source.starts != len(pair_orders):
                    reason = "unexpected_mock_source_start_count"
        # Continue the single shared clock through the captured stream so all
        # IQS1 frames and the terminal receipt counters get checked.
        clock.pump_until(stream_wall_ms)
    else:
        # Rejected before any mock start; still parse the complete fixture in
        # the separate stream-integrity pass below.
        clock.pump_until(stream_wall_ms)

    stream_check = validate_stream(frames, receipt, require_exact_receipt=True)
    if reason is None and not stream_check["valid"]:
        reason = "full_iqs_stream_or_terminal_report_invalid"
    if source.starts and not source.safe_off:
        reason = reason or "mock_source_not_safe_off_at_completion"
    if reason is None:
        result = "PASS"
    elif source.potential_bounded_starts and source.starts == 0:
        result = "ABORTED_AFTER_POTENTIAL_START"
    elif source.estop_count:
        result = "ABORTED_SAFE_RECOVERY"
    elif source.starts == 0:
        result = "REJECTED"
    else:
        result = "ABORTED_AFTER_BOUNDED_START"
    return {
        "result": result,
        "reason": reason,
        "timeline_ms": timeline,
        "frames_received_before_completion": len(clock.received),
        "stream_check": stream_check,
        "mock_source": {
            "source_starts": source.starts,
            "potential_bounded_starts": source.potential_bounded_starts,
            "arm_command_writes": source.arm_command_writes,
            "start_command_writes": source.start_command_writes,
            "estop_count": source.estop_count,
            "source_starts_before_abort": source_starts_before_abort,
            "safe_off_at_completion": source.safe_off,
            "radio_armed_at_completion": source.armed,
            "gate_active_at_completion": source.gate_active,
            "abort_latched": source.abort_latched,
            "commands": source.commands,
            "physical_rf_transmissions": 0,
        },
        "schedule_cutoff_ms": cutoff_ms,
        "post_start_gate_failure_semantics": (
            "The active TG query is after TX START. A failed live query can only abort later "
            "events after at most one bounded 30 ms pulse may have begun."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=PLAN_DIR / "full-stream-rehearsal.json")
    parser.add_argument(
        "--preregistration",
        type=Path,
        default=PLAN_DIR / "preregistration.json",
        help="plan to rehearse; relative paths are resolved from the repository root",
    )
    args = parser.parse_args()
    data = FIXTURE.read_bytes()
    receipt = json.loads(FIXTURE_RECEIPT.read_text(encoding="utf-8"))
    plan_path = args.preregistration if args.preregistration.is_absolute() else ROOT / args.preregistration
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    preflight = plan["offline_schedule_preflight"]
    wire = preflight["empirical_source_line_lengths_and_wire_time"]
    budget = preflight["budget"]
    baud = preflight["uart_line_rate_baud"]
    timing = {
        "baud": baud,
        "arm_ack_bytes": wire["arm_command_plus_ack_bytes"],
        "start_ack_bytes": wire["start_command_plus_ack_bytes"],
        "stop_ack_bytes": wire["operator_stop_command_plus_ack_bytes"],
        "automatic_stop_bytes": wire["automatic_tx_stopped_line_bytes"],
        "gate_query_rtt_ms": preflight["active_gate_query_rtt_admission_limit_ms"],
        "gate_query_rtt_reference_ms": wire["active_gate_query_rtt_reference_ms"],
        "phy_start_delay_ms": float(budget.get("phy_start_delay_per_arm_ms", 140.0)),
        "arm_ack_timeout_ms": 800.0,
        "start_ack_timeout_ms": 100.0,
        "off_window_ms": plan["paired_design"]["off_window_ms"],
        "transition_per_pair_ms": (
            budget["transition_and_host_command_allowance_ms"] / plan["paired_design"]["pair_count"]
        ),
    }
    active = (
        3 * timing["gate_query_rtt_ms"]
        + wire_ms(timing["arm_ack_bytes"], baud)
        + timing["phy_start_delay_ms"]
        + wire_ms(timing["start_ack_bytes"], baud)
        + plan["source_configuration"]["pulse_duration_ms"]
        + wire_ms(wire["automatic_tx_stopped_line_bytes"], baud)
        + wire_ms(timing["stop_ack_bytes"], baud)
    )
    off = 2 * timing["gate_query_rtt_ms"] + timing["off_window_ms"]
    timing["active_event_ms"] = active
    timing["off_event_ms"] = off

    wall_ms = receipt["iqs_stream"]["host_stream_wall_seconds"] * 1000.0
    frames = parse_frames(data)
    clean = validate_stream(frames, receipt, require_exact_receipt=True)
    baseline = simulate(
        frames=frames,
        receipt=receipt,
        plan=plan,
        total_bytes=len(data),
        wall_ms=wall_ms,
        timing=timing,
    )

    # Extend the existing source-off fixture to the receiver window declared
    # by this plan. The extension is parser/schedule rehearsal data only.
    extended_duration_ms = int(plan["receiver_configuration"]["duration_ms"])
    extended_data, extended_frames, extended_receipt, extended_wall_ms = make_synthetic_window(
        data, frames, receipt, extended_duration_ms
    )
    extended_validation = validate_stream(
        extended_frames, extended_receipt, require_exact_receipt=True
    )
    extended_schedule = simulate(
        frames=extended_frames,
        receipt=extended_receipt,
        plan=plan,
        total_bytes=len(extended_data),
        wall_ms=extended_wall_ms,
        frame_wall_ms=extended_wall_ms,
        timing=timing,
        cutoff_ms=extended_duration_ms - 200.0,
        session_duration_ms=extended_duration_ms,
    )
    pre_start_overrun_delay_ms = max(
        410.0,
        (extended_duration_ms - 200.0)
        - extended_schedule["timeline_ms"]["projected_operation_end_ms"]
        + 1.0,
    )

    # Negative cases model pre-start rejection. The schedule estimate is
    # deliberately delayed past its admission cutoff in the latency case.
    bad_crc_frames = parse_frames(mutate_frame(data, 0, crc=True))
    gap_frames = parse_frames(mutate_frame(data, 1, gap=True))
    short_frames = parse_frames(data[: frames[6].offset + frames[6].size])
    short_receipt = json.loads(json.dumps(receipt))
    short_receipt["iqs_stream"]["device_report"]["frames"] = len(short_frames)
    short_receipt["iqs_stream"]["frames_received"] = len(short_frames)
    short_receipt["iqs_stream"]["samples_received"] = sum(frame.count for frame in short_frames)
    arm_crc_data = mutate_frame(data, 60, crc=True)
    arm_crc_frames = parse_frames(arm_crc_data)
    arm_crc_extended, arm_crc_extended_frames, arm_crc_extended_receipt, arm_crc_wall_ms = (
        make_synthetic_window(arm_crc_data, arm_crc_frames, receipt, extended_duration_ms)
    )
    arm_gap_data = mutate_frame(data, 60, gap=True)
    arm_gap_frames = parse_frames(arm_gap_data)
    arm_gap_extended, arm_gap_extended_frames, arm_gap_extended_receipt, arm_gap_wall_ms = (
        make_synthetic_window(arm_gap_data, arm_gap_frames, receipt, extended_duration_ms)
    )
    first_start_ack_ms = (
        100.0
        + off
        + timing["gate_query_rtt_ms"]
        + wire_ms(timing["arm_ack_bytes"], baud)
        + timing["phy_start_delay_ms"]
        + wire_ms(timing["start_ack_bytes"], baud)
    )
    active_crc_target_ms = first_start_ack_ms + timing["gate_query_rtt_ms"] / 2.0
    pulse_crc_frame_index = next(
        index
        for index, frame in enumerate(extended_frames)
        if (frame.offset + frame.size) / len(extended_data) * extended_wall_ms >= active_crc_target_ms
    )
    pulse_crc_data = mutate_frame(extended_data, pulse_crc_frame_index, crc=True)
    pulse_crc_frames = parse_frames(pulse_crc_data)
    pulse_crc_extended = pulse_crc_data
    pulse_crc_extended_frames = pulse_crc_frames
    pulse_crc_extended_receipt = json.loads(json.dumps(extended_receipt))
    pulse_crc_extended_receipt["iqs_stream"]["artifact_sha256"] = sha256(pulse_crc_data)
    pulse_crc_wall_ms = extended_wall_ms
    cases = {
        "prestart_bad_crc": simulate(
            frames=bad_crc_frames, receipt=receipt, plan=plan, total_bytes=len(data), wall_ms=wall_ms, timing=timing
        ),
        "prestart_sequence_gap": simulate(
            frames=gap_frames, receipt=receipt, plan=plan, total_bytes=len(data), wall_ms=wall_ms, timing=timing
        ),
        "insufficient_readiness": simulate(
            frames=short_frames,
            receipt=short_receipt,
            plan=plan,
            total_bytes=short_frames[-1].offset + short_frames[-1].size,
            wall_ms=wall_ms
            * (short_frames[-1].offset + short_frames[-1].size)
            / len(data),
            timing=timing,
        ),
        "source_arm_command_failure": simulate(
            frames=extended_frames,
            receipt=extended_receipt,
            plan=plan,
            total_bytes=len(extended_data),
            wall_ms=extended_wall_ms,
            frame_wall_ms=extended_wall_ms,
            timing=timing,
            source_fault="TX_ARM",
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
        "source_arm_ack_timeout": simulate(
            frames=extended_frames,
            receipt=extended_receipt,
            plan=plan,
            total_bytes=len(extended_data),
            wall_ms=extended_wall_ms,
            frame_wall_ms=extended_wall_ms,
            timing=timing,
            source_fault="TX_ARM_ACK_LOST",
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
        "source_start_ack_lost_after_write": simulate(
            frames=extended_frames,
            receipt=extended_receipt,
            plan=plan,
            total_bytes=len(extended_data),
            wall_ms=extended_wall_ms,
            frame_wall_ms=extended_wall_ms,
            timing=timing,
            source_fault="TX_START_ACK_LOST",
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
        "iqs_crc_during_arm": simulate(
            frames=arm_crc_extended_frames,
            receipt=arm_crc_extended_receipt,
            plan=plan,
            total_bytes=len(arm_crc_extended),
            wall_ms=arm_crc_wall_ms,
            frame_wall_ms=arm_crc_wall_ms,
            timing=timing,
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
        "iqs_gap_during_arm": simulate(
            frames=arm_gap_extended_frames,
            receipt=arm_gap_extended_receipt,
            plan=plan,
            total_bytes=len(arm_gap_extended),
            wall_ms=arm_gap_wall_ms,
            frame_wall_ms=arm_gap_wall_ms,
            timing=timing,
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
        "iqs_crc_during_active_window": simulate(
            frames=pulse_crc_extended_frames,
            receipt=pulse_crc_extended_receipt,
            plan=plan,
            total_bytes=len(pulse_crc_extended),
            wall_ms=pulse_crc_wall_ms,
            frame_wall_ms=pulse_crc_wall_ms,
            timing=timing,
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
        "prestart_latency_overrun": simulate(
            frames=extended_frames,
            receipt=extended_receipt,
            plan=plan,
            total_bytes=len(extended_data),
            wall_ms=extended_wall_ms,
            frame_wall_ms=extended_wall_ms,
            timing=timing,
            pre_start_delay_ms=pre_start_overrun_delay_ms,
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
        "live_tg_rtt_overrun": simulate(
            frames=extended_frames,
            receipt=extended_receipt,
            plan=plan,
            total_bytes=len(extended_data),
            wall_ms=extended_wall_ms,
            frame_wall_ms=extended_wall_ms,
            timing=timing,
            live_tg_rtt_ms=10.001,
            cutoff_ms=extended_duration_ms - 200.0,
            session_duration_ms=extended_duration_ms,
        ),
    }
    negative_zero_start = all(
        cases[name]["mock_source"]["source_starts"] == 0
        and cases[name]["result"] == "REJECTED"
        for name in (
            "prestart_bad_crc",
            "prestart_sequence_gap",
            "insufficient_readiness",
            "source_arm_command_failure",
            "prestart_latency_overrun",
        )
    )
    live_abort_bounded = (
        cases["live_tg_rtt_overrun"]["result"] == "ABORTED_SAFE_RECOVERY"
        and cases["live_tg_rtt_overrun"]["mock_source"]["source_starts"] == 1
        and cases["live_tg_rtt_overrun"]["mock_source"]["potential_bounded_starts"] == 1
        and cases["live_tg_rtt_overrun"]["mock_source"]["estop_count"] == 1
        and cases["live_tg_rtt_overrun"]["mock_source"]["safe_off_at_completion"]
    )
    start_ack_lost = cases["source_start_ack_lost_after_write"]
    start_ack_lost_verified = (
        start_ack_lost["result"] == "ABORTED_AFTER_POTENTIAL_START"
        and start_ack_lost["mock_source"]["source_starts"] == 0
        and start_ack_lost["mock_source"]["potential_bounded_starts"] == 1
        and start_ack_lost["mock_source"]["start_command_writes"] == 1
        and start_ack_lost["mock_source"]["estop_count"] == 1
        and start_ack_lost["mock_source"]["safe_off_at_completion"]
        and start_ack_lost["mock_source"]["abort_latched"]
        and start_ack_lost["mock_source"]["commands"][-1]["command"] == "TX_GATE_FINAL_OFF"
    )
    arm_ack_lost = cases["source_arm_ack_timeout"]
    arm_ack_lost_verified = (
        arm_ack_lost["result"] == "ABORTED_SAFE_RECOVERY"
        and arm_ack_lost["mock_source"]["source_starts"] == 0
        and arm_ack_lost["mock_source"]["potential_bounded_starts"] == 0
        and arm_ack_lost["mock_source"]["arm_command_writes"] == 1
        and arm_ack_lost["mock_source"]["start_command_writes"] == 0
        and arm_ack_lost["mock_source"]["estop_count"] == 1
        and arm_ack_lost["mock_source"]["safe_off_at_completion"]
        and arm_ack_lost["mock_source"]["commands"][-1]["command"] == "TX_GATE_FINAL_OFF"
    )
    def arm_integrity_abort_verified(case_name: str) -> bool:
        case = cases[case_name]
        commands = case["mock_source"]["commands"]
        error_events = [
            event for event in commands if event.get("event") == "IQS_READER_ERROR_AFTER_ARM_BEFORE_START"
        ]
        command_names = [event.get("command") for event in commands]
        estop_events = [event for event in commands if event.get("command") == "TX_ESTOP"]
        return (
            case["result"] == "ABORTED_SAFE_RECOVERY"
            and case["mock_source"]["source_starts"] == 0
            and case["mock_source"]["potential_bounded_starts"] == 0
            and case["mock_source"]["arm_command_writes"] == 1
            and case["mock_source"]["start_command_writes"] == 0
            and case["mock_source"]["estop_count"] == 1
            and case["mock_source"]["safe_off_at_completion"]
            and bool(error_events)
            and error_events[0]["fault_arrived_during_arm_response"]
            and error_events[0]["tx_start_written"] is False
            and bool(estop_events)
            and estop_events[0]["send_ms"] == error_events[0]["detected_at_ms"]
            and command_names.index("TX_ESTOP") < command_names.index("TX_GATE_FINAL_OFF")
            and "TX_START" not in command_names
        )
    arm_crc_abort_verified = arm_integrity_abort_verified("iqs_crc_during_arm")
    arm_gap_abort_verified = arm_integrity_abort_verified("iqs_gap_during_arm")
    start_lost_commands = start_ack_lost["mock_source"]["commands"]
    active_reader_events = [
        event
        for event in cases["iqs_crc_during_active_window"]["mock_source"]["commands"]
        if event.get("event") == "IQS_READER_ERROR_DURING_ACTIVE_WINDOW"
    ]
    active_commands = cases["iqs_crc_during_active_window"]["mock_source"]["commands"]
    active_crc_abort_verified = (
        cases["iqs_crc_during_active_window"]["result"] == "ABORTED_SAFE_RECOVERY"
        and cases["iqs_crc_during_active_window"]["mock_source"]["source_starts"] == 1
        and cases["iqs_crc_during_active_window"]["mock_source"]["potential_bounded_starts"] == 1
        and cases["iqs_crc_during_active_window"]["mock_source"]["start_command_writes"] == 1
        and cases["iqs_crc_during_active_window"]["mock_source"]["estop_count"] == 1
        and cases["iqs_crc_during_active_window"]["mock_source"]["safe_off_at_completion"]
        and cases["iqs_crc_during_active_window"]["mock_source"]["abort_latched"]
        and bool(active_reader_events)
        and active_reader_events[0]["stage"] in ("active_tg_wait", "active_pulse")
        and active_reader_events[0]["tx_start_already_written"]
        and active_reader_events[0]["fault_frame_received_ms"]
        <= active_reader_events[0]["detected_at_ms"]
        and next(
            event
            for event in active_commands
            if event.get("command") == "TX_ESTOP"
        )["send_ms"]
        == active_reader_events[0]["detected_at_ms"]
        and no_start_after_estop(active_commands)
        and sum(event.get("command") == "TX_START" for event in active_commands) == 1
        and active_commands[-1]["command"] == "TX_GATE_FINAL_OFF"
    )
    start_ack_no_retry = (
        sum(event.get("command") == "TX_START" for event in start_lost_commands) == 1
        and no_start_after_estop(start_lost_commands)
    )
    start_ack_lost_verified = start_ack_lost_verified and start_ack_no_retry
    draft_rejected_safely = (
        baseline["result"] == "REJECTED"
        and baseline["mock_source"]["source_starts"] == 0
        and baseline["reason"] == "schedule_and_guard_would_exceed_admission_budget_before_first_start"
    )
    accepted = (
        clean["valid"]
        and draft_rejected_safely
        and extended_validation["valid"]
        and extended_schedule["result"] == "PASS"
        and negative_zero_start
        and live_abort_bounded
        and start_ack_lost_verified
        and arm_ack_lost_verified
        and arm_crc_abort_verified
        and arm_gap_abort_verified
        and active_crc_abort_verified
    )

    output = {
        "schema": "sdr8266-cross-family-iqs-full-stream-offline-rehearsal/1",
        "result": "PASS" if accepted else "FAIL",
        "preregistration_path": str(plan_path.relative_to(ROOT)).replace("\\", "/"),
        "scope": {
            "simulation_only": True,
            "hardware_access": False,
            "serial_ports_opened": [],
            "pyserial_imported": False,
            "mock_source_starts_in_nominal_schedule": baseline["mock_source"]["source_starts"],
            "physical_rf_transmissions": 0,
        },
        "fixture": {
            "path": str(FIXTURE.relative_to(ROOT)).replace("\\", "/"),
            "bytes": len(data),
            "sha256": sha256(data),
            "receipt_path": str(FIXTURE_RECEIPT.relative_to(ROOT)).replace("\\", "/"),
            "receipt_stream_sha256": receipt["iqs_stream"]["artifact_sha256"],
            "matches_receipt_hash": sha256(data) == receipt["iqs_stream"]["artifact_sha256"],
            "host_stream_wall_ms": round(wall_ms, 6),
            "frame_receipt_timing_model": (
                "Fixture has no per-frame host timestamps; frame receipt times are resampled "
                "from cumulative framed bytes and the recorded aggregate host wall duration."
            ),
        "actual_iqsend_line_retained": False,
        },
        "stream_validation": clean,
        "nominal_schedule": baseline,
        "extended_synthetic_schedule": {
            "duration_ms": extended_duration_ms,
            "fixture_extension_synthetic": True,
            "fixture_bytes": len(extended_data),
            "fixture_sha256": sha256(extended_data),
            "extension_method": (
                "Existing captured IQS payload bytes are copied into synthetic IQS1 frames "
                "with continuous sequence/sample indices and recalculated CRCs until "
                f"{receipt['iqs_stream']['output_rate_hz'] * extended_duration_ms // 1000:,} pairs."
            ),
            "simulated_host_stream_wall_ms": round(extended_wall_ms, 6),
            "active_crc_fault_frame_index": pulse_crc_frame_index,
            "active_crc_fault_target_ms": round(active_crc_target_ms, 6),
            "stream_validation": extended_validation,
            "schedule": extended_schedule,
            "receiver_parser_duration_limit_from_source": "1..5000 ms",
        },
        "negative_cases": cases,
        "assertions": {
            "nominal_full_stream_integrity_pass": clean["valid"],
            "original_1500ms_plan_rejected_before_any_start": draft_rejected_safely,
            "extended_synthetic_rehearsal_completed_before_cutoff": (
                extended_schedule["result"] == "PASS"
                and extended_schedule["timeline_ms"]["operation_end_ms"] <= extended_duration_ms - 200.0
            ),
            "extended_synthetic_iqs_integrity_pass": extended_validation["valid"],
            "all_prestart_rejections_have_zero_starts": negative_zero_start,
            "failed_live_tg_aborts_after_at_most_one_start": live_abort_bounded,
            "lost_start_ack_records_one_potential_start_and_estops": start_ack_lost_verified,
            "lost_start_ack_prohibits_every_later_start": start_ack_no_retry,
            "lost_arm_ack_estops_armed_phy_without_tx": arm_ack_lost_verified,
            "iqs_crc_during_arm_estops_before_tx_start": arm_crc_abort_verified,
            "iqs_gap_during_arm_estops_before_tx_start": arm_gap_abort_verified,
            "iqs_crc_during_active_window_estops_and_prohibits_later_starts": active_crc_abort_verified,
        },
        "timing_inputs_ms": {
            "active_event_exact": round(active, 6),
            "off_event_exact": round(off, 6),
            "phy_start_delay_per_tx_arm_ms": timing["phy_start_delay_ms"],
            "phy_start_delay_basis": (
                "Source audit found phyStart() after radioOff clears phyReady; "
                "the path contains delay(100)+delay(40)."
            ),
            "baud": baud,
            "pair_transition_allowance": timing["transition_per_pair_ms"],
            "original_duration_ms": 1500,
            "original_cutoff_ms": 1300,
            "extended_duration_ms": extended_duration_ms,
            "extended_cutoff_ms": extended_duration_ms - 200,
            "prestart_overrun_delay_ms": pre_start_overrun_delay_ms,
            "arm_ack_timeout_fixture_ms": timing["arm_ack_timeout_ms"],
            "start_ack_timeout_fixture_ms": timing["start_ack_timeout_ms"],
        },
        "limitations": [
            "The source endpoint and shared monotonic clock are deterministic mocks, not hardware.",
            "The actual raw IQSEND line was not retained; terminal fields are reconstructed from the existing physical JSON receipt.",
            "Per-frame host receipt times are not in the IQS artifact and are resampled from aggregate run duration and byte count.",
            "A failing live TG readback occurs after TX START, so one bounded pulse may have begun before the abort.",
            "The lost START ACK case conservatively treats the written command as one possible bounded start and issues ESTOP without retry.",
            "The lost ARM ACK case assumes the command may have left the PHY armed, sends ESTOP, and models no TX pulse because START was never written.",
            "IQS corruption or a sequence gap arriving during the modeled ARM wait is checked before TX START; ESTOP and off verification occur with zero starts.",
            "An IQS CRC error arriving during the active TG wait or pulse is modeled as an immediate ESTOP; the already-written TX START is one potential bounded start and no later starts are allowed.",
            "The 20 ms START-ACK and 250 ms ARM-ACK timeout values are deterministic mock inputs, not measured host timeout qualification.",
            "No result estimates calibrated RF amplitude, frequency, receiver sensitivity, or compliance.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(
        {
            "result": output["result"],
            "fixture_bytes": len(data),
            "fixture_sha256": sha256(data),
            "frame_count": len(frames),
            "original_plan": baseline["result"],
            "original_mock_starts": baseline["mock_source"]["source_starts"],
            "extended_plan": extended_schedule["result"],
            "extended_mock_starts": extended_schedule["mock_source"]["source_starts"],
            "nominal_mock_starts": baseline["mock_source"]["source_starts"],
            "negative_zero_start": negative_zero_start,
            "live_abort_bounded": live_abort_bounded,
            "receipt": str(args.output),
        },
        indent=2,
    ))
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
