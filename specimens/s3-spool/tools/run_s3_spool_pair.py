#!/usr/bin/env python3
"""Capture one radio-off S3 PSRAM spool window on both enrolled boards together.

This runner does not flash firmware or command a transmitter. The caller must
install the already-qualified spool app on both boards and restore the
qualified baseline afterward. Each board is positively selected by the
private USB identity map consumed by run_s3_spool.py.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import run_s3_spool as SPOOL  # noqa: E402


BOARDS = ("S3-A", "S3-B")
MIN_OVERLAP_MS = 4_000


class PairError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def capture_interval(receipt: dict[str, Any]) -> tuple[int, int]:
    window = receipt.get("capture_window_host")
    if not isinstance(window, dict):
        raise PairError("capture receipt is missing host-observed capture-window timing")
    start = window.get("capture_started_ack_received_monotonic_ns")
    end = window.get("rxidle_received_monotonic_ns")
    if type(start) is not int or type(end) is not int or start < 0 or end <= start:
        raise PairError("capture receipt has malformed monotonic timestamps")
    return start, end


def overlap_ms(left: tuple[int, int], right: tuple[int, int]) -> float:
    if left[1] <= left[0] or right[1] <= right[0]:
        raise PairError("capture interval must have positive duration")
    return max(0, min(left[1], right[1]) - max(left[0], right[0])) / 1_000_000


def event_skews(results: dict[str, dict[str, Any]]) -> dict[str, float]:
    windows = {board: results[board]["capture_window_host"] for board in BOARDS}
    captures = {board: results[board]["capture"] for board in BOARDS}

    def skew_us(field: str) -> float:
        values = [windows[board].get(field) for board in BOARDS]
        if any(type(value) is not int for value in values):
            raise PairError(f"missing integer event timestamp: {field}")
        return abs(values[0] - values[1]) / 1000

    durations = [captures[board].get("duration_us") for board in BOARDS]
    if any(type(value) is not int for value in durations):
        raise PairError("capture receipt is missing firmware elapsed durations")
    return {
        "capture_command_send_skew_us": round(skew_us("capture_command_sent_monotonic_ns"), 3),
        "capture_started_ack_receive_skew_us": round(skew_us("capture_started_ack_received_monotonic_ns"), 3),
        "rxidle_receive_skew_us": round(skew_us("rxidle_received_monotonic_ns"), 3),
        "firmware_reported_duration_difference_us": float(abs(durations[0] - durations[1])),
    }


def report_window(receipt: dict[str, Any]) -> dict[str, Any] | None:
    window = receipt.get("capture_window_host")
    if not isinstance(window, dict):
        return None
    return {
        **window,
        "interpretation": (
            "host-observed serial transaction interval only; firmware emits SPOOL CAPTURE_STARTED before "
            "rx_radio_start and RXIDLE after shutdown, so this does not locate exact RF sample edges"
        ),
    }


def build_pair_report(output: Path, results: dict[str, dict[str, Any]],
                      launch_times: dict[str, str], errors: dict[str, str]) -> dict[str, Any]:
    windows: dict[str, tuple[int, int]] = {}
    for board in BOARDS:
        if board in results:
            try:
                windows[board] = capture_interval(results[board])
            except PairError as exc:
                errors[board] = str(exc)

    common = len(windows) == len(BOARDS)
    overlap = overlap_ms(windows[BOARDS[0]], windows[BOARDS[1]]) if common else None
    both_pass = all(results.get(board, {}).get("result") == "PASS" for board in BOARDS)
    if both_pass and common and overlap is not None and overlap >= MIN_OVERLAP_MS:
        disposition = "PASS"
    elif both_pass and common:
        disposition = "INCONCLUSIVE"
    else:
        disposition = "FAIL"

    report: dict[str, Any] = {
        "schema": "s3-psram-spool-concurrent-pair/1",
        "started_utc": min(launch_times.values()) if launch_times else utc_now(),
        "finished_utc": utc_now(),
        "result": disposition,
        "capture_mode": "two enrolled S3 bounded receive-only capture transactions released from a shared host barrier",
        "source_transmitter": "NOT-RUN; all TX commands absent",
        "boards": {
            board: {
                "launch_utc": launch_times.get(board),
                "capture_result": results.get(board, {}).get("result"),
                "capture_id": results.get(board, {}).get("capture_id"),
                "capture_window_host": report_window(results.get(board, {})),
                "receipt_path": f"{board}/capture/receipt.json",
                "error": errors.get(board),
            }
            for board in BOARDS
        },
        "host_protocol_interval_overlap_ms": round(overlap, 3) if overlap is not None else None,
        "event_skews": event_skews(results) if both_pass and common else None,
        "minimum_overlap_required_ms": MIN_OVERLAP_MS,
        "timing_basis": "shared perf_counter_ns clock in this host process; interval begins at host receipt of SPOOL CAPTURE_STARTED and ends at host receipt of RXIDLE. Firmware emits CAPTURE_STARTED before rx_radio_start and RXIDLE after shutdown; overlap is a serial transaction measure, not proof of exact RF aperture/sample overlap.",
        "receipt_metadata_correction": "The original capture receipt wording described the acknowledgement-to-RXIDLE interval as a lower bound within which RX remained active. That interpretation was too strong; the event timestamps are retained unchanged, and this derived receipt reclassifies them as serial transaction bounds because CAPTURE_STARTED precedes rx_radio_start.",
        "claim_scope": [
            "both physical S3 boards passed their independent identity, firmware, radio-off, frame, CRC, guard, export and discard checks",
            "both bounded source-off capture transactions overlapped in the shared host timing domain for at least 4 seconds when PASS; firmware-reported capture durations are separately recorded",
            "actual RF sample edges, sample-clock phase, and coherent waveform alignment were not measured; this is an ambient paired baseline, not RF sensitivity or continuous-stream qualification",
            "baseline restoration is performed by the outer flash/restore campaign wrapper and is not claimed by this capture-only runner",
        ],
    }
    (output / "pair-receipt.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


def run_pair(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    barrier = threading.Barrier(len(BOARDS))
    launch_lock = threading.Lock()
    launch_times: dict[str, str] = {}
    results: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    def run_board(board_id: str) -> dict[str, Any]:
        with launch_lock:
            launch_times[board_id] = utc_now()
        namespace = SimpleNamespace(
            board_id=board_id,
            board_manifest=args.board_manifest,
            identity_map=args.identity_map,
            candidate_receipt=args.candidate_receipt,
            output_dir=str(output / board_id / "capture"),
            start_barrier=barrier,
        )
        return SPOOL.run(namespace)

    with ThreadPoolExecutor(max_workers=len(BOARDS), thread_name_prefix="s3-spool-pair") as pool:
        futures = {pool.submit(run_board, board): board for board in BOARDS}
        for future in as_completed(futures):
            board = futures[future]
            try:
                results[board] = future.result()
            except Exception as exc:
                errors[board] = f"{type(exc).__name__}: {exc}"
                receipt_path = output / board / "capture" / "receipt.json"
                if receipt_path.is_file():
                    try:
                        results[board] = json.loads(receipt_path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        pass
    return build_pair_report(output, results, launch_times, errors)


def rederive_existing(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output_dir).resolve()
    if not output.is_dir():
        raise PairError("--rederive-existing requires an existing capture directory")
    results: dict[str, dict[str, Any]] = {}
    launch_times: dict[str, str] = {}
    errors: dict[str, str] = {}
    for board in BOARDS:
        path = output / board / "capture" / "receipt.json"
        try:
            results[board] = json.loads(path.read_text(encoding="utf-8"))
            launch_times[board] = results[board].get("started_utc", "")
            if results[board].get("board_id") != board or results[board].get("result") != "PASS":
                errors[board] = "capture receipt is not a board-matched PASS"
        except (OSError, json.JSONDecodeError) as exc:
            errors[board] = f"cannot read capture receipt: {exc}"
    return build_pair_report(output, results, launch_times, errors)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-manifest", required=True)
    parser.add_argument("--identity-map", required=True, help="private enrolled USB identity map outside Git")
    parser.add_argument("--candidate-receipt", required=True, help="pinned S3 spool app build receipt")
    parser.add_argument("--output-dir", required=True, help="new evidence directory; existing data is never overwritten")
    parser.add_argument("--rederive-existing", action="store_true",
                        help="rebuild pair-receipt.json from the two retained capture receipts without opening hardware")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        args = parse_args()
        report = rederive_existing(args) if args.rederive_existing else run_pair(args)
    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
    raise SystemExit(0 if report["result"] == "PASS" else 2)
