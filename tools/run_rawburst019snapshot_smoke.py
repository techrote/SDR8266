#!/usr/bin/env python3
"""Run one controlled-source RAWBURST snapshot capture and restore A.

The default ``snapshot`` profile writes the pinned snapshot.1 image to Board A;
``--profile lifecycle`` and ``--profile lifecycle-v2`` select separately pinned
lifecycle candidates. All profiles start at most one bounded Board B capture-
window event, request one 1024-word RAW32 record with prefill 5AA, and restore
Board A's exact 0.1.3 app image after any candidate install attempt. Use
``--restore-only`` to resume
a receipt whose durable ``restore_required`` flag is still true. The required
command-line opt-in makes the custom source action explicit.

The source is the existing fixed 30 ms, channel-1 / nominal 2412 MHz Board B
RAWBURST_WINDOW. The runner requires live gate readback before its single GO,
then verifies source shutdown before receiving the bulk payload. Capture bytes
remain opaque and are never decoded or interpreted. The lifecycle profile adds
strictly gated observations at 10 ms and 100 ms after the target's
``radioOff()`` return. A passing lifecycle gate supports observed value
stability at those read points; it does not identify the source-register writer
stop mechanism, establish sample semantics or exact RF/sample overlap, exclude
transient changes between reads, calibrate RF/sample rate, or measure RF output.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from types import ModuleType
from typing import Any, Callable, Mapping
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import rawburst_capture, serialbench, txcontrol  # noqa: E402
from sdr8266.rawburst019snapshot import (  # noqa: E402
    SnapshotCapture,
    LIFECYCLE_END_FIELDS,
    parse_capture_frame,
    parse_ready_line,
)


SCHEMA = "sdr8266-rawburst019snapshot-smoke/1"
RECEIPT_NAME = "run-receipt.json"
CAPTURE_COUNT = 1024
PREFILL_TOKEN = "5AA"
BAUD = 115200
MAX_HOST_READY_TO_GO_MS = 500
SERIAL_TIMEOUT_S = 8.0

TARGET_IMAGE_REL = Path(
    "dist/rawburst019snapshot/"
    "sdr8266-rx-rawburst-0.1.9-snapshot.1.bin"
)
TARGET_IMAGE_SHA256 = "C7C46B4B25A41032EFF8C5AF034C39D20B271337BA34C781E6F613D92AF28C4E"
TARGET_IMAGE_BYTES = 288_288
TARGET_CHECKSUM_REL = Path(
    "dist/rawburst019snapshot/"
    "sdr8266-rx-rawburst-0.1.9-snapshot.1.bin.sha256"
)
TARGET_CHECKSUM_SHA256 = "FD0ECC5639AA577138FE72A0B81C9BFFEA2923BA7B788A151DE0EDDD67133C5A"
TARGET_BUILD_RECEIPT_REL = Path("specimens/rawburst019snapshot/qualification-build-receipt.json")
TARGET_BUILD_RECEIPT_SHA256 = "282718E3B9F47EF259992541330F0DF7F55E68DC3BEE0C512C1C1CD992387795"
TARGET_BUILD_TOOL_SHA256 = "5230C74F926A99026544493C05F1819790B5871F8A255A57E5A57EFACAF4B66A"
TARGET_MAP_REL = Path("specimens/rawburst019snapshot/qualification-map.json")
TARGET_MAP_SHA256 = "C8E33201794A20BE3D03CE036A58931804A1E6308CB17E2F40BF3FD374EAA96C"
TARGET_ELF_SHA256 = "DC69E70CD98677227CB4E12EDFB69AEF6A95560854229F2C60E46378508FDDAE"
TARGET_VERSION = "0.1.9-snapshot.1"
TARGET_SOURCE_REL = Path("specimens/rawburst019snapshot/src/main.cpp")
TARGET_SOURCE_SHA256 = "90FF684C73889CE1ACE7D8E86850D2665FBA8E7441B21EA00327234FB3DDECA6"
TARGET_PLATFORMIO_REL = Path("specimens/rawburst019snapshot/platformio.ini")
TARGET_PLATFORMIO_SHA256 = "412DA5CA454336D93186962231EBC1D5FA5B734C97F5F9924022D2FE2E73D618"

LIFECYCLE_SCHEMA = "sdr8266-rawburst019snapshot-lifecycle-smoke/1"
LIFECYCLE_VERSION = "0.1.9-snapshot-lifecycle.1"
LIFECYCLE_IMAGE_REL = Path(
    "specimens/rawburst019snapshot_lifecycle/dist/"
    "sdr8266-rx-rawburst-0.1.9-snapshot-lifecycle.1.bin"
)
LIFECYCLE_IMAGE_SHA256 = "FC4B056965DC9D07BCA51F9159B51CC287377A8BB9121AF8A3140061D9DB9B81"
LIFECYCLE_IMAGE_BYTES = 289_936
LIFECYCLE_CHECKSUM_REL = Path(
    "specimens/rawburst019snapshot_lifecycle/dist/"
    "sdr8266-rx-rawburst-0.1.9-snapshot-lifecycle.1.bin.sha256"
)
LIFECYCLE_CHECKSUM_SHA256 = "37588D75FED8618AC08FBBB717751A973BDD90FEE1755ADE56F044EBE3526444"
LIFECYCLE_BUILD_RECEIPT_REL = Path(
    "specimens/rawburst019snapshot_lifecycle/qualification-build-receipt.json"
)
LIFECYCLE_BUILD_RECEIPT_SHA256 = "2F9D9BE125A843FDC1F2CABC82AF5877F40151FE9B3687BA98E34CE87B35F9B0"
LIFECYCLE_MAP_REL = Path("specimens/rawburst019snapshot_lifecycle/qualification-map.json")
LIFECYCLE_MAP_SHA256 = "73757452DE21FE752BCF1AA93B6CEF3E0CDC8B4EA0436927434359188CE37E67"
LIFECYCLE_ELF_SHA256 = "0E372F9189689BD983B6B22F27A4FBD5BB109DE4916BEC76B7E797E18E906F50"
LIFECYCLE_SOURCE_REL = Path("specimens/rawburst019snapshot_lifecycle/src/main.cpp")
LIFECYCLE_SOURCE_SHA256 = "3F0FF7AA1531DEB29CB95509AA26C7D06F361627189B4168B70A1CA3532E83CD"
LIFECYCLE_PLATFORMIO_REL = Path("specimens/rawburst019snapshot_lifecycle/platformio.ini")
LIFECYCLE_PLATFORMIO_SHA256 = "1A49DF365C6FACF98EB47BC11BC7F41DFC1CA90FDA90704D012F76567C1F9CEB"
LIFECYCLE_GATE_REL = Path("specimens/rawburst019snapshot_lifecycle/lifecycle_gate.py")
LIFECYCLE_GATE_SHA256 = "24B51BA8F241966454C329B2CAFB0C0AD338C9F0C9B340BDD65E9E0303439B8C"
LIFECYCLE_TEST_REL = Path(
    "specimens/rawburst019snapshot_lifecycle/tests/test_lifecycle_diagnostic.py"
)
LIFECYCLE_TEST_SHA256 = "911404598B3BFBD9FEA99E86DFEA309BB1C28C5C6A884F6ADA3A853EBD8AF0DB"
LIFECYCLE_QUALIFIER_REL = Path("specimens/rawburst019snapshot_lifecycle/qualify.py")
LIFECYCLE_QUALIFIER_SHA256 = "44732F035A1FA1EFC6064B48826D48D79E2C6E54DDD527191ADAC12B0C2675C5"
LIFECYCLE_MAP_TOOL_SHA256 = "FCC17593382489649F65C21F598B3D20E9253F0EB93F28A58A48267E5D400A72"
LIFECYCLE_BASE_SOURCE_SHA256 = TARGET_SOURCE_SHA256

LIFECYCLE_V2_SCHEMA = "sdr8266-rawburst019snapshot-lifecycle-smoke/2"
LIFECYCLE_V2_VERSION = "0.1.9-snapshot-lifecycle.2"
LIFECYCLE_V2_IMAGE_REL = Path(
    "specimens/rawburst019snapshot_lifecycle_v2/dist/"
    "sdr8266-rx-rawburst-0.1.9-snapshot-lifecycle.2.bin"
)
LIFECYCLE_V2_IMAGE_SHA256 = "DFB331E3FD66B225CE7ADD019C8338CC2B2CA516B518A33B56C003C1F1599982"
LIFECYCLE_V2_IMAGE_BYTES = 290_256
LIFECYCLE_V2_CHECKSUM_REL = Path(
    "specimens/rawburst019snapshot_lifecycle_v2/dist/"
    "sdr8266-rx-rawburst-0.1.9-snapshot-lifecycle.2.bin.sha256"
)
LIFECYCLE_V2_CHECKSUM_SHA256 = "3E9A0C7278170F5504C92EAED5B709652720CD694995974F31ACB82C2224A5A2"
LIFECYCLE_V2_BUILD_RECEIPT_REL = Path(
    "specimens/rawburst019snapshot_lifecycle_v2/qualification-build-receipt.json"
)
LIFECYCLE_V2_BUILD_RECEIPT_SHA256 = "E54A5AE50A8235C15BD027BA5EC9E5069FE25C1CB617618D1A26DAE9CA2E35F0"
LIFECYCLE_V2_MAP_REL = Path("specimens/rawburst019snapshot_lifecycle_v2/qualification-map.json")
LIFECYCLE_V2_MAP_SHA256 = "5456A786646ABC86727A3BB5D4E0A71D96B7C1E5DE14C4D46DBC0FB110EC477F"
LIFECYCLE_V2_ELF_SHA256 = "8DBA91B90BAF2C97B6262B960FC548B14E1699B41C0461AD18BC8A5F2739B78A"
LIFECYCLE_V2_SOURCE_REL = Path("specimens/rawburst019snapshot_lifecycle_v2/src/main.cpp")
LIFECYCLE_V2_SOURCE_SHA256 = "96B7EF469B60047F0F5276CD98093B8BF8ADB116827F9D4A6FD5A90E5BDCBFB9"
LIFECYCLE_V2_PLATFORMIO_REL = Path("specimens/rawburst019snapshot_lifecycle_v2/platformio.ini")
LIFECYCLE_V2_PLATFORMIO_SHA256 = "CAE90538D1ABA72D162C11C0EBE8EE6317B7F5F442A91F170841ACDB25FA628F"
LIFECYCLE_V2_GATE_REL = Path("specimens/rawburst019snapshot_lifecycle_v2/lifecycle_gate.py")
LIFECYCLE_V2_GATE_SHA256 = "F7E5CB3E45E85B433BE2616FECD2BE4B5EF780964D27F6C2C609FE90DB2E0ED1"
LIFECYCLE_V2_TEST_REL = Path(
    "specimens/rawburst019snapshot_lifecycle_v2/tests/test_lifecycle_diagnostic.py"
)
LIFECYCLE_V2_TEST_SHA256 = "B846F0D48AE538C0FF067106AD8AD208AAF85948B2AB7971407581B5A791F93C"
LIFECYCLE_V2_QUALIFIER_REL = Path("specimens/rawburst019snapshot_lifecycle_v2/qualify.py")
LIFECYCLE_V2_QUALIFIER_SHA256 = "F4630ABF9984BB51F46C74736BAEB0FE45ABD02E2CFF504F2A8EAB27C4E630F1"

RESTORE_IMAGE_REL = Path("dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin")
RESTORE_IMAGE_SHA256 = "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"
RESTORE_IMAGE_BYTES = 284_304
RESTORE_BUILD_RECEIPT_REL = Path("evidence/build/rx-rawburst-0.1.3.json")
RESTORE_BUILD_RECEIPT_SHA256 = "56CCCD258D2ABBC46B7F40CE4E2794106E0291991F7B41485FBBA891D16E6F62"


class SmokeError(RuntimeError):
    """A fail-closed smoke precondition or physical operation failed."""


@dataclass(frozen=True)
class DeviceMap:
    ports: Mapping[str, str]
    identities: Mapping[str, str]


@dataclass(frozen=True)
class CaptureExchange:
    ready_line: bytes
    frame: bytes
    ready_to_go_ms: float
    source_control: Mapping[str, Any]


@dataclass(frozen=True)
class TargetProfile:
    name: str
    version: str
    schema: str
    claim_class: str
    image_rel: Path
    image_sha256: str
    image_bytes: int
    checksum_rel: Path
    checksum_sha256: str
    build_receipt_rel: Path
    build_receipt_sha256: str
    map_rel: Path
    map_sha256: str
    elf_sha256: str
    source_rel: Path
    source_sha256: str
    platformio_rel: Path
    platformio_sha256: str
    lifecycle: bool = False
    candidate_id: str | None = None
    build_schema: str | None = None
    lifecycle_gate_rel: Path | None = None
    lifecycle_gate_sha256: str | None = None
    lifecycle_test_rel: Path | None = None
    lifecycle_test_sha256: str | None = None
    qualifier_rel: Path | None = None
    qualifier_sha256: str | None = None
    baseline_source_sha256: str | None = None
    timing_physical_status: str | None = None


SNAPSHOT_PROFILE = TargetProfile(
    name="snapshot", version=TARGET_VERSION, schema=SCHEMA,
    claim_class="PHYSICAL-CONTROLLED-SOURCE-SNAPSHOT-SMOKE",
    image_rel=TARGET_IMAGE_REL, image_sha256=TARGET_IMAGE_SHA256,
    image_bytes=TARGET_IMAGE_BYTES, checksum_rel=TARGET_CHECKSUM_REL,
    checksum_sha256=TARGET_CHECKSUM_SHA256,
    build_receipt_rel=TARGET_BUILD_RECEIPT_REL,
    build_receipt_sha256=TARGET_BUILD_RECEIPT_SHA256,
    map_rel=TARGET_MAP_REL, map_sha256=TARGET_MAP_SHA256,
    elf_sha256=TARGET_ELF_SHA256, source_rel=TARGET_SOURCE_REL,
    source_sha256=TARGET_SOURCE_SHA256,
    platformio_rel=TARGET_PLATFORMIO_REL,
    platformio_sha256=TARGET_PLATFORMIO_SHA256,
)
LIFECYCLE_PROFILE = TargetProfile(
    name="lifecycle", version=LIFECYCLE_VERSION, schema=LIFECYCLE_SCHEMA,
    claim_class="PHYSICAL-CONTROLLED-SOURCE-SNAPSHOT-LIFECYCLE-SMOKE",
    image_rel=LIFECYCLE_IMAGE_REL, image_sha256=LIFECYCLE_IMAGE_SHA256,
    image_bytes=LIFECYCLE_IMAGE_BYTES, checksum_rel=LIFECYCLE_CHECKSUM_REL,
    checksum_sha256=LIFECYCLE_CHECKSUM_SHA256,
    build_receipt_rel=LIFECYCLE_BUILD_RECEIPT_REL,
    build_receipt_sha256=LIFECYCLE_BUILD_RECEIPT_SHA256,
    map_rel=LIFECYCLE_MAP_REL, map_sha256=LIFECYCLE_MAP_SHA256,
    elf_sha256=LIFECYCLE_ELF_SHA256, source_rel=LIFECYCLE_SOURCE_REL,
    source_sha256=LIFECYCLE_SOURCE_SHA256,
    platformio_rel=LIFECYCLE_PLATFORMIO_REL,
    platformio_sha256=LIFECYCLE_PLATFORMIO_SHA256,
    lifecycle=True,
    candidate_id="rawburst019snapshot-lifecycle.1",
    build_schema="sdr8266-rawburst019snapshot-lifecycle-build/1",
    lifecycle_gate_rel=LIFECYCLE_GATE_REL,
    lifecycle_gate_sha256=LIFECYCLE_GATE_SHA256,
    lifecycle_test_rel=LIFECYCLE_TEST_REL,
    lifecycle_test_sha256=LIFECYCLE_TEST_SHA256,
    qualifier_rel=LIFECYCLE_QUALIFIER_REL,
    qualifier_sha256=LIFECYCLE_QUALIFIER_SHA256,
    baseline_source_sha256=LIFECYCLE_BASE_SOURCE_SHA256,
)
LIFECYCLE_V2_PROFILE = TargetProfile(
    name="lifecycle-v2", version=LIFECYCLE_V2_VERSION,
    schema=LIFECYCLE_V2_SCHEMA,
    claim_class="PHYSICAL-CONTROLLED-SOURCE-SNAPSHOT-LIFECYCLE-SMOKE",
    image_rel=LIFECYCLE_V2_IMAGE_REL,
    image_sha256=LIFECYCLE_V2_IMAGE_SHA256,
    image_bytes=LIFECYCLE_V2_IMAGE_BYTES,
    checksum_rel=LIFECYCLE_V2_CHECKSUM_REL,
    checksum_sha256=LIFECYCLE_V2_CHECKSUM_SHA256,
    build_receipt_rel=LIFECYCLE_V2_BUILD_RECEIPT_REL,
    build_receipt_sha256=LIFECYCLE_V2_BUILD_RECEIPT_SHA256,
    map_rel=LIFECYCLE_V2_MAP_REL,
    map_sha256=LIFECYCLE_V2_MAP_SHA256,
    elf_sha256=LIFECYCLE_V2_ELF_SHA256,
    source_rel=LIFECYCLE_V2_SOURCE_REL,
    source_sha256=LIFECYCLE_V2_SOURCE_SHA256,
    platformio_rel=LIFECYCLE_V2_PLATFORMIO_REL,
    platformio_sha256=LIFECYCLE_V2_PLATFORMIO_SHA256,
    lifecycle=True,
    candidate_id="rawburst019snapshot-lifecycle.2",
    build_schema="sdr8266-rawburst019snapshot-lifecycle-build/2",
    lifecycle_gate_rel=LIFECYCLE_V2_GATE_REL,
    lifecycle_gate_sha256=LIFECYCLE_V2_GATE_SHA256,
    lifecycle_test_rel=LIFECYCLE_V2_TEST_REL,
    lifecycle_test_sha256=LIFECYCLE_V2_TEST_SHA256,
    qualifier_rel=LIFECYCLE_V2_QUALIFIER_REL,
    qualifier_sha256=LIFECYCLE_V2_QUALIFIER_SHA256,
    baseline_source_sha256=TARGET_SOURCE_SHA256,
    timing_physical_status="PHYSICAL-NOT-RUN",
)
TARGET_PROFILES = {
    profile.name: profile
    for profile in (SNAPSHOT_PROFILE, LIFECYCLE_PROFILE, LIFECYCLE_V2_PROFILE)
}


def _source_abort_passes(value: Mapping[str, Any]) -> bool:
    response = value.get("abort_stop_ack")
    return (
        isinstance(response, str) and
        rawburst_capture._shutdown_fields_passed(response) and
        value.get("radio_off_verified") is True
    )


def _source_finish_passes(value: Mapping[str, Any]) -> bool:
    firmware = value.get("final_firmware")
    return (
        isinstance(firmware, Mapping) and
        firmware.get("radio") == "off" and
        firmware.get("shutdown_checks_passed") is True and
        value.get("shutdown_checks_passed") is True
    )


class _StrictWriteSerial:
    """Reject partial one-shot commands without retrying them."""

    def __init__(self, serial_port: Any) -> None:
        self._serial_port = serial_port

    def __getattr__(self, name: str) -> Any:
        return getattr(self._serial_port, name)

    def write(self, data: bytes) -> int:
        written = self._serial_port.write(data)
        if written != len(data):
            raise IOError(f"short bounded-source serial write: {written}/{len(data)} bytes")
        return written


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _sha256_lf_text(path: Path) -> str:
    """Hash canonical LF text so Windows checkout translation is immaterial."""
    content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(content).hexdigest().upper()


def _repo_path(relative: Path) -> Path:
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise SmokeError(f"pinned repository path escapes checkout: {relative}")
    return path


def _write_json_durable(path: Path, value: dict[str, Any]) -> None:
    """Atomically replace a JSON checkpoint after flushing its bytes to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    encoded = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with temporary.open("wb") as stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _write_bytes_durable(path: Path, data: bytes) -> None:
    """Create immutable-by-convention evidence bytes and flush them to disk."""
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _extract_raw_payload(frame: bytes) -> bytes | None:
    """Best-effort payload extraction so malformed transfers remain inspectable."""
    newline = frame.find(b"\n")
    if newline < 0:
        return None
    try:
        fields = frame[:newline].rstrip(b"\r").decode("ascii").split(" ")
        if len(fields) != 5 or fields[0] != "RAW32DATA":
            return None
        count = int(fields[1], 10)
    except (UnicodeDecodeError, ValueError):
        return None
    if not 2 <= count <= 2048:
        return None
    start = newline + 1
    end = start + count * 4
    if end > len(frame):
        return None
    return frame[start:end]


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SmokeError(f"expected JSON object in {path}")
    return value


