#!/usr/bin/env python3
"""Deprecated wire-only rehearsal; retained as a pointer to corrected evidence."""
from __future__ import annotations


def main() -> int:
    raise SystemExit(
        "SUPERSEDED: use tools/rehearse_full_stream.py. The prior wire-only model "
        "omitted five 140 ms ESP8266 PHY starts and did not parse IQS frames."
    )


if __name__ == "__main__":
    main()
