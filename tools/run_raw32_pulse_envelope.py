#!/usr/bin/env python3
"""Install, run, restore, and receipt the frozen 24-bank ESP8266 pulse screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_pulse_envelope import (  # noqa: E402
    CONDITIONS,
    DEFAULT_SCHEDULE_SEED,
    PulseEnvelopeBankError,
    capture_raw32_pulse_envelope_bank,
    make_schedule,
    verify_bank32_off_port,
    verify_tx_off_port,
)
from sdr8266.rawburst_capture import emergency_rawburst_off, identify_rawburst_port  # noqa: E402
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402
from sdr8266.raw32_pulse_envelope_analysis import (  # noqa: E402
    EXPECTED_COVERAGE_FAILURE_POLICY,
    EXPECTED_ANALYSIS_DESIGN,
    EXPECTED_START_ORDER,
    PLAN_SCHEMA,
    RUN_SCHEMA,
)
from sdr8266.build_provenance import (  # noqa: E402
    RECEIVER_TARGET,
    SOURCE_TARGET,
    TX_SYNC_RESPONSE_LAYOUT,
    verify_target_build_sources,
)
from run_raw32_bank_smoke import _flash_image  # noqa: E402
from preregister_raw32_pulse_envelope import (  # noqa: E402
    IMPLEMENTATION_FILES as PLAN_IMPLEMENTATION_FILES,
)


OPERATOR_CONFIRMATION = "RUN-BOUNDED-2412-TONEBURST"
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


def _best_effort_receipt_checkpoint(path: Path, value: dict[str, Any]) -> None:
    """Record checkpoint failures without interrupting mandatory hardware restoration."""
    try:
        _write_json(path, value)
    except Exception as exc:
        errors = value.setdefault("checkpoint_write_errors", [])
        if isinstance(errors, list):
            errors.append({"type": type(exc).__name__, "message": str(exc),
                           "path": path.as_posix()})


def _utc_age(created_utc: str) -> float:
    created = datetime.fromisoformat(created_utc.replace("Z", "+00:00"))
    if created.tzinfo is None:
        raise ValueError("preflight timestamp must include a timezone")
    age = (datetime.now(timezone.utc) - created.astimezone(timezone.utc)).total_seconds()
    if age < -5 or age > MAX_PREFLIGHT_AGE_S:
        raise ValueError("status-only preflight is older than the 30-minute run limit")
    return max(0.0, age)


def _verify_preflight_collection(plan: dict[str, Any], collection_path: Path) -> float:
    collection = _read_json(collection_path)
    safe_off = collection.get("preflight_safe_off", {})
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            not isinstance(safe_off, dict) or set(safe_off) != set("ABC")):
        raise ValueError("preflight collection did not pass A/B/C all-board safe-off")

    ports = collection.get("selected_ports", {})
    identities = collection.get("usb_identity_sha256_by_alias", {})
    boards = plan.get("boards", {})
    if (not isinstance(ports, dict) or set(ports) != set("ABC") or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            not isinstance(boards, dict) or set(boards) != set("ABC")):
        raise ValueError("preflight collection does not bind all three planned boards")
    for alias in "ABC":
        board = boards[alias]
        receipt = safe_off[alias]
        expected_identity = str(board.get("usb_identity_sha256", "")).upper()
        port = board.get("port_at_preflight")
        if (not isinstance(receipt, dict) or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("result") != "PASS" or
                receipt.get("radio_off_verified") is not True or
                port is None or ports[alias] != port or
                str(identities[alias]).upper() != expected_identity or
                receipt.get("port") != port or
                str(receipt.get("usb_identity_sha256", "")).upper() != expected_identity):
            raise ValueError(f"Board {alias} final safe-off receipt differs from its frozen identity")
    return _utc_age(str(collection.get("created_utc", "")))


def verify_plan(plan_path: Path) -> tuple[dict[str, Any], str]:
    plan_path = _path(plan_path, "preregistration")
    plan = _read_json(plan_path)
    plan_hash = _sha256(plan_path)
    if (plan.get("schema") != PLAN_SCHEMA or
            plan.get("result") != "NOT-RUN"):
        raise ValueError("runner requires a frozen NOT-RUN pulse-envelope plan")
    seed = plan.get("schedule_seed")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed == DEFAULT_SCHEDULE_SEED - 1:
        raise ValueError("preregistration has no valid integer schedule seed")
    if plan.get("schedule") != make_schedule(seed):
        raise ValueError("preregistered 24-bank schedule differs from the pinned generator")
    schedule = plan["schedule"]
    if len(schedule) != 24 or any(item.get("condition") not in CONDITIONS for item in schedule):
        raise ValueError("preregistration must contain 24 fixed bank cells")
    for alias in ("A", "C"):
        if sum(item.get("receiver") == alias and item.get("condition") == condition
               for item in schedule for condition in (item.get("condition"),)) != 12:
            raise ValueError(f"Board {alias} schedule count differs from 12 banks")
    if (sum(item.get("condition") == "bounded-active" for item in schedule) != 8 or
            sum(item.get("condition") == "source-off" for item in schedule) != 8 or
            sum(item.get("condition") == "arm-only" for item in schedule) != 8):
        raise ValueError("schedule condition counts differ from the frozen four-replicate design")
    if plan.get("analysis_plan") != EXPECTED_ANALYSIS_DESIGN:
        raise ValueError("preregistered analysis differs from the fixed row-timed design")
    if (plan.get("coverage_failure_policy") != EXPECTED_COVERAGE_FAILURE_POLICY or
            plan.get("post_run_interpretation_gates") != [EXPECTED_COVERAGE_FAILURE_POLICY]):
        raise ValueError("preregistered coverage policy differs from the post-run interpretation gate")

    boards = plan.get("boards", {})
    if set(boards) != set("ABC"):
        raise ValueError("plan must bind Boards A/B/C")
    identities = [boards[alias].get("usb_identity_sha256", "").upper() for alias in "ABC"]
    ports = [boards[alias].get("port_at_preflight") for alias in "ABC"]
    if (any(not re.fullmatch(r"[0-9A-F]{64}", identity) for identity in identities) or
            len(set(identities)) != 3 or len({str(port).casefold() for port in ports}) != 3):
        raise ValueError("plan does not positively bind three distinct board identities and locators")

    collection_binding = plan.get("preflight_receipts", {}).get("collection", {})
    collection_path = _path(collection_binding.get("file", ""), "preflight collection")
    if not collection_path.is_file() or _sha256(collection_path) != collection_binding.get("sha256"):
        raise ValueError("preflight collection changed after plan freeze")
    preflight_age = _verify_preflight_collection(plan, collection_path)
    for alias in "ABC":
        binding = plan["preflight_receipts"].get("boards", {}).get(alias, {})
        receipt_path = _path(binding.get("file", ""), f"Board {alias} preflight")
        if not receipt_path.is_file() or _sha256(receipt_path) != binding.get("sha256"):
            raise ValueError(f"Board {alias} preflight receipt changed after freeze")
    plan["preflight_age_seconds_at_run"] = preflight_age

    implementation = plan.get("implementation_file_sha256")
    if (not isinstance(implementation, dict) or
            set(implementation) != set(PLAN_IMPLEMENTATION_FILES)):
        raise ValueError("plan implementation hash set differs from the frozen source list")
    for relative, expected_hash in implementation.items():
        source = _path(relative, "implementation source")
        if not source.is_file() or _sha256(source) != expected_hash:
            raise ValueError(f"frozen implementation source changed: {relative}")
    artifacts = plan.get("artifacts", {})
    required_artifacts = {"receiver_target", "source_target", "restore_A", "restore_B", "restore_C"}
    if set(artifacts) != required_artifacts:
        raise ValueError("plan firmware artifact set is incomplete")
    for key, artifact in artifacts.items():
        image = _path(artifact.get("image_file", ""), f"{key} image")
        receipt = _path(artifact.get("receipt_file", ""), f"{key} build receipt")
        if (not image.is_file() or _sha256(image) != artifact.get("image_sha256") or
                image.stat().st_size != artifact.get("image_bytes") or
                not receipt.is_file() or _sha256(receipt) != artifact.get("receipt_sha256")):
            raise ValueError(f"frozen {key} image or build receipt changed")
    for key, expected_specimen in (
            ("receiver_target", "rawburst-bank-runtime-0.1.1"),
            ("source_target", "tx-fixed-2412-timing-0.1.24")):
        artifact = artifacts[key]
        build = _read_json(_path(artifact["receipt_file"], f"{key} build receipt"))
        target_source = RECEIVER_TARGET if key == "receiver_target" else SOURCE_TARGET
        receipt_sources = verify_target_build_sources(
            build, target_source, implementation, ROOT)
        if artifact.get("build_source_sha256") != receipt_sources:
            raise ValueError(f"frozen {key} source binding differs from its exact build receipt")
        build_hash = build.get("artifact_sha256") or build.get("sha256")
        build_bytes = build.get("artifact_bytes") or build.get("bytes")
        if (build.get("result") != "PASS" or build.get("claim_class") != "TARGET-BUILD" or
                build.get("image_header_and_checksum") != "PASS" or
                build.get("specimen") != expected_specimen or
                str(build_hash).upper() != str(artifact.get("image_sha256", "")).upper() or
                build_bytes != artifact.get("image_bytes")):
            raise ValueError(f"frozen {key} receipt does not bind its exact target build")
        if key == "receiver_target":
            settings = build.get("settings", {})
            if (settings.get("reported_version") != "BANK32-0.1.1" or
                    settings.get("raw32_bank_time_sync") is not True or
                    settings.get("metadata_bytes") != 640 or
                    settings.get("row_period_us") != 3000 or
                    build.get("map_result") != "PASS"):
                raise ValueError("receiver target receipt differs from BANK32-0.1.1 SYNC profile")
        else:
            sync = build.get("clock_sync_protocol", {})
            epoch = build.get("absolute_toneburst_epoch", {})
            if (sync.get("command_ascii") != "TX SYNC\\n" or
                    sync.get("response_bytes") != 9 or
                    sync.get("response_layout") != TX_SYNC_RESPONSE_LAYOUT or
                    epoch.get("meaning") !=
                        "ESP8266 micros() value immediately before the first gate-register-on write"):
                raise ValueError("source target receipt lacks the frozen TX SYNC/edge epoch")
    source_profile = plan.get("source_profile_during_run", {})
    receiver_profile = plan.get("receiver_profile_during_run", {})
    gate_ack = source_profile.get("post_gate_readback_ack", {})
    if (receiver_profile.get("firmware") != "sdr8266-rawburst" or
            receiver_profile.get("version") != "BANK32-0.1.1" or
            receiver_profile.get("cpu_mhz") != 80 or
            receiver_profile.get("serial_baud") != 115200 or
            receiver_profile.get("channel") != 1 or
            receiver_profile.get("center_mhz") != 2412 or
            receiver_profile.get("bank_rows") != 32 or
            receiver_profile.get("samples_per_row") != 64 or
            receiver_profile.get("metadata_bytes") != 640 or
            receiver_profile.get("binary_cpu_clock_sync") is not True or
            receiver_profile.get("first_row_offset_us") != 1000 or
            receiver_profile.get("row_period_us") != 3000 or
            receiver_profile.get("max_row_lateness_us") != 1000):
        raise ValueError("receiver profile differs from the frozen BANK32-0.1.1 time-sync design")
    if (source_profile.get("firmware") != "sdr8266-tx-fixed-2412" or
            source_profile.get("version") != "0.1.24" or
            source_profile.get("channel") != 1 or source_profile.get("center_mhz") != 2412 or
            source_profile.get("pulse_on_ms") != 10 or
            source_profile.get("pulse_gap_ms") != 10 or
            source_profile.get("pulse_count") != 4 or
            source_profile.get("nominal_active_duration_ms") != 70 or
            source_profile.get("max_gate_readback_lateness_us") != 2000 or
            source_profile.get("start_order") != EXPECTED_START_ORDER or
            source_profile.get("max_bankstart_to_gate_ack_ms") != 15.0 or
            source_profile.get("minimum_tx_start_delay_after_bankstart_ms") != 2.0 or
            source_profile.get("max_single_sync_uncertainty_ns") != 1_250_000 or
            source_profile.get("max_combined_sync_uncertainty_ns") != 2_500_000 or
            gate_ack.get("wire_line_body") !=
                "TX_BURST_STARTED profile=4x10ms gate_on_readback=1" or
            gate_ack.get("emitted_after_gate_register_on_readback") is not True):
        raise ValueError("source profile or timing limits differ from the frozen method")
    return plan, plan_hash


def _ports(plan: dict[str, Any], overrides: dict[str, str | None]) -> dict[str, str]:
    ports = {
        alias: overrides.get(alias) or plan["boards"][alias]["port_at_preflight"]
        for alias in "ABC"
    }
    if len({port.casefold() for port in ports.values()}) != 3:
        raise ValueError("runtime A/B/C ports must be distinct")
    for alias in "ABC":
        validate_candidate_fingerprint(
            ports[alias], plan["boards"][alias]["usb_identity_sha256"])
    return ports


def _verify_target_status(alias: str, status: dict[str, Any]) -> None:
    expected = TARGET_PROFILE[alias]
    observed = (status.get("final", {}) if alias in "AC" else
                status.get("final_info", {}))
    if (status.get("result") != "PASS" or
            status.get("radio_off_verified") is not True or
            observed.get("firmware") != expected[0] or
            observed.get("version") != expected[1] or
            observed.get("chip") != "ESP8266EX" or
            observed.get("cpu_mhz") != expected[2] or
            observed.get("radio") != "off"):
        raise RuntimeError(f"Board {alias} did not verify the exact target profile radio-off")


def _live_restore_profiles(ports: dict[str, str], plan: dict[str, Any]) -> dict[str, Any]:
    identities = {alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"}
    statuses: dict[str, Any] = {}
    for alias in "AC":
        baud = RESTORE_BAUD[alias]
        info = identify_rawburst_port(ports[alias], baud=baud)
        expected = RESTORE_PROFILE[alias]
        if (info.get("firmware") != expected[0] or info.get("version") != expected[1] or
                info.get("chip") != "ESP8266EX" or info.get("cpu_mhz") != expected[2] or
                info.get("radio") != "off" or info.get("channel") != 0 or
                info.get("rx_pll_offset_units") != 0):
            raise RuntimeError(f"Board {alias} is not at its frozen centered/off restore profile")
        statuses[alias] = {"result": "PASS", "info": info}
    status = operate_tx_fixture(ports["B"], "Board B", "status")
    info = status.get("firmware", {})
    expected = RESTORE_PROFILE["B"]
    if (status.get("result") != "PASS" or status.get("radio_off_verified") is not True or
            info.get("firmware") != expected[0] or info.get("version") != expected[1] or
            info.get("chip") != "ESP8266EX" or info.get("cpu_mhz") != expected[2] or
            info.get("radio") != "off"):
        raise RuntimeError("Board B is not at its frozen stopped/off restore profile")
    statuses["B"] = status
    return statuses


def _artifact(plan: dict[str, Any], key: str) -> dict[str, Any]:
    return plan["artifacts"][key]


def _install_targets(ports: dict[str, str], plan: dict[str, Any], receipt: dict[str, Any]) -> bool:
    targets = {"A": "receiver_target", "C": "receiver_target", "B": "source_target"}
    order = ("A", "C", "B")
    for alias in order:
        item = {"alias": alias, "target_artifact": targets[alias],
                "attempt_started_utc": datetime.now(timezone.utc).isoformat(),
                "flash_attempted": True, "result": "IN-PROGRESS"}
        receipt["boards"][alias] = item
        receipt["flash_attempted_any"] = True
        _write_json(Path(receipt["receipt_file_path"]), receipt)
        try:
            artifact = _artifact(plan, targets[alias])
            item["flash"] = _flash_image(
                ports[alias], plan["boards"][alias]["usb_identity_sha256"],
                artifact["image_file"], artifact["image_sha256"], artifact["image_bytes"])
            if alias in "AC":
                item["target_info"] = verify_bank32_off_port(
                    ports[alias], plan["boards"][alias]["usb_identity_sha256"])
            else:
                item["target_info"] = verify_tx_off_port(
                    ports[alias], plan["boards"][alias]["usb_identity_sha256"])
            _verify_target_status(alias, item["target_info"])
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


def _restore_all(ports: dict[str, str], plan: dict[str, Any], receipt_path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "schema": "sdr8266-raw32-pulse-envelope-restoration/1",
        "result": "FAIL", "restored": {},
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    identities = {alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"}
    pre_restore: dict[str, Any] = {}
    for alias in "ABC":
        try:
            if alias in "AC":
                pre_restore[alias] = verify_bank32_off_port(ports[alias], identities[alias])
            else:
                pre_restore[alias] = verify_tx_off_port(ports[alias], identities[alias])
        except Exception as exc:
            pre_restore[alias] = {"result": "FAIL", "error": f"{type(exc).__name__}: {exc}"}
    result["target_safe_off"] = pre_restore
    _best_effort_receipt_checkpoint(receipt_path, result)

    restore_errors: dict[str, Any] = {}
    for alias in "ABC":
        item: dict[str, Any] = {"result": "IN-PROGRESS"}
        result["restored"][alias] = item
        _best_effort_receipt_checkpoint(receipt_path, result)
        try:
            art = _artifact(plan, f"restore_{alias}")
            item["image"] = art
            item["flash"] = _flash_image(
                ports[alias], identities[alias], art["image_file"],
                art["image_sha256"], art["image_bytes"])
            item["result"] = "PASS"
        except Exception as exc:
            item["result"] = "FAIL"
            item["error"] = {"type": type(exc).__name__, "message": str(exc)}
            restore_errors[alias] = item["error"]
        _best_effort_receipt_checkpoint(receipt_path, result)

    final: dict[str, Any] = {}
    for alias in "ABC":
        try:
            if alias in "AC":
                off = emergency_rawburst_off(ports[alias], baud=RESTORE_BAUD[alias])
                info = off.get("firmware", {})
                expected = RESTORE_PROFILE[alias]
                passed = (off.get("radio_off_verified") is True and
                          info.get("firmware") == expected[0] and
                          info.get("version") == expected[1] and
                          info.get("radio") == "off")
                final[alias] = {"result": "PASS" if passed else "FAIL", "status": off}
            else:
                status = operate_tx_fixture(ports[alias], "Board B", "estop")
                info = status.get("firmware", {})
                expected = RESTORE_PROFILE[alias]
                passed = (status.get("radio_off_verified") is True and
                          status.get("shutdown_checks_passed") is True and
                          info.get("firmware") == expected[0] and
                          info.get("version") == expected[1] and
                          info.get("radio") == "off")
                final[alias] = {"result": "PASS" if passed else "FAIL", "status": status}
        except Exception as exc:
            final[alias] = {"result": "FAIL",
                            "error": {"type": type(exc).__name__, "message": str(exc)}}
    result["final_safe_off"] = final
    result["all_restored"] = all(item.get("result") == "PASS"
                                  for item in result["restored"].values())
    result["all_board_radio_off"] = all(item.get("result") == "PASS"
                                       for item in final.values())
    result["restoration_errors"] = restore_errors
    result["result"] = "PASS" if result["all_restored"] and result["all_board_radio_off"] else "FAIL"
    _best_effort_receipt_checkpoint(receipt_path, result)
    return result


def run(plan_path: Path, output_dir: Path, *,
        operator_confirmation: str | None = None,
        port_a: str | None = None, port_b: str | None = None,
        port_c: str | None = None) -> dict[str, Any]:
    plan_path = _path(plan_path, "preregistration")
    plan, plan_hash = verify_plan(plan_path)
    if any(item["condition"] == "bounded-active" for item in plan["schedule"]):
        if operator_confirmation != OPERATOR_CONFIRMATION:
            raise PermissionError(
                f"controlled 2.412 GHz source start requires --operator-confirmation {OPERATOR_CONFIRMATION}")
    output_dir = _path(output_dir, "run output directory")
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite run output directory: {output_dir}")
    ports = _ports(plan, {"A": port_a, "B": port_b, "C": port_c})
    output_dir.mkdir(parents=True, exist_ok=False)
    installation_path = output_dir / "installation.json"
    run_path = output_dir / "run.json"
    restoration_path = output_dir / "restoration.json"
    install = {
        "schema": "sdr8266-raw32-pulse-envelope-installation/1",
        "result": "IN-PROGRESS", "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": _path(plan_path, "preregistration").relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_hash,
        "ports": ports,
        "boards": {}, "flash_attempted_any": False,
        "receipt_file_path": str(installation_path),
    }
    run_receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "result": "NOT-RUN", "preregistration_file": install["preregistration_file"],
        "preregistration_sha256": plan_hash,
        "installation_receipt": "installation.json",
        "ports": ports, "usb_identity_sha256_by_alias": {
            alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"},
        "schedule": plan["schedule"], "banks": [],
        "closeout_safe_off": {}, "restoration_receipt": "restoration.json",
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(installation_path, install, exclusive=True)
    _write_json(run_path, run_receipt, exclusive=True)

    bank_failure: str | None = None
    installation_pass = False
    initial_status: dict[str, Any] = {}
    try:
        initial_status = _live_restore_profiles(ports, plan)
        install["initial_restore_profiles"] = initial_status
        installation_pass = _install_targets(ports, plan, install)
        install["result"] = "PASS" if installation_pass else "FAIL"
        install["completed_utc"] = datetime.now(timezone.utc).isoformat()
        _write_json(installation_path, install)
        if not installation_pass:
            run_receipt["result"] = "NOT-RUN_INSTALL-FAIL"
            return_value = run_receipt
        else:
            target_status: dict[str, Any] = {}
            for alias in "ABC":
                if alias in "AC":
                    target_status[alias] = verify_bank32_off_port(
                        ports[alias], plan["boards"][alias]["usb_identity_sha256"])
                else:
                    target_status[alias] = verify_tx_off_port(
                        ports[alias], plan["boards"][alias]["usb_identity_sha256"])
                _verify_target_status(alias, target_status[alias])
            run_receipt["target_status_before_run"] = target_status
            run_receipt["result"] = "IN-PROGRESS"
            _write_json(run_path, run_receipt)

            for spec in plan["schedule"]:
                bank_index = int(spec["bank_index"])
                payload_path = output_dir / f"bank-{bank_index:02d}.raw32"
                record: dict[str, Any] = {**spec,
                    "payload_file": payload_path.name,
                    "start_utc": datetime.now(timezone.utc).isoformat(),
                    "result": "IN-PROGRESS"}
                run_receipt["banks"].append(record)
                _write_json(run_path, run_receipt)
                alias = spec["receiver"]
                try:
                    duplex = capture_raw32_pulse_envelope_bank(
                        ports[alias], ports["B"], payload_path,
                        receiver_alias=alias, source_alias="B",
                        receiver_usb_identity_sha256=plan["boards"][alias]["usb_identity_sha256"],
                        source_usb_identity_sha256=plan["boards"]["B"]["usb_identity_sha256"],
                        condition=spec["condition"],
                        operator_enabled_tx=operator_confirmation == OPERATOR_CONFIRMATION)
                    record["result"] = duplex["result"]
                    record["duplex_file"] = payload_path.with_suffix(".duplex.json").name
                    record["artifact_sha256"] = {
                        name: _sha256(output_dir / filename)
                        for name, filename in {
                            "payload": payload_path.name,
                            "metadata": payload_path.with_suffix(".metadata.bin").name,
                            "bank": payload_path.with_suffix(".bank.json").name,
                            "duplex": payload_path.with_suffix(".duplex.json").name,
                        }.items()
                    }
                except KeyboardInterrupt:
                    record["result"] = "INTERRUPTED"
                    bank_failure = "operator interrupted the active bank; immediate stop/recovery and restoration follow"
                    run_receipt["result"] = "INTERRUPTED"
                    record["completed_utc"] = datetime.now(timezone.utc).isoformat()
                    _write_json(run_path, run_receipt)
                    raise
                except Exception as exc:
                    record["result"] = "FAIL"
                    record["error"] = {"type": type(exc).__name__, "message": str(exc)}
                    if isinstance(exc, PulseEnvelopeBankError):
                        record["duplex_file"] = exc.receipt_path.name
                    bank_failure = f"bank {bank_index} failed: {type(exc).__name__}: {exc}"
                record["completed_utc"] = datetime.now(timezone.utc).isoformat()
                _write_json(run_path, run_receipt)
                if record["result"] != "PASS":
                    break
            if bank_failure is None and len(run_receipt["banks"]) == 24:
                run_receipt["result"] = "PASS"
            elif run_receipt["result"] != "INTERRUPTED":
                run_receipt["result"] = "STOPPED_FIRST_FAILURE"
            return_value = run_receipt
    except KeyboardInterrupt:
        if run_receipt.get("result") != "INTERRUPTED":
            run_receipt["result"] = "INTERRUPTED"
        return_value = run_receipt
    except Exception as exc:
        bank_failure = f"runner: {type(exc).__name__}: {exc}"
        install["runner_error"] = {"type": type(exc).__name__, "message": str(exc)}
        install["result"] = "FAIL"
        run_receipt["runner_error"] = {"type": type(exc).__name__, "message": str(exc)}
        return_value = run_receipt
        if run_receipt.get("result") == "NOT-RUN":
            run_receipt["result"] = "SETUP-FAIL"
        elif run_receipt.get("result") == "IN-PROGRESS":
            run_receipt["result"] = "RUNNER-FAIL"
    finally:
        if install.get("flash_attempted_any") is True:
            closeout: dict[str, Any] = {}
            for alias in "ABC":
                try:
                    if alias in "AC":
                        closeout[alias] = verify_bank32_off_port(
                            ports[alias], plan["boards"][alias]["usb_identity_sha256"])
                    else:
                        closeout[alias] = verify_tx_off_port(
                            ports[alias], plan["boards"][alias]["usb_identity_sha256"])
                except Exception as exc:
                    closeout[alias] = {"result": "FAIL",
                                        "error": {"type": type(exc).__name__, "message": str(exc)}}
            run_receipt["closeout_safe_off"] = closeout
            run_receipt["all_target_radios_off"] = all(
                item.get("radio_off_verified") is True for item in closeout.values())
            try:
                restore = _restore_all(ports, plan, restoration_path)
            except Exception as exc:
                restore = {"result": "FAIL", "all_restored": False,
                           "all_board_radio_off": False, "restored": {},
                           "final_safe_off": {},
                           "unexpected_restore_error": {
                               "type": type(exc).__name__, "message": str(exc)}}
            run_receipt["restoration_result"] = restore.get("result")
            run_receipt["all_restored"] = restore.get("all_restored")
            run_receipt["all_restored_radios_off"] = restore.get("all_board_radio_off")
            run_receipt["restoration_summary"] = {
                alias: {
                    "result": restore.get("restored", {}).get(alias, {}).get("result"),
                    "final_safe_off": restore.get("final_safe_off", {}).get(alias, {}).get("result"),
                } for alias in "ABC"
            }
            if restore.get("unexpected_restore_error"):
                run_receipt["restoration_error"] = restore["unexpected_restore_error"]
            if run_receipt.get("result") == "PASS" and restore.get("result") != "PASS":
                run_receipt["result"] = "FAIL_RESTORATION"
        else:
            run_receipt["restoration_result"] = "NOT-REQUIRED_NO_FLASH_ATTEMPT"
        run_receipt["failure"] = bank_failure
        run_receipt["completed_utc"] = datetime.now(timezone.utc).isoformat()
        try:
            _write_json(run_path, run_receipt)
        except Exception as exc:
            run_receipt["final_run_receipt_write_error"] = {
                "type": type(exc).__name__, "message": str(exc)}

    return run_receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new evidence directory inside this repository")
    parser.add_argument("--operator-confirmation",
                        help=f"required for active banks: {OPERATOR_CONFIRMATION}")
    parser.add_argument("--port-a", help="optional remapped port for frozen Board A identity")
    parser.add_argument("--port-b", help="optional remapped port for frozen Board B identity")
    parser.add_argument("--port-c", help="optional remapped port for frozen Board C identity")
    args = parser.parse_args()
    result = run(args.plan, args.output_dir,
                 operator_confirmation=args.operator_confirmation,
                 port_a=args.port_a, port_b=args.port_b, port_c=args.port_c)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
