#!/usr/bin/env python3
"""Run the frozen Board A fixed-TX RX-LO screen with paired source-off controls."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import capture_port, identify_rawburst_port
from sdr8266.txcontrol import operate_tx_fixture

PREREG_SCHEMA = "sdr8266-fixedtx-rxlo-source-control-preregistration/1"
RUN_SCHEMA = "sdr8266-fixedtx-rxlo-source-control-run/1"
EXPECTED_RX_OFFSETS = (6, -6, 12)
EXPECTED_SOURCE_OFFSET = 0
EXPECTED_BLOCKS = 4
EXPECTED_SAMPLES = 2048
SAMPLE_RATE_REPLAY_ASSUMPTION_HZ = 40_000_000
RX_BAUD = 115200
TX_BAUD = 115200
RX_VERSION = "0.1.3"
TX_VERSION = "0.1.18"
RX_IMAGE_SHA256 = "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"
TX_IMAGE_SHA256 = "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C"
RX_SOURCE_COMMIT = "b4ee35a02623f8df353af1c91264a20be7aec798"
TX_SOURCE_COMMIT = "950ade37d992d943d8e8b8e66c29164a57739e96"
EXPECTED_IMPLEMENTATION_FILES = (
    "tools/preregister_rawburst_rxlo_controlled_scan.py",
    "tools/run_rawburst_rxlo_controlled_scan.py",
    "tools/analyze_rawburst_rxlo_controlled_scan.py",
    "tests/test_rawburst_rxlo_controlled_scan.py",
    "tools/capture_rawburst.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_offset.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/formats.py",
    "specimens/rawburst/src/main.cpp",
    "specimens/rawburst/platformio.ini",
    "specimens/tx/src/main.cpp",
    "specimens/tx/platformio.ini",
    "requirements.txt",
)
EXPECTED_SNAPSHOTS = {
    "receiver": {
        "source_commit": RX_SOURCE_COMMIT,
        "files_sha256": {
            "specimens/rawburst/platformio.ini":
                "CC981C0DBBFFBFF42E73DDDBA8639B5EDC229FBBF076DA6BA72409D62057E095",
            "specimens/rawburst/src/main.cpp":
                "D2E5EFF43C87F9AFCDD9C5EAD4514836B277E949F0B32DAB34BFBC303227A3C7",
        },
    },
    "source": {
        "source_commit": TX_SOURCE_COMMIT,
        "files_sha256": {
            "specimens/tx/platformio.ini":
                "A00A01649356ED89C09AAF2D56F4645136DD572B5DB419FDA542E29598060C8A",
            "specimens/tx/src/main.cpp":
                "4DF5E35AD5E4BB9EA74E51C19C69B88C37A55F09BED6499ABA82CF56D80CA54E",
        },
    },
}
EXPECTED_ARTIFACTS = {
    "receiver": {
        "image_file": "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "image_sha256": RX_IMAGE_SHA256,
        "build_receipt_file": "evidence/build/rx-rawburst-0.1.3.json",
        "map_receipt_file": "evidence/build/rawburst-memory-map-0.1.3.json",
    },
    "source": {
        "image_file": "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "image_sha256": TX_IMAGE_SHA256,
        "build_receipt_file": "evidence/build/tx-fixed-2412-0.1.18.json",
        "map_receipt_file": None,
    },
}
EXPECTED_PREFLIGHT = {
    "receiver": "evidence/physical/esp8266-rx-offset-bracket-20261130/preflight-resumed/board-a-status.json",
    "source": "evidence/physical/esp8266-rx-offset-bracket-20261130/preflight-resumed/board-b-status.json",
}
CONDITION_ORDER_BY_BLOCK = (
    ("source_on", "source_off"),
    ("source_off", "source_on"),
    ("source_off", "source_on"),
    ("source_on", "source_off"),
)
MIN_COHERENCE = 0.8
MIN_ACTIVE_HIGHER_PAIRS = 9
MIN_MEDIAN_COHERENCE_CONTRAST = 0.20
MAX_GATE_REPLY_TO_CAP20_WRITE_MS = 1.0
MIN_GATE_MARGIN_AT_CAP20_WRITE_US = 1500


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    return _sha256(path.read_bytes())


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def _portable(path: Path, repo_root: Path = ROOT) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def _pair_id(block: int, rx_offset: int) -> str:
    return f"b{block:02d}-rx{rx_offset:+03d}"


def random_offset_blocks(seed: int) -> list[list[int]]:
    """Generate four independently shuffled, balanced RX-offset blocks."""
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("randomization seed must be a nonnegative integer")
    rng = random.Random(seed)
    blocks: list[list[int]] = []
    for _ in range(EXPECTED_BLOCKS):
        values = list(EXPECTED_RX_OFFSETS)
        rng.shuffle(values)
        blocks.append(values)
    return blocks


def build_schedule(offset_blocks: list[list[int]],
                   condition_orders: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Expand balanced blocks into the exact 24-capture schedule."""
    if len(offset_blocks) != EXPECTED_BLOCKS:
        raise ValueError("the frozen method requires exactly four balanced blocks")
    expected_pairs = {
        _pair_id(block, offset)
        for block in range(1, EXPECTED_BLOCKS + 1)
        for offset in EXPECTED_RX_OFFSETS
    }
    if set(condition_orders) != expected_pairs:
        raise ValueError("condition-order mapping must include every block/offset pair exactly once")
    for block in offset_blocks:
        if len(block) != len(EXPECTED_RX_OFFSETS) or set(block) != set(EXPECTED_RX_OFFSETS):
            raise ValueError("each block must contain RX offsets +6, -6 and +12 exactly once")
    for pair, order in condition_orders.items():
        if order not in (list(CONDITION_ORDER_BY_BLOCK[0]), list(CONDITION_ORDER_BY_BLOCK[1])):
            raise ValueError(f"condition order is not a balanced source-on/off pair: {pair}")
    for offset in EXPECTED_RX_OFFSETS:
        orders = [condition_orders[_pair_id(block, offset)]
                  for block in range(1, EXPECTED_BLOCKS + 1)]
        on_first = sum(order[0] == "source_on" for order in orders)
        if on_first != 2:
            raise ValueError(f"condition order must be counterbalanced 2/2 at RX {offset:+d}")

    schedule: list[dict[str, Any]] = []
    sequence = 0
    for block_index, offsets in enumerate(offset_blocks, start=1):
        for rx_offset in offsets:
            pair_id = _pair_id(block_index, rx_offset)
            for pair_position, condition in enumerate(condition_orders[pair_id], start=1):
                sequence += 1
                schedule.append({
                    "sequence_index": sequence,
                    "block": block_index,
                    "pair_id": pair_id,
                    "pair_position": pair_position,
                    "condition": condition,
                    "source_pll_offset_units_requested": EXPECTED_SOURCE_OFFSET,
                    "receiver_pll_offset_units_requested": rx_offset,
                    "relative_tx_to_rx_pll_offset_units_requested": -rx_offset,
                })
    if len(schedule) != 24:
        raise AssertionError("balanced design must contain exactly 24 captures")
    return schedule


