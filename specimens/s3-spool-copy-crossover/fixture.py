"""Independent host definition of the deterministic frame-sized copy fixture."""
from __future__ import annotations

import binascii

FRAME_BYTES = 1052
FULL_FRAME_COUNT = 1098
FINAL_FRAME_BYTES = 908
FRAME_COUNT = FULL_FRAME_COUNT + 1
GROUP_FRAMES = 8
GROUP_BYTES = GROUP_FRAMES * FRAME_BYTES
GROUP_COUNT = FULL_FRAME_COUNT // GROUP_FRAMES
STAGED_FULL_FRAMES = GROUP_COUNT * GROUP_FRAMES
TAIL_BYTES = (FULL_FRAME_COUNT - STAGED_FULL_FRAMES) * FRAME_BYTES + FINAL_FRAME_BYTES
DATA_BYTES = FULL_FRAME_COUNT * FRAME_BYTES + FINAL_FRAME_BYTES

PATH_CPU = "cpu_memcpy_per_frame"
PATH_GDMA_FRAME = "ahb_gdma_per_frame_no_burst"
PATH_GDMA_BATCH = "internal_stage_8_then_ahb_gdma_burst32_cpu_tail"
PATHS = (PATH_CPU, PATH_GDMA_FRAME, PATH_GDMA_BATCH)
PATH_ORDERS = (
    (PATH_CPU, PATH_GDMA_FRAME, PATH_GDMA_BATCH),
    (PATH_CPU, PATH_GDMA_BATCH, PATH_GDMA_FRAME),
    (PATH_GDMA_FRAME, PATH_CPU, PATH_GDMA_BATCH),
    (PATH_GDMA_FRAME, PATH_GDMA_BATCH, PATH_CPU),
    (PATH_GDMA_BATCH, PATH_CPU, PATH_GDMA_FRAME),
    (PATH_GDMA_BATCH, PATH_GDMA_FRAME, PATH_CPU),
) * 2

_MASK32 = 0xFFFFFFFF


def frame_length(frame_index: int) -> int:
    if not 0 <= frame_index < FRAME_COUNT:
        raise ValueError("frame index is out of range")
    return FRAME_BYTES if frame_index < FULL_FRAME_COUNT else FINAL_FRAME_BYTES


def payload_byte(frame_index: int, byte_index: int) -> int:
    value = (0x9E3779B9 ^ (frame_index * 0x85EBCA6B) ^ (byte_index * 0xC2B2AE35)) & _MASK32
    value ^= value >> 16
    value = (value * 0x7FEB352D) & _MASK32
    value ^= value >> 15
    value = (value * 0x846CA68B) & _MASK32
    value ^= value >> 16
    return value & 0xFF


def make_frame(frame_index: int) -> bytes:
    length = frame_length(frame_index)
    frame = bytearray(length)
    frame[:4] = b"IQC1"
    frame[4:8] = frame_index.to_bytes(4, "little")
    frame[8:10] = length.to_bytes(2, "little")
    frame[10:12] = b"\xA1\x5E"
    for byte_index in range(12, length):
        frame[byte_index] = payload_byte(frame_index, byte_index)
    return bytes(frame)


def expected_crc32() -> int:
    crc = 0
    for frame_index in range(FRAME_COUNT):
        crc = binascii.crc32(make_frame(frame_index), crc)
    return crc & _MASK32


def expected_stream() -> bytes:
    return b"".join(make_frame(index) for index in range(FRAME_COUNT))
