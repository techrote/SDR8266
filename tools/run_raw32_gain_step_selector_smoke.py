#!/usr/bin/env python3
"""Run a source-off, no-capture runtime smoke of RAW32 gain profiles 0, 1, 2.

Only Board A is flashed. Its exact application image is verified before the
target flash and is restored after every attempted target flash. Board B and C
are never flashed. The smoke explicitly initializes each receive profile,
checks PBUS/layout readbacks, sends receiver OFF between profiles, and ends
with identity-bound A/B/C source/receiver safe-off checks. It does not capture
samples or issue a TX ARM/START command.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import preregister_raw32_gain_step as prereg  # noqa: E402
import run_raw32_gain_step as gain_runner  # noqa: E402
import run_raw32_longcode_bank_smoke as bank_smoke  # noqa: E402
from sdr8266 import rawburst_capture  # noqa: E402
from sdr8266.rawburst_gain_step_capture import (  # noqa: E402
    GAIN_VERSION,
    _parse_gain_init_fields,
    _verify_gain_profile,
)
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402

SCHEMA = "sdr8266-raw32-gain-step-selector-smoke/1"
RESTORE_SCHEMA = "sdr8266-raw32-gain-step-selector-restoration/1"
MISSION = "SDR8266-RX-RAW32-GAIN-STEP-SELECTOR-SMOKE"
OPERATOR_CONFIRMATION = "SMOKE-RAW32-GAIN-STEP-SELECTOR"
TARGET_RECEIPT = Path("evidence/build/rawburst-bank32-gain-0.1.0-20261202.json")
TARGET_IMAGE = Path(
    "dist/rawburst-bank32-gain-0.1.0/sdr8266-rawburst-bank32-gain-0.1.0.bin")
TARGET_MAP = Path("evidence/build/rawburst-bank32-gain-0.1.0-20261202-map.json")
RESTORE_RECEIPT = Path("evidence/build/rx-rawburst-0.1.3.json")
RESTORE_IMAGE = Path("dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin")
RESTORE_SHA256 = "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"
MAX_PREFLIGHT_AGE_S = 30 * 60

# These are the exact local files that provide the smoke's build, identity,
# serial, profile-selection, flash/readback, and recovery behavior.
PREREQUISITE_CODE = (
    "tools/run_raw32_gain_step_selector_smoke.py",
    "tools/run_raw32_gain_step.py",
    "tools/preregister_raw32_gain_step.py",
    "tools/run_raw32_longcode_bank_smoke.py",
    "tools/run_raw32_longcode_pilot.py",
    "tools/prepare_raw32_preflight.py",
    "tools/build_rawburst_gain_bank.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_gain_step_capture.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "specimens/rawburst019gainstep/platformio.ini",
    "specimens/rawburst019gainstep/src/main.cpp",
    "tests/test_raw32_gain_step_selector_smoke.py",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def _repo_path(value: str | Path, label: str) -> Path:
    return prereg._repo_path(value, label)


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _write_json(path: Path, value: dict[str, Any], *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if exclusive:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        return
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="\n", dir=path.parent,
                prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
            temporary = handle.name
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            try:
                Path(temporary).unlink()
            except OSError:
                pass


def _validate_preflight(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    collection = _repo_path(path, "A/B/C status/off preflight collection")
    preflight, bindings = prereg._validate_preflight(
        collection, now_utc=datetime.now(timezone.utc))
    age = float(preflight.get("age_seconds_at_freeze", -1))
    if not 0 <= age <= MAX_PREFLIGHT_AGE_S:
        raise ValueError("A/B/C status/off preflight must be fresh within 30 minutes")
    if set(preflight.get("boards", {})) != set("ABC"):
        raise ValueError("preflight must positively bind Boards A, B, and C")
    return preflight, bindings


def _build_artifacts() -> dict[str, dict[str, Any]]:
    """Revalidate the existing gain target and exact Board A restore build."""
    target_receipt_path = _repo_path(TARGET_RECEIPT, "gain-step target build receipt")
    target_image_path = _repo_path(TARGET_IMAGE, "gain-step target image")
    target_map_path = _repo_path(TARGET_MAP, "gain-step target map receipt")
    target_receipt = prereg._read_json(target_receipt_path, "gain-step target build receipt")
    if (target_receipt.get("schema") != "sdr8266-rawburst-gain-bank-build/1" or
            target_receipt.get("claim_class") != "TARGET-BUILD" or
            target_receipt.get("result") != "PASS" or
            target_receipt.get("image_header_and_checksum") != "PASS" or
            target_receipt.get("specimen") != "rawburst-bank32-gain-0.1.0"):
        raise ValueError("gain-step target build receipt is not an exact passing target build")
    settings = target_receipt.get("settings", {})
    required_flags = {
        "-D SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS=1",
        "-D SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_BANK=1",
    }
    if (settings.get("reported_version") != GAIN_VERSION or
            settings.get("environment") != "rawburst019gainstep080raw32_bank32_gain" or
            settings.get("board") != "esp12e" or
            settings.get("cpu_hz") != "80000000L" or
            settings.get("serial_baud") != "115200" or
            settings.get("flash_hz") != "40000000L" or
            settings.get("flash_mode") != "dout" or
            settings.get("platform") != "espressif8266@4.2.1" or
            settings.get("transmit_path") != "NOT-PRESENT" or
            not required_flags.issubset(set(settings.get("build_flags", [])))):
        raise ValueError("target build receipt does not bind the isolated RX-only gain profile")
    if (target_receipt.get("artifact_file") != _relative(target_image_path) or
            target_receipt.get("map_receipt_file") != _relative(target_map_path) or
            target_receipt.get("map_result") != "PASS" or
            not target_map_path.is_file() or
            _sha256(target_map_path) != target_receipt.get("map_receipt_sha256")):
        raise ValueError("target build or map receipt path/hash differs from its build record")
    target_map = prereg._read_json(target_map_path, "gain-step target map receipt")
    prereg._validate_target_map_receipt(
        target_map, target_receipt.get("target_elf_sha256"))
    target_bytes = target_receipt.get("artifact_bytes")
    target_hash = str(target_receipt.get("artifact_sha256", "")).upper()
    if (not isinstance(target_bytes, int) or target_bytes <= 0 or
            not target_image_path.is_file() or target_image_path.stat().st_size != target_bytes or
            _sha256(target_image_path) != target_hash):
        raise ValueError("gain-step target image size/hash differs from its build receipt")
    for path_field, hash_field in (
            ("source_file", "source_sha256_normalized_lf"),
            ("platformio_file", "platformio_sha256_normalized_lf")):
        source = _repo_path(target_receipt.get(path_field, ""),
                            f"target build {path_field}")
        if not source.is_file() or _source_sha256(source) != target_receipt.get(hash_field):
            raise ValueError(f"gain-step target {path_field} differs from its build receipt")
    builder = _repo_path(target_receipt.get("build_tool_file", ""),
                         "target build tool")
    if not builder.is_file() or _sha256(builder) != target_receipt.get("build_tool_sha256"):
        raise ValueError("gain-step build tool differs from its target receipt")

    target = {
        "specimen": target_receipt["specimen"],
        "receipt_file": _relative(target_receipt_path),
        "receipt_sha256": _sha256(target_receipt_path),
        "image_file": _relative(target_image_path),
        "image_sha256": target_hash,
        "image_bytes": target_bytes,
        "firmware_version": GAIN_VERSION,
        "map_receipt_file": _relative(target_map_path),
        "map_receipt_sha256": _sha256(target_map_path),
    }
    gain_runner._verify_artifact_entry(target, "receiver_target")

    return {"receiver_target": target, "restore_A": _restore_artifact()}


def _restore_artifact() -> dict[str, Any]:
    """Validate only the exact recovery image, so recovery survives target loss."""
    restore_receipt_path = _repo_path(RESTORE_RECEIPT, "Board A restore build receipt")
    restore_image_path = _repo_path(RESTORE_IMAGE, "Board A restore image")
    restore_receipt = prereg._read_json(restore_receipt_path, "Board A restore build receipt")
    if (restore_receipt.get("result") != "PASS" or
            restore_receipt.get("claim_class") != "TARGET-BUILD" or
            restore_receipt.get("image_header_and_checksum") != "PASS" or
            restore_receipt.get("specimen") != "rx-rawburst-0.1.3" or
            restore_receipt.get("settings", {}).get("board_profile") != "esp12e" or
            restore_receipt.get("settings", {}).get("cpu_hz") != "80000000L" or
            restore_receipt.get("settings", {}).get("flash_hz") != "40000000L" or
            restore_receipt.get("settings", {}).get("flash_mode") != "dout" or
            restore_receipt.get("sha256", "").upper() != RESTORE_SHA256 or
            restore_receipt.get("bytes") != 284304 or
            not restore_image_path.is_file() or
            restore_image_path.stat().st_size != 284304 or
            _sha256(restore_image_path) != RESTORE_SHA256):
        raise ValueError("exact RAWBURST 0.1.3 Board A restore build is missing or changed")
    restore = {
        "specimen": restore_receipt["specimen"],
        "receipt_file": _relative(restore_receipt_path),
        "receipt_sha256": _sha256(restore_receipt_path),
        "image_file": _relative(restore_image_path),
        "image_sha256": RESTORE_SHA256,
        "image_bytes": 284304,
    }
    gain_runner._verify_artifact_entry(restore, "restore_A")
    return restore


def _code_hashes() -> dict[str, str]:
    hashes: dict[str, str] = {}
    for relative in PREREQUISITE_CODE:
        path = _repo_path(relative, f"prerequisite code {relative}")
        if not path.is_file():
            raise ValueError(f"required smoke/prerequisite source is missing: {relative}")
        hashes[relative] = _source_sha256(path)
    return hashes


def _repository_head() -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                            check=True, capture_output=True, text=True, timeout=10)
    return result.stdout.strip()


def _check_empty_output(directory: Path) -> Path:
    output = _repo_path(directory, "selector-smoke evidence directory")
    if not output.is_dir():
        raise ValueError("selector-smoke evidence directory must already exist and be empty")
    if any(output.iterdir()):
        raise FileExistsError("refusing to use a non-empty selector-smoke evidence directory")
    return output


def _safe_off(ports: dict[str, str], identities: dict[str, str]) -> dict[str, Any]:
    return gain_runner._safe_off_all(
        ports, {"usb_identity_sha256_by_alias": identities})


def _resolve_recovery_ports(identities: dict[str, str],
                            overrides: dict[str, str | None]) -> dict[str, str]:
    """Resolve any available known boards; A is required only to flash restore."""
    current, _failures = bank_smoke._currently_identified_ports(identities)
    result: dict[str, str] = {}
    for alias in "ABC":
        port = overrides.get(alias) or current.get(alias)
        if port:
            gain_runner.validate_candidate_fingerprint(port, identities[alias])
            result[alias] = port
    if len({port.casefold() for port in result.values()}) != len(result):
        raise RuntimeError("recovery A/B/C port map contains duplicate endpoints")
    return result


def _all_off(receipt: Any) -> bool:
    return (isinstance(receipt, dict) and receipt.get("all_off") is True and
            all(isinstance(receipt.get(alias), dict) and
                receipt[alias].get("result") == "PASS" and
                receipt[alias].get("radio_off_verified") is True for alias in "ABC"))


def _validate_smoke(result: Any) -> dict[str, Any]:
    if (not isinstance(result, dict) or result.get("result") != "PASS" or
            result.get("capture_started") is not False or
            result.get("tx_started") is not False or
            not isinstance(result.get("profiles"), list) or
            [row.get("gain_index") for row in result["profiles"]] != [0, 1, 2]):
        raise RuntimeError("gain-selector helper did not pass exactly the no-capture/no-TX 0/1/2 smoke")
    for row in result["profiles"]:
        final = row.get("final_info")
        index = row.get("gain_index")
        if (row.get("result") != "PASS" or row.get("capture_started") is not False or
                row.get("tx_started") is not False or row.get("off_ack") != "OFF ok" or
                not isinstance(final, dict) or final.get("radio") != "off"):
            raise RuntimeError("a gain profile did not finish with verified receiver OFF")
        init_text = row.get("init")
        if not isinstance(init_text, str):
            raise RuntimeError("gain profile smoke omitted its exact INIT readback line")
        _verify_gain_profile(_parse_gain_init_fields(init_text), index,
                             label="selector-smoke recorded INIT")
        _verify_gain_profile(final, index, label="selector-smoke final INFO")
    for key in ("source_before", "source_after"):
        status = result.get(key)
        info = status.get("firmware") if isinstance(status, dict) else None
        if (not isinstance(info, dict) or
                not gain_runner.pilot._source_safe_off(info)):
            raise RuntimeError(f"Board B {key} status does not verify source-off")
    return result


def _board_b_018_status(port: str, identity: str) -> dict[str, Any]:
    """Read the preserved TX 0.1.18 source profile without issuing a command."""
    gain_runner.validate_candidate_fingerprint(port, identity)
    status = operate_tx_fixture(port, "Board B", "status")
    info = status.get("firmware", {}) if isinstance(status, dict) else {}
    if (status.get("result") != "PASS" or status.get("action") != "status" or
            status.get("radio_off_verified") is not True or
            status.get("shutdown_checks_passed") is not True or
            info.get("firmware") != "sdr8266-tx-fixed-2412" or
            info.get("version") != "0.1.18" or info.get("protocol") != 1 or
            info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
            info.get("cpu_mhz") != 80 or info.get("radio") != "off" or
            info.get("channel") != 0 or info.get("center_mhz") != 0 or
            info.get("tx_pll_offset_units") != 0 or info.get("ask") != 63 or
            info.get("apwr_code") != 32 or
            info.get("tone_gate_off_readback") is not True or
            info.get("tx_clock_disable_issued") is not True or
            info.get("tx_clock_readback") is not False or
            info.get("pbus_teardown_ok") is not True or
            info.get("manual_mode_off_readback") is not True or
            info.get("wifi_off_readback") is not True or
            info.get("shutdown_checks_passed") is not True or
            "fixed-long-code-pilot" not in str(info.get("capabilities", "")).split(",")):
        raise RuntimeError("Board B status does not match preserved stopped TX 0.1.18")
    # This outer capability comes from the generic TX status wrapper, not the
    # firmware INFO payload. The source helper consumes it as a provenance flag.
    info = dict(info)
    info["tx_clock_readback_available"] = (
        status.get("tx_clock_readback_available") is True)
    if not gain_runner.pilot._source_safe_off(info):
        raise RuntimeError("Board B TX 0.1.18 status does not pass source-safe-off checks")
    return {
        **status,
        "firmware": info,
        "status_reader": "sdr8266.txcontrol.operate_tx_fixture/status",
        "scope": "identity-bound TX 0.1.18 status only; no ARM/START/ESTOP command",
    }


def _selector_profile_smoke(ports: dict[str, str],
                            identities: dict[str, str]) -> dict[str, Any]:
    """Reuse the runner's exact readback smoke with Board B left on TX 0.1.18."""
    pilot = gain_runner.pilot
    original_source_status = pilot._source_status
    pilot._source_status = _board_b_018_status
    try:
        return gain_runner._smoke_gain_profiles(ports, identities)
    finally:
        pilot._source_status = original_source_status