def build_condition_orders() -> dict[str, list[str]]:
    """Counterbalance active-first/sham-first order twice per setting."""
    return {
        _pair_id(block, offset): list(CONDITION_ORDER_BY_BLOCK[block - 1])
        for offset in EXPECTED_RX_OFFSETS
        for block in range(1, EXPECTED_BLOCKS + 1)
    }


def _expected_plan_method(seed: int) -> dict[str, Any]:
    blocks = random_offset_blocks(seed)
    orders = build_condition_orders()
    return {
        "receiver_profile": {
            "firmware": "rawburst 0.1.3", "chip": "ESP8266EX",
            "cpu_mhz": 80, "host_baud": RX_BAUD,
            "encoding": "CAP20-LSB20-S10", "samples_per_capture": EXPECTED_SAMPLES,
            "radio_state_between_captures": "off",
        },
        "source_profile": {
            "firmware": "TX 0.1.18", "chip": "ESP8266EX",
            "cpu_mhz": 80, "host_baud": TX_BAUD,
            "channel": 1, "center_frequency_requested_hz": 2_412_000_000,
            "tx_pll_offset_units_requested": EXPECTED_SOURCE_OFFSET,
            "tone_k": 0, "ask_code": 63, "apwr_code": 32,
            "gate_mode": "one RAWBURST_WINDOW pulse per active capture",
            "pulse_duration_ms": 30, "sdk_timer_hard_gate_deadline_ms": 100,
            "radio_state_between_captures": "off",
            "absolute_rf_power_measured": False,
        },
        "source_gate_admission_timing": {
            "maximum_gate_reply_to_cap20_host_write_ms": MAX_GATE_REPLY_TO_CAP20_WRITE_MS,
            "minimum_remaining_lower_bound_at_cap20_host_write_us": MIN_GATE_MARGIN_AT_CAP20_WRITE_US,
            "prior_matched_batch_observation": {
                "active_capture_count": 28,
                "gate_reply_to_cap20_host_write_ms_min_median_max": [0.0111, 0.0138, 0.0196],
                "minimum_firmware_remaining_lower_bound_at_gate_reply_us": 22526,
            },
            "rationale": "The 1 ms host-gap ceiling is over 50 times the prior maximum observed host gap; the 1.5 ms write-time margin preserves the existing 2.5 ms gate-reply floor after that ceiling.",
            "interpretation_limit": "These are firmware gate-admission and host-command timing bounds; no shared RF/sample clock or exact internal acquisition-trigger overlap is observed.",
        },
        "channel": 1,
        "sample_count_per_capture": EXPECTED_SAMPLES,
        "capture_encoding": "CAP20-LSB20-S10",
        "sample_rate_hz_replay_assumption": SAMPLE_RATE_REPLAY_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "source_pll_offset_units_requested": EXPECTED_SOURCE_OFFSET,
        "receiver_offset_settings_units": list(EXPECTED_RX_OFFSETS),
        "relative_tx_to_rx_offset_units_requested": {
            str(offset): -offset for offset in EXPECTED_RX_OFFSETS
        },
        "balanced_offset_blocks_units": blocks,
        "condition_order_by_pair": orders,
        "minimum_repeats_per_rx_setting": EXPECTED_BLOCKS,
        "randomization_seed": seed,
        "capture_window_ms_requested": 30,
        "source_hard_gate_deadline_ms": 100,
        "condition_order_counterbalance": "two source-on-first and two source-off-first pairs at each RX setting",
        "pairing": "one active capture and one source-off capture at the same requested RX offset in each block; pair order is counterbalanced",
        "stop_criteria": [
            "abort the scheduled sequence on the first identity, source-status, capture-integrity, bounded-stop or restoration failure",
            "issue no later source pulse after an abort",
            "run final status and attempt TX ESTOP recovery if source-off status is not verified",
            "record every completed and partial receipt without replacing earlier evidence",
        ],
        "schedule": build_schedule(blocks, orders),
    }


