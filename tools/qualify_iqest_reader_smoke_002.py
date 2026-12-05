#!/usr/bin/env python3
"""Run one frozen source-off capture to qualify the .2.2 buffered reader."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from tools import (  # noqa: E402
    capture_iqest_raw_registers as capture_tool,
    flash_iqest_raw_candidate as flash_tool,
    freeze_iqest_source_association_002 as protocol_freeze,
    prepare_iqest_raw_candidate_rom_identity as rom_tool,
    preflight_iqest_source_association as preflight_tool,
    qualify_iqest_command_accept_timing as parent_qualification,
    replay_iqest_raw_register_capture as replay_tool,
    restore_iqest_raw_candidate_v2 as restore_tool,
)
from sdr8266.rxwire import disarm_rx  # noqa: E402
from sdr8266.txcontrol import _safe_shutdown  # noqa: E402


PLAN_PATH = Path("research/iqest-source-association-002/reader-smoke-001/plan.json")
METHOD_PATH = Path("research/iqest-source-association-002/reader-smoke-001/METHOD.md")
RUNNER_PATH = Path("tools/qualify_iqest_reader_smoke_002.py")
FINALIZER_PATH = Path("tools/finalize_iqest_reader_smoke_002.py")
TEST_PATH = Path("tests/test_iqest_reader_smoke_002.py")
PLAN_SHA256 = "401AAEC9927E769425CBBEF2A10E6DC1620BD59A449F4FDC0F552CFA3E1881E8"
SESSION_SCHEMA = "sdr8266-iqest-buffered-reader-smoke-session-v1"
RESULT_SCHEMA = "sdr8266-iqest-buffered-reader-smoke-result-v1"
EXPERIMENT = "IQEST-SOURCE-ASSOCIATION-002-READER-SMOKE-001"
EVIDENCE_ROOT = ROOT / "evidence" / "physical" / "iqest-source-association-002" / "reader-smoke-001"
BUILD_RECEIPT_PATH = protocol_freeze.BUILD_RECEIPT_PATH
BUILD_RECEIPT_SHA256 = protocol_freeze.BUILD_RECEIPT_SHA256
IMAGE_SHA256 = protocol_freeze.IMAGE_SHA256
MAX_ACK_NS = 200_000_000
MAX_R5_BEGIN_NS = 200_000_000
TRANSFER_TIMEOUT_S = 5.0
PORT_RE = re.compile(r"COM([1-9][0-9]*)\Z", re.IGNORECASE)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    if temp.exists():
        temp.unlink()
    temp.write_bytes(_json_bytes(value))
    temp.replace(path)


def _load_object(path: Path, label: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _validate_ports(port_a: str, port_b: str, port_c: str) -> dict[str, str]:
    ports = {"Board A": port_a.strip().upper(),
             "Board B": port_b.strip().upper(),
             "Board C": port_c.strip().upper()}
    if any(PORT_RE.fullmatch(value) is None for value in ports.values()):
        raise ValueError("all selected endpoints must be explicit COM locators")
    if len(set(ports.values())) != 3:
        raise ValueError("Board A, Board B and Board C must use distinct ports")
    excluded = {"COM16", "COM27", "COM28"}
    if excluded.intersection(ports.values()):
        raise ValueError("COM16, COM27 and unmatched COM28 are outside this ESP8266 smoke")
    return ports


def _validate_plan(repo: Path = ROOT) -> tuple[dict[str, Any], str]:
    raw = (repo / PLAN_PATH).read_bytes()
    digest = _sha256_bytes(raw)
    if digest != PLAN_SHA256:
        raise ValueError("buffered-reader smoke plan differs from the content-pinned method")
    plan = json.loads(raw)
    if (plan.get("schema") != "sdr8266-iqest-buffered-reader-smoke-plan-v1"
            or plan.get("experiment") != EXPERIMENT
            or plan.get("status") != "FROZEN-NOT-READY"
            or plan.get("capture", {}).get("count") != 1
            or plan.get("capture", {}).get("retry_or_replacement_policy")
            != "None. Any missing, failed, or invalid capture stops the smoke; do not retry or replace the row."
            or plan.get("host_timing_gates", {}).get("rx_accept_endpoint", {}).get("limit_ns") != MAX_ACK_NS
            or plan.get("host_timing_gates", {}).get("r5_rx_begin_endpoint", {}).get("limit_ns") != MAX_R5_BEGIN_NS
            or plan.get("host_timing_gates", {}).get("post_capture_preflight_max_seconds_after_disarm") != 300
            or plan.get("host_timing_gates", {}).get("active_source_transfer_gate", {}).get("limit_ns") != 2_000_000_000
            or plan.get("host_timing_gates", {}).get("active_source_transfer_gate", {}).get("result_for_this_source_off_smoke")
            != "NOT-TESTED; no TX START is issued"):
        raise ValueError("source-off smoke plan profile, one-shot policy, or frozen gates changed")
    candidate = plan.get("candidate", {})
    if (candidate.get("build_receipt_path") != BUILD_RECEIPT_PATH.as_posix()
            or candidate.get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
            or candidate.get("source_commit_at_build") != protocol_freeze.BUILD_SOURCE_COMMIT
            or candidate.get("host_reader_source_sha256") != protocol_freeze.HOST_READER_SOURCE_SHA256
            or candidate.get("host_reader_test_source_commit") != protocol_freeze.HOST_READER_TEST_COMMIT
            or candidate.get("host_reader_test_sha256") != protocol_freeze.HOST_READER_TEST_SHA256
            or candidate.get("host_execution_source_status_at_plan_freeze")
            != protocol_freeze.host_execution_source_status(repo)["status"]
            or candidate.get("image_sha256") != IMAGE_SHA256
            or candidate.get("image_bytes") != 294304
            or candidate.get("map_receipt_path") != protocol_freeze.MAP_RECEIPT_PATH.as_posix()
            or candidate.get("map_receipt_sha256") != protocol_freeze.MAP_RECEIPT_SHA256):
        raise ValueError("source-off smoke plan no longer pins the refreshed .2.2 build/image")
    return plan, digest


def _require_pinned_source_commits_in_head(repo: Path = ROOT,
                                          head: str | None = None) -> str:
    if head is None:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo,
            check=True, capture_output=True, text=True,
        ).stdout.strip()
    if not protocol_freeze._is_ancestor(repo, protocol_freeze.BUILD_SOURCE_COMMIT, head):
        raise ValueError("pinned buffered-reader source commit is not integrated into execution HEAD")
    if not protocol_freeze._is_ancestor(repo, protocol_freeze.HOST_READER_TEST_COMMIT, head):
        raise ValueError("pinned buffered-reader tests are not integrated into execution HEAD")
    return head


def _require_committed_freeze(repo: Path = ROOT) -> dict[str, Any]:
    freeze = protocol_freeze.verify_freeze(repo)
    frozen_files = {
        freeze["plan"]["path"]: freeze["plan"]["sha256"],
        freeze["method"]["path"]: freeze["method"]["sha256"],
        freeze["validator"]["path"]: freeze["validator"]["sha256"],
        freeze["tests"]["path"]: freeze["tests"]["sha256"],
        freeze["buffered_line_reader"]["path"]: freeze["buffered_line_reader"]["sha256"],
        freeze["buffered_line_reader"]["test_path"]: freeze["buffered_line_reader"]["test_sha256"],
    }
    _require_pinned_source_commits_in_head(repo)
    smoke = freeze.get("reader_smoke")
    if not isinstance(smoke, dict):
        raise ValueError("source-association freeze does not bind the one-capture smoke")
    for key in ("method", "plan", "runner", "finalizer", "tests"):
        record = smoke.get(key)
        if not isinstance(record, dict) or not isinstance(record.get("path"), str):
            raise ValueError(f"protocol freeze lacks the reader-smoke {key} identity")
        frozen_files[record["path"]] = record.get("sha256")
    for relative, expected_hash in frozen_files.items():
        try:
            committed = subprocess.run(
                ["git", "show", f"HEAD:{relative}"], cwd=repo,
                check=True, capture_output=True,
            ).stdout
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"frozen execution source is not committed: {relative}") from exc
        if _sha256_bytes(committed) != expected_hash:
            raise ValueError(f"frozen execution source differs from HEAD: {relative}")
    committed_freeze = subprocess.run(
        ["git", "show", "HEAD:research/iqest-source-association-002/plan-freeze.json"],
        cwd=repo, check=True, capture_output=True,
    ).stdout
    if committed_freeze != (repo / protocol_freeze.FREEZE_PATH).read_bytes():
        raise ValueError("protocol freeze receipt must be committed before physical smoke execution")
    return freeze


def _validate_timing_gates(capture: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    measurements = capture.get("measurements")
    timing = measurements.get("host_capture_timing") if isinstance(measurements, dict) else None
    problems: list[str] = []
    if (not isinstance(timing, dict)
            or timing.get("clock_domain") != "host time.perf_counter_ns; serial API and host-read observations"
            or timing.get("timestamps_are_wire_times") is not False):
        return ({"rx_accept_endpoint": {"result": "FAIL"},
                 "r5_rx_begin_endpoint": {"result": "FAIL"},
                 "active_tx_start_to_capture_return": "NOT-TESTED; no TX START was issued"},
                ["host timing does not declare the monotonic host-observation clock domain"])

    def endpoint(name: str, start_key: str, end_key: str, limit_ns: int) -> dict[str, Any]:
        start = timing.get(start_key)
        end = timing.get(end_key)
        if any(type(value) is not int for value in (start, end)):
            problems.append(f"{name} lacks integer host endpoint timestamps")
            return {"start_field": start_key, "end_field": end_key,
                    "limit_ns": limit_ns, "result": "FAIL"}
        elapsed = end - start
        passed = 0 <= elapsed <= limit_ns
        if not passed:
            problems.append(f"{name} elapsed {elapsed} ns exceeds or reverses its {limit_ns} ns gate")
        return {"start_field": start_key, "end_field": end_key,
                "start_ns": start, "end_ns": end, "elapsed_ns": elapsed,
                "limit_ns": limit_ns, "result": "PASS" if passed else "FAIL"}

    ack = endpoint(
        "CAPTURE-write-start-to-RX_ACCEPT-complete",
        "capture_request_write_api_start_perf_counter_ns",
        "rx_accept_line_complete_perf_counter_ns", MAX_ACK_NS,
    )
    begin = endpoint(
        "R5-CAPTURE-write-complete-to-RX_BEGIN-complete",
        "capture_request_write_api_return_perf_counter_ns",
        "rx_begin_line_complete_perf_counter_ns", MAX_R5_BEGIN_NS,
    )
    begin_first = timing.get("rx_begin_first_byte_read_perf_counter_ns")
    begin_complete = timing.get("rx_begin_line_complete_perf_counter_ns")
    if type(begin_first) is not int or type(begin_complete) is not int or begin_first > begin_complete:
        problems.append("RX_BEGIN first-byte diagnostic is missing or later than line completion")
    if measurements.get("capture_acceptance_state") != "accepted":
        problems.append("capture did not receive the expected complete early RX_ACCEPT_RAWREG ACK")
    if measurements.get("rx_begin_received") is not True:
        problems.append("capture did not receive the post-acquisition RX_BEGIN_RAWREG header")
    return ({
        "clock_domain": timing["clock_domain"],
        "timestamps_are_wire_times": False,
        "rx_accept_endpoint": ack,
        "r5_rx_begin_endpoint": begin,
        "rx_begin_first_byte_read_perf_counter_ns": begin_first,
        "active_tx_start_to_capture_return": "NOT-TESTED; no TX START was issued",
    }, problems)


def _capture_contract_problems(capture: dict[str, Any], replay: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    gates, timing_problems = _validate_timing_gates(capture)
    integrity_problems = parent_qualification._capture_gate_problems(capture, replay)
    problems = timing_problems + integrity_problems
    if capture.get("firmware_readback_provenance", {}).get("image_sha256") != IMAGE_SHA256:
        problems.append("capture firmware readback provenance differs from the exact pinned .2.2 image")
    if replay.get("input_capture_receipt_result") != "PASS":
        problems.append("independent replay is not bound to a complete passing capture receipt")
    return gates, problems


def _artifact_record(path: Path, parent: Path) -> dict[str, str]:
    return {"file": path.relative_to(parent).as_posix(), "sha256": _sha256(path)}


def _validate_output_dir(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(EVIDENCE_ROOT.resolve()):
        raise ValueError("smoke output directory must be under the dedicated evidence/physical path")
    if resolved.exists():
        raise FileExistsError(f"refusing to overwrite existing smoke output {resolved}")
    return resolved


def _parse_utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} lacks a UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} has an invalid UTC timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label} timestamp has no timezone")
    return parsed.astimezone(timezone.utc)


def _check_baseline_preflight(receipt: dict[str, Any], ports: dict[str, str]) -> list[str]:
    if (receipt.get("schema") != "sdr8266-e4-board-c-v2-identity-preflight-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("ports_by_board") != ports
            or receipt.get("serial_accessed") is not True):
        return ["fresh preflash .15 all-board identity/off receipt did not PASS for the selected roles"]
    devices = receipt.get("devices_by_board")
    if not isinstance(devices, dict):
        return ["preflash baseline lacks A/B/C identity records"]
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
    }
    problems: list[str] = []
    for board, (firmware, version, cpu_mhz, baud) in profiles.items():
        device = devices.get(board)
        status = device.get("firmware_status") if isinstance(device, dict) else None
        if (not isinstance(device, dict) or device.get("status_result") != "PASS"
                or device.get("port_locator") != ports.get(board)
                or device.get("radio_off_verified") is not True
                or device.get("host_baud") != baud
                or not isinstance(status, dict)
                or status.get("chip") != "ESP8266EX"
                or status.get("flash_bytes") != 4 * 1024 * 1024
                or status.get("firmware") != firmware
                or status.get("version") != version
                or status.get("cpu_mhz") != cpu_mhz
                # A/B expose the host transport baud only in this identity
                # receipt; their pinned INFO payloads omit serial_baud. C's
                # rawburst INFO reports the firmware serial baud directly.
                or (("serial_baud" in status) if board in {"Board A", "Board B"}
                    else status.get("serial_baud") != baud)
                or status.get("radio") != "off"):
            problems.append(
                f"{board} does not match its exact pinned preflash identity, host-baud, and radio-off profile"
            )
    board_b = devices.get("Board B", {})
    b_status = board_b.get("firmware_status", {}) if isinstance(board_b, dict) else {}
    if (not isinstance(b_status, dict) or type(b_status.get("tx_window_ms")) is not int
            or b_status.get("tx_window_ms") != 0
            or board_b.get("gate_response") != "TG 0 0 0 0"
            or board_b.get("commands_attempted") != ["INFO", "TX GATE?"]
            or not _safe_shutdown(b_status)):
        problems.append(
            "Board B lacks the exact INFO, TX GATE?, gate-off, or safe-shutdown receipt contract"
        )
    if receipt.get("physical_operations", {}).get("flash_write") is not False:
        problems.append("preflash baseline does not prove it preceded candidate flash write")
    return problems


def _check_candidate_preflight_018(receipt: dict[str, Any],
                                   ports: dict[str, str]) -> list[str]:
    problems = parent_qualification._check_preflight(receipt, ports)
    devices = receipt.get("devices_by_board")
    board_b = devices.get("Board B") if isinstance(devices, dict) else None
    status = board_b.get("firmware_status") if isinstance(board_b, dict) else None
    if (not isinstance(board_b, dict) or not isinstance(status, dict)
            or board_b.get("port_locator") != ports.get("Board B")
            or board_b.get("radio_off_verified") is not True
            or status.get("firmware") != "sdr8266-tx-fixed-2412"
            or status.get("version") != "0.1.18"
            or status.get("chip") != "ESP8266EX"
            or status.get("flash_bytes") != 4 * 1024 * 1024
            or status.get("cpu_mhz") != 80
            or status.get("radio") != "off"
            or type(status.get("tx_window_ms")) is not int
            or status.get("tx_window_ms") != 0
            or board_b.get("gate_response") != "TG 0 0 0 0"
            or not _safe_shutdown(status)):
        problems.append("Board B candidate-role status must be TX 0.1.18, exact gate-off and safe shutdown")
    return problems


def _validate_flash_chain(port_c: str, image_path: Path | None, build_path: Path,
                          baseline_path: Path, rom_path: Path,
                          flash_path: Path,
                          expected_ports: dict[str, str]) -> dict[str, Any]:
    image_path = image_path.resolve() if image_path is not None else None
    baseline_path = baseline_path.resolve()
    rom_path = rom_path.resolve()
    flash_path = flash_path.resolve()
    for path, label in ((baseline_path, "preflash baseline"), (rom_path, "ROM identity"),
                        (flash_path, "candidate flash receipt")):
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError(f"{label} receipt must be an existing repository file")
    image_receipt = protocol_freeze.read_json(build_path)
    image_rel = image_receipt.get("image", {}).get("path")
    if image_rel != "specimens/rx/.pio/build/rxrawreg160accept/firmware.bin":
        raise ValueError("refreshed build receipt image path differs from the frozen candidate")
    if image_path is not None:
        if not image_path.is_file():
            raise FileNotFoundError("pinned .2.2 firmware.bin is absent; supply its local build artifact")
        if image_path != (ROOT / image_rel).resolve():
            raise ValueError("image path must be the exact local artifact named by the build receipt")

    baseline_port, baseline, baseline_completed = rom_tool.validate_baseline(
        port_c, baseline_path,
    )
    if baseline_port != port_c.upper():
        raise ValueError("preflash baseline does not bind the selected Board C port")
    # validate_baseline has already checked the role-map syntax; restore the
    # exact selected map from that receipt for the full profile comparison.
    baseline_ports = baseline.get("ports_by_board")
    if not isinstance(baseline_ports, dict) or baseline_ports != expected_ports:
        raise ValueError("preflash baseline lacks its Board A/B/C port map")
    baseline_problems = _check_baseline_preflight(baseline, baseline_ports)
    if baseline_problems:
        raise ValueError("preflash .15/off baseline rejected: " + "; ".join(baseline_problems))
    rom = restore_tool._validate_rom_identity(rom_path, port_c.upper(), baseline_path)
    # The flash tool revalidates all three original profiles and checks the
    # source-bound image bytes before any esptool command. Its validation path
    # is intentionally invoked with a new, not-yet-existing output placeholder.
    if image_path is not None:
        flash_tool.validate_inputs(
            port_c, image_path, build_path, baseline_path,
            flash_path.parent / ".flash-validation-must-not-exist.json",
        )
    flash = _load_object(flash_path, "candidate flash/readback receipt")
    if (flash.get("schema") != "sdr8266-iqest-rawreg-flash-v1"
            or flash.get("result") != "PASS"
            or flash.get("port") != port_c.upper()
            or flash.get("board") != "Board C/right Wemos D1 mini"
            or flash.get("firmware_version") != "0.2.2-rawreg"
            or flash.get("image_sha256") != IMAGE_SHA256
            or flash.get("readback_sha256") != IMAGE_SHA256
            or flash.get("readback_result") != "PASS"
            or flash.get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
            or flash.get("identity_preflight_file") != baseline_path.name
            or flash.get("identity_preflight_sha256") != _sha256(baseline_path)
            or flash.get("preflight_result") != "PASS"
            or flash.get("preflight_radio_off") is not True):
        raise ValueError("flash receipt does not bind the exact candidate image and fresh .15 baseline")
    if (rom.get("result") != "PASS"
            or rom.get("port") != port_c.upper()
            or rom.get("chip_family") != "ESP8266EX"
            or rom.get("identity_preflight_sha256") != _sha256(baseline_path)):
        raise ValueError("positive Board C ROM identity is missing or bound to another baseline")
    baseline_at = _parse_utc(baseline_completed, "preflash baseline")
    rom_at = _parse_utc(rom.get("completed_utc"), "ROM identity")
    flash_created = _parse_utc(flash.get("created_utc"), "candidate flash receipt")
    flash_completed = _parse_utc(flash.get("completed_utc"), "candidate flash receipt")
    if not baseline_at <= rom_at <= flash_created <= flash_completed:
        raise ValueError("baseline, ROM identity and exact-image flash receipts are out of order")
    return {
        "baseline": baseline,
        "baseline_path": baseline_path,
        "baseline_sha256": _sha256(baseline_path),
        "rom": rom,
        "rom_path": rom_path,
        "rom_sha256": _sha256(rom_path),
        "flash": flash,
        "flash_path": flash_path,
        "flash_sha256": _sha256(flash_path),
    }


def run_smoke(port_a: str, port_b: str, port_c: str,
              build_receipt_path: Path, image_path: Path,
              baseline_preflight_path: Path, rom_identity_path: Path,
              flash_receipt_path: Path, output_dir: Path) -> dict[str, Any]:
    """Run a single source-off capture, with no source-control commands or retries."""
    ports = _validate_ports(port_a, port_b, port_c)
    output_dir = _validate_output_dir(output_dir)
    plan, plan_hash = _validate_plan()
    _require_committed_freeze()

    build_path = build_receipt_path.resolve()
    flash_source_path = flash_receipt_path.resolve()
    if build_path != (ROOT / BUILD_RECEIPT_PATH).resolve():
        raise ValueError("runner requires the exact refreshed buffered-reader .2.2 build receipt")
    if not flash_source_path.is_relative_to(ROOT):
        raise ValueError("candidate flash/readback receipt must be inside the repository")
    build_record = protocol_freeze.validate_candidate_build(ROOT)
    if _sha256(build_path) != BUILD_RECEIPT_SHA256:
        raise ValueError("refreshed .2.2 build receipt SHA-256 differs from the frozen receipt")
    flash_chain = _validate_flash_chain(
        ports["Board C"], image_path, build_path, baseline_preflight_path,
        rom_identity_path, flash_source_path, ports,
    )
    image_sha, _, _ = capture_tool._load_flash_provenance(ports["Board C"], build_path, flash_source_path)
    if image_sha.upper() != IMAGE_SHA256:
        raise ValueError("candidate flash/readback does not bind the frozen .2.2 image")

    output_dir.mkdir(parents=True, exist_ok=False)
    session_path = output_dir / "session.json"
    flash_copy = output_dir / "candidate-flash.json"
    shutil.copyfile(flash_source_path, flash_copy)
    baseline_copy = output_dir / "preflash-baseline.json"
    rom_copy = output_dir / "rom-identity.json"
    shutil.copyfile(flash_chain["baseline_path"], baseline_copy)
    shutil.copyfile(flash_chain["rom_path"], rom_copy)
    session: dict[str, Any] = {
        "schema": SESSION_SCHEMA,
        "claim_class": "SOURCE-OFF-BUFFERED-READER-AND-FINITE-CAPTURE-QUALIFICATION",
        "experiment": EXPERIMENT,
        "result": "IN_PROGRESS",
        "created_utc": _utc_now(),
        "updated_utc": _utc_now(),
        "plan_file": PLAN_PATH.as_posix(),
        "plan_sha256": plan_hash,
        "method_file": METHOD_PATH.as_posix(),
        "ports_by_board": ports,
        "candidate_build_receipt_file": BUILD_RECEIPT_PATH.as_posix(),
        "candidate_build_receipt_sha256": BUILD_RECEIPT_SHA256,
        "build_receipt_sha256": BUILD_RECEIPT_SHA256,
        "candidate_build_source_commit": build_record["source_commit_at_build"],
        "candidate_image_sha256": IMAGE_SHA256,
        "candidate_image_bytes": 294304,
        "candidate_flash_receipt_file": flash_copy.name,
        "candidate_flash_receipt_sha256": _sha256(flash_copy),
        "preflash_baseline_file": baseline_copy.name,
        "preflash_baseline_sha256": _sha256(baseline_copy),
        "preflash_rom_identity_file": rom_copy.name,
        "preflash_rom_identity_sha256": _sha256(rom_copy),
        "controlled_tx_commanded": False,
        "controlled_tx_command_count": 0,
        "active_tx_start_to_capture_return_gate": "NOT-TESTED; no TX START was issued",
        "capture_attempt_count": 0,
        "captures": [],
        "capture_gate_result": "NOT-RUN",
        "restoration_result": "REQUIRED",
        "problems": [],
        "scope": "One finite Board C capture with Board B source-off; no source TX command and no retry.",
    }
    _atomic_json(session_path, session)

    pre_path = output_dir / "pre-capture-preflight.json"
    pre_record: dict[str, Any] | None = None
    capture_receipt_path = output_dir / "capture-01.capture.json"
    replay_path = output_dir / "capture-01.replay.json"
    row: dict[str, Any] = {"capture_id": "capture-01", "result": "NOT-RUN"}
    disarm_record: dict[str, Any] = {"result": "NOT-RUN"}
    post_record: dict[str, Any] = {"result": "NOT-RUN"}
    problems: list[str] = []
    capture_attempted = False

    try:
        pre = preflight_tool.run_preflight(
            ports["Board A"], ports["Board B"], ports["Board C"], pre_path,
        )
        pre_problems = _check_candidate_preflight_018(pre, ports)
        pre_completed = _parse_utc(pre.get("completed_utc"), "post-flash candidate preflight")
        if pre_completed < _parse_utc(flash_chain["flash"].get("completed_utc"), "candidate flash receipt"):
            pre_problems.append("candidate receiver preflight predates the exact-image flash readback")
        pre_record = {**_artifact_record(pre_path, output_dir),
                      "result": pre.get("result"), "completed_utc": pre.get("completed_utc"),
                      "problems": pre_problems}
        session["pre_capture_preflight"] = pre_record
        session["pre_capture_source_off_verified"] = not pre_problems
        _atomic_json(session_path, session)
        if pre_problems:
            problems.extend(f"pre-capture preflight: {item}" for item in pre_problems)
            raise RuntimeError("pre-capture identity/source-off preflight failed")

        prefix = output_dir / "capture-01"
        session["capture_attempt_count"] = 1
        session["capture_started_utc"] = _utc_now()
        capture_attempted = True
        _atomic_json(session_path, session)
        capture = capture_tool.run_capture(
            ports["Board C"], prefix, build_path, flash_copy,
            timeout_s=TRANSFER_TIMEOUT_S,
        )
        session["capture_return_utc"] = _utc_now()
        _atomic_json(session_path, session)
        if not capture_receipt_path.is_file():
            raise RuntimeError("capture tool returned without writing the expected receipt")
        replay = replay_tool.replay_capture(capture_receipt_path, replay_path)
        gate_record, capture_problems = _capture_contract_problems(capture, replay)
        if capture_problems:
            problems.extend(capture_problems)
        row = {
            "capture_id": "capture-01",
            "result": "PASS" if not capture_problems else "FAIL",
            "capture_artifact": _artifact_record(capture_receipt_path, output_dir),
            "replay_artifact": _artifact_record(replay_path, output_dir),
            "raw_wire_file": capture.get("raw_wire_file"),
            "raw_wire_sha256": capture.get("raw_wire_sha256"),
            "timing_gates": gate_record,
            "problems": capture_problems,
        }
    except Exception as exc:
        # One shot only: preserve any durable attempt record and never issue a
        # replacement CAPTURE request after an error or uncertain outcome.
        problems.append(f"one-shot capture/preflight failed: {type(exc).__name__}: {exc}")
        attempt_file = getattr(exc, "failure_receipt_file", None)
        if isinstance(attempt_file, str) and (output_dir / attempt_file).is_file():
            row["attempt_artifact"] = _artifact_record(output_dir / attempt_file, output_dir)
        if capture_receipt_path.is_file():
            row["capture_artifact"] = _artifact_record(capture_receipt_path, output_dir)
            try:
                partial_capture = _load_object(capture_receipt_path, "partial capture receipt")
                wire_name = partial_capture.get("raw_wire_file")
                wire_path = (output_dir / wire_name) if isinstance(wire_name, str) else None
                if wire_path is not None and wire_path.is_file():
                    row["raw_wire_file"] = wire_name
                    row["raw_wire_sha256"] = _sha256(wire_path)
            except (OSError, ValueError, json.JSONDecodeError):
                pass
        if replay_path.is_file():
            row["replay_artifact"] = _artifact_record(replay_path, output_dir)
        row["result"] = "INCONCLUSIVE" if capture_attempted else "NOT-RUN"
        row["problems"] = [problems[-1]]
    except KeyboardInterrupt:
        problems.append("operator interrupted the one-shot capture; no retry was issued")
        row["result"] = "INCONCLUSIVE" if capture_attempted else "NOT-RUN"
        interrupted_path = output_dir / "capture-01.interrupted.json"
        partial_wire = output_dir / "capture-01.partial.s26wire"
        capture_attempt_path = output_dir / "capture-01.attempt.json"
        interrupted = {
            "schema": "sdr8266-iqest-buffered-reader-smoke-interrupted-attempt-v1",
            "result": "INCONCLUSIVE",
            "capture_attempt_count": session.get("capture_attempt_count"),
            "capture_command_may_have_reached_receiver": bool(capture_attempted),
            "capture_outcome": "UNKNOWN; capture may have started and was interrupted",
            "capture_buffer_persistence": (
                "INTEGRATED: capture_rx persists reader-buffered and currently available "
                "serial bytes; bytes still in flight outside host "
                "buffers cannot be guaranteed. The runner hash-binds files present on disk."
            ),
            "retry_or_replacement": "PROHIBITED",
            "created_utc": _utc_now(),
            "partial_wire_artifact": (
                _artifact_record(partial_wire, output_dir) if partial_wire.is_file() else None
            ),
            "capture_library_attempt_artifact": (
                _artifact_record(capture_attempt_path, output_dir)
                if capture_attempt_path.is_file() else None
            ),
            "scope": "Host KeyboardInterrupt recorded by the one-shot runner; only explicit receiver DISARM/off and all-board postflight follow.",
        }
        _atomic_json(interrupted_path, interrupted)
        row["attempt_artifact"] = _artifact_record(interrupted_path, output_dir)
        if capture_attempt_path.is_file():
            row["capture_library_attempt_artifact"] = _artifact_record(
                capture_attempt_path, output_dir
            )
        if partial_wire.is_file():
            row["partial_wire_artifact"] = _artifact_record(partial_wire, output_dir)
        if capture_receipt_path.is_file():
            row["capture_artifact"] = _artifact_record(capture_receipt_path, output_dir)
        if replay_path.is_file():
            row["replay_artifact"] = _artifact_record(replay_path, output_dir)
    finally:
        if capture_attempted:
            try:
                disarm_record = disarm_rx(ports["Board C"])
                if (disarm_record.get("result") != "PASS"
                        or disarm_record.get("sdk_opmode_readback") != "off"):
                    raise RuntimeError("explicit RX DISARM did not positively verify radio off")
            except Exception as exc:
                disarm_record = {"result": "FAIL",
                                 "diagnostic": f"{type(exc).__name__}: {exc}"}
                problems.append("post-capture receiver DISARM/off readback failed")
            session["receiver_disarm_completed_utc"] = _utc_now()
            try:
                post_path = output_dir / "post-capture-preflight.json"
                post = preflight_tool.run_preflight(
                    ports["Board A"], ports["Board B"], ports["Board C"], post_path,
                )
                post_problems = _check_candidate_preflight_018(post, ports)
                post_record = {**_artifact_record(post_path, output_dir),
                               "result": post.get("result"),
                               "completed_utc": post.get("completed_utc"),
                               "problems": post_problems}
                if post_problems:
                    problems.extend(f"post-capture identity/off: {item}" for item in post_problems)
            except Exception as exc:
                post_record = {"result": "FAIL",
                               "diagnostic": f"{type(exc).__name__}: {exc}"}
                problems.append("post-capture all-board identity/off preflight failed")

    session["captures"] = [row] if capture_attempted else []
    session["receiver_disarm"] = disarm_record
    session["post_capture_preflight"] = post_record
    session["problems"] = problems
    pre_ok = bool(pre_record and pre_record.get("result") == "PASS" and not pre_record.get("problems"))
    post_ok = bool(post_record.get("result") == "PASS" and not post_record.get("problems"))
    disarm_ok = disarm_record.get("result") == "PASS"
    row_ok = row.get("result") == "PASS"
    all_ok = capture_attempted and pre_ok and post_ok and disarm_ok and row_ok and not problems
    session["capture_gate_result"] = "PASS" if all_ok else "FAIL" if capture_attempted else "NOT-RUN"
    session["result"] = "PENDING_RESTORATION" if all_ok else (
        "INCONCLUSIVE" if capture_attempted else "BLOCKED"
    )
    session["completed_utc"] = _utc_now()
    session["updated_utc"] = session["completed_utc"]
    _atomic_json(session_path, session)
    return session


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port-a", required=True)
    parser.add_argument("--port-b", required=True)
    parser.add_argument("--port-c", required=True)
    parser.add_argument("--build-receipt", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True,
                        help="exact local firmware.bin named by the refreshed build receipt")
    parser.add_argument("--baseline-preflight", type=Path, required=True,
                        help="fresh all-board .13/.18/.15 off identity receipt used for ROM check and flash")
    parser.add_argument("--rom-identity", type=Path, required=True,
                        help="positive Board C ROM identity receipt bound to that baseline")
    parser.add_argument("--flash-receipt", type=Path, required=True,
                        help="fresh exact .2.2 image/readback receipt bound to the refreshed build")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new child directory under evidence/physical/iqest-source-association-002/reader-smoke-001")
    args = parser.parse_args()
    try:
        session = run_smoke(args.port_a, args.port_b, args.port_c,
                            args.build_receipt, args.image, args.baseline_preflight,
                            args.rom_identity, args.flash_receipt, args.output_dir)
    except Exception as exc:
        parser.error(f"smoke stopped before or during its single capture attempt: {type(exc).__name__}: {exc}")
    print(json.dumps(session, indent=2, sort_keys=True))
    return 0 if session.get("capture_gate_result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