def _validate_lifecycle_artifacts(
        profile: TargetProfile = LIFECYCLE_PROFILE) -> dict[str, Any]:
    if (not profile.lifecycle or profile.lifecycle_gate_rel is None or
            profile.lifecycle_gate_sha256 is None or
            profile.lifecycle_test_rel is None or
            profile.lifecycle_test_sha256 is None or
            profile.qualifier_rel is None or profile.qualifier_sha256 is None or
            profile.candidate_id is None or profile.build_schema is None or
            profile.baseline_source_sha256 is None):
        raise ValueError("lifecycle profile is missing pinned candidate metadata")
    image = _repo_path(profile.image_rel)
    checksum = _repo_path(profile.checksum_rel)
    build_path = _repo_path(profile.build_receipt_rel)
    map_path = _repo_path(profile.map_rel)
    source = _repo_path(profile.source_rel)
    platformio = _repo_path(profile.platformio_rel)
    gate = _repo_path(profile.lifecycle_gate_rel)
    test = _repo_path(profile.lifecycle_test_rel)
    qualifier = _repo_path(profile.qualifier_rel)
    map_tool = _repo_path(Path("tools/qualify_rawburst_map.py"))
    restore_image = _repo_path(RESTORE_IMAGE_REL)
    restore_receipt = _repo_path(RESTORE_BUILD_RECEIPT_REL)

    for path, expected, label in (
        (image, profile.image_sha256, "lifecycle candidate image"),
        (build_path, profile.build_receipt_sha256, "lifecycle build receipt"),
        (map_path, profile.map_sha256, "lifecycle map receipt"),
        (source, profile.source_sha256, "lifecycle firmware source"),
        (platformio, profile.platformio_sha256, "lifecycle build configuration"),
        (gate, profile.lifecycle_gate_sha256, "lifecycle host gate"),
        (test, profile.lifecycle_test_sha256, "lifecycle focused test"),
        (qualifier, profile.qualifier_sha256, "lifecycle qualifier"),
        (map_tool, LIFECYCLE_MAP_TOOL_SHA256, "lifecycle map tool"),
        (restore_image, RESTORE_IMAGE_SHA256, "Board A restore image"),
        (restore_receipt, RESTORE_BUILD_RECEIPT_SHA256, "restore build receipt"),
    ):
        if not path.is_file() or _sha256(path) != expected:
            raise SmokeError(f"pinned {label} is missing or its SHA-256 changed")
    if (not checksum.is_file() or
            _sha256_lf_text(checksum) != profile.checksum_sha256):
        raise SmokeError("pinned lifecycle checksum sidecar is missing or its SHA-256 changed")
    if image.stat().st_size != profile.image_bytes:
        raise SmokeError("pinned lifecycle image length changed")
    if restore_image.stat().st_size != RESTORE_IMAGE_BYTES:
        raise SmokeError("pinned Board A restore image length changed")
    expected_checksum_text = f"{profile.image_sha256}  {profile.image_rel.name}\n"
    if checksum.read_text(encoding="ascii") != expected_checksum_text:
        raise SmokeError("pinned lifecycle checksum sidecar content changed")

    map_receipt = _load_json(map_path)
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("claim_class") != "TARGET-LAYOUT" or
            map_receipt.get("elf_sha256") != profile.elf_sha256 or
            not map_receipt.get("checks") or
            not all(map_receipt["checks"].values()) or
            map_receipt.get("scope") != (
                "Linked ELF placement only; does not prove runtime DMA behavior or physical capture safety."
            )):
        raise SmokeError("lifecycle linked-memory-map receipt does not match its pinned PASS artifact")

    build = _load_json(build_path)
    focused_tests = build.get("focused_tests")
    if (build.get("schema") != profile.build_schema or
            build.get("result") != "PASS" or
            build.get("claim_class") != "TARGET-BUILD" or
            build.get("candidate") != profile.candidate_id or
            build.get("physical_status") != "NOT-RUN" or
            (profile.timing_physical_status is not None and
             build.get("timing_physical_status") != profile.timing_physical_status) or
            build.get("source_worktree_clean") is not True or
            build.get("source_worktree_status") != "" or
            build.get("snapshot1_baseline_source_sha256") != profile.baseline_source_sha256 or
            build.get("candidate_source_file") != profile.source_rel.as_posix() or
            build.get("candidate_source_sha256") != profile.source_sha256 or
            build.get("platformio_config_file") != profile.platformio_rel.as_posix() or
            build.get("platformio_config_sha256") != profile.platformio_sha256 or
            build.get("host_gate_file") != profile.lifecycle_gate_rel.as_posix() or
            build.get("host_gate_sha256") != profile.lifecycle_gate_sha256 or
            build.get("focused_test_file") != profile.lifecycle_test_rel.as_posix() or
            build.get("focused_test_sha256") != profile.lifecycle_test_sha256 or
            build.get("qualifier_file") != profile.qualifier_rel.as_posix() or
            build.get("qualifier_sha256") != profile.qualifier_sha256 or
            build.get("map_tool_file") != Path("tools/qualify_rawburst_map.py").as_posix() or
            build.get("map_tool_sha256") != LIFECYCLE_MAP_TOOL_SHA256 or
            build.get("image_file") != profile.image_rel.as_posix() or
            build.get("image_sha256") != profile.image_sha256 or
            build.get("image_bytes") != profile.image_bytes or
            build.get("checksum_file_sha256") != profile.checksum_sha256 or
            build.get("map_file") != profile.map_rel.as_posix() or
            build.get("map_sha256") != profile.map_sha256 or
            build.get("elf_sha256") != profile.elf_sha256 or
            build.get("map_result") != "PASS" or
            not isinstance(focused_tests, dict) or
            focused_tests.get("result") != "PASS" or
            not isinstance(focused_tests.get("count"), int) or
            focused_tests.get("count", 0) < 1):
        raise SmokeError("lifecycle build receipt does not bind the exact clean-source image and map")

    restore_build = _load_json(restore_receipt)
    if (restore_build.get("result") != "PASS" or
            restore_build.get("sha256") != RESTORE_IMAGE_SHA256 or
            restore_build.get("bytes") != RESTORE_IMAGE_BYTES or
            restore_build.get("specimen") != "rx-rawburst-0.1.3"):
        raise SmokeError("Board A restoration build receipt differs from its pinned image")

    return {
        "target_profile": profile.name,
        "target_version": profile.version,
        "target_image_file": profile.image_rel.as_posix(),
        "target_image_sha256": profile.image_sha256,
        "target_image_bytes": profile.image_bytes,
        "target_checksum_file": profile.checksum_rel.as_posix(),
        "target_checksum_sha256": profile.checksum_sha256,
        "target_build_receipt_file": profile.build_receipt_rel.as_posix(),
        "target_build_receipt_sha256": profile.build_receipt_sha256,
        "target_source_file": profile.source_rel.as_posix(),
        "target_source_sha256": profile.source_sha256,
        "target_platformio_file": profile.platformio_rel.as_posix(),
        "target_platformio_sha256": profile.platformio_sha256,
        "target_lifecycle_gate_file": profile.lifecycle_gate_rel.as_posix(),
        "target_lifecycle_gate_sha256": profile.lifecycle_gate_sha256,
        "target_lifecycle_test_file": profile.lifecycle_test_rel.as_posix(),
        "target_lifecycle_test_sha256": profile.lifecycle_test_sha256,
        "target_qualifier_sha256": profile.qualifier_sha256,
        "target_map_file": profile.map_rel.as_posix(),
        "target_map_sha256": profile.map_sha256,
        "target_elf_sha256": profile.elf_sha256,
        "target_map_result": map_receipt["result"],
        "restore_image_file": RESTORE_IMAGE_REL.as_posix(),
        "restore_image_sha256": RESTORE_IMAGE_SHA256,
        "restore_image_bytes": RESTORE_IMAGE_BYTES,
        "restore_build_receipt_file": RESTORE_BUILD_RECEIPT_REL.as_posix(),
        "restore_build_receipt_sha256": RESTORE_BUILD_RECEIPT_SHA256,
    }


