#!/usr/bin/env python3
"""Run the radio-disabled, spool-shaped PSRAM CPU/GDMA copy comparison."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
from functools import lru_cache
import zlib

ROOT = Path(__file__).resolve().parents[2]
FLASH_TOOLS = ROOT / "specimens" / "s3-spool" / "tools"
sys.path.insert(0, str(FLASH_TOOLS))
import flash_s3_app as flash  # noqa: E402


PROFILE = "s3-quad-psram-copybench-0.7.0"
EXPECTED_BYTES = 1_156_004
FULL_FRAME_COUNT = 1098
FRAME_BYTES = 1052
SOURCE_PERIOD = 67_328
DESTINATION_PERMUTATION_FACTOR = 7
DESTINATION_PERMUTATION_INVERSE = 157
TRIALS = 12
FRAME_REPEAT_TRIALS = 2
FRAME_PERMUTE_TRIALS = 2
FRAME_REINSTALL_TRIALS = 2
FRAME_BACKLOG2_TRIALS = 4
ORDER = (("cpu_frame", "dma_batch8"), ("dma_batch8", "cpu_frame"))
SAFEINFO = "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


@lru_cache(maxsize=2)
def expected_crc32_hex(permuted: bool) -> str:
    expected = bytearray(EXPECTED_BYTES)
    for destination_offset in range(EXPECTED_BYTES):
        if permuted and destination_offset < FULL_FRAME_COUNT * FRAME_BYTES:
            destination_slot, frame_byte = divmod(destination_offset, FRAME_BYTES)
            source_frame = (destination_slot * DESTINATION_PERMUTATION_INVERSE) % FULL_FRAME_COUNT
            source_offset = (source_frame * FRAME_BYTES + frame_byte) % SOURCE_PERIOD
        else:
            source_offset = destination_offset % SOURCE_PERIOD
        word = source_offset & 0xFFFFFFFF
        expected[destination_offset] = (word * 73 + (word >> 3) * 19 + 0x5A) & 0xFF
    return f"{zlib.crc32(expected) & 0xFFFFFFFF:08X}"


def parse_line(port, prefix: str, timeout: float = 12.0,
               *, structured: bool = True) -> tuple[str, dict | None]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").strip()
        if line.startswith(prefix):
            if not structured:
                return line, None
            suffix = line[len(prefix):].strip()
            if not suffix:
                return line, None
            try:
                return line, json.loads(suffix)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON after {prefix.strip()}: {line!r}") from exc
    raise TimeoutError(f"no {prefix.strip()} response")


def percentiles(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "min": None, "median": None, "p95": None, "max": None, "mean": None}
    ordered = sorted(values)
    return {
        "count": len(ordered),
        "min": ordered[0],
        "median": statistics.median(ordered),
        "p95_nearest_rank": ordered[(len(ordered) * 95 + 99) // 100 - 1],
        "max": ordered[-1],
        "mean": statistics.fmean(ordered),
    }


def validate_info(info: dict) -> None:
    if (info.get("type") != "info" or info.get("profile") != PROFILE
            or info.get("cpu_mhz") != 240 or info.get("psram_mhz") != 40
            or info.get("psram_initialized") is not True or info.get("psram_bytes") != 2_097_152
            or info.get("radio_initialized") is not False):
        raise ValueError("unexpected firmware, PSRAM, CPU, or radio state")


def validate_setup(setup: dict, mode: str) -> None:
    mode_record = ("frame_repeat" if mode == "frame-repeat" else
                   "frame_permute" if mode == "frame-permute" else
                   "frame_reinstall" if mode == "frame-reinstall" else
                   "frame_backlog2" if mode == "frame-backlog2" else "cpu_batch")
    expected_trials = (FRAME_REPEAT_TRIALS if mode == "frame-repeat" else
                       FRAME_PERMUTE_TRIALS if mode == "frame-permute" else
                       FRAME_REINSTALL_TRIALS if mode == "frame-reinstall" else
                       FRAME_BACKLOG2_TRIALS if mode == "frame-backlog2" else TRIALS)
    frame_install = setup.get("frame_dma_install_us")
    batch_install = setup.get("batch_dma_install_us")
    if (setup.get("type") != "setup" or setup.get("mode") != mode_record
            or setup.get("trials") != expected_trials or setup.get("bytes") != EXPECTED_BYTES
            or setup.get("source_period_bytes") != 67_328
            or setup.get("radio_initialized") is not False
            or not isinstance(setup.get("state_bytes"), int) or setup["state_bytes"] <= 0
            or not isinstance(setup.get("internal_free_after_dma_install"), int)
            or setup["internal_free_after_dma_install"] <= 0
            or not isinstance(setup.get("psram_largest_after_alloc"), int)
            or setup["psram_largest_after_alloc"] <= 0):
        raise ValueError("copy benchmark setup does not match the enrolled radio-off workload")
    if mode in {"frame-repeat", "frame-permute", "frame-reinstall", "frame-backlog2"}:
        expected_backlog = 2 if mode == "frame-backlog2" else 1
        if (not isinstance(frame_install, int) or frame_install <= 0 or batch_install != 0
                or setup.get("frame_dma_backlog") != expected_backlog):
            raise ValueError("frame-repeat setup must install only its no-burst DMA handle")
    elif (not isinstance(batch_install, int) or batch_install <= 0 or frame_install != 0
          or setup.get("frame_dma_backlog") != 0):
        raise ValueError("cpu-batch setup must install only its burst-enabled DMA handle")


def validate_trials(records: list[dict], mode: str) -> dict:
    trial_records = [item for item in records if item.get("type") == "trial"]
    if mode == "cpu-batch":
        trial_count = TRIALS
        expected_order = ORDER
        allowed_paths = {"cpu_frame", "dma_batch8"}
    elif mode == "frame-repeat":
        trial_count = FRAME_REPEAT_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "frame-permute":
        trial_count = FRAME_PERMUTE_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "frame-reinstall":
        trial_count = FRAME_REINSTALL_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "frame-backlog2":
        trial_count = FRAME_BACKLOG2_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    else:
        raise ValueError(f"unsupported copy-benchmark mode {mode}")
    record_count = trial_count * len(expected_order[0])
    if len(trial_records) != record_count:
        raise ValueError(f"expected {record_count} trial records, found {len(trial_records)}")
    expected_stream = [
        (trial, path)
        for trial in range(trial_count)
        for path in expected_order[trial % len(expected_order)]
    ]
    actual_stream = [(item.get("trial"), item.get("path")) for item in trial_records]
    if actual_stream != expected_stream:
        raise ValueError("trial records do not follow the preregistered trial stream")
    expected_counts = {
        "cpu_frame": (1099, 0),
        "dma_frame": (1099, 1099),
        "dma_batch8": (140, 137),
    }
    grouped: dict[str, list[dict]] = {key: [] for key in allowed_paths}
    for item in trial_records:
        path = item["path"]
        if path not in allowed_paths:
            raise ValueError(f"unexpected copy path {path}")
        ops, dma_ops = expected_counts[path]
        permuted = mode == "frame-permute" and item.get("trial") == 1
        expected_mapping = "source_frame_i_to_slot_7i_mod_1098" if permuted else "sequential"
        if (item.get("destination_mapping") != expected_mapping
                or item.get("result") != "PASS" or item.get("radio_initialized") is not False
                or item.get("bytes") != EXPECTED_BYTES or item.get("operations") != ops
                or item.get("dma_operations") != dma_ops or item.get("data_errors") != 0
                or item.get("guards_ok") is not True
                or item.get("expected_crc32") != expected_crc32_hex(permuted)
                or item.get("actual_crc32") != expected_crc32_hex(permuted)
                or not isinstance(item.get("elapsed_us"), int) or item["elapsed_us"] <= 0
                or not isinstance(item.get("bytes_per_second"), int) or item["bytes_per_second"] <= 0):
            raise ValueError(f"trial {item.get('trial')} {path}: mapping, integrity or workload validation failed")
        if path == "dma_frame":
            expected_callbacks = (1099 if mode == "frame-reinstall"
                                 else 1099 * (int(item["trial"]) + 1))
            if (item.get("application_callbacks") != expected_callbacks
                    or item.get("semaphore_give_failures") != 0):
                raise ValueError(f"trial {item.get('trial')} {path}: completion callback accounting failed")
        for metric in ("latency", "submission"):
            p50 = item.get(f"{metric}_p50_cycles")
            p95 = item.get(f"{metric}_p95_cycles")
            maximum = item.get(f"{metric}_max_cycles")
            if metric == "submission" and path == "cpu_frame":
                if (p50, p95, maximum) != (0, 0, 0):
                    raise ValueError("CPU-only path unexpectedly reports DMA submission cycles")
            elif not (isinstance(p50, int) and isinstance(p95, int) and isinstance(maximum, int)
                      and 0 < p50 <= p95 <= maximum):
                raise ValueError(f"trial {item.get('trial')} {path}: invalid {metric} cycle statistics")
        if path == "dma_batch8":
            if not (0 < item.get("staging_p50_cycles", 0) <= item.get("staging_p95_cycles", 0)
                    <= item.get("staging_max_cycles", 0) and item.get("tail_cpu_cycles", 0) > 0):
                raise ValueError("batched DMA staging or CPU tail timings are missing")
        grouped[path].append(item)

    summary = {}
    for path, items in grouped.items():
        fields = ("elapsed_us", "bytes_per_second", "latency_p50_cycles",
                  "latency_p95_cycles", "latency_max_cycles")
        summary[path] = {field: percentiles([float(item[field]) for item in items]) for field in fields}
        if path != "cpu_frame":
            for field in ("submission_p50_cycles", "submission_p95_cycles", "submission_max_cycles"):
                summary[path][field] = percentiles([float(item[field]) for item in items])
        if path == "dma_batch8":
            for field in ("staging_p50_cycles", "staging_p95_cycles", "staging_max_cycles", "tail_cpu_cycles"):
                summary[path][field] = percentiles([float(item[field]) for item in items])
        summary[path]["crc32_values"] = sorted({item["actual_crc32"] for item in items})
        summary[path]["all_guards_and_contents_pass"] = all(
            item["guards_ok"] and item["data_errors"] == 0
            and item["expected_crc32"] == item["actual_crc32"] for item in items
        )
    return summary


def validate_heap_samples(records: list[dict], expected_trials: int = FRAME_PERMUTE_TRIALS) -> None:
    if len(records) != expected_trials:
        raise ValueError(f"diagnostic frame run must include heap samples for all {expected_trials} trials")
    expected_operations = [0, *range(128, 1099, 128), 1099]
    for trial, item in enumerate(records):
        samples = item.get("heap_samples")
        if (item.get("type") != "heap_samples" or item.get("trial") != trial
                or not isinstance(samples, list) or len(samples) != len(expected_operations)):
            raise ValueError(f"diagnostic frame trial {trial}: incomplete heap sample record")
        for row, completed in zip(samples, expected_operations, strict=True):
            if (not isinstance(row, list) or len(row) != 4
                    or row[0] != trial or row[1] != completed
                    or not isinstance(row[2], int) or row[2] <= 0
                    or not isinstance(row[3], int) or row[3] <= 0 or row[3] > row[2]):
                raise ValueError(f"diagnostic frame trial {trial}: invalid internal heap sample")


def validate_reinstall_record(record: dict | None) -> None:
    if (not isinstance(record, dict) or record.get("type") != "reinstall"
            or record.get("result") != "PASS" or record.get("radio_initialized") is not False
            or not isinstance(record.get("install_us"), int) or record["install_us"] <= 0
            or not isinstance(record.get("internal_free"), int) or record["internal_free"] <= 0
            or not isinstance(record.get("internal_largest"), int)
            or record["internal_largest"] <= 0 or record["internal_largest"] > record["internal_free"]):
        raise ValueError("frame-reinstall mode did not verify a fresh no-burst DMA handle")


def validate_reinstall_event_order(order: list[str]) -> None:
    if order != ["trial:0", "reinstall", "trial:1"]:
        raise ValueError("DMA handle was not reinstalled between the two sequential spool trials")


def run(args: argparse.Namespace) -> dict:
    if args.output.exists():
        raise FileExistsError(args.output)
    image = args.image.read_bytes()
    image_sha = sha256_bytes(image)
    build = json.loads(args.build_receipt.read_text(encoding="utf-8-sig"))
    if (build.get("artifact") != args.image.name or build.get("sha256") != image_sha
            or build.get("target") != "esp32s3" or build.get("psram_mode") != "quad"
            or build.get("psram_clock_mhz") != 40 or build.get("radio_initialization") != "absent"):
        raise ValueError("copy-benchmark image does not match its radio-disabled quad-PSRAM build receipt")

    _, endpoint = flash.enrolled_port(json.loads(args.identity_map.read_text(encoding="utf-8-sig")), args.board_id)
    result = {
        "schema": "s3-psram-spool-copybench/1",
        "board_id": args.board_id,
        "mode": args.mode,
        "port": endpoint.device,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "FAIL",
        "image_sha256": image_sha,
        "build_receipt_sha256": sha256_bytes(args.build_receipt.read_bytes()),
        "firmware_info": None,
        "setup": None,
        "trials": [],
        "heap_samples": [],
        "dma_reinstall": None,
        "device_event_order": [],
        "summary": None,
        "errors": [],
        "scope": "radio-disabled internal-source to quad-PSRAM memory-copy comparison; no RF capture or transmission",
    }
    try:
        import serial

        port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.25, write_timeout=2.0,
                             rtscts=False, dsrdtr=False)
        port.port = endpoint.device
        port.dtr = port.rts = False
        with port:
            time.sleep(1.5)
            port.dtr = port.rts = False
            port.reset_input_buffer()
            port.write(b"SAFEINFO?\n")
            safe_before, _ = parse_line(port, "SAFEINFO ", structured=False)
            if safe_before != SAFEINFO:
                raise ValueError("copy-benchmark startup radio state is not verified off")
            port.write(b"INFO?\n")
            _, info = parse_line(port, "MCOPY ")
            validate_info(info)
            result["firmware_info"] = info
            command = {"frame-repeat": b"FRAMEONLY\n", "frame-permute": b"FRAMEPERMUTE\n",
                       "frame-reinstall": b"FRAMEREINSTALL\n",
                       "frame-backlog2": b"FRAMEBACKLOG2\n"}.get(args.mode, b"COPYBENCH\n")
            port.write(command)
            mode_record = ("frame_repeat" if args.mode == "frame-repeat" else
                           "frame_permute" if args.mode == "frame-permute" else
                           "frame_reinstall" if args.mode == "frame-reinstall" else
                           "frame_backlog2" if args.mode == "frame-backlog2" else "cpu_batch")
            expected_trial_count = (FRAME_REPEAT_TRIALS if args.mode == "frame-repeat" else
                                    FRAME_PERMUTE_TRIALS if args.mode == "frame-permute" else
                                    FRAME_REINSTALL_TRIALS if args.mode == "frame-reinstall" else
                                    FRAME_BACKLOG2_TRIALS if args.mode == "frame-backlog2" else TRIALS)
            done = False
            deadline = time.monotonic() + 1800.0
            while not done:
                if time.monotonic() >= deadline:
                    raise TimeoutError("device copy benchmark exceeded its 30-minute guard")
                raw = port.readline()
                if not raw:
                    continue
                line = raw.decode("ascii", errors="replace").strip()
                if not line.startswith("MCOPY "):
                    continue
                item = json.loads(line[len("MCOPY "):])
                kind = item.get("type")
                if kind == "error":
                    result["errors"].append(item)
                    raise RuntimeError(f"device copy benchmark failed during {item.get('stage')}")
                if kind == "setup":
                    if (result["setup"] is not None or item.get("mode") != mode_record
                            or item.get("trials") != expected_trial_count or item.get("bytes") != EXPECTED_BYTES):
                        raise ValueError("unexpected or duplicate copy benchmark setup record")
                    validate_setup(item, args.mode)
                    result["setup"] = item
                elif kind == "trial":
                    result["trials"].append(item)
                    result["device_event_order"].append(f"trial:{item.get('trial')}")
                elif kind == "heap_samples":
                    result.setdefault("heap_samples", []).append(item)
                elif kind == "reinstall":
                    if result["dma_reinstall"] is not None:
                        raise ValueError("device reported more than one DMA handle reinstall")
                    result["dma_reinstall"] = item
                    result["device_event_order"].append("reinstall")
                elif kind == "done":
                    if (item.get("radio_initialized") is not False or item.get("mode") != mode_record
                            or item.get("trials") != expected_trial_count):
                        raise ValueError("device copy benchmark did not end with a verified radio-off result")
                    done = True
                path_count = 2 if args.mode == "cpu-batch" else 1
                if len(result["trials"]) > expected_trial_count * path_count:
                    raise ValueError("device produced more trial records than requested")
            port.write(b"SAFEINFO?\n")
            safe_after, _ = parse_line(port, "SAFEINFO ", structured=False)
            if safe_after != SAFEINFO:
                raise ValueError("post-benchmark radio-off state verification failed")
            result["safeinfo_before"] = safe_before
            result["safeinfo_after"] = safe_after
        if result["setup"] is None:
            raise ValueError("copy benchmark setup record is missing")
        result["summary"] = validate_trials(result["trials"], args.mode)
        if args.mode in {"frame-permute", "frame-reinstall", "frame-backlog2"}:
            expected_heap_trials = (FRAME_BACKLOG2_TRIALS if args.mode == "frame-backlog2"
                                    else FRAME_REINSTALL_TRIALS if args.mode == "frame-reinstall"
                                    else FRAME_PERMUTE_TRIALS)
            validate_heap_samples(result["heap_samples"], expected_heap_trials)
        if args.mode == "frame-reinstall":
            validate_reinstall_record(result["dma_reinstall"])
            validate_reinstall_event_order(result["device_event_order"])
        result["result"] = "PASS"
    except Exception as exc:
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--mode", choices=("cpu-batch", "frame-repeat", "frame-permute",
                                            "frame-reinstall", "frame-backlog2"), default="cpu-batch")
    parser.add_argument("--identity-map", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--build-receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = run(args)
    print(json.dumps({"result": result["result"], "errors": result["errors"],
                      "trial_records": len(result["trials"])}))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
