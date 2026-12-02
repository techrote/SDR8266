"""Receipt-validated exact-word access for the Workbench RAW32 detail view."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
from typing import Sequence

import numpy as np

from .rawburst_replay import read_raw32


@dataclass(frozen=True)
class Raw32WordView:
    """Validated replay data and its exact on-disk words and file identities."""

    iq: np.ndarray
    metadata: dict[str, object]
    words: tuple[int, ...]
    payload_sha256: str
    receipt_sha256: str


@dataclass(frozen=True)
class Raw32WordRow:
    """One opaque word rendered with its zero-based file index and bit pattern."""

    index: int
    word_hex: str
    opaque_bits: str


def read_raw32_word_view(path: str | Path) -> Raw32WordView:
    """Validate the normal replay receipt and retain the exact 32-bit words.

    The normal replay validator establishes the format, payload CRC and digest,
    firmware profile, capture-end checks and radio-off state. The payload and
    receipt are then read again to bind the displayed words to the validated
    replay and detect a file change during this operation.
    """
    source = Path(path)
    iq, metadata = read_raw32(source)

    payload = source.read_bytes()
    payload_sha256 = hashlib.sha256(payload).hexdigest().upper()
    if payload_sha256 != metadata.get("source_payload_sha256"):
        raise ValueError("RAW32 payload changed after validated replay read")
    sample_count = metadata.get("sample_count")
    if not isinstance(sample_count, int) or isinstance(sample_count, bool):
        raise ValueError("validated RAW32 metadata has no integer word count")
    if len(payload) != sample_count * 4:
        raise ValueError("RAW32 word count changed after validated replay read")
    words = tuple(word[0] for word in struct.iter_unpack("<I", payload))
    if len(words) != sample_count:
        raise ValueError("RAW32 word count changed after validated replay read")

    receipt_path = Path(f"{source}.capture.json")
    receipt_bytes = receipt_path.read_bytes()
    try:
        receipt = json.loads(receipt_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("RAW32 capture receipt changed after validated replay read") from exc
    if receipt != metadata.get("source_capture_receipt"):
        raise ValueError("RAW32 capture receipt changed after validated replay read")

    return Raw32WordView(
        iq=iq,
        metadata=metadata,
        words=words,
        payload_sha256=payload_sha256,
        receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest().upper(),
    )


def raw32_word_page_count(word_count: int, page_size: int = 32) -> int:
    """Return the number of pages needed for a positive word count."""
    if isinstance(word_count, bool) or not isinstance(word_count, int) or word_count < 1:
        raise ValueError("word count must be a positive integer")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size < 1:
        raise ValueError("page size must be a positive integer")
    return (word_count + page_size - 1) // page_size


def raw32_word_page(words: Sequence[int], page_index: int,
                    page_size: int = 32) -> tuple[Raw32WordRow, ...]:
    """Format one zero-based page without assigning meaning or units to words."""
    if isinstance(page_index, bool) or not isinstance(page_index, int) or page_index < 0:
        raise ValueError("page index must be a non-negative integer")
    page_count = raw32_word_page_count(len(words), page_size)
    if page_index >= page_count:
        raise ValueError("page index is outside the word view")
    start = page_index * page_size
    stop = min(start + page_size, len(words))
    rows = []
    for index in range(start, stop):
        word = words[index]
        if isinstance(word, bool) or not isinstance(word, int) or not 0 <= word <= 0xFFFFFFFF:
            raise ValueError("word view contains a value outside the unsigned 32-bit range")
        rows.append(Raw32WordRow(
            index=index,
            word_hex=f"{word:08X}",
            opaque_bits=f"{word:032b}",
        ))
    return tuple(rows)
