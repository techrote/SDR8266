#!/usr/bin/env python3
"""Run the frozen, source-off IQ_EST command-accept timing qualification."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxwire import (RAW_REGISTER_RECORD_DTYPE, RAW_REGISTER_RECORDS_PER_FRAME,
                            disarm_rx)  # noqa: E402
from tools import capture_iqest_raw_registers, preflight_iqest_source_association  # noqa: E402
from tools.replay_iqest_raw_register_capture import replay_capture  # noqa: E402

PLAN_PATH = ROOT / "research/iqest-command-accept-timing-001/PLAN.json"
PLAN_SHA256 = "8C28C09DD16ACCE2502FAB57C7E15347743088C334B79FACBC66EEBF645A6B97"
EVIDENCE_ROOT = ROOT / "evidence/physical/iqest-command-accept-timing-001"
SESSION_SCHEMA = "sdr8266-iqest-command-accept-timing-session-v1"
PORT_RE = re.compile(r"COM[1-9][0-9]*\Z", re.IGNORECASE)
CAPTURE_COUNT = 12
ACK_DEADLINE_NS = 200_000_000
HEADER_DEADLINE_NS = 10_000_000_000
TRANSFER_TIMEOUT_S = 5.0
IQ_OUTPUT_COUNT = 64
RAW_REGISTER_DECIMATION = 16


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _repo_file(path: Path, label: str) -> Path:
    path = path.resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError(f"{label} must be an existing file inside this repository")
    return path


def _validate_plan() -> tuple[dict[str, Any], str]:
    raw = PLAN_PATH.read_bytes()
    digest = hashlib.sha256(raw).hexdigest().upper()
    if digest != PLAN_SHA256:
        raise ValueError("frozen command-accept timing plan bytes do not match the pinned SHA-256")
    plan = json.loads(raw.decode("utf-8"))
    if (not isinstance(plan, dict)
            or plan.get("schema") != "sdr8266-iqest-command-accept-timing-plan-v1"
            or plan.get("experiment") != "IQEST-COMMAND-ACCEPT-TIMING-001"
            or plan.get("revision") != 1):
        raise ValueError("frozen command-accept timing plan identity is invalid")
    return plan, digest


def _validate_ports(port_a: str, port_b: str, port_c: str) -> dict[str, str]:
    selected = {"Board A": port_a.strip().upper(),
                "Board B": port_b.strip().upper(),
                "Board C": port_c.strip().upper()}
    if any(PORT_RE.fullmatch(port) is None for port in selected.values()):
        raise ValueError("all three ports must be explicit COM locators")
    if len(set(selected.values())) != 3:
        raise ValueError("Board A, Board B and Board C must use distinct COM locators")
    return selected


def _check_preflight(receipt: dict[str, Any], ports: dict[str, str]) -> list[str]:
    problems: list[str] = []
    if (receipt.get("schema") != "sdr8266-iqest-source-association-preflight-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("ports_by_board") != ports
            or receipt.get("s3_endpoints_opened") is not False):
        return ["three-board identity/off preflight did not PASS for the selected role map"]
    devices = receipt.get("devices_by_board")
    if not isinstance(devices, dict):
        return ["three-board identity/off preflight lacks device records"]
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80),
        "Board C": ("sdr8266-rx-iqest", "0.2.2-rawreg", 160),
    }
    for board, (firmware, version, cpu_mhz) in profiles.items():
        device = devices.get(board)
        status = device.get("firmware_status") if isinstance(device, dict) else None
        if (not isinstance(status, dict)
                or device.get("port_locator") != ports[board]
                or device.get("radio_off_verified") is not True
                or status.get("chip") != "ESP8266EX"
                or status.get("flash_bytes") != 4 * 1024 * 1024
                or status.get("firmware") != firmware
                or status.get("version") != version
                or status.get("cpu_mhz") != cpu_mhz
                or status.get("radio") != "off"):
            problems.append(f"{board} does not match the pinned firmware/CPU/radio-off profile")
    board_b = devices.get("Board B", {})
    b_info = board_b.get("firmware_status", {}) if isinstance(board_b, dict) else {}
    if (type(b_info.get("tx_window_ms")) is not int or b_info.get("tx_window_ms") != 0
            or board_b.get("gate_response") != "TG 0 0 0 0"):
        problems.append("Board B TX window/gate is not the exact fixed-profile off response")
    return problems


def _capture_gate_problems(capture: dict[str, Any], replay: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if capture.get("result") != "PASS" or capture.get("acquisition_integrity") != "PASS":
        problems.append("capture result or acquisition integrity did not PASS")
    if (capture.get("terminal_acknowledgment_received") is not True
            or capture.get("radio_off_before_serial_transfer") is not True):
        problems.append("capture lacks RX_END/radio-off-before-transfer proof")
    if capture.get("receiver_prepared_before_capture") is not True:
        problems.append("capture did not use the explicit fixed-gain receiver preparation")
    expected_identity = capture.get("firmware_identity_expected")
    if (not isinstance(expected_identity, dict)
            or expected_identity.get("version") != "0.2.2-rawreg"
            or expected_identity.get("cpu_mhz") != 160
            or expected_identity.get("flash_bytes") != 4 * 1024 * 1024
            or expected_identity.get("chip") != "ESP8266EX"):
        problems.append("capture identity differs from the pinned 0.2.2 candidate")
    frames = capture.get("frame_stats", {})
    raw_register_count = IQ_OUTPUT_COUNT * RAW_REGISTER_DECIMATION
    raw_register_frames = (
        raw_register_count + RAW_REGISTER_RECORDS_PER_FRAME - 1
    ) // RAW_REGISTER_RECORDS_PER_FRAME
    expected_frames = 2 + raw_register_frames
    raw_register_bytes = raw_register_count * RAW_REGISTER_RECORD_DTYPE.itemsize
    if (not isinstance(frames, dict)
            or frames.get("valid") != expected_frames or frames.get("expected") != expected_frames
            or frames.get("iq_valid") != 1 or frames.get("iq_expected") != 1
            or frames.get("e4_valid") != 1 or frames.get("e4_expected") != 1
            or frames.get("raw_register_valid") != raw_register_frames
            or frames.get("raw_register_expected") != raw_register_frames
            or frames.get("raw_register_bytes_received") != raw_register_bytes
            or frames.get("raw_register_bytes_expected") != raw_register_bytes
            or frames.get("crc_errors") != 0 or frames.get("sequence_gaps") != 0
            or frames.get("dropped_samples_estimate") != 0
            or capture.get("raw_acquisition_sample_count") != raw_register_count
            or replay.get("frames_valid") != expected_frames
            or replay.get("raw_register_count") != raw_register_count):
        problems.append("frame, payload, CRC, sequence, or drop counts differ from the fixed profile")
    if (capture.get("received_samples") != IQ_OUTPUT_COUNT
            or capture.get("sample_decimation") != RAW_REGISTER_DECIMATION):
        problems.append("IQ output or decimation count differs from the frozen profile")
    if capture.get("raw_register_replay", {}).get("result") != "PASS":
        problems.append("capture-time raw-register transform replay did not PASS")
    if replay.get("result") != "PASS" or replay.get("capture_time_offline_agreement") is not True:
        problems.append("independent saved-wire replay did not PASS and agree")

    measurements = capture.get("measurements")
    if not isinstance(measurements, dict):
        return problems + ["capture lacks timing measurements"]
    timing = measurements.get("host_capture_timing")
    if (not isinstance(timing, dict)
            or timing.get("clock_domain") != (
                "host time.perf_counter_ns; serial API and host-read observations"
            )
            or timing.get("timestamps_are_wire_times") is not False):
        problems.append("host timing lacks its explicit clock-domain limitation")
        timing = {}
    write_start = timing.get("capture_request_write_api_start_perf_counter_ns")
    accept_end = timing.get("rx_accept_line_complete_perf_counter_ns")
    begin_end = timing.get("rx_begin_line_complete_perf_counter_ns")
    if any(isinstance(value, bool) or not isinstance(value, int)
           for value in (write_start, accept_end, begin_end)):
        problems.append("host request, ACK, or post-acquisition header timestamp is missing")
    else:
        ack_ns = accept_end - write_start
        begin_ns = begin_end - write_start
        if (ack_ns < 0 or ack_ns > ACK_DEADLINE_NS
                or timing.get("capture_request_write_start_to_accept_line_complete_ns") != ack_ns
                or timing.get("acceptance_deadline_passed") is not True):
            problems.append("complete command-accept ACK did not meet the 200 ms host receipt gate")
        if (begin_ns < ack_ns or begin_ns > HEADER_DEADLINE_NS
                or timing.get("accept_line_complete_to_begin_line_complete_ns")
                != begin_end - accept_end):
            problems.append("post-acquisition header timing is missing or exceeds the 10 s request deadline")
    if (measurements.get("capture_acceptance_state") != "accepted"
            or measurements.get("rx_begin_received") is not True):
        problems.append("command acceptance or post-acquisition header was not verified")
    if measurements.get("rx_accept_ccount") != replay.get("cycle_timing", {}).get(
            "command_accept_cycle_counter_u32"):
        problems.append("early ACK CCOUNT differs from independent wire replay")
    cycle_count = measurements.get("cycle_interval_count")
    invalid_cycles = measurements.get("cycle_intervals_invalid")
    if (cycle_count != 63 or invalid_cycles != 0
            or not isinstance(measurements.get("command_accept_to_first_iq_cycles"), int)
            or measurements.get("command_accept_to_first_iq_cycles") <= 0
            or measurements.get("command_accept_to_first_iq_cycles") >= (1 << 31)):
        problems.append("receiver-local CCOUNT interval integrity gate failed")
    accept_s = measurements.get("command_accept_to_first_iq_s_from_cycles")
    span_s = measurements.get("capture_duration_s_from_cycles")
    if (not isinstance(accept_s, (int, float)) or isinstance(accept_s, bool)
            or not math.isfinite(accept_s) or accept_s <= 0 or accept_s > 0.010):
        problems.append("receiver-local accept-to-first-IQ interval exceeds 10 ms or is invalid")
    if (not isinstance(span_s, (int, float)) or isinstance(span_s, bool)
            or not math.isfinite(span_s) or span_s <= 0 or span_s > 0.100):
        problems.append("receiver-local 63-interval capture span exceeds 100 ms or is invalid")
    transfer_s = measurements.get("frame_transfer_elapsed_s")
    if (not isinstance(transfer_s, (int, float)) or isinstance(transfer_s, bool)
            or not math.isfinite(transfer_s) or transfer_s < 0
            or transfer_s > TRANSFER_TIMEOUT_S
            or timing.get("frame_transfer_timeout_s") != TRANSFER_TIMEOUT_S):
        problems.append("finite frame transfer did not meet the fixed 5 s timeout")
    return problems


def _attempt_disposition(attempt_path: Path, error: Exception) -> str:
    if attempt_path.is_file():
        try:
            attempt = json.loads(attempt_path.read_text(encoding="utf-8"))
            timing = attempt.get("host_capture_timing", {})
            if timing.get("acceptance_deadline_passed") is False:
                return "FAIL"
            if "does not match RX_ACCEPT_RAWREG" in str(attempt.get("error", "")):
                return "FAIL"
        except (OSError, json.JSONDecodeError, AttributeError):
            pass
    return "INCONCLUSIVE"


def _artifact(path: Path) -> dict[str, str] | None:
    if not path.is_file():
        return None
    return {"file": path.name, "sha256": _sha256(path)}


def run_session(port_a: str, port_b: str, port_c: str,
                build_receipt_path: Path, flash_receipt_path: Path,
                output_dir: Path, *,
                preflight_runner: Callable[..., dict[str, Any]] | None = None,
                capture_runner: Callable[..., dict[str, Any]] | None = None,
                replay_runner: Callable[..., dict[str, Any]] | None = None,
                disarm_runner: Callable[[str], dict[str, Any]] | None = None,
                flash_validator: Callable[..., Any] | None = None) -> dict[str, Any]:
    ports = _validate_ports(port_a, port_b, port_c)
    plan, plan_digest = _validate_plan()
    build_path = _repo_file(build_receipt_path, "build receipt")
    flash_path = _repo_file(flash_receipt_path, "flash receipt")
    output_dir = output_dir.resolve()
    if EVIDENCE_ROOT.resolve() not in output_dir.parents:
        raise ValueError("session output directory must be a new child of the command-accept evidence root")
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite existing session directory {output_dir}")
    validate_flash = flash_validator or capture_iqest_raw_registers._load_flash_provenance
    candidate_image_sha256, flash_provenance, candidate_version = validate_flash(
        ports["Board C"], build_path, flash_path
    )
    flash_receipt = json.loads(flash_path.read_text(encoding="utf-8"))
    candidate_image_bytes = flash_receipt.get("image_bytes")
    if (candidate_version != "0.2.2-rawreg"
            or flash_receipt.get("image_sha256") != candidate_image_sha256
            or type(candidate_image_bytes) is not int or candidate_image_bytes <= 0
            or flash_provenance.get("image_sha256") != candidate_image_sha256
            or flash_provenance.get("image_bytes") != candidate_image_bytes):
        raise ValueError("candidate flash validator returned incomplete or inconsistent image provenance")

    preflight_fn = preflight_runner or preflight_iqest_source_association.run_preflight
    capture_fn = capture_runner or capture_iqest_raw_registers.run_capture
    replay_fn = replay_runner or replay_capture
    disarm_fn = disarm_runner or disarm_rx
    output_dir.mkdir(parents=True, exist_ok=False)
    flash_copy = output_dir / "candidate-flash-receipt.json"
    shutil.copyfile(flash_path, flash_copy)
    receipt_path = output_dir / "session.json"
    receipt: dict[str, Any] = {
        "schema": SESSION_SCHEMA,
        "claim_class": "PHYSICAL-SOURCE-OFF-COMMAND-ACCEPT-AND-CAPTURE-QUALIFICATION",
        "experiment": plan["experiment"],
        "result": "IN_PROGRESS",
        "capture_gate_result": "NOT-RUN",
        "restoration_result": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "plan_file": PLAN_PATH.relative_to(ROOT).as_posix(),
        "plan_sha256": plan_digest,
        "source_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "ports_by_board": ports,
        "profiles": plan["roles"],
        "build_receipt_file": build_path.relative_to(ROOT).as_posix(),
        "build_receipt_sha256": _sha256(build_path),
        "candidate_flash_receipt_input_file": flash_path.relative_to(ROOT).as_posix(),
        "candidate_flash_receipt_sha256": _sha256(flash_path),
        "candidate_flash_receipt_copy": _artifact(flash_copy),
        "candidate_image_sha256": candidate_image_sha256,
        "candidate_image_bytes": candidate_image_bytes,
        "controlled_tx_commanded": False,
        "captures": [],
        "finalization": {"receiver_disarm": "NOT-RUN", "candidate_preflight": "NOT-RUN"},
    }

    def save() -> None:
        receipt["updated_utc"] = datetime.now(timezone.utc).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")
        _atomic_json(receipt_path, receipt)

    save()
    physical_preflight_attempted = False
    operational_failure = "NOT-RUN"
    try:
        pre_path = output_dir / "pre-capture-preflight.json"
        physical_preflight_attempted = True
        pre = preflight_fn(ports["Board A"], ports["Board B"], ports["Board C"], pre_path)
        preflight_problems = _check_preflight(pre, ports)
        receipt["pre_capture_preflight"] = {
            "file": pre_path.name, "sha256": _sha256(pre_path) if pre_path.is_file() else None,
            "result": pre.get("result") if not preflight_problems else "BLOCKED",
            "problems": preflight_problems,
        }
        save()
        if receipt["pre_capture_preflight"]["problems"]:
            operational_failure = "BLOCKED"
            receipt["capture_gate_result"] = "NOT-RUN"
            raise RuntimeError("pre-capture identity/off gate did not pass")

        receipt["capture_gate_result"] = "IN_PROGRESS"
        save()
        for index in range(1, CAPTURE_COUNT + 1):
            capture_id = f"capture-{index:02d}"
            prefix = output_dir / capture_id
            attempt_path = Path(f"{prefix}.attempt.json")
            capture_path = Path(f"{prefix}.capture.json")
            replay_path = Path(f"{prefix}.rawreg-replay.json")
            row: dict[str, Any] = {"capture_id": capture_id, "result": "IN_PROGRESS"}
            receipt["captures"].append(row)
            save()
            try:
                capture = capture_fn(
                    ports["Board C"], prefix, build_path, flash_copy,
                    timeout_s=TRANSFER_TIMEOUT_S,
                )
            except Exception as exc:
                row["result"] = _attempt_disposition(attempt_path, exc)
                row["error"] = f"{type(exc).__name__}: {exc}"
                row["attempt_artifact"] = _artifact(attempt_path)
                row["problems"] = ["capture runner did not return a complete capture receipt"]
                operational_failure = row["result"]
                save()
                break
            row["capture_artifact"] = _artifact(capture_path)
            if not capture_path.is_file():
                row.update({"result": "INCONCLUSIVE",
                            "problems": ["capture runner returned without a persisted capture receipt"]})
                operational_failure = "INCONCLUSIVE"
                save()
                break
            try:
                saved_capture = json.loads(capture_path.read_text(encoding="utf-8"))
                replay = replay_fn(capture_path, replay_path)
                row["replay_artifact"] = _artifact(replay_path)
                problems = _capture_gate_problems(saved_capture, replay)
                row["measurements"] = {
                    "host_write_start_to_ack_line_complete_ns": (
                        saved_capture.get("measurements", {}).get("host_capture_timing", {}).get(
                            "capture_request_write_start_to_accept_line_complete_ns"
                        )
                    ),
                    "accept_to_first_iq_cycles": saved_capture.get("measurements", {}).get(
                        "command_accept_to_first_iq_cycles"),
                    "accept_to_first_iq_s_from_cycles": saved_capture.get("measurements", {}).get(
                        "command_accept_to_first_iq_s_from_cycles"),
                    "capture_span_s_from_cycles": saved_capture.get("measurements", {}).get(
                        "capture_duration_s_from_cycles"),
                    "frame_transfer_elapsed_s": saved_capture.get("measurements", {}).get(
                        "frame_transfer_elapsed_s"),
                    "cycle_interval_count": saved_capture.get("measurements", {}).get(
                        "cycle_interval_count"),
                }
                row["result"] = "FAIL" if problems and any(
                    "200 ms host receipt gate" in item
                    or "CCOUNT" in item
                    or "replay" in item
                    or "CRC" in item
                    for item in problems
                ) else "INCONCLUSIVE" if problems else "PASS"
                row["problems"] = problems
            except Exception as exc:
                row.update({"result": "INCONCLUSIVE",
                            "error": f"{type(exc).__name__}: {exc}",
                            "problems": ["independent replay or gate evaluation did not complete"]})
            save()
            if row["result"] != "PASS":
                operational_failure = row["result"]
                break

        if operational_failure == "NOT-RUN" and len(receipt["captures"]) == CAPTURE_COUNT:
            receipt["capture_gate_result"] = "PASS"
        elif operational_failure != "NOT-RUN":
            receipt["capture_gate_result"] = operational_failure
    except KeyboardInterrupt:
        receipt["capture_gate_result"] = "INCONCLUSIVE"
        receipt["interrupted"] = True
        if operational_failure == "NOT-RUN":
            operational_failure = "INCONCLUSIVE"
        save()
        raise
    except Exception as exc:
        if operational_failure == "NOT-RUN":
            operational_failure = "INCONCLUSIVE"
        receipt["runner_error"] = f"{type(exc).__name__}: {exc}"
        receipt["capture_gate_result"] = operational_failure
    finally:
        if physical_preflight_attempted:
            try:
                disarm = disarm_fn(ports["Board C"])
                receipt["finalization"]["receiver_disarm"] = disarm.get("result", "INCONCLUSIVE")
                receipt["finalization"]["receiver_disarm_radio_off"] = (
                    disarm.get("sdk_opmode_readback") == "off"
                )
            except Exception as exc:
                receipt["finalization"]["receiver_disarm"] = "INCONCLUSIVE"
                receipt["finalization"]["receiver_disarm_error"] = f"{type(exc).__name__}: {exc}"
            try:
                post_path = output_dir / "post-capture-preflight.json"
                post = preflight_fn(ports["Board A"], ports["Board B"], ports["Board C"], post_path)
                post_problems = _check_preflight(post, ports)
                receipt["finalization"]["candidate_preflight"] = (
                    post.get("result", "INCONCLUSIVE") if not post_problems else "BLOCKED"
                )
                receipt["finalization"]["candidate_preflight_file"] = post_path.name
                receipt["finalization"]["candidate_preflight_sha256"] = (
                    _sha256(post_path) if post_path.is_file() else None
                )
                receipt["finalization"]["candidate_preflight_problems"] = post_problems
            except Exception as exc:
                receipt["finalization"]["candidate_preflight"] = "INCONCLUSIVE"
                receipt["finalization"]["candidate_preflight_error"] = f"{type(exc).__name__}: {exc}"
            if (receipt["finalization"]["receiver_disarm"] != "PASS"
                    or receipt["finalization"].get("receiver_disarm_radio_off") is not True
                    or receipt["finalization"]["candidate_preflight"] != "PASS"
                    or receipt["finalization"].get("candidate_preflight_problems")):
                receipt["capture_gate_result"] = "BLOCKED"
            receipt["restoration_result"] = "REQUIRED"
            receipt["result"] = "IN_PROGRESS" if receipt["capture_gate_result"] == "PASS" else receipt[
                "capture_gate_result"
            ]
            save()
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port-a", required=True, help="freshly mapped Board A ESP8266 CH340 port")
    parser.add_argument("--port-b", required=True, help="freshly mapped Board B ESP8266 CH340 port")
    parser.add_argument("--port-c", required=True, help="freshly mapped Board C ESP8266 CH340 port")
    parser.add_argument("--build-receipt", type=Path, required=True,
                        help="clean source-bound v0.2.2 target-build receipt")
    parser.add_argument("--flash-receipt", type=Path, required=True,
                        help="Board C exact-image readback receipt")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new session directory under evidence/physical/iqest-command-accept-timing-001")
    args = parser.parse_args()
    try:
        receipt = run_session(args.port_a, args.port_b, args.port_c,
                              args.build_receipt, args.flash_receipt, args.output_dir)
    except (OSError, ValueError, FileExistsError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("capture_gate_result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
