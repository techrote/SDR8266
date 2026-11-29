#!/usr/bin/env python3
"""Run the preregistered ASK-level versus controlled OOK gate-off CAP20 scan."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_asklevel import (
    EXPERIMENT, MISSION, SAMPLE_COUNT, SAMPLE_RATE_ASSUMPTION_HZ,
    TX_OFFSET_UNITS, RX_OFFSET_UNITS, _portable, analyze,
    validate_preregistration, write_preregistration,
)
from sdr8266.rawburst_capture import FixedAskFramePeer, capture_port
from sdr8266.serialbench import _connect


def run_scan(receiver_port: str, source_port: str, preregistration_path: Path,
             output_dir: Path, *,
             capture_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    if (not receiver_port.strip() or not source_port.strip() or
            receiver_port.casefold() == source_port.casefold()):
        raise ValueError("explicit, distinct receiver and source ports are required")
    plan_path = Path(preregistration_path).resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    validate_preregistration(plan)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"scan output directory must be empty: {output_dir}")
    capture_fn = capture_fn or capture_port

    def probe_source() -> dict[str, Any]:
        with _connect(source_port, 115200, timeout=0.25) as tx_ser:
            return FixedAskFramePeer(
                tx_ser, TX_OFFSET_UNITS, symbol_index=0,
                signal_mode="ask-level").preflight()

    source_preflight = probe_source()
    captures: list[dict[str, Any]] = []
    for schedule in plan["sequence"]:
        index = int(schedule["capture_index"])
        state = str(schedule["state"])
        stem = f"asklevel-{index:03d}-b{schedule['block_index']:02d}-{state}"
        payload = output_dir / f"{stem}.cap20"
        sidecar = payload.with_suffix(payload.suffix + ".capture.json")
        if payload.exists() or sidecar.exists():
            raise FileExistsError(f"refusing to overwrite capture: {stem}")
        row = {
            **schedule,
            "capture_file": _portable(payload, ROOT),
            "capture_receipt_file": _portable(sidecar, ROOT),
        }
        try:
            signal_mode = "ask-level" if state.startswith("ask") else "ook"
            receipt = capture_fn(
                receiver_port, payload, channel=1,
                sample_count=SAMPLE_COUNT,
                sample_rate_hz=SAMPLE_RATE_ASSUMPTION_HZ,
                source_label=(
                    "Owner-authorized fixed TX 0.1.19 ASK-level snapshot"
                    if signal_mode == "ask-level" else
                    "Owner-authorized fixed TX 0.1.19 OOK gate-off control"),
                baud=115200, timeout_s=10.0,
                source_port=source_port,
                source_pll_offset_units=TX_OFFSET_UNITS,
                receiver_pll_offset_units=RX_OFFSET_UNITS,
                source_symbol_index=schedule["source_symbol_index"],
                source_signal_mode=signal_mode,
            )
            if not payload.is_file() or not sidecar.is_file():
                raise RuntimeError("capture returned without payload and receipt sidecar")
            row.update({
                "capture_result": receipt.get("result", "UNKNOWN"),
                "payload_sha256": receipt.get("payload_sha256"),
                "software_shutdown_and_restore_checks_passed": receipt.get("result") == "PASS",
            })
        except Exception as exc:
            row.update({
                "capture_result": "FAIL",
                "failure": {"type": type(exc).__name__, "message": str(exc)},
                "software_shutdown_and_restore_checks_passed": False,
            })
            recovery = getattr(exc, "capture_recovery", None)
            if isinstance(recovery, dict):
                row["recovery"] = recovery
                row["software_shutdown_and_restore_checks_passed"] = (
                    recovery.get("receiver", {}).get("radio_off_verified") is True and
                    recovery.get("receiver", {}).get("pll_center_verified") is True and
                    recovery.get("source", {}).get("radio_off_verified") is True and
                    recovery.get("source", {}).get("pll_offset_center_restore_verified") is True
                )
        captures.append(row)
        print(json.dumps({"capture_index": index, "state": state,
                          "result": row["capture_result"],
                          "radio_off_checks": row["software_shutdown_and_restore_checks_passed"]}),
              flush=True)
    try:
        source_final = probe_source()
        source_final_error = None
    except Exception as exc:
        source_final = {"radio": "unknown", "shutdown_checks_passed": False}
        source_final_error = {"type": type(exc).__name__, "message": str(exc)}
    complete = all(row["capture_result"] == "PASS" for row in captures)
    source_off_ok = (
        source_preflight.get("radio") == "off" and
        source_preflight.get("shutdown_checks_passed") is True and
        source_final.get("radio") == "off" and
        source_final.get("shutdown_checks_passed") is True
    )
    run = {
        "mission": MISSION,
        "experiment": EXPERIMENT,
        "claim_class": "PHYSICAL",
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS" if complete and source_off_ok else "INCOMPLETE",
        "receiver_port": receiver_port,
        "source_port": source_port,
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "source_pll_offset_units_requested": TX_OFFSET_UNITS,
        "receiver_pll_offset_units_requested": RX_OFFSET_UNITS,
        "source_initial_status": source_preflight,
        "source_final_status": source_final,
        "source_final_probe_error": source_final_error,
        "source_radio_off_before_and_after": source_off_ok,
        "sequence": captures,
        "capture_count": len(captures),
        "scope": "Physical capture accounting; the analyzer validates CAP20 hashes, ASK/OOK source readback, shutdown and controlled gate-off comparisons.",
    }
    run["created_utc"] = datetime.now(timezone.utc).isoformat()
    run["preregistration_file"] = _portable(plan_path, ROOT)
    run["receipt_file"] = _portable(output_dir / "scan-run.json", ROOT)
    receipt_path = output_dir / "scan-run.json"
    if receipt_path.exists():
        raise FileExistsError(f"refusing to overwrite {receipt_path}")
    receipt_path.write_text(json.dumps(run, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-preregistration", type=Path)
    parser.add_argument("--preregistration", type=Path)
    parser.add_argument("--receiver-port")
    parser.add_argument("--source-port")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--analysis-out", type=Path)
    args = parser.parse_args()
    if args.write_preregistration:
        print(json.dumps(write_preregistration(args.write_preregistration), indent=2, sort_keys=True))
        return 0
    if not all((args.preregistration, args.receiver_port, args.source_port, args.output_dir)):
        parser.error("physical run requires --preregistration, --receiver-port, --source-port and --output-dir")
    run = run_scan(args.receiver_port, args.source_port, args.preregistration, args.output_dir)
    print(json.dumps(run, indent=2, sort_keys=True))
    if args.analysis_out and run["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS":
        if args.analysis_out.exists():
            raise FileExistsError(f"refusing to overwrite analysis receipt: {args.analysis_out}")
        plan = json.loads(Path(args.preregistration).read_text(encoding="utf-8"))
        result = analyze(plan, run, root=ROOT)
        args.analysis_out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                     encoding="utf-8", newline="\n")
        print(json.dumps({"analysis_file": _portable(args.analysis_out, ROOT),
                          "analysis_result": result["result"],
                          "summary": result["summary"]}, indent=2, sort_keys=True))
    return 0 if run["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
