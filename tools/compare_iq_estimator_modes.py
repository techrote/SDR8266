#!/usr/bin/env python3
"""Compare hash-linked offline ASK analyses from ESP8266 IQ_EST modes 0 and 1."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.askiq import compare_estimator_mode_analyses  # noqa: E402


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _repo_file(name: str, description: str) -> Path:
    path = Path(name)
    resolved = (path if path.is_absolute() else ROOT / path).resolve()
    if not resolved.is_relative_to(ROOT):
        raise ValueError(f"{description} must resolve inside the repository")
    return resolved


def _load_analysis(path: Path, expected_mode: int) -> tuple[dict[str, Any], dict[str, Any]]:
    analysis = json.loads(path.read_text(encoding="utf-8"))
    link_path = _repo_file(analysis.get("link_receipt", ""), "linked physical receipt")
    if _sha256(link_path) != analysis.get("link_receipt_sha256"):
        raise ValueError(f"linked physical receipt hash mismatch: {link_path}")
    link = json.loads(link_path.read_text(encoding="utf-8"))
    firmware = link.get("receiver_firmware", {})
    if firmware.get("chip") != "ESP8266EX":
        raise ValueError(f"linked receipt is not from the ESP8266 receiver: {link_path}")
    reported_mode = firmware.get("iq_estimator_mode")
    if expected_mode == 1:
        if firmware.get("version") != "0.1.12" or reported_mode != 1:
            raise ValueError(f"linked receipt does not identify RX mode 1 / 0.1.12: {link_path}")
    elif firmware.get("version") != "0.1.11" or reported_mode not in (None, 0):
        raise ValueError(f"linked receipt does not identify RX mode 0 / 0.1.11: {link_path}")
    source = {
        "analysis_file": path.relative_to(ROOT).as_posix(),
        "analysis_sha256": _sha256(path),
        "link_receipt": link_path.relative_to(ROOT).as_posix(),
        "link_receipt_sha256": _sha256(link_path),
        "receiver_firmware": firmware.get("version"),
        "iq_estimator_mode": expected_mode,
        "pair_count": analysis.get("pair_count"),
    }
    return analysis, source


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode0-analysis", type=Path, action="append", required=True,
                        help="mode-0 offline analysis; repeat to combine sessions")
    parser.add_argument("--mode1-analysis", type=Path, action="append", required=True,
                        help="mode-1 offline analysis; repeat to combine sessions")
    parser.add_argument("--output", type=Path, required=True,
                        help="new comparison JSON; existing files are never overwritten")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing comparison: {output}")
    try:
        mode0_loaded = [
            _load_analysis(_repo_file(str(path), "analysis input"), 0)
            for path in args.mode0_analysis
        ]
        mode1_loaded = [
            _load_analysis(_repo_file(str(path), "analysis input"), 1)
            for path in args.mode1_analysis
        ]
        result = compare_estimator_mode_analyses(
            (analysis for analysis, _ in mode0_loaded),
            (analysis for analysis, _ in mode1_loaded),
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"comparison failed: {exc}", file=sys.stderr)
        return 2
    result["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result["inputs"] = {
        "mode_0": [source for _, source in mode0_loaded],
        "mode_1": [source for _, source in mode1_loaded],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(json.dumps({
        "result": result["result"],
        "mode0_pairs": result["mode_0"]["capture_pair_count"],
        "mode1_pairs": result["mode_1"]["capture_pair_count"],
        "mode0_crc_valid_cf32": result["mode_0"]["cf32_magnitude_crc_valid_frames"],
        "mode1_crc_valid_cf32": result["mode_1"]["cf32_magnitude_crc_valid_frames"],
        "interpretation": result["mode_1_minus_mode_0"]["interpretation"],
        "output": output.as_posix(),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