def _expected_gates() -> dict[str, Any]:
    return {
        "acquisition_integrity": {
            "required": "PASS for all 24 captures: CAP20 hash/CRC/count, capture guard, overrun/unwritten checks, requested RX INIT acknowledgment and radio-off/center-restore status.",
        },
        "bounded_tx": {
            "required": "PASS for all 12 source-on events: explicit host start, active-gate admission, TX_STOPPED, TX offset center restoration and shutdown/radio-off checks.",
        },
        "source_off_controls": {
            "required": "12 explicit source-off controls; Board B status-only radio/gate-off checks before and after each capture; no source-start command in the capture path.",
        },
        "source_association_screen": {
            "minimum_pair_count": 12,
            "active_coherence_greater_than_paired_off_count": MIN_ACTIVE_HIGHER_PAIRS,
            "minimum_median_active_minus_off_lag1_coherence": MIN_MEDIAN_COHERENCE_CONTRAST,
            "threshold_rationale": "In the preceding matched A/C run, active coherence exceeded paired sham in 27/28 pairs and the per-board median differences were 0.484 on A and 0.471 on C. The 9/12 and 0.20 criteria are deliberately lower screening floors, not significance or false-alarm thresholds; this experiment remains INCONCLUSIVE overall.",
            "lag_one_coherence_is_not_an_RF_power_measurement": True,
        },
        "source_capture_timing_margin": {
            "required": (
                "All 12 active captures must have gate-readback-reply to CAP20 host-write "
                f"delay <= {MAX_GATE_REPLY_TO_CAP20_WRITE_MS} ms and remaining lower-bound "
                f"gate margin >= {MIN_GATE_MARGIN_AT_CAP20_WRITE_US} us at host write."
            ),
            "does_not_establish_internal_trigger_overlap": True,
        },
        "near_dc_spread_screen": {
            "analysis": "existing analyze_fixed_tx_receiver_lo_scan on the 12 active captures only",
            "minimum_repeats_per_rx_setting": EXPECTED_BLOCKS,
            "minimum_lag1_coherence": MIN_COHERENCE,
            "near_relative_offsets_units": [-6, 6],
            "far_relative_offset_units": -12,
            "support_mad_ratio_to_far_control": 3.0,
            "support_block_deviation_fraction": 2.0 / 3.0,
            "screen_is_not_full_12_block_qualification": True,
        },
        "paired_phase": {
            "phase_delta_is_reported_only_when_both_active_and_off_coherence_at_least": MIN_COHERENCE,
            "otherwise": "phase subtraction unavailable; report coherence and raw estimates descriptively",
        },
    }


def _preflight_profile_ok(role: str, status: dict[str, Any]) -> bool:
    if status.get("result") != "PASS":
        return False
    firmware = status.get("firmware") or {}
    if role == "receiver":
        return all(firmware.get(key) == value for key, value in {
            "firmware": "sdr8266-rawburst", "version": RX_VERSION,
            "chip": "ESP8266EX", "flash_bytes": 4_194_304,
            "cpu_mhz": 80, "map_safe": True, "radio": "off",
            "channel": 0, "rx_pll_offset_units": 0,
        }.items()) and status.get("rf_stimulus_used") is False
    return all(firmware.get(key) == value for key, value in {
        "firmware": "sdr8266-tx-fixed-2412", "version": TX_VERSION,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": 80, "radio": "off", "channel": 0,
        "tx_pll_offset_units": 0, "tone_gate_off_readback": True,
        "shutdown_checks_passed": True,
    }.items()) and status.get("action") == "status"


def _check_preflight_receipts(repo_root: Path) -> dict[str, dict[str, Any]]:
    receipts: dict[str, dict[str, Any]] = {}
    for role, relative in EXPECTED_PREFLIGHT.items():
        path = repo_root / relative
        if not path.is_file():
            raise ValueError(f"fresh status receipt is missing: {relative}")
        receipt = json.loads(path.read_text(encoding="utf-8"))
        if not _preflight_profile_ok(role, receipt):
            raise ValueError(f"preflight receipt does not match the planned {role} profile")
        receipts[role] = {"file": relative, "sha256": _sha256_file(path)}
    return receipts


def _source_files_hashes(repo_root: Path) -> dict[str, str]:
    return {relative: _sha256_file(repo_root / relative)
            for relative in EXPECTED_IMPLEMENTATION_FILES}