def _validate_artifacts(profile: TargetProfile | None = None) -> dict[str, Any]:
    if profile is not None:
        if not profile.lifecycle:
            raise ValueError("only the explicit lifecycle profile may use profile-specific artifacts")
        return _validate_lifecycle_artifacts(profile)
    target_image = _repo_path(TARGET_IMAGE_REL)
    target_map = _repo_path(TARGET_MAP_REL)
    target_source = _repo_path(TARGET_SOURCE_REL)
    target_platformio = _repo_path(TARGET_PLATFORMIO_REL)
    target_checksum = _repo_path(TARGET_CHECKSUM_REL)
    target_build_receipt = _repo_path(TARGET_BUILD_RECEIPT_REL)
    restore_image = _repo_path(RESTORE_IMAGE_REL)
    restore_receipt = _repo_path(RESTORE_BUILD_RECEIPT_REL)
    for path, expected, label in (
        (target_image, TARGET_IMAGE_SHA256, "snapshot image"),
        (target_map, TARGET_MAP_SHA256, "snapshot map receipt"),
        (target_source, TARGET_SOURCE_SHA256, "snapshot firmware source"),
        (target_platformio, TARGET_PLATFORMIO_SHA256, "snapshot build configuration"),
        (target_checksum, TARGET_CHECKSUM_SHA256, "snapshot checksum sidecar"),
        (target_build_receipt, TARGET_BUILD_RECEIPT_SHA256, "snapshot build receipt"),
        (restore_image, RESTORE_IMAGE_SHA256, "Board A restore image"),
        (restore_receipt, RESTORE_BUILD_RECEIPT_SHA256, "restore build receipt"),
    ):
        if not path.is_file() or _sha256(path) != expected:
            raise SmokeError(f"pinned {label} is missing or its SHA-256 changed")
    if target_image.stat().st_size != TARGET_IMAGE_BYTES:
        raise SmokeError("pinned snapshot image length changed")
    expected_checksum_text = f"{TARGET_IMAGE_SHA256}  {TARGET_IMAGE_REL.name}\n"
    if target_checksum.read_text(encoding="ascii") != expected_checksum_text:
        raise SmokeError("pinned snapshot checksum sidecar content changed")
    if restore_image.stat().st_size != RESTORE_IMAGE_BYTES:
        raise SmokeError("pinned Board A restore image length changed")

    map_receipt = _load_json(target_map)
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("claim_class") != "TARGET-LAYOUT" or
            map_receipt.get("elf_sha256") != TARGET_ELF_SHA256 or
            map_receipt.get("scope") != (
                "Linked ELF placement only; does not prove runtime DMA behavior or physical capture safety."
            )):
        raise SmokeError("snapshot linked-memory-map receipt does not match the pinned PASS artifact")
    build_receipt = _load_json(target_build_receipt)
    if (build_receipt.get("schema") != "sdr8266-rawburst019snapshot-build-receipt/1" or
            build_receipt.get("result") != "PASS" or
            build_receipt.get("claim_class") != "TARGET-BUILD" or
            build_receipt.get("specimen") != "rawburst019snapshot-0.1.9-snapshot.1" or
            build_receipt.get("source_worktree_clean") is not True or
            build_receipt.get("source_worktree_status") != "" or
            build_receipt.get("source_sha256") != TARGET_SOURCE_SHA256 or
            build_receipt.get("platformio_sha256") != TARGET_PLATFORMIO_SHA256 or
            build_receipt.get("build_receipt_tool_sha256") != TARGET_BUILD_TOOL_SHA256 or
            build_receipt.get("sha256") != TARGET_IMAGE_SHA256 or
            build_receipt.get("bytes") != TARGET_IMAGE_BYTES or
            build_receipt.get("image_file") != TARGET_IMAGE_REL.as_posix() or
            build_receipt.get("checksum_file_sha256") != TARGET_CHECKSUM_SHA256 or
            build_receipt.get("linked_map_receipt_sha256") != TARGET_MAP_SHA256 or
            build_receipt.get("linked_map_elf_sha256") != TARGET_ELF_SHA256 or
            build_receipt.get("linked_map_result") != "PASS" or
            build_receipt.get("image_header_and_checksum") != "PASS" or
            build_receipt.get("focused_tests", {}).get("result") != "PASS"):
        raise SmokeError("snapshot build receipt does not bind the exact clean-source image and map")
    restore_build = _load_json(restore_receipt)
    if (restore_build.get("result") != "PASS" or
            restore_build.get("sha256") != RESTORE_IMAGE_SHA256 or
            restore_build.get("bytes") != RESTORE_IMAGE_BYTES or
            restore_build.get("specimen") != "rx-rawburst-0.1.3"):
        raise SmokeError("Board A restoration build receipt differs from its pinned image")
    return {
        "target_image_file": TARGET_IMAGE_REL.as_posix(),
        "target_image_sha256": TARGET_IMAGE_SHA256,
        "target_image_bytes": TARGET_IMAGE_BYTES,
        "target_checksum_file": TARGET_CHECKSUM_REL.as_posix(),
        "target_checksum_sha256": TARGET_CHECKSUM_SHA256,
        "target_build_receipt_file": TARGET_BUILD_RECEIPT_REL.as_posix(),
        "target_build_receipt_sha256": TARGET_BUILD_RECEIPT_SHA256,
        "target_version": TARGET_VERSION,
        "target_source_file": TARGET_SOURCE_REL.as_posix(),
        "target_source_sha256": TARGET_SOURCE_SHA256,
        "target_platformio_file": TARGET_PLATFORMIO_REL.as_posix(),
        "target_platformio_sha256": TARGET_PLATFORMIO_SHA256,
        "target_map_file": TARGET_MAP_REL.as_posix(),
        "target_map_sha256": TARGET_MAP_SHA256,
        "target_elf_sha256": TARGET_ELF_SHA256,
        "target_map_result": map_receipt["result"],
        "restore_image_file": RESTORE_IMAGE_REL.as_posix(),
        "restore_image_sha256": RESTORE_IMAGE_SHA256,
        "restore_image_bytes": RESTORE_IMAGE_BYTES,
        "restore_build_receipt_file": RESTORE_BUILD_RECEIPT_REL.as_posix(),
        "restore_build_receipt_sha256": RESTORE_BUILD_RECEIPT_SHA256,
    }


