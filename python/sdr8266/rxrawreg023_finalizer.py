"""Offline, fail-closed closeout for the single RX raw-register 0.2.3 run.

This module only reads evidence and writes a new finalization receipt. It never
opens serial ports, invokes flash tools, resets hardware, or transmits RF.
Acquisition/host/timing outcomes and restoration are reported as separate
gates, so a failed RX gate cannot hide a successful restoration.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .rxrawreg023 import (
    ATTEMPT_LOCK_PATH, ATTEMPT_LOCK_SCHEMA, FIXED_CAPTURE_PREFIX,
)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PLAN_PATH = Path("research/iqest-command-accept-timing-001/rawreg-023-one-shot-plan.json")
PLAN_SHA256 = "3D29154290C8B91E36C9ED84698858333BE2F2988C43AFC17CF8403193AD27C0"
EXPERIMENT_ID = "RXRAWREG-023-RADIOOFF-LOCAL-001"
HOSTED_CI_BRANCH = "research/iqest-command-accept-timing-001"
CAPTURE_SCHEMA = "sdr8266-iqest-raw-register-023-capture-v1"
REPLAY_SCHEMA = "sdr8266-iqest-raw-register-023-replay-v1"
ANALYSIS_SCHEMA = "sdr8266-rxrawreg-023-one-shot-analysis-v1"
FLASH_SCHEMA = "sdr8266-iqest-rawreg-flash-v1"
RESTORE_SCHEMA = "sdr8266-iqest-rawreg-restoration-v2"
IDENTITY_SCHEMA = "sdr8266-e4-board-c-v2-identity-preflight-v1"
ROLE_PREFLIGHT_SCHEMA = "sdr8266-iqest-source-association-preflight-v1"
ROM_IDENTITY_SCHEMA = "sdr8266-iqest-raw-candidate-rom-identity-v1"
RESTORE_SOURCE_OFF_SCHEMA = "sdr8266-iqest-rawreg-restore-source-off-check-v1"

BUILD_RECEIPT_PATH = Path(
    "evidence/build/rx-iqest-raw-register-0.2.3-160mhz-diagnostic.json"
)
BUILD_RECEIPT_SHA256 = "806894539DD248A8A88CD99348EFF3545ADEE4B428D4623CB2CFA7879B6C3854"
BUILD_IMAGE_PATH = Path(
    "specimens/rx023/.pio/build/rxrawreg160diag460800/firmware.bin"
)
BUILD_IMAGE_SHA256 = "E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88"
BUILD_IMAGE_BYTES = 294_720

RESTORE_BUILD_PATH = Path("evidence/build/rx-rawburst-460800-0.1.5.json")
RESTORE_BUILD_SHA256 = "2FFEAC0E323FCBF1115B799DAF853CFC264245F0827F2A09061ED0BD8D6492D4"
RESTORE_IMAGE_PATH = Path(
    "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin"
)
RESTORE_IMAGE_SHA256 = "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF"
RESTORE_IMAGE_BYTES = 284_288

HOST_GATE_NS = 200_000_000
RESTORE_STATE_MAX_AGE = timedelta(minutes=10)
ROLE_PREFLIGHT_MAX_AGE = timedelta(minutes=10)
ROM_IDENTITY_MAX_AGE = timedelta(hours=1)
SOURCE_OFF_MAX_AGE = timedelta(minutes=10)
PORT_RE = re.compile(r"COM[1-9][0-9]*\Z", re.IGNORECASE)
SHA256_RE = re.compile(r"[0-9a-fA-F]{64}\Z")
GIT_SHA_RE = re.compile(r"[0-9a-fA-F]{40,64}\Z")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _object(path: Path, label: str) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value, raw


def _path(path: str | Path, label: str) -> Path:
    value = Path(path).resolve()
    if not value.is_file():
        raise FileNotFoundError(f"{label} is missing: {value}")
    return value


def _safe_sibling(parent: Path, name: Any, label: str) -> Path:
    if (not isinstance(name, str) or not name or Path(name).name != name
            or "/" in name or "\\" in name):
        raise ValueError(f"{label} must be an adjacent filename")
    child = (parent / name).resolve()
    if child.parent != parent.resolve() or not child.is_file():
        raise ValueError(f"{label} is missing or escapes its evidence directory")
    return child


def _require_hash(path: Path, expected: Any, label: str) -> str:
    if not isinstance(expected, str) or SHA256_RE.fullmatch(expected) is None:
        raise ValueError(f"{label} has no valid SHA-256")
    actual = _sha256(path)
    if actual.casefold() != expected.casefold():
        raise ValueError(f"{label} SHA-256 does not match its receipt")
    return actual


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} has no timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} has an invalid timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label} timestamp has no timezone")
    return parsed.astimezone(timezone.utc)


def _safe_shutdown(info: Mapping[str, Any]) -> bool:
    return all(info.get(key) is True for key in (
        "shutdown_checks_passed", "tone_gate_off_readback", "pbus_teardown_ok",
        "manual_mode_off_readback", "wifi_off_readback", "tx_clock_disable_issued",
    )) and info.get("tx_clock_readback") is False


def _board_status(device: Any, board: str, port: str,
                  profile: tuple[str, str, int, int], *,
                  require_role_metadata: bool = False) -> dict[str, Any]:
    firmware, version, cpu_mhz, baud = profile
    if not isinstance(device, dict):
        raise ValueError(f"{board} identity record is missing")
    status = device.get("firmware_status")
    if (not isinstance(status, dict)
            or device.get("port_locator") != port
            or device.get("radio_off_verified") is not True
            or status.get("chip") != "ESP8266EX"
            or status.get("flash_bytes") != 4 * 1024 * 1024
            or status.get("firmware") != firmware
            or status.get("version") != version
            or status.get("cpu_mhz") != cpu_mhz
            or status.get("radio") != "off"):
        raise ValueError(f"{board} does not prove the expected ESP8266 profile and radio-off state")
    if device.get("host_baud") not in (None, baud):
        raise ValueError(f"{board} host baud differs from its pinned role")
    if "serial_baud" in status and status.get("serial_baud") != baud:
        raise ValueError(f"{board} firmware baud differs from its pinned role")
    if require_role_metadata and device.get("port_locator") != port:
        raise ValueError(f"{board} role locator does not match the shared port map")
    if board == "Board B":
        if (type(status.get("tx_window_ms")) is not int
                or status.get("tx_window_ms") != 0
                or device.get("gate_response") != "TG 0 0 0 0"
                or not _safe_shutdown(status)):
            raise ValueError("Board B fixed-source gate/shutdown checks are not verified off")
    return status


def _validate_ports(value: Mapping[str, Any], label: str) -> dict[str, str]:
    ports = value.get("ports_by_board")
    if (not isinstance(ports, dict) or set(ports) != {"Board A", "Board B", "Board C"}
            or any(not isinstance(port, str) or PORT_RE.fullmatch(port) is None
                   for port in ports.values())
            or len({port.upper() for port in ports.values()}) != 3):
        raise ValueError(f"{label} does not contain three distinct Board A/B/C COM locators")
    return {board: ports[board].upper() for board in ("Board A", "Board B", "Board C")}


def _validate_baseline(path: Path) -> tuple[dict[str, Any], dict[str, str], str]:
    receipt, raw = _object(path, "initial Board A/B/C identity/off receipt")
    ports = _validate_ports(receipt, "initial preflight")
    if (receipt.get("schema") != IDENTITY_SCHEMA or receipt.get("result") != "PASS"
            or receipt.get("serial_accessed") is not True):
        raise ValueError("initial identity/off receipt is not a passing selected-board preflight")
    devices = receipt.get("devices_by_board")
    if not isinstance(devices, dict) or set(devices) != set(ports):
        raise ValueError("initial preflight lacks exact Board A/B/C identities")
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    for board, profile in profiles.items():
        _board_status(devices.get(board), board, ports[board], profile)
        if devices[board].get("status_result") != "PASS":
            raise ValueError(f"initial preflight {board} status did not PASS")
    return receipt, ports, _sha256_bytes(raw)


def _validate_candidate_build(path: Path) -> tuple[dict[str, Any], str]:
    expected = (ROOT / BUILD_RECEIPT_PATH).resolve()
    if path.resolve() != expected:
        raise ValueError("candidate build receipt is not the pinned RX 0.2.3 receipt")
    receipt, _raw = _object(path, "candidate build receipt")
    digest = _sha256(path)
    if digest != BUILD_RECEIPT_SHA256:
        raise ValueError("candidate build receipt bytes differ from the pinned receipt")
    image = receipt.get("image")
    if (receipt.get("schema") != "sdr8266-iqest-raw-register-build-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("environment") != "rxrawreg160diag460800"
            or receipt.get("firmware_version") != "0.2.3-rawreg"
            or receipt.get("cpu_mhz") != 160 or receipt.get("serial_baud") != 460800
            or not isinstance(image, dict)
            or image.get("path") != BUILD_IMAGE_PATH.as_posix()
            or image.get("bytes") != BUILD_IMAGE_BYTES
            or image.get("sha256") != BUILD_IMAGE_SHA256):
        raise ValueError("candidate build profile/image is not the pinned RX 0.2.3 artifact")
    image_path = (ROOT / BUILD_IMAGE_PATH).resolve()
    if not image_path.is_relative_to(ROOT) or not image_path.is_file():
        raise ValueError("pinned candidate image is missing from the repository checkout")
    if image_path.stat().st_size != BUILD_IMAGE_BYTES or _sha256(image_path) != BUILD_IMAGE_SHA256:
        raise ValueError("candidate image bytes do not match the pinned build receipt")
    return receipt, digest


def _validate_restore_build() -> tuple[dict[str, Any], str]:
    path = (ROOT / RESTORE_BUILD_PATH).resolve()
    receipt, raw = _object(path, "pinned rawburst .15 restoration build receipt")
    digest = _sha256_bytes(raw)
    image_path = (ROOT / RESTORE_IMAGE_PATH).resolve()
    if (digest != RESTORE_BUILD_SHA256
            or receipt.get("result") != "PASS"
            or receipt.get("specimen") != "rx-rawburst-460800-0.1.5"
            or receipt.get("bytes") != RESTORE_IMAGE_BYTES
            or receipt.get("sha256") != RESTORE_IMAGE_SHA256
            or not image_path.is_relative_to(ROOT) or not image_path.is_file()
            or image_path.stat().st_size != RESTORE_IMAGE_BYTES
            or _sha256(image_path) != RESTORE_IMAGE_SHA256):
        raise ValueError("pinned rawburst .15 build receipt/image verification failed")
    return receipt, digest


def _validate_flash(path: Path, build_sha: str, baseline_sha: str,
                    baseline: Mapping[str, Any],
                    ports: Mapping[str, str], rom_identity_path: Path
                    ) -> tuple[dict[str, Any], str]:
    flash, raw = _object(path, "candidate flash/readback receipt")
    digest = _sha256_bytes(raw)
    if (flash.get("schema") != FLASH_SCHEMA or flash.get("result") != "PASS"
            or flash.get("readback_result") != "PASS"
            or flash.get("port") != ports["Board C"]
            or flash.get("board") != "Board C/right Wemos D1 mini"
            or flash.get("chip") != "ESP8266EX"
            or flash.get("firmware_version") != "0.2.3-rawreg"
            or flash.get("cpu_mhz") != 160 or flash.get("serial_baud") != 460800
            or flash.get("flash_bytes") != 4 * 1024 * 1024
            or flash.get("preflight_result") != "PASS"
            or flash.get("preflight_radio_off") is not True
            or flash.get("image_bytes") != BUILD_IMAGE_BYTES
            or flash.get("image_sha256") != BUILD_IMAGE_SHA256
            or flash.get("readback_sha256") != BUILD_IMAGE_SHA256
            or flash.get("build_receipt_sha256") != build_sha
            or flash.get("identity_preflight_sha256") != baseline_sha):
        raise ValueError("candidate flash receipt does not prove exact .2.3 full-image readback")
    if flash.get("image_file") != Path(BUILD_IMAGE_PATH).name:
        raise ValueError("candidate flash receipt names an unexpected image file")
    baseline_at = _timestamp(baseline.get("completed_utc"), "initial identity/off preflight")
    flash_created = _timestamp(flash.get("created_utc"), "candidate flash receipt")
    flash_completed = _timestamp(flash.get("completed_utc"), "candidate flash receipt")
    write_started = _timestamp(flash.get("write_flash_started_utc"), "candidate flash write")
    prewrite_completed = _timestamp(
        flash.get("pre_write_checks_completed_utc"), "candidate flash pre-write checks"
    )
    if (flash_created < baseline_at or flash_completed < write_started
            or write_started < baseline_at or write_started - baseline_at > timedelta(minutes=2)
            or flash_completed < flash_created or prewrite_completed > write_started
            or write_started - prewrite_completed > timedelta(seconds=5)
            or flash.get("identity_preflight_completed_utc") != baseline.get("completed_utc")):
        raise ValueError("candidate flash write is not bound to the fresh post-CI identity/off preflight")

    host = flash.get("host_execution_provenance")
    hosted_ci = host.get("hosted_ci") if isinstance(host, dict) else None
    runs = hosted_ci.get("runs") if isinstance(hosted_ci, dict) else None
    expected_ci = {
        ("SDR8266 qualification", "push", None),
        ("SDR8266 qualification", "pull_request", 32),
        ("Receiver inference offline laboratory", "pull_request", 32),
    }
    ci_keys: set[tuple[Any, Any, Any]] = set()
    ci_ids: set[int] = set()
    ci_id_map: dict[str, int] = {}
    ci_completed_map: dict[str, str] = {}
    ci_completed: list[datetime] = []
    if isinstance(runs, list):
        for item in runs:
            if not isinstance(item, dict):
                continue
            workflow = item.get("workflow")
            event = item.get("event")
            pull_request = item.get("pull_request")
            if (not isinstance(workflow, str) or not isinstance(event, str)
                    or (pull_request is not None and type(pull_request) is not int)):
                raise ValueError("candidate flash receipt has malformed exact-head hosted CI run identity")
            key = (workflow, event, pull_request)
            run_id = item.get("run_id")
            if (key not in expected_ci or key in ci_keys
                    or isinstance(run_id, bool) or not isinstance(run_id, int)
                    or run_id <= 0 or run_id in ci_ids
                    or item.get("conclusion") != "success"
                    or item.get("head_sha") != host.get("git_head")
                    or item.get("head_branch") != HOSTED_CI_BRANCH):
                raise ValueError("candidate flash receipt has invalid or duplicate exact-head hosted CI runs")
            completed_text = item.get("completed_at_utc")
            completed_at = _timestamp(completed_text, "hosted CI run")
            ci_keys.add(key)
            ci_ids.add(run_id)
            ci_id_map[f"{workflow}:{event}"] = run_id
            ci_completed_map[str(run_id)] = str(completed_text)
            ci_completed.append(completed_at)
    if (not isinstance(hosted_ci, dict) or hosted_ci.get("result") != "PASS"
            or hosted_ci.get("head_sha") != host.get("git_head")
            or hosted_ci.get("head_branch") != HOSTED_CI_BRANCH
            or hosted_ci.get("pull_request") != 32
            or not isinstance(runs, list) or len(runs) != 3
            or ci_keys != expected_ci or len(ci_completed) != 3
            or host.get("hosted_ci_head_sha") != host.get("git_head")
            or host.get("hosted_ci_run_ids") != ci_id_map
            or host.get("hosted_ci_completed_at_utc_by_run") != ci_completed_map):
        raise ValueError("candidate flash receipt lacks exact-head hosted CI completion provenance")
    if baseline_at <= max(ci_completed):
        raise ValueError("candidate flash baseline does not postdate all required exact-head CI runs")

    source_off = flash.get("pre_write_source_off_check")
    source_devices = source_off.get("devices_by_board") if isinstance(source_off, dict) else None
    source_ports = source_off.get("ports_by_board") if isinstance(source_off, dict) else None
    source_completed = (_timestamp(source_off.get("completed_utc"), "pre-write Board A/B source-off check")
                        if isinstance(source_off, dict) else None)
    rom_query_completed = _timestamp(
        flash.get("rom_chip_id_query_completed_utc"),
        "immediate pre-write Board C ROM chip_id query",
    )
    board_a = source_devices.get("Board A") if isinstance(source_devices, dict) else None
    board_b = source_devices.get("Board B") if isinstance(source_devices, dict) else None
    if (flash.get("selected_port_validation") != "PASS"
            or flash.get("rom_identity_match") != "PASS"
            or not isinstance(source_off, dict) or source_off.get("schema") != RESTORE_SOURCE_OFF_SCHEMA
            or source_off.get("result") != "PASS"
            or source_off.get("board_b_gate_response") != "TG 0 0 0 0"
            or source_ports != dict(ports)
            or not isinstance(board_a, dict) or board_a.get("radio") != "off"
            or board_a.get("firmware") != "sdr8266-rawburst" or board_a.get("version") != "0.1.3"
            or board_a.get("chip") != "ESP8266EX" or board_a.get("cpu_mhz") != 80
            or board_a.get("flash_bytes") != 4 * 1024 * 1024
            or not isinstance(board_b, dict) or board_b.get("radio") != "off"
            or board_b.get("firmware") != "sdr8266-tx-fixed-2412" or board_b.get("version") != "0.1.18"
            or board_b.get("chip") != "ESP8266EX" or board_b.get("cpu_mhz") != 80
            or board_b.get("flash_bytes") != 4 * 1024 * 1024
            or type(board_b.get("tx_window_ms")) is not int or board_b.get("tx_window_ms") != 0
            or not _safe_shutdown(board_b)
            or source_completed is None or source_completed < baseline_at
            or source_completed < rom_query_completed
            or source_completed > write_started
            or source_completed > prewrite_completed
            or write_started - source_completed > timedelta(seconds=15)):
        raise ValueError("candidate flash lacks an immediate live Board A/B source-off and Board C identity gate")

    rom, rom_raw = _object(rom_identity_path, "candidate flash ROM identity receipt")
    rom_sha = _sha256_bytes(rom_raw)
    rom_at = _timestamp(rom.get("completed_utc"), "candidate flash ROM identity receipt")
    if (rom.get("schema") != ROM_IDENTITY_SCHEMA or rom.get("result") != "PASS"
            or rom.get("board") != "Board C/right Wemos D1 mini"
            or rom.get("port") != ports["Board C"]
            or rom.get("chip_family") != "ESP8266EX"
            or rom.get("live_board_c_status_result") != "PASS"
            or rom.get("identity_preflight_sha256") != baseline_sha
            or flash.get("rom_identity_receipt_file") != rom_identity_path.name
            or flash.get("rom_identity_receipt_sha256") != rom_sha
            or flash.get("rom_identity_completed_utc") != rom.get("completed_utc")
            or flash.get("rom_chip_id_sha256_expected") != rom.get("rom_chip_id_sha256")
            or flash.get("rom_chip_id_sha256_observed") != rom.get("rom_chip_id_sha256")
            or rom_at <= baseline_at or rom_at <= max(ci_completed)
            or rom_at > write_started or write_started - rom_at > timedelta(minutes=1)):
        raise ValueError("candidate flash does not bind a fresh matching Board C ROM identity")
    return flash, digest


def _validate_capture_bundle(capture_path: Path, replay_path: Path,
                             analysis_path: Path, flash_path: Path,
                             flash: Mapping[str, Any], flash_sha: str,
                             build_sha: str, baseline_sha: str,
                             attempt_lock_path: Path) -> dict[str, Any]:
    parent = capture_path.parent.resolve()
    if any(path.parent.resolve() != parent for path in (replay_path, analysis_path, flash_path)):
        raise ValueError("capture, replay, analysis and flash receipt must share one run directory")
    capture_files = list(parent.glob("*.capture.json"))
    if len(capture_files) != 1 or capture_files[0].resolve() != capture_path.resolve():
        raise ValueError("run directory must contain exactly one capture receipt")

    capture, capture_raw = _object(capture_path, "capture receipt")
    replay, replay_raw = _object(replay_path, "independent replay receipt")
    analysis, analysis_raw = _object(analysis_path, "one-shot analysis receipt")
    if (capture.get("result") not in {"PASS", "FAIL", "INCONCLUSIVE"}
            or "failure" not in capture
            or (capture.get("failure") is not None
                and not isinstance(capture.get("failure"), dict))):
        raise ValueError("capture receipt result or failure field is missing or malformed")
    capture_sha = _sha256_bytes(capture_raw)
    replay_sha = _sha256_bytes(replay_raw)
    analysis_sha = _sha256_bytes(analysis_raw)
    if capture.get("schema") != CAPTURE_SCHEMA:
        raise ValueError("capture receipt is not the pinned .2.3 schema")
    identity = capture.get("firmware_identity_expected")
    profile = capture.get("capture_profile")
    live_info = capture.get("firmware")
    preparation = capture.get("receiver_preparation")
    if (not isinstance(identity, dict)
            or identity.get("chip") != "ESP8266EX"
            or identity.get("version") != "0.2.3-rawreg"
            or identity.get("cpu_mhz") != 160
            or identity.get("serial_baud") != 460800
            or identity.get("flash_bytes") != 4 * 1024 * 1024
            or identity.get("image_sha256") != BUILD_IMAGE_SHA256
            or profile != {
                "channel": 1, "sample_count": 64, "window_k": 11,
                "decimation": 16, "pll_offset_units": 0,
            }
            or not isinstance(live_info, dict)
            or live_info.get("firmware") != "sdr8266-rx-iqest"
            or live_info.get("version") != "0.2.3-rawreg"
            or live_info.get("chip") != "ESP8266EX"
            or live_info.get("cpu_mhz") != 160
            or live_info.get("serial_baud") != 460800
            or live_info.get("flash_bytes") != 4 * 1024 * 1024
            or live_info.get("radio") != "off"
            or live_info.get("rx_gain_capture_profile") != "sp8esa-rf0-vga0"
            or live_info.get("rx_gain_capture_rf") != 0
            or live_info.get("rx_gain_capture_vga") != 0
            or live_info.get("rx_gain_state") != "agc"
            or live_info.get("rx_gain_restore_ok") is not True
            or live_info.get("raw_register_capture_supported") is not True
            or live_info.get("rawreg_accept_ccount_supported") is not True
            or live_info.get("rawreg_latency_diagnostics_supported") is not True
            or not isinstance(preparation, dict)
            or preparation.get("gain_profile") != "sp8esa-rf0-vga0"
            or preparation.get("rf_gain_code") != 0
            or preparation.get("vga_gain_code") != 0
            or preparation.get("readback_verified") is not True
            or preparation.get("pll_offset_units") != 0
            or capture.get("device_alias") != "Board C/right Wemos D1 mini"
            or not isinstance(capture.get("port"), str)):
        raise ValueError("capture image, device or fixed receiver profile differs from the one-shot method")
    provenance = capture.get("host_execution_provenance")
    if (not isinstance(provenance, dict)
            or provenance.get("experiment_id") != EXPERIMENT_ID
            or provenance.get("verification_result") != "PASS"
            or provenance.get("plan_sha256") != PLAN_SHA256
            or not isinstance(provenance.get("git_head"), str)
            or GIT_SHA_RE.fullmatch(provenance["git_head"]) is None
            or not isinstance(provenance.get("source_freeze_sha256"), str)
            or SHA256_RE.fullmatch(provenance["source_freeze_sha256"]) is None):
        raise ValueError("capture lacks passing one-shot source/plan freeze provenance")
    lock, lock_raw = _object(attempt_lock_path, "experiment-wide one-shot attempt lock")
    lock_sha = _sha256_bytes(lock_raw)
    lock_ref = capture.get("attempt_lock")
    firmware_provenance = capture.get("firmware_readback_provenance")
    expected_lock_fields = {
        "schema": ATTEMPT_LOCK_SCHEMA,
        "experiment_id": EXPERIMENT_ID,
        "source_commit": provenance.get("git_head"),
        "hosted_ci_run_ids": provenance.get("hosted_ci_run_ids"),
        "hosted_ci_completed_at_utc_by_run": provenance.get("hosted_ci_completed_at_utc_by_run"),
        "candidate_image_sha256": BUILD_IMAGE_SHA256,
        "build_receipt_sha256": build_sha,
        "flash_receipt_sha256": flash_sha,
        "baseline_preflight_sha256": baseline_sha,
        "rom_identity_receipt_sha256": flash.get("rom_identity_receipt_sha256"),
        "plan_sha256": PLAN_SHA256,
        "source_freeze_sha256": provenance.get("source_freeze_sha256"),
        "device_alias": "Board C/right Wemos D1 mini",
        "port": capture.get("port"),
        "capture_prefix_basename": capture_path.name.removesuffix(".capture.json"),
        "capture_receipt_name": capture_path.name,
        "raw_wire_name": capture.get("raw_wire_file"),
    }
    if (not isinstance(lock_ref, dict)
            or lock_ref.get("schema") != ATTEMPT_LOCK_SCHEMA
            or lock_ref.get("path") != attempt_lock_path.name
            or str(lock_ref.get("sha256", "")).upper() != lock_sha
            or not isinstance(lock_ref.get("attempt_id"), str)
            or not lock_ref.get("attempt_id")
            or not isinstance(firmware_provenance, dict)
            or lock.get("attempt_id") != lock_ref.get("attempt_id")
            or any(lock.get(key) != value for key, value in expected_lock_fields.items())
            or str(firmware_provenance.get("flash_receipt_sha256", "")).upper() != flash_sha
            or str(firmware_provenance.get("identity_preflight_sha256", "")).upper() != baseline_sha
            or str(firmware_provenance.get("rom_identity_receipt_sha256", "")).upper()
            != str(flash.get("rom_identity_receipt_sha256", "")).upper()):
        raise ValueError("capture is not bound to the fixed experiment-wide attempt lock")
    counts = provenance.get("execution_counts")
    if (not isinstance(counts, dict)
            or any(type(counts.get(key)) is not int for key in
                   ("capture_attempts", "retries", "tx_commands"))
            or counts.get("capture_attempts") != 1
            or counts.get("retries") != 0
            or counts.get("tx_commands") != 0
            or capture.get("capture_command_attempted") is not True
            or capture.get("capture_command_write_returned") is not True):
        raise ValueError("execution ledger does not prove exactly one capture, no retries and no TX")
    if capture.get("firmware_readback_provenance", {}).get("image_sha256") != BUILD_IMAGE_SHA256:
        raise ValueError("capture firmware readback provenance does not bind the pinned candidate image")
    firmware_provenance = capture.get("firmware_readback_provenance", {})
    if (firmware_provenance.get("flash_receipt_file") != flash_path.name
            or firmware_provenance.get("flash_receipt_sha256") != flash_sha
            or firmware_provenance.get("build_receipt_file") != BUILD_RECEIPT_PATH.name
            or firmware_provenance.get("build_receipt_path") != BUILD_RECEIPT_PATH.as_posix()
            or flash.get("build_receipt_sha256") != build_sha
            or flash.get("identity_preflight_sha256") != baseline_sha):
        raise ValueError("capture readback provenance is not bound to the candidate flash and baseline")
    if capture.get("port", "").upper() != flash.get("port"):
        raise ValueError("capture locator differs from the pinned candidate flash receipt")
    if not isinstance(capture.get("owned_source_label"), str) or not capture["owned_source_label"].strip():
        raise ValueError("capture lacks its owned source/control label")

    wire_path = _safe_sibling(parent, capture.get("raw_wire_file"), "raw wire")
    wire_sha = _require_hash(wire_path, capture.get("raw_wire_sha256"), "raw wire")
    if len(wire_path.read_bytes()) != capture.get("raw_wire_bytes"):
        raise ValueError("raw wire byte count differs from the capture receipt")
    if (replay.get("schema") != REPLAY_SCHEMA or replay.get("result") != "PASS"
            or str(replay.get("capture_receipt_sha256", "")).upper() != capture_sha
            or str(replay.get("raw_wire_sha256", "")).upper() != wire_sha):
        raise ValueError("independent replay receipt does not bind the exact capture and wire bytes")
    from .rxrawreg023 import replay_capture_023

    if replay != replay_capture_023(capture_path):
        raise ValueError("saved independent replay output differs from replay of the exact capture wire")
    analysis_provenance = analysis.get("provenance")
    if (analysis.get("schema") != ANALYSIS_SCHEMA
            or analysis.get("experiment_id") != EXPERIMENT_ID
            or not isinstance(analysis_provenance, dict)
            or str(analysis_provenance.get("capture_receipt_sha256", "")).upper() != capture_sha
            or str(analysis_provenance.get("replay_receipt_sha256", "")).upper() != replay_sha
            or str(analysis_provenance.get("raw_wire_sha256", "")).upper() != wire_sha
            or analysis_provenance.get("source_commit") != provenance.get("git_head")
            or str(analysis_provenance.get("source_freeze_sha256", "")).upper()
            != provenance.get("source_freeze_sha256", "").upper()
            or str(analysis_provenance.get("plan_sha256", "")).upper() != PLAN_SHA256):
        raise ValueError("analysis output does not bind the exact capture/replay/wire and source provenance")

    # Recompute the fixed analysis and compare every field, so an edited report
    # cannot turn a failed host/acquisition/timing gate into a passing result.
    from .rxrawreg023_analysis import analyze_one_shot

    recomputed = analyze_one_shot(capture_path, replay_path)
    if analysis != recomputed:
        raise ValueError("analysis output differs from the fixed independent recomputation")
    return {
        "capture": capture,
        "replay": replay,
        "analysis": analysis,
        "capture_sha256": capture_sha,
        "replay_sha256": replay_sha,
        "analysis_sha256": analysis_sha,
        "attempt_lock": lock,
        "attempt_lock_sha256": lock_sha,
        "raw_wire_file": wire_path.name,
        "raw_wire_sha256": wire_sha,
        "raw_wire_bytes": wire_path.stat().st_size,
        "provenance": provenance,
    }


def _validate_role_preflight(path: Path, restore: Mapping[str, Any],
                             ports: Mapping[str, str],
                             build_sha: str,
                             now: datetime) -> tuple[dict[str, Any], str]:
    receipt, raw = _object(path, "candidate-role A/B/C pre-restore preflight")
    digest = _sha256_bytes(raw)
    if (receipt.get("schema") != ROLE_PREFLIGHT_SCHEMA
            or receipt.get("result") != "PASS"
            or receipt.get("ports_by_board") != dict(ports)
            or receipt.get("serial_ports_opened") != [ports["Board A"], ports["Board B"], ports["Board C"]]
            or receipt.get("s3_endpoints_opened") is not False
            or not isinstance(receipt.get("failures"), list)
            or receipt.get("failures")):
        raise ValueError("candidate-role preflight does not prove the exact selected A/B/C off-state")
    devices = receipt.get("devices_by_board")
    if not isinstance(devices, dict) or set(devices) != set(ports):
        raise ValueError("candidate-role preflight lacks exact three-board identity records")
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": ("sdr8266-rx-iqest", "0.2.3-rawreg", 160, 460800),
    }
    for board, profile in profiles.items():
        _board_status(devices.get(board), board, ports[board], profile, require_role_metadata=True)
    completed = _timestamp(receipt.get("completed_utc"), "candidate-role preflight")
    restored = _timestamp(restore.get("completed_utc"), "restoration receipt")
    if (completed > restored or restored - completed > ROLE_PREFLIGHT_MAX_AGE
            or completed - now > timedelta(seconds=60)):
        raise ValueError("candidate-role preflight is not fresh before restoration")
    if restore.get("candidate_role_preflight_file") != path.name:
        raise ValueError("restoration receipt names a different candidate-role preflight")
    if str(restore.get("candidate_role_preflight_sha256", "")).upper() != digest:
        raise ValueError("restoration receipt does not hash-bind the candidate-role preflight")
    if restore.get("candidate_build_receipt_sha256") != build_sha:
        raise ValueError("restoration receipt is not bound to the pinned candidate build receipt")
    return receipt, digest


def _validate_rom_identity(path: Path, restore: Mapping[str, Any],
                           baseline_sha: str, board_c_port: str,
                           now: datetime) -> tuple[dict[str, Any], str]:
    receipt, raw = _object(path, "Board C ROM identity receipt")
    digest = _sha256_bytes(raw)
    if (receipt.get("schema") != ROM_IDENTITY_SCHEMA
            or receipt.get("result") != "PASS"
            or receipt.get("board") != "Board C/right Wemos D1 mini"
            or receipt.get("port") != board_c_port
            or receipt.get("chip_family") != "ESP8266EX"
            or receipt.get("live_board_c_status_result") != "PASS"
            or receipt.get("identity_preflight_sha256") != baseline_sha
            or not isinstance(receipt.get("rom_chip_id_sha256"), str)
            or SHA256_RE.fullmatch(receipt["rom_chip_id_sha256"]) is None):
        raise ValueError("ROM identity receipt does not bind Board C to the initial preflight")
    completed = _timestamp(receipt.get("completed_utc"), "ROM identity receipt")
    restored = _timestamp(restore.get("completed_utc"), "restoration receipt")
    if (completed > restored or restored - completed > ROM_IDENTITY_MAX_AGE
            or completed - now > timedelta(seconds=60)):
        raise ValueError("ROM identity receipt is not fresh before restoration")
    if (restore.get("rom_identity_receipt_file") != path.name
            or str(restore.get("rom_identity_receipt_sha256", "")).upper() != digest
            or restore.get("rom_identity_match") != "PASS"
            or str(restore.get("rom_chip_id_sha256_expected", "")).upper()
            != receipt["rom_chip_id_sha256"].upper()
            or str(restore.get("rom_chip_id_sha256_observed", "")).upper()
            != receipt["rom_chip_id_sha256"].upper()):
        raise ValueError("restoration receipt does not bind the matching ROM identity result")
    return receipt, digest


def _check_restore_source_off(restore: Mapping[str, Any], ports: Mapping[str, str]) -> None:
    check = restore.get("prewrite_source_off_check")
    if (not isinstance(check, dict)
            or check.get("schema") != RESTORE_SOURCE_OFF_SCHEMA
            or check.get("result") != "PASS"
            or check.get("ports_by_board") != dict(ports)):
        raise ValueError("restoration pre-write source-off check did not PASS for this port map")
    source_off_at = _timestamp(check.get("completed_utc"), "pre-write source-off check")
    restore_created = _timestamp(restore.get("created_utc"), "restoration receipt")
    restore_completed = _timestamp(restore.get("completed_utc"), "restoration receipt")
    if (source_off_at < restore_created or source_off_at > restore_completed
            or restore_completed - source_off_at > SOURCE_OFF_MAX_AGE):
        raise ValueError("pre-write source-off check is not live within the restoration session")
    devices = check.get("devices_by_board")
    if not isinstance(devices, dict) or set(devices) != {"Board A", "Board B"}:
        raise ValueError("restoration pre-write source-off check lacks exact Board A/B identities")
    expected = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80),
    }
    for board, (firmware, version, cpu_mhz) in expected.items():
        info = devices.get(board)
        if (not isinstance(info, dict)
                or info.get("firmware") != firmware or info.get("version") != version
                or info.get("cpu_mhz") != cpu_mhz or info.get("chip") != "ESP8266EX"
                or info.get("flash_bytes") != 4 * 1024 * 1024
                or info.get("radio") != "off"):
            raise ValueError(f"{board} pre-write source-off identity is invalid")
    board_b = devices.get("Board B", {})
    if (check.get("board_b_gate_response") != "TG 0 0 0 0"
            or type(board_b.get("tx_window_ms")) is not int
            or board_b.get("tx_window_ms") != 0
            or not _safe_shutdown(board_b)):
        raise ValueError("Board B TX gate/shutdown state was not proven off before restoration")


def _validate_restoration(path: Path, candidate_flash_path: Path,
                          candidate_flash_sha: str, build_sha: str,
                          baseline_sha: str, restore_build_sha: str,
                          ports: Mapping[str, str],
                          role_path: Path | None, role_sha: str | None,
                          rom_path: Path, rom_sha: str,
                          now: datetime) -> tuple[dict[str, Any], str]:
    restore, raw = _object(path, "Board C restoration receipt")
    digest = _sha256_bytes(raw)
    recovery_mode = restore.get("recovery_mode")
    if recovery_mode is True:
        role_binding_ok = (
            role_path is None and role_sha is None
            and "candidate_role_preflight_file" in restore
            and restore.get("candidate_role_preflight_file") is None
            and "candidate_role_preflight_sha256" in restore
            and restore.get("candidate_role_preflight_sha256") is None
        )
    elif recovery_mode is False:
        role_binding_ok = (
            role_path is not None and role_sha is not None
            and restore.get("candidate_role_preflight_file") == role_path.name
            and str(restore.get("candidate_role_preflight_sha256", "")).upper() == role_sha
        )
    else:
        role_binding_ok = False
    if (restore.get("schema") != RESTORE_SCHEMA or restore.get("result") != "PASS"
            or restore.get("board") != "Board C/right Wemos D1 mini"
            or restore.get("port") != ports["Board C"]
            or not role_binding_ok
            or restore.get("restore_firmware") != "sdr8266-rawburst 0.1.5"
            or restore.get("restore_cpu_mhz") != 160
            or restore.get("restore_serial_baud") != 460800
            or restore.get("restore_flash_bytes") != 4 * 1024 * 1024
            or restore.get("write_flash_result") != "PASS"
            or restore.get("readback_result") != "PASS"
            or restore.get("radio_off_verified") is not True
            or restore.get("restore_image_file") != RESTORE_IMAGE_PATH.name
            or restore.get("restore_image_bytes") != RESTORE_IMAGE_BYTES
            or restore.get("restore_image_sha256") != RESTORE_IMAGE_SHA256
            or restore.get("readback_sha256") != RESTORE_IMAGE_SHA256
            or restore.get("restore_build_receipt_sha256") != restore_build_sha
            or restore.get("candidate_build_receipt_sha256") != build_sha
            or restore.get("candidate_image_sha256") != BUILD_IMAGE_SHA256
            or restore.get("candidate_flash_receipt_file") != candidate_flash_path.name
            or restore.get("candidate_flash_receipt_sha256") != candidate_flash_sha
            or restore.get("preflight_sha256") != baseline_sha
            or restore.get("rom_identity_receipt_file") != rom_path.name
            or str(restore.get("rom_identity_receipt_sha256", "")).upper() != rom_sha):
        raise ValueError("Board C restoration receipt does not prove the exact pinned .15 image/readback")
    created = _timestamp(restore.get("created_utc"), "restoration receipt")
    completed = _timestamp(restore.get("completed_utc"), "restoration receipt")
    if created > completed or completed - now > timedelta(seconds=60):
        raise ValueError("restoration receipt timestamps are invalid or future-dated")
    _check_restore_source_off(restore, ports)
    status = restore.get("status")
    if (not isinstance(status, dict)
            or status.get("firmware") != "sdr8266-rawburst"
            or status.get("version") != "0.1.5"
            or status.get("chip") != "ESP8266EX"
            or status.get("flash_bytes") != 4 * 1024 * 1024
            or status.get("cpu_mhz") != 160
            or status.get("serial_baud") != 460800
            or status.get("radio") != "off"
            or status.get("map_safe") is not True):
        raise ValueError("restoration application INFO does not prove Board C rawburst .15/off")
    # Confirm the actual restoration image and build receipt independently of
    # the flash tool's self-reported readback hashes.
    _validate_restore_build()
    return restore, digest


def _validate_final_state(path: Path, ports: Mapping[str, str],
                          restoration: Mapping[str, Any],
                          now: datetime | None = None) -> tuple[dict[str, Any], str]:
    state, raw = _object(path, "final all-board identity/off receipt")
    if (state.get("schema") != IDENTITY_SCHEMA or state.get("result") != "PASS"
            or state.get("ports_by_board") != dict(ports)
            or state.get("serial_accessed") is not True):
        raise ValueError("final all-board state receipt is not a passing selected-board preflight")
    restored_at = _timestamp(restoration.get("completed_utc"), "restoration receipt")
    checked_at = _timestamp(state.get("completed_utc"), "final all-board state receipt")
    current = now or datetime.now(timezone.utc)
    age = current.astimezone(timezone.utc) - checked_at
    if (checked_at < restored_at or age < timedelta(seconds=-60)
            or age > RESTORE_STATE_MAX_AGE):
        raise ValueError("final all-board radio-off preflight is stale or predates restoration")
    devices = state.get("devices_by_board")
    if not isinstance(devices, dict) or set(devices) != set(ports):
        raise ValueError("final state receipt lacks exact Board A/B/C records")
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    for board, profile in profiles.items():
        device = devices.get(board)
        status = _board_status(device, board, ports[board], profile)
        if device.get("status_result") != "PASS":
            raise ValueError(f"final all-board {board} identity/off status did not PASS")
        if board == "Board B" and not _safe_shutdown(status):
            raise ValueError("final Board B TX shutdown predicates are not safe-off")
    return state, _sha256_bytes(raw)


def finalize_one_shot(*, capture_path: str | Path, replay_path: str | Path,
                      analysis_path: str | Path,
                      candidate_build_receipt_path: str | Path = ROOT / BUILD_RECEIPT_PATH,
                      candidate_flash_receipt_path: str | Path,
                      baseline_preflight_path: str | Path,
                      restoration_path: str | Path,
                      candidate_role_preflight_path: str | Path | None = None,
                      rom_identity_path: str | Path,
                      final_state_path: str | Path,
                      output_path: str | Path,
                      attempt_lock_path: str | Path = ATTEMPT_LOCK_PATH,
                      now: datetime | None = None) -> dict[str, Any]:
    """Validate and close one immutable capture/evidence chain offline.

    Capture/replay/analysis/build/readback identity errors reject finalization.
    Restoration defects are retained as a distinct FAIL gate in the result,
    while the independently validated RX outcome remains visible.
    """
    capture_file = _path(capture_path, "capture receipt")
    replay_file = _path(replay_path, "independent replay receipt")
    analysis_file = _path(analysis_path, "analysis receipt")
    build_file = _path(candidate_build_receipt_path, "candidate build receipt")
    flash_file = _path(candidate_flash_receipt_path, "candidate flash receipt")
    baseline_file = _path(baseline_preflight_path, "baseline preflight")
    restore_file = _path(restoration_path, "restoration receipt")
    role_file: Path | None = None
    rom_file = _path(rom_identity_path, "ROM identity receipt")
    final_state_file = _path(final_state_path, "final all-board off receipt")
    attempt_lock_file = _path(attempt_lock_path, "experiment-wide one-shot attempt lock")
    expected_capture_file = Path(str(FIXED_CAPTURE_PREFIX) + ".capture.json").resolve()
    if capture_file != expected_capture_file:
        raise ValueError(f"finalizer only accepts the fixed one-shot capture receipt: {expected_capture_file}")
    if attempt_lock_file != ATTEMPT_LOCK_PATH.resolve():
        raise ValueError(f"finalizer only accepts the fixed experiment-wide attempt lock: {ATTEMPT_LOCK_PATH}")
    output_file = Path(output_path).resolve()
    if output_file.exists():
        raise FileExistsError(f"refusing to overwrite finalization receipt: {output_file}")
    if output_file.parent != capture_file.parent.resolve():
        raise ValueError("finalization result must be written beside the one-shot evidence bundle")

    plan_path = (ROOT / PLAN_PATH).resolve()
    plan_raw = plan_path.read_bytes()
    plan_sha = _sha256_bytes(plan_raw)
    plan = json.loads(plan_raw)
    if (plan_sha != PLAN_SHA256 or not isinstance(plan, dict)
            or plan.get("experiment_id") != EXPERIMENT_ID
            or plan.get("status") != "FROZEN-PLAN"):
        raise ValueError("repository one-shot plan is not the pinned frozen plan")
    candidate_build, build_sha = _validate_candidate_build(build_file)
    if candidate_build.get("target_execution") != "NOT_RUN":
        raise ValueError("candidate build receipt claim class/status changed unexpectedly")
    _restore_build, restore_build_sha = _validate_restore_build()
    baseline, ports, baseline_sha = _validate_baseline(baseline_file)
    observed_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    flash, flash_sha = _validate_flash(
        flash_file, build_sha, baseline_sha, baseline, ports, rom_file,
    )
    bundle = _validate_capture_bundle(
        capture_file, replay_file, analysis_file, flash_file,
        flash, flash_sha, build_sha, baseline_sha, attempt_lock_file,
    )
    if bundle["capture"].get("port", "").upper() != ports["Board C"]:
        raise ValueError("capture does not use Board C from the initial identity preflight")

    restoration_errors: list[str] = []
    role: dict[str, Any] | None = None
    role_sha: str | None = None
    rom: dict[str, Any] | None = None
    rom_sha: str | None = None
    restoration: dict[str, Any] | None = None
    restoration_sha: str | None = None
    final_state: dict[str, Any] | None = None
    final_state_sha: str | None = None
    try:
        # Read restore first for freshness and cross-receipt validation; any
        # defect is captured below as a restoration failure without changing RX.
        restoration, _ = _object(restore_file, "Board C restoration receipt")
        recovery_mode = restoration.get("recovery_mode")
        if recovery_mode is True:
            if candidate_role_preflight_path is not None:
                raise ValueError("recovery restoration must omit the candidate-role preflight input")
            if ("candidate_role_preflight_file" not in restoration
                    or restoration.get("candidate_role_preflight_file") is not None
                    or "candidate_role_preflight_sha256" not in restoration
                    or restoration.get("candidate_role_preflight_sha256") is not None):
                raise ValueError("recovery restoration must record null candidate-role receipt name and hash")
        elif recovery_mode is False:
            if candidate_role_preflight_path is None:
                raise ValueError("normal restoration requires a candidate-role preflight input")
            role_file = _path(candidate_role_preflight_path, "candidate-role preflight")
            role, role_sha = _validate_role_preflight(
                role_file, restoration, ports, build_sha, observed_now,
            )
        else:
            raise ValueError("restoration receipt must identify normal or recovery mode")
        rom, rom_sha = _validate_rom_identity(
            rom_file, restoration, baseline_sha, ports["Board C"], observed_now,
        )
        restoration, restoration_sha = _validate_restoration(
            restore_file, flash_file, flash_sha, build_sha, baseline_sha,
            restore_build_sha, ports, role_file, role_sha, rom_file, rom_sha,
            observed_now,
        )
        final_state, final_state_sha = _validate_final_state(
            final_state_file, ports, restoration, now=observed_now,
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        restoration_errors.append(f"{type(exc).__name__}: {exc}")

    analysis = bundle["analysis"]
    rx_result = analysis.get("result")
    restoration_gate = "PASS" if not restoration_errors else "FAIL"
    if restoration_gate == "FAIL" or rx_result == "FAIL":
        result = "FAIL"
    elif rx_result == "INCONCLUSIVE":
        result = "INCONCLUSIVE"
    elif rx_result == "PASS":
        result = "PASS"
    else:
        result = "FAIL"

    receipt = {
        "schema": "sdr8266-rxrawreg-023-one-shot-finalization-v1",
        "claim_class": "PHYSICAL-CAPTURE-AND-RESTORATION-CLOSEOUT",
        "experiment_id": EXPERIMENT_ID,
        "result": result,
        "created_utc": observed_now.isoformat(
            timespec="milliseconds").replace("+00:00", "Z"),
        "plan_file": PLAN_PATH.as_posix(),
        "plan_sha256": plan_sha,
        "capture_count": 1,
        "execution_counts": bundle["provenance"]["execution_counts"],
        "custom_tx_commanded": False,
        "capture_integrity": "PASS",
        "acquisition_integrity": analysis.get("acquisition_integrity"),
        "host_gates": analysis.get("host_gates"),
        "receiver_local_timing": analysis.get("receiver_local_timing"),
        "primary_metric": analysis.get("primary_metric"),
        "source_association": "NOT-TESTED",
        "calibrated_interpretation": "NOT-TESTED",
        "restoration_integrity": restoration_gate,
        "final_radio_off": "PASS" if restoration_gate == "PASS" else "FAIL",
        "restoration_errors": restoration_errors,
        "artifacts": {
            "attempt_lock": {
                "file": attempt_lock_file.name,
                "sha256": bundle["attempt_lock_sha256"],
                "attempt_id": bundle["attempt_lock"]["attempt_id"],
            },
            "candidate_build_receipt": {
                "path": BUILD_RECEIPT_PATH.as_posix(), "sha256": build_sha,
                "image_path": BUILD_IMAGE_PATH.as_posix(),
                "image_sha256": BUILD_IMAGE_SHA256, "image_bytes": BUILD_IMAGE_BYTES,
            },
            "candidate_flash_receipt": {
                "file": flash_file.name, "sha256": flash_sha,
                "readback_sha256": flash.get("readback_sha256"),
            },
            "baseline_preflight": {"file": baseline_file.name, "sha256": baseline_sha},
            "capture_receipt": {"file": capture_file.name, "sha256": bundle["capture_sha256"]},
            "raw_wire": {
                "file": bundle["raw_wire_file"], "sha256": bundle["raw_wire_sha256"],
                "bytes": bundle["raw_wire_bytes"],
            },
            "independent_replay": {"file": replay_file.name, "sha256": bundle["replay_sha256"]},
            "analysis": {"file": analysis_file.name, "sha256": bundle["analysis_sha256"]},
            "candidate_role_preflight": (
                {"file": role_file.name, "sha256": role_sha}
                if role_file is not None and role_sha else None
            ),
            "rom_identity": {"file": rom_file.name, "sha256": _sha256(rom_file)},
            "restoration": (
                {"file": restore_file.name, "sha256": restoration_sha,
                 "image_sha256": RESTORE_IMAGE_SHA256,
                 "build_receipt_sha256": restore_build_sha}
                if restoration_sha else {"file": restore_file.name, "sha256": _sha256(restore_file)}
            ),
            "final_all_board_state": (
                {"file": final_state_file.name, "sha256": final_state_sha}
                if final_state_sha else {"file": final_state_file.name, "sha256": _sha256(final_state_file)}
            ),
        },
        "interpretation_limits": [
            "A failed host/acquisition/timing gate remains failed even when restoration passes.",
            "The source association gate was not tested; Board B was required to remain source-off.",
            "CCOUNT remains receiver-local and uncalibrated; no RF/sample clock, absolute output or causal geometry claim follows.",
            "Only one capture was admitted by this frozen execution record; this is not a reproducibility claim.",
        ],
    }
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt


__all__ = ["finalize_one_shot"]