def create_preregistration(*, seed: int = 82661130,
                           created_utc: str | None = None,
                           repo_root: Path = ROOT) -> dict[str, Any]:
    """Create a frozen method, explicit schedule and exact local-input manifest."""
    repo_root = Path(repo_root).resolve()
    artifacts: dict[str, dict[str, Any]] = {}
    for role, expected in EXPECTED_ARTIFACTS.items():
        image = repo_root / expected["image_file"]
        build = repo_root / expected["build_receipt_file"]
        if (not image.is_file() or _sha256_file(image) != expected["image_sha256"] or
                not build.is_file()):
            raise ValueError(f"pinned {role} firmware image/build is missing or changed")
        build_receipt = json.loads(build.read_text(encoding="utf-8"))
        if (build_receipt.get("result") != "PASS" or
                build_receipt.get("sha256") != expected["image_sha256"]):
            raise ValueError(f"pinned {role} build receipt does not bind its image")
        entry = {
            "image_file": expected["image_file"],
            "image_sha256": expected["image_sha256"],
            "build_receipt_file": expected["build_receipt_file"],
            "build_receipt_sha256": _sha256_file(build),
        }
        if expected["map_receipt_file"]:
            map_path = repo_root / expected["map_receipt_file"]
            map_receipt = json.loads(map_path.read_text(encoding="utf-8"))
            if map_receipt.get("result") != "PASS":
                raise ValueError(f"pinned {role} memory-map receipt did not pass")
            entry["map_receipt_file"] = expected["map_receipt_file"]
            entry["map_receipt_sha256"] = _sha256_file(map_path)
        artifacts[role] = entry

    method = _expected_plan_method(seed)
    return {
        "schema": PREREG_SCHEMA,
        "claim_class": "PREREGISTRATION",
        "result": "FROZEN; NOT EXECUTED",
        "created_utc": created_utc or datetime.now(timezone.utc).isoformat(),
        "mission": "SDR8266-RX-001 / SDR8266-TX-001",
        "question": (
            "With Board B TX held at requested offset 0, does the Board A rawburst phase-slope spread "
            "differ between symmetric requested TX-minus-RX settings -6/+6 and the farther -12 control, "
            "and do source-on captures show a paired lag-one coherence increase over independently "
            "verified source-off controls?"
        ),
        "hypothesis": "Finite-record phase-slope variability is higher at the symmetric near offsets -6 and +6 than at the farther -12 setting.",
        "devices": {
            "receiver": {
                "alias": "Board A", "initial_port_locator": "COM21",
                "firmware": "sdr8266-rawburst", "version": RX_VERSION,
                "cpu_mhz": 80, "host_baud": RX_BAUD, "flash_bytes": 4_194_304,
                "image_file": EXPECTED_ARTIFACTS["receiver"]["image_file"],
                "image_sha256": RX_IMAGE_SHA256,
            },
            "source": {
                "alias": "Board B", "initial_port_locator": "COM24",
                "firmware": "sdr8266-tx-fixed-2412", "version": TX_VERSION,
                "cpu_mhz": 80, "host_baud": TX_BAUD, "flash_bytes": 4_194_304,
                "image_file": EXPECTED_ARTIFACTS["source"]["image_file"],
                "image_sha256": TX_IMAGE_SHA256,
            },
        },
        "pre_run_status_receipts": _check_preflight_receipts(repo_root),
        "method": method,
        "gates": _expected_gates(),
        "restoration": {
            "firmware_flash_planned": False,
            "receiver": "Board A stays on its live-confirmed rawburst 0.1.3 / 80 MHz image; each noncenter capture must issue software RX-center restoration and finish radio-off.",
            "source": "Board B stays on TX 0.1.18; its 30 ms RAWBURST_WINDOW pulses require explicit host start, then gate/clock/PBUS/Wi-Fi/TX teardown and verified radio-off.",
            "final_gate": "End only with fresh Board A INFO showing channel 0/RX offset 0/radio off and Board B TX STATUS showing gate off/radio off/shutdown checks passed.",
        },
        "implementation_sources": _source_files_hashes(repo_root),
        "firmware_source_snapshots": EXPECTED_SNAPSHOTS,
        "artifacts": artifacts,
        "software_environment": {
            "python": "3.13.16", "numpy": "2.5.5", "pyserial": "3.5",
            "esptool": "4.14.0 (no flashing planned)",
        },
        "limits": [
            "Requested RX/TX PLL units have no synthesizer readback and are uncalibrated.",
            "40 MS/s is replay metadata, not a measured RF sample rate.",
            "Peer capture and firmware gate status do not measure absolute RF output, spectrum, power or compliance.",
            "Source-off captures do not establish ambient RF absence; third-party communications will not be decoded.",
        ],
    }


