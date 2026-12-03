"""Independent integrity and descriptive analysis for rawburst 0.1.8 captures."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import struct
import zlib
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PREFILLS = {"0x5AA": 0x5AA, "0xA55": 0xA55}
SOURCE_MODES = {"source-off", "bounded-active"}
EXPECTED_RECEIVERS = {"A", "C"}
EXPECTED_BLOCKS = {1, 2, 3, 4}
SAMPLE_COUNT = 2048
TARGET_SOURCE_FILE = "specimens/rawburst018/src/main.cpp"
TARGET_PLATFORMIO_FILE = "specimens/rawburst018/platformio.ini"
REQUIRED_IMPLEMENTATION_FILES = frozenset({
    ".github/workflows/rawburst018-prefill.yml",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst018.py",
    "python/sdr8266/rawburst018_analysis.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "specimens/rawburst018/README.md",
    "specimens/rawburst018/platformio.ini",
    "specimens/rawburst018/src/main.cpp",
    "tests/test_rawburst018.py",
    "tests/test_rawburst018_analysis.py",
    "tests/test_rawburst018_restoration.py",
    "tests/test_rawburst018_workflows.py",
    "tools/analyze_rawburst018_prefill_screen.py",
    "tools/build_rawburst018_receipt.py",
    "tools/install_raw32_matched_receivers.py",
    "tools/install_rawburst018_prefill_receivers.py",
    "tools/preregister_rawburst018_prefill_screen.py",
    "tools/qualify_rawburst_map.py",
    "tools/restore_rawburst018_prefill_receivers.py",
    "tools/run_rawburst018_prefill_screen.py",
    "tools/verify_rawburst018_prefill_restoration.py",
})
REQUIRED_BUILD_FLAGS = (
    "-D SDR_RAWBURST_ENABLE_RAW32=1",
    "-D SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR=1",
)


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_hash(path: Path) -> str:
    """Hash text source with canonical LF endings across Windows and Unix."""
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _inside(base: Path, relative: str, label: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute():
        raise ValueError(f"{label} must be a relative path")
    resolved_base = base.resolve()
    resolved = (resolved_base / candidate).resolve()
    if not resolved.is_relative_to(resolved_base):
        raise ValueError(f"{label} escapes its allowed directory")
    return resolved


def _repo_file(relative: str, label: str) -> Path:
    path = _inside(ROOT, relative, label)
    if not path.is_file():
        raise FileNotFoundError(f"{label} is missing: {relative}")
    return path


def _expected_prefill_crc32(prefill: str, sequence: int) -> int:
    """Rebuild the whole 2048-word sentinel independently of the capture adapter."""
    if prefill not in PREFILLS or not isinstance(sequence, int) or sequence <= 0:
        raise ValueError("invalid selector or capture sequence for prefill CRC")
    marker = ((PREFILLS[prefill] & 0xFFF) << 20) | (
        0x00050000 ^ ((sequence & 0xFFF) << 4))
    crc = 0
    for index in range(SAMPLE_COUNT):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return crc & 0xFFFFFFFF


def _validate_target_build_source(build: dict[str, Any], implementation: dict[str, Any],
                                  label: str) -> None:
    flags = build.get("build_flags")
    if (build.get("source_file") != TARGET_SOURCE_FILE or
            build.get("platformio_file") != TARGET_PLATFORMIO_FILE or
            build.get("source_sha256") != implementation.get(TARGET_SOURCE_FILE) or
            build.get("platformio_sha256") != implementation.get(TARGET_PLATFORMIO_FILE) or
            not isinstance(flags, list) or not set(REQUIRED_BUILD_FLAGS).issubset(flags)):
        raise ValueError(f"{label} build receipt is not bound to the preregistered RAW32 source and flags")


def _check_repository_references(plan: dict[str, Any]) -> None:
    implementation = plan.get("implementation_file_sha256", {})
    if (not isinstance(implementation, dict) or
            set(implementation) != REQUIRED_IMPLEMENTATION_FILES):
        raise ValueError("preregistration does not bind the complete required implementation hash set")
    for relative, expected in implementation.items():
        source = _repo_file(relative, "implementation source")
        if _source_hash(source) != expected:
            raise ValueError(f"preregistered implementation source changed: {relative}")

    preflights = plan.get("preflight_receipts")
    if not isinstance(preflights, dict) or set(preflights) != set("ABC"):
        raise ValueError("preregistration must bind the A/B/C status-only preflight receipts")
    aliases = {"A": plan.get("receivers", {}).get("A", {}),
               "B": plan.get("source_profile", {}),
               "C": plan.get("receivers", {}).get("C", {})}
    for alias, item in preflights.items():
        path = _repo_file(item.get("file", ""), f"Board {alias} preflight receipt")
        if _hash(path) != item.get("sha256"):
            raise ValueError(f"preflight receipt hash mismatch: {item.get('file')}")
        status = _read_json(path)
        if (status.get("result") != "PASS" or
                status.get("device_alias") != f"Board {alias}" or
                status.get("port") != aliases[alias].get("port_at_preflight") or
                status.get("usb_identity_sha256") != aliases[alias].get("usb_identity_sha256") or
                status.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} preflight receipt does not bind its frozen safe-off identity")

    collection_ref = plan.get("preflight_collection_receipt")
    if not isinstance(collection_ref, dict):
        raise ValueError("preregistration is missing its whole-enumeration preflight receipt")
    collection_path = _repo_file(collection_ref.get("file", ""), "whole-enumeration preflight receipt")
    if _hash(collection_path) != collection_ref.get("sha256"):
        raise ValueError("whole-enumeration preflight receipt hash mismatch")
    collection = _read_json(collection_path)
    port_map = {alias: aliases[alias].get("port_at_preflight") for alias in "ABC"}
    identity_map = {alias: aliases[alias].get("usb_identity_sha256") for alias in "ABC"}
    if (collection.get("result") != "PASS" or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("selected_ports") != port_map or
            collection.get("usb_identity_sha256_by_alias") != identity_map):
        raise ValueError("whole-enumeration preflight does not bind the frozen A/B/C identities")

    map_ref = plan.get("raw32_map_receipt", {})
    path = _repo_file(map_ref.get("file", ""), "linked map receipt")
    map_receipt = _read_json(path)
    if _hash(path) != map_ref.get("sha256") or map_receipt.get("result") != "PASS":
        raise ValueError("preregistered linked map receipt failed hash/result validation")

    artifacts = plan.get("artifacts")
    required_artifacts = {"rawburst018_target", "restore_A", "restore_C"}
    if not isinstance(artifacts, dict) or not required_artifacts.issubset(artifacts):
        raise ValueError("preregistration must bind the target and both exact receiver restore artifacts")
    for label in sorted(required_artifacts):
        item = artifacts[label]
        if not isinstance(item, dict):
            raise ValueError(f"preregistered artifact {label} is malformed")
        image_name = item.get("image_file")
        image_hash = item.get("image_sha256")
        receipt_name = item.get("receipt_file")
        receipt_hash = item.get("receipt_sha256")
        if image_name is None and receipt_name is None:
            # Non-firmware metadata entries may coexist with the firmware map.
            continue
        image = _repo_file(image_name or "", f"{label} firmware image")
        receipt = _repo_file(receipt_name or "", f"{label} build receipt")
        build = _read_json(receipt)
        if (_hash(image) != image_hash or _hash(receipt) != receipt_hash or
                build.get("result") != "PASS" or build.get("sha256") != image_hash or
                build.get("bytes") != image.stat().st_size or
                item.get("image_bytes") != image.stat().st_size):
            raise ValueError(f"preregistered firmware artifact failed hash/result validation: {label}")
        if label == "rawburst018_target":
            _validate_target_build_source(build, implementation, label)
            settings = build.get("settings", {})
            if (build.get("specimen") != "rx-rawburst-raw32-prefill-0.1.8" or
                    build.get("linked_map_receipt_sha256") != map_ref.get("sha256") or
                    build.get("elf_sha256") != map_receipt.get("elf_sha256") or
                    settings.get("cpu_hz") != "80000000L" or
                    settings.get("runtime_serial_baud") != "115200" or
                    settings.get("max_samples") != 2048 or
                    settings.get("raw32_encoding") != "raw32-le-u32" or
                    settings.get("prefill_readback_words") != 2048):
                raise ValueError("rawburst 0.1.8 target build receipt or linked map profile changed")


def _validate_schedule(plan: dict[str, Any], run_order: dict[str, Any]) -> list[dict[str, Any]]:
    if plan.get("schema") != "sdr8266-rawburst018-prefill-preregistration/1":
        raise ValueError("unsupported rawburst 0.1.8 preregistration schema")
    if plan.get("result") != "NOT-RUN":
        raise ValueError("analysis requires the immutable NOT-RUN preregistration")
    if (run_order.get("schema") != "sdr8266-rawburst018-prefill-run-order/1" or
            run_order.get("result") != "PASS"):
        raise ValueError("run-order integrity gate did not pass")
    if run_order.get("preregistration_sha256") is None:
        raise ValueError("run-order is not bound to the preregistration hash")

    schedule = plan.get("schedule")
    captures = run_order.get("captures")
    if not isinstance(schedule, list) or len(schedule) != 32:
        raise ValueError("preregistration must contain the complete 32-capture schedule")
    if not isinstance(captures, list) or len(captures) != 32:
        raise ValueError("run-order must contain the complete 32-capture schedule")
    if run_order.get("completed_sequence_count") != 32:
        raise ValueError("run-order does not confirm all 32 scheduled captures")
    if run_order.get("all_devices_radio_off_verified") is not True:
        raise ValueError("final A/B/C radio-off verification did not pass")

    alias_map = {
        "A": plan.get("receivers", {}).get("A", {}),
        "C": plan.get("receivers", {}).get("C", {}),
        "B": plan.get("source_profile", {}),
    }
    identities = {alias: item.get("usb_identity_sha256") for alias, item in alias_map.items()}
    ports = {alias: item.get("port_at_preflight") for alias, item in alias_map.items()}
    if (any(not isinstance(value, str) or len(value) != 64 for value in identities.values()) or
            len(set(identities.values())) != 3 or
            any(not isinstance(value, str) or not value for value in ports.values()) or
            len({str(value).casefold() for value in ports.values()}) != 3):
        raise ValueError("preregistration must bind three distinct ESP8266 aliases and USB identities")
    if run_order.get("usb_identity_sha256_by_alias") != identities:
        raise ValueError("run-order identity map differs from preregistration")

    base_fields = ("sequence", "block", "receiver_alias", "prefill", "source_mode",
                   "pair_id", "pair_order")
    if len({entry.get("sequence") for entry in schedule}) != 32:
        raise ValueError("preregistered sequence indices are not unique")
    for index, (registered, observed) in enumerate(zip(schedule, captures), start=1):
        if registered.get("sequence") != index or observed.get("sequence") != index:
            raise ValueError("schedule sequence indices must be contiguous and 1-based")
        if any(registered.get(key) != observed.get(key) for key in base_fields):
            raise ValueError(f"run-order entry {index} differs from the frozen schedule")
        alias = registered.get("receiver_alias")
        prefill = registered.get("prefill")
        source_mode = registered.get("source_mode")
        if (registered.get("block") not in EXPECTED_BLOCKS or alias not in EXPECTED_RECEIVERS or
                prefill not in PREFILLS or source_mode not in SOURCE_MODES or
                observed.get("result") != "PASS"):
            raise ValueError(f"schedule entry {index} has an unsupported condition or failed capture")
        if (observed.get("receiver_port_at_preflight") != ports[alias] or
                observed.get("receiver_usb_identity_sha256") != identities[alias] or
                observed.get("source_alias") != "B" or
                observed.get("source_port_at_preflight") != ports["B"] or
                observed.get("source_usb_identity_sha256") != identities["B"]):
            raise ValueError(f"run-order entry {index} does not preserve Board A/C/B identity mapping")
        if observed.get("pair_order") not in {"off-first", "on-first"}:
            raise ValueError(f"run-order entry {index} has invalid pair_order")

    expected_cell_set = {
        (block, alias, prefill, source)
        for block in EXPECTED_BLOCKS
        for alias in EXPECTED_RECEIVERS
        for prefill in PREFILLS
        for source in SOURCE_MODES
    }
    observed_cells = {
        (entry["block"], entry["receiver_alias"], entry["prefill"], entry["source_mode"])
        for entry in captures
    }
    if observed_cells != expected_cell_set:
        raise ValueError("schedule does not cover each receiver × pattern × source cell in every block")

    by_pair: dict[str, list[dict[str, Any]]] = {}
    for entry in captures:
        pair_id = entry.get("pair_id")
        if not isinstance(pair_id, str) or not pair_id:
            raise ValueError("each source-on/off pair must have an explicit pair_id")
        by_pair.setdefault(pair_id, []).append(entry)
    if len(by_pair) != 16:
        raise ValueError("the 32 captures must form exactly 16 matched source-on/off pairs")
    expected_pair_members = {"source-off", "bounded-active"}
    for pair_id, members in by_pair.items():
        if len(members) != 2 or {item["source_mode"] for item in members} != expected_pair_members:
            raise ValueError(f"pair {pair_id} is missing exactly one source-off/on capture")
        off = next(item for item in members if item["source_mode"] == "source-off")
        active = next(item for item in members if item["source_mode"] == "bounded-active")
        order = "off-first" if off["sequence"] < active["sequence"] else "on-first"
        if any(item["pair_order"] != order for item in members):
            raise ValueError(f"pair {pair_id} pair_order does not match actual sequence")
        shared = ("block", "receiver_alias", "prefill")
        if any(off.get(key) != active.get(key) for key in shared):
            raise ValueError(f"pair {pair_id} crosses a receiver, block, or pattern condition")
        if abs(active["sequence"] - off["sequence"]) != 1:
            raise ValueError(f"pair {pair_id} source-on/off captures are not adjacent")
        expected_id = f"B{off['block']}-{off['receiver_alias']}-{off['prefill']}"
        if pair_id != expected_id:
            raise ValueError(f"pair {pair_id} does not match its frozen block/device/pattern identity")

    for block in EXPECTED_BLOCKS:
        pair_ids = {entry["pair_id"] for entry in captures if entry["block"] == block}
        if len(pair_ids) != 4:
            raise ValueError(f"block {block} must contain four adjacent on/off pairs")
    return captures


def _validate_receiver_status(status: Any, *, alias: str, port: str,
                              identity: str, label: str) -> None:
    if not isinstance(status, dict):
        raise ValueError(f"{label} receiver status is missing")
    firmware = status.get("firmware", {})
    if (status.get("result") != "PASS" or
            status.get("device_alias") != f"Board {alias}" or
            status.get("port") != port or
            status.get("usb_identity_sha256") != identity or
            status.get("radio_off_verified") is not True or
            status.get("host_baud") != 115200 or
            firmware.get("firmware") != "sdr8266-rawburst" or
            firmware.get("version") != "0.1.8" or
            firmware.get("chip") != "ESP8266EX" or
            firmware.get("cpu_mhz") != 80 or
            firmware.get("flash_bytes") != 4_194_304 or
            firmware.get("radio") != "off" or
            firmware.get("channel") != 0 or
            firmware.get("rx_pll_offset_units") != 0 or
            firmware.get("map_safe") is not True):
        raise ValueError(f"{label} receiver identity/profile/off state differs from preregistration")


def _validate_tx_status(status: Any, *, label: str, port: str,
                        identity: str) -> None:
    if not isinstance(status, dict):
        raise ValueError(f"{label} source status receipt is missing")
    firmware = status.get("firmware", {})
    if (status.get("result") != "PASS" or
            status.get("device_alias") != "Board B" or
            status.get("port") != port or
            status.get("usb_identity_sha256") != identity or
            status.get("radio_off_verified") is not True or
            firmware.get("firmware") != "sdr8266-tx-fixed-2412" or
            firmware.get("version") != "0.1.18" or
            firmware.get("chip") != "ESP8266EX" or
            firmware.get("radio") != "off" or
            firmware.get("shutdown_checks_passed") is not True or
            firmware.get("tone_gate_off_readback") is not True or
            firmware.get("pbus_teardown_ok") is not True or
            firmware.get("manual_mode_off_readback") is not True or
            firmware.get("wifi_off_readback") is not True or
            firmware.get("tx_clock_disable_issued") is not True or
            firmware.get("tx_clock_readback") is not False):
        raise ValueError(f"{label} Board B source did not pass TX 0.1.18 safe-off checks")


def _validate_capture_receipt(entry: dict[str, Any], plan: dict[str, Any],
                              run_dir: Path, ports: dict[str, str],
                              identities: dict[str, str]) -> dict[str, Any]:
    payload = _inside(run_dir, entry.get("payload_file", ""), "capture payload")
    sidecar = _inside(run_dir, entry.get("capture_receipt_file", ""), "capture sidecar")
    if not payload.is_file() or not sidecar.is_file():
        raise FileNotFoundError(f"capture {entry['sequence']} payload or sidecar is missing")
    payload_hash = _hash(payload)
    sidecar_hash = _hash(sidecar)
    if (payload_hash != entry.get("payload_sha256") or
            sidecar_hash != entry.get("capture_receipt_sha256")):
        raise ValueError(f"capture {entry['sequence']} payload or sidecar hash mismatch")
    receipt = _read_json(sidecar)
    profile = plan.get("receiver_profile_during_run", {})
    alias = entry["receiver_alias"]
    expected_source_identity = (
        identities["B"] if entry["source_mode"] == "bounded-active" else None)
    if (receipt.get("result") != "PASS" or receipt.get("encoding") != "raw32-le-u32" or
            receipt.get("capture_port") != ports[alias] or
            receipt.get("capture_port_usb_identity_sha256") != identities[alias] or
            receipt.get("source_port_usb_identity_sha256") != expected_source_identity or
            receipt.get("channel") != profile.get("channel") or
            receipt.get("sample_count") != profile.get("sample_count") or
            receipt.get("received_sample_count") != profile.get("sample_count") or
            receipt.get("serial_baud") != profile.get("serial_baud") or
            receipt.get("capture_sequence") != entry.get("capture_sequence")):
        raise ValueError(f"capture {entry['sequence']} receipt identity/settings differ from preregistration")
    device = receipt.get("device", {})
    if (device.get("firmware") != "sdr8266-rawburst" or
            device.get("version") != "0.1.8" or
            device.get("chip") != "ESP8266EX" or
            device.get("cpu_mhz") != profile.get("cpu_mhz") or
            device.get("flash_bytes") != 4_194_304 or
            device.get("capture_map_safe") is not True or
            device.get("raw32_capable") is not True or
            device.get("raw32_encoding") != "raw32-le-u32"):
        raise ValueError(f"capture {entry['sequence']} device firmware/map identity failed")
    data = payload.read_bytes()
    if (len(data) != int(profile.get("sample_count", 0)) * 4 or
            receipt.get("payload_bytes") != len(data) or
            receipt.get("payload_sha256", "").upper() != payload_hash):
        raise ValueError(f"capture {entry['sequence']} payload length/hash differs from sidecar")
    payload_crc = zlib.crc32(data) & 0xFFFFFFFF
    if (receipt.get("payload_crc32_expected") != f"{payload_crc:08X}" or
            receipt.get("payload_crc32_actual") != f"{payload_crc:08X}"):
        raise ValueError(f"capture {entry['sequence']} payload CRC differs from sidecar")
    gates = receipt.get("capture_integrity_gates", {})
    end_checks = receipt.get("capture_end_checks", {})
    count = int(profile["sample_count"])
    if (gates.get("crc32_match") is not True or
            gates.get("exact_sample_count") is not True or
            gates.get("outside_buffer_zero") is not True or
            gates.get("guard_zero") is not True or
            gates.get("target_unwritten_and_overrun_error_gates_passed") is not True or
            gates.get("radio_off") is not True or
            end_checks.get("changed") != count or end_checks.get("outside") != 0 or
            end_checks.get("guard") != 0 or end_checks.get("radio_off") != 1 or
            receipt.get("radio_state_after_capture") != "off"):
        raise ValueError(f"capture {entry['sequence']} finite-acquisition integrity gates failed")

    requested = entry["prefill"]
    if (receipt.get("raw32_prefill_requested") != requested or
            receipt.get("raw32_prefill_echoed") != requested):
        raise ValueError(f"capture {entry['sequence']} requested and echoed prefill differ")
    readback = receipt.get("prefill_readback", {})
    sequence = int(receipt.get("capture_sequence", 0))
    expected_prefill_crc = _expected_prefill_crc32(requested, sequence)
    if (readback.get("result") != "PASS" or
            readback.get("words_reported") != SAMPLE_COUNT or
            readback.get("mismatches_reported") != 0 or
            readback.get("firmware_capture_sequence") != sequence or
            readback.get("crc32_reported") != f"{expected_prefill_crc:08X}" or
            readback.get("crc32_host_expected") != f"{expected_prefill_crc:08X}"):
        raise ValueError(f"capture {entry['sequence']} pre-arm prefill readback/CRC failed")

    source_before = entry.get("source_status_before")
    source_after = entry.get("source_status_after")
    _validate_tx_status(source_before, label=f"capture {entry['sequence']} before",
                        port=ports["B"], identity=identities["B"])
    _validate_tx_status(source_after, label=f"capture {entry['sequence']} after",
                        port=ports["B"], identity=identities["B"])
    _validate_receiver_status(
        entry.get("receiver_status_before"), alias=alias, port=ports[alias],
        identity=identities[alias], label=f"capture {entry['sequence']} receiver before")
    _validate_receiver_status(
        entry.get("receiver_status_after"), alias=alias, port=ports[alias],
        identity=identities[alias], label=f"capture {entry['sequence']} receiver after")
    mode = entry["source_mode"]
    control = receipt.get("source_control")
    if mode == "source-off":
        if receipt.get("source_off_control") is not True or control is not None:
            raise ValueError(f"capture {entry['sequence']} source-off control opened/commanded a source")
    else:
        if (receipt.get("source_off_control") is not False or
                receipt.get("source_rf_stimulus_commanded_by_capture_host") is not True or
                not isinstance(control, dict)):
            raise ValueError(f"capture {entry['sequence']} bounded-active source callback is missing")
        start = control.get("start", {})
        gate = control.get("capture_gate_check", {})
        finish = control.get("finish", {})
        final_source_info = finish.get("final_firmware", {})
        if ("mode=rawburst-window" not in str(start.get("start_ack", "")) or
                "pulse_ms=30" not in str(start.get("start_ack", "")) or
                gate.get("tx_active_readback") is not True or
                gate.get("tone_gate_register_readback") is not True or
                finish.get("shutdown_checks_passed") is not True or
                final_source_info.get("radio") != "off" or
                finish.get("stop_ack", "").find("radio=off") < 0):
            raise ValueError(f"capture {entry['sequence']} active pulse gate/stop checks failed")
        if (source_after.get("firmware", {}).get("radio") != "off" or
                source_after.get("shutdown_checks_passed") is not True):
            raise ValueError(f"capture {entry['sequence']} source was not independently safe-off after pulse")

    words = struct.unpack(f"<{count}I", data)
    upper = [(word >> 20) & 0xFFF for word in words]
    histogram_counts = Counter(upper)
    requested_value = PREFILLS[requested]
    alternate_token = "0xA55" if requested == "0x5AA" else "0x5AA"
    alternate_value = PREFILLS[alternate_token]
    selected_bit_matches = 0
    alternate_bit_matches = 0
    bit_set_counts = [0] * 12
    for value in upper:
        selected_bit_matches += 12 - (value ^ requested_value).bit_count()
        alternate_bit_matches += 12 - (value ^ alternate_value).bit_count()
        for bit in range(12):
            bit_set_counts[bit] += (value >> bit) & 1
    total_bits = count * 12
    histogram = {f"0x{value:03X}": histogram_counts[value]
                 for value in sorted(histogram_counts)}
    row = {
        "sequence": entry["sequence"],
        "block": entry["block"],
        "receiver_alias": alias,
        "prefill": requested,
        "source_mode": mode,
        "pair_id": entry["pair_id"],
        "pair_order": entry["pair_order"],
        "payload_file": payload.name,
        "payload_sha256": payload_hash,
        "capture_receipt_file": sidecar.name,
        "capture_receipt_sha256": sidecar_hash,
        "capture_sequence": sequence,
        "capture_integrity": "PASS",
        "prefill_readback": "PASS",
        "source_gate_and_stop": "PASS" if mode == "bounded-active" else "source-off-status-verified",
        "upper_word_bits": {
            "bit_range": "20..31",
            "interpretation": "opaque transported upper bits",
            "value_histogram": histogram,
            "requested_prefill_exact_match_count": histogram_counts[requested_value],
            "requested_prefill_exact_match_fraction": histogram_counts[requested_value] / count,
            "alternate_prefill": alternate_token,
            "alternate_prefill_exact_match_count": histogram_counts[alternate_value],
            "alternate_prefill_exact_match_fraction": histogram_counts[alternate_value] / count,
            "selected_pattern_bit_agreement": selected_bit_matches / total_bits,
            "alternate_pattern_bit_agreement": alternate_bit_matches / total_bits,
            "pattern_follow_score": (selected_bit_matches - alternate_bit_matches) / total_bits,
            "set_count_by_bit_lsb_first": bit_set_counts,
            "fraction_equal_to_0x003": histogram_counts[0x003] / count,
            "sample_words_are_within_capture_observations": True,
        },
    }
    return row, histogram_counts, count


def _total_variation(left: Counter[int], left_n: int,
                     right: Counter[int], right_n: int) -> float:
    values = set(left) | set(right)
    return 0.5 * sum(abs(left[value] / left_n - right[value] / right_n)
                     for value in values)


def analyze(preregistration_path: str | Path,
            run_order_path: str | Path) -> dict[str, Any]:
    preregistration_path = Path(preregistration_path).resolve()
    run_order_path = Path(run_order_path).resolve()
    plan = _read_json(preregistration_path)
    run_order = _read_json(run_order_path)
    if not run_order.get("preregistration_file"):
        raise ValueError("run-order does not retain the preregistration path")
    bound_path = _inside(ROOT, run_order["preregistration_file"], "preregistration reference")
    if bound_path.resolve() != preregistration_path:
        raise ValueError("run-order references a different preregistration path")
    if run_order.get("preregistration_sha256") != _hash(preregistration_path):
        raise ValueError("run-order preregistration hash mismatch")
    captures = _validate_schedule(plan, run_order)
    _check_repository_references(plan)

    aliases = {"A": plan["receivers"]["A"], "C": plan["receivers"]["C"],
               "B": plan["source_profile"]}
    ports = {alias: aliases[alias]["port_at_preflight"] for alias in aliases}
    identities = {alias: aliases[alias]["usb_identity_sha256"] for alias in aliases}
    run_dir = run_order_path.parent
    rows: list[dict[str, Any]] = []
    distributions: dict[int, tuple[Counter[int], int]] = {}
    for entry in captures:
        row, histogram, count = _validate_capture_receipt(
            entry, plan, run_dir, ports, identities)
        rows.append(row)
        distributions[entry["sequence"]] = (histogram, count)

    pairs: list[dict[str, Any]] = []
    row_by_sequence = {row["sequence"]: row for row in rows}
    for pair_id in sorted({row["pair_id"] for row in rows}):
        members = [row for row in rows if row["pair_id"] == pair_id]
        off_row = next(row for row in members if row["source_mode"] == "source-off")
        active_row = next(row for row in members if row["source_mode"] == "bounded-active")
        off_hist, off_n = distributions[off_row["sequence"]]
        active_hist, active_n = distributions[active_row["sequence"]]
        tv = _total_variation(off_hist, off_n, active_hist, active_n)
        pairs.append({
            "pair_id": pair_id,
            "block": off_row["block"],
            "receiver_alias": off_row["receiver_alias"],
            "prefill": off_row["prefill"],
            "source_off_sequence": off_row["sequence"],
            "bounded_active_sequence": active_row["sequence"],
            "pair_order": off_row["pair_order"],
            "upper12_histogram_total_variation": tv,
            "interpretation": "descriptive source-on/off distribution distance; not an inferential source-attribution gate",
        })

    pattern_follow_by_block: list[dict[str, Any]] = []
    for block in sorted(EXPECTED_BLOCKS):
        for alias in sorted(EXPECTED_RECEIVERS):
            for mode in ("source-off", "bounded-active"):
                cells = [row for row in rows if row["block"] == block and
                         row["receiver_alias"] == alias and row["source_mode"] == mode]
                if {row["prefill"] for row in cells} != set(PREFILLS):
                    raise ValueError(f"block {block}, Board {alias}, {mode} lacks both prefill patterns")
                scores = {row["prefill"]: row["upper_word_bits"]["pattern_follow_score"]
                          for row in cells}
                pattern_follow_by_block.append({
                    "block": block,
                    "receiver_alias": alias,
                    "source_mode": mode,
                    "5AA_pattern_follow_score": scores["0x5AA"],
                    "A55_pattern_follow_score": scores["0xA55"],
                    "mean_across_complementary_patterns": statistics.mean(scores.values()),
                    "threshold_applied": False,
                })

    gate = plan.get("fixed_analysis", {}).get("pattern_follow_gate", {})
    expected_gate = {
        "pass_min_block_score": 0.90,
        "no_follow_max_abs_block_score": 0.10,
        "blocks_required_per_receiver_source_cell": 4,
        "cell_pass_rule": "all_block_scores_at_or_above_pass_min",
        "cell_fail_rule": "all_absolute_block_scores_at_or_below_no_follow_max_abs",
        "otherwise": "INCONCLUSIVE",
        "overall_pass_rule": "all_four_receiver_source_cells_pass",
        "overall_fail_rule": "all_four_receiver_source_cells_fail",
    }
    if gate != expected_gate:
        raise ValueError("preregistered pattern-follow gate differs from the frozen thresholds/rules")
    cell_scores: list[dict[str, Any]] = []
    for alias in sorted(EXPECTED_RECEIVERS):
        for mode in ("source-off", "bounded-active"):
            block_rows = [row for row in pattern_follow_by_block
                          if row["receiver_alias"] == alias and row["source_mode"] == mode]
            scores = [row["mean_across_complementary_patterns"]
                      for row in sorted(block_rows, key=lambda row: row["block"])]
            if len(scores) != expected_gate["blocks_required_per_receiver_source_cell"]:
                raise ValueError(f"Board {alias}/{mode} has the wrong number of block scores")
            if all(score >= expected_gate["pass_min_block_score"] for score in scores):
                disposition = "PASS"
            elif all(abs(score) <= expected_gate["no_follow_max_abs_block_score"]
                     for score in scores):
                disposition = "FAIL"
            else:
                disposition = "INCONCLUSIVE"
            cell_scores.append({
                "receiver_alias": alias,
                "source_mode": mode,
                "block_scores": scores,
                "median_block_score": statistics.median(scores),
                "disposition": disposition,
            })
    dispositions = [row["disposition"] for row in cell_scores]
    if all(value == "PASS" for value in dispositions):
        overall_pattern_disposition = "PASS"
    elif all(value == "FAIL" for value in dispositions):
        overall_pattern_disposition = "FAIL"
    else:
        overall_pattern_disposition = "INCONCLUSIVE"

    per_condition: list[dict[str, Any]] = []
    for alias in sorted(EXPECTED_RECEIVERS):
        for prefill in sorted(PREFILLS):
            for mode in ("source-off", "bounded-active"):
                selected = [row for row in rows if row["receiver_alias"] == alias and
                            row["prefill"] == prefill and row["source_mode"] == mode]
                match_values = [row["upper_word_bits"]["requested_prefill_exact_match_fraction"]
                                for row in selected]
                follow_values = [row["upper_word_bits"]["pattern_follow_score"]
                                 for row in selected]
                per_condition.append({
                    "receiver_alias": alias,
                    "prefill": prefill,
                    "source_mode": mode,
                    "capture_count": len(selected),
                    "requested_prefill_exact_match_fraction_by_capture": match_values,
                    "requested_prefill_exact_match_fraction_median": statistics.median(match_values),
                    "pattern_follow_score_by_capture": follow_values,
                    "pattern_follow_score_median": statistics.median(follow_values),
                    "threshold_applied": False,
                })

    final = run_order.get("final_status", {})
    for alias in "ABC":
        status = final.get(alias, {})
        if alias in EXPECTED_RECEIVERS:
            _validate_receiver_status(
                status, alias=alias,
                port=plan["receivers"][alias]["port_at_preflight"],
                identity=plan["receivers"][alias]["usb_identity_sha256"],
                label=f"final Board {alias}")
        else:
            _validate_tx_status(
                status, label="final Board B",
                port=plan["source_profile"]["port_at_preflight"],
                identity=plan["source_profile"]["usb_identity_sha256"])

    return {
        "schema": "sdr8266-rawburst018-prefill-analysis/1",
        "mission": "SDR8266-RX-001",
        "result": "PASS",
        "scientific_disposition": overall_pattern_disposition,
        "preregistration_sha256": _hash(preregistration_path),
        "run_order_sha256": _hash(run_order_path),
        "capture_count": len(rows),
        "paired_source_contrast_count": len(pairs),
        "replicate_unit": "capture; source-on/off contrasts are matched pairs; words within a capture are within-capture observations",
        "prefill_readback_gate": "PASS for all captures; all 2048 initial buffer words and their sequence-specific CRC were checked before arm",
        "per_condition_summary": per_condition,
        "pattern_follow_score_by_block": pattern_follow_by_block,
        "pattern_follow_gate": {
            **expected_gate,
            "cells": cell_scores,
            "overall_disposition": overall_pattern_disposition,
            "scope": "pattern-following only; distinct from the descriptive source-on/off histogram comparison",
        },
        "paired_source_on_off_histogram_tv": pairs,
        "captures": rows,
        "source_attribution": "NOT-QUALIFIED; paired histogram distances are descriptive and no inferential source gate was preregistered",
        "calibration_status": {
            "sample_rate": "NOT-CALIBRATED",
            "rf_frequency": "NOT-CALIBRATED",
            "rf_amplitude": "NOT-CALIBRATED",
        },
        "interpretation_limit": (
            "The 0.1.8 pre-arm readback validates the selected buffer fill and the trailer reports its CRC. "
            "Captured upper-12 histograms remain opaque native-window bits: no ADC-width, I/Q-field, "
            "RF-amplitude, calibrated-frequency, or sample-clock interpretation follows."
        ),
    }
