#!/usr/bin/env python3
"""Validate a physical raw-LL GDMA transcript and summarize the crossover."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics


PROFILE = "s3-spool-gdma-rawll-0.1.1"
DATA_BYTES = 1_156_004
TRIALS = 12
GROUPS = 137
DESC_OWNER_MASK = 0b111
EXPECTED_PATH_ORDERS = (
    ("cpu_memcpy_per_frame", "ahb_gdma_burst32_rawll_manual_rearm"),
    ("ahb_gdma_burst32_rawll_manual_rearm", "cpu_memcpy_per_frame"),
    ("ahb_gdma_burst32_rawll_manual_rearm", "cpu_memcpy_per_frame"),
    ("cpu_memcpy_per_frame", "ahb_gdma_burst32_rawll_manual_rearm"),
    ("cpu_memcpy_per_frame", "ahb_gdma_burst32_rawll_manual_rearm"),
    ("ahb_gdma_burst32_rawll_manual_rearm", "cpu_memcpy_per_frame"),
    ("ahb_gdma_burst32_rawll_manual_rearm", "cpu_memcpy_per_frame"),
    ("cpu_memcpy_per_frame", "ahb_gdma_burst32_rawll_manual_rearm"),
    ("cpu_memcpy_per_frame", "ahb_gdma_burst32_rawll_manual_rearm"),
    ("ahb_gdma_burst32_rawll_manual_rearm", "cpu_memcpy_per_frame"),
    ("ahb_gdma_burst32_rawll_manual_rearm", "cpu_memcpy_per_frame"),
    ("cpu_memcpy_per_frame", "ahb_gdma_burst32_rawll_manual_rearm"),
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def load_records(path: Path) -> list[dict]:
    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.startswith("GDRAWLL {"):
            continue
        try:
            record = json.loads(line[len("GDRAWLL "):])
        except json.JSONDecodeError as error:
            raise SystemExit(f"invalid GDRAWLL JSON at line {line_number}: {error}") from error
        if isinstance(record, dict):
            records.append(record)
    return records


def load_runtime_warnings(path: Path) -> list[dict]:
    """Retain IDF watchdog trigger events that sit outside the JSON protocol."""
    events = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "task_wdt: Task watchdog got triggered" in line:
            events.append({"kind": "task_watchdog_trigger", "line": line.strip()})
    return events


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--build-receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    receipt = json.loads(args.build_receipt.read_text(encoding="utf-8-sig"))
    if (receipt.get("schema") != "sdr8266.s3-spool-gdma-rawll-build/1"
            or receipt.get("profile") != PROFILE
            or receipt.get("target") != "esp32s3"
            or receipt.get("radio_initialization") != "absent"
            or receipt.get("physical_execution") != "NOT-RUN"):
        raise SystemExit("build receipt is not the expected radio-off GDMA-poll image")

    records = load_records(args.input)
    runtime_warnings = load_runtime_warnings(args.input)
    starts = [row for row in records if row.get("type") == "campaign_start"]
    completes = [row for row in records if row.get("type") == "campaign_complete"]
    rows = [row for row in records if row.get("type") == "path_result"]
    ready = [row for row in records if row.get("type") == "ready"]
    errors = [row for row in records if row.get("type") in {"error", "fatal"}]
    issues: list[str] = []
    if len(starts) != 1:
        issues.append(f"expected one campaign_start, found {len(starts)}")
    if len(completes) != 1:
        issues.append(f"expected one campaign_complete, found {len(completes)}")
    if len(rows) != TRIALS * 2:
        issues.append(f"expected {TRIALS * 2} path rows, found {len(rows)}")
    if errors:
        issues.append(f"device emitted {len(errors)} error/fatal record(s)")
    if not ready:
        issues.append("no ready record was captured")
    elif any(row.get("profile") != PROFILE or row.get("radio_initialized") is not False for row in ready):
        issues.append("ready record profile or radio state mismatch")

    if starts:
        start = starts[0]
        if start.get("profile") != PROFILE or start.get("radio_initialized") is not False:
            issues.append("campaign start profile or radio state mismatch")
        if start.get("interrupt_handlers_installed") is not False:
            issues.append("GDMA interrupt service was installed")
        if start.get("gdma_interrupt_masks_zero") is not True:
            issues.append("GDMA hardware interrupt masks were not confirmed disabled")
        if start.get("rx_interrupt_enable_mask") != "00000000" or start.get("tx_interrupt_enable_mask") != "00000000":
            issues.append("GDMA interrupt enable registers are not zero")
        if start.get("rx_desc_empty_terminal_expected") is not True:
            issues.append("RX descriptor-empty status has no terminal-chain classification")
        if start.get("data_bytes") != DATA_BYTES or start.get("groups") != GROUPS:
            issues.append("campaign geometry differs from the registered workload")

    if completes:
        complete = completes[0]
        if (complete.get("profile") != PROFILE or complete.get("radio_initialized") is not False
                or complete.get("result") != "PASS" or complete.get("path_rows") != TRIALS * 2):
            issues.append("campaign completion did not pass the expected radio-off 24-row run")

    by_path: dict[str, list[dict]] = {"cpu_memcpy_per_frame": [], "ahb_gdma_burst32_rawll_manual_rearm": []}
    for row in rows:
        path = row.get("path")
        if path not in by_path:
            issues.append(f"unexpected path name: {path!r}")
            continue
        by_path[path].append(row)
        if row.get("profile") != PROFILE or row.get("radio_initialized") is not False:
            issues.append(f"trial {row.get('trial')} has profile/radio mismatch")
        if row.get("bytes") != DATA_BYTES or row.get("result") != "PASS":
            issues.append(f"trial {row.get('trial')} {path} did not pass the data-size/result check")
        if row.get("interrupts_masked") is not True or not isinstance(row.get("interrupt_level"), int) or row["interrupt_level"] <= 0:
            issues.append(f"trial {row.get('trial')} {path} did not record a nonzero masked interrupt level")
        if (row.get("integrity_ok") is not True or row.get("leading_guard_ok") is not True
                or row.get("trailing_guard_ok") is not True
                or row.get("expected_crc32") != row.get("actual_crc32")):
            issues.append(f"trial {row.get('trial')} {path} failed CRC, byte, or guard validation")
        copy_cycles = row.get("copy_elapsed_cycles")
        sync_before = row.get("cache_sync_before_cycles")
        sync_after = row.get("cache_sync_after_cycles")
        if not all(isinstance(value, int) and value >= 0 for value in (copy_cycles, sync_before, sync_after)):
            issues.append(f"trial {row.get('trial')} {path} omitted cache-sync/copy timing")
        elif row.get("elapsed_cycles") != copy_cycles + sync_before + sync_after:
            issues.append(f"trial {row.get('trial')} {path} timing totals do not reconcile")
        if path == "ahb_gdma_burst32_rawll_manual_rearm":
            for name in ("transfers", "rx_eof", "rx_done", "tx_eof", "tx_done"):
                if row.get(name) != GROUPS:
                    issues.append(f"trial {row.get('trial')} raw-LL {name}={row.get(name)!r}, expected {GROUPS}")
            if row.get("rx_errors") != 0 or row.get("tx_errors") != 0:
                issues.append(f"trial {row.get('trial')} raw-LL reported GDMA errors")
            if row.get("rx_desc_empty") not in (0, GROUPS):
                issues.append(f"trial {row.get('trial')} raw-LL RX descriptor-empty status was intermittent")
            if row.get("rx_owner_cpu_mask") != DESC_OWNER_MASK or row.get("tx_owner_cpu_mask") != DESC_OWNER_MASK:
                issues.append(f"trial {row.get('trial')} raw-LL descriptors did not return to CPU ownership")
            if row.get("rx_idle") is not True or row.get("tx_idle") is not True:
                issues.append(f"trial {row.get('trial')} raw-LL channel was not idle at completion")
            for actual, expected in (("rx_eof_desc_address", "rx_eof_desc_expected"),
                                     ("tx_eof_desc_address", "tx_eof_desc_expected")):
                if not isinstance(row.get(actual), str) or row.get(actual) != row.get(expected):
                    issues.append(f"trial {row.get('trial')} raw-LL {actual} did not identify the terminal descriptor")
        cpu_hz = row.get("cpu_hz")
        max_masked = row.get("max_masked_cycles")
        if not isinstance(cpu_hz, int) or cpu_hz <= 0 or not isinstance(max_masked, int):
            issues.append(f"trial {row.get('trial')} {path} omitted bounded interrupt-mask timing")
        elif max_masked >= (cpu_hz * 3 // 4):
            issues.append(f"trial {row.get('trial')} {path} exceeded the 750 ms masked-window ceiling")

    for path, group in by_path.items():
        trials = [row.get("trial") for row in group]
        if sorted(trials) != list(range(1, TRIALS + 1)):
            issues.append(f"{path} rows do not contain one result for each trial")
    for trial, expected_order in enumerate(EXPECTED_PATH_ORDERS, start=1):
        pair = sorted((row for row in rows if row.get("trial") == trial),
                      key=lambda row: row.get("order", -1))
        observed = tuple(row.get("path") for row in pair)
        if (len(pair) != 2 or [row.get("order") for row in pair] != [0, 1]
                or observed != expected_order):
            issues.append(f"trial {trial} does not match its registered counterbalanced path order")
    if starts and rows and any(row.get("expected_crc32") != starts[0].get("expected_crc32") for row in rows):
        issues.append("path-row CRC expectation differs from campaign start")

    median_goodput = {}
    median_copy_goodput = {}
    median_cycles = {}
    median_max_masked_cycles = {}
    for path, group in by_path.items():
        values = [row["goodput_bytes_s"] for row in group if isinstance(row.get("goodput_bytes_s"), int)]
        copy_values = [row["copy_goodput_bytes_s"] for row in group if isinstance(row.get("copy_goodput_bytes_s"), int)]
        cycles = [row["elapsed_cycles"] for row in group if isinstance(row.get("elapsed_cycles"), int)]
        masked = [row["max_masked_cycles"] for row in group if isinstance(row.get("max_masked_cycles"), int)]
        if values and copy_values and cycles and masked:
            median_goodput[path] = statistics.median(values)
            median_copy_goodput[path] = statistics.median(copy_values)
            median_cycles[path] = statistics.median(cycles)
            median_max_masked_cycles[path] = statistics.median(masked)
    ratio = None
    cpu_rate = median_goodput.get("cpu_memcpy_per_frame")
    dma_rate = median_goodput.get("ahb_gdma_burst32_rawll_manual_rearm")
    if cpu_rate and dma_rate:
        ratio = dma_rate / cpu_rate

    disposition = "PASS_RAW_LL_COMPLETION_AND_INTEGRITY" if not issues else "FAIL_RAW_LL_VALIDATION"
    result = {
        "schema": "sdr8266.s3-spool-gdma-rawll-analysis/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "profile": PROFILE,
        "disposition": disposition,
        "transcript": {"file": args.input.name, "bytes": args.input.stat().st_size, "sha256": sha256(args.input)},
        "build_image_sha256": receipt.get("image", {}).get("sha256"),
        "radio_initialization": "absent",
        "workload": {"bytes_per_path": DATA_BYTES, "trials_per_path": TRIALS, "gdma_transfers_per_trial": GROUPS},
        "path_rows": len(rows),
        "median_goodput_bytes_s": median_goodput,
        "median_copy_goodput_bytes_s": median_copy_goodput,
        "median_elapsed_cycles": median_cycles,
        "median_max_masked_cycles": median_max_masked_cycles,
        "gdma_to_cpu_median_goodput_ratio": ratio,
        "runtime_warnings": runtime_warnings,
        "issues": issues,
        "scope": "radio-off synthetic internal-to-PSRAM copies with direct raw-LL descriptor rearm; not receiver capture or IQ spool performance",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    markdown = [
        "# S3 GDMA raw-LL analysis",
        "",
        f"- Disposition: **{disposition}**",
        f"- Build image SHA-256: `{result['build_image_sha256']}`",
        f"- Transcript SHA-256: `{result['transcript']['sha256']}`",
        f"- Path rows: {len(rows)} (expected {TRIALS * 2})",
        f"- Median GDMA/CPU goodput ratio: {ratio:.4f}" if ratio is not None else "- Median GDMA/CPU goodput ratio: unavailable",
        "",
        "## Median per-path measurements",
        "",
        "| Path | Goodput (bytes/s) | Elapsed cycles |",
        "|---|---:|---:|",
    ]
    for path in by_path:
        rate = median_goodput.get(path)
        cycles = median_cycles.get(path)
        markdown.append(f"| `{path}` | {rate} | {cycles} |")
    markdown.extend(["", "## Copy-only median goodput", ""])
    markdown.extend([
        f"- {path}: {median_copy_goodput.get(path)} bytes/s"
        for path in by_path
    ])
    markdown.extend(["", "## Validation issues", ""])
    markdown.extend([f"- {issue}" for issue in issues] or ["- None"])
    markdown.extend(["", "## Runtime warnings", ""])
    markdown.extend([f"- `{event['kind']}`: `{event['line']}`" for event in runtime_warnings]
                    or ["- None"])
    markdown.extend(["", result["scope"], ""])
    args.output.with_suffix(".md").write_text("\n".join(markdown), encoding="utf-8")
    print(json.dumps({"disposition": disposition, "analysis": str(args.output), "issues": issues}, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
