#!/usr/bin/env python3
"""Capture and strictly validate the radio-off GDMA memory-domain probe."""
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
PROFILE = "s3-gdma-eof-memory-domain-0.1.1"
MODE = "gdma-eof-memory-domain"
DESCRIPTOR_LENGTHS = [4, 1024, 24]
TRANSFER_BYTES = sum(DESCRIPTOR_LENGTHS)
REPETITIONS_PER_CASE = 32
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


def capture_case(port: Any, memory_domain: str, eof_mode: str) -> list[dict[str, Any]]:
    command_text = f"RUN {memory_domain.upper()} {eof_mode.upper()}"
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
        record.setdefault("requested_eof_mode", eof_mode.lower())
        records.append(record)
        if record.get("type") == "complete":
            return records
        if record.get("type") == "error":
            return records
    records.append({
        "type": "host_timeout",
        "command": command_text,
        "detail": "command did not reach DMPROBE complete within 8 seconds",
    })
    return records


def _hex_address(value: Any) -> int | None:
    if not isinstance(value, str) or not value.startswith("0x"):
        return None
    try:
        return int(value, 16)
    except ValueError:
        return None


def analyze_case(memory_domain: str, eof_mode: str,
                 records: list[dict[str, Any]]) -> dict[str, Any]:
    memory_domain = memory_domain.lower()
    eof_mode = eof_mode.lower()
    if any(record.get("type") == "protocol_rejected" for record in records):
        return {"memory_domain": memory_domain, "eof_mode": eof_mode,
                "result": "NOT-RUN", "reason": "firmware rejected the requested command",
                "raw_probe_records": records}
    if any(record.get("type") == "host_timeout" for record in records):
        observed = [record for record in records if record.get("type") == "result"]
        if any(record.get("result") in {"FAIL", "TIMEOUT"} for record in observed):
            return {"memory_domain": memory_domain, "eof_mode": eof_mode,
                    "result": "FAIL", "target_result": observed[-1].get("result"),
                    "reason": "target reported an unsuccessful run before the host timeout",
                    "raw_probe_records": records}
        return {"memory_domain": memory_domain, "eof_mode": eof_mode,
                "result": "INCONCLUSIVE", "reason": "host did not observe command completion",
                "raw_probe_records": records}

    cases = [record for record in records if record.get("type") == "case"]
    results = [record for record in records if record.get("type") == "result"]
    completions = [record for record in records if record.get("type") == "complete"]
    errors = [record for record in records if record.get("type") == "error"]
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
    expected_eof_index = 2 if eof_mode == "final" else 1

    if case:
        if case.get("memory_domain") != expected_name or case.get("eof_mode") != eof_mode:
            issues.append("case identity does not match the requested condition")
        if case.get("radio_initialized") is not False:
            issues.append("radio-off case identity was not affirmed")
        if case.get("source_internal") is not True or case.get("descriptor_lists_internal") is not True:
            issues.append("source or descriptor-list memory is not confirmed internal SRAM")
        if case.get("destination_is_external_ram") != [expected_psram] * 3:
            issues.append("destination address classes do not match the requested memory domain")
        if case.get("rx_descriptor_lengths") != DESCRIPTOR_LENGTHS:
            issues.append("RX descriptor geometry changed")
        if case.get("eof_index") != expected_eof_index:
            issues.append("EOF marker index does not match the requested condition")
        if case.get("access_ext_mem") is not expected_psram:
            issues.append("GDMA external-memory access setting does not match the condition")
        psram_bytes = case.get("psram_bytes")
        if type(psram_bytes) is not int or psram_bytes <= 0:
            issues.append("target did not report initialized PSRAM capacity")
        for field in ("source_address", "tx_descriptor_head", "rx_descriptor_head"):
            if _hex_address(case.get(field)) is None:
                issues.append(f"invalid hexadecimal address: {field}")
        destination_addresses = case.get("destination_addresses")
        if not isinstance(destination_addresses, list) or len(destination_addresses) != 3 or any(
                _hex_address(address) is None for address in destination_addresses):
            issues.append("destination address list is malformed")
        for field in ("tx_buffer_alignment", "rx_buffer_alignment"):
            value = case.get(field)
            if type(value) is not int or value <= 0:
                issues.append(f"invalid DMA alignment: {field}")
        channel_id = case.get("rx_channel_id")
        if type(channel_id) is not int or channel_id < 0:
            issues.append("invalid RX channel identity")

    if result:
        if result.get("memory_domain") != expected_name or result.get("eof_mode") != eof_mode:
            issues.append("result identity does not match the requested condition")
        required_values = {
            "repetitions_requested": REPETITIONS_PER_CASE,
            "repetitions_completed": REPETITIONS_PER_CASE,
            "bytes_per_transfer": TRANSFER_BYTES,
            "bytes_accounted_total": REPETITIONS_PER_CASE * TRANSFER_BYTES,
            "expected_bytes_total": REPETITIONS_PER_CASE * TRANSFER_BYTES,
            "rx_eof_total": REPETITIONS_PER_CASE,
            "tx_eof_total": REPETITIONS_PER_CASE,
            "rx_error_total": 0,
            "tx_error_total": 0,
        }
        for field, expected in required_values.items():
            if result.get(field) != expected:
                issues.append(f"{field}={result.get(field)!r}, expected {expected}")
        for field in ("tx_owner_cpu", "rx_engine_idle", "tx_engine_idle"):
            if result.get(field) is not True:
                issues.append(f"{field} was not true")
        done_count = result.get("rx_done_callback_total")
        if type(done_count) is not int or done_count < 0:
            issues.append("RX_DONE callback count is not a valid observation")
        for field in ("rx_owner_cpu_mask_first", "rx_owner_cpu_mask_last"):
            value = result.get(field)
            if type(value) is not int or not 0 <= value <= 0b111:
                issues.append(f"{field} is outside the three-descriptor mask")
        if type(result.get("rx_owner_cpu_mask_stable")) is not bool:
            issues.append("owner-mask repeatability is missing")
        segments = {
            "segment_bytes_matched": result.get("segment_bytes_matched"),
            "segment_bytes_sentinel": result.get("segment_bytes_sentinel"),
            "segment_bytes_other": result.get("segment_bytes_other"),
        }
        expected_segment_totals = [REPETITIONS_PER_CASE * size for size in DESCRIPTOR_LENGTHS]
        valid_segments: dict[str, list[int]] = {}
        for field, observed in segments.items():
            if (isinstance(observed, list) and len(observed) == len(DESCRIPTOR_LENGTHS) and
                    all(type(value) is int and value >= 0 for value in observed)):
                valid_segments[field] = observed
            else:
                issues.append(f"{field} has invalid per-descriptor counts")
        if len(valid_segments) == len(segments):
            for index, capacity in enumerate(expected_segment_totals):
                accounted = sum(valid_segments[field][index] for field in segments)
                if accounted != capacity:
                    issues.append(f"descriptor {index} byte accounting does not sum to {capacity}")
            if sum(valid_segments["segment_bytes_other"]) != result.get("bytes_other_total"):
                issues.append("other-byte aggregate disagrees with descriptor accounting")
            if sum(valid_segments["segment_bytes_matched"]) != result.get("bytes_matched_total"):
                issues.append("matching-byte aggregate disagrees with descriptor accounting")
            if sum(valid_segments["segment_bytes_sentinel"]) != result.get("bytes_sentinel_total"):
                issues.append("sentinel-byte aggregate disagrees with descriptor accounting")
        if result.get("bytes_other_total") != 0:
            issues.append("destination contained bytes that were neither source data nor sentinel")
        if result.get("timeout") is not False:
            issues.append("firmware reported an active timeout")
        if result.get("radio_initialized") is not False:
            issues.append("radio-off result was not affirmed")
        timing = result.get("task_elapsed_us_per_transfer")
        if not isinstance(timing, dict) or timing.get("count") != REPETITIONS_PER_CASE:
            issues.append("task timing sample count is incomplete")
        elif not (all(type(timing.get(field)) is int and timing[field] >= 0
                      for field in ("min", "median_lower", "p95_nearest_rank", "max"))
                  and timing["min"] <= timing["median_lower"] <= timing["p95_nearest_rank"] <= timing["max"]):
            issues.append("task timing quantiles are malformed or unordered")
    if completion and (completion.get("memory_domain") != expected_name or
                       completion.get("eof_mode") != eof_mode):
        issues.append("completion identity does not match the requested condition")

    target_status = result.get("result")
    if issues:
        disposition = "FAIL" if target_status in {"FAIL", "TIMEOUT"} else "INCONCLUSIVE"
    elif target_status == "PASS":
        disposition = "PASS"
    elif target_status in {"FAIL", "TIMEOUT"}:
        disposition = "FAIL"
    else:
        disposition = "INCONCLUSIVE"
    return {
        "memory_domain": memory_domain,
        "eof_mode": eof_mode,
        "result": disposition,
        "target_result": target_status,
        "validation_issues": issues,
        "case": case,
        "completion": completion,
        "result_record": result,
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
        expected_version = f'VERSION {{"revision":"{PROFILE}","profile":"esp32s3"}}'
        expected_caps = "CAPS SAFEINFO GDMA_EOF_MEMORY_DOMAIN_V1"
        if (safe != FLASH.PREP.SAFEINFO or observed_version != expected_version or
                observed_caps != expected_caps or
                json.loads(observed_probe[len("PROBE "):]).get("psram_initialized") is not True):
            raise RuntimeError("running firmware identity, radio-off status, or PSRAM readiness changed")

        conditions = [("sram", "nonfinal"), ("psram", "final"),
                      ("sram", "final"), ("psram", "nonfinal")]
        schedule: list[dict[str, str]] = []
        for repetition in range(repetitions):
            offset = repetition % len(conditions)
            ordered = conditions[offset:] + conditions[:offset]
            schedule.extend({"memory_domain": domain, "eof_mode": eof,
                             "repeat": str(repetition + 1)} for domain, eof in ordered)
        for sequence, item in enumerate(schedule, start=1):
            domain = item["memory_domain"]
            eof = item["eof_mode"]
            try:
                analyzed = analyze_case(domain, eof, capture_case(port, domain, eof))
            except Exception as exc:  # retain the exception as a failed host observation
                analyzed = {"memory_domain": domain, "eof_mode": eof,
                            "result": "INCONCLUSIVE",
                            "reason": f"capture exception: {type(exc).__name__}: {exc}"}
            runs.append({"sequence": sequence, "repeat": int(item["repeat"]), **analyzed})
            if analyzed.get("result") in {"INCONCLUSIVE", "NOT-RUN"} and any(
                    record.get("type") == "host_timeout"
                    for record in analyzed.get("raw_probe_records", [])):
                break
    finally:
        port.close()

    if len(runs) == repetitions * len(conditions) and all(
            run.get("result") == "PASS" for run in runs):
        overall = "PASS"
    elif any(run.get("result") == "FAIL" for run in runs):
        overall = "FAIL"
    elif runs:
        overall = "INCONCLUSIVE"
    else:
        overall = "NOT-RUN"
    receipt = {
        "schema": "s3-gdma-eof-memory-domain-capture/1",
        "started_utc": utc_now(),
        "board_id": board_id,
        "port": enrolled.device,
        "chip": "ESP32-S3",
        "firmware_version_reply": observed_version,
        "firmware_caps_reply": observed_caps,
        "firmware_probe_reply": observed_probe,
        "radio_initialized": False,
        "psram_initialized": True,
        "psram_bytes": json.loads(observed_probe[len("PROBE "):]).get("psram_bytes"),
        "firmware_image_sha256": image_hash,
        "build_receipt_sha256": sha256(build_receipt),
        "schedule": schedule,
        "runs": runs,
        "result": overall,
        "claim_scope": (
            "Physical radio-off ESP32-S3 AHB-GDMA memory-to-memory comparison using an internal "
            "source and internal-SRAM or PSRAM destination, three RX descriptors of 4/1024/24 "
            "bytes, early or terminal EOF placement, 32 transfers per command, and task-context "
            "completion timing. This is not a Wi-Fi, PHY, RF acquisition, or PSRAM streaming test."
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
