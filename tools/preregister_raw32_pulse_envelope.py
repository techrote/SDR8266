#!/usr/bin/env python3
"""Freeze identities, target images, schedule, limits, and analysis for the 24-bank pulse screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_pulse_envelope import DEFAULT_SCHEDULE_SEED, make_schedule  # noqa: E402
from sdr8266.build_provenance import (  # noqa: E402
    RECEIVER_TARGET,
    SOURCE_TARGET,
    TX_SYNC_RESPONSE_LAYOUT,
    verify_target_build_sources,
)
from sdr8266.raw32_pulse_envelope_analysis import (  # noqa: E402
    EXPECTED_COVERAGE_FAILURE_POLICY,
    EXPECTED_ANALYSIS_DESIGN,
    EXPECTED_SOURCE_ASSOCIATION_SCOPE,
    EXPECTED_START_ORDER,
    PLAN_SCHEMA,
)


MAX_PREFLIGHT_AGE_S = 30 * 60
IMPLEMENTATION_FILES = (
    "python/sdr8266/rawburst_bank.py",
    "python/sdr8266/raw32_pulse_envelope.py",
    "python/sdr8266/raw32_pulse_envelope_analysis.py",
    "python/sdr8266/duplex_clock_alignment.py",
    "python/sdr8266/tx_burst_timing.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/build_provenance.py",
    "specimens/rawburst019bankruntime/platformio.ini",
    "specimens/rawburst019bankruntime/src/main.cpp",
    "specimens/tx-burst-timing-0.1.24/platformio.ini",
    "specimens/tx-burst-timing-0.1.24/src/main.cpp",
    "tools/build_rawburst_bank_runtime.py",
    "tools/qualify_rawburst_bank_runtime.py",
    "tools/build_tx_burst_timing_0124_receipt.py",
    "tools/firmware_receipts.py",
    "tools/freeze_raw32_bank_smoke.py",
    "tools/prepare_raw32_preflight.py",
    "tools/preregister_raw32_pulse_envelope.py",
    "tools/run_raw32_bank_smoke.py",
    "tools/run_raw32_pulse_envelope.py",
    "tools/analyze_raw32_pulse_envelope.py",
    "tests/test_rawburst_bank.py",
    "tests/test_build_provenance.py",
    "tests/test_rawburst_bank_runtime_map.py",
    "tests/test_duplex_clock_alignment.py",
    "tests/test_raw32_pulse_envelope.py",
    "tests/test_raw32_pulse_envelope_analysis.py",
    "tests/test_preregister_raw32_pulse_envelope.py",
    "tests/test_run_raw32_pulse_envelope.py",
    "tests/test_tx_burst_timing.py",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _repo_path(path: Path | str, label: str) -> Path:
    candidate = (ROOT / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} must be within the SDR8266 repository")
    return candidate


def _repo_relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _freshness(created_utc: str) -> float:
    try:
        created = datetime.fromisoformat(created_utc.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("preflight collection has an invalid created_utc") from exc
    if created.tzinfo is None:
        raise ValueError("preflight collection timestamp must include a timezone")
    age = (datetime.now(timezone.utc) - created.astimezone(timezone.utc)).total_seconds()
    if age < -5 or age > MAX_PREFLIGHT_AGE_S:
        raise ValueError("preflight collection must be no more than 30 minutes old at freeze")
    return max(0.0, age)


def _preflight(collection_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    collection_path = _repo_path(collection_path, "preflight collection")
    collection = _read_json(collection_path)
    safe_off = collection.get("preflight_safe_off", {})
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            not isinstance(safe_off, dict) or set(safe_off) != set("ABC")):
        raise ValueError("fresh status-only A/B/C preflight and all-board safe-off are required")
    age_s = _freshness(str(collection.get("created_utc", "")))
    ports = collection.get("selected_ports", {})
    identities = collection.get("usb_identity_sha256_by_alias", {})
    if (set(ports) != set("ABC") or set(identities) != set("ABC") or
            len({str(ports[alias]).casefold() for alias in "ABC"}) != 3 or
            len({str(identities[alias]).upper() for alias in "ABC"}) != 3):
        raise ValueError("preflight must positively bind distinct A/B/C CH340 identities and ports")
    for alias in "ABC":
        receipt = safe_off[alias]
        if (not isinstance(receipt, dict) or receipt.get("result") != "PASS" or
                receipt.get("radio_off_verified") is not True or
                receipt.get("port") != ports[alias] or
                receipt.get("usb_identity_sha256", "").upper() !=
                identities[alias].upper()):
            raise ValueError(f"Board {alias} final safe-off receipt differs from its frozen identity")
    aliases: dict[str, Any] = {}
    expected = {
        "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    for alias in "ABC":
        filename = collection.get("receipts", {}).get(alias)
        if not filename:
            raise ValueError(f"preflight has no Board {alias} status receipt")
        receipt_path = _repo_path(collection_path.parent / filename, f"Board {alias} preflight")
        receipt = _read_json(receipt_path)
        info = receipt.get("firmware", {})
        profile = expected[alias]
        host_baud = receipt.get("host_serial", {}).get("baud")
        if (receipt.get("result") != "PASS" or
                receipt.get("usb_identity_sha256", "").upper() != identities[alias].upper() or
                receipt.get("port") != ports[alias] or
                receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False or
                info.get("firmware") != profile[0] or info.get("version") != profile[1] or
                info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
                info.get("cpu_mhz") != profile[2] or host_baud != profile[3] or
                info.get("radio") != "off"):
            raise ValueError(f"Board {alias} preflight profile/identity/off state differs")
        aliases[alias] = {
            "port_at_preflight": ports[alias],
            "usb_identity_sha256": identities[alias].upper(),
            "preflight_profile": {
                "firmware": info["firmware"], "version": info["version"],
                "chip": info["chip"], "cpu_mhz": info["cpu_mhz"],
                "serial_baud": host_baud, "radio": info["radio"],
            },
        }
    bindings = {
        "collection": {"file": _repo_relative(collection_path),
                        "sha256": _sha256(collection_path)},
        "boards": {
            alias: {
                "file": _repo_relative(_repo_path(collection_path.parent /
                                                  collection["receipts"][alias],
                                                  f"Board {alias} preflight")),
                "sha256": _sha256(_repo_path(collection_path.parent /
                                             collection["receipts"][alias],
                                             f"Board {alias} preflight")),
            }
            for alias in "ABC"
        },
    }
    return {"age_seconds_at_freeze": age_s, "aliases": aliases}, bindings


def _build_artifact(receipt_relative: str, image_relative: str | None = None) -> dict[str, Any]:
    receipt_path = _repo_path(receipt_relative, "firmware build receipt")
    receipt = _read_json(receipt_path)
    if receipt.get("result") != "PASS" or receipt.get("claim_class") != "TARGET-BUILD" or \
            receipt.get("image_header_and_checksum") != "PASS":
        raise ValueError(f"firmware build receipt is not a validated target build: {receipt_relative}")
    image = _repo_path(image_relative or receipt.get("artifact_file") or
                       f"dist/{receipt_path.stem}/{receipt.get('firmware_file')}",
                       "firmware image")
    expected_hash = receipt.get("artifact_sha256") or receipt.get("sha256")
    expected_bytes = receipt.get("artifact_bytes") or receipt.get("bytes")
    if (not image.is_file() or not isinstance(expected_hash, str) or
            _sha256(image) != expected_hash.upper() or image.stat().st_size != expected_bytes):
        raise ValueError(f"firmware image file/size/hash does not match {receipt_relative}")
    return {
        "receipt_file": _repo_relative(receipt_path),
        "receipt_sha256": _sha256(receipt_path),
        "image_file": _repo_relative(image),
        "image_sha256": _sha256(image),
        "image_bytes": image.stat().st_size,
    }


def freeze(output_path: Path, preflight_collection_path: Path,
           seed: int = DEFAULT_SCHEDULE_SEED) -> dict[str, Any]:
    output_path = _repo_path(output_path, "preregistration output")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite a frozen preregistration: {output_path}")
    preflight, preflight_bindings = _preflight(preflight_collection_path)
    artifacts = {
        "receiver_target": _build_artifact(
            "evidence/build/rawburst-bank-runtime-0.1.1-20261201.json",
            "dist/rawburst-bank32-0.1.1/sdr8266-rawburst-bank32-0.1.1.bin"),
        "source_target": _build_artifact(
            "evidence/build/tx-fixed-2412-timing-0.1.24.json",
            "dist/tx-burst-timing-0.1.24/sdr8266-tx-fixed-2412-timing-0.1.24.bin"),
        "restore_A": _build_artifact("evidence/build/rx-rawburst-0.1.3.json",
                                     "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin"),
        "restore_B": _build_artifact("evidence/build/tx-fixed-2412-0.1.18.json",
                                     "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin"),
        "restore_C": _build_artifact("evidence/build/rx-rawburst-460800-0.1.5.json",
                                     "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin"),
    }
    file_hashes = {
        relative: _sha256(_repo_path(relative, "implementation source"))
        for relative in IMPLEMENTATION_FILES
    }
    receiver_receipt = _read_json(ROOT / artifacts["receiver_target"]["receipt_file"])
    artifacts["receiver_target"]["build_source_sha256"] = verify_target_build_sources(
        receiver_receipt, RECEIVER_TARGET, file_hashes, ROOT)
    receiver_settings = receiver_receipt.get("settings", {})
    if (receiver_receipt.get("specimen") != "rawburst-bank-runtime-0.1.1" or
            receiver_receipt.get("map_result") != "PASS" or
            receiver_settings.get("reported_version") != "BANK32-0.1.1" or
            receiver_settings.get("raw32_bank_time_sync") is not True or
            receiver_settings.get("metadata_bytes") != 640 or
            receiver_settings.get("row_period_us") != 3000):
        raise ValueError("receiver target receipt does not bind BANK32-0.1.1 row timing and SYNC")
    source_receipt = _read_json(ROOT / artifacts["source_target"]["receipt_file"])
    artifacts["source_target"]["build_source_sha256"] = verify_target_build_sources(
        source_receipt, SOURCE_TARGET, file_hashes, ROOT)
    ack = source_receipt.get("command_ack", {})
    gate_ack = source_receipt.get("post_gate_readback_ack", {})
    sync_protocol = source_receipt.get("clock_sync_protocol", {})
    epoch_definition = source_receipt.get("absolute_toneburst_epoch", {})
    telemetry = source_receipt.get("telemetry_scope", {})
    if (source_receipt.get("specimen") != "tx-fixed-2412-timing-0.1.24" or
            ack.get("wire_line_body") != "TX_BURST_ACK profile=4x10ms gate=off" or
            ack.get("emitted_before_first_gate_enable") is not True or
            gate_ack.get("wire_line_body") !=
                "TX_BURST_STARTED profile=4x10ms gate_on_readback=1" or
            gate_ack.get("emitted_after_gate_register_on_readback") is not True or
            telemetry.get("maximum_gate_readback_lateness_us") != 2000 or
            telemetry.get("edge_bracket") !=
                "each transition is bounded by write-request and register-readback timestamps; not an RF edge" or
            telemetry.get("schedule") !=
                "absolute micros() targets from the first gate-on register-write request" or
            sync_protocol.get("command_ascii") != "TX SYNC\\n" or
            sync_protocol.get("response_bytes") != 9 or
            sync_protocol.get("response_layout") != TX_SYNC_RESPONSE_LAYOUT or
            sync_protocol.get("clock_scope") !=
                "software CPU timing only; does not measure an RF edge or sample clock" or
            epoch_definition.get("meaning") !=
                "ESP8266 micros() value immediately before the first gate-register-on write"):
        raise ValueError("TX target build lacks the fixed ACK, edge brackets, epoch, and off-state SYNC protocol")

    plan = {
        "schema": PLAN_SCHEMA,
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-EXPERIMENT-PLAN",
        "result": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scientific_question": (
            "On matched A/C receivers, do signed-10 q64 capture transactions classified inside "
            "Board B's bounded gate-on intervals exceed the same banks' in-train-gap responses, "
            "and do those contrasts exceed matched source-off and ARM-only pseudo-schedule controls?"),
        "preflight": preflight,
        "preflight_receipts": preflight_bindings,
        "ports_are_locators": True,
        "boards": preflight["aliases"],
        "artifacts": artifacts,
        "implementation_file_sha256": file_hashes,
        "receiver_profile_during_run": {
            "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
            "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
            "channel": 1, "center_mhz": 2412, "receiver_pll_offset_units": 0,
            "bank_rows": 32, "samples_per_row": 64, "metadata_bytes": 640,
            "binary_cpu_clock_sync": True,
            "first_row_offset_us": 1000, "row_period_us": 3000,
            "max_row_lateness_us": 1000,
        },
        "source_profile_during_run": {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
            "cpu_mhz": 80, "serial_baud": 115200, "channel": 1,
            "center_mhz": 2412, "tone_k": 0, "ask_code": 63,
            "apwr_code": 32, "measured_rf_power": False,
            "start_command": "TX START; emitted only when condition=bounded-active",
            "pre_gate_ack": ack,
            "post_gate_readback_ack": gate_ack,
            "pulse_on_ms": 10, "pulse_gap_ms": 10, "pulse_count": 4,
            "nominal_active_duration_ms": 70, "aggregate_gate_on_ms": 40,
            "hard_stop_ms": 100, "max_gate_readback_lateness_us": 2000,
            "gate_trace_clock": "micros_gate_readback",
            "start_order": EXPECTED_START_ORDER,
            "max_bankstart_to_gate_ack_ms": 15.0,
            "minimum_tx_start_delay_after_bankstart_ms": 2.0,
            "max_single_sync_uncertainty_ns": 1_250_000,
            "max_combined_sync_uncertainty_ns": 2_500_000,
            "host_gate_on_ack_is_rf_edge_verification": False,
        },
        "schedule_seed": seed,
        "schedule": make_schedule(seed),
        "conditions": [
            {"id": "source-off", "banks_per_receiver": 4,
             "source_commands_during_bank": "INFO and binary TX SYNC only; no ARM or START"},
            {"id": "arm-only", "banks_per_receiver": 4,
             "source_commands_during_bank": "TX ARM and binary TX SYNC before/after bank; TX ESTOP after bank; no START"},
            {"id": "bounded-active", "banks_per_receiver": 4,
             "source_commands_during_bank": "binary TX SYNC, TX ARM before BANK GO, then no earlier than 2 ms after BANKSTART receipt send TX START; stop on completion. Match control pseudo-schedules to the realized active TX START command-write offset in the same receiver/block; timing is host ordering only"},
        ],
        "interpretation_gates": {
            "acquisition_integrity": (
                "bank token/lease, exact 32 rows, per-row status/count, marker prefill, metadata/payload "
                "CRC, guard/outside memory, capture-start/end CPU timestamps, 32x64 geometry, both CPU-local "
                "1000 us timing checks, and final receiver INFO off"),
            "source_state": (
                "source identity, initial safe-off INFO, ARM/gate-off readback for ARM/active rows, pre-gate ACK "
                "and post-gate register-on readback ACK for active rows, pattern-complete stop, complete eight-edge trace with max lateness <=2000 us, "
                "and final source INFO off"),
            "timing_alignment": (
                "separately fit each device micros clock to host monotonic time using at least two pre-bank and two post-bank SYNC exchanges; "
                "empirical envelopes <=1.25 ms per device and <=2.5 ms combined; classify complete capture transactions only"),
            "source_association": EXPECTED_SOURCE_ASSOCIATION_SCOPE,
            "sample_and_rf_calibration": "NOT-ESTABLISHED",
        },
        "analysis_plan": EXPECTED_ANALYSIS_DESIGN,
        "coverage_failure_policy": EXPECTED_COVERAGE_FAILURE_POLICY,
        "schedule_controls": {
            "blocking": "4 complete blocks; each block contains A/C × all three source conditions once",
            "randomization": "seeded within-block shuffle; adjacent block boundary changes receiver",
            "replicates_per_cell": 4,
            "replacement_rows": False,
            "retry_policy": "stop at the first invalid capture, source trace, identity, or safety gate; no retry/replace",
        },
        "stop_criteria": [
            "any port no longer matches its frozen CH340 hardware identity",
            "USB enumeration or board mapping changes; stop and reidentify all endpoints",
            "unexpected firmware/profile/radio state or insufficient bank READY-to-GO lease",
            "any per-bank acquisition failure: missing/failed row, payload/metadata integrity, capture-schedule lateness, guard/outside-memory, or lease gate; row-coverage minima are evaluated post-run",
            "any missing ARM gate-off readback before receiver BANK GO",
            "any missing/wrong pre-gate ACK or post-gate readback ACK, incomplete trace, >2000 us gate readback lateness, or unexpected stop reason",
            "any bounded TX start before receiver BANKSTART, a missing post-gate readback ACK, or a BANKSTART-to-gate ACK interval outside 0..15 ms",
            "any missing or failed bracketing SYNC exchange or empirical clock envelope above 1.25 ms per device or 2.5 ms combined",
            "any failed source/receiver final radio-off or restoration readback",
            "no retries, replacement rows, or post-hoc thresholds",
        ],
        "post_run_interpretation_gates": [
            EXPECTED_COVERAGE_FAILURE_POLICY,
        ],
        "restoration_policy": {
            "restore_all": True,
            "targets": {alias: artifacts[f"restore_{alias}"] for alias in "ABC"},
            "method": "esptool write_flash --verify at 0x0, flash_size keep, then exact app-image-length readback SHA-256",
            "full_flash_restore": False,
            "final_all_board_radio_off_required": True,
            "restore_after_pass_fail_or_interrupt": True,
        },
        "scope": {
            "hardware": "ESP8266 Boards A/B/C only",
            "other_endpoints_operated": [],
            "custom_transmission": "only explicit 2.412 GHz fixed profile on Board B; start disabled, operator-gated, 100 ms hard stop",
            "ambient_rf_measured": False,
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-collection", type=Path, required=True,
                        help="fresh status-only A/B/C collection from prepare_raw32_preflight.py")
    parser.add_argument("--output", type=Path, required=True,
                        help="new immutable preregistration path")
    parser.add_argument("--seed", type=int, default=DEFAULT_SCHEDULE_SEED)
    args = parser.parse_args()
    plan = freeze(args.output, args.preflight_collection, args.seed)
    print(json.dumps(plan, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
