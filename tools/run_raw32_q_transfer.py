#!/usr/bin/env python3
"""Install, run, restore, and receipt the sparse BANK32 q-transfer screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import stat
import sys
import time
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import rawburst_bank, rawburst_capture, raw32_bank_q  # noqa: E402
from sdr8266 import raw32_pulse_envelope as tx  # noqa: E402
from sdr8266 import raw32_q_transfer as method  # noqa: E402
from sdr8266.rawburst_capture import validate_candidate_fingerprint  # noqa: E402
from sdr8266.build_provenance import (  # noqa: E402
    RECEIVER_TARGET,
    SOURCE_TARGET,
    verify_target_build_sources,
)
from preregister_raw32_q_transfer import (  # noqa: E402
    ARTIFACT_SPECS,
    IMPLEMENTATION_HASH_SEMANTICS,
    IMPLEMENTATION_FILES as PLAN_IMPLEMENTATION_FILES,
    PLAN_SCHEMA,
    _sha256_text,
)
import run_raw32_pulse_envelope as restore_helpers  # noqa: E402
import prepare_raw32_preflight as preflight_tool  # noqa: E402


RUN_SCHEMA = "sdr8266-raw32-q-transfer-run/1"
OPERATOR_CONFIRMATION = "RUN-BOUNDED-2412-QTRANSFER"
MAX_PREFLIGHT_AGE_S = 30 * 60
RESTORE_BAUD = {"A": 115200, "B": 115200, "C": 460800}
RESTORE_PROFILE = {
    "A": ("sdr8266-rawburst", "0.1.3", 80),
    "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80),
    "C": ("sdr8266-rawburst", "0.1.5", 160),
}
TARGET_PROFILE = {
    "A": ("sdr8266-rawburst", "BANK32-0.1.1", 80),
    "B": ("sdr8266-tx-fixed-2412", "0.1.24", 80),
    "C": ("sdr8266-rawburst", "BANK32-0.1.1", 80),
}
MAX_BANKSTART_TO_GATE_ACK_MS = 15.0
MIN_START_AFTER_BANKSTART_MS = 2.0
MAX_TRACE_LATENESS_US = 2_000
ACTIVE_EVENT_GATE_ON_MS = 40
MAX_ACTIVE_EVENTS = 8
MAX_TOTAL_GATE_ON_MS = ACTIVE_EVENT_GATE_ON_MS * MAX_ACTIVE_EVENTS


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _path(value: str | Path, label: str) -> Path:
    candidate = (ROOT / value).resolve() if not Path(value).is_absolute() else Path(value).resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the SDR8266 repository")
    return candidate


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object in {path}")
    return value


def _write_json(path: Path, value: dict[str, Any], *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive:
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(value, indent=2, sort_keys=True) + "\n")
        return
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def _utc_age(created_utc: str) -> float:
    created = datetime.fromisoformat(created_utc.replace("Z", "+00:00"))
    if created.tzinfo is None:
        raise ValueError("preflight timestamp must include a timezone")
    age = (datetime.now(timezone.utc) - created.astimezone(timezone.utc)).total_seconds()
    if age < -5 or age > MAX_PREFLIGHT_AGE_S:
        raise ValueError("status-only preflight is older than the 30-minute run limit")
    return max(0.0, age)


def _verify_preflight(plan: dict[str, Any], collection_path: Path) -> float:
    collection = _read_json(collection_path)
    safe_off = collection.get("preflight_safe_off", {})
    ports = collection.get("selected_ports", {})
    identities = collection.get("usb_identity_sha256_by_alias", {})
    boards = plan.get("boards", {})
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            not isinstance(safe_off, dict) or set(safe_off) != set("ABC") or
            not isinstance(ports, dict) or set(ports) != set("ABC") or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            not isinstance(boards, dict) or set(boards) != set("ABC")):
        raise ValueError("fresh A/B/C identity and all-board radio-off preflight is required")
    for alias in "ABC":
        board, receipt = boards[alias], safe_off[alias]
        identity = str(board.get("usb_identity_sha256", "")).upper()
        port = board.get("port_at_preflight")
        if (not isinstance(receipt, dict) or receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("result") != "PASS" or receipt.get("radio_off_verified") is not True or
                receipt.get("port") != port or ports[alias] != port or
                str(identities[alias]).upper() != identity or
                str(receipt.get("usb_identity_sha256", "")).upper() != identity):
            raise ValueError(f"Board {alias} preflight safe-off differs from its frozen identity")
        receipt_name = collection.get("receipts", {}).get(alias)
        if not isinstance(receipt_name, str) or not receipt_name:
            raise ValueError(f"preflight has no status receipt for Board {alias}")
        status_path = _path(collection_path.parent / receipt_name,
                            f"Board {alias} preflight status")
        binding = plan.get("preflight_receipts", {}).get("boards", {}).get(alias, {})
        if (binding.get("file") != status_path.relative_to(ROOT).as_posix() or
                not status_path.is_file() or _sha256(status_path) != binding.get("sha256")):
            raise ValueError(f"Board {alias} status receipt differs from its frozen binding")
        status_receipt = _read_json(status_path)
        info = status_receipt.get("firmware", {})
        expected_restore = RESTORE_PROFILE[alias]
        if (status_receipt.get("result") != "PASS" or
                status_receipt.get("device_alias") != f"Board {alias}" or
                status_receipt.get("port") != port or
                str(status_receipt.get("usb_identity_sha256", "")).upper() != identity or
                status_receipt.get("capture_started") is not False or
                status_receipt.get("rf_stimulus_used") is not False or
                info.get("firmware") != expected_restore[0] or
                info.get("version") != expected_restore[1] or
                info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
                info.get("cpu_mhz") != expected_restore[2] or info.get("radio") != "off" or
                status_receipt.get("host_serial", {}).get("baud") != RESTORE_BAUD[alias]):
            raise ValueError(f"Board {alias} frozen preflight profile/identity differs")
        if alias in "AC" and (info.get("channel") != 0 or
                              info.get("rx_pll_offset_units") != 0 or
                              info.get("map_safe") is not True):
            raise ValueError(f"Board {alias} preflight receiver is not centered/off/map-safe")
        if alias == "B" and (info.get("channel") != 0 or info.get("center_mhz") != 0 or
                              info.get("tone_gate_off_readback") is not True or
                              info.get("tx_clock_readback") is not False or
                              info.get("wifi_off_readback") is not True or
                              info.get("shutdown_checks_passed") is not True or
                              status_receipt.get("radio_off_verified") is not True):
            raise ValueError("Board B preflight is not the centered, stopped TX 0.1.18 profile")
    return _utc_age(str(collection.get("created_utc", "")))


def verify_plan(plan_path: Path) -> tuple[dict[str, Any], str]:
    plan_path = _path(plan_path, "preregistration")
    plan = _read_json(plan_path)
    plan_hash = _sha256(plan_path)
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires a frozen NOT-RUN q-transfer plan")
    if plan.get("implementation_file_sha256_semantics") != IMPLEMENTATION_HASH_SEMANTICS:
        raise ValueError("plan implementation hashes do not declare normalized-LF text semantics")
    if plan_path.stat().st_mode & stat.S_IWRITE:
        raise ValueError("frozen q-transfer plan must be read-only before execution")
    immutability = plan.get("immutability", {})
    if (immutability.get("exclusive_create") is not True or
            immutability.get("filesystem_read_only_after_freeze") is not True or
            immutability.get("mutating_the_plan_invalidates_the_experiment") is not True):
        raise ValueError("frozen q-transfer plan does not record its read-only state")
    seed = plan.get("schedule_seed")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("q-transfer plan schedule seed is invalid")
    method.validate_schedule(plan.get("schedule"), seed)

    boards = plan.get("boards")
    if not isinstance(boards, dict) or set(boards) != set("ABC"):
        raise ValueError("q-transfer plan must bind all three ESP8266 boards")
    identities = [str(boards[a].get("usb_identity_sha256", "")).upper() for a in "ABC"]
    ports = [boards[a].get("port_at_preflight") for a in "ABC"]
    if (any(not re.fullmatch(r"[0-9A-F]{64}", value) for value in identities) or
            len(set(identities)) != 3 or any(not isinstance(value, str) for value in ports) or
            len({value.casefold() for value in ports}) != 3):
        raise ValueError("plan must bind three distinct board identities and port locators")

    preflight = plan.get("preflight_receipts", {})
    collection_binding = preflight.get("collection", {})
    collection_path = _path(collection_binding.get("file", ""), "preflight collection")
    if not collection_path.is_file() or _sha256(collection_path) != collection_binding.get("sha256"):
        raise ValueError("frozen preflight collection changed or is missing")
    plan["preflight_age_seconds_at_run"] = _verify_preflight(plan, collection_path)
    for alias in "ABC":
        binding = preflight.get("boards", {}).get(alias, {})
        receipt = _path(binding.get("file", ""), f"Board {alias} preflight")
        if not receipt.is_file() or _sha256(receipt) != binding.get("sha256"):
            raise ValueError(f"Board {alias} preflight receipt changed or is missing")

    source_hashes = plan.get("implementation_file_sha256")
    if not isinstance(source_hashes, dict) or set(source_hashes) != set(PLAN_IMPLEMENTATION_FILES):
        raise ValueError("plan implementation hash set differs from its pinned source list")
    for relative, expected in source_hashes.items():
        source = _path(relative, "implementation source")
        if not source.is_file() or _sha256_text(source) != expected:
            raise ValueError(f"frozen implementation source changed: {relative}")

    artifacts = plan.get("artifacts", {})
    required_artifacts = {"receiver_target", "source_target", "restore_A", "restore_B", "restore_C"}
    if not isinstance(artifacts, dict) or set(artifacts) != required_artifacts:
        raise ValueError("plan firmware artifact set is incomplete")
    for name, artifact in artifacts.items():
        image = _path(artifact.get("image_file", ""), f"{name} firmware image")
        receipt = _path(artifact.get("receipt_file", ""), f"{name} build receipt")
        expected_receipt, expected_image, expected_specimen = ARTIFACT_SPECS[name]
        if (artifact.get("receipt_file") != expected_receipt or
                artifact.get("image_file") != expected_image or
                artifact.get("specimen") != expected_specimen):
            raise ValueError(f"frozen {name} artifact path/specimen differs from the pinned original")
        if (not image.is_file() or _sha256(image) != artifact.get("image_sha256") or
                image.stat().st_size != artifact.get("image_bytes") or
                not receipt.is_file() or _sha256(receipt) != artifact.get("receipt_sha256")):
            raise ValueError(f"frozen {name} image or build receipt changed")
        build = _read_json(receipt)
        build_hash = build.get("artifact_sha256") or build.get("sha256")
        build_bytes = build.get("artifact_bytes") or build.get("bytes")
        if (build.get("result") != "PASS" or build.get("claim_class") != "TARGET-BUILD" or
                build.get("image_header_and_checksum") != "PASS" or
                build.get("specimen") != expected_specimen or
                str(build_hash).upper() != str(artifact.get("image_sha256", "")).upper() or
                build_bytes != artifact.get("image_bytes")):
            raise ValueError(f"{name} receipt does not bind the exact frozen build artifact")
        declared_file = build.get("artifact_file")
        if isinstance(declared_file, str) and declared_file != expected_image:
            raise ValueError(f"{name} receipt declares a different firmware image path")

    for name, specimen, target in (
            ("receiver_target", "rawburst-bank-runtime-0.1.1", RECEIVER_TARGET),
            ("source_target", "tx-fixed-2412-timing-0.1.24", SOURCE_TARGET)):
        artifact = artifacts[name]
        build = _read_json(_path(artifact["receipt_file"], f"{name} build receipt"))
        verified_sources = verify_target_build_sources(build, target, source_hashes, ROOT)
        expected_build_hash = build.get("artifact_sha256") or build.get("sha256")
        expected_build_bytes = build.get("artifact_bytes") or build.get("bytes")
        if (artifact.get("build_source_sha256") != verified_sources or
                build.get("result") != "PASS" or build.get("claim_class") != "TARGET-BUILD" or
                build.get("image_header_and_checksum") != "PASS" or build.get("specimen") != specimen or
                str(expected_build_hash).upper() != str(artifact.get("image_sha256", "")).upper() or
                expected_build_bytes != artifact.get("image_bytes")):
            raise ValueError(f"{name} receipt does not bind its exact target build")

    profiles = plan.get("profiles", {})
    receiver_profile = profiles.get("receiver", {})
    if (receiver_profile.get("firmware") != "sdr8266-rawburst" or
            receiver_profile.get("version") != "BANK32-0.1.1" or
            receiver_profile.get("cpu_mhz") != 80 or
            receiver_profile.get("baud") != 115200 or
            receiver_profile.get("channel") != 1 or
            receiver_profile.get("center_mhz") != 2412 or
            receiver_profile.get("rx_pll_offset_units") != 0 or
            receiver_profile.get("rows") != 32 or
            receiver_profile.get("words_per_row") != 64 or
            receiver_profile.get("words_per_bank") != 2048 or
            receiver_profile.get("first_row_us") != 1000 or
            receiver_profile.get("row_period_us") != 3000 or
            receiver_profile.get("max_row_lateness_us") != 1000):
        raise ValueError("receiver profile differs from the fixed BANK32-0.1.1 profile")
    source_profile = profiles.get("source", {})
    if (source_profile.get("firmware") != "sdr8266-tx-fixed-2412" or
            source_profile.get("version") != "0.1.24" or
            source_profile.get("cpu_mhz") != 80 or source_profile.get("baud") != 115200 or
            source_profile.get("channel") != 1 or source_profile.get("center_mhz") != 2412 or
            source_profile.get("tone_k") != 0 or source_profile.get("ask_code") != 63 or
            source_profile.get("apwr_code") != 32 or source_profile.get("measured_rf_power") is not False or
            source_profile.get("max_per_event_gate_on_ms") != ACTIVE_EVENT_GATE_ON_MS or
            source_profile.get("max_event_span_ms") != 70 or
            source_profile.get("sdk_hard_gate_deadline_ms") != 100 or
            source_profile.get("max_events") != MAX_ACTIVE_EVENTS or
            source_profile.get("max_total_gate_on_ms") != MAX_TOTAL_GATE_ON_MS or
            source_profile.get("max_gate_readback_lateness_us") != MAX_TRACE_LATENESS_US or
            source_profile.get("rf_edge_measured") is not False or
            "2 ms" not in str(source_profile.get("host_start_order")) or
            "15 ms" not in str(source_profile.get("host_start_order")) or
            "eight-edge" not in str(source_profile.get("trace_required"))):
        raise ValueError("source profile or fixed TX timing limits differ from the method")

    method_plan = plan.get("method", {})
    if (method_plan.get("module") != "python/sdr8266/raw32_q_transfer.py" or
            method_plan.get("schema") != method.SCHEMA or
            method_plan.get("sample_words_per_bank") != method.SAMPLES_PER_BANK or
            method_plan.get("metric") != "TX021_Q_FULL_BANK_2048_V1" or
            method_plan.get("metric_source") != "python/sdr8266/raw32_bank_q.py:analyze_bank" or
            method_plan.get("threshold") != method.Q_THRESHOLD or
            method_plan.get("threshold_unit") != "dimensionless full-bank code-domain RMS q" or
            "whole-bank source association only" not in str(method_plan.get("scope", ""))):
        raise ValueError("analysis plan does not preserve the fixed whole-bank-only q method")
    if plan.get("independent_gates", {}).get("clock_alignment") not in {
            "NOT-REQUIRED", "NOT-RUN", "NOT-APPLICABLE"}:
        raise ValueError("plan must not depend on cross-device clock alignment")
    outputs = plan.get("outputs", {})
    plan_root = plan_path.parent.relative_to(ROOT).as_posix()
    expected_outputs = {
        "root": plan_root,
        "preregistration": plan_path.relative_to(ROOT).as_posix(),
        "installation": (plan_path.parent / "installation.json").relative_to(ROOT).as_posix(),
        "run": (plan_path.parent / "run.json").relative_to(ROOT).as_posix(),
        "analysis": (plan_path.parent / "analysis.json").relative_to(ROOT).as_posix(),
        "restoration": (plan_path.parent / "restoration.json").relative_to(ROOT).as_posix(),
        "postflight_dir": (plan_path.parent / "postflight").relative_to(ROOT).as_posix(),
    }
    if outputs != expected_outputs:
        raise ValueError("frozen output paths must remain beside the immutable plan")
    return plan, plan_hash


def _ports(plan: dict[str, Any], overrides: dict[str, str | None]) -> dict[str, str]:
    ports = {alias: overrides.get(alias) or plan["boards"][alias]["port_at_preflight"]
             for alias in "ABC"}
    if len({value.casefold() for value in ports.values()}) != 3:
        raise ValueError("runtime A/B/C ports must be distinct")
    for alias in "ABC":
        validate_candidate_fingerprint(ports[alias], plan["boards"][alias]["usb_identity_sha256"])
    return ports


def _verify_target_status(alias: str, status: dict[str, Any]) -> None:
    expected = TARGET_PROFILE[alias]
    observed = status.get("final", {}) if alias in "AC" else status.get("final_info", {})
    if (status.get("result") != "PASS" or status.get("radio_off_verified") is not True or
            observed.get("firmware") != expected[0] or observed.get("version") != expected[1] or
            observed.get("chip") != "ESP8266EX" or observed.get("cpu_mhz") != expected[2] or
            observed.get("radio") != "off"):
        raise RuntimeError(f"Board {alias} did not verify its exact target firmware profile off")


def _install_targets(ports: dict[str, str], plan: dict[str, Any], receipt: dict[str, Any]) -> bool:
    targets = {"A": "receiver_target", "C": "receiver_target", "B": "source_target"}
    for alias in ("A", "C", "B"):
        item = {"alias": alias, "target_artifact": targets[alias],
                "attempt_started_utc": datetime.now(timezone.utc).isoformat(),
                "flash_attempted": True, "result": "IN-PROGRESS"}
        receipt["boards"][alias] = item
        receipt["flash_attempted_any"] = True
        _write_json(Path(receipt["receipt_file_path"]), receipt)
        try:
            artifact = plan["artifacts"][targets[alias]]
            item["flash"] = restore_helpers._flash_image(
                ports[alias], plan["boards"][alias]["usb_identity_sha256"],
                artifact["image_file"], artifact["image_sha256"], artifact["image_bytes"])
            status = (tx.verify_bank32_off_port(
                ports[alias], plan["boards"][alias]["usb_identity_sha256"])
                if alias in "AC" else tx.verify_tx_off_port(
                    ports[alias], plan["boards"][alias]["usb_identity_sha256"]))
            _verify_target_status(alias, status)
            item["target_info"] = status
            item["result"] = "PASS"
            item["completed_utc"] = datetime.now(timezone.utc).isoformat()
            _write_json(Path(receipt["receipt_file_path"]), receipt)
        except Exception as exc:
            item["result"] = "FAIL"
            item["error"] = {"type": type(exc).__name__, "message": str(exc)}
            item["completed_utc"] = datetime.now(timezone.utc).isoformat()
            receipt["failure"] = item["error"]
            _write_json(Path(receipt["receipt_file_path"]), receipt)
            return False
    return True


def _postflight(ports: dict[str, str], plan: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    expected = {alias: str(plan["boards"][alias]["usb_identity_sha256"]).upper()
                for alias in "ABC"}
    try:
        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], expected[alias])
        collection = preflight_tool.collect(ports, output_dir)
        actual = collection.get("usb_identity_sha256_by_alias", {})
        identity_match = all(str(actual.get(alias, "")).upper() == expected[alias]
                             for alias in "ABC")
        profile_pass = collection.get("result") == "PASS" and identity_match
        return {
            "result": "PASS" if profile_pass else "FAIL",
            "collection_file": (output_dir / "collection.json").relative_to(ROOT).as_posix(),
            "collection_sha256": _sha256(output_dir / "collection.json"),
            "identity_match": identity_match,
            "profiles_and_safe_off_passed": collection.get("result") == "PASS",
            "selected_ports": collection.get("selected_ports"),
            "usb_identity_sha256_by_alias": actual,
            "all_devices_radio_off_verified": collection.get(
                "all_devices_radio_off_verified") is True,
        }
    except Exception as exc:
        return {"result": "FAIL", "identity_match": False,
                "error": {"type": type(exc).__name__, "message": str(exc)}}


def _capture_one(ports: dict[str, str], plan: dict[str, Any], spec: dict[str, Any],
                 payload_path: Path, *, operator_enabled_tx: bool) -> dict[str, Any]:
    receiver_alias = spec["receiver_alias"]
    condition = spec["condition"]
    if receiver_alias not in method.RECEIVERS or condition not in method.CONDITIONS:
        raise ValueError("scheduled capture has an unknown receiver or condition")
    receiver_identity = plan["boards"][receiver_alias]["usb_identity_sha256"]
    source_identity = plan["boards"]["B"]["usb_identity_sha256"]
    receiver_port, source_port = ports[receiver_alias], ports["B"]
    validate_candidate_fingerprint(receiver_port, receiver_identity)
    validate_candidate_fingerprint(source_port, source_identity)

    control: dict[str, Any] = {
        "schema": "sdr8266-raw32-q-transfer-source-control/2",
        **{field: spec[field] for field in method.SCHEDULE_FIELDS},
        "condition": condition,
        "receiver_alias": receiver_alias,
        "source_alias": "B",
        "receiver_usb_identity_sha256": receiver_identity,
        "source_usb_identity_sha256": source_identity,
        "initial_radio_off_verified": False,
        "arm_command_sent": False,
        "start_command_sent": False,
        "stop_command_sent": False,
        "radio_off_verified": False,
        "source_event_passed": None,
        "cross_device_sync_sent": False,
        "operator_enabled_tx": operator_enabled_tx,
        "gate_on_budget_ms_per_active_event": ACTIVE_EVENT_GATE_ON_MS,
        "aggregate_commanded_gate_on_cap_ms": MAX_TOTAL_GATE_ON_MS,
    }
    capture: dict[str, Any] | None = None
    failure: dict[str, str] | None = None
    source_validated = False
    interrupted = False
    with ExitStack() as stack:
        receiver_ser = stack.enter_context(rawburst_capture._connect(
            receiver_port, 115200, timeout=0.25))
        source_ser = stack.enter_context(rawburst_capture._connect(
            source_port, tx.TX_BAUD, timeout=0.25))
        try:
            source_info = tx._read_info(source_ser)
            tx._validate_source_identity(source_info)
            source_validated = True
            tx._validate_source_profile(source_info)
            control["initial_info"] = tx._public_info(source_info)
            control["initial_radio_off_verified"] = tx._safe_off(source_info)
            if not control["initial_radio_off_verified"]:
                raise RuntimeError("TX source did not begin in firmware-verified radio-off state")

            def before_go(ready: dict[str, Any], hook_ns: int) -> None:
                control["receiver_before_go_hook_start_monotonic_ns"] = hook_ns
                control["receiver_ready_nonce"] = ready["nonce"]
                if condition != "source-off":
                    control["arm_command_sent"] = True
                    tx._arm(source_ser, control)
                    if control.get("arm_verified") is not True:
                        raise RuntimeError("TX ARM did not verify gate-off before BANK GO")
                else:
                    control["arm_skipped_for_source_off_control"] = True
                if condition != "bounded-active":
                    control["start_skipped_for_control"] = True

            def after_start(start: dict[str, Any], received_ns: int) -> None:
                control["receiver_bankstart_line_received_monotonic_ns"] = received_ns
                control["receiver_first_row_offset_us"] = start["first_us"]
                control["receiver_row_period_us"] = start["period_us"]
                control["start_not_before_delay_ms"] = MIN_START_AFTER_BANKSTART_MS
                control["start_not_before_host_monotonic_ns"] = (
                    received_ns + int(MIN_START_AFTER_BANKSTART_MS * 1_000_000))
                if condition != "bounded-active":
                    return
                if not operator_enabled_tx:
                    raise PermissionError("active start was not explicitly enabled by the operator")
                time.sleep(MIN_START_AFTER_BANKSTART_MS / 1000.0)
                control["start_command_sent"] = True
                control["start_command_write_not_before_check_ns"] = time.perf_counter_ns()
                if control["start_command_write_not_before_check_ns"] < control[
                        "start_not_before_host_monotonic_ns"]:
                    raise RuntimeError("TX START would precede the fixed BANKSTART delay")
                tx._start(source_ser, control)
                start_write_ns = control.get("start_command_write_start_monotonic_ns")
                start_delay_ms = ((start_write_ns - received_ns) / 1_000_000.0
                                  if isinstance(start_write_ns, int) else -1.0)
                control["bankstart_to_start_command_write_ms"] = start_delay_ms
                control["source_started_after_receiver_bankstart"] = (
                    start_delay_ms >= MIN_START_AFTER_BANKSTART_MS)
                if not control["source_started_after_receiver_bankstart"]:
                    raise RuntimeError("TX START write began before 2 ms after BANKSTART receipt")
                ack_ns = control.get("gate_on_readback_ack_received_monotonic_ns")
                if not isinstance(ack_ns, int):
                    raise RuntimeError("TX gate-on readback acknowledgment was not recorded")
                delay_ms = (ack_ns - received_ns) / 1_000_000.0
                control["host_bankstart_to_gate_ack_ms"] = delay_ms
                control["host_bankstart_to_gate_ack_gate"] = (
                    "PASS" if 0.0 <= delay_ms <= MAX_BANKSTART_TO_GATE_ACK_MS else "FAIL")
                control["host_bankstart_to_gate_ack_scope"] = (
                    "host BANKSTART-receipt to firmware gate-register-readback ACK; "
                    "not an RF edge or shared sample clock")
                if control["host_bankstart_to_gate_ack_gate"] != "PASS":
                    raise RuntimeError(
                        f"BANKSTART-to-gate ACK {delay_ms:.3f} ms exceeds the fixed 0..15 ms bound")

            def on_failure(error: BaseException) -> None:
                control["receiver_failure_before_recovery"] = {
                    "type": type(error).__name__, "message": str(error),
                }
                if source_validated:
                    tx._stop_source(source_ser, condition, control, force_stop=True)
                    control["source_stopped_before_receiver_recovery"] = (
                        control.get("radio_off_verified") is True)

            capture = rawburst_bank.capture_raw32_bank_on_serial(
                receiver_ser, payload_path, timeout_s=10.0,
                nonce=secrets.token_hex(4).upper(), before_go=before_go,
                after_start=after_start, on_failure=on_failure)
            control["receiver_capture_result"] = capture.get("result")
        except KeyboardInterrupt as exc:
            interrupted = True
            failure = {"type": type(exc).__name__,
                       "message": "operator interruption; bounded source stop and receiver recovery attempted"}
        except Exception as exc:
            failure = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            if source_validated and not control.get("radio_off_verified"):
                try:
                    tx._stop_source(source_ser, condition, control,
                                    force_stop=(failure is not None or
                                                control.get("initial_radio_off_verified") is not True))
                except Exception as exc:
                    control["final_stop_exception"] = {
                        "type": type(exc).__name__, "message": str(exc),
                    }
            control["source_final_info"] = control.get("final_info")

    if failure is not None:
        control["operation_failure"] = failure
    capture_passed = bool(capture and capture.get("result") == "PASS" and
                          capture.get("radio_off_verified") is True)
    source_passed = (control.get("radio_off_verified") is True and
                     control.get("source_event_passed") is True and
                     (condition == "source-off" or control.get("arm_verified") is True))
    if condition == "source-off" and (control.get("arm_command_sent") is True or
                                       control.get("start_command_sent") is True):
        control["source_off_no_tx_command_gate"] = "FAIL"
        source_passed = False
    elif condition == "source-off":
        control["source_off_no_tx_command_gate"] = "PASS"
    if condition == "arm-only" and control.get("start_command_sent") is True:
        control["arm_only_no_start_gate"] = "FAIL"
        source_passed = False
    elif condition == "arm-only":
        control["arm_only_no_start_gate"] = "PASS"
    control["result"] = "PASS" if source_passed else "FAIL"
    if interrupted:
        control["interrupted"] = True
    if control.get("cross_device_sync_sent") is not False:
        control["result"] = "FAIL"
        control["cross_device_sync_sent"] = True

    bank_q: dict[str, Any] | None = None
    if capture_passed:
        try:
            bank_q = raw32_bank_q.analyze_bank(
                payload_path, payload_path.with_suffix(".bank.json"),
                payload_path.with_suffix(".metadata.bin"))
        except Exception as exc:
            control["bank_q_validation_error"] = {
                "type": type(exc).__name__, "message": str(exc),
            }
            control["result"] = "FAIL"
            failure = failure or control["bank_q_validation_error"]
            bank_q = None
    return {"capture": capture, "capture_passed": capture_passed,
            "source_control": control, "source_control_passed": source_passed,
            "bank_q": bank_q, "failure": failure}


def _existing_artifacts(payload_path: Path, tx_path: Path) -> dict[str, Any]:
    values = {
        "payload": payload_path,
        "metadata": payload_path.with_suffix(".metadata.bin"),
        "bank_receipt": payload_path.with_suffix(".bank.json"),
        "source_control": tx_path,
    }
    return {name: {"file": path.name, "sha256": _sha256(path), "bytes": path.stat().st_size}
            for name, path in values.items() if path.is_file()}


def run(plan_path: Path, output_dir: Path, *, operator_confirmation: str | None = None,
        port_a: str | None = None, port_b: str | None = None,
        port_c: str | None = None) -> dict[str, Any]:
    plan_path = _path(plan_path, "preregistration")
    plan, plan_hash = verify_plan(plan_path)
    if (any(row["condition"] == "bounded-active" for row in plan["schedule"]) and
            operator_confirmation != OPERATOR_CONFIRMATION):
        raise PermissionError(
            f"bounded 2.412 GHz TX requires --operator-confirmation {OPERATOR_CONFIRMATION}")
    output_dir = _path(output_dir, "run output directory")
    if output_dir != plan_path.parent:
        raise ValueError("run outputs must use the evidence directory frozen in the plan")
    if output_dir.exists():
        entries = list(output_dir.iterdir())
        if entries != [plan_path]:
            raise FileExistsError(
                "frozen plan directory must contain only the preregistration before execution")
    else:
        raise FileNotFoundError("the frozen preregistration directory disappeared before execution")
    ports = _ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    installation_path, run_path, restoration_path = (
        output_dir / "installation.json", output_dir / "run.json", output_dir / "restoration.json")
    relative_plan = plan_path.relative_to(ROOT).as_posix()
    installation = {
        "schema": "sdr8266-raw32-q-transfer-installation/1",
        "result": "IN-PROGRESS", "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": relative_plan, "preregistration_sha256": plan_hash,
        "ports": ports, "boards": {}, "flash_attempted_any": False,
        "receipt_file_path": str(installation_path),
    }
    run_receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA, "result": "NOT-RUN",
        "preregistration_file": relative_plan, "preregistration_sha256": plan_hash,
        "installation_receipt": installation_path.name, "restoration_receipt": restoration_path.name,
        "ports": ports,
        "usb_identity_sha256_by_alias": {
            alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"},
        "schedule_seed": plan["schedule_seed"], "schedule": plan["schedule"],
        "banks": [], "acquisition_results": [], "bank_results": [],
        "protocol_scope": {
            "cross_device_sync_used": False,
            "source_off_commands": "INFO only during a normal completed source-off bank; no ARM or START",
            "arm_only_commands": "ARM before BANK GO, then ESTOP after the completed bank; no START",
            "bounded_active_commands": "ARM before BANK GO; one TX START at least 2 ms after BANKSTART",
            "start_ack_limit_ms": MAX_BANKSTART_TO_GATE_ACK_MS,
            "maximum_active_events": MAX_ACTIVE_EVENTS,
            "commanded_gate_on_cap_ms": MAX_TOTAL_GATE_ON_MS,
            "per_event_gate_on_ms": ACTIVE_EVENT_GATE_ON_MS,
            "rf_edge_calibration": False,
        },
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(installation_path, installation, exclusive=True)
    _write_json(run_path, run_receipt, exclusive=True)

    failure: str | None = None
    try:
        installation["initial_restore_profiles"] = restore_helpers._live_restore_profiles(ports, plan)
        install_passed = _install_targets(ports, plan, installation)
        installation["result"] = "PASS" if install_passed else "FAIL"
        installation["completed_utc"] = datetime.now(timezone.utc).isoformat()
        _write_json(installation_path, installation)
        if not install_passed:
            run_receipt["result"] = "NOT-RUN_INSTALL-FAIL"
            failure = installation.get("failure", "target installation failed")
        else:
            statuses: dict[str, Any] = {}
            for alias in "ABC":
                status = (tx.verify_bank32_off_port(
                    ports[alias], plan["boards"][alias]["usb_identity_sha256"])
                    if alias in "AC" else tx.verify_tx_off_port(
                    ports[alias], plan["boards"][alias]["usb_identity_sha256"]))
                _verify_target_status(alias, status)
                statuses[alias] = status
            run_receipt["target_status_before_run"] = statuses
            run_receipt["result"] = "IN-PROGRESS"
            _write_json(run_path, run_receipt)

            for spec in plan["schedule"]:
                sequence = int(spec["sequence"])
                if spec["condition"] == "bounded-active" and sum(
                        row.get("condition") == "bounded-active"
                        for row in run_receipt["banks"]) >= MAX_ACTIVE_EVENTS:
                    raise RuntimeError("fixed aggregate active-event cap would be exceeded")
                payload_path = output_dir / f"bank-{sequence:02d}.raw32"
                source_path = payload_path.with_suffix(".tx.json")
                row: dict[str, Any] = {**spec, "result": "IN-PROGRESS",
                                       "payload_file": payload_path.name,
                                       "source_control_file": source_path.name,
                                       "started_utc": datetime.now(timezone.utc).isoformat()}
                run_receipt["banks"].append(row)
                _write_json(run_path, run_receipt)
                try:
                    outcome = _capture_one(
                        ports, plan, spec, payload_path,
                        operator_enabled_tx=(operator_confirmation == OPERATOR_CONFIRMATION))
                    _write_json(source_path, outcome["source_control"], exclusive=True)
                    row["capture_result"] = "PASS" if outcome["capture_passed"] else "FAIL"
                    row["source_control_result"] = (
                        "PASS" if outcome["source_control_passed"] else "FAIL")
                    row["tx_start_command_sent"] = (
                        outcome["source_control"].get("start_command_sent") is True)
                    row["artifacts"] = _existing_artifacts(payload_path, source_path)
                    row["bank_q_result"] = "PASS" if outcome["bank_q"] else "NOT-RUN"
                    if outcome["bank_q"]:
                        q_value = outcome["bank_q"]["metric"]["full_bank_q"]
                        bank_result = {
                            **{field: spec[field] for field in method.SCHEDULE_FIELDS},
                            "sample_count": method.SAMPLES_PER_BANK,
                            "q_rms": q_value,
                        }
                        row["sample_count"] = method.SAMPLES_PER_BANK
                        row["q_rms"] = q_value
                        if outcome["capture_passed"]:
                            run_receipt["acquisition_results"].append({
                                **bank_result,
                                "artifacts": row["artifacts"],
                                "acquisition_integrity": "PASS",
                            })
                    else:
                        bank_result = None
                    row["completed_utc"] = datetime.now(timezone.utc).isoformat()
                    if (outcome["capture_passed"] and outcome["source_control_passed"] and
                            bank_result is not None):
                        run_receipt["bank_results"].append({**bank_result,
                                                            "artifacts": row["artifacts"]})
                        row["result"] = "PASS"
                    else:
                        row["result"] = "FAIL"
                        row["failure"] = outcome["failure"]
                        failure = (f"bank {sequence} failed capture/source/control gate")
                except KeyboardInterrupt:
                    row["result"] = "INTERRUPTED"
                    row["completed_utc"] = datetime.now(timezone.utc).isoformat()
                    failure = f"bank {sequence} was interrupted; safe-off and restoration attempted"
                    run_receipt["result"] = "INTERRUPTED"
                except Exception as exc:
                    if not source_path.exists():
                        _write_json(source_path, {
                            "schema": "sdr8266-raw32-q-transfer-source-control/2",
                            **{field: spec[field] for field in method.SCHEDULE_FIELDS},
                            "condition": spec["condition"],
                            "receiver_alias": spec["receiver_alias"],
                            "source_alias": "B", "result": "FAIL",
                            "receiver_usb_identity_sha256": plan["boards"][
                                spec["receiver_alias"]]["usb_identity_sha256"],
                            "source_usb_identity_sha256": plan["boards"]["B"][
                                "usb_identity_sha256"],
                            "radio_off_verified": False,
                            "operation_failure": {
                                "type": type(exc).__name__, "message": str(exc),
                            },
                        }, exclusive=True)
                    row["result"] = "FAIL"
                    row["tx_start_command_sent"] = False
                    row["error"] = {"type": type(exc).__name__, "message": str(exc)}
                    row["artifacts"] = _existing_artifacts(payload_path, source_path)
                    row["completed_utc"] = datetime.now(timezone.utc).isoformat()
                    failure = f"bank {sequence}: {type(exc).__name__}: {exc}"
                _write_json(run_path, run_receipt)
                if row["result"] != "PASS":
                    break
            if failure is None and len(run_receipt["banks"]) == 24:
                run_receipt["result"] = "PASS"
            elif run_receipt.get("result") != "INTERRUPTED":
                run_receipt["result"] = "STOPPED_FIRST_FAILURE"
    except KeyboardInterrupt:
        run_receipt["result"] = "INTERRUPTED"
        failure = failure or "operator interrupted the run; restoration will follow"
    except Exception as exc:
        failure = failure or f"runner: {type(exc).__name__}: {exc}"
        installation["runner_error"] = {"type": type(exc).__name__, "message": str(exc)}
        installation["result"] = "FAIL"
        run_receipt["runner_error"] = {"type": type(exc).__name__, "message": str(exc)}
        if run_receipt["result"] == "NOT-RUN":
            run_receipt["result"] = "SETUP-FAIL"
        elif run_receipt["result"] == "IN-PROGRESS":
            run_receipt["result"] = "RUNNER-FAIL"
    finally:
        restoration: dict[str, Any] = {"result": "NOT-RUN"}
        if installation.get("flash_attempted_any") is True:
            safe_off: dict[str, Any] = {}
            for alias in "ABC":
                try:
                    status = (tx.verify_bank32_off_port(
                        ports[alias], plan["boards"][alias]["usb_identity_sha256"])
                        if alias in "AC" else tx.verify_tx_off_port(
                        ports[alias], plan["boards"][alias]["usb_identity_sha256"]))
                    safe_off[alias] = status
                except Exception as exc:
                    safe_off[alias] = {"result": "FAIL",
                                       "error": {"type": type(exc).__name__, "message": str(exc)}}
            run_receipt["target_safe_off_before_restore"] = safe_off
            try:
                restoration = restore_helpers._restore_all(ports, plan, restoration_path)
            except Exception as exc:
                restoration = {"result": "FAIL", "all_restored": False,
                               "all_board_radio_off": False,
                               "unexpected_restore_error": {
                                   "type": type(exc).__name__, "message": str(exc)}}
            run_receipt["restoration_result"] = restoration.get("result")
            run_receipt["all_restored"] = restoration.get("all_restored")
            run_receipt["all_restored_radios_off"] = restoration.get("all_board_radio_off")
            if restoration_path.is_file():
                run_receipt["restoration_file"] = restoration_path.relative_to(ROOT).as_posix()
                run_receipt["restoration_sha256"] = _sha256(restoration_path)
            postflight_dir = output_dir / "postflight"
            postflight = _postflight(ports, plan, postflight_dir)
            run_receipt["postflight_result"] = postflight.get("result")
            run_receipt["postflight"] = postflight
            if run_receipt.get("result") == "PASS" and restoration.get("result") != "PASS":
                run_receipt["result"] = "FAIL_RESTORATION"
            if run_receipt.get("result") == "PASS" and postflight.get("result") != "PASS":
                run_receipt["result"] = "FAIL_POSTFLIGHT"
        else:
            run_receipt["restoration_result"] = "NOT-REQUIRED_NO_FLASH_ATTEMPT"
            run_receipt["postflight_result"] = "NOT-RUN"
        active_start_count = sum(
            item.get("tx_start_command_sent") is True for item in run_receipt.get("banks", []))
        run_receipt["active_start_command_count"] = active_start_count
        run_receipt["commanded_gate_on_upper_bound_ms"] = active_start_count * ACTIVE_EVENT_GATE_ON_MS
        run_receipt["aggregate_gate_on_cap_ms"] = MAX_TOTAL_GATE_ON_MS
        if (active_start_count > MAX_ACTIVE_EVENTS or
                active_start_count * ACTIVE_EVENT_GATE_ON_MS > MAX_TOTAL_GATE_ON_MS):
            run_receipt["gate_on_budget_gate"] = "FAIL"
            run_receipt["result"] = "FAIL_GATE_ON_BUDGET"
            failure = failure or "aggregate commanded gate-on cap exceeded"
        else:
            run_receipt["gate_on_budget_gate"] = "PASS"
        run_receipt["failure"] = failure
        run_receipt["completed_utc"] = datetime.now(timezone.utc).isoformat()
        _write_json(run_path, run_receipt)
    return run_receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--operator-confirmation",
                        help=f"required for active TX banks: {OPERATOR_CONFIRMATION}")
    parser.add_argument("--port-a", help="remapped locator for frozen Board A identity")
    parser.add_argument("--port-b", help="remapped locator for frozen Board B identity")
    parser.add_argument("--port-c", help="remapped locator for frozen Board C identity")
    args = parser.parse_args()
    result = run(args.plan, args.output_dir,
                 operator_confirmation=args.operator_confirmation,
                 port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
    print(json.dumps({"result": result.get("result"), "failure": result.get("failure"),
                      "run": str(_path(args.output_dir, "run output directory") / "run.json")},
                     indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
