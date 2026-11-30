#!/usr/bin/env python3
"""Run a preregistered finite CAP20 cycle-count scaling experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import capture_port


SAMPLE_COUNTS = (128, 256, 512, 1024, 1536, 2048)
BLOCKS = 4
SCHEDULE_SEED = 20261129
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000
BAUD = 115_200
PREREGISTRATION = ROOT / "evidence" / "physical" / "rx" / "rawburst-cadence-preregistration-20261129.json"


def make_schedule(seed: int = SCHEDULE_SEED,
                  sample_counts: tuple[int, ...] | list[int] = SAMPLE_COUNTS,
                  blocks: int = BLOCKS) -> list[dict[str, int]]:
    rng = random.Random(seed)
    result: list[dict[str, int]] = []
    for block_index in range(1, blocks + 1):
        order = list(sample_counts)
        rng.shuffle(order)
        for position, sample_count in enumerate(order, start=1):
            result.append({
                "capture_index": len(result) + 1,
                "block_index": block_index,
                "position_in_block": position,
                "sample_count": sample_count,
            })
    return result


def portable(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def load_preregistration(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    document = json.loads(raw)
    method = document.get("method", {})
    seed = method.get("schedule_seed")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("preregistration schedule seed must be an integer")
    sample_counts = method.get("sample_counts")
    blocks = method.get("block_count")
    if (not isinstance(sample_counts, list) or len(sample_counts) < 2 or
            any(not isinstance(count, int) or isinstance(count, bool) or
                not 1 <= count <= 2048 for count in sample_counts) or
            sample_counts != sorted(set(sample_counts))):
        raise ValueError("preregistration sample counts must be unique, increasing integers in 1..2048")
    if (not isinstance(blocks, int) or isinstance(blocks, bool) or
            not 2 <= blocks <= 20 or method.get("repeats_per_count") != blocks):
        raise ValueError("preregistration block count must be in 2..20 and match repeats_per_count")
    expected = make_schedule(seed, sample_counts, blocks)
    if (document.get("schema") != "sdr8266-rawburst-cadence-preregistration/1"
            or document.get("claim_class") != "PREREGISTERED-PHYSICAL-METHOD"
            or method.get("schedule") != expected):
        raise ValueError("preregistration does not match the pinned cadence protocol")
    if method.get("baud") != BAUD:
        raise ValueError("preregistration baud differs from the supported rawburst cadence protocol")
    return document, hashlib.sha256(raw).hexdigest().upper()


def run_scan(receiver_port: str, source_port: str, output_dir: Path, *,
             preregistration_path: Path = PREREGISTRATION,
             capture_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    if not receiver_port.strip() or not source_port.strip():
        raise ValueError("explicit receiver and source ports are required")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("receiver and source ports must identify different boards")
    prereg_path = preregistration_path.resolve()
    preregistration, preregistration_sha256 = load_preregistration(prereg_path)
    created_utc = datetime.now(timezone.utc).isoformat()
    output_dir = output_dir.resolve()
    if ROOT not in output_dir.parents:
        raise ValueError("output directory must remain inside the SDR8266 repository")
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"scan output directory must be empty: {output_dir}")

    capture_fn = capture_fn or capture_port
    attempts: list[dict[str, Any]] = []
    method = preregistration["method"]
    source_version = str(preregistration["specimens"]["source"]["required_firmware"])
    source_label = (f"Owner-controlled ESP8266 {source_version} fixed 30 ms rawburst-window pulse; "
                    "live gate readback before each channel-1 CAP20 acquisition")
    interrupted = False
    for schedule in preregistration["method"]["schedule"]:
        index = schedule["capture_index"]
        sample_count = schedule["sample_count"]
        stem = f"cadence-{index:02d}-block-{schedule['block_index']:02d}-n-{sample_count}"
        payload_path = output_dir / f"{stem}.cap20"
        capture_receipt_path = payload_path.with_suffix(payload_path.suffix + ".capture.json")
        row: dict[str, Any] = {**schedule,
            "payload_file": payload_path.name,
            "capture_receipt_file": capture_receipt_path.name,
        }
        try:
            receipt = capture_fn(
                receiver_port,
                payload_path,
                channel=1,
                sample_count=sample_count,
                sample_rate_hz=method.get("sample_rate_hz_user_supplied",
                                          SAMPLE_RATE_ASSUMPTION_HZ),
                source_label=source_label,
                baud=method["baud"],
                timeout_s=10.0,
                source_port=source_port,
            )
            if not payload_path.is_file() or not capture_receipt_path.is_file():
                raise RuntimeError("capture returned without both payload and receipt")
            row["result"] = receipt.get("result", "UNKNOWN")
            row["payload_sha256"] = receipt.get("payload_sha256")
            row["capture_counter_start_to_done_cpu_cycles"] = receipt.get(
                "capture_counter_start_to_done_cpu_cycles")
            row["command_recognition_to_capture_counter_start_cpu_cycles"] = receipt.get(
                "command_recognition_to_capture_counter_start_cpu_cycles")
            if (row["result"] != "PASS" or not row["payload_sha256"]
                    or not isinstance(row["capture_counter_start_to_done_cpu_cycles"], int)
                    or not isinstance(row["command_recognition_to_capture_counter_start_cpu_cycles"], int)):
                raise RuntimeError("CAP20 receipt lacks passing integrity or firmware cycle counters")
        except KeyboardInterrupt:
            row["result"] = "INTERRUPTED"
            row["failure"] = {"type": "KeyboardInterrupt", "message": "operator interrupted the declared capture schedule"}
            interrupted = True
            attempts.append(row)
            break
        except Exception as exc:
            row["result"] = "FAIL"
            row["failure"] = {"type": type(exc).__name__, "message": str(exc)}
            recovery = getattr(exc, "capture_recovery", None)
            if isinstance(recovery, dict):
                row["recovery"] = recovery
            attempts.append(row)
            break
        attempts.append(row)

    completed = (not interrupted and len(attempts) == len(preregistration["method"]["schedule"])
                 and all(row.get("result") == "PASS" for row in attempts))
    run: dict[str, Any] = {
        "schema": "sdr8266-rawburst-cadence-run/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-FINITE-RAWBURST-TIMING",
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS" if completed else "INCOMPLETE",
        "created_utc": created_utc,
        "ended_utc": datetime.now(timezone.utc).isoformat(),
        "receiver_port": receiver_port,
        "source_port": source_port,
        "channel": 1,
        "baud": method["baud"],
        "nominal_center_frequency_hz": 2_412_000_000,
        "source_profile": "TX 0.1.18 LOW_POWER_ISM_2412 / APWR32 / ASK63 / 30 ms fixed rawburst-window pulse",
        "source_stop_policy": "firmware one-shot gate deadline; host validates TX_STOPPED and radio-off after each capture",
        "source_capture_gate_policy": "live tone-gate readback requires at least 2.5 ms remaining lower bound at the host reply event; analyzer then reports a separate nominal timing budget through capture DONE",
        "preregistration_file": portable(prereg_path),
        "preregistration_sha256": preregistration_sha256,
        "sample_counts": method["sample_counts"],
        "block_count": method["block_count"],
        "schedule_seed": method["schedule_seed"],
        "schedule": method["schedule"],
        "sample_rate_hz_user_supplied": method.get("sample_rate_hz_user_supplied",
                                                     SAMPLE_RATE_ASSUMPTION_HZ),
        "sample_rate_is_physical_measurement": False,
        "capture_count_completed": len(attempts),
        "captures": attempts,
        "limitations": [
            "CCOUNT counters are measured in CPU cycles; CPU MHz is firmware-reported and is not independently calibrated here.",
            "counter-start-to-DONE cycles include capture-control writes and status polling; a count-sweep slope is finite capture-word cadence, not an ADC or calibrated RF sample rate.",
            "DATA header arrives after radio shutdown and is not an acquisition-end timestamp; the firmware counter is the acquisition timing witness.",
            "The source budget does not include measured host/USB output-queue delay and is not proof of RF-gate state at the acquisition instant.",
            "Each source pulse is an owned finite 30 ms channel-1 transmission; requested/APWR controls are uncalibrated.",
        ],
    }
    run_path = output_dir / "scan-run.json"
    run_path.write_text(json.dumps(run, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest().upper()
              for path in sorted(output_dir.iterdir()) if path.is_file()}
    hashes[run_path.name] = hashlib.sha256(run_path.read_bytes()).hexdigest().upper()
    (output_dir / "artifact-hashes.json").write_text(
        json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receiver-port", required=True, help="explicit rawburst RX COM port")
    parser.add_argument("--source-port", required=True, help="explicit bounded TX 0.1.18 COM port")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new empty evidence directory; existing runs are never overwritten")
    parser.add_argument("--preregistration", type=Path, default=PREREGISTRATION)
    args = parser.parse_args()
    try:
        result = run_scan(args.receiver_port, args.source_port, args.output_dir,
                          preregistration_path=args.preregistration)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({"result": result["result"],
                      "capture_count_completed": result["capture_count_completed"],
                      "captures": result["captures"],
                      "receipt_file": portable(args.output_dir / "scan-run.json")},
                     indent=2, sort_keys=True))
    return 0 if result["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
