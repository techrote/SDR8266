from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHYSICAL_ROOT = ROOT / "evidence" / "physical"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tests"))

import analyze_raw32_q_transfer as analyzer  # noqa: E402
from sdr8266 import raw32_q_transfer as method  # noqa: E402


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _crc(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08X}"


def _write_bank(root: Path, sequence: int, active: bool) -> tuple[dict, float]:
    alias = f"bank-{sequence:02d}"
    payload_path = root / f"{alias}.raw32"
    metadata_path = root / f"{alias}.metadata.bin"
    sidecar_path = root / f"{alias}.bank.json"
    source_path = root / f"{alias}.tx.json"
    code = 120 if active else 8
    payload = struct.pack("<2048I", *([code] * 2048))
    metadata_parts = []
    rows = []
    for row in range(32):
        start_us = 1_000 + row * 3_000
        end_us = start_us + 20
        metadata_parts.append(struct.pack(
            "<IIIII", start_us, end_us, 800, analyzer.raw32_bank_q.rawburst_bank.ROW_STATUS_OK, 64))
        rows.append({
            "row": row, "start_us": start_us, "expected_start_us": start_us,
            "lateness_us": 0, "elapsed_cycles": 800,
            "status_word": analyzer.raw32_bank_q.rawburst_bank.ROW_STATUS_OK,
            "changed": 64, "capture_end_us": end_us,
        })
    metadata = b"".join(metadata_parts)
    payload_path.write_bytes(payload)
    metadata_path.write_bytes(metadata)
    payload_crc, metadata_crc = _crc(payload), _crc(metadata)
    first_seq = sequence * 100 + 1
    prefill_crc = analyzer.raw32_bank_q.rawburst_bank._expected_prefill_crc32(
        "5AA", 2048, first_seq)
    bank = {
        "schema": "sdr8266-raw32-bank-capture/1", "result": "PASS",
        "nonce": f"{sequence:08X}", "radio_off_verified": True,
        "bank_profile": {"rows": 32, "samples_per_row": 64, "metadata_bytes": 640,
                         "payload_bytes": 8192, "first_us": 1000, "period_us": 3000,
                         "max_row_lateness_us": 1000, "version": "BANK32-0.1.1",
                         "time_sync": True},
        "initial_info": {
            "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
            "serial_baud": 115200, "serial_format": "8N1", "radio": "off",
            "map_safe": True, "rx_pll_offset_units": 0,
            "rx_pll_offset_readback_available": False,
            "encoding": "CAP20-LSB20-S10", "raw32_capable": True,
            "raw32_encoding": "CAP20-LSB20-S10", "max_samples": 2048,
            "raw32_bank_capable": True, "raw32_bank_rows": 32,
            "raw32_bank_samples_per_row": 64,
            "raw32_bank_first_us": 1000, "raw32_bank_period_us": 3000,
            "raw32_bank_metadata_bytes": 640, "raw32_bank_time_sync": True,
        },
        "final_info": {"radio": "off"},
        "files": {"payload": payload_path.name, "metadata": metadata_path.name,
                  "receipt": sidecar_path.name},
        "data": {"rows": 32, "samples": 64, "metadata_bytes": 640,
                 "payload_bytes": 8192, "metadata_crc32": int(metadata_crc, 16),
                 "payload_crc32": int(payload_crc, 16), "first_seq": first_seq,
                 "prefill": "5AA"},
        "ready": {"nonce": f"{sequence:08X}", "first_seq": first_seq,
                  "prefill": "5AA", "prefill_crc32": f"{prefill_crc:08X}",
                  "prefill_words": 2048, "prefill_mismatches": 0, "lease_ms": 1500},
        "start": {"nonce": f"{sequence:08X}", "first_seq": first_seq,
                  "rows": 32, "samples": 64, "first_us": 1000, "period_us": 3000},
        "rows": rows,
        "end": {"rows": 32, "changed": 2048, "outside": 0, "guard": 0,
                "radio_off": 1, "prefill_words": 2048, "prefill_mismatches": 0,
                "missed_deadlines": 0, "lease_ok": 1, "max_lateness_us": 0,
                "metadata_start_lateness_us_max": 0, "acquisition_us": 100_000,
                "prefill_crc32": prefill_crc},
        "integrity": {key: "PASS" for key in (
            "metadata_crc32", "payload_crc32", "row_count", "row_status",
            "changed_count", "prefill_marker", "schedule_lateness", "firmware_end_gates")},
        "payload_sha256": _sha(payload), "metadata_sha256": _sha(metadata),
        "payload_crc32_host": payload_crc, "metadata_crc32_host": metadata_crc,
        "init": "INIT ok channel=1 rx_pll_offset_units=0 pll_offset_readback=false",
    }
    sidecar_path.write_text(json.dumps(bank, indent=2, sort_keys=True), encoding="utf-8")
    q_value = math.sqrt((code / 512.0) ** 2)
    source = _source_control(sequence)
    source_path.write_text(json.dumps(source, indent=2, sort_keys=True), encoding="utf-8")
    artifacts = {
        "payload": {"file": payload_path.name, "sha256": _sha(payload), "bytes": len(payload)},
        "metadata": {"file": metadata_path.name, "sha256": _sha(metadata), "bytes": len(metadata)},
        "bank_receipt": {"file": sidecar_path.name, "sha256": _sha(sidecar_path.read_bytes()),
                         "bytes": sidecar_path.stat().st_size},
        "source_control": {"file": source_path.name, "sha256": _sha(source_path.read_bytes()),
                            "bytes": source_path.stat().st_size},
    }
    return artifacts, q_value


