"""Path helpers for capture prefixes whose stems may contain periods."""

from __future__ import annotations

from pathlib import Path


def append_suffix(prefix: str | Path, suffix: str) -> Path:
    """Append an artifact suffix to a prefix without treating stem dots as extensions."""
    if not suffix.startswith("."):
        raise ValueError("artifact suffix must start with a dot")
    path = Path(prefix)
    if not path.name:
        raise ValueError("artifact prefix must name a file")
    return path.with_name(path.name + suffix)
