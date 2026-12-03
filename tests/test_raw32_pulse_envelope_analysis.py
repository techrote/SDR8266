from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.duplex_clock_alignment import DeviceClockMap  # noqa: E402
from sdr8266.raw32_pulse_envelope import (  # noqa: E402
    DEFAULT_SCHEDULE_SEED,
    make_schedule,
)
from sdr8266.raw32_pulse_envelope_analysis import (  # noqa: E402
    ANALYSIS_SCHEMA,
    EXPECTED_ANALYSIS_DESIGN,
    EXPECTED_COVERAGE_FAILURE_POLICY,
    EXPECTED_GATE_OFFSETS_US,
    EXPECTED_GATE_STATES,
    EXPECTED_PRE_GATE_ACK,
    EXPECTED_GATE_ON_ACK,
    EXPECTED_SOURCE_ASSOCIATION_SCOPE,
    EXPECTED_START_COMMAND,
    EXPECTED_START_ORDER,
    PLAN_SCHEMA,
    RUN_SCHEMA,
    analyze,
    q64_rows,
)
import sdr8266.raw32_pulse_envelope_analysis as pulse_analysis  # noqa: E402


RX_VERSION = "BANK32-0.1.1"
TX_VERSION = "0.1.24"
BANK_SCHEMA = "sdr8266-raw32-bank-capture/1"
DUPLEX_SCHEMA = "sdr8266-raw32-pulse-envelope-bank/2"
METADATA_ROW = struct.Struct("<IIIII")
STATUS_WORD = (65 << 16) | 64
IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _crc(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08X}"


def _pack_rows(codes: list[int]) -> bytes:
    return b"".join(struct.pack("<I", code & 0x3FF) * 64 for code in codes)


def _sync_exchanges(host_sends: list[int], *, intercept_ns: int) -> list[dict[str, int]]:
    result = []
    for host_send in host_sends:
        device_receive = round((host_send + 100_000 - intercept_ns) / 1_000)
        device_send = device_receive + 100
        result.append({
            "host_send_perf_counter_ns": host_send,
            "device_receive_micros": device_receive & 0xFFFFFFFF,
            "device_send_micros": device_send & 0xFFFFFFFF,
            "host_receive_perf_counter_ns": host_send + 300_000,
        })
    return result


def _clock_sync(bankstart_ns: int, receiver_base_us: int,
                source_base_us: int) -> dict[str, object]:
    profiles = {
        "receiver": ("R", "SYNC\\n", receiver_base_us),
        "source": ("T", "TX SYNC\\n", source_base_us),
    }
    result: dict[str, object] = {
        "schema": "sdr8266-duplex-cpu-clock-sync/1",
        "scope": "software CPU clocks only; not RF/sample-clock alignment or RF edge measurement",
        "max_single_map_empirical_uncertainty_ns": 1_250_000,
        "max_active_combined_empirical_uncertainty_ns": 2_500_000,
    }
    uncertainties = []
    for name, (marker, command, device_base_us) in profiles.items():
        intercept = bankstart_ns - device_base_us * 1_000
        pre = _sync_exchanges(
            [bankstart_ns - 20_000_000, bankstart_ns - 15_000_000,
             bankstart_ns - 10_000_000], intercept_ns=intercept)
        post = _sync_exchanges(
            [bankstart_ns + 101_000_000, bankstart_ns + 106_000_000,
             bankstart_ns + 111_000_000], intercept_ns=intercept)
        mapper = DeviceClockMap.fit([*pre, *post])
        uncertainties.append(mapper.uncertainty_ns)
        result[name] = {
            "marker": marker, "command_ascii": command,
            "pre_exchanges": pre, "post_exchanges": post,
            "fit": mapper.report(),
        }
    result["combined_active_uncertainty_ns"] = sum(uncertainties)
    result["quality_gate"] = "PASS"
    result["quality_gate_scope"] = (
        "empirical software CPU-clock mapping envelope; not a formal bound on path asymmetry or nonlinear drift")
    return result