def _arm_capture_receipt(line: str, write_complete_ns: int,
                         response_fields: dict | None = None) -> dict:
    response_fields = response_fields or analyzer.TX_ARM_EXPECTED_FIELDS.copy()
    raw = (line + "\r\n").encode("ascii")
    receipt_started_ns = write_complete_ns + 1_000_000
    deadline_ns = receipt_started_ns + analyzer.TX_ARM_RESPONSE_TIMEOUT_NS
    line_started_ns = receipt_started_ns + 1_000
    reads = []
    cursor_ns = line_started_ns
    reads.append({
        "requested_bytes": 1, "data_hex": "",
        "start_monotonic_ns": cursor_ns,
        "complete_monotonic_ns": cursor_ns + 1_000,
        "timeout_s_applied": 0.05,
    })
    cursor_ns += 2_000
    for byte in raw:
        reads.append({
            "requested_bytes": 1, "data_hex": bytes((byte,)).hex().upper(),
            "start_monotonic_ns": cursor_ns,
            "complete_monotonic_ns": cursor_ns + 1_000,
            "timeout_s_applied": 0.05,
        })
        cursor_ns += 2_000
    line_completed_ns = cursor_ns
    capture = {
        "schema": analyzer.TX_ARM_LINE_CAPTURE_SCHEMA,
        "started_monotonic_ns": line_started_ns,
        "completed_monotonic_ns": line_completed_ns,
        "deadline_monotonic_ns": deadline_ns,
        "max_bytes": analyzer.TX_ARM_LINE_MAX_BYTES,
        "read_timeout_overrun_tolerance_s":
            analyzer.TX_ARM_READ_OVERRUN_TOLERANCE_S,
        "completion_reason": "terminator", "complete_line": True,
        "terminator": "CRLF", "raw_bytes_hex": raw.hex().upper(),
        "raw_bytes_length": len(raw), "empty_read_observed": True,
        "reads": reads,
    }
    return {
        "schema": analyzer.TX_ARM_RESPONSE_SCHEMA,
        "expected_prefix": "TX_ARMED ",
        "started_monotonic_ns": receipt_started_ns,
        "deadline_monotonic_ns": deadline_ns,
        "completed_monotonic_ns": line_completed_ns + 1_000,
        "max_bytes_per_line": analyzer.TX_ARM_LINE_MAX_BYTES,
        "max_lines": analyzer.TX_ARM_MAX_LINES,
        "response_line_index": 0, "lines": [capture],
        "response_fields": response_fields,
        "response_complete_monotonic_ns": line_completed_ns,
        "result": "PASS",
    }


