#!/usr/bin/env python3
"""Run the frozen, balanced Board A / Board C rawburst comparison."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import capture_port, identify_rawburst_port
from sdr8266.txcontrol import operate_tx_fixture

EXPECTED_VERSION = "0.1.5"
EXPECTED_CPU_MHZ = 160
EXPECTED_BAUD = 460800
EXPECTED_SAMPLES = 2048
EXPECTED_RX_OFFSET = 12
EXPECTED_TX_OFFSETS = (-12, -9, -6, -3, 0, 3, 6)
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000
EXPECTED_RECEIVER_IMAGE_SHA256 = "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF"
EXPECTED_SOURCE_IMAGE_SHA256 = "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C"
EXPECTED_RESTORE_IMAGE_SHA256 = "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"
EXPECTED_IMPLEMENTATION_FILES = (
    "tools/run_rawburst_matched_receiver_scan.py",
    "tools/analyze_rawburst_matched_receiver_scan.py",
    "tools/capture_rawburst.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_offset.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/formats.py",
    "specimens/rawburst/src/main.cpp",
    "specimens/rawburst/platformio.ini",
    "requirements.txt",
)
EXPECTED_SOURCE_SNAPSHOT_FILES = {
    "matched_receiver": {
        "specimens/rawburst/src/main.cpp",
        "specimens/rawburst/platformio.ini",
    },
    "source": {
        "specimens/tx/src/main.cpp",
        "specimens/tx/platformio.ini",
    },
    "board_a_restore": {
        "specimens/rawburst/src/main.cpp",
        "specimens/rawburst/platformio.ini",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def _portable(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def verify_registered_inputs(preregistration: dict[str, Any], *,
                             repo_root: Path = ROOT) -> None:
    """Fail before hardware access if a plan's tools or firmware artifacts changed."""
    implementation = preregistration.get("implementation_sources") or {}
    if set(implementation) != set(EXPECTED_IMPLEMENTATION_FILES):
        raise ValueError("preregistration must hash every registered runner, DSP, protocol and firmware source")
    for relative, expected_hash in implementation.items():
        path = (repo_root / relative).resolve()
        if not path.is_file() or _sha256(path) != expected_hash:
            raise ValueError(f"registered implementation source changed: {relative}")

    snapshots = preregistration.get("firmware_source_snapshots") or {}
    if set(snapshots) != set(EXPECTED_SOURCE_SNAPSHOT_FILES):
        raise ValueError("preregistration must pin matched, source and restoration firmware source snapshots")
    for name, expected_paths in EXPECTED_SOURCE_SNAPSHOT_FILES.items():
        snapshot = snapshots[name]
        commit = snapshot.get("source_commit")
        files = snapshot.get("files_sha256") or {}
        if (not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit) or
                set(files) != expected_paths):
            raise ValueError(f"firmware source snapshot metadata is incomplete: {name}")
        for relative, expected_hash in files.items():
            if not re.fullmatch(r"[0-9A-F]{64}", str(expected_hash)):
                raise ValueError(f"invalid source snapshot hash: {name}/{relative}")
            result = subprocess.run(
                ["git", "-C", str(repo_root), "show", f"{commit}:{relative}"],
                check=False, capture_output=True,
            )
            if result.returncode != 0 or hashlib.sha256(result.stdout).hexdigest().upper() != expected_hash:
                raise ValueError(f"pinned firmware source snapshot changed: {name}/{relative}")

    artifacts = preregistration.get("artifacts") or {}
    expected_images = {
        "matched_receiver": EXPECTED_RECEIVER_IMAGE_SHA256,
        "source": EXPECTED_SOURCE_IMAGE_SHA256,
        "board_a_restore": EXPECTED_RESTORE_IMAGE_SHA256,
    }
    if set(artifacts) != set(expected_images):
        raise ValueError("preregistration must pin the matched RX, source and Board A restore artifacts")
    for name, expected_image_hash in expected_images.items():
        entry = artifacts[name]
        image_path = (repo_root / entry["image_file"]).resolve()
        build_path = (repo_root / entry["build_receipt_file"]).resolve()
        if (not image_path.is_file() or _sha256(image_path) != entry.get("image_sha256") or
                entry.get("image_sha256") != expected_image_hash):
            raise ValueError(f"registered firmware image changed: {name}")
        if (not build_path.is_file() or
                _sha256(build_path) != entry.get("build_receipt_sha256")):
            raise ValueError(f"registered build receipt changed: {name}")
        build_receipt = json.loads(build_path.read_text(encoding="utf-8"))
        if (build_receipt.get("result") != "PASS" or
                build_receipt.get("sha256") != expected_image_hash):
            raise ValueError(f"build receipt does not bind the registered image: {name}")
        map_file = entry.get("map_receipt_file")
        if map_file:
            map_path = (repo_root / map_file).resolve()
            if (not map_path.is_file() or
                    _sha256(map_path) != entry.get("map_receipt_sha256")):
                raise ValueError(f"registered SRAM map receipt changed: {name}")
            map_receipt = json.loads(map_path.read_text(encoding="utf-8"))
            if map_receipt.get("result") != "PASS":
                raise ValueError(f"registered SRAM map receipt did not pass: {name}")