def _source_profile() -> dict[str, object]:
    return {
        "firmware": "sdr8266-tx-fixed-2412", "version": TX_VERSION,
        "cpu_mhz": 80, "serial_baud": 115200, "channel": 1,
        "center_mhz": 2412, "tone_k": 0, "ask_code": 63,
        "apwr_code": 32, "measured_rf_power": False,
        "start_command": EXPECTED_START_COMMAND,
        "pulse_on_ms": 10, "pulse_gap_ms": 10, "pulse_count": 4,
        "nominal_active_duration_ms": 70, "aggregate_gate_on_ms": 40,
        "hard_stop_ms": 100, "max_gate_readback_lateness_us": 2_000,
        "gate_trace_clock": "micros_gate_readback",
        "start_order": EXPECTED_START_ORDER,
        "max_bankstart_to_gate_ack_ms": 15.0,
        "minimum_tx_start_delay_after_bankstart_ms": 2.0,
        "max_single_sync_uncertainty_ns": 1_250_000,
        "max_combined_sync_uncertainty_ns": 2_500_000,
        "host_gate_on_ack_is_rf_edge_verification": False,
        "pre_gate_ack": {
            "wire_line_body": EXPECTED_PRE_GATE_ACK,
            "emitted_before_first_gate_enable": True,
            "wire_bytes_including_terminator": len(EXPECTED_PRE_GATE_ACK) + 2,
        },
        "post_gate_readback_ack": {
            "wire_line_body": EXPECTED_GATE_ON_ACK,
            "emitted_after_gate_register_on_readback": True,
            "wire_bytes_including_terminator": len(EXPECTED_GATE_ON_ACK) + 2,
        },
    }


def _target_artifact(name: str, digest: str, size: int) -> dict[str, object]:
    return {"image_file": name, "image_sha256": digest * 64, "image_bytes": size}


def _make_plan() -> dict[str, object]:
    seed = DEFAULT_SCHEDULE_SEED
    return {
        "schema": PLAN_SCHEMA, "result": "NOT-RUN", "schedule_seed": seed,
        "boards": {alias: {"usb_identity_sha256": value}
                   for alias, value in IDENTITIES.items()},
        "schedule": make_schedule(seed),
        "receiver_profile_during_run": {
            "firmware": "sdr8266-rawburst", "version": RX_VERSION,
            "cpu_mhz": 80, "serial_baud": 115200, "channel": 1,
            "center_mhz": 2412, "bank_rows": 32, "samples_per_row": 64,
            "metadata_bytes": 640, "binary_cpu_clock_sync": True,
            "first_row_offset_us": 1_000, "row_period_us": 3_000,
            "max_row_lateness_us": 1_000,
        },
        "source_profile_during_run": _source_profile(),
        "analysis_plan": EXPECTED_ANALYSIS_DESIGN,
        "coverage_failure_policy": EXPECTED_COVERAGE_FAILURE_POLICY,
        "post_run_interpretation_gates": [EXPECTED_COVERAGE_FAILURE_POLICY],
        "interpretation_gates": {
            "source_association": EXPECTED_SOURCE_ASSOCIATION_SCOPE,
        },
        "implementation_file_sha256": {
            relative: _sha((ROOT / relative).read_bytes())
            for relative in (
                "python/sdr8266/raw32_pulse_envelope_analysis.py",
                "tools/analyze_raw32_pulse_envelope.py",
            )
        },
        "artifacts": {
            "receiver_target": _target_artifact("receiver-target.bin", "D", 2048),
            "source_target": _target_artifact("source-target.bin", "E", 1536),
            **{f"restore_{alias}": _target_artifact(
                f"restore-{alias}.bin", alias, 1024) for alias in "ABC"},
        },
    }


