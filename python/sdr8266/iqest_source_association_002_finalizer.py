"""Strict offline finalizer for the frozen IQ_EST source-association-002 run.

The future runner contract is intentionally explicit. A complete session JSON
uses schema ``sdr8266-iqest-source-association-002-session-v1`` and binds the
fixed plan bytes, current committed ``plan-freeze.json`` bytes via
``source_freeze_sha256``, a unique Board A/B/C COM map, the passing runtime
preflight, candidate build/flash receipts, and exactly 72 ordered ``rows``.
Runtime and candidate-role preflights must be created through the versioned
``record_iqest_source_association_002_gate.py`` hook with the session ID and
phase; the source flash tool must receive that same session ID. Every recorded
gate query binds the actual command bytes/response to one execution phase.
The Board B .19 candidate flash receipt must prove the exact image and full
flash readback against its pinned source-bound build. The later .18 restoration
receipt must bind that .19 receipt SHA and the same private device-identity
hash before Board C is restored to .15.
Each row repeats ``sequence``, ``capture_id``, ``block_id``, ``block_kind`` and
``slot`` and names adjacent capture and independent-replay JSON files with
SHA-256 values. Capture JSON names adjacent raw-wire and CF32 files and carries
the RX_ACCEPT/RX_BEGIN host timing, source-control record, firmware readback,
and receiver-preparation evidence. The finalizer accepts incomplete sessions
as preserved evidence but withholds scoring unless every acquisition, source,
restoration and final-off gate passes.

This module never opens a serial port, flashes/resets a board, transmits RF, or
modifies supplied evidence. A PASS is limited to a source-associated change in
uncalibrated IQ_EST application-code power at this receiver/station; it does
not establish calibrated RF output, radiative coupling, RF/sample rate, or a
shared source/receiver clock.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_raw_replay import capture_cycle_span_from_wire, replay_raw_register_wire
from sdr8266.iqest_source_association_002_gate import validate_gate_query_evidence
from sdr8266.iqest_source_association import (
    mean_code_power,
    mean_code_power_from_cf32,
    score_off_on_off_blocks,
    validate_source_control_record,
)
from sdr8266.protocol import FrameParser, KIND_IQ_CF32
from sdr8266.rxwire import parse_rx_accept, parse_rx_begin
from tools import (
    finalize_iqest_command_accept_timing as restoration_checks,
    freeze_iqest_source_association_002 as protocol_freeze,
    restore_iqest_raw_candidate_v2 as restore_tool,
)


PLAN_PATH = Path("research/iqest-source-association-002/plan.json")
FREEZE_PATH = Path("research/iqest-source-association-002/plan-freeze.json")
SESSION_SCHEMA = "sdr8266-iqest-source-association-002-session-v1"
RESULT_SCHEMA = "sdr8266-iqest-source-association-002-result-v1"
PLAN_SHA256 = "8FCB1175776E7B1D3589A6BA5E92D3094D925490C53ABF8E520914378122BAAA"
EXPERIMENT = "IQEST-SOURCE-ASSOCIATION-002"
BUILD_RECEIPT_PATH = Path(
    "evidence/build/rx-iqest-raw-register-0.2.2-160mhz-buffered-reader-ef84a744.json"
)
BUILD_RECEIPT_SHA256 = "A5D98C7DBB5B7F202F97FEAF2ED7412E58576E4F6839ECEF68EE74423F0DA209"
IMAGE_SHA256 = "F8F0BB6C12401EA978A5219665E989F98FD21E66C88942C35BBC94C24201DA55"
IMAGE_BYTES = 294_304
TX_CANDIDATE_SHA256 = "D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101"
TX_CANDIDATE_BYTES = 289_824
TX_BUILD_RECEIPT_PATH = Path("evidence/build/tx-fixed-2412-0.1.19.json")
TX_BUILD_RECEIPT_SHA256 = "666F9EED16F24C905A28A14B67048CA6A1C198EB619F5C2366510011D76C96D1"
TX_BUILD_SOURCE_COMMIT = "c83ad9f3615c6e784ecdec52fa5f1a1eeddaa340"
TX_BUILD_SOURCE_TREE = "1724063bde4f5fea30efe257e4ba4a6099b96dd6"
TX_CANDIDATE_IMAGE_PATH = Path("dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin")
TX_RESTORE_SHA256 = "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C"
TX_RESTORE_BYTES = 289_728
TX_RESTORE_BUILD_PATH = Path("evidence/build/tx-fixed-2412-0.1.18.json")
TX_RESTORE_BUILD_SHA256 = "0BB27A138082DC381950167B8D4E6A4E800F238F7C17B79056F38FC13497AAD0"
TX_RESTORE_IMAGE_PATH = Path("dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin")
RX_RESTORE_BUILD_PATH = Path("evidence/build/rx-rawburst-460800-0.1.5.json")
RX_RESTORE_BUILD_SHA256 = "2FFEAC0E323FCBF1115B799DAF853CFC264245F0827F2A09061ED0BD8D6492D4"
RX_RESTORE_IMAGE_PATH = Path("dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin")
BOARD_A_ALIAS = "Board A/left Wemos D1 mini"
BOARD_B_ALIAS = "Board B/middle Wemos D1 mini"
BOARD_C_ALIAS = "Board C/right Wemos D1 mini"
PORT_RE = re.compile(r"COM[1-9][0-9]*\Z", re.IGNORECASE)
TIMING_CLOCK = "host time.perf_counter_ns; serial API and host-read observations"
RESTORED_STATE_MAX_AGE_S = 600
_IQ_RECORD = struct.Struct("<Ihh")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_lower(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _read_object(path: Path, label: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _safe_sibling(parent: Path, name: Any, label: str) -> Path:
    if (not isinstance(name, str) or not name or Path(name).name != name
            or "/" in name or "\\" in name):
        raise ValueError(f"{label} must be a safe adjacent filename")
    result = (parent / name).resolve()
    if result.parent != parent.resolve() or not result.is_file():
        raise ValueError(f"{label} is missing or escapes its session directory")
    return result


def _artifact_hash(path: Path, expected: Any, label: str) -> str:
    actual = _sha256(path.read_bytes())
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError(f"{label} has no valid SHA-256")
    if actual.casefold() != expected.casefold():
        raise ValueError(f"{label} SHA-256 differs from its referring receipt")
    return actual


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} has no timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} has an invalid timestamp") from exc
    if result.tzinfo is None:
        raise ValueError(f"{label} timestamp has no timezone")
    return result.astimezone(timezone.utc)


def _expected_rows(plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    schedule = plan.get("schedule")
    if not isinstance(schedule, list) or len(schedule) != 24:
        raise ValueError("pinned plan must contain exactly 24 interleaved blocks")
    rows: list[dict[str, Any]] = []
    block_ids: set[str] = set()
    capture_ids: set[str] = set()
    active = sham = 0
    for block in schedule:
        if not isinstance(block, dict):
            raise ValueError("pinned schedule contains a non-object block")
        kind = block.get("kind")
        if kind == "active":
            slots = ("off-before", "on", "off-after")
            active += 1
        elif kind == "sham":
            slots = ("off-before", "sham-center", "off-after")
            sham += 1
        else:
            raise ValueError("pinned schedule has an unknown block kind")
        block_id = block.get("block_id")
        captures = block.get("captures")
        if (not isinstance(block_id, str) or not block_id or block_id in block_ids
                or not isinstance(captures, list) or len(captures) != 3):
            raise ValueError("pinned block ID or three-slot layout is invalid")
        block_ids.add(block_id)
        for slot, capture in zip(slots, captures, strict=True):
            if not isinstance(capture, dict):
                raise ValueError("pinned schedule contains a non-object capture")
            capture_id = capture.get("capture_id")
            if (capture.get("slot") != slot or capture_id != f"{block_id}-{slot}"
                    or capture_id in capture_ids):
                raise ValueError("pinned capture ID/slot is inconsistent or duplicated")
            capture_ids.add(capture_id)
            rows.append({
                "sequence": len(rows) + 1,
                "capture_id": capture_id,
                "block_id": block_id,
                "block_kind": kind,
                "slot": slot,
            })
    if (active != 12 or sham != 12 or len(rows) != 72
            or len(capture_ids) != 72):
        raise ValueError("pinned schedule must contain exactly 12 active, 12 sham and 72 unique rows")
    return rows


def _validate_plan_and_freeze(session: Mapping[str, Any], plan_path: Path) -> tuple[dict[str, Any], str, str]:
    resolved_plan = plan_path.resolve()
    expected_path = (ROOT / PLAN_PATH).resolve()
    if resolved_plan != expected_path:
        raise ValueError("only the repository's pinned .002 plan path is accepted")
    plan_bytes = resolved_plan.read_bytes()
    plan_hash = _sha256(plan_bytes)
    if plan_hash != PLAN_SHA256:
        raise ValueError(".002 plan bytes no longer match the frozen plan SHA-256")
    plan = json.loads(plan_bytes)
    if not isinstance(plan, dict) or plan.get("experiment") != EXPERIMENT:
        raise ValueError("pinned plan experiment identity is invalid")
    if session.get("schema") != SESSION_SCHEMA or session.get("experiment") != EXPERIMENT:
        raise ValueError("session schema or experiment identity is invalid")
    if (session.get("plan_file") != PLAN_PATH.as_posix()
            or session.get("plan_sha256") != plan_hash):
        raise ValueError("session does not bind the exact frozen plan file and SHA-256")

    freeze_path = ROOT / FREEZE_PATH
    freeze_raw = freeze_path.read_bytes()
    freeze_hash = _sha256(freeze_raw)
    declared_freeze = session.get("source_freeze_sha256")
    if (not isinstance(declared_freeze, str)
            or not re.fullmatch(r"[0-9a-fA-F]{64}", declared_freeze)
            or declared_freeze.casefold() != freeze_hash.casefold()):
        raise ValueError("session source_freeze_sha256 differs from the current committed .002 freeze receipt")
    protocol_freeze.verify_freeze(ROOT)
    freeze = json.loads(freeze_raw)
    if (not isinstance(freeze, dict) or freeze.get("result") != "PASS"
            or freeze.get("experiment") != EXPERIMENT
            or freeze.get("plan", {}).get("sha256") != plan_hash):
        raise ValueError("current source-freeze receipt is not a PASS for the frozen plan")
    return plan, plan_hash, freeze_hash


def _validate_ports(session: Mapping[str, Any]) -> dict[str, str]:
    ports = session.get("ports_by_board")
    if (not isinstance(ports, dict) or set(ports) != {"Board A", "Board B", "Board C"}
            or any(not isinstance(value, str) or PORT_RE.fullmatch(value) is None
                   for value in ports.values())
            or len({value.upper() for value in ports.values()}) != 3):
        raise ValueError("session lacks three unique explicit Board A/B/C COM locators")
    return {board: value.upper() for board, value in ports.items()}


def _firmware_status(device: Any, board: str, port: str,
                     firmware: str, version: str, cpu_mhz: int,
                     baud: int, *, tx_source: bool = False) -> list[str]:
    problems: list[str] = []
    if not isinstance(device, dict):
        return [f"{board} identity record is missing"]
    status = device.get("firmware_status")
    if (device.get("port_locator", "").upper() != port
            or device.get("radio_off_verified") is not True
            or not isinstance(status, dict)
            or status.get("chip") != "ESP8266EX"
            or status.get("flash_bytes") != 4 * 1024 * 1024
            or status.get("firmware") != firmware
            or status.get("version") != version
            or status.get("cpu_mhz") != cpu_mhz
            or status.get("radio") != "off"):
        problems.append(f"{board} is not the expected ESP8266 profile with radio off")
    if isinstance(status, dict) and status.get("serial_baud") not in (None, baud):
        problems.append(f"{board} firmware serial baud differs from its fixed profile")
    if tx_source:
        if (not isinstance(status, dict)
                or status.get("tx_window_ms") != 0
                or status.get("shutdown_checks_passed") is not True
                or status.get("tone_gate_off_readback") is not True
                or status.get("pbus_teardown_ok") is not True
                or status.get("manual_mode_off_readback") is not True
                or status.get("wifi_off_readback") is not True
                or status.get("tx_clock_disable_issued") is not True
                or status.get("tx_clock_readback") is not False):
            problems.append("Board B TX safe-off shutdown predicates do not all pass")
        gate = str(device.get("gate_response", "")).split()
        if len(gate) != 6 or gate[0] != "TG" or gate[1:3] != ["0", "0"]:
            problems.append("Board B TX .19 gate is not read back inactive before capture")
    return problems


def _validate_runtime_preflight(path: Path, expected_sha: Any,
                                ports: dict[str, str],
                                session_id: str) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    digest = _sha256(raw)
    if not isinstance(expected_sha, str) or digest.casefold() != expected_sha.casefold():
        raise ValueError("runtime-preflight SHA-256 differs from the session")
    receipt = json.loads(raw)
    if (not isinstance(receipt, dict)
            or receipt.get("schema") != "sdr8266-iqest-source-association-preflight-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("ports_by_board") != ports
            or receipt.get("serial_ports_opened") != [ports["Board A"], ports["Board B"], ports["Board C"]]
            or receipt.get("s3_endpoints_opened") is not False):
        raise ValueError("runtime preflight is not a passing exact A/B/C .002 role receipt")
    devices = receipt.get("devices_by_board")
    if not isinstance(devices, dict) or set(devices) != set(ports):
        raise ValueError("runtime preflight lacks exact three-board device roles")
    if (not isinstance(devices.get("Board B"), dict)
            or devices["Board B"].get("gate_query_command") != "TX GATE?"):
        raise ValueError("runtime preflight does not record the Board B TX GATE? query command")
    board_b = devices["Board B"]
    board_b_info = board_b.get("firmware_status")
    board_b_version = board_b_info.get("version") if isinstance(board_b_info, dict) else ""
    validate_gate_query_evidence(
        board_b.get("gate_query_evidence"), port=ports["Board B"],
        firmware_version=str(board_b_version), response=board_b.get("gate_response"),
        receipt_context=f"{session_id}:runtime", phase="runtime",
    )
    if (receipt.get("gate_query_session_id") != session_id
            or receipt.get("gate_query_phase") != "runtime"
            or receipt.get("gate_query_receipt_schema")
            != "sdr8266-iqest-source-association-002-runtime-role-gate-receipt-v1"):
        raise ValueError("runtime preflight lacks this session's versioned .002 gate-query receipt")
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200, False),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.19", 80, 115200, True),
        "Board C": ("sdr8266-rx-iqest", "0.2.2-rawreg", 160, 115200, False),
    }
    problems: list[str] = []
    for board, (firmware, version, mhz, baud, tx) in profiles.items():
        problems.extend(_firmware_status(devices.get(board), board, ports[board],
                                         firmware, version, mhz, baud, tx_source=tx))
    c_info = devices.get("Board C", {}).get("firmware_status", {})
    if (not isinstance(c_info, dict)
            or c_info.get("raw_register_capture_supported") is not True
            or c_info.get("rawreg_accept_ccount_supported") is not True):
        problems.append("Board C preflight does not prove .2.2 raw-register ACCEPT/CCOUNT support")
    if problems:
        raise ValueError("runtime preflight failed: " + "; ".join(problems))
    return receipt, digest


def _validate_tx_source_build() -> dict[str, Any]:
    """Verify the pinned TX .19 image, build receipt, and source commit inputs."""
    build_path = ROOT / TX_BUILD_RECEIPT_PATH
    image_path = ROOT / TX_CANDIDATE_IMAGE_PATH
    build_raw = build_path.read_bytes()
    if _sha256(build_raw) != TX_BUILD_RECEIPT_SHA256:
        raise ValueError("TX .19 source build receipt hash differs from its pinned identity")
    if image_path.stat().st_size != TX_CANDIDATE_BYTES or _sha256(image_path.read_bytes()) != TX_CANDIDATE_SHA256:
        raise ValueError("TX .19 candidate image bytes/hash differ from the frozen source profile")
    build = json.loads(build_raw)
    if (not isinstance(build, dict) or build.get("result") != "PASS"
            or build.get("claim_class") != "TARGET-BUILD"
            or build.get("specimen") != "tx-fixed-2412-0.1.19"
            or build.get("bytes") != TX_CANDIDATE_BYTES
            or build.get("sha256") != TX_CANDIDATE_SHA256
            or build.get("source_commit") != TX_BUILD_SOURCE_COMMIT
            or build.get("source_tree") != TX_BUILD_SOURCE_TREE
            or build.get("working_tree_clean") is not True):
        raise ValueError("TX .19 build receipt does not bind the exact pinned firmware/source identity")
    tree = subprocess.run(
        ["git", "show", "-s", "--format=%T", TX_BUILD_SOURCE_COMMIT],
        cwd=ROOT, capture_output=True, check=False,
    )
    if tree.returncode != 0 or tree.stdout.decode("ascii", errors="replace").strip() != TX_BUILD_SOURCE_TREE:
        raise ValueError("TX .19 build source commit/tree is unavailable or differs from the receipt")
    inputs = build.get("source_input_sha256")
    if not isinstance(inputs, dict) or not inputs:
        raise ValueError("TX .19 build receipt lacks its source-input hash inventory")
    for source_path, expected in inputs.items():
        if (not isinstance(source_path, str) or Path(source_path).is_absolute()
                or ".." in Path(source_path).parts or not isinstance(expected, str)):
            raise ValueError("TX .19 build receipt contains an unsafe source-input path/hash")
        blob = subprocess.run(
            ["git", "show", f"{TX_BUILD_SOURCE_COMMIT}:{source_path}"],
            cwd=ROOT, capture_output=True, check=False,
        )
        if (blob.returncode != 0 or _sha256(blob.stdout).casefold() != expected.casefold()):
            raise ValueError(f"TX .19 build source input differs from its source commit: {source_path}")
    return build


def _validate_tx_candidate(session: Mapping[str, Any], session_dir: Path,
                           ports: dict[str, str]) -> tuple[dict[str, Any], str]:
    if (session.get("source_build_receipt_file") != TX_BUILD_RECEIPT_PATH.as_posix()
            or session.get("source_build_receipt_sha256") != TX_BUILD_RECEIPT_SHA256):
        raise ValueError("session does not bind the frozen TX .19 candidate build receipt")
    build = _validate_tx_source_build()
    path = _safe_sibling(session_dir, session.get("source_flash_receipt_file"),
                         "Board B TX .19 candidate flash receipt")
    digest = _artifact_hash(path, session.get("source_flash_receipt_sha256"),
                            "Board B TX .19 candidate flash receipt")
    receipt = _read_object(path, "Board B TX .19 candidate flash receipt")
    if (receipt.get("schema") != "sdr8266-iqest-source-association-tx-flash-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("action") != "install"
            or receipt.get("board") != BOARD_B_ALIAS
            or str(receipt.get("port", "")).upper() != ports["Board B"]
            or receipt.get("firmware_version") != "0.1.19"
            or receipt.get("image_bytes") != TX_CANDIDATE_BYTES
            or receipt.get("image_sha256") != TX_CANDIDATE_SHA256
            or receipt.get("readback_sha256") != TX_CANDIDATE_SHA256
            or receipt.get("write_readback_result") != "PASS"
            or receipt.get("build_receipt_file") != TX_BUILD_RECEIPT_PATH.name
            or receipt.get("build_receipt_sha256") != TX_BUILD_RECEIPT_SHA256
            or receipt.get("gate_query_session_id") != session.get("session_id")
            or receipt.get("postflash_gate_response") != "TG 0 0 0 0 63"):
        raise ValueError("Board B source flash receipt lacks explicit TX GATE? commands or exact TX .19 full-image readback")
    for phase, version, response in (
            ("source-install-preflash", "0.1.18", receipt.get("preflash_gate_response")),
            ("source-install-prewrite", "0.1.18", receipt.get("prewrite_gate_response")),
            ("source-install-postflash", "0.1.19", receipt.get("postflash_gate_response"))):
        short_phase = phase.removeprefix("source-install-")
        validate_gate_query_evidence(
            receipt.get(f"{short_phase}_gate_query_evidence"),
            port=ports["Board B"], firmware_version=version, response=response,
            receipt_context=f"{session.get('session_id')}:{phase}", phase=phase,
        )
    post = receipt.get("postflash_info")
    before = receipt.get("preflash_info")
    identity = receipt.get("device_identity_sha256")
    if (not isinstance(identity, str) or re.fullmatch(r"[0-9A-Fa-f]{64}", identity) is None
            or not isinstance(post, dict) or post.get("firmware") != "sdr8266-tx-fixed-2412"
            or post.get("version") != "0.1.19" or post.get("chip") != "ESP8266EX"
            or post.get("cpu_mhz") != 80 or post.get("radio") != "off"
            or post.get("tx_window_ms") != 0 or post.get("shutdown_checks_passed") is not True
            or post.get("tone_gate_off_readback") is not True
            or post.get("pbus_teardown_ok") is not True
            or post.get("manual_mode_off_readback") is not True
            or post.get("wifi_off_readback") is not True
            or post.get("tx_clock_disable_issued") is not True
            or post.get("tx_clock_readback") is not False
            or not isinstance(before, dict) or before.get("version") != "0.1.18"
            or before.get("chip") != "ESP8266EX" or before.get("radio") != "off"):
        raise ValueError("Board B .19 install receipt lacks source identity or safe pre/post INFO")
    return {"build": build, "flash": receipt, "device_identity_sha256": identity}, digest


def _validate_candidate_build_and_flash(session: Mapping[str, Any], session_dir: Path,
                                        ports: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any], str]:
    if (session.get("candidate_build_receipt_file") != BUILD_RECEIPT_PATH.as_posix()
            or session.get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
            or session.get("candidate_build_receipt_sha256") != BUILD_RECEIPT_SHA256
            or session.get("candidate_image_sha256") != IMAGE_SHA256
            or session.get("candidate_image_bytes") != IMAGE_BYTES):
        raise ValueError("session does not bind the exact source-frozen .2.2 image and build receipt")
    build_path = ROOT / BUILD_RECEIPT_PATH
    if _sha256(build_path.read_bytes()) != BUILD_RECEIPT_SHA256:
        raise ValueError("repository .2.2 candidate build receipt hash changed")
    build = protocol_freeze.validate_candidate_build(ROOT)
    if (build.get("image_sha256") != IMAGE_SHA256
            or build.get("image_bytes") != IMAGE_BYTES):
        raise ValueError("source-bound .2.2 build receipt does not PASS its pinned identity")
    flash_path = _safe_sibling(session_dir, session.get("candidate_flash_receipt_file"),
                               "candidate flash receipt")
    flash_digest = _artifact_hash(flash_path, session.get("candidate_flash_receipt_sha256"),
                                  "candidate flash receipt")
    flash = _read_object(flash_path, "candidate flash receipt")
    if (flash.get("schema") != "sdr8266-iqest-rawreg-flash-v1"
            or flash.get("result") != "PASS"
            or flash.get("board") != BOARD_C_ALIAS
            or str(flash.get("port", "")).upper() != ports["Board C"]
            or flash.get("chip") != "ESP8266EX"
            or flash.get("firmware_version") != "0.2.2-rawreg"
            or flash.get("cpu_mhz") != 160
            or flash.get("flash_bytes") != 4 * 1024 * 1024
            or flash.get("image_sha256") != IMAGE_SHA256
            or flash.get("image_bytes") != IMAGE_BYTES
            or flash.get("readback_result") != "PASS"
            or flash.get("readback_sha256") != IMAGE_SHA256
            or flash.get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
            or flash.get("preflight_result") != "PASS"
            or flash.get("preflight_radio_off") is not True):
        raise ValueError("candidate flash receipt does not prove exact .2.2 Board C readback")
    return build, flash, flash_digest


def _host_timing(capture: Mapping[str, Any], expected_slot: str,
                 control: Mapping[str, Any]) -> dict[str, Any]:
    measurements = capture.get("measurements")
    timing = measurements.get("host_capture_timing") if isinstance(measurements, dict) else None
    if (not isinstance(timing, dict) or timing.get("clock_domain") != TIMING_CLOCK
            or timing.get("timestamps_are_wire_times") is not False):
        raise ValueError("capture lacks explicit host API/read timing provenance")

    keys = {
        "write_start": "capture_request_write_api_start_perf_counter_ns",
        "write_return": "capture_request_write_api_return_perf_counter_ns",
        "accept_first": "rx_accept_first_byte_read_perf_counter_ns",
        "accept_complete": "rx_accept_line_complete_perf_counter_ns",
        "begin_first": "rx_begin_first_byte_read_perf_counter_ns",
        "begin_complete": "rx_begin_line_complete_perf_counter_ns",
    }
    values: dict[str, int] = {}
    for label, key in keys.items():
        value = timing.get(key)
        if type(value) is not int or value < 0:
            raise ValueError(f"host timing endpoint {key} is missing or invalid")
        values[label] = value
    if not (values["write_start"] <= values["write_return"] <= values["accept_first"]
            <= values["accept_complete"] <= values["begin_first"] <= values["begin_complete"]):
        raise ValueError("host write/ACCEPT/BEGIN endpoints are not monotonically ordered")
    accept_elapsed = values["accept_complete"] - values["write_start"]
    begin_elapsed = values["begin_complete"] - values["write_return"]
    if accept_elapsed > 200_000_000:
        raise ValueError("write-start-to-complete RX_ACCEPT exceeds the frozen 200 ms gate")
    if begin_elapsed > 200_000_000:
        raise ValueError("write-complete-to-complete RX_BEGIN exceeds the unchanged R5 200 ms gate")
    if measurements.get("capture_acceptance_state") != "accepted" or measurements.get("rx_begin_received") is not True:
        raise ValueError("capture did not complete both the early ACCEPT and post-acquisition BEGIN")

    accept_line = capture.get("rx_accept_line")
    if accept_line is None:
        accept_line = measurements.get("rx_accept_line")
    if not isinstance(accept_line, str):
        raise ValueError("capture lacks the complete RX_ACCEPT_RAWREG line")
    accept = parse_rx_accept((accept_line.rstrip("\r\n") + "\n").encode("ascii"))
    if (measurements.get("rx_accept_ccount") != accept["ccount"]
            or measurements.get("command_accept_cycle_counter_u32") != accept["ccount"]):
        raise ValueError("capture ACCEPT CCOUNT differs from its parsed measurement fields")

    begin_line = capture.get("rx_begin_line")
    if not isinstance(begin_line, str) or not begin_line.startswith("RX_BEGIN_RAWREG "):
        raise ValueError("capture lacks the complete RX_BEGIN_RAWREG line")
    begin = parse_rx_begin((begin_line.rstrip("\r\n") + "\n").encode("ascii"))
    if (begin.get("rawreg_command_accept_ccount") != accept["ccount"]
            or begin.get("cpu_mhz") != 160
            or begin.get("sample_count") != 64
            or begin.get("channel") != 1
            or begin.get("window_k") != 11
            or begin.get("decimation") != 16
            or begin.get("pll_offset_units") != 0):
        raise ValueError("RX_BEGIN profile or accept CCOUNT differs from the fixed .2.2 acquisition")
    begin_first = timing["rx_begin_first_byte_read_perf_counter_ns"]
    if type(begin_first) is not int or begin_first > values["begin_complete"]:
        raise ValueError("RX_BEGIN first-byte host observation is missing or reversed")
    if (measurements.get("capture_accept_received_monotonic_ns") not in (None, values["accept_complete"])
            or measurements.get("capture_begin_received_monotonic_ns") not in (None, values["begin_complete"])):
        raise ValueError("capture measurements disagree with host ACCEPT/BEGIN completion endpoints")
    if (control.get("receiver_capture_request_monotonic_ns") != values["write_start"]
            or control.get("receiver_capture_begin_received_monotonic_ns") != values["begin_complete"]):
        raise ValueError("source-control timing does not bind the receiver's CAPTURE write and RX_BEGIN endpoints")
    if measurements.get("capture_return_monotonic_ns") is not None:
        if measurements.get("capture_return_monotonic_ns") != control.get("capture_return_monotonic_ns"):
            raise ValueError("capture-return host timing differs from the source-control record")

    result: dict[str, Any] = {
        "clock_domain": TIMING_CLOCK,
        "timestamps_are_wire_times": False,
        "write_start_to_accept_line_complete_ns": accept_elapsed,
        "write_complete_to_begin_line_complete_ns": begin_elapsed,
        "accept_endpoint": "PASS",
        "r5_begin_endpoint": "PASS",
        "accept_ccount_matches_begin": True,
        "active_start_to_capture_return": "NOT-APPLICABLE-SOURCE-OFF-ROW",
    }
    if expected_slot == "on":
        start_ack = control.get("start_ack_received_monotonic_ns")
        capture_return = control.get("capture_return_monotonic_ns")
        if (type(start_ack) is not int or type(capture_return) is not int
                or not start_ack < values["write_start"] < capture_return
                or capture_return - start_ack > 2_000_000_000):
            raise ValueError("active TX START acknowledgement to capture-return exceeds the frozen 2 s gate")
        result["active_start_to_capture_return_ns"] = capture_return - start_ack
        result["active_start_to_capture_return"] = "PASS"
    return result


def _capture_code_power(capture_path: Path, replay_path: Path,
                        row: Mapping[str, Any], ports: dict[str, str],
                        session: Mapping[str, Any], preflight_sha256: str,
                        flash_sha256: str) -> dict[str, Any]:
    capture_bytes = capture_path.read_bytes()
    capture = _read_object(capture_path, "capture receipt")
    replay = _read_object(replay_path, "independent replay receipt")
    if (capture.get("result") != "PASS"
            or capture.get("acquisition_integrity") != "PASS"
            or capture.get("device_alias") != BOARD_C_ALIAS
            or str(capture.get("port", "")).upper() != ports["Board C"]
            or capture.get("requested_samples") != 64
            or capture.get("received_samples") != 64
            or capture.get("sample_decimation") != 16
            or capture.get("window_k") != 11
            or capture.get("channel") != 1
            or capture.get("receiver_gain_profile_requested") != "sp8esa-rf0-vga0"
            or capture.get("requested_pll_offset_units") != 0
            or capture.get("receiver_prepared_before_capture") is not True
            or capture.get("terminal_acknowledgment_received") is not True
            or capture.get("radio_off_before_serial_transfer") is not True):
        raise ValueError("capture receipt failed .2.2 identity, fixed profile, finite acquisition or shutdown")
    prep = capture.get("receiver_preparation")
    if prep != {"gain_profile": "sp8esa-rf0-vga0", "pll_offset_units": 0,
                "readback_verified": True, "rf_gain_code": 0, "vga_gain_code": 0}:
        raise ValueError("receiver fixed-gain/zero-PLL preparation is not readback-verified")
    info = capture.get("firmware")
    if (not isinstance(info, dict) or info.get("chip") != "ESP8266EX"
            or info.get("firmware") != "sdr8266-rx-iqest"
            or info.get("version") != "0.2.2-rawreg"
            or info.get("cpu_mhz") != 160 or info.get("flash_bytes") != 4 * 1024 * 1024
            or info.get("radio") != "off"
            or info.get("raw_register_capture_supported") is not True
            or info.get("rawreg_accept_ccount_supported") is not True
            or info.get("raw_register_output_limit") != 64
            or info.get("raw_register_record_bytes") != 12):
        raise ValueError("live Board C INFO is not the pinned .2.2 raw-register profile")
    identity = capture.get("firmware_identity_expected")
    readback = capture.get("firmware_readback_provenance")
    if (not isinstance(identity, dict) or not isinstance(readback, dict)
            or identity.get("chip") != "ESP8266EX"
            or identity.get("cpu_mhz") != 160
            or identity.get("flash_bytes") != 4 * 1024 * 1024
            or identity.get("version") != "0.2.2-rawreg"
            or identity.get("image_sha256") != IMAGE_SHA256
            or readback.get("result") != "PASS"
            or readback.get("readback_result") != "PASS"
            or readback.get("board") != BOARD_C_ALIAS
            or str(readback.get("port", "")).upper() != ports["Board C"]
            or readback.get("chip") != "ESP8266EX"
            or readback.get("firmware_version") != "0.2.2-rawreg"
            or readback.get("cpu_mhz") != 160
            or readback.get("flash_bytes") != 4 * 1024 * 1024
            or readback.get("image_sha256") != IMAGE_SHA256
            or readback.get("readback_sha256") != IMAGE_SHA256
            or str(readback.get("flash_receipt_sha256", "")).casefold() != flash_sha256.casefold()
            or readback.get("flash_receipt_file") != session.get("candidate_flash_receipt_file")):
        raise ValueError("capture does not bind the exact .2.2 candidate flash/readback receipt")

    wire_path = _safe_sibling(capture_path.parent, capture.get("raw_wire_file"), "raw S26B wire")
    wire_bytes = wire_path.read_bytes()
    wire_sha = _artifact_hash(wire_path, capture.get("raw_wire_sha256"), "raw S26B wire")
    complex_path = _safe_sibling(capture_path.parent, capture.get("complex_file"), "CF32 output")
    complex_bytes = complex_path.read_bytes()
    complex_sha = _artifact_hash(complex_path, capture.get("complex_sha256"), "CF32 output")
    begin_line = capture["rx_begin_line"]
    replayed = replay_raw_register_wire(wire_bytes,
                                        (begin_line.rstrip("\r\n") + "\n").encode("ascii"),
                                        wire_sha.lower())
    if replayed.get("result") != "PASS":
        raise ValueError("independent saved-wire raw-register application replay failed")
    on_capture_replay = capture.get("raw_register_replay")
    if (not isinstance(on_capture_replay, dict)
            or on_capture_replay.get("result") != "PASS"
            or on_capture_replay.get("iq_transform_exact") is not True
            or on_capture_replay.get("e4_stride_transform_exact") is not True
            or on_capture_replay.get("e4_summary_exact") is not True):
        raise ValueError("firmware-time replay receipt does not pass all application-transform gates")
    if (replay.get("result") != "PASS"
            or replay.get("capture_receipt_file") != capture_path.name
            or str(replay.get("capture_receipt_sha256", "")).casefold()
            != _sha256(capture_bytes).casefold()
            or replay.get("capture_time_offline_agreement") is not True
            or replay.get("input_capture_receipt_result") != "PASS"
            or str(replay.get("wire_sha256", "")).casefold() != wire_sha.casefold()
            or replay.get("iq_transform_exact") is not True
            or replay.get("e4_stride_transform_exact") is not True
            or replay.get("e4_summary_exact") is not True):
        raise ValueError("independent replay does not bind and pass this capture/wire")

    span = capture_cycle_span_from_wire(
        wire_bytes, (begin_line.rstrip("\r\n") + "\n").encode("ascii"),
        wire_sha.lower(), expected_samples=64, expected_cpu_mhz=160,
        require_accept_timing=True,
    )
    iq_cycles = _iq_cycles(wire_bytes)
    accept_line = capture.get("rx_accept_line")
    measurements = capture.get("measurements")
    if not isinstance(accept_line, str) and isinstance(measurements, dict):
        accept_line = measurements.get("rx_accept_line")
    if not isinstance(accept_line, str):
        raise ValueError("complete RX_ACCEPT_RAWREG line is absent")
    accept = parse_rx_accept((accept_line.rstrip("\r\n") + "\n").encode("ascii"))
    begin = parse_rx_begin((begin_line.rstrip("\r\n") + "\n").encode("ascii"))
    if accept["ccount"] != span["command_accept_cycle_counter_u32"]:
        raise ValueError("parsed RX_ACCEPT CCOUNT differs from independently derived RX_BEGIN/wire value")
    if (span["command_accept_to_first_iq_cycles"] > 1_600_000
            or span["cycle_interval_count"] != 63
            or span["cycle_counter_cpu_mhz"] != 160
            or span["capture_duration_s_from_cycles"] > 0.100
            or sum(((right - left) & 0xFFFFFFFF)
                   for left, right in zip(iq_cycles, iq_cycles[1:])) > 16_000_000):
        raise ValueError("receiver-local CCOUNT exceeds a frozen .002 limit")
    if (begin.get("rawreg_command_accept_ccount") != accept["ccount"]
            or begin.get("rawreg_first_iq_ccount") != span["first_iq_cycle_counter_u32"]
            or begin.get("rawreg_accept_to_first_iq_cycles") != span["command_accept_to_first_iq_cycles"]):
        raise ValueError("RX_BEGIN accept and IQ CCOUNT fields differ from parsed ACK and saved IQ wire")
    if not isinstance(measurements, dict):
        raise ValueError("capture measurements are missing")
    measurement_matches = {
        "rx_accept_ccount": accept["ccount"],
        "command_accept_cycle_counter_u32": accept["ccount"],
        "first_iq_cycle_counter_u32": span["first_iq_cycle_counter_u32"],
        "command_accept_to_first_iq_cycles": span["command_accept_to_first_iq_cycles"],
        "cycle_counter_cpu_mhz": 160,
        "cycle_counter_u32": span["cycle_counter_u32"],
        "cycle_interval_count": 63,
        "cycle_intervals_invalid": 0,
        "intervals_invalid": 0,
    }
    if any(measurements.get(key) != expected for key, expected in measurement_matches.items()):
        raise ValueError("capture-reported receiver timing differs from independent wire derivation")
    control = capture.get("source_association_control")
    if not isinstance(control, dict):
        raise ValueError("capture lacks its plan-bound Board B source-control record")
    control_matches = {
        "receiver_capture_cycle_counter_cpu_mhz": span["cycle_counter_cpu_mhz"],
        "receiver_capture_cycle_counter_u32": span["cycle_counter_u32"],
        "receiver_capture_cycle_interval_count": span["cycle_interval_count"],
        "receiver_capture_invalid_cycle_intervals": 0,
        "receiver_command_accept_cycle_counter_u32": accept["ccount"],
        "receiver_first_iq_cycle_counter_u32": span["first_iq_cycle_counter_u32"],
        "receiver_command_accept_to_first_iq_cycles": span["command_accept_to_first_iq_cycles"],
    }
    if any(control.get(key) != expected for key, expected in control_matches.items()):
        raise ValueError("source-control CCOUNT summaries differ from independent saved-wire derivation")
    reported_times = (
        (measurements, "capture_duration_s_from_cycles", span["capture_duration_s_from_cycles"]),
        (measurements, "command_accept_to_first_iq_s_from_cycles",
         span["command_accept_to_first_iq_s_from_cycles"]),
        (control, "receiver_capture_span_s_from_cycles", span["capture_duration_s_from_cycles"]),
        (control, "receiver_command_accept_to_first_iq_s_from_cycles",
         span["command_accept_to_first_iq_s_from_cycles"]),
    )
    for source, key, expected in reported_times:
        value = source.get(key)
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not math.isclose(float(value), expected, rel_tol=0.0, abs_tol=1e-15)):
            raise ValueError(f"reported {key} differs from saved-wire CCOUNT calculation")

    host = _host_timing(capture, str(row["slot"]), control)
    parsed_frames = _parse_wire_frames(wire_bytes)
    iq_frames = [frame for frame in parsed_frames if frame.kind == KIND_IQ_CF32]
    if len(iq_frames) != 1 or len(iq_frames[0].payload) != 64 * _IQ_RECORD.size:
        raise ValueError("verified wire does not contain exactly 64 IQ_EST outputs")
    codes = [(record[1], record[2]) for record in _IQ_RECORD.iter_unpack(iq_frames[0].payload)]
    power_wire = mean_code_power(codes)
    power_cf32 = mean_code_power_from_cf32(complex_bytes, complex_sha.lower(), 64)
    if power_wire != power_cf32:
        raise ValueError("CF32-derived code power differs from independently replayed raw-wire IQ codes")
    return {
        "capture": capture,
        "replay": replay,
        "control": control,
        "power_code2": power_wire,
        "capture_sha256": _sha256(capture_bytes),
        "replay_sha256": _sha256(replay_path.read_bytes()),
        "raw_wire_sha256": wire_sha,
        "complex_sha256": complex_sha,
        "timing": host,
        "cycle_timing": span,
    }


def _parse_wire_frames(wire: bytes) -> list[Any]:
    terminal = b"RX_END radio=off\r\n" if wire.endswith(b"RX_END radio=off\r\n") else (
        b"RX_END radio=off\n" if wire.endswith(b"RX_END radio=off\n") else None
    )
    if terminal is None:
        raise ValueError("wire lacks the terminal radio-off acknowledgment")
    frame_wire = wire[:-len(terminal)]
    parser = FrameParser(max_buffer=max(1 << 20, len(frame_wire) + 1))
    frames = parser.feed(frame_wire)
    if (parser.buffer or parser.stats.frames_ok != 27 or parser.stats.crc_errors
            or parser.stats.malformed or parser.stats.resync_bytes
            or parser.stats.sequence_gaps or parser.stats.duplicate_or_reordered):
        raise ValueError("saved S26B wire failed strict CRC/count/sequence integrity")
    return frames


def _iq_cycles(wire: bytes) -> list[int]:
    return [record[0] for frame in _parse_wire_frames(wire) if frame.kind == KIND_IQ_CF32
            for record in _IQ_RECORD.iter_unpack(frame.payload)]


def _validate_source_control(record: Mapping[str, Any], expected: Mapping[str, Any],
                             capture: Mapping[str, Any], ports: dict[str, str],
                             session_id: str, plan_sha256: str,
                             preflight_sha256: str) -> dict[str, Any]:
    control = capture.get("source_association_control")
    if not isinstance(control, dict):
        raise ValueError("capture lacks Board B source-control record")
    outcome = validate_source_control_record(
        control,
        expected_source_port=ports["Board B"],
        expected_session_id=session_id,
        expected_plan_sha256=plan_sha256,
        expected_preflight_sha256=preflight_sha256,
        expected_capture_id=str(expected["capture_id"]),
        expected_block_id=str(expected["block_id"]),
        expected_block_kind=str(expected["block_kind"]),
        expected_slot=str(expected["slot"]),
    )
    if outcome.get("result") != "PASS":
        raise ValueError("Board B source-control gate failed: " + "; ".join(outcome.get("errors", [])))
    return outcome


def _validate_candidate_role_preflight(path: Path, restore: Mapping[str, Any],
                                       session: Mapping[str, Any], ports: dict[str, str]
                                       ) -> tuple[dict[str, Any], str]:
    resolved = path.resolve()
    digest = _sha256(resolved.read_bytes())
    if (resolved.name != restore.get("candidate_role_preflight_file")
            or str(restore.get("candidate_role_preflight_sha256", "")).casefold()
            != digest.casefold()):
        raise ValueError("candidate-role pre-restore receipt is not hash-bound by Board C restoration")
    role, _computed = restoration_checks._validate_candidate_role_preflight(
        resolved, restore, dict(session), ports,
    )
    # The pinned .002 role is TX .18 after source restoration and candidate RX .2.2.
    # The shared .001 helper expects the older .2.2 role-free workflow's same TX .18 baseline.
    if (role.get("schema") != restore_tool.ROLE_PREFLIGHT_SCHEMA
            or role.get("result") != "PASS"
            or role.get("ports_by_board") != ports
            or role.get("serial_ports_opened") != [ports["Board A"], ports["Board B"], ports["Board C"]]
            or role.get("s3_endpoints_opened") is not False):
        raise ValueError("candidate-role preflight did not preserve the exact ESP8266-only board map")
    devices = role.get("devices_by_board")
    if (not isinstance(devices, dict) or not isinstance(devices.get("Board B"), dict)
            or devices["Board B"].get("gate_query_command") != "TX GATE?"):
        raise ValueError("candidate-role preflight does not record the Board B TX GATE? query command")
    role_board_b = devices["Board B"]
    role_board_b_info = role_board_b.get("firmware_status")
    role_board_b_version = (role_board_b_info.get("version")
                            if isinstance(role_board_b_info, dict) else "")
    validate_gate_query_evidence(
        role_board_b.get("gate_query_evidence"), port=ports["Board B"],
        firmware_version=str(role_board_b_version), response=role_board_b.get("gate_response"),
        receipt_context=f"{session.get('session_id')}:candidate-role",
        phase="candidate-role",
    )
    if (role.get("gate_query_session_id") != session.get("session_id")
            or role.get("gate_query_phase") != "candidate-role"
            or role.get("gate_query_receipt_schema")
            != "sdr8266-iqest-source-association-002-runtime-role-gate-receipt-v1"):
        raise ValueError("candidate-role preflight lacks this session's versioned .002 gate-query receipt")
    for board, firmware, version, mhz, baud in (
        ("Board A", "sdr8266-rawburst", "0.1.3", 80, 115200),
        ("Board B", "sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        ("Board C", "sdr8266-rx-iqest", "0.2.2-rawreg", 160, 115200),
    ):
        problems = _firmware_status(devices.get(board), board, ports[board],
                                    firmware, version, mhz, baud)
        if problems:
            raise ValueError("candidate-role preflight failed: " + "; ".join(problems))
    role_b = devices.get("Board B", {})
    role_b_info = role_b.get("firmware_status", {}) if isinstance(role_b, dict) else {}
    if (not isinstance(role_b_info, dict)
            or role_b_info.get("tx_window_ms") != 0
            or role_b_info.get("shutdown_checks_passed") is not True
            or role_b_info.get("tone_gate_off_readback") is not True
            or role_b_info.get("pbus_teardown_ok") is not True
            or role_b_info.get("manual_mode_off_readback") is not True
            or role_b_info.get("wifi_off_readback") is not True
            or role_b_info.get("tx_clock_disable_issued") is not True
            or role_b_info.get("tx_clock_readback") is not False
            or role_b.get("gate_response") != "TG 0 0 0 0"):
        raise ValueError("candidate-role preflight does not prove safe, gate-off Board B .18 state")
    try:
        role_time = _timestamp(role.get("completed_utc"), "candidate-role preflight")
        session_time = _timestamp(session.get("completed_utc"), "completed capture session")
        restore_start = _timestamp(restore.get("created_utc"), "Board C restoration start")
    except ValueError:
        raise
    if role_time < session_time or role_time > restore_start:
        raise ValueError("candidate-role preflight does not occur after capture and before Board C restoration starts")
    return role, digest


def _validate_tx_restoration(path: Path, ports: dict[str, str],
                             role_preflight: Mapping[str, Any],
                             source_candidate: Mapping[str, Any],
                             source_flash_sha256: str,
                             session_id: str) -> dict[str, Any]:
    receipt = _read_object(path, "Board B restoration receipt")
    if (receipt.get("schema") != "sdr8266-iqest-source-association-tx-flash-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("action") != "restore"
            or receipt.get("board") != BOARD_B_ALIAS
            or str(receipt.get("port", "")).upper() != ports["Board B"]
            or receipt.get("firmware_version") != "0.1.18"
            or receipt.get("image_bytes") != TX_RESTORE_BYTES
            or receipt.get("image_sha256") != TX_RESTORE_SHA256
            or receipt.get("readback_sha256") != TX_RESTORE_SHA256
            or receipt.get("write_readback_result") != "PASS"
            or str(receipt.get("source_flash_receipt_sha256", "")).casefold()
            != source_flash_sha256.casefold()
            or receipt.get("build_receipt_file") != TX_RESTORE_BUILD_PATH.name
            or receipt.get("build_receipt_sha256") != TX_RESTORE_BUILD_SHA256
            or receipt.get("gate_query_session_id") != session_id
            or receipt.get("postflash_gate_response") != "TG 0 0 0 0"):
        raise ValueError("Board B restoration receipt lacks explicit TX GATE? commands or exact TX .18 full-image readback")
    for phase, version, response in (
            ("source-restore-preflash", "0.1.19", receipt.get("preflash_gate_response")),
            ("source-restore-prewrite", "0.1.19", receipt.get("prewrite_gate_response")),
            ("source-restore-postflash", "0.1.18", receipt.get("postflash_gate_response"))):
        short_phase = phase.removeprefix("source-restore-")
        validate_gate_query_evidence(
            receipt.get(f"{short_phase}_gate_query_evidence"),
            port=ports["Board B"], firmware_version=version, response=response,
            receipt_context=f"{session_id}:{phase}", phase=phase,
        )
    build_path = ROOT / TX_RESTORE_BUILD_PATH
    image_path = ROOT / TX_RESTORE_IMAGE_PATH
    if (_sha256(build_path.read_bytes()) != TX_RESTORE_BUILD_SHA256
            or _sha256(image_path.read_bytes()) != TX_RESTORE_SHA256
            or image_path.stat().st_size != TX_RESTORE_BYTES):
        raise ValueError("repository TX .18 restoration build or image does not match its pinned identity")
    pre = receipt.get("prewrite_info")
    post = receipt.get("postflash_info")
    if (not isinstance(pre, dict) or pre.get("version") != "0.1.19"
            or pre.get("firmware") != "sdr8266-tx-fixed-2412"
            or pre.get("chip") != "ESP8266EX" or pre.get("radio") != "off"
            or pre.get("tx_window_ms") != 0
            or pre.get("shutdown_checks_passed") is not True
            or pre.get("tone_gate_off_readback") is not True
            or pre.get("pbus_teardown_ok") is not True
            or pre.get("manual_mode_off_readback") is not True
            or pre.get("wifi_off_readback") is not True
            or pre.get("tx_clock_disable_issued") is not True
            or pre.get("tx_clock_readback") is not False
            or receipt.get("prewrite_gate_response") != "TG 0 0 0 0 63"
            or not isinstance(post, dict) or post.get("version") != "0.1.18"
            or post.get("firmware") != "sdr8266-tx-fixed-2412"
            or post.get("chip") != "ESP8266EX" or post.get("radio") != "off"
            or post.get("tx_window_ms") != 0
            or post.get("shutdown_checks_passed") is not True
            or post.get("tone_gate_off_readback") is not True
            or post.get("pbus_teardown_ok") is not True
            or post.get("manual_mode_off_readback") is not True
            or post.get("wifi_off_readback") is not True
            or post.get("tx_clock_disable_issued") is not True
            or post.get("tx_clock_readback") is not False):
        raise ValueError("Board B restore does not prove safe .19 prewrite state and .18 off readback")
    candidate_identity = source_candidate.get("device_identity_sha256")
    if (not isinstance(candidate_identity, str)
            or str(receipt.get("device_identity_sha256", "")).casefold()
            != candidate_identity.casefold()):
        raise ValueError("Board B .18 restoration does not bind the exact TX .19 source specimen receipt")
    role_b = role_preflight.get("devices_by_board", {}).get("Board B", {})
    role_info = role_b.get("firmware_status", {}) if isinstance(role_b, dict) else {}
    if (not isinstance(role_info, dict) or role_info.get("version") != "0.1.18"
            or role_b.get("gate_response") != "TG 0 0 0 0"
            or role_b.get("radio_off_verified") is not True):
        raise ValueError("post-.19 restore role preflight does not prove Board B TX .18 gate-off")
    return receipt


def _validate_rx_restore(path: Path, session: Mapping[str, Any], flash: Mapping[str, Any],
                         ports: dict[str, str], role_path: Path,
                         role_sha256: str, final_state_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    restore = _read_object(path, "Board C restoration receipt")
    role = _read_object(role_path, "candidate-role pre-restore preflight")
    final_state = _read_object(final_state_path, "final all-board off receipt")
    # This shared proof checks image/readback/build/flash provenance, Board A/B
    # source-off at C's write, and exact/fresh A/B/C post-restore identities.
    context = {"candidate_role_preflight_sha256": role_sha256}
    restore_errors = restoration_checks._check_restoration_identity(
        restore, dict(session), ports, dict(flash), context,
    )
    if restore_errors:
        raise ValueError("Board C .15 restoration proof failed: " + "; ".join(restore_errors))
    source_errors = restoration_checks._check_restore_source_off(restore, ports)
    if source_errors:
        raise ValueError("Board C restore prewrite A/B source-off proof failed: " + "; ".join(source_errors))
    state_errors = restoration_checks._check_restored_state(final_state, ports, restore)
    if state_errors:
        raise ValueError("final A/B/C identity/radio-off receipt failed: " + "; ".join(state_errors))
    if (restore.get("candidate_role_preflight_file") != role_path.name
            or str(restore.get("candidate_role_preflight_sha256", "")).casefold()
            != role_sha256.casefold()):
        raise ValueError("Board C restoration does not bind the exact candidate-role preflight")
    build_path = ROOT / RX_RESTORE_BUILD_PATH
    image_path = ROOT / RX_RESTORE_IMAGE_PATH
    if (_sha256(build_path.read_bytes()) != RX_RESTORE_BUILD_SHA256
            or _sha256(image_path.read_bytes()) != restore_tool.RESTORE_SHA256
            or image_path.stat().st_size != restore_tool.RESTORE_BYTES):
        raise ValueError("repository Board C .15 restoration build or image does not match its pinned identity")
    return restore, final_state


def _validate_lifecycle(session: Mapping[str, Any], tx_restore: Mapping[str, Any],
                         role: Mapping[str, Any], rx_restore: Mapping[str, Any],
                         final_state: Mapping[str, Any]) -> None:
    events = [
        ("capture completion", session.get("completed_utc")),
        ("Board B restoration start", tx_restore.get("created_utc")),
        ("Board B restoration completion", tx_restore.get("completed_utc")),
        ("candidate-role pre-restore preflight", role.get("completed_utc")),
        ("Board C restoration start", rx_restore.get("created_utc")),
        ("Board C restoration completion", rx_restore.get("completed_utc")),
        ("final all-board off receipt", final_state.get("completed_utc")),
    ]
    parsed = [(label, _timestamp(value, label)) for label, value in events]
    for (left_label, left), (right_label, right) in zip(parsed, parsed[1:]):
        if right < left:
            raise ValueError(f"restoration/off lifecycle order is invalid: {right_label} precedes {left_label}")
    age = (datetime.now(timezone.utc) - parsed[-1][1]).total_seconds()
    if age < -60 or age > RESTORED_STATE_MAX_AGE_S:
        raise ValueError("final all-board radio-off state is stale or in the future")


def _validate_candidate_lifecycle(session: Mapping[str, Any],
                                  source_flash: Mapping[str, Any],
                                  runtime_preflight: Mapping[str, Any],
                                  receiver_flash: Mapping[str, Any]) -> None:
    source_done = _timestamp(source_flash.get("completed_utc"), "Board B .19 candidate flash")
    receiver_done = _timestamp(receiver_flash.get("completed_utc"), "Board C .2.2 candidate flash")
    parsed = [
        ("runtime A/B/C role preflight", _timestamp(runtime_preflight.get("completed_utc"), "runtime preflight")),
        ("capture start", _timestamp(session.get("capture_started_utc"), "capture start")),
        ("capture completion", _timestamp(session.get("completed_utc"), "capture completion")),
    ]
    if source_done > parsed[0][1] or receiver_done > parsed[0][1]:
        raise ValueError("candidate flash/readback must precede the fresh runtime role preflight")
    for (left_label, left), (right_label, right) in zip(parsed, parsed[1:]):
        if right < left:
            raise ValueError(f"candidate flash/preflight/capture lifecycle is reversed: {right_label} before {left_label}")


def _session_rows(session: Mapping[str, Any], expected_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows = session.get("rows")
    errors: list[dict[str, Any]] = []
    if not isinstance(rows, list):
        return [], [{"error": "session rows are missing or not an array"}]
    if len(rows) != 72:
        errors.append({"error": "session does not record exactly 72 planned rows",
                       "observed": len(rows), "expected": 72})
    for index, expected in enumerate(expected_rows):
        if index >= len(rows):
            errors.append({"capture_id": expected["capture_id"], "error": "planned row is missing"})
            continue
        row = rows[index]
        if (not isinstance(row, dict)
                or any(row.get(key) != expected[key] for key in (
                    "sequence", "capture_id", "block_id", "block_kind", "slot"))):
            errors.append({"capture_id": expected["capture_id"],
                           "error": "row order or plan assignment differs from frozen schedule"})
    if session.get("completed_captures") != 72:
        errors.append({"error": "completed_captures is not the frozen 72"})
    if session.get("result") != "CAPTURE_COMPLETE_REQUIRES_OFFLINE_FINALIZATION_AND_RESTORATION":
        errors.append({"error": "session disposition is not complete pending offline finalization/restoration"})
    if session.get("failure") is not None:
        errors.append({"error": "session records a first-failure abort", "failure": session.get("failure")})
    return rows, errors


def finalize_session(session_path: Path, plan_path: Path = ROOT / PLAN_PATH,
                     source_restoration_path: Path | None = None,
                     receiver_restoration_path: Path | None = None,
                     candidate_role_preflight_path: Path | None = None,
                     final_state_path: Path | None = None) -> dict[str, Any]:
    """Validate an offline session and score only a fully closed 72-row run."""
    session_path = session_path.resolve()
    session_dir = session_path.parent
    session = _read_object(session_path, "capture session")
    plan, plan_sha256, freeze_sha256 = _validate_plan_and_freeze(session, plan_path)
    expected_rows = _expected_rows(plan)
    ports = _validate_ports(session)
    if session.get("controlled_tx_commanded") is not True:
        raise ValueError(".002 session does not record explicit controlled TX operation")
    if session.get("controlled_tx_command_count") != 12:
        raise ValueError(".002 session must record exactly twelve explicit active source starts")
    session_id = session.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("session lacks a stable session_id")

    result: dict[str, Any] = {
        "schema": RESULT_SCHEMA,
        "experiment": EXPERIMENT,
        "claim_class": "CONTROLLED-SOURCE-ASSOCIATION-IN-ESTIMATOR-CODE",
        "created_utc": _utc_now(),
        "result": "INCONCLUSIVE",
        "scientific_result": "NOT-RUN",
        "acquisition_integrity": "NOT-RUN",
        "source_state_integrity": "NOT-RUN",
        "restoration_integrity": "NOT-RUN",
        "final_radio_off": "NOT-RUN",
        "plan_file": PLAN_PATH.as_posix(),
        "plan_sha256": plan_sha256,
        "source_freeze_file": FREEZE_PATH.as_posix(),
        "source_freeze_sha256": freeze_sha256,
        "session_file": session_path.name,
        "session_sha256": _sha256(session_path.read_bytes()),
        "session_id": session_id,
        "ports_by_board": ports,
        "capture_rows": [],
        "input_errors": [],
        "acquisition_errors": [],
        "source_state_errors": [],
        "scope": plan.get("scope"),
        "interpretation_boundary": (
            "Code-domain source association at this receiver/station only; no independent RF output measurement, "
            "radiative-coupling proof, decoded payload, calibrated RF amplitude, absolute RF/sample rate, "
            "or shared source/receiver clock is established."
        ),
    }
    preflight_path = _safe_sibling(session_dir, session.get("runtime_preflight_file"),
                                   "runtime preflight")
    try:
        runtime_preflight, preflight_sha256 = _validate_runtime_preflight(
            preflight_path, session.get("runtime_preflight_sha256"), ports,
            session_id,
        )
        _build, flash, flash_sha256 = _validate_candidate_build_and_flash(session, session_dir, ports)
        source_candidate, source_flash_sha256 = _validate_tx_candidate(session, session_dir, ports)
        source_flash = source_candidate["flash"]
        _validate_candidate_lifecycle(session, source_flash, runtime_preflight, flash)
    except Exception as exc:
        result["input_errors"].append({"stage": "session-or-preflight", "error": f"{type(exc).__name__}: {exc}"})
        preflight_sha256 = ""
        flash = {}
        flash_sha256 = ""
        source_candidate = {}
        source_flash_sha256 = ""
        source_flash = {}

    rows, row_errors = _session_rows(session, expected_rows)
    result["input_errors"].extend(row_errors)
    bound: dict[str, dict[str, Any]] = {}
    acquisition_errors: list[dict[str, Any]] = []
    source_errors: list[dict[str, Any]] = []
    for index, expected in enumerate(expected_rows):
        if index >= len(rows):
            continue
        row = rows[index]
        if not isinstance(row, dict) or any(row.get(key) != expected[key] for key in (
                "sequence", "capture_id", "block_id", "block_kind", "slot")):
            continue
        label = str(expected["capture_id"])
        capture: dict[str, Any] | None = None
        try:
            if row.get("result") != "PASS":
                raise ValueError("capture row result is not PASS")
            capture_path = _safe_sibling(session_dir, row.get("capture_receipt_file"), "capture receipt")
            replay_path = _safe_sibling(session_dir, row.get("independent_replay_file"), "independent replay")
            capture_sha = _artifact_hash(capture_path, row.get("capture_receipt_sha256"), "capture receipt")
            replay_sha = _artifact_hash(replay_path, row.get("independent_replay_sha256"), "independent replay")
            capture = _read_object(capture_path, "capture receipt")
            if (str(capture.get("plan_sha256", plan_sha256)).casefold() != plan_sha256.casefold()
                    or str(capture.get("capture_id", label)) != label):
                raise ValueError("capture receipt is bound to a different plan or capture ID")
            checked = _capture_code_power(capture_path, replay_path, expected, ports,
                                          session, preflight_sha256, flash_sha256)
            bound[label] = {
                **expected,
                "capture_receipt_file": capture_path.name,
                "capture_receipt_sha256": capture_sha,
                "independent_replay_file": replay_path.name,
                "independent_replay_sha256": replay_sha,
                "raw_wire_sha256": checked["raw_wire_sha256"],
                "complex_sha256": checked["complex_sha256"],
                "power_code2": checked["power_code2"],
                "timing": checked["timing"],
                "cycle_timing": checked["cycle_timing"],
            }
        except Exception as exc:
            acquisition_errors.append({"capture_id": label,
                                       "error": f"{type(exc).__name__}: {exc}"})
        if capture is not None and preflight_sha256:
            try:
                _validate_source_control(row, expected, capture, ports, session_id,
                                         plan_sha256, preflight_sha256)
            except Exception as exc:
                source_errors.append({"capture_id": label,
                                      "error": f"{type(exc).__name__}: {exc}"})

    result["capture_rows"] = [bound[row["capture_id"]] for row in expected_rows
                               if row["capture_id"] in bound]
    result["acquisition_errors"] = acquisition_errors
    result["source_state_errors"] = source_errors
    result["acquisition_integrity"] = "PASS" if len(bound) == 72 and not acquisition_errors else (
        "FAIL" if acquisition_errors else "INCONCLUSIVE")
    result["source_state_integrity"] = "PASS" if len(bound) == 72 and not source_errors else (
        "FAIL" if source_errors else "INCONCLUSIVE")

    restoration_errors: list[dict[str, Any]] = []
    final_off_errors: list[dict[str, Any]] = []
    final_off_status = "NOT-RUN"
    if receiver_restoration_path and final_state_path:
        try:
            rx_restore_for_off = _read_object(
                receiver_restoration_path.resolve(), "Board C restoration receipt for final-off check",
            )
            final_state_for_off = _read_object(
                final_state_path.resolve(), "final all-board off receipt",
            )
            off_problems = restoration_checks._check_restored_state(
                final_state_for_off, ports, rx_restore_for_off,
            )
            if off_problems:
                final_off_status = "FAIL"
                final_off_errors.extend({"error": problem} for problem in off_problems)
            else:
                final_off_status = "PASS"
                result["final_all_board_state_file"] = final_state_path.name
                result["final_all_board_state_sha256"] = _sha256(
                    final_state_path.resolve().read_bytes(),
                )
        except FileNotFoundError as exc:
            final_off_status = "INCONCLUSIVE"
            final_off_errors.append({"error": f"{type(exc).__name__}: {exc}"})
        except Exception as exc:
            final_off_status = "FAIL"
            final_off_errors.append({"error": f"{type(exc).__name__}: {exc}"})
    else:
        final_off_status = "INCONCLUSIVE"
        final_off_errors.append({"error": "Board C restore and fresh final all-board state receipts are required for the independent radio-off gate"})
    result["final_radio_off"] = final_off_status
    result["final_off_errors"] = final_off_errors

    restoration_inputs_present = all((source_restoration_path, receiver_restoration_path,
                                      candidate_role_preflight_path, final_state_path))
    if restoration_inputs_present:
        try:
            tx_restore_path = source_restoration_path.resolve()  # type: ignore[union-attr]
            role_path = candidate_role_preflight_path.resolve()  # type: ignore[union-attr]
            rx_restore_path = receiver_restoration_path.resolve()  # type: ignore[union-attr]
            state_path = final_state_path.resolve()  # type: ignore[union-attr]
            for path, label in ((tx_restore_path, "Board B restoration"),
                                (role_path, "candidate-role preflight"),
                                (rx_restore_path, "Board C restoration"),
                                (state_path, "final all-board off receipt")):
                if not path.is_file():
                    raise FileNotFoundError(f"{label} file is missing")
            role = _read_object(role_path, "candidate-role pre-restore preflight")
            tx_restore = _validate_tx_restoration(
                tx_restore_path, ports, role, source_candidate, source_flash_sha256,
                session_id,
            )
            role, role_sha256 = _validate_candidate_role_preflight(role_path,
                                                                   _read_object(rx_restore_path, "Board C restoration"),
                                                                   session, ports)
            rx_restore, final_state = _validate_rx_restore(
                rx_restore_path, session, flash, ports, role_path, role_sha256, state_path,
            )
            _validate_lifecycle(session, tx_restore, role, rx_restore, final_state)
            result.update({
                "source_build_receipt_file": TX_BUILD_RECEIPT_PATH.as_posix(),
                "source_build_receipt_sha256": TX_BUILD_RECEIPT_SHA256,
                "source_flash_receipt_file": session.get("source_flash_receipt_file"),
                "source_flash_receipt_sha256": source_flash_sha256,
                "restoration_integrity": "PASS",
                "final_radio_off": "PASS",
                "source_restoration_file": tx_restore_path.name,
                "source_restoration_sha256": _sha256(tx_restore_path.read_bytes()),
                "candidate_role_preflight_file": role_path.name,
                "candidate_role_preflight_sha256": role_sha256,
                "receiver_restoration_file": rx_restore_path.name,
                "receiver_restoration_sha256": _sha256(rx_restore_path.read_bytes()),
            })
        except Exception as exc:
            restoration_errors.append({"error": f"{type(exc).__name__}: {exc}"})
    result["restoration_errors"] = restoration_errors
    if restoration_inputs_present:
        result["restoration_integrity"] = "FAIL" if restoration_errors else "PASS"
    else:
        result["restoration_integrity"] = "INCONCLUSIVE"
        restoration_errors.append({"error": "both restorations, candidate-role preflight and final-off receipt are required for restoration closeout"})
        result["restoration_errors"] = restoration_errors

    if (result["input_errors"] or acquisition_errors or source_errors or len(bound) != 72
            or result["restoration_integrity"] != "PASS"
            or result["final_radio_off"] != "PASS"):
        result["result"] = "INCONCLUSIVE"
        result["scientific_result"] = "NOT-RUN"
        result["experiment_closeout"] = "INCOMPLETE-OR-RESTORATION-NOT-PROVEN"
        result["reason"] = "One or more frozen operational gates failed or are incomplete; no scientific score was run."
        return result

    active_blocks: list[dict[str, float]] = []
    sham_blocks: list[dict[str, float]] = []
    for block in plan["schedule"]:
        capture_map = {capture["slot"]: bound[capture["capture_id"]]
                       for capture in block["captures"]}
        middle_slot = "on" if block["kind"] == "active" else "sham-center"
        target = active_blocks if block["kind"] == "active" else sham_blocks
        target.append({
            "off_before_code_power": capture_map["off-before"]["power_code2"],
            "middle_code_power": capture_map[middle_slot]["power_code2"],
            "off_after_code_power": capture_map["off-after"]["power_code2"],
        })
    score = score_off_on_off_blocks(
        active_blocks, sham_blocks=sham_blocks,
        acquisition_integrity="PASS", source_state_integrity="PASS",
    )
    result["score_schema"] = score["schema"]
    result["score_scope"] = score["scope"]
    for key, value in score.items():
        if key not in {"schema", "claim_class", "result", "scientific_result",
                       "acquisition_integrity", "source_state_integrity", "scope"}:
            result[key] = value
    result["result"] = score["result"]
    result["scientific_result"] = score["scientific_result"]
    result["acquisition_integrity"] = score["acquisition_integrity"]
    result["source_state_integrity"] = score["source_state_integrity"]
    result["result_scope"] = "SCIENTIFIC_GATES_AND_PHYSICAL_CLOSEOUT"
    result["experiment_closeout"] = "PASS"
    result["restoration_integrity"] = "PASS"
    result["final_radio_off"] = "PASS"
    result["capture_rows"] = [bound[row["capture_id"]] for row in expected_rows]
    result["active_blocks"] = active_blocks
    result["sham_blocks"] = sham_blocks
    return result


def write_final_result(session_path: Path, output_path: Path,
                       source_restoration_path: Path | None = None,
                       receiver_restoration_path: Path | None = None,
                       candidate_role_preflight_path: Path | None = None,
                       final_state_path: Path | None = None,
                       plan_path: Path = ROOT / PLAN_PATH) -> dict[str, Any]:
    output_path = output_path.resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing finalization receipt {output_path}")
    result = finalize_session(
        session_path, plan_path, source_restoration_path,
        receiver_restoration_path, candidate_role_preflight_path, final_state_path,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(_json_bytes(result))
    return result
