#!/usr/bin/env python3
"""Freeze a matched, centered RAW32 0.1.9 Board A/C replication.

This generator consumes only fresh status-only receipts. It never opens a
serial port. Physical execution is handled by separately pinned v2 tools.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

SCHEMA = "sdr8266-rawburst019-acqdiag-v2-preregistration/1"
PREFLIGHT_SCHEMA = "sdr8266-raw32-preflight-collection/1"
MISSION = "SDR8266-RX-001"
PREFLIGHT_EVIDENCE_REL = Path(
    "evidence/physical/rawburst-0.1.9-acqdiag-v2-20261201")
IDENTITY_BASELINE_REL = Path(
    "evidence/physical/rawburst-0.1.8-prefill-screen-20261130/"
    "preregistration-20261130T2237Z.json")

TARGET_IMAGE = Path(
    "dist/rawburst-0.1.9/sdr8266-rx-rawburst-raw32-prepare-go-0.1.9.bin")
TARGET_RECEIPT = Path("evidence/build/rx-rawburst-raw32-prepare-go-0.1.9.json")
MAP_RECEIPT = Path("evidence/build/rawburst-memory-map-0.1.9-raw32.json")
RESTORE_A_IMAGE = Path("dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin")
RESTORE_A_RECEIPT = Path("evidence/build/rx-rawburst-0.1.3.json")
RESTORE_C_IMAGE = Path("dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin")
RESTORE_C_RECEIPT = Path("evidence/build/rx-rawburst-460800-0.1.5.json")

MAX_PREFLIGHT_AGE = timedelta(minutes=30)
MAX_PREFLIGHT_CLOCK_SKEW = timedelta(seconds=30)
MAX_COLLECTION_RECEIPT_SKEW = timedelta(minutes=10)
SAMPLE_COUNT = 2048
PREFILL = "0x5AA"
CONTROL_RMS_FLOOR = 0.001
MIN_ACTIVE_TO_OFF_RMS_RATIO = 3.0
COMMANDED_TX_PULSE_MS = 30
TX_SDK_TIMER_GATE_DEADLINE_MS = 100
MAX_TX_EVENTS = 4
MIN_GO_ADMISSION_MARGIN_US = 10_000
TX_DURATION_SCOPE = (
    "firmware commands a 30 ms tone-gate pulse and advertises a 100 ms ESP8266 "
    "SDK timer callback as a software fallback; it is not a hardware-timed "
    "guarantee or an RF-duration measurement")

# These sources and build tools participate in either the target firmware,
# finite-capture transport, safety protocol, preflight, or v2 execution. The
# parent workflow creates the listed v2 executor files before a physical plan
# is generated. Hashes use LF-normalized source text; binary build outputs use
# exact byte hashes in the artifact entries below.
IMPLEMENTATION_FILES = (
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst019.py",
    "python/sdr8266/rawburst_replay.py",
    "python/sdr8266/rawburst019_acqdiag_v2.py",
    "specimens/rawburst019/platformio.ini",
    "specimens/rawburst019/src/main.cpp",
    "tools/prepare_raw32_preflight.py",
    "tools/qualify_rawburst_map.py",
    "tools/build_rawburst019_receipt.py",
    "tools/rawburst019_acqdiag_v2_common.py",
    "tools/install_rawburst019_acqdiag_v2.py",
    "tools/run_rawburst019_acqdiag_v2.py",
    "tools/analyze_rawburst019_acqdiag_v2.py",
    "tools/restore_rawburst019_acqdiag_v2.py",
    "tools/verify_rawburst019_acqdiag_v2.py",
    "tools/preregister_rawburst019_acqdiag_v2.py",
)

_SHA256_RE = re.compile(r"^[0-9A-Fa-f]{64}$")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _source_sha256(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    canonical = source.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest().upper()


def _relative(root: Path, path: Path, description: str) -> str:
    resolved_root = root.resolve()
    resolved = path.resolve()
    try:
        return resolved.relative_to(resolved_root).as_posix()
    except ValueError as exc:
        raise ValueError(f"{description} must remain inside the repository") from exc


def _rooted_file(root: Path, relative: str | Path, description: str) -> Path:
    value = Path(relative)
    if value.is_absolute():
        raise ValueError(f"{description} must be repository-relative")
    path = (root / value).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"{description} resolves outside the repository") from exc
    if not path.is_file():
        raise ValueError(f"{description} is missing: {value.as_posix()}")
    return path


def _strict_json(path: Path, description: str) -> dict[str, Any]:
    def reject_constant(value: str) -> None:
        raise ValueError(f"{description} contains non-standard JSON number {value}")

    try:
        value = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{description} is not valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{description} must contain a JSON object")
    return value


def _parse_utc(value: Any, description: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{description} must include an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{description} is not a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{description} must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def _identity_hash(value: Any, alias: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValueError(f"Board {alias} USB identity must be a SHA-256 fingerprint")
    return value.upper()


def _baseline_identities(root: Path) -> tuple[dict[str, str], dict[str, str]]:
    baseline_path = _rooted_file(root, IDENTITY_BASELINE_REL, "durable identity baseline")
    baseline = _strict_json(baseline_path, "durable identity baseline")
    try:
        identities = {
            "A": _identity_hash(baseline["receivers"]["A"]["usb_identity_sha256"], "A"),
            "B": _identity_hash(baseline["source_profile"]["usb_identity_sha256"], "B"),
            "C": _identity_hash(baseline["receivers"]["C"]["usb_identity_sha256"], "C"),
        }
    except (KeyError, TypeError) as exc:
        raise ValueError("durable identity baseline lacks the A/B/C USB fingerprints") from exc
    if len(set(identities.values())) != 3:
        raise ValueError("durable A/B/C identity baseline is not unique")
    reference = {
        "file": IDENTITY_BASELINE_REL.as_posix(),
        "sha256": _sha256(baseline_path),
    }
    return identities, reference


def _validate_preflight_profile(receipt: dict[str, Any], alias: str) -> None:
    safe_off = receipt.get("preflight_safe_off")
    if (receipt.get("result") != "PASS" or
            receipt.get("claim_class") != "PHYSICAL-STATUS-ONLY" or
            receipt.get("device_alias") != f"Board {alias}" or
            receipt.get("capture_started") is not False or
            receipt.get("rf_stimulus_used") is not False or
            receipt.get("radio_off_verified_at_collection_end") is not True or
            not isinstance(safe_off, dict) or
            safe_off.get("result") != "PASS" or
            safe_off.get("radio_off_verified") is not True):
        raise ValueError(f"Board {alias} is not a passing status-only safe-off receipt")
    info = receipt.get("firmware")
    serial = receipt.get("host_serial")
    if not isinstance(info, dict) or not isinstance(serial, dict):
        raise ValueError(f"Board {alias} receipt lacks firmware or host serial identity")
    common = (
        info.get("chip") == "ESP8266EX" and
        info.get("flash_bytes") == 4_194_304 and
        info.get("radio") == "off" and
        info.get("channel") == 0
    )
    if alias in {"A", "C"}:
        expected = {
            "A": {"version": "0.1.3", "cpu_mhz": 80, "baud": 115200},
            "C": {"version": "0.1.5", "cpu_mhz": 160, "baud": 460800},
        }[alias]
        if (not common or info.get("firmware") != "sdr8266-rawburst" or
                info.get("version") != expected["version"] or
                info.get("cpu_mhz") != expected["cpu_mhz"] or
                info.get("map_safe") is not True or
                info.get("rx_pll_offset_units") != 0 or
                info.get("centered") is False or
                serial.get("baud") != expected["baud"] or
                serial.get("format") != "8N1"):
            raise ValueError(
                f"Board {alias} must be centered/off rawburst {expected['version']} "
                f"at {expected['cpu_mhz']} MHz / {expected['baud']} baud")
        return

    capabilities = set(str(info.get("capabilities", "")).split(","))
    if (not common or info.get("firmware") != "sdr8266-tx-fixed-2412" or
            info.get("version") != "0.1.18" or info.get("cpu_mhz") != 80 or
            info.get("center_mhz") != 0 or info.get("tx_pll_offset_units") != 0 or
            info.get("apwr_code") != 32 or info.get("ask") != 63 or
            info.get("manual_mode_off_readback") is not True or
            info.get("pbus_teardown_ok") is not True or
            info.get("tx_clock_disable_issued") is not True or
            info.get("tone_gate_off_readback") is not True or
            info.get("tx_clock_readback") is not False or
            info.get("wifi_off_readback") is not True or
            info.get("shutdown_checks_passed") is not True or
            "rawburst-window" not in capabilities or
            receipt.get("action") != "status" or
            receipt.get("radio_off_verified") is not True or
            receipt.get("shutdown_checks_passed") is not True or
            serial.get("baud") != 115200 or serial.get("format") != "8N1"):
        raise ValueError("Board B must be stopped/off TX 0.1.18 with RAWBURST_WINDOW capability")


def load_preflight(
        preflight_dir: Path, *, now_utc: datetime | None = None,
        repo_root: Path = ROOT
        ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Validate a fresh v2 A/B/C status-only preflight and hash every receipt.

    The preflight must live under the new v2 evidence tree and be no more than
    30 minutes old. This rejects both reuse of the completed v1 03:46 preflight
    by path and any stale v2 status collection by age.
    """
    root = Path(repo_root).resolve()
    directory = Path(preflight_dir).resolve()
    evidence_root = (root / PREFLIGHT_EVIDENCE_REL).resolve()
    try:
        preflight_relative = directory.relative_to(evidence_root)
    except ValueError as exc:
        raise ValueError("preflight must use a new path inside the v2 evidence tree") from exc
    if (len(preflight_relative.parts) != 1 or
            not directory.name.casefold().startswith("preflight-")):
        raise ValueError("preflight directory must be a unique preflight-* child of the v2 evidence tree")

    collection_path = _rooted_file(root, directory.relative_to(root) / "collection.json",
                                   "preflight collection")
    collection = _strict_json(collection_path, "preflight collection")
    if (collection.get("schema") != PREFLIGHT_SCHEMA or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("failures") not in ({}, None) or
            collection.get("safe_off_failures") not in ({}, None) or
            collection.get("safe_off_interruptions") not in ([], None)):
        raise ValueError("preflight must pass all A/B/C identity, profile and safe-off gates")

    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    now = now.astimezone(timezone.utc)
    created = _parse_utc(collection.get("created_utc"), "preflight collection timestamp")
    age = now - created
    if age < -MAX_PREFLIGHT_CLOCK_SKEW or age > MAX_PREFLIGHT_AGE:
        raise ValueError("preflight collection must be no more than 30 minutes old")

    ports = collection.get("selected_ports")
    identities_raw = collection.get("usb_identity_sha256_by_alias")
    enumerated = collection.get("enumerated_ch340_ports")
    receipt_names = collection.get("receipts")
    if (not isinstance(ports, dict) or set(ports) != set("ABC") or
            any(not isinstance(value, str) or not value.strip() for value in ports.values()) or
            len({value.casefold() for value in ports.values()}) != 3 or
            not isinstance(identities_raw, dict) or set(identities_raw) != set("ABC") or
            not isinstance(enumerated, list) or
            not set(ports.values()).issubset(set(enumerated)) or
            not isinstance(receipt_names, dict) or
            receipt_names != {alias: f"board-{alias.lower()}.json" for alias in "ABC"}):
        raise ValueError("preflight must bind three distinct selected CH340 ports and receipts")
    identities = {alias: _identity_hash(identities_raw[alias], alias) for alias in "ABC"}
    if len(set(identities.values())) != 3:
        raise ValueError("preflight A/B/C USB identity fingerprints must be distinct")

    receipts: dict[str, dict[str, Any]] = {}
    for alias in "ABC":
        relative = directory.relative_to(root) / f"board-{alias.lower()}.json"
        path = _rooted_file(root, relative, f"Board {alias} preflight receipt")
        value = _strict_json(path, f"Board {alias} preflight receipt")
        receipt_created = _parse_utc(value.get("created_utc"), f"Board {alias} receipt timestamp")
        receipt_age = now - receipt_created
        if (receipt_age < -MAX_PREFLIGHT_CLOCK_SKEW or
                receipt_age > MAX_PREFLIGHT_AGE or
                abs(receipt_created - created) > MAX_COLLECTION_RECEIPT_SKEW):
            raise ValueError(f"Board {alias} receipt is stale or outside its collection window")
        if (value.get("port") != ports[alias] or
                _identity_hash(value.get("usb_identity_sha256"), alias) != identities[alias]):
            raise ValueError(f"Board {alias} receipt identity differs from its collection")
        _validate_preflight_profile(value, alias)
        receipts[alias] = {
            "file": _relative(root, path, f"Board {alias} receipt"),
            "sha256": _sha256(path),
            "created_utc": value["created_utc"],
            "receipt": value,
        }

    if (ports != {alias: receipts[alias]["receipt"]["port"] for alias in "ABC"} or
            identities != {
                alias: receipts[alias]["receipt"]["usb_identity_sha256"].upper()
                for alias in "ABC"}):
        raise ValueError("collection and A/B/C sidecar identity maps differ")

    baseline_identities, baseline_ref = _baseline_identities(root)
    if identities != baseline_identities:
        raise ValueError("fresh status fingerprints differ from the durable A/B/C identity baseline")

    device_map = {
        "ports": {alias: ports[alias] for alias in "ABC"},
        "identities": identities,
        "unassigned_enumerated_ports": sorted(set(enumerated) - set(ports.values())),
        "identity_baseline": baseline_ref,
        "collection_created_utc": created.isoformat(),
        "collection_age_seconds": max(0.0, age.total_seconds()),
        "collection_file": _relative(root, collection_path, "preflight collection"),
        "collection_sha256": _sha256(collection_path),
    }
    return collection, receipts, device_map


