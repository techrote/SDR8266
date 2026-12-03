#!/usr/bin/env python3
"""Freeze the source-attribution plan for whole-bank RAW32 q transfer."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import raw32_q_transfer as method  # noqa: E402
from sdr8266.build_provenance import (  # noqa: E402
    IMPLEMENTATION_HASH_SEMANTICS,
    RECEIVER_TARGET,
    SOURCE_TARGET,
    sha256_text_lf,
    verify_target_build_sources,
)

PLAN_SCHEMA = "sdr8266-raw32-q-transfer-plan/1"
MISSION = "SDR8266-RX-Q-001"
MAX_PREFLIGHT_AGE_S = 30 * 60

# Source closure includes the acquisition/metric implementations, exact target
# firmware sources/build tooling, the runner/analyzer, and their focused tests.
# A frozen plan binds the files as they exist at freeze time; it is never edited
# to accommodate later implementation changes.
IMPLEMENTATION_FILES = (
    ".gitattributes",
    "python/sdr8266/raw32_q_transfer.py",
    "python/sdr8266/tx021_reference.py",
    "python/sdr8266/rawburst_bank.py",
    "python/sdr8266/rawburst018.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/raw32_bank_q.py",
    "python/sdr8266/raw32_pulse_envelope.py",
    "python/sdr8266/raw32_pulse_envelope_analysis.py",
    "python/sdr8266/duplex_clock_alignment.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/artifacts.py",
    "python/sdr8266/formats.py",
    "python/sdr8266/protocol.py",
    "python/sdr8266/ask.py",
    "python/sdr8266/pilot.py",
    "python/sdr8266/tx_burst_timing.py",
    "python/sdr8266/build_provenance.py",
    "specimens/rawburst019bankruntime/platformio.ini",
    "specimens/rawburst019bankruntime/src/main.cpp",
    "specimens/tx-burst-timing-0.1.24/platformio.ini",
    "specimens/tx-burst-timing-0.1.24/src/main.cpp",
    "tools/prepare_raw32_preflight.py",
    "tools/build_rawburst_bank_runtime.py",
    "tools/qualify_rawburst_bank_runtime.py",
    "tools/build_tx_burst_timing_0124_receipt.py",
    "tools/firmware_receipts.py",
    "tools/run_raw32_bank_smoke.py",
    "tools/freeze_raw32_bank_smoke.py",
    "tools/run_raw32_pulse_envelope.py",
    "tools/preregister_raw32_pulse_envelope.py",
    "tools/analyze_raw32_bank_q.py",
    "tools/preregister_raw32_q_transfer.py",
    "tools/run_raw32_q_transfer.py",
    "tools/analyze_raw32_q_transfer.py",
    "tests/test_rawburst_bank.py",
    "tests/test_rawburst018.py",
    "tests/test_rawburst.py",
    "tests/test_rawburst_capture.py",
    "tests/test_rxwire.py",
    "tests/test_artifacts.py",
    "tests/test_protocol.py",
    "tests/test_ask.py",
    "tests/test_ask_profile_matrix.py",
    "tests/test_pilot.py",
    "tests/test_raw32_bank_q.py",
    "tests/test_tx021analysis.py",
    "tests/test_tx_burst_timing.py",
    "tests/test_duplex_clock_alignment.py",
    "tests/test_raw32_pulse_envelope.py",
    "tests/test_raw32_pulse_envelope_arm_protocol.py",
    "tests/test_raw32_pulse_envelope_analysis.py",
    "tests/test_preregister_raw32_pulse_envelope.py",
    "tests/test_run_raw32_pulse_envelope.py",
    "tests/test_raw32_bank_smoke.py",
    "tests/test_raw32_bank_smoke_verifier.py",
    "tests/test_raw32_q_transfer.py",
    "tests/test_preregister_raw32_q_transfer.py",
    "tests/test_run_raw32_q_transfer.py",
    "tests/test_analyze_raw32_q_transfer.py",
    "tests/test_build_provenance.py",
)

ARTIFACT_SPECS = {
    "receiver_target": (
        "evidence/build/rawburst-bank-runtime-0.1.1-20261201.json",
        "dist/rawburst-bank32-0.1.1/sdr8266-rawburst-bank32-0.1.1.bin",
        "rawburst-bank-runtime-0.1.1",
    ),
    "source_target": (
        "evidence/build/tx-fixed-2412-timing-0.1.24.json",
        "dist/tx-burst-timing-0.1.24/sdr8266-tx-fixed-2412-timing-0.1.24.bin",
        "tx-fixed-2412-timing-0.1.24",
    ),
    "restore_A": (
        "evidence/build/rx-rawburst-0.1.3.json",
        "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "rx-rawburst-0.1.3",
    ),
    "restore_B": (
        "evidence/build/tx-fixed-2412-0.1.18.json",
        "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "tx-fixed-2412-0.1.18",
    ),
    "restore_C": (
        "evidence/build/rx-rawburst-460800-0.1.5.json",
        "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
        "rx-rawburst-460800-0.1.5",
    ),
}

RESTORE_PROFILES = {
    "A": {"firmware": "sdr8266-rawburst", "version": "0.1.3",
          "cpu_mhz": 80, "baud": 115200, "specimen": "rx-rawburst-0.1.3"},
    "B": {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
          "cpu_mhz": 80, "baud": 115200, "specimen": "tx-fixed-2412-0.1.18"},
    "C": {"firmware": "sdr8266-rawburst", "version": "0.1.5",
          "cpu_mhz": 160, "baud": 460800,
          "specimen": "rx-rawburst-460800-0.1.5"},
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _sha256_text(path: Path) -> str:
    return sha256_text_lf(path)


def _repo_path(path: Path | str, label: str) -> Path:
    candidate = (ROOT / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} must be within the SDR8266 repository")
    return candidate


def _repo_relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _preflight_age(created_utc: Any, now_utc: datetime) -> float:
    if not isinstance(created_utc, str):
        raise ValueError("preflight collection has no created_utc timestamp")
    try:
        created = datetime.fromisoformat(created_utc.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("preflight collection has an invalid created_utc timestamp") from exc
    if created.tzinfo is None or created.utcoffset() is None:
        raise ValueError("preflight collection timestamp must include a timezone")
    age = (now_utc - created.astimezone(timezone.utc)).total_seconds()
    if age < -5 or age > MAX_PREFLIGHT_AGE_S:
        raise ValueError("status-only A/B/C preflight must be at most 30 minutes old at freeze")
    return max(0.0, age)


def _validate_preflight(collection_path: Path, *, now_utc: datetime
                        ) -> tuple[dict[str, Any], dict[str, Any]]:
    collection_path = _repo_path(collection_path, "preflight collection")
    collection = _read_json(collection_path, "preflight collection")
    safe_off = collection.get("preflight_safe_off", {})
    ports = collection.get("selected_ports", {})
    identities = collection.get("usb_identity_sha256_by_alias", {})
    receipts = collection.get("receipts", {})
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            not isinstance(safe_off, dict) or set(safe_off) != set("ABC") or
            not isinstance(ports, dict) or set(ports) != set("ABC") or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            not isinstance(receipts, dict) or set(receipts) != set("ABC")):
        raise ValueError("fresh PASS preflight must bind all three boards and radio-off state")

    age_s = _preflight_age(collection.get("created_utc"), now_utc)
    if (any(not isinstance(ports[alias], str) or not ports[alias] for alias in "ABC") or
            len({ports[alias].casefold() for alias in "ABC"}) != 3 or
            len({str(identities[alias]).upper() for alias in "ABC"}) != 3):
        raise ValueError("preflight must bind three distinct board ports and USB fingerprints")

    expected_status = {
        "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    board_records: dict[str, Any] = {}
    board_bindings: dict[str, Any] = {}
    for alias in "ABC":
        port = ports[alias]
        identity = str(identities[alias]).upper()
        if len(identity) != 64 or any(char not in "0123456789ABCDEF" for char in identity):
            raise ValueError(f"Board {alias} preflight fingerprint must be a SHA-256 hex digest")
        off = safe_off[alias]
        if (not isinstance(off, dict) or off.get("device_alias") != f"Board {alias}" or
                off.get("result") != "PASS" or off.get("radio_off_verified") is not True or
                off.get("port") != port or
                str(off.get("usb_identity_sha256", "")).upper() != identity):
            raise ValueError(f"Board {alias} safe-off receipt differs from frozen identity/port")

        receipt_name = receipts[alias]
        if not isinstance(receipt_name, str) or not receipt_name:
            raise ValueError(f"preflight has no Board {alias} status receipt path")
        board_path = _repo_path(collection_path.parent / receipt_name,
                                f"Board {alias} preflight receipt")
        receipt = _read_json(board_path, f"Board {alias} preflight receipt")
        info = receipt.get("firmware", {})
        serial = receipt.get("host_serial", {})
        if not isinstance(info, dict) or not isinstance(serial, dict):
            raise ValueError(f"Board {alias} preflight firmware/serial record is malformed")
        firmware, version, cpu_mhz, baud = expected_status[alias]
        if (receipt.get("result") != "PASS" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("port") != port or
                str(receipt.get("usb_identity_sha256", "")).upper() != identity or
                receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False or
                info.get("firmware") != firmware or info.get("version") != version or
                info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
                info.get("cpu_mhz") != cpu_mhz or
                serial.get("baud") != baud or
                info.get("channel") != 0 or info.get("radio") != "off"):
            raise ValueError(f"Board {alias} preflight profile/identity/radio-off state differs")
        if alias in {"A", "C"} and (info.get("rx_pll_offset_units") != 0 or
                                     info.get("map_safe") is not True):
            raise ValueError(f"Board {alias} receiver must be centered with a safe memory map")
        if alias == "B" and (
                info.get("tx_pll_offset_units") != 0 or
                info.get("center_mhz") != 0 or
                info.get("tone_gate_off_readback") is not True or
                info.get("tx_clock_readback") is not False or
                info.get("wifi_off_readback") is not True or
                info.get("shutdown_checks_passed") is not True or
                "rawburst-window" not in str(info.get("capabilities", "")).split(",") or
                receipt.get("radio_off_verified") is not True):
            raise ValueError("Board B must be the centered, stopped TX 0.1.18 safe-off profile")

        board_records[alias] = {
            "port_at_preflight": str(port),
            "usb_identity_sha256": identity,
            "restore_profile": RESTORE_PROFILES[alias],
            "preflight_profile": {
                "firmware": firmware, "version": version, "chip": "ESP8266EX",
                "flash_bytes": 4_194_304, "cpu_mhz": cpu_mhz,
                "serial_baud": baud, "channel": 0, "radio": "off",
            },
        }
        board_bindings[alias] = {
            "file": _repo_relative(board_path),
            "sha256": _sha256(board_path),
        }

    preflight = {
        "created_utc": collection["created_utc"],
        "age_seconds_at_freeze": age_s,
        "max_age_seconds_at_run": MAX_PREFLIGHT_AGE_S,
        "ports_are_transient_locators": True,
        "boards": board_records,
    }
    bindings = {
        "collection": {
            "file": _repo_relative(collection_path),
            "sha256": _sha256(collection_path),
        },
        "boards": board_bindings,
    }
    return preflight, bindings


def _build_artifact(key: str) -> dict[str, Any]:
    receipt_relative, image_relative, expected_specimen = ARTIFACT_SPECS[key]
    receipt_path = _repo_path(receipt_relative, f"{key} build receipt")
    receipt = _read_json(receipt_path, f"{key} build receipt")
    if (receipt.get("result") != "PASS" or
            receipt.get("claim_class") != "TARGET-BUILD" or
            receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("specimen") != expected_specimen):
        raise ValueError(f"{key} build receipt is not a validated target build")
    image_path = _repo_path(image_relative, f"{key} firmware image")
    declared_image = receipt.get("artifact_file")
    if declared_image is not None and declared_image != image_relative:
        raise ValueError(f"{key} receipt artifact path differs from the frozen image path")
    firmware_file = receipt.get("firmware_file")
    if firmware_file is not None and firmware_file != image_path.name:
        raise ValueError(f"{key} receipt firmware filename differs from the frozen image")
    if key.startswith("restore_"):
        alias = key[-1]
        settings = receipt.get("settings", {})
        expected_cpu_hz = f"{RESTORE_PROFILES[alias]['cpu_mhz'] * 1_000_000}L"
        if (not isinstance(settings, dict) or
                settings.get("board_profile") != "esp12e" or
                settings.get("cpu_hz") != expected_cpu_hz or
                settings.get("flash_hz") != "40000000L" or
                settings.get("flash_mode") != "dout"):
            raise ValueError(f"{key} restore receipt does not bind its frozen ESP8266 profile")
    expected_hash = receipt.get("artifact_sha256") or receipt.get("sha256")
    expected_bytes = receipt.get("artifact_bytes") or receipt.get("bytes")
    if (not image_path.is_file() or not isinstance(expected_hash, str) or
            expected_hash.upper() != _sha256(image_path) or
            expected_bytes != image_path.stat().st_size):
        raise ValueError(f"{key} image path/size/hash differs from its exact build receipt")
    return {
        "specimen": receipt.get("specimen"),
        "receipt_file": _repo_relative(receipt_path),
        "receipt_sha256": _sha256(receipt_path),
        "image_file": _repo_relative(image_path),
        "image_sha256": _sha256(image_path),
        "image_bytes": image_path.stat().st_size,
    }


def _validate_target_receipts(artifacts: dict[str, Any],
                              implementation_hashes: dict[str, str]) -> None:
    receiver_path = _repo_path(artifacts["receiver_target"]["receipt_file"],
                               "BANK32 target build receipt")
    receiver = _read_json(receiver_path, "BANK32 target build receipt")
    artifacts["receiver_target"]["build_source_sha256"] = verify_target_build_sources(
        receiver, RECEIVER_TARGET, implementation_hashes, ROOT)
    settings = receiver.get("settings", {})
    if (receiver.get("specimen") != "rawburst-bank-runtime-0.1.1" or
            receiver.get("map_result") != "PASS" or
            settings.get("reported_version") != "BANK32-0.1.1" or
            settings.get("raw32_bank_time_sync") is not True or
            settings.get("metadata_bytes") != 640 or
            settings.get("row_period_us") != 3000 or
            settings.get("first_row_us") != 1000):
        raise ValueError("receiver receipt does not bind the exact BANK32-0.1.1 target profile")

    source_path = _repo_path(artifacts["source_target"]["receipt_file"],
                             "TX 0.1.24 target build receipt")
    source = _read_json(source_path, "TX 0.1.24 target build receipt")
    artifacts["source_target"]["build_source_sha256"] = verify_target_build_sources(
        source, SOURCE_TARGET, implementation_hashes, ROOT)
    ack = source.get("command_ack", {})
    gate_ack = source.get("post_gate_readback_ack", {})
    telemetry = source.get("telemetry_scope", {})
    offsets = telemetry.get("expected_gate_edge_offsets_us")
    if (source.get("specimen") != "tx-fixed-2412-timing-0.1.24" or
            ack.get("wire_line_body") != "TX_BURST_ACK profile=4x10ms gate=off" or
            ack.get("emitted_before_first_gate_enable") is not True or
            gate_ack.get("wire_line_body") !=
                "TX_BURST_STARTED profile=4x10ms gate_on_readback=1" or
            gate_ack.get("emitted_after_gate_register_on_readback") is not True or
            telemetry.get("pattern") !=
                "four 10 ms on pulses separated by three 10 ms off gaps" or
            telemetry.get("expected_gate_edge_offsets_us") !=
                [0, 10000, 20000, 30000, 40000, 50000, 60000, 70000] or
            telemetry.get("maximum_gate_readback_lateness_us") != 2000 or
            telemetry.get("sdk_hard_gate_deadline_ms") != 100 or
            telemetry.get("rf_edge_measurement") is not False or
            source.get("absolute_toneburst_epoch", {}).get("rf_edge_measurement") is not False or
            not isinstance(offsets, list) or len(offsets) != 8):
        raise ValueError("TX receipt does not bind the fixed four-pulse trace and gate-off/readback ACKs")


def freeze(output_path: Path, preflight_collection_path: Path,
           seed: int | None = None, *, now_utc: datetime | None = None) -> dict[str, Any]:
    """Build and exclusively write one immutable NOT-RUN transfer plan."""
    output_path = _repo_path(output_path, "preregistration output")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite frozen preregistration: {output_path}")
    if output_path.parent.exists() and any(output_path.parent.iterdir()):
        raise ValueError(
            "plan output directory must be empty; keep preflight receipts in a separate directory")
    now = datetime.now(timezone.utc) if now_utc is None else now_utc
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    now = now.astimezone(timezone.utc)
    selected_seed = secrets.randbelow(2**31) if seed is None else seed
    if not isinstance(selected_seed, int) or isinstance(selected_seed, bool) or selected_seed < 0:
        raise ValueError("schedule seed must be a nonnegative integer")

    preflight, preflight_bindings = _validate_preflight(
        preflight_collection_path, now_utc=now)
    implementation_hashes = {
        relative: _sha256_text(_repo_path(relative, "implementation source"))
        for relative in IMPLEMENTATION_FILES
    }
    artifacts = {key: _build_artifact(key) for key in ARTIFACT_SPECS}
    _validate_target_receipts(artifacts, implementation_hashes)

    schedule = method.make_schedule(selected_seed)
    method.validate_schedule(schedule, selected_seed)
    if (len(schedule) != 24 or
            set(row.get("condition") for row in schedule) != set(method.CONDITIONS) or
            any(sum(row.get("receiver_alias") == alias and
                    row.get("condition") == condition for row in schedule) != 4
                for alias in method.RECEIVERS for condition in method.CONDITIONS)):
        raise ValueError("method schedule must contain four rows per receiver/condition cell")

    output_dir = output_path.parent
    outputs = {
        "root": _repo_relative(output_dir),
        "preregistration": _repo_relative(output_path),
        "installation": _repo_relative(output_dir / "installation.json"),
        "run": _repo_relative(output_dir / "run.json"),
        "analysis": _repo_relative(output_dir / "analysis.json"),
        "restoration": _repo_relative(output_dir / "restoration.json"),
        "postflight_dir": _repo_relative(output_dir / "postflight"),
    }
    repo_head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
        capture_output=True, text=True).stdout.strip()
    plan = {
        "schema": PLAN_SCHEMA,
        "mission": MISSION,
        "claim_class": "PHYSICAL-EXPERIMENT-PLAN",
        "result": "NOT-RUN",
        "immutability": {
            "exclusive_create": True,
            "filesystem_read_only_after_freeze": True,
            "mutating_the_plan_invalidates_the_experiment": True,
        },
        "created_utc": now.isoformat(),
        "repository_head_at_freeze": repo_head,
        "scientific_question": (
            "Does the fixed TX021 full-record q=0.16 threshold transfer to sparse 32x64 BANK32 "
            "captures and classify each bounded-active whole bank above all source-off and "
            "ARM-only controls, independently on receivers A and C?"),
        "method": {
            "module": "python/sdr8266/raw32_q_transfer.py",
            "schema": method.SCHEMA,
            "sample_words_per_bank": method.BANK_WORDS,
            "metric": "TX021_Q_FULL_BANK_2048_V1",
            "metric_source": "python/sdr8266/raw32_bank_q.py:analyze_bank",
            "threshold": method.Q_THRESHOLD,
            "threshold_unit": "dimensionless full-bank code-domain RMS q",
            "classification": {
                "bounded-active": "full_bank_q > 0.16",
                "source-off": "full_bank_q <= 0.16",
                "arm-only": "full_bank_q <= 0.16",
            },
            "scope": "whole-bank source association only; no row-to-RF or sample-clock timing claim",
        },
        "preflight": preflight,
        "preflight_receipts": preflight_bindings,
        "boards": preflight["boards"],
        "artifacts": artifacts,
        "implementation_file_sha256_semantics": IMPLEMENTATION_HASH_SEMANTICS,
        "implementation_file_sha256": implementation_hashes,
        "profiles": {
            "receiver": {
                "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
                "cpu_mhz": 80, "baud": 115200, "channel": 1,
                "center_mhz": 2412, "rx_pll_offset_units": 0,
                "rows": 32, "words_per_row": 64, "words_per_bank": 2048,
                "first_row_us": 1000, "row_period_us": 3000,
                "max_row_lateness_us": 1000,
            },
            "source": {
                "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
                "cpu_mhz": 80, "baud": 115200, "channel": 1,
                "center_mhz": 2412, "tone_k": 0, "ask_code": 63,
                "apwr_code": 32, "measured_rf_power": False,
                "event": "four 10 ms gate-on pulses; 70 ms epoch span; 40 ms aggregate gate-on",
                "max_event_span_ms": 70,
                "sdk_hard_gate_deadline_ms": 100,
                "max_per_event_gate_on_ms": 40,
                "max_events": 8,
                "max_total_gate_on_ms": 320,
                "max_gate_readback_lateness_us": 2000,
                "host_start_order": "TX START no earlier than 2 ms after host receives BANKSTART; readback ACK within 15 ms",
                "trace_required": "complete eight-edge trace and pattern-complete stop",
                "rf_edge_measured": False,
            },
        },
        "schedule_seed": selected_seed,
        "schedule": schedule,
        "replication": {
            "blocks": 4,
            "receivers": list(method.RECEIVERS),
            "conditions": list(method.CONDITIONS),
            "banks_per_receiver_condition": 4,
            "schedule_cells": 24,
            "randomization": "seeded schedule generated by raw32_q_transfer.make_schedule",
            "replacement_or_retry": "none; stop at first failure",
        },
        "condition_protocol": {
            "source-off": "no TX ARM or START; source initial/final INFO radio-off; receiver performs one finite BANK32 capture",
            "arm-only": "TX ARM with gate-off readback before BANK GO; no START; ESTOP and safe-off verification after capture",
            "bounded-active": "TX ARM with gate-off readback; after BANKSTART receipt wait at least 2 ms, send TX START once, require readback ACK within 15 ms, then complete trace and pattern-complete stop",
        },
        "independent_gates": {
            "acquisition_integrity": "every bank must pass exact 32x64 count, payload/metadata CRC and SHA, row status, prefill marker, guard/outside memory, lease, and receiver radio-off checks",
            "source_association": "for each receiver all four bounded-active full-bank q values must be >0.16 and all eight source-off/ARM-only values must be <=0.16; no pooling",
            "source_stop": "bounded-active requires TX 0.1.24's complete eight-edge CPU register-readback trace, <=2000 us schedule lateness, pattern-complete stop, and verified final source radio-off",
            "restoration": "all three exact original application images must read back at frozen SHA-256, then all three original profiles/radio-off states must pass postflight",
            "clock_alignment": "NOT-REQUIRED",
            "calibrated_interpretation": "NOT-ESTABLISHED; no RF power/frequency, RF edge, sample rate, or generic complex-I/Q claim",
        },
        "clock_alignment_scope": (
            "Whole-bank scalar q comparison only; host command order and latency are not a shared RF/sample clock."
        ),
        "stop_criteria": [
            "any A/B/C USB fingerprint resolves to zero or multiple current ports, differs from its frozen identity, or maps to a changed endpoint",
            "any original application image readback or preflash radio-off/profile check fails",
            "any target image write/readback hash differs from its frozen build artifact",
            "any receiver bank identity, profile, lease, row-count/status, CRC/hash, prefill, guard, outside-memory, timing, or radio-off integrity check fails",
            "any required TX ARM gate-off readback, START ACK/order limit, complete eight-edge trace, pattern-complete stop, or final radio-off check fails",
            "any restore readback or fresh all-board postflight fails",
            "no retry, replacement capture, threshold adjustment, row-level thresholding, or cross-receiver pooling",
        ],
        "restoration_policy": {
            "restore_all_three_boards": True,
            "method": "esptool write_flash --verify at 0x0 with flash_size keep, then exact original application-length readback SHA-256",
            "run_restore_on_pass_failure_or_interruption": True,
            "final_all_board_radio_off_required": True,
            "full_flash_backup_or_restore": False,
            "targets": {alias: artifacts[f"restore_{alias}"] for alias in "ABC"},
        },
        "scope": {
            "hardware": "ESP8266 Boards A/B/C only",
            "source_board": "B",
            "receiver_boards": list(method.RECEIVERS),
            "other_endpoints_operated": [],
            "transmission": "explicit, operator-gated fixed 2.412 GHz profile only; no startup TX",
            "ambient_rf_measured": False,
        },
        "outputs": outputs,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output_path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
        output_path.chmod(0o444)
    except BaseException:
        # Do not leave a partial or writable plan that can be mistaken for a
        # complete frozen preregistration after an interrupted write.
        if output_path.exists():
            try:
                output_path.chmod(0o666)
                output_path.unlink()
            except OSError:
                pass
        raise
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-collection", type=Path, required=True,
                        help="fresh status-only A/B/C preflight collection")
    parser.add_argument("--output", type=Path, required=True,
                        help="new preregistration path; existing files are never overwritten")
    parser.add_argument("--seed", type=int,
                        help="schedule seed (generated if omitted)")
    args = parser.parse_args()
    plan = freeze(args.output, args.preflight_collection, args.seed)
    print(json.dumps({
        "result": plan["result"], "plan": _repo_relative(args.output),
        "schedule_seed": plan["schedule_seed"],
        "schedule_cells": len(plan["schedule"]),
        "threshold": plan["method"]["threshold"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