def _validate_device_map(ports: Mapping[str, str], identities: Mapping[str, str]) -> None:
    if set(ports) != set("ABC") or set(identities) != set("ABC"):
        raise ValueError("explicit ports and USB endpoint fingerprints are required for Boards A, B and C")
    if any(not isinstance(ports[alias], str) or not ports[alias] for alias in "ABC"):
        raise ValueError("all board ports must be non-empty explicit locators")
    if len({str(ports[alias]).casefold() for alias in "ABC"}) != 3:
        raise ValueError("Boards A, B and C must use distinct ports")
    if any(not re.fullmatch(r"[0-9A-Fa-f]{64}", str(identities[alias])) for alias in "ABC"):
        raise ValueError("all boards require explicit 64-hex USB endpoint fingerprints")
    if len({str(identities[alias]).upper() for alias in "ABC"}) != 3:
        raise ValueError("Boards A, B and C require three distinct USB endpoint fingerprints")


def _serial_baud_problem(info: Mapping[str, Any], *, alias: str,
                         version: str, host_baud: int) -> str | None:
    if "serial_baud" in info:
        if info.get("serial_baud") != host_baud:
            return (f"Board {alias} INFO serial_baud={info.get('serial_baud')!r}, "
                    f"expected {host_baud!r}")
        return None
    # RAWBURST 0.1.3 does not report its UART baud in INFO. For this known
    # legacy Board A profile, the selected host-side 115200 setting is the
    # baud evidence; do not invent an INFO field that the target never emits.
    if alias == "A" and version == "0.1.3" and host_baud == BAUD:
        return None
    return f"Board {alias} INFO omits serial_baud at host baud {host_baud}"


def _profile_problem(info: Mapping[str, Any], *, alias: str,
                     version: str, cpu_mhz: int, baud: int) -> str | None:
    expected = {
        "firmware": "sdr8266-rawburst", "version": version,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": cpu_mhz,
        "radio": "off", "channel": 0, "rx_pll_offset_units": 0,
        "map_safe": True,
    }
    for name, value in expected.items():
        if info.get(name) != value:
            return f"Board {alias} INFO {name}={info.get(name)!r}, expected {value!r}"
    baud_problem = _serial_baud_problem(
        info, alias=alias, version=version, host_baud=baud)
    if baud_problem:
        return baud_problem
    if info.get("rx_pll_offset_readback_available") is not False:
        return f"Board {alias} INFO does not identify PLL offset readback honestly"
    return None


def _target_profile_problem(info: Mapping[str, Any], *,
                            target_version: str = TARGET_VERSION) -> str | None:
    expected = {
        "firmware": "sdr8266-rawburst", "version": target_version,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": 80, "serial_baud": BAUD, "radio": "off",
        "channel": 0, "rx_pll_offset_units": 0, "map_safe": True,
        "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
        "raw32_prepare_go": True,
        "raw32_prefill_patterns": "5AA,A55", "raw32_prefill_echo": True,
        "raw32_prefill_readback": True,
    }
    for name, value in expected.items():
        if info.get(name) != value:
            return f"candidate INFO {name}={info.get(name)!r}, expected {value!r}"
    return None


def _receiver_off_identity_problem(info: Mapping[str, Any], *, alias: str,
                                   version: str, host_baud: int) -> str | None:
    """Admit OFF only for a known rawburst build, including an active RX state."""
    expected_profile = {
        "0.1.3": (80, BAUD),
        "0.1.5": (160, 460800),
        TARGET_VERSION: (80, BAUD),
        LIFECYCLE_VERSION: (80, BAUD),
        LIFECYCLE_V2_VERSION: (80, BAUD),
    }
    cpu_mhz, expected_baud = expected_profile[version]
    if host_baud != expected_baud:
        return (f"Board {alias} selected host baud {host_baud!r}, "
                f"expected {expected_baud!r} for RAWBURST {version}")
    for name, expected in {
        "firmware": "sdr8266-rawburst", "version": version,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": cpu_mhz,
        "map_safe": True, "encoding": "CAP20-LSB20-S10",
    }.items():
        if info.get(name) != expected:
            return f"Board {alias} INFO {name}={info.get(name)!r}, expected {expected!r}"
    baud_problem = _serial_baud_problem(
        info, alias=alias, version=version, host_baud=host_baud)
    if baud_problem:
        return baud_problem
    if info.get("radio") not in {"off", "rx-idle"}:
        return f"Board {alias} radio state {info.get('radio')!r} is not a known receiver state"
    offset = info.get("rx_pll_offset_units")
    if not isinstance(offset, int) or isinstance(offset, bool) or not -12 <= offset <= 12:
        return f"Board {alias} PLL offset is outside the reviewed receiver bound"
    if info.get("rx_pll_offset_readback_available") is not False:
        return f"Board {alias} does not identify PLL offset readback honestly"
    return None


def _source_problem(status: Mapping[str, Any]) -> str | None:
    info = status.get("firmware", {})
    capabilities = set(str(info.get("capabilities", "")).split(","))
    if (status.get("result") != "PASS" or
            info.get("firmware") != "sdr8266-tx-fixed-2412" or
            info.get("version") != "0.1.18" or
            info.get("chip") != "ESP8266EX" or
            info.get("flash_bytes") != 4_194_304 or
            info.get("radio") != "off" or
            info.get("channel") != 0 or
            info.get("tx_pll_offset_units") != 0 or
            info.get("center_mhz") != 0 or
            info.get("tone_gate_off_readback") is not True or
            info.get("tx_clock_readback") is not False or
            info.get("wifi_off_readback") is not True or
            info.get("shutdown_checks_passed") is not True or
            "rawburst-window" not in capabilities or
            status.get("radio_off_verified") is not True or
            status.get("shutdown_checks_passed") is not True):
        return "Board B is not the known stopped TX 0.1.18 profile"
    return None