def _make_bank(directory: Path, spec: dict[str, object], bankstart_ns: int,
               receiver_base_us: int) -> tuple[bytes, bytes, dict[str, object]]:
    condition = str(spec["condition"])
    if condition == "bounded-active":
        codes = []
        for row in range(32):
            start_us = 1_000 + row * 3_000
            end_us = start_us + 10
            # The first gate edge follows the jittered TX START write by 3 ms.
            in_on = any(start + 7_000 <= start_us and end_us <= start + 17_000
                        for start in (0, 20_000, 40_000, 60_000))
            codes.append(80 if in_on else 8)
    else:
        codes = [8] * 32
    payload = _pack_rows(codes)
    row_values = []
    metadata_parts = []
    for row in range(32):
        start_us = 1_000 + row * 3_000
        end_us = start_us + 10
        metadata_parts.append(METADATA_ROW.pack(
            start_us, end_us, 800, STATUS_WORD, 64))
        row_values.append({
            "row": row, "start_us": start_us, "capture_end_us": end_us,
            "expected_start_us": start_us, "lateness_us": 0,
            "elapsed_cycles": 800, "status_word": STATUS_WORD, "changed": 64,
        })
    metadata = b"".join(metadata_parts)
    index = int(spec["bank_index"])
    nonce = f"{index:08X}"
    first_seq = index * 100 + 1
    payload_crc, metadata_crc = _crc(payload), _crc(metadata)
    bank = {
        "schema": BANK_SCHEMA, "result": "PASS", "nonce": nonce,
        "bank_profile": {
            "rows": 32, "samples_per_row": 64, "metadata_bytes": 640,
            "payload_bytes": 8192, "first_us": 1_000, "period_us": 3_000,
            "max_row_lateness_us": 1_000,
            "version": RX_VERSION, "time_sync": True,
        },
        "ready": {"nonce": nonce, "first_seq": first_seq,
                  "rows": 32, "samples": 64, "prefill": "5AA",
                  "prefill_words": 2048, "prefill_mismatches": 0,
                  "prefill_crc32": "F3540FBA", "lease_ms": 1500},
        "start": {"nonce": nonce, "first_seq": first_seq,
                  "rows": 32, "samples": 64, "first_us": 1_000,
                  "period_us": 3_000},
        "data": {"first_seq": first_seq, "rows": 32, "samples": 64,
                 "metadata_bytes": 640, "payload_bytes": 8192,
                 "metadata_crc32": metadata_crc,
                 "payload_crc32": payload_crc, "prefill": "5AA"},
        "rows": row_values,
        "end": {"rows": 32, "changed": 2048, "outside": 0,
                "guard": 0, "radio_off": 1, "lease_ok": 1,
                "missed_deadlines": 0, "prefill_mismatches": 0,
                "metadata_start_lateness_us_max": 0,
                "acquisition_us": 94_010, "epoch_us": receiver_base_us},
        "schedule_timing": {
            "firmware_wait_release_max_lateness_us": 0,
            "row_metadata_start_max_lateness_us": 0,
        },
        "integrity": {key: "PASS" for key in (
            "metadata_crc32", "payload_crc32", "row_count", "row_status",
            "changed_count", "prefill_marker", "schedule_lateness",
            "firmware_end_gates")},
        "initial_info": {"firmware": "sdr8266-rawburst", "version": RX_VERSION,
                         "raw32_bank_time_sync": True},
        "final_info": {"firmware": "sdr8266-rawburst", "version": RX_VERSION,
                       "radio": "off"},
        "radio_off_verified": True,
        "payload_sha256": _sha(payload), "metadata_sha256": _sha(metadata),
        "payload_crc32_host": payload_crc, "metadata_crc32_host": metadata_crc,
    }
    payload_name = f"bank-{index:02d}.raw32"
    directory.joinpath(payload_name).write_bytes(payload)
    directory.joinpath(f"bank-{index:02d}.metadata.bin").write_bytes(metadata)
    directory.joinpath(f"bank-{index:02d}.bank.json").write_text(
        json.dumps(bank, sort_keys=True), encoding="utf-8")
    return payload, metadata, bank