def expected_schedule() -> list[dict[str, Any]]:
    """Return the fixed, counterbalanced 8-row A/C acquisition order."""
    pairs = (
        ("A-P1", "A", 1, "active-first"),
        ("C-P1", "C", 1, "off-first"),
        ("C-P2", "C", 2, "active-first"),
        ("A-P2", "A", 2, "off-first"),
    )
    rows: list[dict[str, Any]] = []
    for pair_id, alias, replicate, order in pairs:
        modes = ("bounded-active", "source-off") if order == "active-first" else (
            "source-off", "bounded-active")
        for mode in modes:
            rows.append({
                "sequence": len(rows) + 1,
                "pair_id": pair_id,
                "receiver_alias": alias,
                "replicate": replicate,
                "pair_order": order,
                "source_mode": mode,
                "receiver_pll_offset_units": 0,
                "source_pll_offset_units": 0,
                "channel": 1,
                "sample_count": SAMPLE_COUNT,
                "prefill": PREFILL,
            })
    validate_schedule(rows)
    return rows


def validate_schedule(rows: Any) -> None:
    if not isinstance(rows, list) or len(rows) != 8:
        raise ValueError("v2 schedule must contain exactly eight captures")
    expected = expected_schedule_unchecked()
    if json.dumps(rows, sort_keys=True, separators=(",", ":")) != json.dumps(
            expected, sort_keys=True, separators=(",", ":")):
        raise ValueError("schedule differs from the fixed counterbalanced A/C order")
    by_receiver = {alias: [] for alias in ("A", "C")}
    for index in range(0, len(rows), 2):
        pair = rows[index:index + 2]
        if (pair[0].get("sequence") != index + 1 or
                pair[1].get("sequence") != index + 2 or
                pair[0].get("pair_id") != pair[1].get("pair_id") or
                pair[0].get("receiver_alias") != pair[1].get("receiver_alias") or
                pair[0].get("source_mode") == pair[1].get("source_mode")):
            raise ValueError("each pair must be adjacent with one active and one source-off capture")
        by_receiver[pair[0]["receiver_alias"]].append(pair[0]["pair_order"])
    if any(sorted(orders) != ["active-first", "off-first"] for orders in by_receiver.values()):
        raise ValueError("each receiver must have one active-first and one off-first pair")