def validate_preregistration(plan: dict[str, Any], *,
                             repo_root: Path = ROOT) -> list[dict[str, Any]]:
    """Reject a changed or incomplete schedule before any hardware access."""
    if plan.get("schema") != PREREG_SCHEMA or plan.get("result") != "FROZEN; NOT EXECUTED":
        raise ValueError("a frozen, unexecuted RX-LO source-control preregistration is required")
    method = plan.get("method") or {}
    seed = method.get("randomization_seed")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("preregistration is missing its integer randomization seed")
    expected_method = _expected_plan_method(seed)
    if method != expected_method:
        raise ValueError("preregistration method, fixed profiles, stop criteria or schedule changed")
    expected = expected_method["schedule"]
    active = sum(row["condition"] == "source_on" for row in expected)
    off = sum(row["condition"] == "source_off" for row in expected)
    if len(expected) != 24 or active != 12 or off != 12:
        raise ValueError("frozen schedule must contain 12 active and 12 source-off captures")
    if plan.get("gates") != _expected_gates():
        raise ValueError("preregistration analysis gates or fixed thresholds changed")
    created_utc = plan.get("created_utc")
    if not isinstance(created_utc, str) or not created_utc:
        raise ValueError("preregistration timestamp is missing")
    expected_plan = create_preregistration(
        seed=seed, created_utc=created_utc, repo_root=repo_root)
    if plan != expected_plan:
        raise ValueError(
            "preregistration question, hypothesis, devices, restoration, limits or pinned inputs changed")
    return expected


def verify_registered_inputs(plan: dict[str, Any], *, repo_root: Path = ROOT) -> None:
    """Verify exact scripts, firmware artifacts, source snapshots and preflight receipts."""
    implementation = plan.get("implementation_sources") or {}
    if set(implementation) != set(EXPECTED_IMPLEMENTATION_FILES):
        raise ValueError("preregistration does not hash the exact runner, analyzer, parser and firmware inputs")
    for relative, digest in implementation.items():
        path = repo_root / relative
        if not path.is_file() or _sha256_file(path) != digest:
            raise ValueError(f"registered implementation source changed: {relative}")

    artifacts = plan.get("artifacts") or {}
    if set(artifacts) != set(EXPECTED_ARTIFACTS):
        raise ValueError("preregistration does not pin the receiver and source images")
    for role, expected in EXPECTED_ARTIFACTS.items():
        entry = artifacts[role]
        image_path = repo_root / entry.get("image_file", "")
        build_path = repo_root / entry.get("build_receipt_file", "")
        if (entry.get("image_file") != expected["image_file"] or
                entry.get("image_sha256") != expected["image_sha256"] or
                not image_path.is_file() or _sha256_file(image_path) != expected["image_sha256"]):
            raise ValueError(f"registered {role} image changed")
        if not build_path.is_file() or _sha256_file(build_path) != entry.get("build_receipt_sha256"):
            raise ValueError(f"registered {role} build receipt changed")
        build = json.loads(build_path.read_text(encoding="utf-8"))
        if build.get("result") != "PASS" or build.get("sha256") != expected["image_sha256"]:
            raise ValueError(f"registered {role} build receipt does not bind its image")
        map_file = expected["map_receipt_file"]
        if map_file:
            map_path = repo_root / map_file
            if (entry.get("map_receipt_file") != map_file or not map_path.is_file() or
                    _sha256_file(map_path) != entry.get("map_receipt_sha256") or
                    json.loads(map_path.read_text(encoding="utf-8")).get("result") != "PASS"):
                raise ValueError(f"registered {role} SRAM map receipt changed or did not pass")

    if plan.get("firmware_source_snapshots") != EXPECTED_SNAPSHOTS:
        raise ValueError("firmware source snapshot pins do not match the known RX/TX artifacts")
    for snapshot in EXPECTED_SNAPSHOTS.values():
        commit = snapshot["source_commit"]
        for relative, digest in snapshot["files_sha256"].items():
            if not re.fullmatch(r"[0-9A-F]{64}", digest):
                raise ValueError(f"invalid source snapshot hash: {relative}")
            result = subprocess.run(
                ["git", "-C", str(repo_root), "show", f"{commit}:{relative}"],
                capture_output=True, check=False,
            )
            if result.returncode != 0 or hashlib.sha256(result.stdout).hexdigest().upper() != digest:
                raise ValueError(f"pinned firmware source snapshot changed: {relative}")

    receipt_pins = plan.get("pre_run_status_receipts") or {}
    if set(receipt_pins) != {"receiver", "source"}:
        raise ValueError("preregistration must pin both fresh preflight receipts")
    for role, pin in receipt_pins.items():
        path = repo_root / pin["file"]
        if not path.is_file() or _sha256_file(path) != pin.get("sha256"):
            raise ValueError(f"registered preflight status changed: {role}")
        status = json.loads(path.read_text(encoding="utf-8"))
        if not _preflight_profile_ok(role, status):
            raise ValueError(f"registered preflight status is not safe/off: {role}")


def _validate_receiver(info: dict[str, Any]) -> dict[str, Any]:
    required = {
        "firmware": "sdr8266-rawburst", "version": RX_VERSION,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": 80, "map_safe": True, "radio": "off",
        "channel": 0, "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
    }
    mismatches = [key for key, value in required.items() if info.get(key) != value]
    if mismatches:
        raise RuntimeError(f"Board A rawburst preflight mismatch: {', '.join(mismatches)}")
    return {"alias": "Board A", "radio_off_verified": True,
            "profile": {key: info.get(key) for key in required}}


