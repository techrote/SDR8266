#!/usr/bin/env python3
"""Independently replay the frozen UART SYNC diagnostic timing analysis."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.uart_sync_diagnostic import analyze_run  # noqa: E402


def _repo_path(value: Path, label: str) -> Path:
    path = value.resolve() if value.is_absolute() else (ROOT / value).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the SDR8266 repository")
    return path


def _read_object(path: Path, label: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _validate_run_binding(plan_path: Path, plan: dict[str, Any],
                          run: dict[str, Any]) -> None:
    plan_sha = _sha256(plan_path)
    plan_relative = plan_path.relative_to(ROOT).as_posix()
    if (run.get("preregistration_file") != plan_relative or
            run.get("preregistration_sha256") != plan_sha):
        raise ValueError("run receipt is not bound to the supplied frozen preregistration")
    planned_boards = plan.get("boards", {})
    raw_observed_identities = run.get("usb_identity_sha256_by_alias", {})
    if not isinstance(planned_boards, dict) or set(planned_boards) != {"A", "B", "C"}:
        raise ValueError("preregistration does not bind exactly Boards A/B/C")
    expected_identities = {
        board: str(planned_boards[board].get("usb_identity_sha256", "")).upper()
        for board in ("A", "B", "C")
    }
    if (any(re.fullmatch(r"[0-9A-F]{64}", value) is None
            for value in expected_identities.values()) or
            not isinstance(raw_observed_identities, dict) or
            set(raw_observed_identities) != {"A", "B", "C"}):
        raise ValueError("preregistration or run does not bind three valid USB fingerprints")
    observed_identities = {board: str(raw_observed_identities[board]).upper()
                           for board in ("A", "B", "C")}
    if observed_identities != expected_identities:
        raise ValueError("run board USB fingerprints differ from the frozen preregistration")


def analyze(plan_path: Path, run_path: Path, output_path: Path) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "preregistration")
    run_path = _repo_path(run_path, "run receipt")
    output_path = _repo_path(output_path, "analysis output")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite analysis receipt: {output_path}")
    plan = _read_object(plan_path, "preregistration")
    run = _read_object(run_path, "run receipt")
    _validate_run_binding(plan_path, plan, run)
    result = analyze_run(plan, run)
    receipt = {
        "claim_class": "OFFLINE-ANALYSIS",
        "schema": "sdr8266-uart-sync-diagnostic-analysis-receipt/1",
        "result": result["result"],
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _sha256(plan_path),
        "run_file": run_path.relative_to(ROOT).as_posix(),
        "run_sha256": _sha256(run_path),
        "analyzer_file": Path(__file__).relative_to(ROOT).as_posix(),
        "analyzer_sha256": _sha256(Path(__file__).resolve()),
        "analysis": result,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = analyze(args.preregistration, args.run, args.output)
    print(json.dumps({"result": receipt["result"],
                      "measurement_result": receipt["analysis"].get("measurement_result"),
                      "restoration_gate": receipt["analysis"].get("restoration_gate"),
                      "integrity_gate": receipt["analysis"]["integrity_gate"],
                      "serialization_model_gate": receipt["analysis"]["serialization_model_gate"],
                      "diagnostic_clock_map_gate": receipt["analysis"][
                          "diagnostic_clock_map_gate"]}, indent=2))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