def _validate_receiver(info: dict[str, Any], alias: str) -> dict[str, Any]:
    required = {
        "firmware": "sdr8266-rawburst", "version": EXPECTED_VERSION,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": EXPECTED_CPU_MHZ, "serial_baud": EXPECTED_BAUD,
        "serial_format": "8N1", "radio": "off", "map_safe": True,
        "channel": 0, "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
    }
    mismatches = [key for key, expected in required.items() if info.get(key) != expected]
    if mismatches:
        raise RuntimeError(f"{alias} receiver profile mismatch: {', '.join(mismatches)}")
    return {"alias": alias, **{key: info.get(key) for key in required}}


def _validate_source(status: dict[str, Any], alias: str = "Board B") -> dict[str, Any]:
    firmware = status.get("firmware") or {}
    required_status = status.get("result") == "PASS" and status.get("radio_off_verified") is True
    required_shutdown = status.get("shutdown_checks_passed") is True
    required_firmware = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
        "radio": "off", "center_mhz": 0, "channel": 0,
        "tx_pll_offset_units": 0, "tone_gate_off_readback": True,
        "pbus_teardown_ok": True, "manual_mode_off_readback": True,
        "wifi_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }
    mismatches = [key for key, expected in required_firmware.items()
                  if firmware.get(key) != expected]
    if not required_status or not required_shutdown or mismatches:
        detail = ", ".join(mismatches) if mismatches else "shutdown/status gate"
        raise RuntimeError(f"{alias} source is not independently verified radio-off: {detail}")
    return {"alias": alias, "action": status.get("action"),
            "result": status.get("result"), "radio_off_verified": status.get("radio_off_verified"),
            "shutdown_checks_passed": status.get("shutdown_checks_passed"),
            "firmware": {key: firmware.get(key) for key in required_firmware}}


def build_schedule(offset_orders: list[list[int]]) -> list[dict[str, Any]]:
    """Expand the preregistered order into paired on/off A/C captures."""
    if len(offset_orders) != 2:
        raise ValueError("the frozen method must contain exactly two randomized offset orders")
    for order in offset_orders:
        if len(order) != len(EXPECTED_TX_OFFSETS) or set(order) != set(EXPECTED_TX_OFFSETS):
            raise ValueError("each offset order must contain each of the seven frozen settings once")

    schedule: list[dict[str, Any]] = []
    sequence = 0
    for replicate, offsets in enumerate(offset_orders, start=1):
        receiver_order = ("A", "C") if replicate == 1 else ("C", "A")
        for tx_offset in offsets:
            for receiver in receiver_order:
                off_first = ((replicate == 1 and receiver == "A") or
                             (replicate == 2 and receiver == "C"))
                conditions = ("source_off", "source_on") if off_first else ("source_on", "source_off")
                for condition in conditions:
                    sequence += 1
                    schedule.append({
                        "sequence_index": sequence,
                        "replicate": replicate,
                        "receiver": receiver,
                        "tx_offset_label_units": tx_offset,
                        "condition": condition,
                        "source_pll_offset_units_requested": (
                            tx_offset if condition == "source_on" else 0),
                        "receiver_pll_offset_units_requested": EXPECTED_RX_OFFSET,
                    })
    return schedule


