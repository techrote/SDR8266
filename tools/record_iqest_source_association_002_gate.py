#!/usr/bin/env python3
"""Create a fresh .002 runtime/role receipt with an actual Board B gate query."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_source_association_002_gate import (  # noqa: E402
    attach_gate_query_evidence,
    query_gate,
)
from sdr8266.serialbench import _connect  # noqa: E402
from sdr8266.txcontrol import _public_info, _read_tx_info, _safe_shutdown  # noqa: E402


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def record_gate_receipt(preflight_path: Path, output_path: Path, *,
                        session_id: str, phase: str) -> dict[str, Any]:
    preflight_path = preflight_path.resolve()
    output_path = output_path.resolve()
    evidence_root = ROOT / "evidence" / "physical"
    if not preflight_path.is_relative_to(evidence_root):
        raise ValueError("input preflight must be stored under evidence/physical")
    if not output_path.is_relative_to(evidence_root / "iqest-source-association-002"):
        raise ValueError("output receipt must be stored under the .002 evidence directory")
    if output_path.exists():
        raise FileExistsError("refusing to overwrite an existing .002 gate receipt")
    receipt = json.loads(preflight_path.read_text(encoding="utf-8"))
    if (not isinstance(receipt, dict)
            or receipt.get("schema") != "sdr8266-iqest-source-association-preflight-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("s3_endpoints_opened") is not False):
        raise ValueError("input .002 runtime/role preflight must be a passing ESP8266-only receipt")
    ports = receipt.get("ports_by_board")
    devices = receipt.get("devices_by_board")
    opened = receipt.get("serial_ports_opened")
    if (not isinstance(ports, dict) or set(ports) != {"Board A", "Board B", "Board C"}
            or len({str(value).upper() for value in ports.values()}) != 3
            or not isinstance(opened, list)
            or [str(value).upper() for value in opened]
            != [str(ports[key]).upper() for key in ("Board A", "Board B", "Board C")]
            or not isinstance(devices, dict) or set(devices) != set(ports)):
        raise ValueError("input preflight does not bind the exact ordered A/B/C port map")
    port = str(ports["Board B"]).upper()
    board = devices.get("Board B")
    old_info = board.get("firmware_status") if isinstance(board, dict) else None
    version = old_info.get("version") if isinstance(old_info, dict) else None
    if version not in {"0.1.18", "0.1.19"}:
        raise ValueError("Board B preflight must identify the pinned TX .18 or .19 profile")
    with _connect(port, 115200, timeout=0.25) as ser:
        info = _read_tx_info(ser)
        if (info.get("chip") != "ESP8266EX"
                or info.get("version") != version
                or info.get("radio") != "off"
                or info.get("tx_window_ms") != 0
                or info.get("shutdown_checks_passed") is not True
                or not _safe_shutdown(info)):
            raise RuntimeError("fresh Board B INFO failed the pinned TX safe-off profile")
        query_evidence = query_gate(
            ser, port=port, firmware_version=version,
            receipt_context=f"{session_id}:{phase}", phase=phase,
        )
    fresh = dict(receipt)
    fresh_devices = dict(devices)
    fresh_board = dict(board)
    fresh_board["firmware_status"] = _public_info(info)
    fresh_board["radio_off_verified"] = True
    fresh_board["gate_response"] = query_evidence["response_line"]
    fresh_devices["Board B"] = fresh_board
    fresh["devices_by_board"] = fresh_devices
    fresh = attach_gate_query_evidence(
        fresh, query_evidence, session_id=session_id, phase=phase,
    )
    fresh["gate_query_receipt_schema"] = "sdr8266-iqest-source-association-002-runtime-role-gate-receipt-v1"
    fresh["gate_query_completed_utc"] = _utc()
    fresh["completed_utc"] = fresh["gate_query_completed_utc"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return fresh


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", required=True, type=Path,
                        help="passing .002 runtime or candidate-role preflight receipt")
    parser.add_argument("--output", required=True, type=Path,
                        help="new, non-existing .002 gate-evidence receipt path")
    parser.add_argument("--session-id", required=True,
                        help="unique .002 session ID, also used to reject stale query replay")
    parser.add_argument("--phase", required=True,
                        choices=["runtime", "candidate-role"],
                        help="receipt role; must match this session's execution phase")
    args = parser.parse_args()
    receipt = record_gate_receipt(args.preflight, args.output,
                                  session_id=args.session_id, phase=args.phase)
    print(json.dumps({
        "result": "PASS",
        "receipt": args.output.resolve().relative_to(ROOT).as_posix(),
        "gate_query_receipt_schema": receipt["gate_query_receipt_schema"],
        "gate_query_command": "TX GATE?",
        "gate_response": receipt["devices_by_board"]["Board B"]["gate_response"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
