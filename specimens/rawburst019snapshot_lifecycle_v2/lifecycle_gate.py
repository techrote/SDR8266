"""Strict host checks for the isolated snapshot lifecycle trailer fields.

This module consumes diagnostics only. It never decodes or assigns meaning to
RAW32 payload words. Acquisition integrity and snapshot.1 gates remain separate
and unchanged; callers must evaluate this gate independently.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Mapping
import zlib


MAX_SAMPLES = 2048
GUARD_WORDS = 16
POINTS = {"life10": 10_000, "life100": 100_000}
START_LATENESS_MAX_US = 2_500
POINT_DURATION_MAX_US = 10_000
SCAN_DURATION_MAX_US = 5_000
UINT32_MAX = 0xFFFFFFFF

_BASE_FIELDS = {
    "seq", "nonce", "changed", "outside", "guard", "radio_off",
    "prefill", "prefill_words", "prefill_mismatches", "prefill_crc32",
    "source_pre_words", "source_pre_mismatches", "source_pre_first",
    "source_pre_crc32", "source_post_words", "source_post_mismatches",
    "source_post_first", "source_post_crc32", "saved_crc_before_off",
    "saved_crc_after_off", "saved_crc_stable", "tail_post_words",
    "tail_post_mismatches", "tail_post_first", "tail_post_crc32",
    "guard_post_words", "guard_post_mismatches", "guard_post_first",
    "guard_post_crc32",
}
_SCAN_KINDS = ("prefix", "tail", "guard")
_SCAN_SUFFIXES = ("start_us", "end_us", "words", "mismatches", "first", "crc32")
_REQUIRED_FIELDS = {"lifecycle_off_return_uptime_us", "lifecycle_gate"}
_REQUIRED_FIELDS.update({"seq", "prefill", "radio_off", "saved_crc_before_off",
                         "saved_crc_after_off", "saved_crc_stable"})
for _point in POINTS:
    _REQUIRED_FIELDS.update({f"{_point}_target_us", f"{_point}_start_us",
                             f"{_point}_end_us", f"{_point}_gate"})
    for _kind in _SCAN_KINDS:
        _REQUIRED_FIELDS.update(
            f"{_point}_{_kind}_{_suffix}" for _suffix in _SCAN_SUFFIXES
        )
_ALLOWED_FIELDS = _BASE_FIELDS | _REQUIRED_FIELDS


class LifecycleProtocolError(ValueError):
    """Raised when lifecycle diagnostic framing or fields are invalid."""


@dataclass(frozen=True)
class LifecycleGate:
    result: str
    failures: tuple[str, ...]
    scope: str = (
        "Read-only prefix, prefill-tail and guard observations at fixed 10 ms "
        "and 100 ms offsets after the target's radioOff() return; does not "
        "establish RAW32 sample semantics or exclude changes between reads."
    )


def parse_lifecycle_trailer(line: bytes | str) -> dict[str, int]:
    """Parse the successor firmware's exact key/value RAW32END line."""
    if isinstance(line, bytes):
        try:
            text = line.decode("ascii")
        except UnicodeDecodeError as exc:
            raise LifecycleProtocolError("RAW32END is not ASCII") from exc
    elif isinstance(line, str):
        text = line
    else:
        raise TypeError("RAW32END line must be bytes or str")

    text = text.rstrip("\r\n")
    if "\n" in text or "\r" in text:
        raise LifecycleProtocolError("multiple lines supplied for RAW32END")
    if not text.startswith("RAW32END "):
        raise LifecycleProtocolError("missing RAW32END prefix")
    tokens = text[len("RAW32END "):].split(" ")
    if not tokens or any(not token for token in tokens):
        raise LifecycleProtocolError("empty RAW32END field")

    fields: dict[str, int] = {}
    for token in tokens:
        if token.count("=") != 1:
            raise LifecycleProtocolError("malformed RAW32END key/value field")
        key, value = token.split("=", 1)
        if key not in _ALLOWED_FIELDS:
            raise LifecycleProtocolError(f"unexpected RAW32END field: {key}")
        if key in fields:
            raise LifecycleProtocolError(f"duplicate RAW32END field: {key}")
        if not value:
            raise LifecycleProtocolError(f"empty RAW32END value: {key}")
        try:
            if (key in {"nonce", "prefill", "saved_crc_before_off", "saved_crc_after_off"} or
                    key.endswith("_crc32") or key.endswith("_first")):
                if not re.fullmatch(r"[0-9A-F]+", value):
                    raise ValueError
                fields[key] = int(value, 16)
            else:
                if not re.fullmatch(r"[0-9]+", value):
                    raise ValueError
                fields[key] = int(value, 10)
        except ValueError as exc:
            raise LifecycleProtocolError(f"invalid numeric value for {key}") from exc

    missing = sorted(_REQUIRED_FIELDS - fields.keys())
    if missing:
        raise LifecycleProtocolError("missing lifecycle fields: " + ", ".join(missing))
    return fields


