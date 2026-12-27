"""Independent byte-pattern helpers for the 1,052-byte GDMA probe."""
from __future__ import annotations

TRANSFER_BYTES = 1052
SOURCE_BUFFER_BYTES = 4096


def sample_byte(index: int) -> int:
    return ((index * 73 + (index >> 3) * 19 + 0x27) ^ (index >> 5)) & 0x7F


def source_payload() -> bytes:
    return bytes(sample_byte(index) for index in range(TRANSFER_BYTES))


def source_backing_buffer() -> bytes:
    # The target source is a zero-initialized 4 KiB static buffer. It fills only
    # the first 1,052 bytes before each transfer; the remaining bytes stay zero.
    return source_payload() + bytes(SOURCE_BUFFER_BYTES - TRANSFER_BYTES)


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