class HardwareOps:
    """Mockable boundary around USB checks, serial sessions and esptool."""

    def __init__(self) -> None:
        self.target_version = TARGET_VERSION

    def validate_identity(self, port: str, identity_sha256: str) -> None:
        serialbench.validate_candidate_fingerprint(port, identity_sha256.upper())

    def receiver_info(self, alias: str, port: str, identity_sha256: str,
                      baud: int) -> dict[str, Any]:
        self.validate_identity(port, identity_sha256)
        with serialbench._connect(port, baud, timeout=0.25) as ser:
            info = rawburst_capture._request_rawburst_info(ser)
        # Confirm the same bridge still owns this live locator after the exchange.
        self.validate_identity(port, identity_sha256)
        return info

    def source_status(self, port: str, identity_sha256: str,
                      action: str) -> dict[str, Any]:
        if action not in {"status", "estop"}:
            raise ValueError("this smoke admits Board B status and emergency-stop actions only")
        self.validate_identity(port, identity_sha256)
        result = txcontrol.operate_tx_fixture(port, "Board B", action)
        self.validate_identity(port, identity_sha256)
        return result

    def read_app_image(self, port: str, identity_sha256: str,
                       byte_count: int) -> dict[str, Any]:
        self.validate_identity(port, identity_sha256)
        with tempfile.TemporaryDirectory(prefix="sdr8266-snapshot-readback-") as directory:
            output = Path(directory) / "app-image.bin"
            self._esptool(port, identity_sha256, "read_flash", "0x0",
                          f"0x{byte_count:X}", str(output))
            result = {"readback_bytes": output.stat().st_size,
                      "readback_sha256": _sha256(output)}
        self.validate_identity(port, identity_sha256)
        return result

    def install_and_verify(self, port: str, identity_sha256: str,
                           image_path: Path, image_sha256: str,
                           image_bytes: int) -> dict[str, Any]:
        if image_path.stat().st_size != image_bytes or _sha256(image_path) != image_sha256:
            raise SmokeError("install image changed immediately before esptool write")
        self._esptool(port, identity_sha256, "write_flash", "--verify",
                      "--flash_size", "keep", "0x0", str(image_path))
        readback = self.read_app_image(port, identity_sha256, image_bytes)
        if (readback.get("readback_bytes") != image_bytes or
                readback.get("readback_sha256") != image_sha256):
            raise SmokeError("app-image flash readback length or SHA-256 mismatch")
        return {"write_verify": "PASS", **readback,
                "readback_sha256_check": "PASS"}

    def _esptool(self, port: str, identity_sha256: str, *arguments: str) -> None:
        self.validate_identity(port, identity_sha256)
        result = subprocess.run(
            [sys.executable, "-m", "esptool", "--chip", "esp8266", "--port", port,
             "--baud", "115200", *arguments],
            cwd=ROOT, capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            operation = arguments[0] if arguments else "command"
            # Do not persist esptool stdout/stderr: it can contain unique chip IDs.
            raise SmokeError(f"esptool {operation} failed with exit code {result.returncode}")

    @staticmethod
    def _read_line(ser: Any, deadline: float, prefixes: tuple[bytes, ...]) -> bytes:
        line = bytearray()
        while time.monotonic() < deadline:
            chunk = ser.read(1)
            if not chunk:
                continue
            line.extend(chunk)
            if len(line) > 4096:
                raise SmokeError("serial protocol line exceeded the bounded 4096-byte limit")
            if chunk == b"\n":
                value = bytes(line)
                if value.startswith(prefixes):
                    return value
                line.clear()
        raise TimeoutError(f"timed out waiting for serial line {prefixes!r}")

    @staticmethod
    def _read_exact(ser: Any, byte_count: int, deadline: float) -> bytes:
        result = bytearray()
        while len(result) < byte_count and time.monotonic() < deadline:
            block = ser.read(byte_count - len(result))
            if block:
                result.extend(block)
        if len(result) != byte_count:
            raise TimeoutError(f"truncated RAW32 payload: received {len(result)}/{byte_count} bytes")
        return bytes(result)

    def capture_one(self, port: str, identity_sha256: str, *,
                    source_port: str, source_identity_sha256: str,
                    count: int, prefill: str, nonce: str,
                    on_go_pending: Callable[[], None],
                    on_source_attempt: Callable[[], None],
                    on_source_control: Callable[[Mapping[str, Any]], None],
                    on_go_sent: Callable[[], None],
                    on_go_not_sent: Callable[[], None]) -> CaptureExchange:
        if count != CAPTURE_COUNT or prefill != PREFILL_TOKEN:
            raise ValueError("this smoke admits exactly one 1024-word 5AA capture")
        if not re.fullmatch(r"[0-9A-F]{8}", nonce):
            raise ValueError("capture nonce must be eight uppercase hex digits")
        self.validate_identity(port, identity_sha256)
        self.validate_identity(source_port, source_identity_sha256)
        with serialbench._connect(port, BAUD, timeout=0.05, write_timeout=1.0) as ser, \
                serialbench._connect(source_port, BAUD, timeout=0.05,
                                     write_timeout=1.0) as source_ser:
            # INFO is a fresh identity gate after the reset-safe serial open.
            info = rawburst_capture._request_rawburst_info(ser)
            problem = _target_profile_problem(
                info, target_version=getattr(self, "target_version", TARGET_VERSION))
            if problem:
                raise SmokeError(f"refusing capture: {problem}")
            self.validate_identity(port, identity_sha256)
            command = b"INIT 1 0\n"
            if ser.write(command) != len(command):
                raise IOError("short receiver INIT write")
            ser.flush()
            ack = self._read_line(ser, time.monotonic() + 3.0, (b"INIT ", b"ERR "))
            if not ack.startswith(b"INIT ok channel=1 ") or b"rx_pll_offset_units=0" not in ack:
                raise SmokeError(f"receive-only INIT failed: {ack!r}")

            prepare = f"RAW32 PREPARE {count} {prefill} {nonce}\n".encode("ascii")
            if ser.write(prepare) != len(prepare):
                raise IOError("short RAW32 PREPARE write")
            ser.flush()
            ready_line = self._read_line(
                ser, time.monotonic() + 3.0, (b"RAW32READY ", b"ERR "))
            if not ready_line.startswith(b"RAW32READY "):
                raise SmokeError(f"RAW32 PREPARE was rejected: {ready_line!r}")
            ready = parse_ready_line(
                ready_line, requested_count=count, requested_nonce=nonce,
                requested_prefill=prefill)
            ready_ns = time.perf_counter_ns()
            go = f"RAW32 GO {ready.sequence} {nonce}\n".encode("ascii")
            # Persist the one-shot/source action pending state before either
            # bounded TX command. Include the disk write and source admission
            # in the READY-to-GO host limit.
            on_go_pending()
            age_ns = time.perf_counter_ns() - ready_ns
            if age_ns < 0 or age_ns > MAX_HOST_READY_TO_GO_MS * 1_000_000:
                on_go_not_sent()
                raise SmokeError("READY-to-GO host bound expired before source admission; no GO was sent")
            peer = rawburst_capture.FixedToneburstPeer(_StrictWriteSerial(source_ser), 0)
            source_control: dict[str, Any] = {
                "source_alias": "B",
                "source_port": source_port,
                "source_usb_endpoint_hwid_sha256": source_identity_sha256.upper(),
                "profile": "TX 0.1.18 fixed RAWBURST_WINDOW, channel 1, nominal 2412 MHz",
                "preflight": None,
                "source_start_attempted": False,
                "start": None,
                "gate_before_go": None,
                "gate_go_admission": None,
                "stop": None,
                "stop_method": None,
            }
            source_control["preflight"] = peer.preflight()
            self.validate_identity(source_port, source_identity_sha256)
            on_source_control(source_control)
            source_attempted = False
            source_stopped = False
            go_sent = False
            go_not_sent_recorded = False
            try:
                on_source_attempt()
                source_control["source_start_attempted"] = True
                source_attempted = True
                source_control["start"] = peer.start()
                self.validate_identity(source_port, source_identity_sha256)
                on_source_control(source_control)

                gate = peer.verify_capture_gate()
                gate_reply_ns = gate.pop("_host_reply_monotonic_ns")
                source_control["gate_before_go"] = gate
                host_reply_to_go_write_us = max(
                    0, (time.perf_counter_ns() - gate_reply_ns + 999) // 1000)
                go_wire_time_us = (len(go) * 10_000_000 + BAUD - 1) // BAUD
                remaining_after_go_us = (
                    gate["remaining_us_lower_bound_at_host_reply"] -
                    host_reply_to_go_write_us - go_wire_time_us)
                source_control["gate_go_admission"] = {
                    "host_reply_to_go_write_us": host_reply_to_go_write_us,
                    "go_line_wire_time_estimate_us": go_wire_time_us,
                    "estimated_remaining_after_go_line_us": remaining_after_go_us,
                    "required_remaining_after_go_line_us":
                        rawburst_capture.MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US,
                    "result": "PASS" if remaining_after_go_us >=
                        rawburst_capture.MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US else "FAIL",
                    "scope": (
                        "Host monotonic and UART wire-time estimate; USB queueing and RF/sample "
                        "overlap are not independently measured."
                    ),
                }
                on_source_control(source_control)
                if remaining_after_go_us < rawburst_capture.MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US:
                    on_go_not_sent()
                    go_not_sent_recorded = True
                    raise SmokeError("bounded source gate lacked the fixed post-GO margin; no GO was sent")

                age_ns = time.perf_counter_ns() - ready_ns
                ready_to_go_ms = age_ns / 1_000_000.0
                if age_ns < 0 or age_ns > MAX_HOST_READY_TO_GO_MS * 1_000_000:
                    on_go_not_sent()
                    go_not_sent_recorded = True
                    raise SmokeError("READY-to-GO host bound expired; no GO was sent")
                if ser.write(go) != len(go):
                    raise IOError("short one-shot RAW32 GO write")
                ser.flush()
                on_go_sent()
                go_sent = True
                deadline = time.monotonic() + SERIAL_TIMEOUT_S
                header = self._read_line(ser, deadline, (b"RAW32DATA ", b"ERR "))
                if not header.startswith(b"RAW32DATA "):
                    raise SmokeError(f"RAW32 GO was rejected: {header!r}")
                try:
                    fields = header.decode("ascii").rstrip("\r\n").split(" ")
                    header_count = int(fields[1], 10)
                except (UnicodeDecodeError, IndexError, ValueError) as exc:
                    raise SmokeError("malformed RAW32DATA count after GO") from exc
                if not 2 <= header_count <= 2048:
                    raise SmokeError("RAW32DATA count outside the firmware bound")

                # The receiver prints RAW32DATA only after capture() and its
                # radio-off/read-point checks completed. Verify the source's
                # natural 30 ms stop before consuming the slower binary frame.
                source_control["receiver_data_header_received"] = True
                source_control["stop_method"] = "fixed-window-natural-completion"
                try:
                    source_control["stop"] = peer.finish()
                except Exception as finish_error:
                    source_control["natural_stop_failure"] = {
                        "type": type(finish_error).__name__,
                        "message": str(finish_error),
                    }
                    source_control["stop_method"] = "ESTOP_RECOVERY_AFTER_NATURAL_STOP_FAILURE"
                    source_control["stop"] = peer.abort()
                    source_stopped = _source_abort_passes(source_control["stop"])
                    on_source_control(source_control)
                    if not source_stopped:
                        raise SmokeError(
                            "Board B natural stop and emergency-stop recovery did not verify"
                        ) from finish_error
                    raise SmokeError(
                        "Board B required emergency-stop recovery after natural-stop failure"
                    ) from finish_error
                if not _source_finish_passes(source_control["stop"]):
                    raise SmokeError("Board B fixed-window natural stop did not pass shutdown readback")
                source_stopped = True
                self.validate_identity(source_port, source_identity_sha256)
                on_source_control(source_control)

                payload = self._read_exact(ser, header_count * 4, deadline)
                trailer = self._read_line(ser, deadline, (b"RAW32END ", b"ERR "))
                if not trailer.startswith(b"RAW32END "):
                    raise SmokeError(f"RAW32 capture ended without RAW32END: {trailer!r}")
                trailing = b""
                waiting = getattr(ser, "in_waiting", 0)
                if waiting:
                    trailing = ser.read(waiting)
                return CaptureExchange(
                    ready_line=ready_line,
                    frame=header + payload + trailer + trailing,
                    ready_to_go_ms=ready_to_go_ms,
                    source_control=source_control,
                )
            finally:
                if source_attempted and not source_stopped:
                    source_control["stop_method"] = "ESTOP_RECOVERY"
                    try:
                        source_control["stop"] = peer.abort()
                        source_stopped = _source_abort_passes(source_control["stop"])
                    except Exception as stop_error:
                        source_control["stop_failure"] = {
                            "type": type(stop_error).__name__,
                            "message": str(stop_error),
                        }
                    on_source_control(source_control)
                if not go_sent and not go_not_sent_recorded:
                    on_go_not_sent()

    def off_receiver(self, alias: str, port: str, identity_sha256: str,
                     baud: int, allowed_versions: tuple[str, ...]) -> dict[str, Any]:
        self.validate_identity(port, identity_sha256)
        with serialbench._connect(port, baud, timeout=0.25, write_timeout=1.0) as ser:
            before = rawburst_capture._request_rawburst_info(ser)
            if (before.get("firmware") != "sdr8266-rawburst" or
                    before.get("version") not in allowed_versions or
                    before.get("chip") != "ESP8266EX" or
                    before.get("flash_bytes") != 4_194_304):
                raise SmokeError(f"Board {alias} is not on an admitted rawburst profile; refusing OFF")
            problem = _receiver_off_identity_problem(
                before, alias=alias, version=before["version"], host_baud=baud)
            if problem:
                raise SmokeError(f"refusing Board {alias} OFF on an invalid profile: {problem}")
            ser.write(b"OFF\n")
            ser.flush()
            ack = self._read_line(ser, time.monotonic() + 2.0, (b"OFF ", b"ERR "))
            if ack.rstrip(b"\r\n") != b"OFF ok":
                raise SmokeError(f"Board {alias} OFF did not acknowledge success: {ack!r}")
            after = rawburst_capture._request_rawburst_info(ser)
        self.validate_identity(port, identity_sha256)
        problem = _receiver_off_identity_problem(
            after, alias=alias, version=before["version"], host_baud=baud)
        if problem:
            raise SmokeError(f"Board {alias} post-OFF INFO identity failed: {problem}")
        if (after.get("radio") != "off" or after.get("channel") != 0 or
                after.get("rx_pll_offset_units") != 0):
            raise SmokeError(f"Board {alias} did not verify radio-off and centered after OFF")
        return {"result": "PASS", "device_alias": f"Board {alias}",
                "port": port, "usb_endpoint_hwid_sha256": identity_sha256.upper(),
                "host_baud": baud,
                "firmware": after, "radio_off_verified": True,
                "centered": True, "off_ack": "OFF ok"}

    def safe_off_all(self, ports: Mapping[str, str],
                     identities: Mapping[str, str], *,
                     stop_source: bool = False) -> dict[str, Any]:
        states: dict[str, Any] = {}
        receiver_profiles = {
            "A": (BAUD, ("0.1.3", TARGET_VERSION, LIFECYCLE_VERSION,
                          LIFECYCLE_V2_VERSION)),
            "C": (460800, ("0.1.5",)),
        }
        for alias in ("A", "C"):
            baud, versions = receiver_profiles[alias]
            try:
                states[alias] = self.off_receiver(
                    alias, ports[alias], identities[alias], baud, versions)
            except (Exception, KeyboardInterrupt) as exc:
                states[alias] = {
                    "result": "FAIL", "device_alias": f"Board {alias}",
                    "port": ports[alias], "usb_endpoint_hwid_sha256": identities[alias].upper(),
                    "radio_off_verified": False,
                    "failure": {"type": type(exc).__name__, "message": str(exc)},
                }
        final_action = "estop" if stop_source else "status"
        try:
            self.validate_identity(ports["B"], identities["B"])
            status = self.source_status(ports["B"], identities["B"], final_action)
            problem = _source_problem(status)
            if problem:
                raise SmokeError(problem)
            states["B"] = {**status, "port": ports["B"],
                            "usb_endpoint_hwid_sha256": identities["B"].upper(),
                            "radio_off_verified": True,
                            "final_safe_off_action": final_action}
        except (Exception, KeyboardInterrupt) as exc:
            failure = {"type": type(exc).__name__, "message": str(exc)}
            # A normal source stop clears the pending-recovery flag before final
            # verification. If the status-only verification now fails, make one
            # bounded, idempotent ESTOP attempt and demand a fresh safe-state
            # readback before declaring Board B off.
            if final_action == "status":
                try:
                    self.validate_identity(ports["B"], identities["B"])
                    recovery = self.source_status(ports["B"], identities["B"], "estop")
                    problem = _source_problem(recovery)
                    if problem:
                        raise SmokeError(problem)
                    states["B"] = {
                        **recovery, "port": ports["B"],
                        "usb_endpoint_hwid_sha256": identities["B"].upper(),
                        "radio_off_verified": True,
                        "final_safe_off_action": "estop-after-status-failure",
                        "status_failure_before_recovery": failure,
                    }
                except (Exception, KeyboardInterrupt) as recovery_exc:
                    states["B"] = {
                        "result": "FAIL", "device_alias": "Board B",
                        "port": ports["B"],
                        "usb_endpoint_hwid_sha256": identities["B"].upper(),
                        "radio_off_verified": False,
                        "failure": failure,
                        "estop_recovery_failure": {
                            "type": type(recovery_exc).__name__,
                            "message": str(recovery_exc),
                        },
                    }
            else:
                states["B"] = {
                    "result": "FAIL", "device_alias": "Board B",
                    "port": ports["B"], "usb_endpoint_hwid_sha256": identities["B"].upper(),
                    "radio_off_verified": False, "failure": failure,
                }
        return states


def _all_off(states: Mapping[str, Any]) -> bool:
    return (set(states) == set("ABC") and
            all(states[alias].get("radio_off_verified") is True and
                states[alias].get("result") == "PASS" for alias in "ABC"))


def _image_readback_passed(value: Mapping[str, Any], *,
                           image_sha256: str, image_bytes: int) -> bool:
    return (value.get("write_verify") == "PASS" and
            value.get("readback_sha256_check") == "PASS" and
            value.get("readback_sha256") == image_sha256 and
            value.get("readback_bytes") == image_bytes)


def _initial_receipt(output_dir: Path, device_map: DeviceMap,
                     artifacts: Mapping[str, Any],
                     profile: TargetProfile = SNAPSHOT_PROFILE) -> dict[str, Any]:
    receipt = {
        "schema": profile.schema, "mission": "SDR8266-RX-001",
        "claim_class": profile.claim_class,
        "result": "RUNNING", "phase": "PRECHECK",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "target_profile": profile.name,
        "target_profile_version": profile.version,
        "output_dir": output_dir.resolve().relative_to(ROOT.resolve()).as_posix(),
        "ports": {alias: device_map.ports[alias] for alias in "ABC"},
        "usb_endpoint_hwid_sha256_by_alias": {
            alias: device_map.identities[alias].upper() for alias in "ABC"},
        "usb_fingerprint_scope": (
            "SHA-256 of the enumerated CH340 hardware_id including LOCATION when present; "
            "identifies the current host USB endpoint path, not a unique bridge or ESP8266 board."
        ),
        "artifacts": dict(artifacts),
        "capture_profile": {
            "count": CAPTURE_COUNT, "prefill": PREFILL_TOKEN,
            "channel": 1, "receiver_pll_offset_units": 0,
            "ready_to_go_host_limit_ms": MAX_HOST_READY_TO_GO_MS,
            "valid_go_commands_max": 1,
            "valid_tx_start_commands_max": 1,
            "transmitter_commands_max": [
                "TX ARM LOW_POWER_ISM_2412",
                "TX START RAWBURST_WINDOW",
                "TX GATE?",
                "TX ESTOP recovery/final-safe-off only",
            ],
            "source_profile": "one fixed 30 ms channel-1 / nominal 2412 MHz RAWBURST_WINDOW",
            "source_rf_stimulus": True,
            "third_party_decode": False,
        },
        "source_start_attempted": False,
        "source_start_sequence_attempt_count": 0,
        "source_start_command_count": 0,
        "source_start_command_acknowledged": False,
        "source_control": None,
        "restore_required": False,
        "source_recovery_required": False,
        "install_attempted": False,
        "capture_attempt_started": False,
        "capture_started": False,
        "capture_command_count": 0,
        "capture_go_write_pending": False,
        "capture": None,
        "preflight": {}, "installation": None,
        "restoration": None, "final_safe_off_status": {},
        "acquisition_integrity": None, "snapshot_stability": None,
        "failure": None,
        "claim_limit": (
            "One controlled-source receive capture checks target values at pre-off and post-off read points. "
            "The saved RAW32 payload is opaque and is not decoded; source command/gate telemetry does not "
            "establish exact RF/sample overlap or exclude transient changes that later revert. "
            "No calibrated RF output, carrier or sample-rate claim is made."
        ),
    }
    if profile.lifecycle:
        receipt["lifecycle_gate"] = None
        receipt["capture_profile"]["lifecycle_gate_required"] = True
        receipt["capture_profile"]["lifecycle_read_points_us"] = [10_000, 100_000]
        receipt["claim_limit"] = (
            "One controlled-source receive capture records target values at the pre-off and post-off read "
            "points and at the lifecycle gate's 10 ms and 100 ms post-radio-off points. The saved RAW32 "
            "payload is opaque and is not decoded; these observations do not establish exact RF/sample "
            "overlap or exclude transient changes between reads. No calibrated RF output, carrier or "
            "sample-rate claim is made."
        )
    return receipt


def _checkpoint(path: Path, receipt: dict[str, Any]) -> None:
    receipt["updated_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json_durable(path, receipt)


def _verify_status_baseline(ops: HardwareOps, device_map: DeviceMap) -> dict[str, Any]:
    states: dict[str, Any] = {}
    for alias, version, cpu, baud in (
        ("A", "0.1.3", 80, BAUD), ("C", "0.1.5", 160, 460800),
    ):
        ops.validate_identity(device_map.ports[alias], device_map.identities[alias])
        info = ops.receiver_info(alias, device_map.ports[alias],
                                 device_map.identities[alias], baud)
        problem = _profile_problem(info, alias=alias, version=version,
                                   cpu_mhz=cpu, baud=baud)
        if problem:
            raise SmokeError(problem)
        states[alias] = {"result": "PASS", "port": device_map.ports[alias],
                         "usb_endpoint_hwid_sha256": device_map.identities[alias].upper(),
                         "host_baud": baud, "firmware": info,
                         "radio_off_verified": True}
    ops.validate_identity(device_map.ports["B"], device_map.identities["B"])
    source = ops.source_status(device_map.ports["B"],
                               device_map.identities["B"], "status")
    problem = _source_problem(source)
    if problem:
        raise SmokeError(problem)
    states["B"] = {**source, "port": device_map.ports["B"],
                    "usb_endpoint_hwid_sha256": device_map.identities["B"].upper(),
                    "radio_off_verified": True}
    return states


def _capture_summary(parsed: SnapshotCapture,
                     lifecycle_gate: Mapping[str, Any] | None = None) -> dict[str, Any]:
    summary = {
        "sequence": parsed.ready.sequence,
        "nonce": f"{parsed.ready.nonce:08X}",
        "count": parsed.ready.count,
        "prefill": f"{parsed.ready.prefill:03X}",
        "prefill_crc32": f"{parsed.ready.crc32:08X}",
        "capture_cycles": parsed.data_header.capture_cycles,
        "command_to_start_cycles": parsed.data_header.command_to_start_cycles,
        "payload_bytes": len(parsed.payload),
        "payload_crc32": f"{parsed.data_header.crc32:08X}",
        "trailer": {key: (f"{value:08X}" if "crc" in key or key.endswith("first") or key == "nonce"
                           else value)
                    for key, value in parsed.trailer.items()},
        "acquisition_integrity": {
            "result": parsed.acquisition_integrity.result,
            "failures": list(parsed.acquisition_integrity.failures),
            "scope": parsed.acquisition_integrity.scope,
        },
        "snapshot_stability": {
            "result": parsed.snapshot_stability.result,
            "failures": list(parsed.snapshot_stability.failures),
            "scope": parsed.snapshot_stability.scope,
        },
    }
    if lifecycle_gate is not None:
        summary["lifecycle_gate"] = dict(lifecycle_gate)
    return summary


def _select_target_profile(name: str) -> TargetProfile:
    try:
        return TARGET_PROFILES[name]
    except KeyError as exc:
        raise ValueError(f"unknown target profile {name!r}") from exc


_lifecycle_gate_modules: dict[tuple[str, str], ModuleType] = {}


def _load_lifecycle_gate_module(
        profile: TargetProfile = LIFECYCLE_PROFILE) -> ModuleType:
    if not profile.lifecycle or profile.lifecycle_gate_rel is None or \
            profile.lifecycle_gate_sha256 is None:
        raise SmokeError("selected profile has no pinned lifecycle host gate")
    key = (profile.lifecycle_gate_rel.as_posix(), profile.lifecycle_gate_sha256)
    cached = _lifecycle_gate_modules.get(key)
    if cached is not None:
        return cached
    path = _repo_path(profile.lifecycle_gate_rel)
    if not path.is_file() or _sha256(path) != profile.lifecycle_gate_sha256:
        raise SmokeError("pinned lifecycle host gate changed after artifact preflight")
    spec = importlib.util.spec_from_file_location(
        "sdr8266_rawburst019snapshot_lifecycle_gate_" + profile.name.replace("-", "_"), path)
    if spec is None or spec.loader is None:
        raise SmokeError("could not load the pinned lifecycle host gate")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    _lifecycle_gate_modules[key] = module
    return module


def _lifecycle_trailer_line(frame: bytes, count: int) -> bytes:
    newline = frame.find(b"\n")
    if newline < 0:
        raise SmokeError("lifecycle frame is missing its RAW32DATA line")
    start = newline + 1 + count * 4
    if start > len(frame):
        raise SmokeError("lifecycle frame is truncated before RAW32END")
    return frame[start:]


def _evaluate_lifecycle_gate(
        frame: bytes, parsed: SnapshotCapture,
        profile: TargetProfile = LIFECYCLE_PROFILE) -> dict[str, Any]:
    try:
        lifecycle_gate = _load_lifecycle_gate_module(profile)
        fields = lifecycle_gate.parse_lifecycle_trailer(
            _lifecycle_trailer_line(frame, parsed.data_header.count))
        result = lifecycle_gate.evaluate_lifecycle_gate(
            fields,
            count=parsed.ready.count,
            sequence=parsed.ready.sequence,
            prefill=parsed.ready.prefill,
            saved_crc_after_off=parsed.trailer["saved_crc_after_off"],
        )
    except Exception as exc:
        return {
            "result": "NOT_RUN",
            "failures": ["lifecycle_trailer_or_gate_input_invalid"],
            "parse_failure": {"type": type(exc).__name__, "message": str(exc)},
            "scope": "Lifecycle observations were not evaluated because their trailer failed strict parsing.",
            "read_points_us": [10_000, 100_000],
        }
    return {
        "result": result.result,
        "failures": list(result.failures),
        "scope": result.scope,
        "read_points_us": [10_000, 100_000],
    }


def run_smoke(output_dir: Path, ports: Mapping[str, str],
              identities: Mapping[str, str], *, ops: HardwareOps | None = None,
              nonce: str | None = None,
              authorize_bounded_tx: bool = False,
              profile: str = "snapshot") -> dict[str, Any]:
    """Execute one bounded-source capture; ``ops`` is injectable for tests."""
    if authorize_bounded_tx is not True:
        raise ValueError("explicit bounded-source authorization is required")
    target_profile = _select_target_profile(profile)
    _validate_device_map(ports, identities)
    ops = ops or HardwareOps()
    ops.target_version = target_profile.version
    output_dir = output_dir.resolve()
    try:
        output_dir.relative_to(ROOT.resolve() / "evidence" / "physical")
    except ValueError as exc:
        raise ValueError("smoke output directory must be below evidence/physical") from exc
    output_dir.mkdir(parents=True, exist_ok=False)
    artifacts = (_validate_artifacts(target_profile) if target_profile.lifecycle
                 else _validate_artifacts())
    device_map = DeviceMap(dict(ports), dict(identities))
    receipt_path = output_dir / RECEIPT_NAME
    receipt = _initial_receipt(output_dir, device_map, artifacts, target_profile)
    _checkpoint(receipt_path, receipt)

    install_attempted = False
    failures: list[dict[str, str]] = []
    try:
        # Check every port-to-board fingerprint before opening any serial port.
        for alias in "ABC":
            ops.validate_identity(device_map.ports[alias], device_map.identities[alias])
        baseline = _verify_status_baseline(ops, device_map)
        receipt["preflight"] = baseline
        _checkpoint(receipt_path, receipt)

        original = ops.read_app_image(
            device_map.ports["A"], device_map.identities["A"], RESTORE_IMAGE_BYTES)
        receipt["pre_install_app_image_readback"] = original
        if (original.get("readback_bytes") != RESTORE_IMAGE_BYTES or
                original.get("readback_sha256") != RESTORE_IMAGE_SHA256):
            raise SmokeError("Board A's exact 0.1.3 app-image readback did not match the pinned restore image")
        _checkpoint(receipt_path, receipt)

        # This durable flag is written before even starting the app-image write.
        receipt["restore_required"] = True
        receipt["phase"] = "RESTORE-REQUIRED"
        _checkpoint(receipt_path, receipt)

        install_attempted = True
        receipt["install_attempted"] = True
        receipt["phase"] = "INSTALLING-CANDIDATE"
        _checkpoint(receipt_path, receipt)
        image_path = _repo_path(target_profile.image_rel)
        receipt["installation"] = ops.install_and_verify(
            device_map.ports["A"], device_map.identities["A"], image_path,
            target_profile.image_sha256, target_profile.image_bytes)
        if not _image_readback_passed(
                receipt["installation"], image_sha256=target_profile.image_sha256,
                image_bytes=target_profile.image_bytes):
            raise SmokeError("candidate image write/readback receipt failed exact hash or length")
        info = ops.receiver_info("A", device_map.ports["A"],
                                 device_map.identities["A"], BAUD)
        problem = _target_profile_problem(info, target_version=target_profile.version)
        if problem:
            raise SmokeError(f"candidate post-install INFO failed: {problem}")
        receipt["installation"]["candidate_info"] = info
        receipt["phase"] = "CANDIDATE-VERIFIED"
        _checkpoint(receipt_path, receipt)

        selected_nonce = nonce or uuid.uuid4().hex[:8].upper()
        if not re.fullmatch(r"[0-9A-F]{8}", selected_nonce):
            raise ValueError("nonce must be exactly eight uppercase hexadecimal digits")
        receipt["capture_attempt_started"] = True
        receipt["phase"] = "CAPTURE-PREPARE"
        _checkpoint(receipt_path, receipt)

        def mark_go_pending() -> None:
            receipt["capture_go_write_pending"] = True
            receipt["source_recovery_required"] = True
            receipt["phase"] = "BOUNDED-SOURCE-AND-GO-PENDING"
            _checkpoint(receipt_path, receipt)

        def mark_source_attempt() -> None:
            receipt["source_start_attempted"] = True
            receipt["source_start_sequence_attempt_count"] = 1
            receipt["phase"] = "BOUNDED-SOURCE-START-ATTEMPTED"
            _checkpoint(receipt_path, receipt)

        def mark_source_control(value: Mapping[str, Any]) -> None:
            receipt["source_control"] = dict(value)
            if isinstance(value.get("start"), Mapping):
                receipt["source_start_command_count"] = 1
                receipt["source_start_command_acknowledged"] = True
            stopped = value.get("stop") or {}
            if ((value.get("stop_method") == "fixed-window-natural-completion" and
                 _source_finish_passes(stopped)) or
                    (str(value.get("stop_method", "")).startswith("ESTOP_RECOVERY") and
                     _source_abort_passes(stopped))):
                receipt["source_recovery_required"] = False
            _checkpoint(receipt_path, receipt)

        def mark_go_sent() -> None:
            receipt["capture_started"] = True
            receipt["capture_command_count"] = 1
            receipt["capture_go_write_pending"] = False
            receipt["phase"] = "CAPTURE-GO-SENT"

        def mark_go_not_sent() -> None:
            receipt["capture_go_write_pending"] = False
            receipt["phase"] = "CAPTURE-GO-WITHHELD"
            _checkpoint(receipt_path, receipt)

        exchange = ops.capture_one(
            device_map.ports["A"], device_map.identities["A"],
            source_port=device_map.ports["B"],
            source_identity_sha256=device_map.identities["B"],
            count=CAPTURE_COUNT, prefill=PREFILL_TOKEN, nonce=selected_nonce,
            on_go_pending=mark_go_pending,
            on_source_attempt=mark_source_attempt,
            on_source_control=mark_source_control,
            on_go_sent=mark_go_sent,
            on_go_not_sent=mark_go_not_sent)
        frame_path = output_dir / "rawburst019snapshot-frame.bin"
        ready_path = output_dir / "rawburst019snapshot-ready.txt"
        _write_bytes_durable(frame_path, exchange.frame)
        _write_bytes_durable(ready_path, exchange.ready_line)
        receipt["capture"] = {
            "raw_frame_file": frame_path.name,
            "raw_frame_sha256": hashlib.sha256(exchange.frame).hexdigest().upper(),
            "wire_frame_bytes": len(exchange.frame),
            "ready_line_file": ready_path.name,
            "ready_line_sha256": hashlib.sha256(exchange.ready_line).hexdigest().upper(),
            "ready_to_go_ms": exchange.ready_to_go_ms,
        }
        receipt["source_control"] = dict(exchange.source_control)
        _checkpoint(receipt_path, receipt)
        extracted_payload = _extract_raw_payload(exchange.frame)
        if extracted_payload is not None:
            _write_bytes_durable(output_dir / "rawburst019snapshot-payload.raw32",
                                 extracted_payload)
        ready = parse_ready_line(
            exchange.ready_line, requested_count=CAPTURE_COUNT,
            requested_nonce=selected_nonce, requested_prefill=PREFILL_TOKEN)
        try:
            parsed = parse_capture_frame(
                exchange.frame, ready, go_sequence=ready.sequence,
                go_nonce=selected_nonce, expected_count=CAPTURE_COUNT,
                extra_end_fields=(LIFECYCLE_END_FIELDS if target_profile.lifecycle else ()))
        except Exception as parse_error:
            if target_profile.lifecycle:
                receipt["lifecycle_gate"] = {
                    "result": "NOT_RUN",
                    "failures": ["lifecycle_frame_parse_failed"],
                    "parse_failure": {
                        "type": type(parse_error).__name__,
                        "message": str(parse_error),
                    },
                    "scope": "Lifecycle observations were not evaluated because the extended RAW32 frame failed strict parsing.",
                    "read_points_us": [10_000, 100_000],
                }
                _checkpoint(receipt_path, receipt)
            raise
        lifecycle_gate = (_evaluate_lifecycle_gate(exchange.frame, parsed, target_profile)
                          if target_profile.lifecycle else None)
        payload_path = output_dir / "rawburst019snapshot-payload.raw32"
        if extracted_payload is None:
            _write_bytes_durable(payload_path, parsed.payload)
        elif extracted_payload != parsed.payload:
            raise SmokeError("host payload extraction differs from strict parser payload")
        receipt["capture"] = {
            **_capture_summary(parsed, lifecycle_gate),
            "ready_to_go_ms": exchange.ready_to_go_ms,
            "raw_frame_file": frame_path.name,
            "raw_frame_sha256": hashlib.sha256(exchange.frame).hexdigest().upper(),
            "wire_frame_bytes": len(exchange.frame),
            "ready_line_file": ready_path.name,
            "ready_line_sha256": hashlib.sha256(exchange.ready_line).hexdigest().upper(),
            "payload_file": payload_path.name,
            "payload_sha256": _sha256(payload_path),
        }
        receipt["acquisition_integrity"] = receipt["capture"]["acquisition_integrity"]
        receipt["snapshot_stability"] = receipt["capture"]["snapshot_stability"]
        if lifecycle_gate is not None:
            receipt["lifecycle_gate"] = lifecycle_gate
        receipt["phase"] = "CAPTURE-COMPLETE"
        _checkpoint(receipt_path, receipt)
        if (exchange.ready_to_go_ms < 0 or
                exchange.ready_to_go_ms > MAX_HOST_READY_TO_GO_MS):
            raise SmokeError("host READY-to-GO delay exceeded the frozen 500 ms bound")
        if parsed.acquisition_integrity.result != "PASS":
            raise SmokeError("one-shot capture failed the acquisition integrity gate")
        if parsed.snapshot_stability.result != "PASS":
            raise SmokeError("one-shot capture failed the snapshot read-point stability gate")
        if lifecycle_gate is not None and lifecycle_gate["result"] != "PASS":
            raise SmokeError("one-shot capture failed the lifecycle delayed-read-point gate")
    except (Exception, KeyboardInterrupt) as exc:
        failures.append({"type": type(exc).__name__, "message": str(exc)})

    # Any operation after the durable restore-required marker is followed by an
    # unconditional attempt to restore and verify the exact previous app image.
    if install_attempted:
        receipt["phase"] = "RESTORING-BOARD-A"
        _checkpoint(receipt_path, receipt)
        restoration: dict[str, Any] | None = None
        try:
            restore_image = _repo_path(RESTORE_IMAGE_REL)
            restoration = ops.install_and_verify(
                device_map.ports["A"], device_map.identities["A"], restore_image,
                RESTORE_IMAGE_SHA256, RESTORE_IMAGE_BYTES)
            receipt["restoration"] = dict(restoration)
            _checkpoint(receipt_path, receipt)
            if not _image_readback_passed(
                    restoration, image_sha256=RESTORE_IMAGE_SHA256,
                    image_bytes=RESTORE_IMAGE_BYTES):
                raise SmokeError("Board A restoration image write/readback was not exact")
            info = ops.receiver_info("A", device_map.ports["A"],
                                     device_map.identities["A"], BAUD)
            problem = _profile_problem(info, alias="A", version="0.1.3",
                                       cpu_mhz=80, baud=BAUD)
            if problem:
                raise SmokeError(f"restored Board A INFO failed: {problem}")
            restoration["restored_info"] = info
            restoration["restored_profile_verified"] = True
            restoration["result"] = "PASS"
            receipt["restoration"] = restoration
        except (Exception, KeyboardInterrupt) as exc:
            failure = {"type": type(exc).__name__, "message": str(exc)}
            receipt["restoration"] = ({
                "result": "FAIL", "restored_profile_verified": False,
                "failure": failure,
            } if restoration is None else {
                **restoration, "result": "FAIL",
                "restored_profile_verified": False, "failure": failure,
            })
            failures.append({"type": type(exc).__name__,
                             "message": f"Board A restoration failed: {exc}"})

    receipt["phase"] = "FINAL-SAFE-OFF-VERIFY"
    _checkpoint(receipt_path, receipt)
    try:
        final = ops.safe_off_all(
            device_map.ports, device_map.identities,
            stop_source=receipt.get("source_recovery_required") is True)
    except (Exception, KeyboardInterrupt) as exc:
        final = {alias: {"result": "FAIL", "radio_off_verified": False,
                         "failure": {"type": type(exc).__name__, "message": str(exc)}}
                 for alias in "ABC"}
        failures.append({"type": type(exc).__name__,
                         "message": f"final A/B/C safe-off verification failed: {exc}"})
    receipt["final_safe_off_status"] = final
    all_off = _all_off(final)
    if not all_off:
        failures.append({"type": "SafeOffVerificationError",
                         "message": "fresh A/B/C radio-off verification did not pass"})
    restored = (not install_attempted or
                receipt.get("restoration", {}).get("restored_profile_verified") is True and
                _image_readback_passed(
                    receipt.get("restoration", {}),
                    image_sha256=RESTORE_IMAGE_SHA256,
                    image_bytes=RESTORE_IMAGE_BYTES))
    if install_attempted and restored and all_off:
        receipt["restore_required"] = False
    receipt["all_devices_radio_off_verified"] = all_off
    if all_off:
        receipt["source_recovery_required"] = False
    receipt["failure"] = failures[0] if failures else None
    capture_pass = (
        (receipt.get("acquisition_integrity") or {}).get("result") == "PASS" and
        (receipt.get("snapshot_stability") or {}).get("result") == "PASS" and
        receipt.get("capture_command_count") == 1
    )
    if target_profile.lifecycle:
        capture_pass = capture_pass and (
            (receipt.get("lifecycle_gate") or {}).get("result") == "PASS")
    source_control = receipt.get("source_control") or {}
    source_control_pass = (
        receipt.get("source_start_sequence_attempt_count") == 1 and
        receipt.get("source_start_command_count") == 1 and
        receipt.get("source_start_command_acknowledged") is True and
        source_control.get("source_start_attempted") is True and
        isinstance(source_control.get("start"), Mapping) and
        source_control.get("gate_go_admission", {}).get("result") == "PASS" and
        source_control.get("stop_method") == "fixed-window-natural-completion" and
        _source_finish_passes(source_control.get("stop") or {})
    )
    receipt["source_control_gate"] = {
        "result": "PASS" if source_control_pass else "FAIL",
        "scope": "one bounded source event, live gate readback before GO, and source shutdown; no exact RF/sample overlap claim",
    }
    receipt["result"] = "PASS" if (
        capture_pass and source_control_pass and restored and all_off and not failures
    ) else "FAIL"
    receipt["phase"] = "COMPLETE"
    _checkpoint(receipt_path, receipt)
    return receipt


def _receipt_target_profile(receipt: Mapping[str, Any],
                           expected_profile: str | None = None) -> TargetProfile:
    schema = receipt.get("schema")
    profile = next(
        (candidate for candidate in TARGET_PROFILES.values()
         if candidate.schema == schema),
        None,
    )
    if profile is None:
        raise SmokeError("restore-only receipt has an unknown target profile schema")

    selected_name = receipt.get("target_profile")
    selected_version = receipt.get("target_profile_version")
    if profile.lifecycle:
        if selected_name != profile.name or selected_version != profile.version:
            raise SmokeError("restore-only lifecycle receipt target profile is missing or mismatched")
    elif selected_name not in (None, profile.name) or selected_version not in (None, profile.version):
        raise SmokeError("restore-only snapshot receipt target profile is mismatched")
    if expected_profile is not None and expected_profile != profile.name:
        raise SmokeError("restore-only requested profile differs from the frozen run receipt")

    artifacts = receipt.get("artifacts")
    if isinstance(artifacts, Mapping):
        expected_artifacts = {
            "target_image_file": profile.image_rel.as_posix(),
            "target_image_sha256": profile.image_sha256,
            "target_image_bytes": profile.image_bytes,
            "target_checksum_file": profile.checksum_rel.as_posix(),
            "target_checksum_sha256": profile.checksum_sha256,
            "target_build_receipt_file": profile.build_receipt_rel.as_posix(),
            "target_build_receipt_sha256": profile.build_receipt_sha256,
            "target_map_file": profile.map_rel.as_posix(),
            "target_map_sha256": profile.map_sha256,
            "target_source_file": profile.source_rel.as_posix(),
            "target_source_sha256": profile.source_sha256,
            "target_platformio_file": profile.platformio_rel.as_posix(),
            "target_platformio_sha256": profile.platformio_sha256,
        }
        if profile.lifecycle:
            expected_artifacts.update({
                "target_profile": profile.name,
                "target_version": profile.version,
                "target_image_bytes": profile.image_bytes,
                "target_lifecycle_gate_file": profile.lifecycle_gate_rel.as_posix(),
                "target_lifecycle_gate_sha256": profile.lifecycle_gate_sha256,
                "target_lifecycle_test_file": profile.lifecycle_test_rel.as_posix(),
                "target_lifecycle_test_sha256": profile.lifecycle_test_sha256,
                "target_qualifier_sha256": profile.qualifier_sha256,
                "target_elf_sha256": profile.elf_sha256,
                "target_map_result": "PASS",
                "restore_image_file": RESTORE_IMAGE_REL.as_posix(),
                "restore_image_sha256": RESTORE_IMAGE_SHA256,
                "restore_image_bytes": RESTORE_IMAGE_BYTES,
                "restore_build_receipt_file": RESTORE_BUILD_RECEIPT_REL.as_posix(),
                "restore_build_receipt_sha256": RESTORE_BUILD_RECEIPT_SHA256,
            })
        if profile.lifecycle and any(
                artifacts.get(key) != value for key, value in expected_artifacts.items()):
            raise SmokeError("restore-only receipt artifacts do not match its frozen target profile")
        if not profile.lifecycle:
            if artifacts.get("target_image_sha256") != profile.image_sha256:
                raise SmokeError("restore-only snapshot receipt image pin is mismatched")
            if any(key in artifacts and artifacts.get(key) != value
                   for key, value in expected_artifacts.items()):
                raise SmokeError("restore-only snapshot receipt artifacts do not match its target profile")
    elif profile.lifecycle:
        raise SmokeError("restore-only lifecycle receipt has no pinned target artifacts")
    return profile


def restore_only(output_dir: Path, *, ops: HardwareOps | None = None,
                 ports: Mapping[str, str] | None = None,
                 expected_profile: str | None = None) -> dict[str, Any]:
    """Resume exact Board A restoration from a still-pending durable receipt."""
    ops = ops or HardwareOps()
    output_dir = output_dir.resolve()
    try:
        output_dir.relative_to(ROOT.resolve() / "evidence" / "physical")
    except ValueError as exc:
        raise ValueError("restore-only evidence directory must be below evidence/physical") from exc
    receipt_path = output_dir / RECEIPT_NAME
    if not receipt_path.is_file():
        raise FileNotFoundError(f"no smoke receipt exists for restore-only recovery: {receipt_path}")
    receipt = _load_json(receipt_path)
    if receipt.get("restore_required") is not True:
        raise SmokeError("restore-only requires this smoke's durable restore_required receipt")
    target_profile = _receipt_target_profile(receipt, expected_profile)
    ops.target_version = target_profile.version
    device_ids = receipt.get("usb_endpoint_hwid_sha256_by_alias", {})
    saved_ports = receipt.get("ports", {})
    selected_ports = dict(saved_ports if ports is None else ports)
    _validate_device_map(selected_ports, device_ids)
    if (selected_ports.keys() != saved_ports.keys() or
            any(selected_ports[alias] != saved_ports[alias] for alias in "ABC")):
        raise SmokeError("restore-only ports must match the frozen run receipt; reidentify using a new recovery tool if ports moved")
    receipt["phase"] = "RESTORE-ONLY"
    receipt["restore_only_started_utc"] = datetime.now(timezone.utc).isoformat()
    _checkpoint(receipt_path, receipt)
    failures: list[dict[str, str]] = []
    restoration: dict[str, Any] | None = None
    try:
        restore_image = _repo_path(RESTORE_IMAGE_REL)
        restoration = ops.install_and_verify(
            selected_ports["A"], device_ids["A"], restore_image,
            RESTORE_IMAGE_SHA256, RESTORE_IMAGE_BYTES)
        receipt["restoration"] = dict(restoration)
        _checkpoint(receipt_path, receipt)
        if not _image_readback_passed(
                restoration, image_sha256=RESTORE_IMAGE_SHA256,
                image_bytes=RESTORE_IMAGE_BYTES):
            raise SmokeError("restore-only app-image write/readback was not exact")
        info = ops.receiver_info("A", selected_ports["A"], device_ids["A"], BAUD)
        problem = _profile_problem(info, alias="A", version="0.1.3",
                                   cpu_mhz=80, baud=BAUD)
        if problem:
            raise SmokeError(f"restore-only Board A INFO failed: {problem}")
        restoration["restored_info"] = info
        restoration["restored_profile_verified"] = True
        restoration["result"] = "PASS"
        receipt["restoration"] = restoration
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        failures.append(failure)
        receipt["restoration"] = ({
            "result": "FAIL", "restored_profile_verified": False,
            "failure": failure,
        } if restoration is None else {
            **restoration, "result": "FAIL",
            "restored_profile_verified": False, "failure": failure,
        })
    try:
        final = ops.safe_off_all(
            selected_ports, device_ids,
            stop_source=receipt.get("source_recovery_required") is True or
                receipt.get("source_start_attempted") is True or
                receipt.get("capture_go_write_pending") is True)
    except (Exception, KeyboardInterrupt) as exc:
        final = {alias: {"result": "FAIL", "radio_off_verified": False,
                         "failure": {"type": type(exc).__name__, "message": str(exc)}}
                 for alias in "ABC"}
        failures.append({"type": type(exc).__name__, "message": str(exc)})
    receipt["final_safe_off_status"] = final
    all_off = _all_off(final)
    if not all_off:
        failures.append({"type": "SafeOffVerificationError",
                         "message": "fresh A/B/C radio-off verification did not pass"})
    restored = (receipt.get("restoration", {}).get("restored_profile_verified") is True and
                _image_readback_passed(
                    receipt.get("restoration", {}),
                    image_sha256=RESTORE_IMAGE_SHA256,
                    image_bytes=RESTORE_IMAGE_BYTES))
    receipt["restore_required"] = not (restored and all_off)
    receipt["all_devices_radio_off_verified"] = all_off
    receipt["source_recovery_required"] = not all_off
    receipt["restore_only_result"] = "PASS" if restored and all_off and not failures else "FAIL"
    receipt["failure"] = failures[0] if failures else None
    receipt["phase"] = "COMPLETE"
    _checkpoint(receipt_path, receipt)
    return receipt


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=tuple(TARGET_PROFILES),
                        help="target firmware profile; defaults to the existing snapshot.1 run")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="exclusive new evidence/physical run directory")
    parser.add_argument("--board-a-port")
    parser.add_argument("--board-a-endpoint-hwid-sha256")
    parser.add_argument("--board-b-port")
    parser.add_argument("--board-b-endpoint-hwid-sha256")
    parser.add_argument("--board-c-port")
    parser.add_argument("--board-c-endpoint-hwid-sha256")
    parser.add_argument("--nonce", help="optional fixed eight-hex test nonce")
    parser.add_argument(
        "--authorize-bounded-source-window", action="store_true",
        help="explicitly authorize one fixed 30 ms Board B channel-1 source event",
    )
    parser.add_argument("--restore-only", action="store_true",
                        help="resume only the exact Board A restore from run-receipt.json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.restore_only:
            ports = None
            if any((args.board_a_port, args.board_b_port, args.board_c_port)):
                if not all((args.board_a_port, args.board_b_port, args.board_c_port)):
                    raise ValueError("restore-only port overrides must include A, B and C")
                ports = {"A": args.board_a_port, "B": args.board_b_port,
                         "C": args.board_c_port}
            if any((args.board_a_endpoint_hwid_sha256, args.board_b_endpoint_hwid_sha256,
                    args.board_c_endpoint_hwid_sha256)):
                raise ValueError("restore-only uses the frozen USB fingerprints in the receipt")
            receipt = restore_only(args.output_dir, ports=ports,
                                   expected_profile=args.profile)
            result = receipt["restore_only_result"]
        else:
            ports = {"A": args.board_a_port, "B": args.board_b_port,
                     "C": args.board_c_port}
            identities = {"A": args.board_a_endpoint_hwid_sha256,
                          "B": args.board_b_endpoint_hwid_sha256,
                          "C": args.board_c_endpoint_hwid_sha256}
            receipt = run_smoke(
                args.output_dir, ports, identities, nonce=args.nonce,
                authorize_bounded_tx=args.authorize_bounded_source_window,
                profile=args.profile or SNAPSHOT_PROFILE.name)
            result = receipt["result"]
    except (OSError, ValueError, SmokeError, KeyError, RuntimeError) as exc:
        _parser().error(str(exc))
    summary = {
        "result": result,
        "phase": receipt.get("phase"),
        "target_profile": receipt.get("target_profile"),
        "receipt": str((args.output_dir / RECEIPT_NAME).resolve()),
        "restore_required": receipt.get("restore_required"),
        "all_devices_radio_off_verified": receipt.get("all_devices_radio_off_verified"),
        "capture_started": receipt.get("capture_started", False),
        "acquisition_integrity": receipt.get("acquisition_integrity"),
        "snapshot_stability": receipt.get("snapshot_stability"),
    }
    if "lifecycle_gate" in receipt:
        summary["lifecycle_gate"] = receipt.get("lifecycle_gate")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