def _validate_source(status: dict[str, Any]) -> dict[str, Any]:
    firmware = status.get("firmware") or {}
    required = {
        "firmware": "sdr8266-tx-fixed-2412", "version": TX_VERSION,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": 80, "radio": "off", "channel": 0,
        "center_mhz": 0, "tx_pll_offset_units": 0,
        "tone_gate_off_readback": True, "manual_mode_off_readback": True,
        "pbus_teardown_ok": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "shutdown_checks_passed": True,
    }
    mismatches = [key for key, value in required.items() if firmware.get(key) != value]
    if (status.get("result") != "PASS" or status.get("action") != "status" or mismatches or
            status.get("radio_off_verified") is not True or
            status.get("shutdown_checks_passed") is not True):
        detail = ", ".join(mismatches) or "status/radio-off gate"
        raise RuntimeError(f"Board B TX source is not independently verified off: {detail}")
    return {"alias": "Board B", "radio_off_verified": True,
            "shutdown_checks_passed": True,
            "firmware": {key: firmware.get(key) for key in required}}


def validate_source_capture_timing(capture_receipt: dict[str, Any]) -> dict[str, Any]:
    """Check the bounded host gap and gate margin without claiming RF trigger timing."""
    source_control = capture_receipt.get("source_control") or {}
    gate = source_control.get("capture_gate_check") or {}
    timing = source_control.get("capture_timing") or {}
    delay_value = timing.get("gate_readback_reply_to_cap20_write_ms")
    remaining_value = gate.get("remaining_us_lower_bound_at_host_reply")
    if (not isinstance(delay_value, (int, float)) or isinstance(delay_value, bool) or
            not math.isfinite(float(delay_value)) or delay_value < 0.0):
        raise ValueError("active capture is missing a finite host gate-to-CAP20 timing interval")
    if (not isinstance(remaining_value, (int, float)) or isinstance(remaining_value, bool) or
            not math.isfinite(float(remaining_value)) or remaining_value < 0):
        raise ValueError("active capture is missing the source gate remaining-time lower bound")
    delay_ms = float(delay_value)
    remaining_us = int(remaining_value)
    write_margin_us = remaining_us - math.ceil(delay_ms * 1000.0)
    if (delay_ms > MAX_GATE_REPLY_TO_CAP20_WRITE_MS or
            write_margin_us < MIN_GATE_MARGIN_AT_CAP20_WRITE_US):
        raise ValueError("source gate admission timing failed the frozen host-gap or remaining-margin gate")
    return {
        "gate_readback_reply_to_cap20_write_ms": delay_ms,
        "remaining_lower_bound_at_gate_reply_us": remaining_us,
        "remaining_lower_bound_at_cap20_host_write_us": write_margin_us,
        "host_clock_only": True,
        "internal_rf_acquisition_trigger_overlap_observed": False,
    }


