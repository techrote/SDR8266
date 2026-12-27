"""Independent byte-pattern helpers for the 1,052-byte GDMA probe."""
from __future__ import annotations

TRANSFER_BYTES = 1052
SOURCE_BUFFER_BYTES = 4096
SOURCE_TAIL_TEST_BYTES = 64
SOURCE_TAIL_PATTERN_BASE = 0xD0


def sample_byte(index: int) -> int:
    return ((index * 73 + (index >> 3) * 19 + 0x27) ^ (index >> 5)) & 0x7F


def source_payload() -> bytes:
    return bytes(sample_byte(index) for index in range(TRANSFER_BYTES))


def source_context_byte(index: int) -> int:
    if TRANSFER_BYTES <= index < TRANSFER_BYTES + SOURCE_TAIL_TEST_BYTES:
        return SOURCE_TAIL_PATTERN_BASE + ((index - TRANSFER_BYTES) & 0x1F)
    return (index * 131 + (index >> 2) * 29 + 0x5B) & 0xFF


def source_backing_buffer(source_phase_bytes: int = 0) -> bytes:
    """Recreate the complete 4 KiB target source region for one pointer phase."""
    if type(source_phase_bytes) is not int or not 0 <= source_phase_bytes <= 60:
        raise ValueError("source phase must be an integer in 0..60")
    backing = bytearray(source_context_byte(index) for index in range(SOURCE_BUFFER_BYTES))
    payload = source_payload()
    backing[source_phase_bytes:source_phase_bytes + TRANSFER_BYTES] = payload
    return bytes(backing)


def best_prefix_candidate(observed: bytes, region: bytes) -> tuple[int | None, int, int]:
    """Return a prefix-matched offset candidate, full byte score, and probe size.

    Candidate offsets are found with progressively shorter exact prefixes, then
    scored across the complete observed segment. The result is an association
    candidate, not proof of a DMA address or transfer mechanism.
    """
    if not observed or len(observed) > len(region):
        return None, 0, 0
    probe = min(32, len(observed))
    candidates: list[int] = []
    while probe:
        needle = observed[:probe]
        start = 0
        while True:
            offset = region.find(needle, start)
            if offset < 0:
                break
            if offset + len(observed) <= len(region):
                candidates.append(offset)
            start = offset + 1
        if candidates:
            break
        probe //= 2
    if not candidates:
        return None, 0, 0
    scored = [
        (offset, sum(a == b for a, b in zip(observed, region[offset:offset + len(observed)])))
        for offset in candidates
    ]
    best_offset, best_matches = max(scored, key=lambda item: (item[1], -item[0]))
    return best_offset, best_matches, probe