def expected_schedule_unchecked() -> list[dict[str, Any]]:
    """Private literal schedule builder used to compare mutated input safely."""
    pairs = (
        ("A-P1", "A", 1, "active-first"),
        ("C-P1", "C", 1, "off-first"),
        ("C-P2", "C", 2, "active-first"),
        ("A-P2", "A", 2, "off-first"),
    )
    rows: list[dict[str, Any]] = []
    for pair_id, alias, replicate, order in pairs:
        modes = ("bounded-active", "source-off") if order == "active-first" else (
            "source-off", "bounded-active")
        for mode in modes:
            rows.append({
                "sequence": len(rows) + 1,
                "pair_id": pair_id,
                "receiver_alias": alias,
                "replicate": replicate,
                "pair_order": order,
                "source_mode": mode,
                "receiver_pll_offset_units": 0,
                "source_pll_offset_units": 0,
                "channel": 1,
                "sample_count": SAMPLE_COUNT,
                "prefill": PREFILL,
            })
    return rows


def _build_artifact(root: Path, image_rel: Path, receipt_rel: Path, *,
                    expected_specimen: str,
                    expected_schema: str | None = None) -> dict[str, Any]:
    image_path = _rooted_file(root, image_rel, f"{expected_specimen} image")
    receipt_path = _rooted_file(root, receipt_rel, f"{expected_specimen} build receipt")
    receipt = _strict_json(receipt_path, f"{expected_specimen} build receipt")
    image_hash = _sha256(image_path)
    if (receipt.get("result") != "PASS" or
            receipt.get("sha256") != image_hash or
            receipt.get("bytes") != image_path.stat().st_size or
            receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("specimen") != expected_specimen or
            (expected_schema is not None and receipt.get("schema") != expected_schema)):
        raise ValueError(f"build receipt does not bind the exact {expected_specimen} image")
    recorded_image = receipt.get("image_file", receipt.get("firmware_file"))
    accepted_image_names = {image_path.name, image_rel.as_posix()}
    if not isinstance(recorded_image, str) or recorded_image.replace("\\", "/") not in accepted_image_names:
        raise ValueError(f"build receipt image name differs for {expected_specimen}")
    return {
        "image_file": image_rel.as_posix(),
        "image_sha256": image_hash,
        "image_bytes": image_path.stat().st_size,
        "receipt_file": receipt_rel.as_posix(),
        "receipt_sha256": _sha256(receipt_path),
    }