def _source_control(sequence: int) -> dict:
    spec = method.make_schedule(20261202)[sequence - 1]
    condition = spec["condition"]
    start = condition == "bounded-active"
    arm = condition != "source-off"
    bankstart_ns = 1_000_000_000 + sequence * 100_000_000
    safe_info = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
        "protocol": 1, "chip": "ESP8266EX", "cpu_mhz": 80,
        "radio": "off", "channel": 0, "center_mhz": 0,
        "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }
    control = {
        "schema": "sdr8266-raw32-q-transfer-source-control/2",
        **{field: spec[field] for field in method.SCHEDULE_FIELDS},
        "condition": condition, "receiver_alias": spec["receiver_alias"],
        "source_alias": "B", "initial_radio_off_verified": True,
        "receiver_usb_identity_sha256": "A" * 64 if spec["receiver_alias"] == "A" else "C" * 64,
        "source_usb_identity_sha256": "B" * 64,
        "initial_info": dict(safe_info), "final_info": dict(safe_info),
        "arm_command_sent": arm, "arm_verified": arm,
        "arm_command": "TX ARM LOW_POWER_ISM_2412" if arm else None,
        "arm_response": None,
        "start_command_sent": start, "stop_command_sent": arm,
        "radio_off_verified": True, "source_event_passed": True,
        "cross_device_sync_sent": False, "result": "PASS",
    }
    if condition == "source-off":
        control["source_off_no_tx_command_gate"] = "PASS"
    else:
        arm_line = "TX_ARMED " + " ".join(
            f"{key}={value}" for key, value in analyzer.TX_ARM_EXPECTED_FIELDS.items())
        write_start_ns = bankstart_ns - 20_000_000
        write_complete_ns = write_start_ns + 1_000_000
        capture_receipt = _arm_capture_receipt(arm_line, write_complete_ns)
        control.update({
            "arm_response": arm_line,
            "arm_command_write_start_monotonic_ns": write_start_ns,
            "arm_command_write_complete_monotonic_ns": write_complete_ns,
            "arm_response_received_monotonic_ns":
                capture_receipt["response_complete_monotonic_ns"],
            "arm_response_capture": capture_receipt,
        })
    if condition == "arm-only":
        control["arm_only_no_start_gate"] = "PASS"
        control["shutdown_checks_passed"] = True
        control["stop_fields"] = {
            "previous_active": "0", "radio": "off", "gate_off_readback": "1",
            "pbus_teardown_ok": "1", "manual_mode_off_readback": "1",
            "wifi_off_readback": "1", "tx_clock_disable_issued": "1",
            "tx_clock_readback": "false", "shutdown_checks_passed": "1",
            "reason": "emergency-stop",
        }
        control["stop_response"] = "TX_STOPPED " + " ".join(
            f"{key}={value}" for key, value in control["stop_fields"].items())
    else:
        trace_line = (
            "TX_BURST_TIMING clock=micros_gate_readback radio_off=1 trace_complete=1 "
            "edge_count=8 expected_count=8 overflow=0 max_lateness_us=100 "
            "edges_us=1:95:100,0:10095:10100,1:20095:20100,0:30095:30100,"
            "1:40095:40100,0:50095:50100,1:60095:60100,0:70095:70100"
        )
        stop_fields = {
            "reason": "pattern-complete", "previous_active": "1", "tx_mode": "toneburst",
            "radio": "off", "shutdown_checks_passed": "1", "gate_off_readback": "1",
            "pbus_teardown_ok": "1", "manual_mode_off_readback": "1",
            "wifi_off_readback": "1", "tx_clock_disable_issued": "1",
            "tx_clock_readback": "false",
        }
        control.update({
            "receiver_bankstart_line_received_monotonic_ns": bankstart_ns,
            "start_command_write_start_monotonic_ns": bankstart_ns + 2_100_000,
            "start_command_write_complete_monotonic_ns": bankstart_ns + 3_000_000,
            "gate_on_readback_ack_received_monotonic_ns": bankstart_ns + 5_000_000,
            "gate_on_readback_acknowledged": True,
            "start_command": "TX START",
            "pre_gate_start_ack": "TX_BURST_ACK profile=4x10ms gate=off",
            "gate_on_readback_response":
                "TX_BURST_STARTED profile=4x10ms gate_on_readback=1",
            "host_bankstart_to_gate_ack_ms": 5.0,
            "host_bankstart_to_gate_ack_gate": "PASS",
            "source_started_after_receiver_bankstart": True,
            "shutdown_checks_passed": True,
            "timing_trace_passed": True,
            "stop_fields": stop_fields,
            "stop_response": "TX_STOPPED " + " ".join(
                f"{key}={value}" for key, value in stop_fields.items()),
            "timing_trace_wire_line": trace_line,
            "timing_trace": analyzer.parse_toneburst_timing_line(trace_line),
        })
    return control


def _target_status(alias: str) -> dict:
    if alias in "AC":
        info = {
            "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
            "radio": "off", "serial_baud": 115200, "channel": 0,
            "rx_pll_offset_units": 0, "map_safe": True,
            "raw32_bank_capable": True, "raw32_bank_rows": 32,
            "raw32_bank_samples_per_row": 64,
        }
        return {"result": "PASS", "radio_off_verified": True, "final": info}
    info = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
        "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
        "radio": "off", "channel": 0, "center_mhz": 0,
        "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }
    return {"result": "PASS", "radio_off_verified": True, "final_info": info}


