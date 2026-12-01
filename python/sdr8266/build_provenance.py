"""Bind firmware build receipts to the exact committed/worktree source files."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Mapping


RECEIVER_TARGET = "BANK32-0.1.1"
SOURCE_TARGET = "TX-0.1.24"
TX_SYNC_RESPONSE_LAYOUT = (
    "ASCII marker T followed by little-endian uint32 micros at command handler entry "
    "and immediately before reply write")
RECEIVER_SOURCE_FILES = {
    "specimens/rawburst019bankruntime/src/main.cpp",
    "specimens/rawburst019bankruntime/platformio.ini",
}
SOURCE_SOURCE_FILES = {
    "specimens/tx-burst-timing-0.1.24/src/main.cpp",
    "specimens/tx-burst-timing-0.1.24/platformio.ini",
}


def _digest(value: Any, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9A-Fa-f]{64}", value):
        raise ValueError(f"{label} must be a SHA-256 hex digest")
    return value.upper()


def verify_target_build_sources(
        receipt: Mapping[str, Any], target: str,
        implementation_hashes: Mapping[str, Any], repo_root: Path) -> dict[str, str]:
    """Verify receipt source hashes against current files and frozen plan pins.

    Receiver receipts store raw-worktree hashes as scalar source/config fields.
    TX receipts also store normalized hashes, so this check deliberately uses
    their explicit ``source_sha256_raw_worktree_bytes`` mapping.
    """
    if target == RECEIVER_TARGET:
        source_file = receipt.get("source_file")
        config_file = receipt.get("platformio_file")
        if (source_file != "specimens/rawburst019bankruntime/src/main.cpp" or
                config_file != "specimens/rawburst019bankruntime/platformio.ini"):
            raise ValueError("BANK32-0.1.1 receipt source/config paths differ from the target")
        recorded = {
            str(source_file): _digest(receipt.get("source_sha256"), "receiver source hash"),
            str(config_file): _digest(receipt.get("platformio_sha256"), "receiver config hash"),
        }
    elif target == SOURCE_TARGET:
        semantics = receipt.get("source_hash_semantics")
        if semantics != "source_sha256 is SHA-256 after CRLF and CR newlines are normalized to LF":
            raise ValueError("TX 0.1.24 receipt does not declare normalized source_sha256 semantics")
        raw_hashes = receipt.get("source_sha256_raw_worktree_bytes")
        if not isinstance(raw_hashes, Mapping):
            raise ValueError("TX 0.1.24 receipt lacks raw-worktree source hashes")
        if set(raw_hashes) != SOURCE_SOURCE_FILES:
            raise ValueError("TX 0.1.24 receipt source/config paths differ from the target")
        recorded = {path: _digest(value, f"TX source hash for {path}")
                    for path, value in raw_hashes.items()}
    else:
        raise ValueError(f"unknown target source profile: {target}")

    root = Path(repo_root).resolve()
    for relative, expected in recorded.items():
        pinned = _digest(implementation_hashes.get(relative),
                         f"frozen implementation hash for {relative}")
        source_path = (root / relative).resolve()
        if not source_path.is_relative_to(root) or not source_path.is_file():
            raise ValueError(f"target source file is missing or outside the repository: {relative}")
        actual = hashlib.sha256(source_path.read_bytes()).hexdigest().upper()
        if expected != pinned or expected != actual:
            raise ValueError(f"build receipt source hash does not match the frozen target source: {relative}")
    return dict(sorted(recorded.items()))