def _target_artifacts(root: Path) -> dict[str, Any]:
    target = _build_artifact(
        root, TARGET_IMAGE, TARGET_RECEIPT,
        expected_specimen="rx-rawburst-raw32-prepare-go-0.1.9",
        expected_schema="sdr8266-rawburst019-build-receipt/1")
    receipt_path = _rooted_file(root, TARGET_RECEIPT, "0.1.9 build receipt")
    build = _strict_json(receipt_path, "0.1.9 build receipt")
    settings = build.get("settings", {})
    expected_settings = {
        "board_profile": "esp12e",
        "cpu_hz": "80000000L",
        "runtime_serial_baud": "115200",
        "runtime_serial_format": "8N1",
        "raw32_prepare_go": True,
        "raw32_encoding": "raw32-le-u32",
        "max_samples": SAMPLE_COUNT,
        "ready_lease_ms": 1500,
    }
    if (any(settings.get(key) != value for key, value in expected_settings.items()) or
            build.get("source_file") != "specimens/rawburst019/src/main.cpp" or
            build.get("platformio_file") != "specimens/rawburst019/platformio.ini"):
        raise ValueError("RAW32 0.1.9 build receipt has a mismatched target profile or source")

    source_path = _rooted_file(root, build["source_file"], "0.1.9 firmware source")
    platformio_path = _rooted_file(root, build["platformio_file"], "0.1.9 PlatformIO profile")
    source_hash = _sha256(source_path)
    platformio_hash = _sha256(platformio_path)
    if (build.get("source_sha256") != source_hash or
            build.get("platformio_sha256") != platformio_hash):
        raise ValueError("RAW32 0.1.9 build receipt source/profile hashes do not match")

    elf_path = _rooted_file(root, build.get("elf_file", ""), "0.1.9 ELF")
    elf_hash = _sha256(elf_path)
    if build.get("elf_sha256") != elf_hash:
        raise ValueError("RAW32 0.1.9 ELF hash differs from its build receipt")
    map_path = _rooted_file(root, MAP_RECEIPT, "RAW32 linked map receipt")
    map_receipt = _strict_json(map_path, "RAW32 linked map receipt")
    map_hash = _sha256(map_path)
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("elf_sha256") != elf_hash or
            build.get("linked_map_receipt_sha256") != map_hash or
            build.get("linked_map_result") != "PASS"):
        raise ValueError("RAW32 0.1.9 map receipt does not bind the exact target ELF")
    target.update({
        "source_file": build["source_file"],
        "source_sha256": source_hash,
        "platformio_file": build["platformio_file"],
        "platformio_sha256": platformio_hash,
        "elf_file": build["elf_file"],
        "elf_sha256": elf_hash,
        "build_settings": settings,
    })
    return {
        "rawburst019_target": target,
        "raw32_map_receipt": {
            "file": MAP_RECEIPT.as_posix(),
            "sha256": map_hash,
            "elf_sha256": elf_hash,
        },
        "restore_A": _build_artifact(
            root, RESTORE_A_IMAGE, RESTORE_A_RECEIPT,
            expected_specimen="rx-rawburst-0.1.3"),
        "restore_C": _build_artifact(
            root, RESTORE_C_IMAGE, RESTORE_C_RECEIPT,
            expected_specimen="rx-rawburst-460800-0.1.5"),
    }


