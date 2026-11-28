#!/usr/bin/env python3
"""Windows/Linux entry point; no package installation needed."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from bytebang.cli import main
if __name__ == "__main__":
    raise SystemExit(main())