def _make_duplex(spec: dict[str, object], bankstart_ns: int,
                 receiver_base_us: int, source_base_us: int) -> dict[str, object]:
    condition = str(spec["condition"])
    active = condition == "bounded-active"
    prepared = condition != "source-off"
    bankready_ns = bankstart_ns - 2_000_000
    before_hook_ns = bankready_ns + 100_000
    arm_write_ns = before_hook_ns + 20_000
    arm_complete_ns = arm_write_ns + 10_000
    arm_ack_ns = arm_complete_ns + 80_000
    before_complete_ns = arm_ack_ns + 30_000 if prepared else before_hook_ns + 50_000
    before_write_ns = before_complete_ns + 10_000
    before_write_complete_ns = before_write_ns + 10_000
    go_write_ns = before_write_complete_ns + 100_000
    go_complete_ns = go_write_ns + 10_000
    bankend_ns = bankstart_ns + 95_000_000
    source_stop_ns = bankend_ns + 500_000
    trace_received_ns = source_stop_ns + 100_000
    receiver_intercept = bankstart_ns - receiver_base_us * 1_000
    source_intercept = bankstart_ns - source_base_us * 1_000
    sync = _clock_sync(bankstart_ns, receiver_base_us, source_base_us)
    control: dict[str, object] = {
        "schema": "sdr8266-tx-pulse-envelope-control/2",
        "condition": condition, "source_alias": "B",
        "receiver_alias": str(spec["receiver"]),
        "initial_radio_off_verified": True, "radio_off_verified": True,
        "initial_info": {"firmware": "sdr8266-tx-fixed-2412",
                         "version": TX_VERSION, "radio": "off"},
        "final_info": {"firmware": "sdr8266-tx-fixed-2412",
                       "version": TX_VERSION, "radio": "off"},
        "source_event_passed": True,
        "arm_command_sent": prepared, "arm_verified": prepared,
        "start_command_sent": active,
        "receiver_before_go_hook_start_monotonic_ns": before_hook_ns,
        "receiver_before_go_write_hook_start_monotonic_ns": before_write_ns,
        "receiver_bankstart_line_received_monotonic_ns": bankstart_ns,
        "tx_start_not_before_delay_ms": 2.0,
        "tx_start_not_before_host_monotonic_ns": bankstart_ns + 2_000_000,
    }
    if prepared:
        control.update({
            "arm_command_write_start_monotonic_ns": arm_write_ns,
            "arm_command_write_complete_monotonic_ns": arm_complete_ns,
            "arm_response_received_monotonic_ns": arm_ack_ns,
        })
    stop_fields: dict[str, str]
    if condition == "arm-only":
        stop_fields = {"reason": "emergency-stop", "previous_active": "0",
                       "tx_mode": "none"}
    elif active:
        stop_fields = {"reason": "pattern-complete", "previous_active": "1",
                       "tx_mode": "toneburst"}
        trace_epoch = (source_base_us + 7_000) & 0xFFFFFFFF
        edges = [
            {"gate_on": gate, "request_offset_us": offset,
             "readback_offset_us": offset + 2, "actual_offset_us": offset + 2}
            for gate, offset in zip(EXPECTED_GATE_STATES, EXPECTED_GATE_OFFSETS_US)
        ]
        pre_ack_ns = bankstart_ns + 5_000_000
        gate_ack_ns = bankstart_ns + 8_000_000
        pre_ack, gate_ack = EXPECTED_PRE_GATE_ACK, EXPECTED_GATE_ON_ACK
        control.update({
            "timing_trace_passed": True,
            "timing_trace": {
                "schema": "sdr8266-tx-burst-timing-trace/1",
                "trace_integrity": "PASS", "trace_completion": "COMPLETE",
                "radio_off_result": "PASS", "clock": "micros_gate_readback",
                "epoch_us": trace_epoch, "edge_count": 8,
                "expected_edge_count": 8, "overflow": False,
                "max_lateness_us": 2, "edges": edges,
                "edge_brackets_available": True,
                "schedule_errors_us": [2] * 8,
                "rf_edge_measured": False,
                "rf_power_or_frequency_calibrated": False,
            },
            "pre_gate_start_ack": pre_ack,
            "gate_on_readback_response": gate_ack,
            "gate_on_readback_acknowledged": True,
            "source_started_after_receiver_bankstart": True,
            "start_command_write_start_monotonic_ns": bankstart_ns + 4_000_000,
            "start_command_write_complete_monotonic_ns": bankstart_ns + 4_100_000,
            "pre_gate_start_ack_received_monotonic_ns": pre_ack_ns,
            "gate_on_readback_ack_received_monotonic_ns": gate_ack_ns,
            "host_bankstart_to_gate_ack_ms": 8.0,
            "host_bankstart_to_gate_ack_gate": "PASS",
            "host_bankstart_to_gate_ack_scope": (
                "host monotonic BANKSTART-receipt-to-gate-register-readback ACK; "
                "not an RF edge or shared sample clock"),
            "pre_gate_ack_wire_bytes": len(pre_ack) + 2,
            "gate_on_ack_wire_bytes": len(gate_ack) + 2,
            "start_ack_scope": (
                "host received firmware confirmation of gate-register-on readback; "
                "not an RF edge or measured output"),
            "stop_fields": stop_fields,
            "stop_response_received_monotonic_ns": source_stop_ns,
            "timing_trace_received_monotonic_ns": trace_received_ns,
        })
    else:
        stop_fields = {"reason": "source-off", "previous_active": "0",
                       "tx_mode": "none"}
    control.setdefault("stop_fields", stop_fields)
    control.setdefault("stop_response_received_monotonic_ns", source_stop_ns)
    return {
        "schema": DUPLEX_SCHEMA, "result": "PASS", "condition": condition,
        "receiver": {"alias": str(spec["receiver"]),
                     "usb_identity_sha256": IDENTITIES[str(spec["receiver"])],
                     "firmware": "sdr8266-rawburst", "version": RX_VERSION},
        "source": {"alias": "B", "usb_identity_sha256": IDENTITIES["B"],
                   "firmware": "sdr8266-tx-fixed-2412", "version": TX_VERSION},
        "controlled_tx_operator_enabled": True,
        "capture_result": "PASS", "capture": {
            "result": "PASS", "radio_off_verified": True,
            "host_timing": {
                "bankready_line_received_monotonic_ns": bankready_ns,
                "before_go_hook_start_monotonic_ns": before_hook_ns,
                "before_go_hook_complete_monotonic_ns": before_complete_ns,
                "before_go_write_hook_start_monotonic_ns": before_write_ns,
                "before_go_write_hook_complete_monotonic_ns": before_write_complete_ns,
                "go_write_start_monotonic_ns": go_write_ns,
                "go_write_complete_monotonic_ns": go_complete_ns,
                "bankstart_line_received_monotonic_ns": bankstart_ns,
                "after_start_hook_start_monotonic_ns": bankstart_ns + 10_000,
                "after_start_hook_complete_monotonic_ns": (
                    bankstart_ns + 8_100_000 if active else bankstart_ns + 50_000),
                "bankdata_header_received_monotonic_ns": bankstart_ns + 94_100_000,
                "binary_complete_monotonic_ns": bankstart_ns + 94_500_000,
                "bankend_line_received_monotonic_ns": bankend_ns,
            },
        },
        "source_control_result": "PASS",
        "source_control": control,
        "clock_sync": sync,
    }