def run_scan(board_a_port: str, board_c_port: str, source_port: str,
             preregistration_path: Path, output_dir: Path, *,
             identify_fn: Callable[..., dict[str, Any]] | None = None,
             capture_fn: Callable[..., dict[str, Any]] | None = None,
             source_status_fn: Callable[[str, str, str], dict[str, Any]] | None = None,
             ) -> dict[str, Any]:
    ports = [board_a_port.strip(), board_c_port.strip(), source_port.strip()]
    if any(not port for port in ports) or len({port.casefold() for port in ports}) != 3:
        raise ValueError("explicit, distinct Board A, Board C and Board B ports are required")
    preregistration_path = Path(preregistration_path).resolve()
    preregistration = json.loads(preregistration_path.read_text(encoding="utf-8"))
    if (preregistration.get("result") != "FROZEN; NOT EXECUTED" or
            preregistration.get("schema") !=
            "sdr8266-matched-rawburst-receiver-source-attribution-preregistration/1"):
        raise ValueError("a frozen, unexecuted matched-receiver preregistration is required")
    verify_registered_inputs(preregistration)
    method = preregistration.get("method") or {}
    if (method.get("receiver_pll_offset_units_requested") != EXPECTED_RX_OFFSET or
            method.get("sample_count_per_capture") != EXPECTED_SAMPLES or
            method.get("sample_rate_hz_replay_assumption") != SAMPLE_RATE_ASSUMPTION_HZ or
            method.get("repetitions_per_tx_offset") != 2 or
            method.get("source_offsets_units") != list(EXPECTED_TX_OFFSETS)):
        raise ValueError("preregistration method does not match this runner's fixed profile")
    schedule = build_schedule(method.get("replicate_offset_order_units", []))
    if preregistration.get("schedule") != schedule:
        raise ValueError("the explicit capture order differs from the frozen method")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"refusing to overwrite non-empty run directory: {output_dir}")

    identify_fn = identify_fn or identify_rawburst_port
    capture_fn = capture_fn or capture_port
    source_status_fn = source_status_fn or operate_tx_fixture
    receivers = {"A": ("Board A", board_a_port), "C": ("Board C", board_c_port)}
    run_order: dict[str, Any] = {
        "schema": "sdr8266-matched-rawburst-receiver-run-order/1",
        "result": "IN PROGRESS",
        "preregistration": _portable(preregistration_path),
        "preregistration_sha256": _sha256(preregistration_path),
        "receiver_profile": {
            "firmware": "sdr8266-rawburst", "version": EXPECTED_VERSION,
            "cpu_mhz": EXPECTED_CPU_MHZ, "serial_baud": EXPECTED_BAUD,
            "serial_format": "8N1", "channel": 1,
            "receiver_pll_offset_units_requested": EXPECTED_RX_OFFSET,
            "sample_count": EXPECTED_SAMPLES,
            "sample_rate_hz_user_assumption": SAMPLE_RATE_ASSUMPTION_HZ,
            "sample_rate_is_physical_measurement": False,
        },
        "source": {"alias": "Board B", "port": source_port,
                   "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18"},
        "scheduled_captures": schedule,
        "captures": [],
    }
    _write_json(output_dir / "run-order.json", run_order)
    summary: dict[str, Any] = {
        "schema": "sdr8266-matched-rawburst-receiver-run/1",
        "mission": "SDR8266-RX-001 / SDR8266-TX-001",
        "result": "IN PROGRESS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "capture_count_planned": len(schedule),
        "capture_count_completed": 0,
        "rf_events_planned": sum(row["condition"] == "source_on" for row in schedule),
        "rf_events_completed": 0,
        "hardware_accessed": True,
        "scope": "Matched finite sample-domain experiment; no calibrated RF claim.",
    }
    _write_json(output_dir / "run-summary.json", summary)

    try:
        identity: dict[str, Any] = {"created_utc": datetime.now(timezone.utc).isoformat(),
                                    "receivers": {}, "source": None}
        for key, (alias, port) in receivers.items():
            info = identify_fn(port, baud=EXPECTED_BAUD)
            identity["receivers"][key] = {
                "port": port, **_validate_receiver(info, alias)}
        initial_source = source_status_fn(source_port, "Board B", "status")
        identity["source"] = {"port": source_port, **_validate_source(initial_source)}
        _write_json(output_dir / "identity-preflight.json", identity)
        run_order["identity_preflight"] = _portable(output_dir / "identity-preflight.json")
        run_order["identity_preflight_sha256"] = _sha256(output_dir / "identity-preflight.json")
        _write_json(output_dir / "run-order.json", run_order)

        for planned in schedule:
            alias, receiver_port = receivers[planned["receiver"]]
            sequence = planned["sequence_index"]
            stem = (f"cap-{sequence:02d}-r{planned['replicate']}-board-{planned['receiver']}-"
                    f"tx-{planned['tx_offset_label_units']:+03d}-{planned['condition']}")
            payload_path = output_dir / f"{stem}.cap20"
            entry: dict[str, Any] = {**planned, "receiver_alias": alias,
                                     "payload_file": _portable(payload_path),
                                     "result": "IN PROGRESS"}
            try:
                pre_status = source_status_fn(source_port, "Board B", "status")
                _validate_source(pre_status)
                pre_path = output_dir / f"{stem}-source-pre.json"
                _write_json(pre_path, pre_status)
                if planned["condition"] == "source_on":
                    receipt = capture_fn(
                        receiver_port, payload_path, channel=1,
                        sample_count=EXPECTED_SAMPLES,
                        sample_rate_hz=SAMPLE_RATE_ASSUMPTION_HZ,
                        source_label=("Board B TX 0.1.18 fixed 30 ms channel-1 capture-window pulse; "
                                      "matched source-on condition"),
                        baud=EXPECTED_BAUD, timeout_s=10.0,
                        source_port=source_port,
                        source_pll_offset_units=planned["source_pll_offset_units_requested"],
                        receiver_pll_offset_units=EXPECTED_RX_OFFSET)
                else:
                    receipt = capture_fn(
                        receiver_port, payload_path, channel=1,
                        sample_count=EXPECTED_SAMPLES,
                        sample_rate_hz=SAMPLE_RATE_ASSUMPTION_HZ,
                        source_label=("Board B TX 0.1.18 independently verified radio-off; "
                                      "matched source-off control"),
                        baud=EXPECTED_BAUD, timeout_s=10.0,
                        source_port=None, source_pll_offset_units=0,
                        receiver_pll_offset_units=EXPECTED_RX_OFFSET,
                        source_off_control=True)
                if receipt.get("result") != "PASS":
                    raise RuntimeError("capture controller did not return PASS")
                receipt_path = payload_path.with_suffix(payload_path.suffix + ".capture.json")
                if not payload_path.is_file() or not receipt_path.is_file():
                    raise RuntimeError("capture controller returned without payload and receipt")
                capture_sidecar = json.loads(receipt_path.read_text(encoding="utf-8"))
                if planned["condition"] == "source_off":
                    if (capture_sidecar.get("source_off_control") is not True or
                            capture_sidecar.get("source_rf_stimulus_commanded_by_capture_host") is not False):
                        raise RuntimeError("source-off capture receipt lacks the explicit control marker")
                else:
                    if capture_sidecar.get("source_off_control") is not False:
                        raise RuntimeError("source-on capture receipt has source-off metadata")
                post_status = source_status_fn(source_port, "Board B", "status")
                _validate_source(post_status)
                post_path = output_dir / f"{stem}-source-post.json"
                _write_json(post_path, post_status)
                entry.update({
                    "result": "PASS",
                    "capture_receipt_file": _portable(receipt_path),
                    "capture_receipt_sha256": _sha256(receipt_path),
                    "payload_sha256": _sha256(payload_path),
                    "source_status_preflight": _portable(pre_path),
                    "source_status_preflight_sha256": _sha256(pre_path),
                    "source_status_postflight": _portable(post_path),
                    "source_status_postflight_sha256": _sha256(post_path),
                })
                if planned["condition"] == "source_on":
                    summary["rf_events_completed"] += 1
            except Exception as exc:
                entry.update({"result": "FAIL", "failure": {
                    "type": type(exc).__name__, "message": str(exc)}})
                run_order["captures"].append(entry)
                summary["capture_count_completed"] = sum(
                    row.get("result") == "PASS" for row in run_order["captures"])
                _write_json(output_dir / "run-order.json", run_order)
                summary["result"] = "ABORTED_AFTER_FIRST_FAILURE"
                break
            run_order["captures"].append(entry)
            summary["capture_count_completed"] = sum(
                row.get("result") == "PASS" for row in run_order["captures"])
            _write_json(output_dir / "run-order.json", run_order)
            _write_json(output_dir / "run-summary.json", summary)

        postflight: dict[str, Any] = {"created_utc": datetime.now(timezone.utc).isoformat(),
                                      "receivers": {}, "source": None,
                                      "recovery_attempted": False}
        for key, (alias, port) in receivers.items():
            try:
                info = identify_fn(port, baud=EXPECTED_BAUD)
                device_off = (info.get("chip") == "ESP8266EX" and
                              info.get("radio") == "off" and
                              info.get("rx_pll_offset_units") == 0)
                try:
                    verified = _validate_receiver(info, alias)
                    postflight["receivers"][key] = {
                        "port": port, **verified, "safe_off_verified": device_off,
                        "matched_profile": True}
                except Exception as profile_exc:
                    postflight["receivers"][key] = {
                        "port": port, "alias": alias, "radio": info.get("radio"),
                        "chip": info.get("chip"), "rx_pll_offset_units": info.get("rx_pll_offset_units"),
                        "safe_off_verified": device_off, "matched_profile": False,
                        "profile_failure": {"type": type(profile_exc).__name__,
                                            "message": str(profile_exc)},
                    }
            except Exception as exc:
                postflight["receivers"][key] = {"port": port, "result": "FAIL",
                                                "safe_off_verified": False,
                                                "failure": {"type": type(exc).__name__,
                                                            "message": str(exc)}}
        try:
            source_end = source_status_fn(source_port, "Board B", "status")
            postflight["source"] = {"port": source_port, **_validate_source(source_end)}
        except Exception as exc:
            postflight["source"] = {"port": source_port, "result": "FAIL",
                                     "failure": {"type": type(exc).__name__,
                                                 "message": str(exc)}}
            try:
                recovery = source_status_fn(source_port, "Board B", "estop")
                postflight["recovery_attempted"] = True
                postflight["source_estop"] = recovery
                source_end = source_status_fn(source_port, "Board B", "status")
                postflight["source"] = {"port": source_port, **_validate_source(source_end)}
            except Exception as recovery_exc:
                postflight["source_recovery_failure"] = {
                    "type": type(recovery_exc).__name__, "message": str(recovery_exc)}
        _write_json(output_dir / "postflight.json", postflight)
        final_safe_off = (
            set(postflight["receivers"]) == {"A", "C"} and
            all(device.get("safe_off_verified") is True
                for device in postflight["receivers"].values()) and
            isinstance(postflight.get("source"), dict) and
            postflight["source"].get("radio_off_verified") is True and
            postflight["source"].get("shutdown_checks_passed") is True)
        complete = (summary["capture_count_completed"] == len(schedule) and
                    len(run_order["captures"]) == len(schedule) and
                    all(row.get("result") == "PASS" for row in run_order["captures"]))
        summary.update({
            "result": ("CAPTURES_COMPLETE_PENDING_ANALYSIS" if complete and final_safe_off else
                       "INCOMPLETE_SAFE_OFF" if final_safe_off else "FINAL_SAFE_OFF_UNVERIFIED"),
            "final_safe_off_verified": final_safe_off,
            "postflight": _portable(output_dir / "postflight.json"),
            "ended_utc": datetime.now(timezone.utc).isoformat(),
        })
        run_order["result"] = summary["result"]
        run_order["postflight"] = summary["postflight"]
        run_order["postflight_sha256"] = _sha256(output_dir / "postflight.json")
        _write_json(output_dir / "run-order.json", run_order)
        summary["run_order"] = _portable(output_dir / "run-order.json")
        _write_json(output_dir / "run-summary.json", summary)
        return summary
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        postflight: dict[str, Any] = {"created_utc": datetime.now(timezone.utc).isoformat(),
                                      "receivers": {}, "source": None,
                                      "recovery_attempted": False}
        for key, (alias, port) in {"A": ("Board A", board_a_port),
                                   "C": ("Board C", board_c_port)}.items():
            try:
                info = identify_fn(port, baud=EXPECTED_BAUD)
                postflight["receivers"][key] = {
                    "port": port, "alias": alias,
                    "chip": info.get("chip"), "radio": info.get("radio"),
                    "rx_pll_offset_units": info.get("rx_pll_offset_units"),
                    "safe_off_verified": (info.get("chip") == "ESP8266EX" and
                                           info.get("radio") == "off" and
                                           info.get("rx_pll_offset_units") == 0),
                }
            except Exception as status_exc:
                postflight["receivers"][key] = {
                    "port": port, "alias": alias, "safe_off_verified": False,
                    "failure": {"type": type(status_exc).__name__,
                                "message": str(status_exc)},
                }
        try:
            source_end = source_status_fn(source_port, "Board B", "status")
            postflight["source"] = {"port": source_port, **_validate_source(source_end)}
        except Exception as status_exc:
            try:
                postflight["recovery_attempted"] = True
                postflight["source_estop"] = source_status_fn(source_port, "Board B", "estop")
                source_end = source_status_fn(source_port, "Board B", "status")
                postflight["source"] = {"port": source_port, **_validate_source(source_end)}
            except Exception as recovery_exc:
                postflight["source"] = {"port": source_port,
                                         "radio_off_verified": False,
                                         "shutdown_checks_passed": False,
                                         "failure": {"type": type(recovery_exc).__name__,
                                                     "message": str(recovery_exc)},
                                         "initial_status_failure": {
                                             "type": type(status_exc).__name__,
                                             "message": str(status_exc)}}
        postflight_path = output_dir / "postflight.json"
        _write_json(postflight_path, postflight)
        final_safe_off = (
            set(postflight["receivers"]) == {"A", "C"} and
            all(device.get("safe_off_verified") is True
                for device in postflight["receivers"].values()) and
            isinstance(postflight.get("source"), dict) and
            postflight["source"].get("radio_off_verified") is True and
            postflight["source"].get("shutdown_checks_passed") is True)
        summary.update({"result": "PREFLIGHT_FAILED_SAFE_OFF" if final_safe_off else
                        "FINAL_SAFE_OFF_UNVERIFIED",
                        "final_safe_off_verified": final_safe_off,
                        "postflight": _portable(postflight_path),
                        "ended_utc": datetime.now(timezone.utc).isoformat(),
                        "failure": failure})
        run_order["result"] = summary["result"]
        run_order["postflight"] = summary["postflight"]
        run_order["postflight_sha256"] = _sha256(postflight_path)
        run_order["failure"] = summary["failure"]
        _write_json(output_dir / "run-order.json", run_order)
        _write_json(output_dir / "run-summary.json", summary)
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-a-port", required=True, help="current CH340 port for Board A receiver")
    parser.add_argument("--board-c-port", required=True, help="current CH340 port for Board C receiver")
    parser.add_argument("--source-port", required=True, help="current CH340 port for Board B TX source")
    parser.add_argument("--preregistration", type=Path, required=True,
                        help="frozen matched receiver experiment plan")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new empty evidence directory")
    args = parser.parse_args()
    try:
        summary = run_scan(args.board_a_port, args.board_c_port, args.source_port,
                           args.preregistration, args.output_dir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary.get("result") == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