def _complete_fixture(root: Path) -> tuple[Path, Path, dict, dict]:
    seed = 20261202
    schedule = method.make_schedule(seed)
    plan_path = root / "preregistration.json"
    output_root = root.relative_to(ROOT).as_posix()
    restore_profiles = {
        "A": {"firmware": "sdr8266-rawburst", "version": "0.1.3",
              "cpu_mhz": 80, "baud": 115200},
        "B": {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
              "cpu_mhz": 80, "baud": 115200},
        "C": {"firmware": "sdr8266-rawburst", "version": "0.1.5",
              "cpu_mhz": 160, "baud": 460800},
    }
    plan = {"schema": "sdr8266-raw32-q-transfer-plan/1", "result": "NOT-RUN",
            "implementation_file_sha256_semantics":
                analyzer.IMPLEMENTATION_HASH_SEMANTICS,
            "schedule_seed": seed, "schedule": schedule,
            "profiles": {
                "receiver": {
                    "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
                    "cpu_mhz": 80, "baud": 115200, "channel": 1,
                    "center_mhz": 2412, "rx_pll_offset_units": 0,
                    "rows": 32, "words_per_row": 64, "words_per_bank": 2048,
                    "row_period_us": 3000,
                },
                "source": {
                    "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
                    "cpu_mhz": 80, "baud": 115200, "channel": 1,
                    "center_mhz": 2412,
                },
            },
            "boards": {
                "A": {"usb_identity_sha256": "A" * 64, "port_at_preflight": "COM21",
                      "restore_profile": restore_profiles["A"]},
                "B": {"usb_identity_sha256": "B" * 64, "port_at_preflight": "COM24",
                      "restore_profile": restore_profiles["B"]},
                "C": {"usb_identity_sha256": "C" * 64, "port_at_preflight": "COM12",
                      "restore_profile": restore_profiles["C"]},
            },
            "outputs": {
                "root": output_root,
                "preregistration": plan_path.relative_to(ROOT).as_posix(),
                "run": (root / "run.json").relative_to(ROOT).as_posix(),
                "analysis": (root / "analysis.json").relative_to(ROOT).as_posix(),
                "restoration": (root / "restoration.json").relative_to(ROOT).as_posix(),
                "postflight_dir": (root / "postflight").relative_to(ROOT).as_posix(),
                "installation": (root / "installation.json").relative_to(ROOT).as_posix(),
            },
            "artifacts": {
                "receiver_target": {
                    "image_file": "firmware/rawburst-bank-runtime-0.1.1.bin",
                    "image_sha256": "R" * 64, "image_bytes": 2048,
                },
                "source_target": {
                    "image_file": "firmware/tx-fixed-2412-timing-0.1.24.bin",
                    "image_sha256": "S" * 64, "image_bytes": 1024,
                },
                **{f"restore_{alias}": {"image_sha256": (alias * 64)[:64]}
                   for alias in "ABC"},
            }}
    plan_path.write_text(json.dumps(plan, indent=2, sort_keys=True), encoding="utf-8")
    acquisition_results, bank_results, banks = [], [], []
    for spec in schedule:
        sequence = spec["sequence"]
        artifacts, q_value = _write_bank(
            root, sequence, spec["condition"] == "bounded-active")
        row = {**spec, "sample_count": 2048, "q_rms": q_value, "artifacts": artifacts}
        acquisition_results.append({**row, "acquisition_integrity": "PASS"})
        bank_results.append(row)
        banks.append({**spec, "result": "PASS", "capture_result": "PASS",
                      "source_control_result": "PASS", "sample_count": 2048,
                      "q_rms": q_value, "source_control_file": artifacts["source_control"]["file"],
                      "artifacts": artifacts})
    restoration = {
        "schema": "sdr8266-raw32-pulse-envelope-restoration/1",
        "result": "PASS", "all_restored": True, "all_board_radio_off": True,
        "restored": {
            alias: {"result": "PASS",
                    "image": {"image_sha256": plan["artifacts"][f"restore_{alias}"]["image_sha256"]}}
            for alias in "ABC"
        },
        "final_safe_off": {alias: {"result": "PASS"} for alias in "ABC"},
    }
    restoration_path = root / "restoration.json"
    restoration_path.write_text(json.dumps(restoration, indent=2, sort_keys=True), encoding="utf-8")
    postflight_dir = root / "postflight"
    postflight_dir.mkdir()
    postflight_receipts = {}
    safe_off = {}
    for alias in "ABC":
        profile = restore_profiles[alias]
        receipt_name = f"board-{alias.lower()}.json"
        postflight_receipts[alias] = receipt_name
        identity = plan["boards"][alias]["usb_identity_sha256"]
        info = {"firmware": profile["firmware"], "version": profile["version"],
                "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "cpu_mhz": profile["cpu_mhz"], "channel": 0, "radio": "off"}
        if alias in "AC":
            info.update({"rx_pll_offset_units": 0, "map_safe": True})
        else:
            info.update({"tx_pll_offset_units": 0, "center_mhz": 0,
                         "tone_gate_off_readback": True, "tx_clock_readback": False,
                         "wifi_off_readback": True, "shutdown_checks_passed": True})
        receipt = {
            "result": "PASS", "device_alias": f"Board {alias}",
            "port": plan["boards"][alias]["port_at_preflight"],
            "usb_identity_sha256": identity,
            "host_serial": {"baud": profile["baud"], "format": "8N1"},
            "firmware": info, "capture_started": False, "rf_stimulus_used": False,
            "radio_off_verified": True,
        }
        (postflight_dir / receipt_name).write_text(
            json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
        safe_off[alias] = {
            "result": "PASS", "device_alias": f"Board {alias}",
            "port": receipt["port"], "usb_identity_sha256": identity,
            "radio_off_verified": True,
        }
    collection = {
        "schema": "sdr8266-raw32-preflight-collection/1", "result": "PASS",
        "preflight_profiles_passed": True, "all_devices_radio_off_verified": True,
        "selected_ports": {alias: plan["boards"][alias]["port_at_preflight"] for alias in "ABC"},
        "usb_identity_sha256_by_alias": {alias: plan["boards"][alias]["usb_identity_sha256"]
                                          for alias in "ABC"},
        "receipts": postflight_receipts, "preflight_safe_off": safe_off,
    }
    collection_path = postflight_dir / "collection.json"
    collection_path.write_text(json.dumps(collection, indent=2, sort_keys=True), encoding="utf-8")
    target_artifact_for = {"A": "receiver_target", "B": "source_target",
                           "C": "receiver_target"}
    installation_boards = {}
    for alias in "ABC":
        artifact_name = target_artifact_for[alias]
        artifact = plan["artifacts"][artifact_name]
        installation_boards[alias] = {
            "alias": alias, "result": "PASS", "flash_attempted": True,
            "target_artifact": artifact_name,
            "flash": {
                "image_file": artifact["image_file"],
                "image_sha256": artifact["image_sha256"],
                "image_bytes": artifact["image_bytes"], "write_verify": "PASS",
                "readback": {"readback_sha256": artifact["image_sha256"],
                             "readback_bytes": artifact["image_bytes"]},
                "readback_sha256_check": "PASS",
            },
            "target_info": _target_status(alias),
        }
    runtime_ports = {alias: plan["boards"][alias]["port_at_preflight"]
                     for alias in "ABC"}
    installation = {
        "schema": "sdr8266-raw32-q-transfer-installation/1",
        "result": "PASS", "flash_attempted_any": True,
        "ports": runtime_ports, "boards": installation_boards,
    }
    installation_path = root / "installation.json"
    installation_path.write_text(
        json.dumps(installation, indent=2, sort_keys=True), encoding="utf-8")
    run = {
        "schema": "sdr8266-raw32-q-transfer-run/1", "result": "PASS",
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _sha(plan_path.read_bytes()),
        "installation_receipt": installation_path.name,
        "ports": runtime_ports,
        "usb_identity_sha256_by_alias": {
            alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"},
        "target_status_before_run": {
            alias: _target_status(alias) for alias in "ABC"},
        "schedule_seed": seed, "schedule": schedule, "banks": banks,
        "acquisition_results": acquisition_results, "bank_results": bank_results,
        "restoration_result": "PASS", "all_restored": True,
        "restoration_file": restoration_path.relative_to(ROOT).as_posix(),
        "restoration_sha256": _sha(restoration_path.read_bytes()),
        "all_restored_radios_off": True, "postflight_result": "PASS",
        "postflight": {
            "identity_match": True, "profiles_and_safe_off_passed": True,
            "all_devices_radio_off_verified": True,
            "collection_file": collection_path.relative_to(ROOT).as_posix(),
            "collection_sha256": _sha(collection_path.read_bytes()),
        },
    }
    run_path = root / "run.json"
    run_path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")
    return plan_path, run_path, plan, run


def _rewrite_source_control(root: Path, run_path: Path, run: dict,
                            sequence: int, update) -> None:
    row = next(item for item in run["banks"] if item["sequence"] == sequence)
    source_path = root / row["source_control_file"]
    control = json.loads(source_path.read_text(encoding="utf-8"))
    update(control)
    source_path.write_text(json.dumps(control, indent=2, sort_keys=True), encoding="utf-8")
    binding = {"file": source_path.name, "sha256": _sha(source_path.read_bytes()),
               "bytes": source_path.stat().st_size}
    for group in (run["banks"], run["acquisition_results"], run["bank_results"]):
        for item in group:
            if item["sequence"] == sequence:
                item["artifacts"]["source_control"] = binding
    run_path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")


def _downgrade_bank_to_010(root: Path, run_path: Path, run: dict, sequence: int) -> None:
    row = next(item for item in run["banks"] if item["sequence"] == sequence)
    metadata_path = root / row["artifacts"]["metadata"]["file"]
    sidecar_path = root / row["artifacts"]["bank_receipt"]["file"]
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    row_status = analyzer.raw32_bank_q.rawburst_bank.ROW_STATUS_OK
    rows = []
    metadata_parts = []
    for row_number in range(32):
        start_us = 1_000 + row_number * 2_200
        elapsed_cycles = 800
        rows.append({
            "row": row_number, "start_us": start_us,
            "expected_start_us": start_us, "lateness_us": 0,
            "elapsed_cycles": elapsed_cycles, "status_word": row_status,
            "changed": 64,
        })
        metadata_parts.append(struct.pack("<IIII", start_us, elapsed_cycles,
                                          row_status, 64))
    metadata = b"".join(metadata_parts)
    metadata_path.write_bytes(metadata)
    metadata_crc = _crc(metadata)
    sidecar["initial_info"]["version"] = "BANK32-0.1.0"
    sidecar["initial_info"].update({
        "raw32_bank_period_us": 2_200,
        "raw32_bank_metadata_bytes": 512,
        "raw32_bank_time_sync": False,
    })
    sidecar["bank_profile"].update({
        "version": "BANK32-0.1.0", "metadata_bytes": 512,
        "period_us": 2_200, "time_sync": False,
    })
    sidecar["data"].update({"metadata_bytes": 512,
                            "metadata_crc32": int(metadata_crc, 16)})
    sidecar["start"]["period_us"] = 2_200
    sidecar["rows"] = rows
    sidecar["end"]["acquisition_us"] = 100_000
    sidecar["metadata_sha256"] = _sha(metadata)
    sidecar["metadata_crc32_host"] = metadata_crc
    sidecar_path.write_text(json.dumps(sidecar, indent=2, sort_keys=True), encoding="utf-8")
    metadata_binding = {"file": metadata_path.name, "sha256": _sha(metadata),
                        "bytes": len(metadata)}
    sidecar_binding = {"file": sidecar_path.name, "sha256": _sha(sidecar_path.read_bytes()),
                       "bytes": sidecar_path.stat().st_size}
    for group in (run["banks"], run["acquisition_results"], run["bank_results"]):
        for item in group:
            if item["sequence"] == sequence:
                item["artifacts"]["metadata"] = metadata_binding
                item["artifacts"]["bank_receipt"] = sidecar_binding
    run_path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")


class Raw32QTransferIndependentAnalyzerTests(unittest.TestCase):
    def test_analysis_output_must_match_frozen_path(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            plan_path, _run_path, plan, _run = _complete_fixture(Path(temporary))
            with self.assertRaisesRegex(ValueError, "exact path frozen in the plan"):
                analyzer._validate_output_path(plan_path, plan, Path(temporary) / "other.json")

    def test_complete_replay_keeps_integrity_controls_and_q_gates_separate(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            plan_path, run_path, _, _ = _complete_fixture(Path(temporary))
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["gates"]["acquisition_integrity"], "PASS")
        self.assertEqual(result["gates"]["target_installation_and_readback"], "PASS")
        self.assertEqual(result["gates"]["source_control"], "PASS")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "PASS")
        self.assertEqual(result["gates"]["cross_device_clock_map"], "NOT-REQUIRED")
        self.assertEqual(result["counts"]["independently_validated_banks"], 24)
        self.assertEqual(result["counts"]["active_start_commands"], 8)
        self.assertEqual(result["counts"]["commanded_gate_on_upper_bound_ms"], 320)

    def test_receiver_safe_off_status_accepts_unreported_center_field(self) -> None:
        status = _target_status("A")
        self.assertNotIn("center_mhz", status["final"])
        self.assertTrue(analyzer._target_info_passes("A", status))

    def test_receiver_safe_off_status_rejects_explicit_nonzero_center(self) -> None:
        status = _target_status("C")
        status["final"]["center_mhz"] = 24
        self.assertFalse(analyzer._target_info_passes("C", status))

    def test_supplemental_analysis_path_preserves_primary_report(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, _run_path, plan, _run = _complete_fixture(root)
            frozen = root / "analysis.json"
            frozen.write_text("{}\n", encoding="utf-8")
            accepted = analyzer._validate_supplemental_output_path(
                plan_path, plan, root / "analysis-corrected.json")
            self.assertEqual(accepted, root / "analysis-corrected.json")
            with self.assertRaisesRegex(ValueError, "analysis-corrected.json"):
                analyzer._validate_supplemental_output_path(
                    plan_path, plan, root / "other.json")

    def test_source_initial_info_must_match_frozen_tx_profile(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = run["banks"][0]["sequence"]
            _rewrite_source_control(
                root, run_path, run, sequence,
                lambda control: control["initial_info"].update({"version": "0.1.18"}))
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_text_without_raw_capture_receipt_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")
            _rewrite_source_control(
                root, run_path, run, sequence,
                lambda control: control.pop("arm_response_capture"))
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_capture_chunks_must_reconstruct_exact_raw_bytes(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")

            def corrupt_chunk(control: dict) -> None:
                capture = control["arm_response_capture"]["lines"][0]
                capture["reads"][1]["data_hex"] = "58"

            _rewrite_source_control(root, run_path, run, sequence, corrupt_chunk)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_capture_requires_exact_crlf_terminator(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")

            def replace_crlf_with_lf(control: dict) -> None:
                capture = control["arm_response_capture"]["lines"][0]
                raw = bytes.fromhex(capture["raw_bytes_hex"])
                capture["reads"].pop(-2)
                raw = raw[:-2] + b"\n"
                capture["raw_bytes_hex"] = raw.hex().upper()
                capture["raw_bytes_length"] = len(raw)
                capture["terminator"] = "LF"

            _rewrite_source_control(root, run_path, run, sequence, replace_crlf_with_lf)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_partial_capture_is_rejected_even_with_text_fallback(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")

            def truncate_capture(control: dict) -> None:
                capture = control["arm_response_capture"]["lines"][0]
                raw = bytes.fromhex(capture["raw_bytes_hex"])[:24]
                capture["reads"] = capture["reads"][:25]
                capture["raw_bytes_hex"] = raw.hex().upper()
                capture["raw_bytes_length"] = len(raw)
                capture["completion_reason"] = "deadline"
                capture["complete_line"] = False
                capture["terminator"] = None

            _rewrite_source_control(root, run_path, run, sequence, truncate_capture)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_read_timeout_must_fit_remaining_absolute_deadline(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")

            def overrun_last_read_timeout(control: dict) -> None:
                receipt = control["arm_response_capture"]
                capture = receipt["lines"][0]
                final_read = capture["reads"][-1]
                final_read["start_monotonic_ns"] = receipt["deadline_monotonic_ns"] - 10_000_000
                final_read["complete_monotonic_ns"] = receipt["deadline_monotonic_ns"] - 9_000_000
                final_read["timeout_s_applied"] = 0.05
                capture["completed_monotonic_ns"] = receipt["deadline_monotonic_ns"] - 8_000_000
                receipt["response_complete_monotonic_ns"] = capture["completed_monotonic_ns"]
                receipt["completed_monotonic_ns"] = capture["completed_monotonic_ns"] + 1_000
                control["arm_response_received_monotonic_ns"] = \
                    capture["completed_monotonic_ns"]

            _rewrite_source_control(root, run_path, run, sequence,
                                    overrun_last_read_timeout)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_read_duration_must_fit_its_timeout_and_scheduling_tolerance(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")

            def stretch_first_read(control: dict) -> None:
                receipt = control["arm_response_capture"]
                capture = receipt["lines"][0]
                reads = capture["reads"]
                first = reads[0]
                allowed_ns = int((first["timeout_s_applied"] +
                                  analyzer.TX_ARM_READ_OVERRUN_TOLERANCE_S) *
                                 1_000_000_000)
                old_complete_ns = first["complete_monotonic_ns"]
                first["complete_monotonic_ns"] = first["start_monotonic_ns"] + allowed_ns + 1
                delta_ns = first["complete_monotonic_ns"] - old_complete_ns
                for read in reads[1:]:
                    read["start_monotonic_ns"] += delta_ns
                    read["complete_monotonic_ns"] += delta_ns
                capture["completed_monotonic_ns"] += delta_ns
                receipt["response_complete_monotonic_ns"] += delta_ns
                receipt["completed_monotonic_ns"] += delta_ns
                control["arm_response_received_monotonic_ns"] += delta_ns

            _rewrite_source_control(root, run_path, run, sequence, stretch_first_read)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_line_completion_after_deadline_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")

            def finish_after_deadline(control: dict) -> None:
                receipt = control["arm_response_capture"]
                capture = receipt["lines"][0]
                capture["completed_monotonic_ns"] = receipt["deadline_monotonic_ns"] + 1
                receipt["response_complete_monotonic_ns"] = \
                    capture["completed_monotonic_ns"]
                receipt["completed_monotonic_ns"] = capture["completed_monotonic_ns"] + 1
                control["arm_response_received_monotonic_ns"] = \
                    capture["completed_monotonic_ns"]

            _rewrite_source_control(root, run_path, run, sequence, finish_after_deadline)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_arm_ack_rejects_consistently_misprofiled_thirteen_field_line(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "arm-only")

            def change_wire_and_summary(control: dict) -> None:
                fields = analyzer.TX_ARM_EXPECTED_FIELDS.copy()
                fields["center_mhz"] = "2413"
                line = "TX_ARMED " + " ".join(
                    f"{key}={value}" for key, value in fields.items())
                write_complete = control["arm_command_write_complete_monotonic_ns"]
                control["arm_response"] = line
                control["arm_response_capture"] = _arm_capture_receipt(
                    line, write_complete, fields)
                control["arm_response_received_monotonic_ns"] = \
                    control["arm_response_capture"]["response_complete_monotonic_ns"]

            _rewrite_source_control(root, run_path, run, sequence,
                                    change_wire_and_summary)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_source_off_rejects_any_arm_response_timing_receipt(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["condition"] == "source-off")
            _rewrite_source_control(
                root, run_path, run, sequence,
                lambda control: control.update({
                    "arm_response_received_monotonic_ns": 1_234_567}))
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_trace_wire_is_reparsed_and_must_match_saved_fields(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            active = next(row for row in run["banks"] if row["condition"] == "bounded-active")
            sequence = active["sequence"]
            _rewrite_source_control(
                root, run_path, run, sequence,
                lambda control: control.update({
                    "timing_trace_wire_line": control["timing_trace_wire_line"].replace(
                        "max_lateness_us=100", "max_lateness_us=101")
                }))
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_installation_receipt_must_bind_target_source_profile(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, _ = _complete_fixture(root)
            installation_path = root / "installation.json"
            installation = json.loads(installation_path.read_text(encoding="utf-8"))
            installation["boards"]["B"]["target_info"]["final_info"]["version"] = "0.1.18"
            installation_path.write_text(
                json.dumps(installation, indent=2, sort_keys=True), encoding="utf-8")
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["target_installation_and_readback"], "FAIL")
        self.assertEqual(result["gates"]["source_control"], "PASS")
        self.assertEqual(result["result"], "FAIL")

    def test_receiver_capture_must_use_frozen_bank32_version(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            root = Path(temporary)
            plan_path, run_path, _, run = _complete_fixture(root)
            sequence = next(row["sequence"] for row in run["banks"]
                            if row["receiver_alias"] == "A")
            _downgrade_bank_to_010(root, run_path, run, sequence)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["acquisition_integrity"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_plan_requires_normalized_implementation_hash_semantics(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            plan_path, run_path, plan, run = _complete_fixture(Path(temporary))
            plan["implementation_file_sha256_semantics"] = "raw worktree bytes"
            plan_path.write_text(json.dumps(plan, indent=2, sort_keys=True), encoding="utf-8")
            run["preregistration_sha256"] = _sha(plan_path.read_bytes())
            run_path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "normalized UTF-8/LF"):
                analyzer.analyze(plan_path, run_path)

    def test_same_condition_source_control_swap_fails_schedule_binding(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            plan_path, run_path, _, run = _complete_fixture(Path(temporary))
            first = run["banks"][0]
            same_cell_other = next(
                row for row in run["banks"][1:]
                if row["receiver_alias"] == first["receiver_alias"] and
                row["condition"] == first["condition"])
            control_path = Path(temporary) / first["source_control_file"]
            control = json.loads(control_path.read_text(encoding="utf-8"))
            control["sequence"] = same_cell_other["sequence"]
            control_path.write_text(json.dumps(control, indent=2, sort_keys=True), encoding="utf-8")
            binding = {"file": control_path.name, "sha256": _sha(control_path.read_bytes()),
                       "bytes": control_path.stat().st_size}
            sequence = first["sequence"]
            for group in (run["banks"], run["acquisition_results"], run["bank_results"]):
                for row in group:
                    if row["sequence"] == sequence:
                        row["artifacts"]["source_control"] = binding
            run_path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["acquisition_integrity"], "PASS")
        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")

    def test_payload_mutation_fails_integrity_and_excludes_it_from_q_gate(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            plan_path, run_path, _, run = _complete_fixture(Path(temporary))
            payload = Path(temporary) / run["banks"][0]["artifacts"]["payload"]["file"]
            changed = bytearray(payload.read_bytes())
            changed[0] ^= 1
            payload.write_bytes(changed)
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["acquisition_integrity"], "FAIL")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")
        self.assertEqual(result["result"], "FAIL")

    def test_restoration_receipt_mutation_fails_closeout_gate(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            plan_path, run_path, _, run = _complete_fixture(Path(temporary))
            restoration_path = Path(temporary) / "restoration.json"
            restoration = json.loads(restoration_path.read_text(encoding="utf-8"))
            restoration["restored"]["C"]["image"]["image_sha256"] = "0" * 64
            restoration_path.write_text(
                json.dumps(restoration, indent=2, sort_keys=True), encoding="utf-8")
            run["restoration_sha256"] = _sha(restoration_path.read_bytes())
            run_path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["acquisition_integrity"], "PASS")
        self.assertEqual(result["gates"]["restoration_and_all_board_radio_off"], "FAIL")
        self.assertEqual(result["result"], "FAIL")

    def test_ack_outside_frozen_window_fails_source_gate_without_retuning_q(self) -> None:
        with tempfile.TemporaryDirectory(dir=PHYSICAL_ROOT) as temporary:
            plan_path, run_path, _, run = _complete_fixture(Path(temporary))
            active = next(row for row in run["banks"] if row["condition"] == "bounded-active")
            source_path = Path(temporary) / active["source_control_file"]
            control = json.loads(source_path.read_text(encoding="utf-8"))
            control["gate_on_readback_ack_received_monotonic_ns"] = (
                control["receiver_bankstart_line_received_monotonic_ns"] + 20_000_000)
            control["host_bankstart_to_gate_ack_ms"] = 20.0
            source_path.write_text(json.dumps(control, indent=2, sort_keys=True), encoding="utf-8")
            new_binding = {"file": source_path.name, "sha256": _sha(source_path.read_bytes()),
                           "bytes": source_path.stat().st_size}
            active_seq = active["sequence"]
            for group in (run["banks"], run["acquisition_results"], run["bank_results"]):
                for row in group:
                    if row["sequence"] == active_seq:
                        row["artifacts"]["source_control"] = new_binding
                        if "source_control_file" in row:
                            row["source_control_file"] = source_path.name
            run_path.write_text(json.dumps(run, indent=2, sort_keys=True), encoding="utf-8")
            result = analyzer.analyze(plan_path, run_path)

        self.assertEqual(result["gates"]["source_control"], "FAIL")
        self.assertEqual(result["gates"]["acquisition_integrity"], "PASS")
        self.assertEqual(result["gates"]["whole_bank_q_transfer"], "INCOMPLETE")
        self.assertEqual(result["result"], "FAIL")


if __name__ == "__main__":
    unittest.main()
