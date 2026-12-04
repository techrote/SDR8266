#!/usr/bin/env python3
"""Load verified project modules without consulting pre-existing .pyc files."""

from __future__ import annotations

import sys
import tempfile
from contextlib import contextmanager
from collections.abc import Iterator


@contextmanager
def fresh_bytecode_cache() -> Iterator[None]:
    """Use an empty cache namespace so imports compile the verified source bytes."""
    previous_prefix = sys.pycache_prefix
    with tempfile.TemporaryDirectory(prefix="sdr8266-verified-pycache-") as cache_dir:
        sys.pycache_prefix = cache_dir
        try:
            yield
        finally:
            sys.pycache_prefix = previous_prefix
