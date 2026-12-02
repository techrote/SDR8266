#!/usr/bin/env python3
"""Independently verify one finite BANK32-0.1.2 source-off smoke run.

This verifier deliberately uses only the Python standard library and does not
import the acquisition runner, bank parser, build freezer, or campaign
analyzer. It checks the frozen plan and receipts, parses the four saved BANK
wire lines, and recomputes the binary metadata, payload, CRC, prefill, marker,
row-status, and CPU-local timing checks from bytes.

The guard is not part of the serial payload. Its integrity is therefore
reported as a firmware end-of-capture gate, independently checked against the
saved wire line and receipts, rather than claimed as a direct host readback.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path
from typing import Any


TOOL_PATH = Path(__file__).resolve()
TOOL_REPO_ROOT = TOOL_PATH.parents[1]
PLAN_SCHEMA = "sdr8266-raw32-longcode-bank-smoke-preregistration/1"
INSTALL_SCHEMA = "sdr8266-raw32-longcode-bank-smoke-installation/1"
RUN_SCHEMA = "sdr8266-raw32-longcode-bank-smoke-run/1"
RESTORE_SCHEMA = "sdr8266-raw32-longcode-bank-smoke-restoration/1"
BANK_SCHEMA = "sdr8266-raw32-bank-capture/1"
VERIFICATION_SCHEMA = "sdr8266-raw32-longcode-bank-smoke-independent-verification/1"

ROWS = 32
SAMPLES_PER_ROW = 64
PAYLOAD_BYTES = ROWS * SAMPLES_PER_ROW * 4
METADATA_ROW = struct.Struct("<5I")
METADATA_BYTES = ROWS * METADATA_ROW.size
FIRST_US = 1_000
PERIOD_US = 100_000
MAX_LATENESS_US = 1_000
PREFILL_WORDS = ROWS * SAMPLES_PER_ROW
PREFILL_TOKEN = "5AA"
READY_LEASE_MS = 1_500
RX_LEASE_MS = 8_000
ROW_STATUS_OK = ((SAMPLES_PER_ROW + 1) << 16) | SAMPLES_PER_ROW
MAX_ROW_CAPTURE_CYCLES = 80_000

HEX8 = re.compile(r"[0-9A-F]{8}\Z")
HEX64 = re.compile(r"[0-9A-F]{64}\Z")
DECIMAL = re.compile(r"(?:0|[1-9][0-9]*)\Z")
NONCE = re.compile(r"[0-9A-F]{8}\Z")

OUTPUT_NAMES = {
    "installation_checkpoint": "installation.json",
    "capture_payload": "capture/bank.raw32",
    "capture_metadata": "capture/bank.metadata.bin",
    "capture_receipt": "capture/bank.bank.json",
    "run_receipt": "run.json",
    "restoration_receipt": "restoration.json",
}


class VerificationError(ValueError):
    """The frozen source-off smoke evidence failed an independent gate."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest().upper()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
        value = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VerificationError(f"could not read {label}: {exc}") from exc
    _need(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def _safe_repo_path(root: Path, value: str | Path, label: str) -> Path:
    _need(isinstance(value, (str, Path)) and str(value).strip() != "",
          f"{label} path is missing")
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise VerificationError(f"{label} escapes the repository root") from exc
    return resolved


def _existing_repo_file(root: Path, value: str | Path, label: str) -> Path:
    path = _safe_repo_path(root, value, label)
    _need(path.is_file(), f"{label} does not exist: {value}")
    return path


def _relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _verify_sha(value: Any, label: str) -> str:
    _need(isinstance(value, str) and HEX64.fullmatch(value.upper()) is not None,
          f"{label} must be a 64-digit SHA-256")
    return value.upper()


def _read_wire_fields(line: Any, prefix: str,
                      expected_fields: set[str]) -> dict[str, str]:
    _need(isinstance(line, str), f"{prefix.strip()} wire line is missing")
    parts = line.strip().split()
    _need(parts and parts[0] == prefix.strip(),
          f"wire line does not start with {prefix.strip()}")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        _need(token.count("=") == 1, f"{prefix.strip()} has a malformed field")
        key, value = token.split("=", 1)
        _need(key != "" and value != "" and key not in fields,
              f"{prefix.strip()} has an empty or duplicate field")
        fields[key] = value
    _need(set(fields) == expected_fields,
          f"{prefix.strip()} fields differ from the exact wire schema")
    return fields


def _wire_uint(fields: dict[str, str], key: str) -> int:
    value = fields[key]
    _need(DECIMAL.fullmatch(value) is not None,
          f"{key} must be unsigned decimal on the wire")
    parsed = int(value, 10)
    _need(parsed <= 0xFFFFFFFF, f"{key} exceeds uint32")
    return parsed


def _wire_hex32(fields: dict[str, str], key: str) -> int:
    value = fields[key]
    _need(HEX8.fullmatch(value) is not None,
          f"{key} must be eight uppercase hexadecimal digits")
    return int(value, 16)


def _uint_field(obj: dict[str, Any], key: str, label: str) -> int:
    value = obj.get(key)
    _need(isinstance(value, int) and not isinstance(value, bool) and
          0 <= value <= 0xFFFFFFFF,
          f"{label}.{key} must be a uint32")
    return value


def _safe_application_info(info: Any, *, version: str, cpu_mhz: int,
                           serial_baud: int | None) -> bool:
    if not isinstance(info, dict):
        return False
    expected = {
        "firmware": "sdr8266-rawburst", "version": version,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": cpu_mhz,
        "channel": 0, "radio": "off", "map_safe": True,
        "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
    }
    # The historical 0.1.3 HELLO does not report its configured baud, so the
    # frozen plan supplies that setting for Board A. When INFO does report a
    # baud (as BANK32 and restored 0.1.5 do), require the expected value.
    if serial_baud is not None:
        expected["serial_baud"] = serial_baud
    return all(info.get(key) == value for key, value in expected.items())


def _safe_tx_status(status: Any, *, expected_version: str,
                    expected_image_sha256: str | None = None) -> bool:
    if not isinstance(status, dict):
        return False
    info = status.get("firmware")
    if not isinstance(info, dict):
        return False
    expected = {
        "result": "PASS", "action": "status", "device_alias": "Board B",
        "radio_off_verified": True, "shutdown_checks_passed": True,
        "tx_clock_readback_available": False,
    }
    if not all(status.get(key) == value for key, value in expected.items()):
        return False
    firmware_expected = {
        "firmware": "sdr8266-tx-fixed-2412", "version": expected_version,
        "protocol": 1, "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": 80, "channel": 0, "center_mhz": 0,
        "tx_pll_offset_units": 0, "ask": 63, "apwr_code": 32,
        "radio": "off", "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }
    if not all(info.get(key) == value for key, value in firmware_expected.items()):
        return False
    return expected_image_sha256 is None or info.get("image_sha256") == expected_image_sha256


def _safe_off_board_entry(entry: Any, alias: str, identities: dict[str, str]) -> bool:
    if not isinstance(entry, dict):
        return False
    if (entry.get("result") != "PASS" or entry.get("radio_off_verified") is not True or
            entry.get("usb_identity_sha256") != identities[alias]):
        return False
    if alias == "B":
        status = entry.get("status")
        return (_safe_tx_status(status, expected_version="0.1.18") and
                status.get("radio_off_verified") is True)
    expected_version, cpu, baud = ("0.1.3", 80, None) if alias == "A" else ("0.1.5", 160, 460800)
    info = entry.get("firmware")
    if not _safe_application_info(info, version=expected_version,
                                  cpu_mhz=cpu, serial_baud=baud):
        return False
    return info.get("rx_pll_center_restore_issued") is False


def _sequence(first_seq: int, row: int) -> int:
    seq = (first_seq + row) & 0xFFFFFFFF
    return seq or 1


def _row_marker(sequence: int, index: int) -> int:
    return ((0x5AA << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))) ^ index


def _prefill_crc32(first_seq: int) -> int:
    marker = (0x5AA << 20) | (0x00050000 ^ ((first_seq & 0xFFF) << 4))
    crc = 0
    for index in range(PREFILL_WORDS):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return crc & 0xFFFFFFFF


def _validate_artifact(root: Path, artifact: Any, label: str,
                       *, receipt_kind: str) -> tuple[Path, Path]:
    _need(isinstance(artifact, dict), f"plan artifact {label} is missing")
    image = _existing_repo_file(root, artifact.get("image_file", ""),
                                f"{label} image")
    receipt = _existing_repo_file(root, artifact.get("build_receipt_file", artifact.get("receipt_file", "")),
                                  f"{label} build receipt")
    image_sha = _verify_sha(artifact.get("image_sha256"), f"{label} image SHA-256")
    receipt_sha = _verify_sha(artifact.get("build_receipt_sha256", artifact.get("receipt_sha256")),
                              f"{label} build receipt SHA-256")
    _need(image.stat().st_size == artifact.get("image_bytes") and
          _sha256_file(image) == image_sha,
          f"{label} image differs from the frozen plan")
    _need(_sha256_file(receipt) == receipt_sha,
          f"{label} build receipt differs from the frozen plan")
    receipt_data = _read_json(receipt, f"{label} build receipt")
    _need(receipt_data.get("result") == "PASS" and
          receipt_data.get("image_header_and_checksum") == "PASS",
          f"{label} build receipt is not a passing image receipt")
    if receipt_kind == "bank":
        _need(receipt_data.get("schema") == "sdr8266-rawburst-longcode-bank-build/1" and
              receipt_data.get("artifact_file") == artifact.get("image_file") and
              receipt_data.get("artifact_bytes") == artifact.get("image_bytes") and
              receipt_data.get("artifact_sha256") == image_sha and
              receipt_data.get("physical_execution") == "NOT-RUN",
              "BANK32 target build receipt does not match the frozen target artifact")
        checksums = _existing_repo_file(root, artifact.get("checksums_file", ""),
                                        "BANK32 checksums")
        _need(_sha256_file(checksums) == artifact.get("checksums_sha256"),
              "BANK32 checksum file differs from the frozen plan")
        expected_line = f"{image_sha}  {image.name}"
        _need(expected_line in checksums.read_text(encoding="utf-8").splitlines(),
              "BANK32 checksum file does not bind the exact target image")
        map_path = _existing_repo_file(root, receipt_data.get("map_receipt_file", ""),
                                       "BANK32 map receipt")
        _need(_sha256_file(map_path) == receipt_data.get("map_receipt_sha256") and
              _sha256_file(map_path) == artifact.get("map_receipt_sha256"),
              "BANK32 map receipt differs from the build receipt or plan")
        map_data = _read_json(map_path, "BANK32 map receipt")
        _need(map_data.get("schema") == "sdr8266-rawburst-bank-runtime-map/1" and
              map_data.get("result") == "PASS",
              "BANK32 map receipt is not a passing target map")
    elif receipt_kind == "restore":
        _need(receipt_data.get("specimen") == "rx-rawburst-460800-0.1.5" and
              receipt_data.get("sha256") == image_sha and
              receipt_data.get("bytes") == artifact.get("image_bytes"),
              "Board C restore build receipt does not match the frozen exact image")
    elif receipt_kind == "source":
        _need(receipt_data.get("specimen") == "tx-fixed-2412-0.1.18" and
              receipt_data.get("sha256") == image_sha and
              receipt_data.get("bytes") == artifact.get("image_bytes"),
              "Board B source-off build receipt does not match the frozen image")
    else:
        raise VerificationError(f"unknown artifact receipt kind: {receipt_kind}")
    return image, receipt


def _verify_plan(plan_path: Path, root: Path) -> tuple[dict[str, Any], str, dict[str, Path]]:
    plan_raw = plan_path.read_bytes()
    plan = _read_json(plan_path, "frozen preregistration")
    plan_sha = _sha256_bytes(plan_raw)
    _need(plan.get("schema") == PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
          "plan is not the frozen NOT-RUN BANK32-0.1.2 smoke plan")
    _need(plan.get("mission") == "SDR8266-RX-001",
          "plan mission does not identify the ESP8266 receiver smoke")
    profile = plan.get("fixed_bank_profile")
    expected_profile = {
        "firmware_version": "BANK32-0.1.2", "cpu_mhz": 80,
        "serial_baud": 115200, "rows": ROWS, "samples_per_row": SAMPLES_PER_ROW,
        "metadata_bytes": METADATA_BYTES, "first_us": FIRST_US,
        "period_us": PERIOD_US, "max_row_lateness_us": MAX_LATENESS_US,
        "prefill": PREFILL_TOKEN, "ready_lease_ms": READY_LEASE_MS,
        "receiver_lease_ms": RX_LEASE_MS, "longcode_profile": True,
        "time_sync_metadata": True, "source_off": True,
    }
    _need(isinstance(profile, dict) and
          all(profile.get(key) == value for key, value in expected_profile.items()),
          "plan fixed BANK32 profile differs from the exact 100 ms source-off smoke")
    initial_profiles = plan.get("initial_profiles")
    expected_initial_profiles = {
        "A": {"version": "0.1.3", "cpu_mhz": 80, "serial_baud": 115200,
              "channel": 0, "radio": "off", "centered": True},
        "B": {"version": "0.1.18", "cpu_mhz": 80, "serial_baud": 115200,
              "channel": 0, "radio": "off", "gate_off": True},
        "C": {"version": "0.1.5", "cpu_mhz": 160, "serial_baud": 460800,
              "channel": 0, "radio": "off", "centered": True},
    }
    _need(isinstance(initial_profiles, dict) and
          all(initial_profiles.get(alias) == expected
              for alias, expected in expected_initial_profiles.items()),
          "plan initial Board A/B/C profiles differ from the frozen off baseline")
    scope = plan.get("scope")
    _need(isinstance(scope, dict) and
          scope.get("receiver_alias") == "C" and scope.get("source_alias") == "B" and
          scope.get("capture_count") == 1 and scope.get("custom_transmission") is False and
          scope.get("source_commands_during_capture") is False and
          scope.get("tx_arm_or_start_commands") is False and
          scope.get("esp32_s3_operation") is False and
          scope.get("pico_or_esp8285_operation") is False and
          scope.get("unassigned_ports_opened") is False and
          scope.get("ports_are_locators") is True,
          "plan does not preserve the frozen source-off ESP8266-only smoke scope")
    identities = plan.get("usb_identity_sha256_by_alias")
    _need(isinstance(identities, dict) and set(identities) == {"A", "B", "C"},
          "plan must bind exactly Boards A/B/C")
    identities = {alias: _verify_sha(identities[alias], f"Board {alias} USB fingerprint")
                  for alias in "ABC"}
    artifacts = plan.get("artifacts")
    _need(isinstance(artifacts, dict), "plan artifact map is missing")
    _validate_artifact(root, artifacts.get("bank_target"), "BANK32 target", receipt_kind="bank")
    restore_image, _ = _validate_artifact(root, artifacts.get("restore_C"),
                                          "Board C restore", receipt_kind="restore")
    _validate_artifact(root, artifacts.get("source_off_B"),
                       "Board B source-off", receipt_kind="source")

    outputs = plan.get("outputs")
    _need(isinstance(outputs, dict) and set(outputs) == set(OUTPUT_NAMES),
          "frozen plan output map differs from the exact smoke schema")
    paths: dict[str, Path] = {}
    for key, relative_name in OUTPUT_NAMES.items():
        expected = (plan_path.parent / relative_name).resolve()
        actual = _existing_repo_file(root, outputs[key], f"plan output {key}")
        _need(actual == expected and _relative(root, actual) == outputs[key].replace("\\", "/"),
              f"plan output {key} differs from the frozen run directory")
        paths[key] = actual
    _need(paths["installation_checkpoint"].is_file() and paths["run_receipt"].is_file() and
          paths["restoration_receipt"].is_file(),
          "installation, run, and restoration receipts are required")
    _need(paths["capture_metadata"].is_file() and paths["capture_payload"].is_file() and
          paths["capture_receipt"].is_file(),
          "saved bank metadata, payload, and capture receipt are required")
    return plan, plan_sha, paths


def _validate_receipt_link(receipt: dict[str, Any], *, schema: str,
                           plan_sha: str, plan_rel: str, label: str) -> None:
    _need(receipt.get("schema") == schema and receipt.get("result") == "PASS",
          f"{label} schema or result is not PASS")
    _need(receipt.get("preregistration_sha256") == plan_sha and
          receipt.get("preregistration_file", "").replace("\\", "/") == plan_rel,
          f"{label} is not bound to the exact frozen plan")


def _validate_installation(root: Path, plan: dict[str, Any], plan_sha: str,
                           plan_rel: str, installation: dict[str, Any],
                           run: dict[str, Any],
                           installation_path: Path) -> None:
    _validate_receipt_link(installation, schema=INSTALL_SCHEMA,
                           plan_sha=plan_sha, plan_rel=plan_rel,
                           label="installation checkpoint")
    artifacts = plan["artifacts"]
    identities = plan["usb_identity_sha256_by_alias"]
    _need(installation.get("phase") == "TARGET-PROFILE-PASS" and
          installation.get("target_flash_attempted") is True and
          installation.get("usb_identity_sha256_by_alias") == identities,
          "installation checkpoint does not record the target attempt and exact A/B/C identities")
    _need(run.get("installation_checkpoint_file", "").replace("\\", "/") ==
          _relative(root, installation_path),
          "run receipt does not link to the exact installation checkpoint")
    _need(installation.get("bank_image_sha256") == artifacts["bank_target"]["image_sha256"] and
          installation.get("restore_image_sha256") == artifacts["restore_C"]["image_sha256"],
          "installation checkpoint target/restore image identities differ from the plan")
    prior = installation.get("board_c_prior_image_readback")
    restore_sha = artifacts["restore_C"]["image_sha256"]
    restore_bytes = artifacts["restore_C"]["image_bytes"]
    _need(isinstance(prior, dict) and prior.get("readback_bytes") == restore_bytes and
          prior.get("readback_sha256") == restore_sha and
          prior.get("esptool", {}).get("returncode") == 0,
          "pre-flash Board C app readback did not match the exact restore image")
    target = installation.get("target_flash")
    _need(isinstance(target, dict) and
          target.get("image_file") == artifacts["bank_target"]["image_file"] and
          target.get("image_bytes") == artifacts["bank_target"]["image_bytes"] and
          target.get("image_sha256") == artifacts["bank_target"]["image_sha256"] and
          target.get("write_verify") == "PASS" and
          target.get("readback_sha256_check") == "PASS" and
          target.get("write_command", {}).get("returncode") == 0 and
          target.get("write_command", {}).get("argv", [None])[0:3] == [
              target.get("write_command", {}).get("argv", [None])[0], "-m", "esptool"],
          "BANK32 target flash/write verification failed")
    target_readback = target.get("readback", {})
    _need(target_readback.get("readback_bytes") == artifacts["bank_target"]["image_bytes"] and
          target_readback.get("readback_sha256") == artifacts["bank_target"]["image_sha256"] and
          target_readback.get("esptool", {}).get("returncode") == 0,
          "BANK32 target image readback does not match the frozen image")
    preflash = installation.get("preflash_profiles")
    _need(isinstance(preflash, dict) and set(preflash) == {"A", "B", "C"},
          "installation pre-flash profile receipt is incomplete")
    expected_profiles = {
        # 0.1.3 does not include its active baud in the HELLO payload. The
        # configured 115200 setting remains frozen in the plan's initial profile.
        "A": ("0.1.3", 80, None),
        "B": ("0.1.18", 80, 115200),
        "C": ("0.1.5", 160, 460800),
    }
    for alias in "ABC":
        item = preflash[alias]
        _need(isinstance(item, dict) and item.get("result") == "PASS" and
              item.get("radio_off_verified") is True and
              item.get("usb_identity_sha256") == identities[alias],
              f"Board {alias} pre-flash identity/off receipt failed")
        if alias == "B":
            _need(_safe_tx_status(item.get("source_status"), expected_version="0.1.18") and
                  item.get("source_command") == "status only; no ARM or START command",
                  "Board B pre-flash receipt is not a status-only TX 0.1.18 off check")
        else:
            version, cpu, baud = expected_profiles[alias]
            _need(_safe_application_info(item.get("firmware"), version=version,
                                         cpu_mhz=cpu, serial_baud=baud),
                  f"Board {alias} pre-flash firmware profile differs from its frozen original")

    run_target = run.get("target_image_readback")
    _need(isinstance(run_target, dict) and
          run_target.get("image_sha256") == artifacts["bank_target"]["image_sha256"] and
          run_target.get("image_bytes") == artifacts["bank_target"]["image_bytes"] and
          run_target.get("readback_sha256_check") == "PASS" and
          run_target.get("readback", {}).get("readback_sha256") == artifacts["bank_target"]["image_sha256"],
          "run target image readback does not bind the frozen BANK32 image")
    _need(run_target.get("readback", {}).get("readback_bytes") ==
          artifacts["bank_target"]["image_bytes"] and
          run_target.get("readback", {}).get("esptool", {}).get("returncode") == 0,
          "run target readback byte count or esptool result is invalid")


def _validate_source_off(plan: dict[str, Any], run: dict[str, Any]) -> None:
    source = run.get("source_state")
    _need(isinstance(source, dict) and
          source.get("schema") == "sdr8266-raw32-source-state/1" and
          source.get("result") == "PASS" and source.get("condition") == "source-off" and
          source.get("board_alias") == "B" and source.get("radio_off_verified") is True and
          source.get("shutdown_checks_passed") is True and
          source.get("usb_identity_sha256") == plan["usb_identity_sha256_by_alias"]["B"],
          "source receipt does not identify Board B as source-off")
    profile = source.get("firmware_profile")
    expected = plan["artifacts"]["source_off_B"]
    _need(isinstance(profile, dict) and
          profile.get("version") == "0.1.18" and
          profile.get("image_sha256") == expected["image_sha256"] and
          profile.get("profile") == "fixed2412-source-off-only" and
          source.get("installed_image_readback") == "NOT-READ; status identifies firmware/version only",
          "Board B source profile differs from its frozen status-only source-off profile")
    _need(source.get("arm_command_attempted") is False and
          source.get("start_command_attempted") is False and
          source.get("arm_command") is None and source.get("arm_ack") is None and
          source.get("start_command") is None and source.get("start_ack") is None and
          source.get("done_ack") is None and source.get("natural_completion") is False,
          "smoke source receipt contains an ARM/START attempt")
    host = source.get("host_timing")
    _need(isinstance(host, dict) and
          host.get("source_command_path") == "status-only; no ARM or START write was attempted" and
          all(host.get(key) is None for key in (
              "arm_command_write_start_monotonic_ns", "arm_command_write_complete_monotonic_ns",
              "arm_ack_received_monotonic_ns", "start_command_write_start_monotonic_ns",
              "start_command_write_complete_monotonic_ns", "start_ack_received_monotonic_ns")),
          "source host timing does not prove a status-only check")
    for label in ("status_before", "status_after"):
        _need(_safe_tx_status(source.get(label), expected_version="0.1.18"),
              f"Board B {label} status does not verify its exact safe-off profile")


def _validate_safe_off_set(value: Any, identities: dict[str, str], label: str) -> None:
    _need(isinstance(value, dict) and value.get("all_off") is True,
          f"{label} does not report all_off=true")
    for alias in "ABC":
        _need(_safe_off_board_entry(value.get(alias), alias, identities),
              f"{label} Board {alias} does not pass exact identity/radio-off checks")


def _validate_restoration(root: Path, plan: dict[str, Any], plan_sha: str, plan_rel: str,
                          restoration: dict[str, Any], run: dict[str, Any],
                          installation_path: Path) -> None:
    _validate_receipt_link(restoration, schema=RESTORE_SCHEMA,
                           plan_sha=plan_sha, plan_rel=plan_rel,
                           label="restoration receipt")
    artifacts = plan["artifacts"]
    identities = plan["usb_identity_sha256_by_alias"]
    expected_sha = artifacts["restore_C"]["image_sha256"]
    expected_bytes = artifacts["restore_C"]["image_bytes"]
    _need(restoration.get("installation_checkpoint_file", "").replace("\\", "/") ==
          _relative(root, installation_path) and
          restoration.get("installation_checkpoint_sha256") == _sha256_file(installation_path),
          "restoration receipt does not bind the exact installation checkpoint")
    _need(restoration.get("phase") == "COMPLETE" and
          restoration.get("target_flash_attempted") is True and
          restoration.get("usb_identity_sha256_by_alias") == identities and
          restoration.get("restore_image_sha256") == expected_sha and
          restoration.get("restored_profile_verified") is True and
          restoration.get("all_devices_radio_off_verified") is True,
          "restoration receipt does not pass the exact Board C restore and all-off gates")
    flash = restoration.get("restore_flash")
    _need(isinstance(flash, dict) and
          flash.get("image_file") == artifacts["restore_C"]["image_file"] and
          flash.get("image_sha256") == expected_sha and
          flash.get("image_bytes") == expected_bytes and
          flash.get("write_verify") == "PASS" and
          flash.get("readback_sha256_check") == "PASS" and
          flash.get("write_command", {}).get("returncode") == 0 and
          flash.get("readback", {}).get("readback_bytes") == expected_bytes and
          flash.get("readback", {}).get("readback_sha256") == expected_sha and
          flash.get("readback", {}).get("esptool", {}).get("returncode") == 0,
          "exact Board C restore flash/readback gate failed")
    status = restoration.get("restored_status")
    _need(isinstance(status, dict) and status.get("result") == "PASS" and
          status.get("radio_off_verified") is True and
          _safe_application_info(status.get("firmware"), version="0.1.5",
                                 cpu_mhz=160, serial_baud=460800) and
          status["firmware"].get("rx_pll_center_restore_issued") is False,
          "restored Board C status does not confirm the original centered/off 0.1.5 profile")
    safe_set = restoration.get("all_board_safe_off")
    _validate_safe_off_set(safe_set, identities, "restoration all-board safe-off")
    _need(restoration.get("all_devices_radio_off_verified") is True,
          "restoration aggregate radio-off gate failed")
    run_safe = run.get("final_all_board_safe_off")
    _validate_safe_off_set(run_safe, identities, "run final all-board safe-off")
    _need(run_safe == safe_set and run.get("restoration") == restoration,
          "run receipt does not embed the exact independent restoration/off receipt")


def _validate_bank(root: Path, plan: dict[str, Any], bank: dict[str, Any],
                   payload_path: Path, metadata_path: Path,
                   receipt_path: Path) -> dict[str, Any]:
    _need(bank.get("schema") == BANK_SCHEMA and bank.get("result") == "PASS" and
          bank.get("go_attempted") is True and bank.get("radio_off_verified") is True,
          "BANK32 capture receipt is not a completed receiver-off PASS")
    _need("CPU" in str(bank.get("device_timing_scope", "")) and
          "CPU-local" in str(bank.get("schedule_timing", {}).get("scope", "")) and
          "no RF/sample clock" in str(bank.get("schedule_timing", {}).get("scope", "")),
          "bank timing scope does not limit the claim to CPU-local scheduling")
    _need(bank.get("init") ==
          "INIT ok channel=1 lease_ms=8000 gain=RF0/VGA0 rx_pll_offset_units=0 pll_offset_readback=false",
          "bank INIT wire receipt differs from the frozen centered channel-1 profile")
    info_expected = {
        "firmware": "sdr8266-rawburst", "version": "BANK32-0.1.2",
        "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
        "serial_baud": 115200, "serial_format": "8N1", "channel": 0,
        "radio": "off", "map_safe": True, "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
        "raw32_bank_capable": True, "raw32_bank_rows": ROWS,
        "raw32_bank_samples_per_row": SAMPLES_PER_ROW,
        "raw32_bank_first_us": FIRST_US, "raw32_bank_period_us": PERIOD_US,
        "raw32_bank_metadata_bytes": METADATA_BYTES,
        "raw32_bank_time_sync": True, "raw32_bank_longcode_profile": True,
    }
    for key, expected in info_expected.items():
        _need(bank.get("initial_info", {}).get(key) == expected and
              bank.get("final_info", {}).get(key) == expected,
              f"BANK32 receiver INFO {key} differs from the exact smoke profile")

    outputs = plan["outputs"]
    files = bank.get("files")
    _need(isinstance(files, dict) and set(files) == {"metadata", "payload", "receipt"},
          "bank receipt does not list exactly its three capture artifacts")
    for key, path in (("metadata", metadata_path), ("payload", payload_path), ("receipt", receipt_path)):
        recorded = _existing_repo_file(root, files[key], f"capture {key}")
        _need(recorded == path, f"bank receipt {key} path differs from the frozen plan")
    _need(bank.get("receipt_file") and
          _existing_repo_file(root, bank["receipt_file"], "bank receipt file path") == receipt_path,
          "bank receipt self-path differs from the frozen plan")

    payload = payload_path.read_bytes()
    metadata = metadata_path.read_bytes()
    _need(len(payload) == PAYLOAD_BYTES and len(metadata) == METADATA_BYTES,
          "BANK32 payload or synchronized metadata length is not exact")
    payload_sha = _sha256_bytes(payload)
    metadata_sha = _sha256_bytes(metadata)
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    metadata_crc = zlib.crc32(metadata) & 0xFFFFFFFF
    _need(bank.get("payload_sha256") == payload_sha and
          bank.get("metadata_sha256") == metadata_sha and
          bank.get("payload_crc32_host") == f"{payload_crc:08X}" and
          bank.get("metadata_crc32_host") == f"{metadata_crc:08X}",
          "capture host SHA-256 or CRC-32 differs from the actual payload/metadata bytes")

    ready_fields = _read_wire_fields(bank.get("ready_wire_line"), "BANKREADY", {
        "nonce", "first_seq", "rows", "samples", "prefill", "prefill_words",
        "prefill_mismatches", "prefill_crc32", "lease_ms",
    })
    _need(NONCE.fullmatch(ready_fields["nonce"]) is not None,
          "BANKREADY nonce is not uppercase uint32 hexadecimal")
    ready = {key: _wire_uint(ready_fields, key) for key in (
        "first_seq", "rows", "samples", "prefill_words", "prefill_mismatches", "lease_ms")}
    ready.update({"nonce": ready_fields["nonce"], "prefill": ready_fields["prefill"],
                  "prefill_crc32": _wire_hex32(ready_fields, "prefill_crc32")})
    _need(ready["first_seq"] > 0 and ready["rows"] == ROWS and
          ready["samples"] == SAMPLES_PER_ROW and ready["prefill"] == PREFILL_TOKEN and
          ready["prefill_words"] == PREFILL_WORDS and ready["prefill_mismatches"] == 0 and
          ready["lease_ms"] == READY_LEASE_MS,
          "BANKREADY does not match the frozen 32x64/5AA/1500ms profile")
    expected_prefill_crc = _prefill_crc32(ready["first_seq"])
    _need(ready["prefill_crc32"] == expected_prefill_crc,
          "BANKREADY prefill CRC does not match the independently generated 2048-word marker")
    _need(bank.get("ready") == {**ready, "prefill_crc32": f"{expected_prefill_crc:08X}"},
          "decoded BANKREADY receipt differs from the exact saved wire line")

    start_fields = _read_wire_fields(bank.get("start_wire_line"), "BANKSTART", {
        "nonce", "first_seq", "rows", "samples", "first_us", "period_us",
    })
    start_values = {key: _wire_uint(start_fields, key) for key in (
        "first_seq", "rows", "samples", "first_us", "period_us")}
    _need(start_fields["nonce"] == ready["nonce"] and
          start_values == {"first_seq": ready["first_seq"], "rows": ROWS,
                           "samples": SAMPLES_PER_ROW, "first_us": FIRST_US,
                           "period_us": PERIOD_US} and
          bank.get("nonce") == ready["nonce"],
          "BANKSTART does not match the prepared nonce and frozen 100 ms schedule")
    _need(bank.get("start") == {**start_values, "nonce": ready["nonce"]},
          "decoded BANKSTART receipt differs from its wire line")

    data_fields = _read_wire_fields(bank.get("data_wire_line"), "BANKDATA", {
        "rows", "samples", "metadata_bytes", "payload_bytes", "metadata_crc32",
        "payload_crc32", "first_seq", "prefill",
    })
    data = {key: _wire_uint(data_fields, key) for key in (
        "rows", "samples", "metadata_bytes", "payload_bytes", "first_seq")}
    data.update({"metadata_crc32": _wire_hex32(data_fields, "metadata_crc32"),
                 "payload_crc32": _wire_hex32(data_fields, "payload_crc32"),
                 "prefill": data_fields["prefill"]})
    _need(data == {"rows": ROWS, "samples": SAMPLES_PER_ROW,
                   "metadata_bytes": METADATA_BYTES, "payload_bytes": PAYLOAD_BYTES,
                   "metadata_crc32": metadata_crc, "payload_crc32": payload_crc,
                   "first_seq": ready["first_seq"], "prefill": PREFILL_TOKEN},
          "BANKDATA line lengths/CRCs differ from the actual payload or metadata")
    _need(bank.get("data") == {**data, "metadata_crc32": f"{metadata_crc:08X}",
                                "payload_crc32": f"{payload_crc:08X}"},
          "decoded BANKDATA receipt differs from the wire line")

    rows: list[dict[str, int]] = []
    max_row_lateness = 0
    previous_start: int | None = None
    marker_change_counts: list[int] = []
    for row in range(ROWS):
        start_us, capture_end_us, elapsed_cycles, status_word, changed = \
            METADATA_ROW.unpack_from(metadata, row * METADATA_ROW.size)
        expected_start_us = FIRST_US + row * PERIOD_US
        lateness = start_us - expected_start_us
        _need(start_us <= 0xFFFFFFFF and capture_end_us <= 0xFFFFFFFF and
              elapsed_cycles > 0 and elapsed_cycles <= MAX_ROW_CAPTURE_CYCLES,
              f"row {row} CPU-local timestamp/capture-cycle value is outside bounds")
        _need(lateness >= 0 and lateness <= MAX_LATENESS_US,
              f"row {row} starts outside the frozen 1000 us CPU-local deadline")
        _need(start_us <= capture_end_us and capture_end_us - start_us <= MAX_LATENESS_US and
              capture_end_us < expected_start_us + PERIOD_US,
              f"row {row} CPU-local capture-end time is invalid or overlaps the next slot")
        _need(status_word == ROW_STATUS_OK and changed == SAMPLES_PER_ROW,
              f"row {row} status/count or changed-word count is not exact")
        _need(previous_start is None or start_us > previous_start,
              "BANK32 row start timestamps are not strictly increasing")
        previous_start = start_us
        max_row_lateness = max(max_row_lateness, lateness)
        rows.append({"row": row, "start_us": start_us,
                     "expected_start_us": expected_start_us,
                     "lateness_us": lateness, "capture_end_us": capture_end_us,
                     "elapsed_cycles": elapsed_cycles, "status_word": status_word,
                     "changed": changed})
        sequence = _sequence(ready["first_seq"], row)
        row_base = row * SAMPLES_PER_ROW * 4
        marker_changes = 0
        for index in range(SAMPLES_PER_ROW):
            (word,) = struct.unpack_from("<I", payload, row_base + index * 4)
            marker_changes += word != _row_marker(sequence, index)
        marker_change_counts.append(marker_changes)
        _need(marker_changes == SAMPLES_PER_ROW,
              f"payload row {row} retains one or more prefill marker words")

    _need(bank.get("rows") == rows,
          "decoded row sidecar differs from independent 640-byte metadata parsing")
    max_start_lateness = max(row["lateness_us"] for row in rows)
    schedule = bank.get("schedule_timing")
    _need(isinstance(schedule, dict) and
          schedule.get("firmware_wait_release_max_lateness_us") ==
          _uint_field(bank.get("end", {}), "max_lateness_us", "BANKEND receipt") and
          schedule.get("row_metadata_start_max_lateness_us") == max_start_lateness and
          schedule.get("firmware_wait_release_max_lateness_us") <= MAX_LATENESS_US and
          schedule.get("row_metadata_start_max_lateness_us") <= MAX_LATENESS_US,
          "CPU-local schedule timing summary differs from independently decoded rows")

    end_fields = _read_wire_fields(bank.get("end_wire_line"), "BANKEND", {
        "rows", "changed", "outside", "guard", "radio_off", "prefill_words",
        "prefill_mismatches", "prefill_crc32", "acquisition_us", "max_lateness_us",
        "missed_deadlines", "lease_ok", "epoch_us",
    })
    end = {key: _wire_uint(end_fields, key) for key in (
        "rows", "changed", "outside", "guard", "radio_off", "prefill_words",
        "prefill_mismatches", "acquisition_us", "max_lateness_us",
        "missed_deadlines", "lease_ok")}
    end.update({"prefill_crc32": _wire_hex32(end_fields, "prefill_crc32"),
                "epoch_us": _wire_hex32(end_fields, "epoch_us")})
    _need(end["rows"] == ROWS and end["changed"] == PREFILL_WORDS and
          end["outside"] == 0 and end["guard"] == 0 and end["radio_off"] == 1 and
          end["prefill_words"] == PREFILL_WORDS and end["prefill_mismatches"] == 0 and
          end["prefill_crc32"] == expected_prefill_crc and
          end["max_lateness_us"] <= MAX_LATENESS_US and
          end["missed_deadlines"] == 0 and end["lease_ok"] == 1,
          "BANKEND integrity, firmware-reported guard, prefill, timing, lease or radio-off gate failed")
    _need(end["acquisition_us"] >= rows[-1]["capture_end_us"] and
          end["acquisition_us"] < FIRST_US + ROWS * PERIOD_US,
          "BANKEND acquisition duration does not enclose the final row within the 32-slot schedule")
    expected_end = dict(end)
    expected_end["metadata_start_lateness_us_max"] = max_start_lateness
    _need(bank.get("end") == expected_end,
          "decoded BANKEND receipt differs from the exact wire fields")
    _need(bank.get("end").get("epoch_us") == end["epoch_us"] and
          bank.get("end").get("prefill_crc32") == end["prefill_crc32"],
          "BANKEND decoded epoch or prefill CRC differs from its wire line")

    integrity = bank.get("integrity")
    _need(isinstance(integrity, dict) and set(integrity) == {
        "changed_count", "firmware_end_gates", "metadata_crc32", "payload_crc32",
        "prefill_marker", "row_count", "row_status", "schedule_lateness"} and
        all(value == "PASS" for value in integrity.values()),
        "primary capture integrity gates do not all report PASS")
    _need(bank.get("radio_mode") ==
          "finite-bank-rx-open during acquisition; full radioOff required at completion" and
          bank.get("radio_off_verified") is True,
          "receiver radio-off completion state is not verified")

    return {
        "rows_verified": ROWS,
        "samples_per_row": SAMPLES_PER_ROW,
        "payload_bytes": len(payload),
        "metadata_bytes": len(metadata),
        "payload_sha256": payload_sha,
        "metadata_sha256": metadata_sha,
        "payload_crc32": f"{payload_crc:08X}",
        "metadata_crc32": f"{metadata_crc:08X}",
        "max_cpu_local_start_lateness_us": max_start_lateness,
        "max_firmware_wait_release_lateness_us": end["max_lateness_us"],
        "max_row_capture_cycles": max(row["elapsed_cycles"] for row in rows),
        "all_rows_exact_status_and_64_changed_words": True,
        "all_payload_rows_differ_from_sequence_prefill": True,
        "prefill_crc32": f"{expected_prefill_crc:08X}",
        "firmware_reported_outside_words": end["outside"],
        "firmware_reported_guard_damage_words": end["guard"],
        "receiver_radio_off_verified": True,
        "sample_clock_or_rf_calibration": "NOT-CLAIMED",
    }


def verify_smoke(plan_path: str | Path, *, repo_root: str | Path | None = None) -> dict[str, Any]:
    """Return a PASS receipt only if every independent smoke/restoration gate passes."""
    plan_path = Path(plan_path).resolve()
    root = Path(repo_root).resolve() if repo_root is not None else TOOL_REPO_ROOT
    _need(plan_path.is_file(), "frozen preregistration file does not exist")
    try:
        plan_path.relative_to(root)
    except ValueError as exc:
        raise VerificationError("preregistration is outside the repository root") from exc
    plan, plan_sha, paths = _verify_plan(plan_path, root)
    plan_rel = _relative(root, plan_path)
    installation = _read_json(paths["installation_checkpoint"], "installation checkpoint")
    run = _read_json(paths["run_receipt"], "smoke run receipt")
    restoration = _read_json(paths["restoration_receipt"], "restoration receipt")
    bank = _read_json(paths["capture_receipt"], "BANK32 capture receipt")
    _validate_receipt_link(run, schema=RUN_SCHEMA, plan_sha=plan_sha,
                           plan_rel=plan_rel, label="smoke run receipt")
    _need(run.get("result") == "PASS" and run.get("phase") == "COMPLETE" and
          run.get("failure") is None and run.get("target_flash_attempted") is True,
          "smoke run is not a completed PASS after a target image attempt")
    _need(_existing_repo_file(root, run.get("capture_file", ""),
                              "run capture payload path") == paths["capture_payload"] and
          run.get("capture_result") == bank,
          "run receipt does not embed the exact saved payload and BANK32 capture receipt")
    _validate_installation(root, plan, plan_sha, plan_rel, installation, run,
                           paths["installation_checkpoint"])
    _validate_source_off(plan, run)
    bank_summary = _validate_bank(root, plan, bank,
                                  paths["capture_payload"], paths["capture_metadata"],
                                  paths["capture_receipt"])
    _validate_restoration(root, plan, plan_sha, plan_rel, restoration, run,
                          paths["installation_checkpoint"])

    input_paths = {
        "preregistration": plan_path,
        "installation": paths["installation_checkpoint"],
        "run": paths["run_receipt"],
        "restoration": paths["restoration_receipt"],
        "capture_receipt": paths["capture_receipt"],
        "capture_metadata": paths["capture_metadata"],
        "capture_payload": paths["capture_payload"],
    }
    input_hashes = {key: _sha256_file(path) for key, path in input_paths.items()}
    source_hash = _sha256_file(TOOL_PATH)
    return {
        "schema": VERIFICATION_SCHEMA,
        "result": "PASS",
        "verification_class": "INDEPENDENT-STDLIB-SOURCE-OFF-ACQUISITION-AND-RESTORATION",
        "verification_method": (
            "Direct standard-library parsing of plan/receipts, exact saved wire lines, "
            "binary 20-byte row records, payload bytes, SHA-256, CRC-32, marker, "
            "status, timing, restore readback, and final off states. No acquisition "
            "runner or primary bank parser imported."
        ),
        "plan": {"file": plan_rel, "sha256": plan_sha},
        "verifier_source": {
            "file": _relative(TOOL_REPO_ROOT, TOOL_PATH),
            "sha256": source_hash,
            "hash_scope": "exact source file bytes at verification time",
        },
        "input_sha256": input_hashes,
        "gates": {
            "frozen_plan_and_artifact_identity": "PASS",
            "installation_and_target_image_readback": "PASS",
            "source_off_no_arm_or_start": "PASS",
            "bank_wire_line_schema_and_consistency": "PASS",
            "payload_sha_crc_marker_and_counts": "PASS",
            "binary_metadata_crc_rows_and_cpu_local_timing": "PASS",
            "firmware_reported_outside_guard_lease_and_radio_off": "PASS",
            "exact_board_c_restore_and_readback": "PASS",
            "final_board_a_b_c_radio_off": "PASS",
        },
        "capture": bank_summary,
        "restoration": {
            "exact_board_c_image_sha256": plan["artifacts"]["restore_C"]["image_sha256"],
            "exact_board_c_image_bytes": plan["artifacts"]["restore_C"]["image_bytes"],
            "write_verify": "PASS",
            "application_readback": "PASS",
            "restored_profile": "rawburst 0.1.5 / 160 MHz / 460800 baud / centered / radio off",
            "all_boards_radio_off": "PASS",
        },
        "interpretation": (
            "One finite source-off BANK32-0.1.2 acquisition and exact Board C "
            "restoration passed independent host verification. Timestamps describe "
            "ESP8266 CPU-local scheduling only; this result does not establish RF "
            "sample rate, sample meaning, source association, or RF calibration."
        ),
        "device_identifiers_included": False,
    }


def write_receipt(output_path: str | Path, receipt: dict[str, Any], *,
                  repo_root: str | Path | None = None) -> Path:
    """Exclusively create a receipt at a caller-selected path inside the repo."""
    root = Path(repo_root).resolve() if repo_root is not None else TOOL_REPO_ROOT
    target = _safe_repo_path(root, output_path, "verification output")
    _need(not target.exists(), f"refusing to overwrite independent receipt: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n"
    try:
        with target.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(data)
    except FileExistsError as exc:
        raise VerificationError(f"refusing to overwrite independent receipt: {target}") from exc
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True,
                        help="frozen BANK32-0.1.2 source-off smoke preregistration")
    parser.add_argument("--output", type=Path, required=True,
                        help="new independent-verification JSON path; existing files are refused")
    parser.add_argument("--repo-root", type=Path, default=TOOL_REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        receipt = verify_smoke(args.plan, repo_root=args.repo_root)
        target = write_receipt(args.output, receipt, repo_root=args.repo_root)
    except (OSError, VerificationError, ValueError, KeyError, TypeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"result": receipt["result"], "output": _relative(args.repo_root.resolve(), target),
                      "plan_sha256": receipt["plan"]["sha256"],
                      "verifier_source_sha256": receipt["verifier_source"]["sha256"]},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