def _implementation_hashes(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for relative in IMPLEMENTATION_FILES:
        path = _rooted_file(root, relative, "implementation source")
        result[relative] = _source_sha256(path)
    return result


def _output_paths(root: Path, preflight_created: datetime,
                  collection_sha256: str) -> dict[str, str]:
    stamp = preflight_created.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    short_hash = collection_sha256[:10]
    run_root = PREFLIGHT_EVIDENCE_REL / f"run-{stamp}-{short_hash}"
    prefix = run_root.as_posix()
    return {
        "root": prefix,
        "preregistration": f"{prefix}/preregistration.json",
        "installation_checkpoint": f"{prefix}/installation.json",
        "run_order": f"{prefix}/run/run-order.json",
        "analysis": f"{prefix}/run/analysis.json",
        "independent_verification": f"{prefix}/run/independent-verification.json",
        "restoration_checkpoint": f"{prefix}/restoration.json",
    }


def _analysis_gates() -> dict[str, Any]:
    return {
        "acquisition_integrity": {
            "required_capture_count": 8,
            "required_sample_count_each": SAMPLE_COUNT,
            "per_capture_checks": [
                "strict RAW32 replay and encoding",
                "payload SHA-256 and CRC",
                "exact received and target sample counts",
                "prefill/token/lease and source condition binding",
                "guard and outside-buffer checks",
                "unwritten-word and overrun checks",
                "receiver radio-off after each capture",
            ],
            "result_field": "separate acquisition_integrity result; does not imply source association",
        },
        "source_state_validation": {
            "maximum_explicit_tx_events": MAX_TX_EVENTS,
            "commanded_gate_pulse_ms": COMMANDED_TX_PULSE_MS,
            "sdk_timer_gate_deadline_ms": TX_SDK_TIMER_GATE_DEADLINE_MS,
            "duration_scope": TX_DURATION_SCOPE,
            "minimum_host_estimated_go_admission_margin_us": MIN_GO_ADMISSION_MARGIN_US,
            "active_event_requires": [
                "TX_STARTING acknowledgement reports the commanded 30 ms pulse and 100 ms SDK timer callback deadline",
                "TX gate and active readback",
                "PREPARE/READY/GO token and lease checks",
                "normal stop acknowledgement and shutdown checks",
                "source radio-off status before the next capture",
            ],
            "source_off_control_requires": [
                "Board B status confirms radio off before capture",
                "source status does not characterize ambient RF",
            ],
            "result_field": "separate source_state_validation result; host timing is not an RF/sample clock",
        },
        "content": {
            "metric": "mean-removed signed lower-20 complex A/B code RMS in normalized code units",
            "control_rms_floor": CONTROL_RMS_FLOOR,
            "minimum_active_to_off_rms_ratio": MIN_ACTIVE_TO_OFF_RMS_RATIO,
            "per_pair_rule": (
                "both source-off controls for a receiver must be strictly above the floor; "
                "each of its two active/off pair ratios must be at least the fixed minimum"),
            "per_receiver_pass": "both matched pairs pass after valid controls",
            "per_receiver_fail": "valid controls but either matched-pair ratio is below the minimum",
            "per_receiver_inconclusive": "either source-off control is at or below the floor",
            "overall_pass": "Board A and Board C each pass their own two-pair screen",
            "no_cross_receiver_averaging": True,
            "replicate_unit": "capture pair; words within each capture are not independent replicates",
        },
        "interpretation": {
            "scope": "commanded-source-state code-domain screen only",
            "rf_output_calibrated": False,
            "sample_clock_calibrated": False,
            "rf_capture_overlap_measured": False,
            "generic_iq_semantics_established": False,
            "statistical_significance_claimed": False,
        },
    }


def build_plan(
        preflight_dir: Path, *, now_utc: datetime | None = None,
        repo_root: Path = ROOT) -> dict[str, Any]:
    """Build, but do not write, a frozen v2 preregistration plan."""
    root = Path(repo_root).resolve()
    created = datetime.now(timezone.utc) if now_utc is None else now_utc
    if created.tzinfo is None or created.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    created = created.astimezone(timezone.utc)
    collection, board_receipts, devices = load_preflight(
        preflight_dir, now_utc=created, repo_root=root)
    baseline_ref = devices["identity_baseline"]
    artifacts = _target_artifacts(root)
    implementation_hashes = _implementation_hashes(root)
    created_utc = created.isoformat()
    schedule = expected_schedule()
    outputs = _output_paths(root, _parse_utc(collection["created_utc"], "preflight timestamp"),
                            devices["collection_sha256"])
    selected_ports = devices["ports"]
    identities = devices["identities"]

    receiver_profiles: dict[str, Any] = {}
    for alias in ("A", "C"):
        status = board_receipts[alias]["receipt"]
        receiver_profiles[alias] = {
            "port_at_preflight": selected_ports[alias],
            "usb_identity_sha256": identities[alias],
            "preflight_serial_baud": status["host_serial"]["baud"],
            "profile_before_install": status["firmware"],
            "preflight_receipt": {
                "file": board_receipts[alias]["file"],
                "sha256": board_receipts[alias]["sha256"],
            },
            "firmware": "sdr8266-rawburst",
            "version": "0.1.9",
            "cpu_mhz": 80,
            "serial_baud": 115200,
            "serial_format": "8N1",
            "channel": 1,
            "receiver_pll_offset_units": 0,
            "sample_count": SAMPLE_COUNT,
            "capture_encoding": "raw32-le-u32",
            "prefill": PREFILL,
        }

    source = board_receipts["B"]["receipt"]
    plan = {
        "schema": SCHEMA,
        "mission": MISSION,
        "created_utc": created_utc,
        "result": "NOT-RUN",
        "scientific_question": (
            "With identical centered RAW32 0.1.9 receiver images and profiles on Boards A and C, "
            "does each receiver independently reproduce the registered paired difference in "
            "mean-removed lower-20 code RMS between Board B bounded-active and source-off states?"),
        "scope": (
            "Eight finite captures forming four adjacent source-state pairs across two receiver "
            "specimens. This is a small commanded-source-state code-domain replication screen; "
            "it does not establish calibrated RF detection or sample-clock behavior."),
        "device_scope": {
            "boards": "A/B/C are the three baseline-fingerprinted ESP8266EX boards with 4 MiB flash",
            "selected_ports": selected_ports,
            "ports_are_locators": True,
            "unassigned_enumerated_ports": devices["unassigned_enumerated_ports"],
            "unassigned_ports_opened": False,
            "esp32_s3_operation": False,
            "pico_or_esp8285_operation": False,
        },
        "usb_identity_sha256_by_alias": identities,
        "identity_baseline_plan": baseline_ref,
        "preflight_collection_receipt": {
            "file": devices["collection_file"],
            "sha256": devices["collection_sha256"],
            "created_utc": devices["collection_created_utc"],
            "maximum_age_minutes": int(MAX_PREFLIGHT_AGE.total_seconds() // 60),
            "age_at_freeze_seconds": devices["collection_age_seconds"],
        },
        "preflight_receipts": {
            alias: {
                "file": board_receipts[alias]["file"],
                "sha256": board_receipts[alias]["sha256"],
                "created_utc": board_receipts[alias]["created_utc"],
            }
            for alias in "ABC"
        },
        "implementation_file_sha256": implementation_hashes,
        "artifacts": artifacts,
        "receiver_profiles_during_run": receiver_profiles,
        "installation_order": ["A", "C"],
        "capture_profile": {
            "source_pll_offset_units": 0,
            "radio_off_after_each_capture": True,
            "ready_lease_ms": 1500,
            "sample_rate_hz_user_supplied": 40_000_000,
            "sample_rate_is_physical_measurement": False,
            "same_binary_and_settings_on_A_and_C": True,
        },
        "source_profile": {
            "board_alias": "B",
            "port_at_preflight": selected_ports["B"],
            "usb_identity_sha256": identities["B"],
            "preflight_receipt": {
                "file": board_receipts["B"]["file"],
                "sha256": board_receipts["B"]["sha256"],
            },
            "firmware": "sdr8266-tx-fixed-2412",
            "version": "0.1.18",
            "cpu_mhz": source["firmware"]["cpu_mhz"],
            "serial_baud": source["host_serial"]["baud"],
            "channel": 1,
            "nominal_channel_center_mhz": 2412,
            "tone_k": 0,
            "apwr_code": 32,
            "ask_code": 63,
            "pll_offset_units": 0,
            "bounded_event": "one operator-commanded RAWBURST_WINDOW per active capture",
            "commanded_gate_pulse_ms": COMMANDED_TX_PULSE_MS,
            "sdk_timer_gate_deadline_ms": TX_SDK_TIMER_GATE_DEADLINE_MS,
            "duration_scope": TX_DURATION_SCOPE,
            "maximum_bounded_events": MAX_TX_EVENTS,
            "start_disabled": True,
            "absolute_rf_output_calibrated": False,
            "preflight_state": "stopped, centered, radio off, gate off",
        },
        "controls": {
            "matched_pair": (
                "two adjacent captures on one receiver with the same firmware/settings; "
                "one bounded-active source state and one verified source-off state"),
            "receiver_order": "A then C, followed by C then A across the four pair blocks",
            "pair_order": (
                "A-P1 active-first, C-P1 off-first, C-P2 active-first, A-P2 off-first"),
            "source_off": (
                "Board B must report radio off before each control; ambient RF is not measured"),
            "timing_limit": (
                "host GO-admission timing is a safety margin only; it is not a shared RF/sample clock "
                "and does not prove exact source/capture overlap"),
        },
        "randomization": {
            "captures": 8,
            "matched_pairs": 4,
            "bounded_active_events": MAX_TX_EVENTS,
            "schedule_is_fixed": True,
            "method": (
                "fixed receiver crossover A-P1, C-P1, C-P2, A-P2; one active-first and "
                "one off-first pair per receiver"),
        },
        "fixed_analysis": _analysis_gates(),
        "schedule": schedule,
        "restoration": {
            "A": {
                "artifact": artifacts["restore_A"],
                "restore_to": "rawburst 0.1.3 / 80 MHz / 115200 baud",
                "verification": "exact app-image write verification/readback and profile check",
            },
            "C": {
                "artifact": artifacts["restore_C"],
                "restore_to": "rawburst 0.1.5 / 160 MHz / 460800 baud",
                "verification": "exact app-image write verification/readback and profile check",
            },
            "B": {
                "action": "do not flash; ESTOP/status, gate-off and radio-off checks",
                "profile": "TX 0.1.18 retained centered/stopped",
            },
            "all_board_final_state": "A/B/C status verified radio-off; receivers centered",
            "scope": "app-image restoration only; not a full-flash backup or restore",
        },
        "stop_criteria": [
            "before any flash, stop if plan, fresh preflight, source manifest, image, build receipt, linked map, or restoration artifact differs",
            "stop before any device command if a port-to-fingerprint mapping changes or any board identity/profile differs",
            "stop on any RAW32 READY/token/lease, prefill, count, CRC/hash, guard/outside, unwritten, overrun, or radio-off failure",
            "stop on any TX gate/admission/active readback failure, admission margin below 10000 us, stop/shutdown failure, or source-off status failure",
            "stop on the first failed capture; do not retry, replace, or reorder a row",
            "after any runner outcome or interruption, attempt exact A and C app-image restoration and verify A/B/C radio-off",
            "keep all S3, Pico/ESP8285, and unassigned endpoints unopened",
        ],
        "interpretation_boundary": (
            "PASS supports only separate repeatable differences in finite decoded code statistics "
            "on both receiver specimens under the requested settings. It does not establish source RF "
            "output, exact RF/capture overlap, ambient-RF absence, calibrated carrier/sample rate, "
            "generic complex-I/Q semantics, sensitivity, spectrum, power, or compliance."),
        "outputs": _output_paths(
            root, _parse_utc(collection["created_utc"], "preflight timestamp"),
            devices["collection_sha256"]),
    }
    return plan


def validate_plan(
        plan_path: Path, plan: dict[str, Any], *, live: bool = False,
        repo_root: Path = ROOT) -> tuple[dict[str, str], dict[str, str]]:
    """Revalidate a frozen v2 plan and optionally recheck live USB identities.

    Receipt and artifact hashes are recomputed from their repository paths.
    The expected plan is rebuilt at its frozen creation timestamp, so the
    preflight freshness decision is checked as it stood when the plan was
    frozen. ``live=True`` additionally verifies each port still maps to its
    planned fingerprint immediately before hardware use.
    """
    root = Path(repo_root).resolve()
    if not isinstance(plan, dict):
        raise ValueError("preregistration must be a JSON object")
    path = Path(plan_path).resolve()
    plan_relative = _relative(root, path, "preregistration")
    if not path.is_file():
        raise ValueError("preregistration file is missing")
    on_disk = _strict_json(path, "preregistration")
    if on_disk != plan:
        raise ValueError("in-memory plan differs from the frozen preregistration file")
    if plan.get("schema") != SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("v2 tools require a frozen NOT-RUN preregistration")

    created = _parse_utc(plan.get("created_utc"), "preregistration creation timestamp")
    preflight_reference = plan.get("preflight_collection_receipt")
    if not isinstance(preflight_reference, dict):
        raise ValueError("plan does not bind a status-only preflight collection")
    collection_path = _rooted_file(
        root, preflight_reference.get("file", ""), "preflight collection")
    preflight_dir = collection_path.parent

    # Rebuilding compares the whole canonical plan: fixed schedule and gates,
    # three status receipts and identities, image/build/map data, all source
    # hashes, restoration identities, and the unique output path.
    expected = build_plan(preflight_dir, now_utc=created, repo_root=root)
    if expected != plan:
        raise ValueError("frozen plan differs from current preflight, sources, artifacts or fixed design")
    expected_plan_path = (root / expected["outputs"]["preregistration"]).resolve()
    if path != expected_plan_path or plan_relative != expected_plan_path.relative_to(root).as_posix():
        raise ValueError("preregistration path differs from its unique v2 evidence output root")

    ports = dict(expected["device_scope"]["selected_ports"])
    identities = dict(expected["usb_identity_sha256_by_alias"])
    if live:
        # This operation only checks current OS USB metadata against the
        # privacy-preserving fingerprints; it does not open a serial port.
        from sdr8266.serialbench import validate_candidate_fingerprint

        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports, identities


def write_plan(
        output: Path, preflight_dir: Path, *, now_utc: datetime | None = None,
        repo_root: Path = ROOT) -> dict[str, Any]:
    """Build and write a new plan at its preflight-bound unique evidence path."""
    root = Path(repo_root).resolve()
    output_path = Path(output).resolve()
    try:
        output_path.relative_to(root)
    except ValueError as exc:
        raise ValueError("preregistration output must remain inside the repository") from exc
    plan = build_plan(preflight_dir, now_utc=now_utc, repo_root=root)
    expected_output = (root / plan["outputs"]["preregistration"]).resolve()
    if output_path != expected_output:
        raise ValueError("output must be the unique preregistration path bound by the v2 evidence root")
    run_root = (root / plan["outputs"]["root"]).resolve()
    try:
        run_root.relative_to(root)
    except ValueError as exc:
        raise ValueError("v2 output root resolves outside the repository") from exc
    if run_root.exists():
        raise FileExistsError(f"refusing to reuse an existing v2 evidence root: {run_root}")
    run_root.mkdir(parents=True)
    try:
        with output_path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    except BaseException:
        # Do not recursively remove partial evidence. The unique directory is
        # left in place as an incomplete plan-write checkpoint for inspection.
        raise
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True,
                        help="fresh status-only preflight directory under the v2 evidence tree")
    parser.add_argument("--output", type=Path, required=True,
                        help="must equal the unique output path derived from this preflight")
    args = parser.parse_args()
    try:
        plan = write_plan(args.output, args.preflight_dir)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": "PASS",
        "schema": plan["schema"],
        "captures": len(plan["schedule"]),
        "active_events": plan["randomization"]["bounded_active_events"],
        "output_root": plan["outputs"]["root"],
        "preflight_sha256": plan["preflight_collection_receipt"]["sha256"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