def _crc_words(words: list[int]) -> int:
    crc = 0
    for word in words:
        crc = zlib.crc32((word & UINT32_MAX).to_bytes(4, "little"), crc)
    return crc & UINT32_MAX


def _prefill_word(sequence: int, prefill: int, index: int) -> int:
    marker = ((prefill & 0x0FFF) << 20) | (0x00050000 ^ ((sequence & 0x0FFF) << 4))
    return (marker ^ index) & UINT32_MAX


def _scan_pass(fields: Mapping[str, int], point: str, kind: str,
               expected_words: int, point_start: int, point_end: int,
               expected_crc: int) -> bool:
    prefix = f"{point}_{kind}_"
    start = fields[f"{prefix}start_us"]
    end = fields[f"{prefix}end_us"]
    return (
        start >= point_start and
        end > start and
        end <= point_end and
        end - start <= SCAN_DURATION_MAX_US and
        fields[f"{prefix}words"] == expected_words and
        fields[f"{prefix}mismatches"] == 0 and
        fields[f"{prefix}first"] == UINT32_MAX and
        fields[f"{prefix}crc32"] == expected_crc
    )


def evaluate_lifecycle_gate(fields: Mapping[str, int], *, count: int,
                            sequence: int, prefill: int,
                            saved_crc_after_off: int) -> LifecycleGate:
    """Independently evaluate the two delayed read-point groups.

    The 10 ms prefix is compared to the already-recorded pre-off saved-copy CRC
    so it can run before baseline post-off scans. The 100 ms prefix uses the
    post-off saved-copy CRC. The unchanged snapshot.1 stability bit must bind
    those two CRCs before the lifecycle result can pass.
    """
    if not 2 <= count <= MAX_SAMPLES:
        raise ValueError("count must be in 2..2048")
    if not 1 <= sequence <= UINT32_MAX:
        raise ValueError("sequence must be an unsigned nonzero 32-bit integer")
    if not 0 <= prefill <= 0x0FFF:
        raise ValueError("prefill must be a 12-bit value")
    missing = sorted(_REQUIRED_FIELDS - fields.keys())
    if missing:
        raise LifecycleProtocolError("missing lifecycle gate inputs: " + ", ".join(missing))

    failures: list[str] = []
    if fields.get("radio_off") != 1:
        failures.append("radio_off_unverified")
    if fields.get("seq") != sequence:
        failures.append("sequence_mismatch")
    if fields.get("prefill") != prefill:
        failures.append("prefill_mismatch")
    if fields.get("saved_crc_after_off") != (saved_crc_after_off & UINT32_MAX):
        failures.append("saved_crc_input_mismatch")
    if fields.get("saved_crc_stable") != 1 or fields.get("saved_crc_before_off") != (
            saved_crc_after_off & UINT32_MAX):
        failures.append("saved_crc_stability_failed")

    tail_crc = _crc_words([
        _prefill_word(sequence, prefill, index)
        for index in range(count, MAX_SAMPLES)
    ])
    guard_crc = _crc_words([
        (0xCAFE0000 ^ sequence ^ index) & UINT32_MAX
        for index in range(GUARD_WORDS)
    ])
    prefix_crcs = {
        "life10": fields.get("saved_crc_before_off", -1) & UINT32_MAX,
        "life100": saved_crc_after_off & UINT32_MAX,
    }

    for point, target in POINTS.items():
        target_value = fields.get(f"{point}_target_us")
        start = fields.get(f"{point}_start_us", -1)
        end = fields.get(f"{point}_end_us", -1)
        point_failures: list[str] = []
        if target_value != target:
            point_failures.append(f"{point}_target_mismatch")
        if start < target or start - target > START_LATENESS_MAX_US:
            point_failures.append(f"{point}_start_outside_window")
        if end <= start or end - target > POINT_DURATION_MAX_US:
            point_failures.append(f"{point}_duration_outside_window")

        expected_crc = {
            "prefix": prefix_crcs[point],
            "tail": tail_crc,
            "guard": guard_crc,
        }
        expected_words = {
            "prefix": count,
            "tail": MAX_SAMPLES - count,
            "guard": GUARD_WORDS,
        }
        for kind in _SCAN_KINDS:
            if not _scan_pass(fields, point, kind, expected_words[kind],
                              start, end, expected_crc[kind]):
                point_failures.append(f"{point}_{kind}_scan_failed")
        if (fields[f"{point}_prefix_end_us"] > fields[f"{point}_tail_start_us"] or
                fields[f"{point}_tail_end_us"] > fields[f"{point}_guard_start_us"]):
            point_failures.append(f"{point}_scan_order_invalid")
        if fields.get(f"{point}_gate") != 1:
            point_failures.append(f"{point}_firmware_gate_failed")
        if point_failures:
            failures.extend(point_failures)

    if fields.get("lifecycle_gate") != 1:
        failures.append("lifecycle_firmware_gate_failed")
    return LifecycleGate(
        result="FAIL" if failures else "PASS",
        failures=tuple(dict.fromkeys(failures)),
    )
