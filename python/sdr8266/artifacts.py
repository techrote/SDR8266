"""Path helpers for capture prefixes whose stems may contain periods."""

from __future__ import annotations

import os
from pathlib import Path


def append_suffix(prefix: str | Path, suffix: str) -> Path:
    """Append an artifact suffix to a prefix without treating stem dots as extensions."""
    if not suffix.startswith("."):
        raise ValueError("artifact suffix must start with a dot")
    path = Path(prefix)
    if not path.name:
        raise ValueError("artifact prefix must name a file")
    return path.with_name(path.name + suffix)


def validate_distinct_paths(*paths: str | Path) -> None:
    """Reject output sets that resolve to the same filesystem destination."""
    if len(paths) < 2:
        return
    keys = [os.path.normcase(str(Path(path).resolve(strict=False))) for path in paths]
    if len(set(keys)) != len(keys):
        raise ValueError("artifact paths must resolve to distinct destinations")