def _write_artifact_receipt(artifact: dict[str, object]) -> dict[str, object]:
    return {
        **artifact, "write_verify": "PASS", "readback_sha256_check": "PASS",
        "readback": {"readback_sha256": artifact["image_sha256"],
                     "readback_bytes": artifact["image_bytes"]},
    }


def _make_run(directory: Path) -> tuple[Path, Path, list[dict[str, object]]]:
    plan = _make_plan()
    plan_path = directory / "preregistration.json"
    plan_path.write_text(json.dumps(plan, sort_keys=True), encoding="utf-8")
    plan_hash = _sha(plan_path.read_bytes())
    run_banks: list[dict[str, object]] = []
    for spec in plan["schedule"]:
        index = int(spec["bank_index"])
        bankstart_ns = 1_000_000_000 + index * 200_000_000
        receiver_base_us = 1_000_000 + index * 500_000
        source_base_us = 2_000_000 + index * 400_000
        payload, metadata, _ = _make_bank(
            directory, spec, bankstart_ns, receiver_base_us)
        duplex = _make_duplex(spec, bankstart_ns,
                              receiver_base_us, source_base_us)
        duplex_path = directory / f"bank-{index:02d}.duplex.json"
        duplex_path.write_text(json.dumps(duplex, sort_keys=True), encoding="utf-8")
        run_banks.append({
            **spec, "result": "PASS", "payload_file": f"bank-{index:02d}.raw32",
            "duplex_file": duplex_path.name,
            "artifact_sha256": {
                "payload": _sha(payload), "metadata": _sha(metadata),
                "bank": _sha((directory / f"bank-{index:02d}.bank.json").read_bytes()),
                "duplex": _sha(duplex_path.read_bytes()),
            },
        })

    restoration = {
        "result": "PASS", "all_restored": True, "all_board_radio_off": True,
        "restored": {
            alias: {"result": "PASS", "image": plan["artifacts"][f"restore_{alias}"],
                    "flash": _write_artifact_receipt(
                        plan["artifacts"][f"restore_{alias}"])}
            for alias in "ABC"
        },
        "final_safe_off": {
            alias: {"result": "PASS", "status": {
                "radio_off_verified": True,
                "firmware": {"radio": "off"},
            }} for alias in "ABC"
        },
    }
    restoration_path = directory / "restoration.json"
    restoration_path.write_text(json.dumps(restoration), encoding="utf-8")
    installation_boards = {}
    for alias in "ABC":
        target_name = "source_target" if alias == "B" else "receiver_target"
        target = plan["artifacts"][target_name]
        info = ({"firmware": "sdr8266-tx-fixed-2412", "version": TX_VERSION,
                 "radio": "off"} if alias == "B" else
                {"firmware": "sdr8266-rawburst", "version": RX_VERSION,
                 "radio": "off"})
        installation_boards[alias] = {
            "result": "PASS", "target_artifact": target_name,
            "flash": _write_artifact_receipt(target),
            "target_info": ({"radio_off_verified": True, "final_info": info}
                            if alias == "B" else
                            {"radio_off_verified": True, "final": info}),
        }
    installation_path = directory / "installation.json"
    installation_path.write_text(json.dumps({
        "result": "PASS", "flash_attempted_any": True,
        "boards": installation_boards,
    }), encoding="utf-8")
    run = {
        "schema": RUN_SCHEMA, "result": "PASS",
        "preregistration_sha256": plan_hash,
        "usb_identity_sha256_by_alias": IDENTITIES,
        "schedule": plan["schedule"], "banks": run_banks,
        "installation_receipt": installation_path.name,
        "restoration_receipt": restoration_path.name,
        "restoration_result": "PASS", "all_restored": True,
        "all_restored_radios_off": True,
        "closeout_safe_off": {
            alias: {"radio_off_verified": True} for alias in "ABC"},
    }
    run_path = directory / "run.json"
    run_path.write_text(json.dumps(run, sort_keys=True), encoding="utf-8")
    return plan_path, run_path, run_banks


