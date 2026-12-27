#!/usr/bin/env python3
"""Capture the radio-off single-descriptor SRAM/PSRAM burst discriminator."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
FLASH_TOOL = ROOT / "specimens" / "s3-spool" / "tools" / "flash_s3_app.py"
ARTIFACTS = ROOT / "specimens" / "s3-psram-probe" / "artifacts"
PROFILE = "s3-gdma-eof-memory-domain-0.1.4"
MODE = "gdma-eof-memory-domain"
TRANSFER_BYTES = 1024
BURST_SIZES = (16, 32, 64)
CONDITIONS = tuple((domain, burst) for burst in BURST_SIZES
                   for domain in ("sram", "psram"))
sys.path.insert(0, str(FLASH_TOOL.parent))
import flash_s3_app as FLASH  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def command(port: Any, text: str, prefix: str, timeout_s: float = 3.0) -> str:
    port.write(text.encode("ascii") + b"\n")
    port.flush()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            raise RuntimeError(f"device rejected {text}: {line}")
        if line.startswith(prefix):
            return line
    raise TimeoutError(f"device did not return {prefix.strip()} within {timeout_s:g} s")


def capture_case(port: Any, memory_domain: str, burst_bytes: int) -> list[dict[str, Any]]:
    command_text = f"RUN {memory_domain.upper()} {burst_bytes}"
    port.write(command_text.encode("ascii") + b"\n")
    port.flush()
    deadline = time.monotonic() + 8.0
    records: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            records.append({"type": "protocol_rejected", "command": command_text, "detail": line})
            return records
        if not line.startswith("DMPROBE "):
            records.append({"type": "unclassified_line", "raw_line": line[:512]})
            continue
        try:
            record = json.loads(line[len("DMPROBE "):])
        except json.JSONDecodeError:
            records.append({"type": "malformed", "raw_line": line[:512]})
            continue
        if not isinstance(record, dict):
            records.append({"type": "malformed", "raw_line": line[:512]})
            continue
        record.setdefault("requested_memory_domain", memory_domain.lower())
        record.setdefault("requested_burst_bytes", burst_bytes)
        records.append(record)
        expected_name = "internal_to_psram" if memory_domain.lower() == "psram" else "internal_to_internal"
        if (record.get("type") == "complete" and
                record.get("memory_domain") == expected_name and
                record.get("burst_bytes") == burst_bytes):
            return records
    records.append({
        "type": "host_timeout",
        "command": command_text,
        "detail": "command did not reach DMPROBE complete within 8 seconds",
    })
    return records


def _address(value: Any) -> int | None:
    if not isinstance(value, str) or not value.startswith("0x"):
        return None
    try:
        return int(value, 16)
    except ValueError:
        return None


def analyze_case(memory_domain: str, burst_bytes: int,
                 records: list[dict[str, Any]]) -> dict[str, Any]:
    memory_domain = memory_domain.lower()
    if any(record.get("type") == "protocol_rejected" for record in records):
        return {"memory_domain": memory_domain, "burst_bytes": burst_bytes,
                "result": "NOT-RUN", "reason": "firmware rejected the requested command",
                "raw_probe_records": records}
    if any(record.get("type") == "host_timeout" for record in records):
        observed = [record for record in records if record.get("type") == "result"]
        if any(record.get("result") in {"FAIL", "TIMEOUT"} for record in observed):
            return {"memory_domain": memory_domain, "burst_bytes": burst_bytes,
                    "result": "FAIL", "target_result": observed[-1].get("result"),
                    "reason": "target reported an unsuccessful run before host timeout",
                    "raw_probe_records": records}
        return {"memory_domain": memory_domain, "burst_bytes": burst_bytes,
                "result": "INCONCLUSIVE", "reason": "host did not observe command completion",
                "raw_probe_records": records}

    cases = [row for row in records if row.get("type") == "case"]
    results = [row for row in records if row.get("type") == "result"]
    completions = [row for row in records if row.get("type") == "complete"]
    errors = [row for row in records if row.get("type") == "error"]
    issues: list[str] = []
    if len(cases) != 1:
        issues.append(f"expected one case record, observed {len(cases)}")
    if len(results) != 1:
        issues.append(f"expected one result record, observed {len(results)}")
    if len(completions) != 1:
        issues.append(f"expected one completion record, observed {len(completions)}")
    if errors:
        issues.append("firmware emitted an error record")

    case = cases[0] if len(cases) == 1 else {}
    result = results[0] if len(results) == 1 else {}
    completion = completions[0] if len(completions) == 1 else {}
    expected_psram = memory_domain == "psram"
    expected_name = "internal_to_psram" if expected_psram else "internal_to_internal"

    if case:
        if (case.get("memory_domain") != expected_name or case.get("eof_mode") != "final" or
                case.get("burst_bytes") != burst_bytes):
            issues.append("case identity does not match the requested memory/burst condition")
        if case.get("radio_initialized") is not False:
            issues.append("radio-off case identity was not affirmed")
        if case.get("source_internal") is not True or case.get("descriptor_lists_internal") is not True:
            issues.append("source or descriptor-list memory is not confirmed internal SRAM")
        if case.get("destination_is_external_ram") is not expected_psram:
            issues.append("destination address class does not match the requested memory domain")
        if case.get("rx_descriptor_lengths") != [TRANSFER_BYTES] or case.get("eof_index") != 0:
            issues.append("single 1,024-byte terminal-EOF descriptor geometry changed")
        if case.get("access_ext_mem") is not expected_psram:
            issues.append("GDMA external-memory access setting does not match the condition")
        if type(case.get("psram_bytes")) is not int or case["psram_bytes"] <= 0:
            issues.append("target did not report initialized PSRAM capacity")
        for field in ("source_address", "destination_address", "tx_descriptor_head", "rx_descriptor_head"):
            if _address(case.get(field)) is None:
                issues.append(f"invalid hexadecimal address: {field}")
        for field in ("tx_buffer_alignment", "rx_buffer_alignment"):
            value = case.get(field)
            if type(value) is not int or value <= 0:
                issues.append(f"invalid DMA alignment: {field}")
        if type(case.get("rx_channel_id")) is not int or case["rx_channel_id"] < 0:
            issues.append("invalid RX channel identity")

    if result:
        if (result.get("memory_domain") != expected_name or result.get("eof_mode") != "final" or
                result.get("burst_bytes") != burst_bytes):
            issues.append("result identity does not match the requested condition")
        required = {
            "repetitions_requested": 1,
            "repetitions_completed": 1,
            "bytes_per_transfer": TRANSFER_BYTES,
            "bytes_accounted_total": TRANSFER_BYTES,
            "expected_bytes_total": TRANSFER_BYTES,
            "bytes_matched_total": TRANSFER_BYTES,
            "bytes_sentinel_total": 0,
            "bytes_other_total": 0,
            "rx_eof_total": 1,
            "tx_eof_total": 1,
            "rx_error_total": 0,
            "tx_error_total": 0,
            "rx_owner_cpu_mask_first": 1,
            "rx_owner_cpu_mask_last": 1,
        }
        for field, expected in required.items():
            if result.get(field) != expected:
                issues.append(f"{field}={result.get(field)!r}, expected {expected}")
        if result.get("segment_bytes_matched") != [TRANSFER_BYTES]:
            issues.append("one-descriptor matched-byte count is incorrect")
        if result.get("segment_bytes_sentinel") != [0] or result.get("segment_bytes_other") != [0]:
            issues.append("one-descriptor sentinel/corrupt-byte count is nonzero")
        for field in ("rx_owner_cpu_mask_stable", "tx_owner_cpu", "rx_engine_idle", "tx_engine_idle"):
            if result.get(field) is not True:
                issues.append(f"{field} was not true")
        if type(result.get("rx_done_callback_total")) is not int or result["rx_done_callback_total"] < 0:
            issues.append("RX_DONE callback count is not a valid observation")
        if result.get("timeout") is not False or result.get("radio_initialized") is not False:
            issues.append("timeout or radio-off state was not affirmed")
        timing = result.get("task_elapsed_us_per_transfer")
        if not isinstance(timing, dict) or timing.get("count") != 1:
            issues.append("task timing sample count is incomplete")
        elif not (all(type(timing.get(field)) is int and timing[field] >= 0
                      for field in ("min", "median_lower", "p95_nearest_rank", "max"))
                  and timing["min"] == timing["median_lower"] ==
                  timing["p95_nearest_rank"] == timing["max"]):
            issues.append("single-transfer task timing fields disagree")
    if completion and (completion.get("memory_domain") != expected_name or
                       completion.get("eof_mode") != "final" or
                       completion.get("burst_bytes") != burst_bytes):
        issues.append("completion identity does not match the requested condition")
    matching_errors = [row for row in errors
                       if row.get("memory_domain") == expected_name and
                       row.get("burst_bytes") == burst_bytes]
    if errors and not matching_errors:
        issues.append("error record identity does not match the requested condition")

    target = result.get("result")
    completion_matches = bool(completion) and all(
        completion.get(field) == expected
        for field, expected in (("memory_domain", expected_name),
                                ("eof_mode", "final"),
                                ("burst_bytes", burst_bytes))
    )
    if matching_errors and completion_matches:
        disposition = "FAIL"
    elif issues:
        disposition = "FAIL" if target in {"FAIL", "TIMEOUT"} else "INCONCLUSIVE"
    elif target == "PASS":
        disposition = "PASS"
    elif target in {"FAIL", "TIMEOUT"}:
        disposition = "FAIL"
    else:
        disposition = "INCONCLUSIVE"
    return {
        "memory_domain": memory_domain,
        "burst_bytes": burst_bytes,
        "result": disposition,
        "target_result": target,
        "target_error": matching_errors[-1] if matching_errors else None,
        "validation_issues": issues,
        "case": case,
        "result_record": result,
        "completion": completion,
        "raw_probe_records": records,
    }


def capture(board_id: str, identity_map_path: Path, output: Path,
            repetitions: int) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite capture receipt: {output}")
    identity_map = FLASH.read_json(identity_map_path)
    _, enrolled = FLASH.enrolled_port(identity_map, board_id)
    private_logs = Path(
        f"C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/"
        f"s3-gdma-memory-domain-{board_id}"
    )
    verified_port, version, caps, probe_line = FLASH.verify_application(
        board_id, identity_map, MODE, private_logs,
    )
    if verified_port != enrolled.device:
        raise RuntimeError("USB endpoint changed between enrollment and firmware verification")
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pinned Python environment must provide pyserial") from exc

    image = ARTIFACTS / f"{PROFILE}.bin"
    build_receipt = image.with_suffix(".build.json")
    if not image.is_file() or not build_receipt.is_file():
        raise FileNotFoundError("candidate image or build receipt is missing")
    build = json.loads(build_receipt.read_text(encoding="utf-8"))
    image_hash = sha256(image)
    if image_hash != build.get("image", {}).get("sha256"):
        raise ValueError("candidate image does not match its build receipt")

    port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.2, write_timeout=2.0,
                         rtscts=False, dsrdtr=False)
    port.port = enrolled.device
    port.dtr = False
    port.rts = False
    port.open()
    port.dtr = False
    port.rts = False
    runs: list[dict[str, Any]] = []
    try:
        port.reset_input_buffer()
        safe = command(port, "SAFEINFO?", "SAFEINFO ")
        observed_version = command(port, "VERSION?", "VERSION ")
        observed_caps = command(port, "CAPS", "CAPS ")
        observed_probe = command(port, "PROBE?", "PROBE ")
        probe = json.loads(observed_probe[len("PROBE "):])
        expected_version = f'VERSION {{"revision":"{PROFILE}","profile":"esp32s3"}}'
        expected_caps = "CAPS SAFEINFO GDMA_EOF_MEMORY_DOMAIN_V1"
        if (safe != FLASH.PREP.SAFEINFO or observed_version != expected_version or
                observed_caps != expected_caps or probe.get("radio_initialized") is not False or
                probe.get("memory_domain") != "internal_sram_and_psram_destination" or
                probe.get("psram_initialized") is not True):
            raise RuntimeError("running firmware identity, radio-off status, or PSRAM readiness changed")

        schedule: list[dict[str, Any]] = []
        for repetition in range(repetitions):
            offset = repetition % len(CONDITIONS)
            ordered = CONDITIONS[offset:] + CONDITIONS[:offset]
            schedule.extend({"memory_domain": domain, "burst_bytes": burst,
                             "repeat": repetition + 1} for domain, burst in ordered)
        for sequence, item in enumerate(schedule, start=1):
            domain = item["memory_domain"]
            burst = item["burst_bytes"]
            try:
                analyzed = analyze_case(domain, burst, capture_case(port, domain, burst))
            except Exception as exc:
                analyzed = {"memory_domain": domain, "burst_bytes": burst,
                            "result": "INCONCLUSIVE",
                            "reason": f"capture exception: {type(exc).__name__}: {exc}"}
            runs.append({"sequence": sequence, "repeat": item["repeat"], **analyzed})
            if analyzed.get("result") in {"INCONCLUSIVE", "NOT-RUN"} and any(
                    row.get("type") == "host_timeout"
                    for row in analyzed.get("raw_probe_records", [])):
                break
    finally:
        port.close()

    expected_runs = repetitions * len(CONDITIONS)
    if len(runs) == expected_runs and all(run.get("result") == "PASS" for run in runs):
        overall = "PASS"
    elif any(run.get("result") == "FAIL" for run in runs):
        overall = "FAIL"
    elif runs:
        overall = "INCONCLUSIVE"
    else:
        overall = "NOT-RUN"
    receipt = {
        "schema": "s3-gdma-psram-single-descriptor-capture/1",
        "started_utc": utc_now(),
        "board_id": board_id,
        "port": enrolled.device,
        "chip": "ESP32-S3",
        "firmware_version_reply": observed_version,
        "firmware_caps_reply": observed_caps,
        "firmware_probe_reply": observed_probe,
        "radio_initialized": False,
        "psram_initialized": True,
        "psram_bytes": probe.get("psram_bytes"),
        "firmware_image_sha256": image_hash,
        "build_receipt_sha256": sha256(build_receipt),
        "repeat_count_per_condition": repetitions,
        "conditions": [{"memory_domain": domain, "burst_bytes": burst}
                       for domain, burst in CONDITIONS],
        "schedule": schedule,
        "runs": runs,
        "result": overall,
        "claim_scope": (
            "Physical radio-off ESP32-S3 AHB-GDMA memory-to-memory transfer using one 1,024-byte "
            "RX descriptor and one terminal EOF; internal-SRAM or PSRAM destination; 16/32/64-byte "
            "configured burst sizes; one fresh channel/list per command. This is not RF acquisition, "
            "Wi-Fi/PHY, or continuous PSRAM streaming qualification."
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        raise SystemExit("repetitions must be 1 through 10")
    receipt = capture(args.board_id, args.identity_map, args.output, args.repetitions)
    print(json.dumps({"board_id": receipt["board_id"], "result": receipt["result"],
                      "runs": len(receipt["runs"]), "output": str(args.output)}, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
