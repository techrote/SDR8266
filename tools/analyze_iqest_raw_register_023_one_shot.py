#!/usr/bin/env python3
"""Apply the frozen one-shot RX 0.2.3 local-timing analysis."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_SOURCE = ROOT / "python"
if str(PYTHON_SOURCE) not in sys.path:
    sys.path.insert(0, str(PYTHON_SOURCE))

from sdr8266.rxrawreg023_analysis import main


if __name__ == "__main__":
    raise SystemExit(main())