def _git_snapshot(repo_root: Path) -> dict[str, Any]:
    head = subprocess.run(["git", "-C", str(repo_root), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    branch = subprocess.run(["git", "-C", str(repo_root), "branch", "--show-current"],
                            capture_output=True, text=True, check=True).stdout.strip()
    status = subprocess.run(["git", "-C", str(repo_root), "status", "--porcelain"],
                            capture_output=True, text=True, check=True).stdout
    if branch != "campaign/initial-implementation" or status.strip():
        raise RuntimeError("physical run requires the frozen campaign branch and a clean worktree")
    return {"commit": head, "branch": branch, "working_tree_clean": True}


def _safe_off_receiver(info: dict[str, Any]) -> bool:
    return (info.get("chip") == "ESP8266EX" and info.get("radio") == "off" and
            info.get("channel") == 0 and info.get("rx_pll_offset_units") == 0)


def _final_safe_off_verified(postflight: dict[str, Any]) -> bool:
    receiver = postflight.get("receiver") or {}
    source = postflight.get("source") or {}
    return (
        receiver.get("radio_off_verified") is True and
        receiver.get("matched_profile") is True and
        source.get("radio_off_verified") is True and
        source.get("shutdown_checks_passed") is True
    )


def run_scan(receiver_port: str, source_port: str,
             preregistration_path: Path, output_dir: Path, *,
             identify_fn: Callable[..., dict[str, Any]] | None = None,
             capture_fn: Callable[..., dict[str, Any]] | None = None,
             source_status_fn: Callable[[str, str, str], dict[str, Any]] | None = None,
             repo_root: Path = ROOT) -> dict[str, Any]:
    """Run only the schedule frozen in the preregistration; abort on first failure."""
    ports = [receiver_port.strip(), source_port.strip()]
    if any(not port for port in ports) or len({port.casefold() for port in ports}) != 2:
        raise ValueError("explicit, distinct Board A and Board B ports are required")
    repo_root = Path(repo_root).resolve()
    preregistration_path = Path(preregistration_path).resolve()
    preregistration = json.loads(preregistration_path.read_text(encoding="utf-8"))
    schedule = validate_preregistration(preregistration, repo_root=repo_root)
    verify_registered_inputs(preregistration, repo_root=repo_root)
    git = _git_snapshot(repo_root)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"refusing to overwrite non-empty run directory: {output_dir}")

    identify_fn = identify_fn or identify_rawburst_port
    capture_fn = capture_fn or capture_port
    source_status_fn = source_status_fn or operate_tx_fixture
    run_order: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "result": "IN PROGRESS",
        "preregistration": _portable(preregistration_path, repo_root),
        "preregistration_sha256": _sha256_file(preregistration_path),
        "git": git,
        "receiver": {"alias": "Board A", "port": receiver_port,
                     "firmware": "sdr8266-rawburst", "version": RX_VERSION,
                     "cpu_mhz": 80, "host_baud": RX_BAUD},
        "source": {"alias": "Board B", "port": source_port,
                   "firmware": "sdr8266-tx-fixed-2412", "version": TX_VERSION,
                   "cpu_mhz": 80, "host_baud": TX_BAUD},
        "schedule": schedule,
        "captures": [],
    }
    summary: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "result": "IN PROGRESS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "capture_count_planned": len(schedule),
        "capture_count_completed": 0,
        "source_on_events_planned": sum(row["condition"] == "source_on" for row in schedule),
        "source_on_events_completed": 0,
        "hardware_accessed": True,
        "rf_scope": "Board B explicit 30 ms nominal 2412 MHz RAWBURST_WINDOW events only.",
        "scope": "Board A fixed-TX sample-domain RX-LO screen; not an RF calibration.",
    }
    _write_json(output_dir / "run-order.json", run_order)
    _write_json(output_dir / "run-summary.json", summary)
    identity: dict[str, Any] = {"created_utc": datetime.now(timezone.utc).isoformat(),
                                "receiver": None, "source": None}
    failure: dict[str, str] | None = None
    try:
        info = identify_fn(receiver_port, baud=RX_BAUD)
        identity["receiver"] = {"port": receiver_port, **_validate_receiver(info)}
        source = source_status_fn(source_port, "Board B", "status")
        identity["source"] = {"port": source_port, **_validate_source(source)}
        _write_json(output_dir / "identity-preflight.json", identity)
        run_order["identity_preflight"] = _portable(output_dir / "identity-preflight.json", repo_root)
        run_order["identity_preflight_sha256"] = _sha256_file(output_dir / "identity-preflight.json")
        _write_json(output_dir / "run-order.json", run_order)

        for planned in schedule:
            index = planned["sequence_index"]
            condition = planned["condition"]
            rx_offset = planned["receiver_pll_offset_units_requested"]
            sign = "plus" if rx_offset > 0 else "minus"
            stem = (f"cap-{index:02d}-b{planned['block']:02d}-rx-{sign}{abs(rx_offset):02d}-"
                    f"{condition}")
            payload_path = output_dir / f"{stem}.cap20"
            entry: dict[str, Any] = {
                **planned,
                "payload_file": _portable(payload_path, repo_root),
                "result": "IN PROGRESS",
            }
            pre_path = output_dir / f"{stem}-source-pre.json"
            post_path = output_dir / f"{stem}-source-post.json"
            receipt_path = payload_path.with_suffix(payload_path.suffix + ".capture.json")
            try:
                source_pre = source_status_fn(source_port, "Board B", "status")
                _write_json(pre_path, source_pre)
                _validate_source(source_pre)
                if condition == "source_on":
                    receipt = capture_fn(
                        receiver_port, payload_path, channel=1,
                        sample_count=EXPECTED_SAMPLES,
                        sample_rate_hz=SAMPLE_RATE_REPLAY_ASSUMPTION_HZ,
                        source_label=("Board B TX 0.1.18 fixed 30 ms channel-1 capture-window pulse; "
                                      f"fixed TX offset, preregistered RX screen; block={planned['block']} "
                                      f"pair={planned['pair_id']}"),
                        baud=RX_BAUD, timeout_s=10.0, source_port=source_port,
                        source_pll_offset_units=EXPECTED_SOURCE_OFFSET,
                        receiver_pll_offset_units=rx_offset)
                else:
                    receipt = capture_fn(
                        receiver_port, payload_path, channel=1,
                        sample_count=EXPECTED_SAMPLES,
                        sample_rate_hz=SAMPLE_RATE_REPLAY_ASSUMPTION_HZ,
                        source_label=("Board B TX 0.1.18 independently status-checked radio-off; "
                                      f"paired source-off control; block={planned['block']} "
                                      f"pair={planned['pair_id']}"),
                        baud=RX_BAUD, timeout_s=10.0, source_port=None,
                        source_pll_offset_units=EXPECTED_SOURCE_OFFSET,
                        receiver_pll_offset_units=rx_offset,
                        source_off_control=True)
                post = source_status_fn(source_port, "Board B", "status")
                _write_json(post_path, post)
                _validate_source(post)
                if receipt.get("result") != "PASS":
                    raise RuntimeError("capture controller did not return PASS")
                if not payload_path.is_file() or not receipt_path.is_file():
                    raise RuntimeError("capture controller returned without payload and sidecar")
                capture_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                if (capture_receipt.get("receiver_pll_offset_units_requested") != rx_offset or
                        capture_receipt.get("sample_count") != EXPECTED_SAMPLES or
                        capture_receipt.get("received_sample_count") != EXPECTED_SAMPLES):
                    raise RuntimeError("capture sidecar does not match the frozen receiver/sample profile")
                if condition == "source_off":
                    if (capture_receipt.get("source_off_control") is not True or
                            capture_receipt.get("source_rf_stimulus_commanded_by_capture_host") is not False):
                        raise RuntimeError("source-off sidecar lacks the explicit control marker")
                elif capture_receipt.get("source_off_control") is not False:
                    raise RuntimeError("active capture was marked as a source-off control")
                entry.update({
                    "capture_receipt_file": _portable(receipt_path, repo_root),
                    "capture_receipt_sha256": _sha256_file(receipt_path),
                    "payload_sha256": _sha256_file(payload_path),
                    "source_status_preflight": _portable(pre_path, repo_root),
                    "source_status_preflight_sha256": _sha256_file(pre_path),
                    "source_status_postflight": _portable(post_path, repo_root),
                    "source_status_postflight_sha256": _sha256_file(post_path),
                })
                if condition == "source_on":
                    entry["source_capture_timing"] = validate_source_capture_timing(capture_receipt)
                    summary["source_on_events_completed"] += 1
                entry["result"] = "PASS"
            except Exception as exc:
                entry.update({"result": "FAIL", "failure": {
                    "type": type(exc).__name__, "message": str(exc)}})
                for key, path in (
                    ("capture_receipt_file", receipt_path),
                    ("source_status_preflight", pre_path),
                    ("source_status_postflight", post_path),
                ):
                    if path.is_file():
                        entry[key] = _portable(path, repo_root)
                        entry[key + "_sha256"] = _sha256_file(path)
                if payload_path.is_file():
                    entry["payload_sha256"] = _sha256_file(payload_path)
                recovery = getattr(exc, "capture_recovery", None)
                if isinstance(recovery, dict):
                    entry["capture_recovery"] = recovery
                run_order["captures"].append(entry)
                failure = {"type": type(exc).__name__, "message": str(exc)}
                summary["capture_count_completed"] = sum(
                    item.get("result") == "PASS" for item in run_order["captures"])
                summary["failure"] = failure
                _write_json(output_dir / "run-order.json", run_order)
                _write_json(output_dir / "run-summary.json", summary)
                break
            run_order["captures"].append(entry)
            summary["capture_count_completed"] = len(run_order["captures"])
            _write_json(output_dir / "run-order.json", run_order)
            _write_json(output_dir / "run-summary.json", summary)
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        summary["failure"] = failure

    postflight: dict[str, Any] = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "receiver": None, "source": None, "source_estop_attempted": False,
    }
    try:
        final_info = identify_fn(receiver_port, baud=RX_BAUD)
        postflight["receiver"] = {
            "port": receiver_port,
            "radio_off_verified": _safe_off_receiver(final_info),
            "matched_profile": all(final_info.get(key) == value for key, value in {
                "firmware": "sdr8266-rawburst", "version": RX_VERSION,
                "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "cpu_mhz": 80, "map_safe": True,
            }.items()),
            "firmware": final_info,
        }
    except Exception as exc:
        postflight["receiver"] = {"port": receiver_port,
                                  "radio_off_verified": False,
                                  "failure": {"type": type(exc).__name__, "message": str(exc)}}
    try:
        final_source = source_status_fn(source_port, "Board B", "status")
        postflight["source"] = {
            "port": source_port,
            "status_receipt": final_source,
            **_validate_source(final_source),
        }
    except Exception as first_exc:
        postflight["source_status_failure"] = {
            "type": type(first_exc).__name__, "message": str(first_exc)}
        try:
            recovery = source_status_fn(source_port, "Board B", "estop")
            postflight["source_estop_attempted"] = True
            postflight["source_estop"] = recovery
            final_source = source_status_fn(source_port, "Board B", "status")
            postflight["source"] = {
                "port": source_port,
                "status_receipt": final_source,
                **_validate_source(final_source),
            }
        except Exception as recovery_exc:
            postflight["source_recovery_failure"] = {
                "type": type(recovery_exc).__name__, "message": str(recovery_exc)}
    _write_json(output_dir / "postflight.json", postflight)
    complete = (len(run_order["captures"]) == len(schedule) and
                all(item.get("result") == "PASS" for item in run_order["captures"]))
    safe_off = _final_safe_off_verified(postflight)
    result = ("CAPTURES_COMPLETE_PENDING_ANALYSIS" if complete and safe_off else
              "INCOMPLETE_SAFE_OFF" if safe_off else "FINAL_SAFE_OFF_UNVERIFIED")
    summary.update({
        "result": result,
        "failure": failure,
        "final_safe_off_verified": safe_off,
        "postflight": _portable(output_dir / "postflight.json", repo_root),
        "ended_utc": datetime.now(timezone.utc).isoformat(),
    })
    run_order["result"] = result
    run_order["postflight"] = summary["postflight"]
    run_order["postflight_sha256"] = _sha256_file(output_dir / "postflight.json")
    _write_json(output_dir / "run-order.json", run_order)
    summary["run_order"] = _portable(output_dir / "run-order.json", repo_root)
    _write_json(output_dir / "run-summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receiver-port", required=True,
                        help="current explicitly identified Board A CH340 port")
    parser.add_argument("--source-port", required=True,
                        help="current explicitly identified Board B CH340 port")
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = run_scan(args.receiver_port, args.source_port,
                           args.preregistration, args.output_dir)
    except Exception as exc:
        print(json.dumps({"result": "FAIL_BEFORE_CAPTURE", "failure": {
            "type": type(exc).__name__, "message": str(exc)}}, indent=2))
        return 2
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary.get("final_safe_off_verified") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