def _tamper_duplex(root: Path, run_path: Path,
                   bank: dict[str, object], edit) -> None:
    duplex_path = root / str(bank["duplex_file"])
    duplex = json.loads(duplex_path.read_text(encoding="utf-8"))
    edit(duplex)
    duplex_path.write_text(json.dumps(duplex, sort_keys=True), encoding="utf-8")
    run_value = json.loads(run_path.read_text(encoding="utf-8"))
    record = next(row for row in run_value["banks"]
                  if row["bank_index"] == bank["bank_index"])
    record["artifact_sha256"]["duplex"] = _sha(duplex_path.read_bytes())
    run_path.write_text(json.dumps(run_value, sort_keys=True), encoding="utf-8")


class Raw32PulseEnvelopeMetricTests(unittest.TestCase):
    def test_q64_uses_signed_10_bit_iq_and_returns_one_value_per_row(self) -> None:
        payload = struct.pack("<I", 0x200) * (32 * 64)
        values = q64_rows(payload)
        self.assertEqual(len(values), 32)
        self.assertTrue(all(value == 1.0 for value in values))

    def test_q64_rejects_wrong_payload_length(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly 8192 bytes"):
            q64_rows(b"\0" * 8191)


class Raw32PulseEnvelopeReplayTests(unittest.TestCase):
    def test_valid_complete_run_with_inadequate_coverage_is_postrun_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan, run, _ = _make_run(root)
            classify = pulse_analysis._classify_bank_rows

            def miss_coverage(bank, *args, **kwargs):
                classified = classify(bank, *args, **kwargs)
                if bank["bank_index"] == 1:
                    bank["timing_coverage"]["pass"] = False
                return classified

            with patch.object(pulse_analysis, "_classify_bank_rows",
                              side_effect=miss_coverage):
                result = analyze(plan, run)

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["bank_count"], 24)
        self.assertEqual(result["timing_coverage_result"], "INCONCLUSIVE-TIMING-COVERAGE")
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE-TIMING-COVERAGE")
        self.assertTrue(all(
            screen["screen_gate"] == "INCONCLUSIVE"
            for screen in result["source_association_screen"].values()))

    def test_complete_v3_fixture_classifies_rows_and_reports_block_screens(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan, run, rows = _make_run(root)
            result = analyze(plan, run)

        self.assertEqual(result["schema"], ANALYSIS_SCHEMA)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(
            result["scientific_disposition"],
            "DESCRIPTIVE-SOURCE-ASSOCIATED-ON-GAP-CODE-RESPONSE")
        self.assertEqual(result["timing_coverage_result"], "PASS")
        self.assertIn("not formal timing guarantees", result["timing_classification_scope"])
        self.assertEqual(result["bank_count"], 24)
        self.assertEqual(len(result["banks"]), 24)
        self.assertEqual(len(result["banks"][0]["row_q64"]), 32)
        self.assertEqual(len(result["banks"][0]["row_classification"]), 32)
        for receiver in ("A", "C"):
            self.assertEqual(result["source_association_screen"][receiver]["screen_gate"], "PASS")
            self.assertEqual(
                result["source_association_screen"][receiver]["qualifying_blocks"], 4)
        active = next(item for item in result["banks"]
                      if item["condition"] == "bounded-active")
        active_delay_ns = (active["tx_start_command_write_host_monotonic_ns"] -
                           active["bankstart_host_monotonic_ns"])
        self.assertEqual(active["matched_start_offset_from_bankstart_ns"], active_delay_ns)
        matched_control = next(
            item for item in result["banks"]
            if item["receiver"] == active["receiver"] and
               item["block"] == active["block"] and
               item["condition"] == "source-off")
        self.assertEqual(
            matched_control["matched_start_offset_from_bankstart_ns"], active_delay_ns)
        self.assertEqual(
            matched_control["matched_template_anchor_host_monotonic_ns"],
            matched_control["bankstart_host_monotonic_ns"] + active_delay_ns)
        self.assertGreater(active["q64_on_minus_gap"], 0)
        self.assertGreaterEqual(
            active["timing_coverage"]["inside_observed_on_envelope_rows"], 4)
        self.assertGreaterEqual(
            active["timing_coverage"]["inside_observed_gap_envelope_rows"], 4)
        self.assertEqual(len(rows), 24)

    def test_tampered_payload_is_rejected_before_computation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, run, rows = _make_run(root)
            payload = root / str(rows[0]["payload_file"])
            changed = bytearray(payload.read_bytes())
            changed[0] ^= 1
            payload.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "SHA-256 differs from run receipt"):
                analyze(root / "preregistration.json", run)

    def test_overlapping_gate_write_brackets_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, run, rows = _make_run(root)
            active = next(row for row in rows if row["condition"] == "bounded-active")

            def overlap(duplex: dict[str, object]) -> None:
                edges = duplex["source_control"]["timing_trace"]["edges"]
                edges[1]["request_offset_us"] = edges[0]["readback_offset_us"] - 1

            _tamper_duplex(root, run, active, overlap)
            with self.assertRaisesRegex(ValueError, "active TX edge bracket is invalid"):
                analyze(root / "preregistration.json", run)

    def test_arm_ack_after_go_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, run, rows = _make_run(root)
            active = next(row for row in rows if row["condition"] == "bounded-active")

            def move_arm_ack_after_go(duplex: dict[str, object]) -> None:
                timing = duplex["capture"]["host_timing"]
                duplex["source_control"]["arm_response_received_monotonic_ns"] = (
                    timing["go_write_start_monotonic_ns"] + 1)

            _tamper_duplex(root, run, active, move_arm_ack_after_go)
            with self.assertRaisesRegex(ValueError, "ARM acknowledgement did not complete"):
                analyze(root / "preregistration.json", run)

    def test_wrong_clock_sync_marker_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, run, rows = _make_run(root)
            active = next(row for row in rows if row["condition"] == "bounded-active")

            def tamper_marker(duplex: dict[str, object]) -> None:
                duplex["clock_sync"]["receiver"]["marker"] = "T"

            _tamper_duplex(root, run, active, tamper_marker)
            with self.assertRaisesRegex(ValueError, "receiver SYNC exchanges do not bracket"):
                analyze(root / "preregistration.json", run)

    def test_unbalanced_schedule_and_changed_analysis_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan, run, _ = _make_run(root)
            plan_value = json.loads(plan.read_text(encoding="utf-8"))
            plan_value["schedule"].pop()
            plan.write_text(json.dumps(plan_value, sort_keys=True), encoding="utf-8")
            run_value = json.loads(run.read_text(encoding="utf-8"))
            run_value["preregistration_sha256"] = _sha(plan.read_bytes())
            run.write_text(json.dumps(run_value, sort_keys=True), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "run schedule differs"):
                analyze(plan, run)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan, run, _ = _make_run(root)
            plan_value = json.loads(plan.read_text(encoding="utf-8"))
            plan_value["analysis_plan"]["relative_phase"] = "align the clocks"
            plan.write_text(json.dumps(plan_value, sort_keys=True), encoding="utf-8")
            run_value = json.loads(run.read_text(encoding="utf-8"))
            run_value["preregistration_sha256"] = _sha(plan.read_bytes())
            run.write_text(json.dumps(run_value, sort_keys=True), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "frozen analysis plan differs"):
                analyze(plan, run)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan, run, _ = _make_run(root)
            plan_value = json.loads(plan.read_text(encoding="utf-8"))
            plan_value["coverage_failure_policy"] = "stop immediately on inadequate row coverage"
            plan.write_text(json.dumps(plan_value, sort_keys=True), encoding="utf-8")
            run_value = json.loads(run.read_text(encoding="utf-8"))
            run_value["preregistration_sha256"] = _sha(plan.read_bytes())
            run.write_text(json.dumps(run_value, sort_keys=True), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "frozen coverage policy differs"):
                analyze(plan, run)


if __name__ == "__main__":
    unittest.main()