def _record_failure(receipt: dict[str, Any], exc: BaseException) -> None:
    receipt["failure"] = {"type": type(exc).__name__, "message": str(exc)}


def _restore_a(ports: dict[str, str], identities: dict[str, str],
               artifact: dict[str, Any], smoke_path: Path,
               restoration_path: Path, *,
               pre_restore_receipt_error: dict[str, str] | None = None) -> dict[str, Any]:
    """Perform one durable exact-image restore attempt and final A/B/C safe-off."""
    checkpoint_sha = _sha256(smoke_path) if smoke_path.is_file() else None
    if restoration_path.exists():
        restoration = prereg._read_json(restoration_path, "selector-smoke restoration receipt")
        if restoration.get("schema") != RESTORE_SCHEMA:
            raise ValueError("existing restoration receipt has an unexpected schema")
        attempts = restoration.get("attempts")
        if not isinstance(attempts, list):
            raise ValueError("existing restoration receipt has malformed attempts")
    else:
        restoration = {
            "schema": RESTORE_SCHEMA,
            "mission": MISSION,
            "created_utc": _utc_now(),
            "smoke_receipt_file": _relative(smoke_path),
            "attempts": [],
        }
        attempts = restoration["attempts"]

    attempt: dict[str, Any] = {
        "attempt_index": len(attempts) + 1,
        "started_utc": _utc_now(),
        "smoke_checkpoint_sha256": checkpoint_sha,
        "restore_artifact": dict(artifact),
        "target_flash_attempted_before_restore": True,
        "restore_flash_attempted": False,
        "restore_exact_verified": False,
        "final_safe_off": {},
        "all_devices_radio_off_verified": False,
        "checkpoint_errors": ([dict(pre_restore_receipt_error)]
                              if pre_restore_receipt_error is not None else []),
        "result": "IN-PROGRESS",
    }
    attempts.append(attempt)
    restoration.update({
        "result": "IN-PROGRESS",
        "updated_utc": _utc_now(),
        "restore_artifact": dict(artifact),
        "latest_attempt_index": attempt["attempt_index"],
    })
    try:
        _write_json(restoration_path, restoration)
    except BaseException as exc:
        attempt["checkpoint_errors"].append(
            {"type": type(exc).__name__, "message": str(exc), "phase": "RESTORE-START"})

    def checkpoint(phase: str) -> None:
        try:
            restoration["updated_utc"] = _utc_now()
            _write_json(restoration_path, restoration)
        except BaseException as exc:
            attempt["checkpoint_errors"].append(
                {"type": type(exc).__name__, "message": str(exc), "phase": phase})

    try:
        try:
            attempt["pre_restore_safe_off"] = _safe_off(ports, identities)
            attempt["pre_restore_all_off"] = _all_off(attempt["pre_restore_safe_off"])
        except BaseException as exc:
            attempt["pre_restore_safe_off_error"] = {
                "type": type(exc).__name__, "message": str(exc)}
        gain_runner._refresh_ports(ports, identities, require_all=False)
        if "A" not in ports:
            raise RuntimeError("Board A identity is unavailable for exact-image restoration")
        attempt["restore_flash_attempted"] = True
        attempt["restore_flash_started_utc"] = _utc_now()
        # Persist the recovery obligation before invoking esptool. If evidence
        # storage fails, the already-durable main smoke receipt still says
        # restoration is required; perform the restore rather than abandoning it.
        checkpoint("PRE-RESTORE-FLASH")
        attempt["restore_flash"] = bank_smoke._flash_image(
            ports["A"], identities["A"], artifact["image_file"],
            artifact["image_sha256"], artifact["image_bytes"])
        attempt["restore_readback"] = bank_smoke._read_flash_hash(
            ports["A"], identities["A"], artifact["image_bytes"])
        attempt["restore_exact_verified"] = (
            attempt["restore_readback"].get("readback_bytes") == artifact["image_bytes"] and
            attempt["restore_readback"].get("readback_sha256") == artifact["image_sha256"])
        if not attempt["restore_exact_verified"]:
            raise RuntimeError("Board A post-restore application readback differs from exact 0.1.3")
        attempt["restore_flash_completed_utc"] = _utc_now()
    except BaseException as exc:
        attempt["failure"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        try:
            attempt["final_safe_off"] = _safe_off(ports, identities)
            attempt["all_devices_radio_off_verified"] = _all_off(attempt["final_safe_off"])
        except BaseException as exc:
            attempt["final_safe_off_error"] = {"type": type(exc).__name__, "message": str(exc)}
            attempt["all_devices_radio_off_verified"] = False
        attempt["finished_utc"] = _utc_now()
        attempt["result"] = (
            "PASS" if attempt.get("restore_exact_verified") is True and
            attempt.get("all_devices_radio_off_verified") is True and
            not attempt.get("checkpoint_errors") and
            "failure" not in attempt else "FAIL")
        restoration.update({
            "updated_utc": _utc_now(),
            "result": attempt["result"],
            "restore_exact_verified": attempt.get("restore_exact_verified") is True,
            "all_devices_radio_off_verified": (
                attempt.get("all_devices_radio_off_verified") is True),
            "final_safe_off": attempt.get("final_safe_off", {}),
            "failure": attempt.get("failure"),
        })
        checkpoint("RESTORE-COMPLETE")
    restoration["receipt_file"] = _relative(restoration_path)
    restoration["receipt_sha256"] = _sha256(restoration_path)
    return restoration


def run(preflight_path: Path, output_dir: Path, *,
        operator_confirmation: str | None = None,
        port_a: str | None = None, port_b: str | None = None,
        port_c: str | None = None) -> dict[str, Any]:
    """Run the source-off selector smoke. A target flash always leads to restore."""
    if operator_confirmation != OPERATOR_CONFIRMATION:
        raise PermissionError("selector smoke requires explicit --operator-confirmation "
                              + OPERATOR_CONFIRMATION)
    output = _check_empty_output(output_dir)
    preflight_collection = _repo_path(preflight_path, "A/B/C preflight collection")
    preflight, preflight_bindings = _validate_preflight(preflight_collection)
    artifacts = _build_artifacts()
    code_hashes = _code_hashes()
    head = _repository_head()
    identities = {
        alias: str(preflight["boards"][alias]["usb_identity_sha256"]).upper()
        for alias in "ABC"}
    initial_ports = {
        alias: str(preflight["boards"][alias]["port_at_preflight"])
        for alias in "ABC"}
    smoke_path = output / "selector-smoke.json"
    restoration_path = output / "restoration.json"
    receipt: dict[str, Any] = {
        "schema": SCHEMA,
        "mission": MISSION,
        "claim_class": "SOURCE-OFF-FIRMWARE-RUNTIME-SMOKE",
        "result": "IN-PROGRESS",
        "phase": "IDENTITY-RESOLUTION",
        "created_utc": _utc_now(),
        "repository_head_at_start": head,
        "operator_confirmation": {"required": True, "verified": True},
        "scope": {
            "receiver_alias": "A",
            "source_alias": "B",
            "status_only_alias": "C",
            "target_firmware": GAIN_VERSION,
            "gain_indices": [0, 1, 2],
            "capture_started": False,
            "receiver_initialized_for_readback": True,
            "receiver_off_after_each_profile": True,
            "tx_arm_or_start_command_issued": False,
            "source_stop_command_may_be_used_for_safe_off": True,
            "board_B_status_profile": "TX 0.1.18; identity-bound status only before and after selector checks",
            "board_B_or_C_flashed": False,
            "only_board_A_flashed": True,
            "absolute_rf_output_measured": False,
        },
        "preflight": {
            "collection_file": _relative(preflight_collection),
            "collection_sha256": _sha256(preflight_collection),
            "created_utc": preflight.get("created_utc"),
            "age_seconds_at_start": preflight.get("age_seconds_at_freeze"),
            "max_age_seconds": MAX_PREFLIGHT_AGE_S,
            "board_receipts": preflight_bindings.get("boards"),
            "ports_at_preflight": initial_ports,
        },
        "ports": {},
        "usb_identity_sha256_by_alias": identities,
        "artifacts": artifacts,
        "prerequisite_code_sha256_normalized_lf": code_hashes,
        "initial_A_application_readback": None,
        "target_flash_attempted": False,
        "target_flash": {"result": "NOT-RUN"},
        "candidate_status": None,
        "selector_smoke": None,
        "restoration_file": None,
        "restoration_sha256": None,
        "restoration_result": "NOT-REQUIRED",
        "restored_exact_A_image": False,
        "final_safe_off": {},
        "all_devices_radio_off_verified": False,
        "capture_started": False,
        "tx_started": False,
        "failure": None,
    }
    _write_json(smoke_path, receipt, exclusive=True)

    ports: dict[str, str] = {}
    failure: BaseException | None = None
    restoration: dict[str, Any] | None = None
    try:
        ports = gain_runner._resolve_ports(
            {"usb_identity_sha256_by_alias": identities},
            {"A": port_a, "B": port_b, "C": port_c})
        receipt["ports"] = dict(ports)
        receipt["phase"] = "PRE-FLASH-SAFE-OFF"
        _write_json(smoke_path, receipt)
        initial_safe_off = _safe_off(ports, identities)
        receipt["initial_safe_off"] = initial_safe_off
        if not _all_off(initial_safe_off):
            raise RuntimeError("freshly identified A/B/C did not verify source/receiver radio-off")

        receipt["phase"] = "VERIFY-ORIGINAL-A-IMAGE"
        _write_json(smoke_path, receipt)
        restore = artifacts["restore_A"]
        initial_readback = bank_smoke._read_flash_hash(
            ports["A"], identities["A"], restore["image_bytes"])
        receipt["initial_A_application_readback"] = {
            **initial_readback,
            "expected_sha256": restore["image_sha256"],
            "expected_bytes": restore["image_bytes"],
            "result": "PASS" if (
                initial_readback.get("readback_bytes") == restore["image_bytes"] and
                initial_readback.get("readback_sha256") == restore["image_sha256"])
                else "FAIL",
        }
        _write_json(smoke_path, receipt)
        if receipt["initial_A_application_readback"]["result"] != "PASS":
            raise RuntimeError("Board A initial application is not exact RAWBURST 0.1.3")

        receipt["phase"] = "TARGET-FLASH"
        receipt["target_flash_attempted"] = True
        receipt["target_flash"] = {
            "result": "IN-PROGRESS",
            "started_utc": _utc_now(),
            "board_alias": "A",
            "port": ports["A"],
            "usb_identity_sha256": identities["A"],
            "artifact": dict(artifacts["receiver_target"]),
        }
        # Durable before calling the target flasher: interruption recovery must
        # treat any attempted write as requiring exact A-image restoration.
        _write_json(smoke_path, receipt)
        receipt["target_flash"]["flash"] = bank_smoke._flash_image(
            ports["A"], identities["A"], artifacts["receiver_target"]["image_file"],
            artifacts["receiver_target"]["image_sha256"],
            artifacts["receiver_target"]["image_bytes"])
        receipt["target_flash"]["result"] = "PASS"
        receipt["target_flash"]["completed_utc"] = _utc_now()

        receipt["phase"] = "VERIFY-TARGET-RADIO-OFF"
        _write_json(smoke_path, receipt)
        receipt["candidate_status"] = gain_runner._verify_gain_target(
            ports["A"], identities["A"])
        receipt["phase"] = "READBACK-SMOKE-0-1-2"
        _write_json(smoke_path, receipt)
        receipt["selector_smoke"] = _validate_smoke(
            _selector_profile_smoke(ports, identities))
        receipt["phase"] = "SELECTOR-SMOKE-PASS"
        _write_json(smoke_path, receipt)
    except BaseException as exc:
        failure = exc
        _record_failure(receipt, exc)
    finally:
        if ports:
            if receipt.get("target_flash_attempted") is True:
                receipt["phase"] = "RESTORING-A"
                try:
                    _write_json(smoke_path, receipt)
                except BaseException as exc:
                    receipt.setdefault("checkpoint_errors", []).append(
                        {"type": type(exc).__name__, "message": str(exc),
                         "phase": "PRE-RESTORE"})
                    if failure is None:
                        failure = exc
                try:
                    restoration = _restore_a(
                        ports, identities, artifacts["restore_A"], smoke_path,
                        restoration_path)
                except BaseException as exc:
                    restoration = {
                        "schema": RESTORE_SCHEMA,
                        "result": "FAIL",
                        "error": {"type": type(exc).__name__, "message": str(exc)},
                        "restore_exact_verified": False,
                        "all_devices_radio_off_verified": False,
                    }
                    if failure is None:
                        failure = exc
            else:
                try:
                    final_safe_off = _safe_off(ports, identities)
                    receipt["final_safe_off"] = final_safe_off
                    receipt["all_devices_radio_off_verified"] = _all_off(final_safe_off)
                except BaseException as exc:
                    receipt["final_safe_off_error"] = {
                        "type": type(exc).__name__, "message": str(exc)}
                restoration = {
                    "schema": RESTORE_SCHEMA,
                    "mission": MISSION,
                    "result": "NOT-REQUIRED",
                    "target_flash_attempted": False,
                    "restored_exact_A_image": False,
                    "all_devices_radio_off_verified": (
                        receipt.get("all_devices_radio_off_verified") is True),
                    "reason": "no candidate target flash was attempted",
                }
                _write_json(restoration_path, restoration, exclusive=True)
            receipt["restoration_file"] = _relative(restoration_path)
            receipt["restoration_sha256"] = _sha256(restoration_path)
            receipt["restoration_result"] = restoration.get("result", "FAIL")
            receipt["restored_exact_A_image"] = (
                restoration.get("restore_exact_verified") is True)
            latest_attempts = restoration.get("attempts", [])
            if latest_attempts:
                receipt["pre_restore_smoke_sha256"] = latest_attempts[-1].get(
                    "smoke_checkpoint_sha256")
            if restoration.get("final_safe_off"):
                receipt["final_safe_off"] = restoration["final_safe_off"]
            receipt["all_devices_radio_off_verified"] = (
                restoration.get("all_devices_radio_off_verified") is True)
        receipt["failure"] = (
            {"type": type(failure).__name__, "message": str(failure)}
            if failure is not None else None)
        receipt["completed_utc"] = _utc_now()
        receipt["phase"] = "COMPLETE"
        receipt["result"] = (
            "PASS" if failure is None and receipt.get("selector_smoke", {}).get("result") == "PASS" and
            receipt.get("target_flash", {}).get("result") == "PASS" and
            receipt.get("restoration_result") == "PASS" and
            receipt.get("restored_exact_A_image") is True and
            receipt.get("all_devices_radio_off_verified") is True else "FAIL")
        _write_json(smoke_path, receipt)
    receipt["receipt_file"] = _relative(smoke_path)
    receipt["receipt_sha256"] = _sha256(smoke_path)
    return receipt


def restore_only(smoke_receipt_path: Path, *, operator_confirmation: str | None = None,
                 port_a: str | None = None, port_b: str | None = None,
                 port_c: str | None = None) -> dict[str, Any]:
    """Retry exact Board A restoration after an interrupted/failed smoke."""
    if operator_confirmation != OPERATOR_CONFIRMATION:
        raise PermissionError("restore-only requires explicit --operator-confirmation "
                              + OPERATOR_CONFIRMATION)
    smoke_path = _repo_path(smoke_receipt_path, "selector-smoke recovery receipt")
    receipt = prereg._read_json(smoke_path, "selector-smoke recovery receipt")
    if (receipt.get("schema") != SCHEMA or
            receipt.get("target_flash_attempted") is not True or
            receipt.get("capture_started") is not False or
            receipt.get("tx_started") is not False):
        raise ValueError("recovery receipt does not prove an attempted gain target flash")
    identities = receipt.get("usb_identity_sha256_by_alias")
    if (not isinstance(identities, dict) or set(identities) != set("ABC") or
            any(not isinstance(identities[a], str) or len(identities[a]) != 64
                for a in "ABC")):
        raise ValueError("recovery receipt does not bind all three USB identities")
    artifact = receipt.get("artifacts", {}).get("restore_A")
    current_restore = _restore_artifact()
    if artifact != current_restore:
        raise ValueError("recovery receipt restore artifact differs from the exact current 0.1.3 build")
    ports = _resolve_recovery_ports(
        identities, {"A": port_a, "B": port_b, "C": port_c})
    restoration_path = smoke_path.parent / "restoration.json"
    receipt["phase"] = "RESTORE-ONLY"
    receipt["restore_only_requested_utc"] = _utc_now()
    receipt["ports"] = dict(ports)
    receipt_checkpoint_error = None
    try:
        _write_json(smoke_path, receipt)
    except BaseException as exc:
        receipt_checkpoint_error = {
            "type": type(exc).__name__,
            "message": str(exc),
            "phase": "RESTORE-ONLY-PRE-RESTORE-SMOKE-CHECKPOINT",
        }
    restoration = _restore_a(
        ports, identities, artifact, smoke_path, restoration_path,
        pre_restore_receipt_error=receipt_checkpoint_error)
    receipt["restoration_file"] = _relative(restoration_path)
    receipt["restoration_sha256"] = _sha256(restoration_path)
    receipt["restoration_result"] = restoration.get("result")
    receipt["restored_exact_A_image"] = restoration.get("restore_exact_verified") is True
    receipt["final_safe_off"] = restoration.get("final_safe_off", {})
    receipt["all_devices_radio_off_verified"] = (
        restoration.get("all_devices_radio_off_verified") is True)
    receipt["phase"] = "RESTORE-ONLY-COMPLETE"
    receipt["updated_utc"] = _utc_now()
    # Preserve the original smoke disposition; recovery success is separate.
    receipt["restore_only_result"] = (
        "PASS" if restoration.get("result") == "PASS" else "FAIL")
    _write_json(smoke_path, receipt)
    receipt["receipt_file"] = _relative(smoke_path)
    receipt["receipt_sha256"] = _sha256(smoke_path)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--restore-only", type=Path,
                      help="retry exact A 0.1.3 restoration from selector-smoke.json")
    parser.add_argument("--preflight", type=Path,
                        help="fresh passing A/B/C status/off collection (run mode)")
    parser.add_argument("--output", type=Path,
                        help="existing empty evidence directory (run mode)")
    parser.add_argument("--operator-confirmation", required=True,
                        help=f"type {OPERATOR_CONFIRMATION} to authorize the reversible smoke/restore")
    parser.add_argument("--port-a")
    parser.add_argument("--port-b")
    parser.add_argument("--port-c")
    args = parser.parse_args(argv)
    try:
        if args.restore_only is not None:
            result = restore_only(
                args.restore_only,
                operator_confirmation=args.operator_confirmation,
                port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
            success = result.get("restore_only_result") == "PASS"
        else:
            if args.preflight is None or args.output is None:
                parser.error("run mode requires --preflight and --output")
            result = run(args.preflight, args.output,
                         operator_confirmation=args.operator_confirmation,
                         port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
            success = result.get("result") == "PASS"
        print(json.dumps({
            "result": result.get("result"),
            "restoration_result": result.get("restoration_result"),
            "restored_exact_A_image": result.get("restored_exact_A_image"),
            "all_devices_radio_off_verified": result.get("all_devices_radio_off_verified"),
            "receipt_file": result.get("receipt_file"),
        }, sort_keys=True))
        return 0 if success else 2
    except Exception as exc:
        print(f"gain-step selector smoke failed: {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
