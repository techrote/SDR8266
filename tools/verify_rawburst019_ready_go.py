#!/usr/bin/env python3
"""Independently verify a restored RAW32 0.1.9 READY/GO experiment.

This module does not import the primary 0.1.9 analyzer or replay parser. It
recomputes the registered signed-lower20 metric directly from raw bytes and
checks the chain from frozen plan through acquisition, analysis, and restore.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PLAN_SCHEMA = "sdr8266-rawburst019-ready-go-preregistration/1"
INSTALL_SCHEMA = "sdr8266-rawburst019-ready-go-installation/1"
RUN_SCHEMA = "sdr8266-rawburst019-ready-go-run-order/1"
ANALYSIS_SCHEMA = "sdr8266-rawburst019-ready-go-analysis/1"
RESTORE_SCHEMA = "sdr8266-rawburst019-ready-go-restoration/1"
VERIFY_SCHEMA = "sdr8266-rawburst019-ready-go-independent-verification/1"


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _canonical_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n")
                          .encode("utf-8")).hexdigest().upper()


def _inside_repo(path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc
    return resolved


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _close(actual: Any, expected: float, label: str) -> None:
    _need(isinstance(actual, (int, float)) and not isinstance(actual, bool) and
          math.isclose(float(actual), expected, rel_tol=2e-12, abs_tol=2e-15),
          f"{label} differs from independent recomputation")


def independent_sample_metric(payload: bytes) -> dict[str, float | int]:
    """Decode signed 10-bit lanes with integer sums, independently of analyzer."""
    _need(len(payload) == 2048 * 4, "capture must contain exactly 2048 RAW32 words")
    count = len(payload) // 4
    sum_a = sum_b = sum_a2 = sum_b2 = 0
    for (word,) in struct.iter_unpack("<I", payload):
        a = word & 0x3FF
        b = (word >> 10) & 0x3FF
        if a & 0x200:
            a -= 0x400
        if b & 0x200:
            b -= 0x400
        sum_a += a
        sum_b += b
        sum_a2 += a * a
        sum_b2 += b * b
    # Var(x) = E[x^2] - E[x]^2; all inputs are exact integers.
    centered_power = ((sum_a2 - sum_a * sum_a / count) +
                      (sum_b2 - sum_b * sum_b / count)) / count
    uncentered_power = (sum_a2 + sum_b2) / count
    return {
        "sample_count": count,
        "component_a_mean_code": sum_a / count,
        "component_b_mean_code": sum_b / count,
        "mean_removed_lower20_code_norm_rms_normalized": math.sqrt(max(0.0, centered_power)) / 512.0,
        "lower20_code_norm_rms_normalized": math.sqrt(uncentered_power) / 512.0,
    }


def _independent_prefill_crc32(prefill: str, sequence: int) -> str:
    _need(prefill in {"5AA", "A55"} and sequence > 0,
          "invalid prefill token or capture sequence for CRC recomputation")
    marker = (int(prefill, 16) << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))
    crc = 0
    for index in range(2048):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return f"{crc & 0xFFFFFFFF:08X}"


def _receiver_status(status: dict[str, Any], *, alias: str, identity: str,
                     version: str, baud: int, cpu_mhz: int) -> bool:
    info = status.get("firmware", {})
    return (status.get("result") == "PASS" and
            status.get("device_alias") == f"Board {alias}" and
            status.get("usb_identity_sha256") == identity and
            status.get("host_baud") == baud and
            status.get("radio_off_verified") is True and
            info.get("firmware") == "sdr8266-rawburst" and
            info.get("version") == version and info.get("chip") == "ESP8266EX" and
            info.get("flash_bytes") == 4_194_304 and info.get("cpu_mhz") == cpu_mhz and
            info.get("serial_baud") == baud and info.get("radio") == "off" and
            info.get("channel") == 0 and info.get("rx_pll_offset_units") == 0 and
            info.get("map_safe") is True)


def _source_status(status: dict[str, Any], identity: str) -> bool:
    info = status.get("firmware", {})
    return (status.get("result") == "PASS" and
            status.get("usb_identity_sha256") == identity and
            status.get("radio_off_verified") is True and
            status.get("shutdown_checks_passed") is True and
            info.get("firmware") == "sdr8266-tx-fixed-2412" and
            info.get("version") == "0.1.18" and info.get("chip") == "ESP8266EX" and
            info.get("flash_bytes") == 4_194_304 and info.get("cpu_mhz") == 80 and
            info.get("radio") == "off" and info.get("channel") == 0 and
            info.get("center_mhz") == 0 and info.get("tone_gate_off_readback") is True and
            info.get("tx_clock_readback") is False and info.get("wifi_off_readback") is True)


def _validate_frozen_schedule(schedule: Any) -> None:
    _need(isinstance(schedule, list) and len(schedule) == 16,
          "frozen schedule must contain exactly 16 captures")
    _need(all(isinstance(row, dict) for row in schedule),
          "frozen schedule rows must be objects")
    _need([row.get("sequence") for row in schedule] == list(range(1, 17)),
          "frozen schedule sequence must be exactly 1..16")
    by_pair: dict[str, list[dict[str, Any]]] = {}
    for row in schedule:
        _need(isinstance(row, dict) and row.get("receiver_alias") in {"A", "C"} and
              row.get("block") in {1, 2, 3, 4} and row.get("prefill") == "0x5AA" and
              row.get("source_mode") in {"bounded-active", "source-off"} and
              row.get("pair_order") in {"on-first", "off-first"} and
              isinstance(row.get("pair_id"), str),
              "frozen schedule contains an invalid receiver/pair/profile row")
        by_pair.setdefault(row["pair_id"], []).append(row)
    _need(len(by_pair) == 8, "frozen schedule must contain eight matched pairs")
    for pair_id, members in by_pair.items():
        _need(len(members) == 2 and members[1]["sequence"] == members[0]["sequence"] + 1 and
              {item["source_mode"] for item in members} == {"bounded-active", "source-off"} and
              len({(item["receiver_alias"], item["block"], item["prefill"])
                   for item in members}) == 1,
              f"frozen pair {pair_id} is not adjacent and matched")
        order = members[0]["pair_order"]
        expected = (("bounded-active", "source-off") if order == "on-first" else
                    ("source-off", "bounded-active"))
        _need(members[1]["pair_order"] == order and
              tuple(item["source_mode"] for item in members) == expected,
              f"frozen pair {pair_id} order does not match its counterbalance")
    for alias in ("A", "C"):
        selected = [row for row in schedule if row["receiver_alias"] == alias]
        _need(len(selected) == 8 and
              sum(row["source_mode"] == "bounded-active" for row in selected) == 4 and
              len({row["pair_id"] for row in selected if row["pair_order"] == "on-first"}) == 2,
              f"receiver {alias} must have four matched pairs with balanced order")


def _same_float(actual: Any, expected: float, label: str) -> None:
    _close(actual, expected, label)


def _verify_probe(probes: Any, *, identities: dict[str, str], first_receipt: dict[str, Any]) -> None:
    _need(isinstance(probes, list) and len(probes) == 2,
          "both preregistered source-free rejection probes are required")
    rejection = probes[0]
    _need(rejection.get("type") == "wrong-nonce-and-expired-ready-rejection" and
          rejection.get("result") == "PASS" and rejection.get("valid_go_sent") is False and
          rejection.get("probe", {}).get("valid_go_sent") is False and
          rejection.get("probe", {}).get("source_port_opened") is False and
          rejection.get("probe", {}).get("radio_off_verified") is True and
          rejection.get("probe", {}).get("usb_identity_sha256") == identities["A"],
          "wrong-nonce/expired-token safety probe is incomplete")
    for key in ("wrong_nonce_rejection", "expired_ready_rejection"):
        item = rejection["probe"].get(key, {})
        _need(item.get("result") == "PASS" and item.get("radio_off_verified") is True and
              str(item.get("response", "")).startswith("ERR RAW32 GO token-or-lease radio_off=1") and
              str(item.get("off_ack", "")).startswith("OFF "),
              f"{key} did not preserve the expected radio-off rejection")
    wrong = rejection["probe"]["wrong_nonce_rejection"]
    expired = rejection["probe"]["expired_ready_rejection"]
    _need(wrong.get("sequence_sent") == wrong.get("sequence") and
          wrong.get("nonce_sent") != wrong.get("nonce_prepared") and
          re.fullmatch(r"[0-9A-F]{8}", str(wrong.get("nonce_sent", ""))) is not None and
          re.fullmatch(r"[0-9A-F]{8}", str(wrong.get("nonce_prepared", ""))) is not None,
          "wrong-nonce probe does not prove a different nonce was sent for the prepared sequence")
    _need(expired.get("sequence_sent") == expired.get("sequence") and
          expired.get("nonce_sent") == expired.get("nonce") and
          expired.get("lease_ms") == 1500 and
          isinstance(expired.get("wait_ms_after_ready"), int) and
          expired["wait_ms_after_ready"] > expired["lease_ms"] and
          re.fullmatch(r"[0-9A-F]{8}", str(expired.get("nonce", ""))) is not None,
          "expired-token probe does not prove a correct token was sent after its lease")
    _need(_receiver_status(rejection.get("receiver_status_before", {}), alias="A",
                           identity=identities["A"], version="0.1.9", baud=115200,
                           cpu_mhz=80) and
          _receiver_status(rejection.get("receiver_status_after", {}), alias="A",
                           identity=identities["A"], version="0.1.9", baud=115200,
                           cpu_mhz=80) and
          _source_status(rejection.get("source_status_before", {}), identities["B"]) and
          _source_status(rejection.get("source_status_after", {}), identities["B"]),
          "pre-schedule rejection probe lacks verified receiver/source safe-off statuses")

    duplicate = probes[1]
    replay = duplicate.get("probe", {})
    prepare_go = first_receipt.get("raw32_prepare_go", {})
    _need(duplicate.get("type") == "consumed-token-duplicate-go-rejection" and
          duplicate.get("result") == "PASS" and duplicate.get("valid_go_sent") is False and
          replay.get("result") == "PASS" and replay.get("valid_go_sent") is False and
          replay.get("radio_off_verified") is True and
          replay.get("sequence") == prepare_go.get("trailer_sequence") and
          replay.get("nonce") == prepare_go.get("trailer_nonce") and
          str(replay.get("response", "")).startswith("ERR RAW32 GO token-or-lease radio_off=1"),
          "consumed-token duplicate GO rejection does not match capture 1")
    _need(_receiver_status(duplicate.get("receiver_status_after", {}), alias="A",
                           identity=identities["A"], version="0.1.9", baud=115200,
                           cpu_mhz=80) and
          _source_status(duplicate.get("source_status_before", {}), identities["B"]) and
          _source_status(duplicate.get("source_status_after", {}), identities["B"]),
          "duplicate-GO probe lacks verified receiver/source safe-off statuses")


def verify(preregistration_path: Path, installation_path: Path,
           run_order_path: Path, analysis_path: Path, restoration_path: Path,
           output_path: Path) -> dict[str, Any]:
    paths = {
        "preregistration": _inside_repo(preregistration_path, "preregistration"),
        "installation": _inside_repo(installation_path, "installation checkpoint"),
        "run_order": _inside_repo(run_order_path, "run order"),
        "analysis": _inside_repo(analysis_path, "analysis"),
        "restoration": _inside_repo(restoration_path, "restoration checkpoint"),
        "output": _inside_repo(output_path, "verification output"),
    }
    output = paths["output"]
    _need(not output.exists(), f"refusing to overwrite verification receipt: {output}")
    plan_path, install_path = paths["preregistration"], paths["installation"]
    run_path, analysis_path, restore_path = (paths["run_order"], paths["analysis"],
                                              paths["restoration"])
    plan, install, run_order = _json(plan_path), _json(install_path), _json(run_path)
    analysis, restoration = _json(analysis_path), _json(restore_path)
    _need(plan.get("schema") == PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
          "frozen preregistration schema/result mismatch")

    identities = {alias: plan["receivers"][alias]["usb_identity_sha256"]
                  for alias in ("A", "C")}
    identities["B"] = plan["source_profile"]["usb_identity_sha256"]
    ports = plan["device_scope"]["selected_ports"]
    _need(set(identities) == set("ABC") and set(ports) == set("ABC") and
          len(set(identities.values())) == 3 and len(set(ports.values())) == 3 and
          plan["device_scope"].get("pico_or_esp8285_operation") is False and
          plan["device_scope"].get("esp32_s3_operation") is False,
          "preregistration device scope is not three distinct ESP8266 bridges")
    _validate_frozen_schedule(plan.get("schedule"))

    implementation_hashes = plan.get("implementation_file_sha256", {})
    _need(set(implementation_hashes), "preregistration omits frozen implementation hashes")
    for relative, expected in implementation_hashes.items():
        path = _inside_repo(ROOT / relative, "implementation source")
        _need(path.is_file() and _canonical_hash(path) == expected,
              f"implementation source changed after preregistration: {relative}")
    for alias in ("rawburst019_target", "restore_A", "restore_C"):
        artifact = plan["artifacts"][alias]
        image = _inside_repo(ROOT / artifact["image_file"], f"{alias} image")
        receipt = _inside_repo(ROOT / artifact["receipt_file"], f"{alias} build receipt")
        _need(_hash(image) == artifact["image_sha256"] and
              image.stat().st_size == artifact["image_bytes"] and
              _hash(receipt) == artifact["receipt_sha256"],
              f"preregistered image/build receipt changed: {alias}")
        build_receipt = _json(receipt)
        _need(build_receipt.get("result") == "PASS" and
              build_receipt.get("sha256") == artifact["image_sha256"] and
              build_receipt.get("bytes") == artifact["image_bytes"],
              f"build receipt does not qualify the exact {alias} image")
    map_ref = plan.get("raw32_map_receipt", {})
    map_path = _inside_repo(ROOT / map_ref.get("file", ""), "linked memory map receipt")
    map_receipt = _json(map_path)
    target_receipt = _json(ROOT / plan["artifacts"]["rawburst019_target"]["receipt_file"])
    _need(_hash(map_path) == map_ref.get("sha256") and
          map_receipt.get("result") == "PASS" and
          map_receipt.get("elf_sha256") == target_receipt.get("elf_sha256") and
          target_receipt.get("linked_map_receipt_sha256") == _hash(map_path) and
          plan.get("target_image_sha256") == plan["artifacts"]["rawburst019_target"]["image_sha256"],
          "linked map receipt does not qualify the exact frozen target image")

    _need(install.get("schema") == INSTALL_SCHEMA and install.get("result") == "PASS" and
          install.get("preregistration_sha256") == _hash(plan_path) and
          install.get("ports") == ports and install.get("usb_identity_sha256_by_alias") == identities and
          install.get("target_image_sha256") == plan["target_image_sha256"] and
          install.get("all_devices_radio_off_verified") is True and
          install.get("installed_profiles_verified") is True,
          "installation checkpoint does not bind the exact plan/device/image/safe-off state")
    install_steps = install.get("steps", [])
    _need([step.get("board_alias") for step in install_steps] == ["A", "C"],
          "both receivers must have completed installation in order")
    for alias, step in zip(("A", "C"), install_steps):
        flash = step.get("flash", {})
        _need(step.get("result") == "PASS" and
              step.get("usb_identity_sha256") == identities[alias] and
              flash.get("image_sha256") == plan["target_image_sha256"] and
              flash.get("readback_sha256") == plan["target_image_sha256"] and
              _receiver_status(step.get("post_install_status", {}), alias=alias,
                               identity=identities[alias], version="0.1.9", baud=115200,
                               cpu_mhz=80),
              f"Board {alias} installation/readback/status gate failed")

    _need(run_order.get("schema") == RUN_SCHEMA and run_order.get("result") == "PASS" and
          run_order.get("scientific_disposition") == "NOT-ANALYZED" and
          run_order.get("preregistration_sha256") == _hash(plan_path) and
          run_order.get("installation_checkpoint_sha256") == _hash(install_path) and
          run_order.get("ports") == ports and
          run_order.get("usb_identity_sha256_by_alias") == identities and
          run_order.get("expected_schedule") == plan["schedule"] and
          run_order.get("completed_sequence_count") == 16 and
          run_order.get("all_devices_radio_off_verified") is True,
          "run order is incomplete or does not bind the plan/install/device/safe-off state")
    final_run = run_order.get("final_status", {})
    for alias in ("A", "C"):
        _need(_receiver_status(final_run.get(alias, {}), alias=alias,
                               identity=identities[alias], version="0.1.9", baud=115200,
                               cpu_mhz=80), f"run final Board {alias} is not verified radio-off")
    _need(_source_status(final_run.get("B", {}), identities["B"]),
          "run final Board B source is not verified radio-off")

    captures = run_order.get("captures", [])
    schedule = plan.get("schedule", [])
    _need(len(captures) == 16 and len(schedule) == 16,
          "run and preregistration must contain exactly 16 scheduled captures")
    audited: list[dict[str, Any]] = []
    rows_for_pairs: dict[str, list[dict[str, Any]]] = {}
    for expected, row in zip(schedule, captures):
        _need(all(row.get(key) == value for key, value in expected.items()) and
              row.get("result") == "PASS", f"capture row {expected.get('sequence')} differs from schedule")
        alias, mode = expected["receiver_alias"], expected["source_mode"]
        _need(row.get("receiver_usb_identity_sha256") == identities[alias] and
              row.get("source_usb_identity_sha256") == identities["B"] and
              _receiver_status(row.get("receiver_status_before", {}), alias=alias,
                               identity=identities[alias], version="0.1.9", baud=115200,
                               cpu_mhz=80) and
              _receiver_status(row.get("receiver_status_after", {}), alias=alias,
                               identity=identities[alias], version="0.1.9", baud=115200,
                               cpu_mhz=80) and
              _source_status(row.get("source_status_before", {}), identities["B"]) and
              _source_status(row.get("source_status_after", {}), identities["B"]),
              f"capture {expected['sequence']} device identity/status gate failed")
        payload_path = _inside_repo(run_path.parent / row["payload_file"], "capture payload")
        sidecar_path = _inside_repo(run_path.parent / row["capture_receipt_file"], "capture sidecar")
        payload = payload_path.read_bytes()
        _need(_hash(payload_path) == row.get("payload_sha256") and
              _hash(sidecar_path) == row.get("capture_receipt_sha256") and
              _hash(payload_path) == row.get("payload_sha256"),
              f"capture {expected['sequence']} payload/sidecar hash mismatch")
        receipt = _json(sidecar_path)
        protocol = receipt.get("raw32_prepare_go", {})
        ready = protocol.get("ready", {})
        ready_wire = protocol.get("ready_wire_fields", {})
        end_wire = protocol.get("end_wire_fields", {})
        actual_crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        capture_sequence = receipt.get("capture_sequence")
        prefill_crc = _independent_prefill_crc32("5AA", capture_sequence)
        _need(receipt.get("result") == "PASS" and
              receipt.get("payload_sha256") == _hash(payload_path) and
              receipt.get("payload_bytes") == 8192 and
              receipt.get("payload_crc32_actual") == actual_crc and
              receipt.get("payload_crc32_expected") == actual_crc and
              receipt.get("capture_port_usb_identity_sha256") == identities[alias] and
              receipt.get("source_port_usb_identity_sha256") == identities["B"] and
              receipt.get("device", {}).get("version") == "0.1.9" and
              receipt.get("sample_count") == 2048 and receipt.get("received_sample_count") == 2048 and
              receipt.get("channel") == 1 and receipt.get("source_pll_offset_units_requested") == 0 and
              receipt.get("receiver_pll_offset_units_requested") == 0 and
              row.get("capture_sequence") == receipt.get("capture_sequence") and
              protocol.get("go_attempted") is True and protocol.get("go_write_complete") is True and
              ready.get("result") == "READY" and
              ready.get("sample_count") == 2048 and ready.get("sequence") == receipt.get("capture_sequence") and
              ready.get("nonce") == protocol.get("trailer_nonce") and
              ready.get("sequence") == protocol.get("trailer_sequence") and
              ready_wire.get("seq") == str(capture_sequence) and
              ready_wire.get("nonce") == ready.get("nonce") and
              ready_wire.get("count") == "2048" and ready_wire.get("prefill") == "5AA" and
              ready_wire.get("crc32") == prefill_crc and ready_wire.get("lease_ms") == "1500" and
              ready_wire.get("prefill_words") == "2048" and
              ready_wire.get("prefill_mismatches") == "0" and
              ready.get("prefill") == "5AA" and ready.get("prefill_readback_words") == 2048 and
              ready.get("prefill_readback_mismatches") == 0 and
              ready.get("prefill_crc32") == prefill_crc and
              ready.get("prefill_crc32_host_expected") == prefill_crc and
              ready.get("lease_ms") == 1500 and
              end_wire.get("seq") == str(capture_sequence) and
              end_wire.get("nonce") == ready.get("nonce") and
              end_wire.get("changed") == "2048" and end_wire.get("outside") == "0" and
              end_wire.get("guard") == "0" and end_wire.get("radio_off") == "1" and
              end_wire.get("prefill") == "5AA" and
              end_wire.get("prefill_words") == "2048" and
              end_wire.get("prefill_mismatches") == "0" and
              end_wire.get("prefill_crc32") == prefill_crc and
              receipt.get("sample_rate_is_physical_measurement") is False and
              receipt.get("radio_state_after_capture") == "off" and
              receipt.get("capture_end_checks") == {"changed": 2048, "outside": 0,
                                                     "guard": 0, "radio_off": 1} and
              all(receipt.get("capture_integrity_gates", {}).get(key) is True for key in (
                  "firmware_success_path", "crc32_match", "exact_sample_count",
                  "outside_buffer_zero", "guard_zero",
                  "target_unwritten_and_overrun_error_gates_passed", "radio_off")),
              f"capture {expected['sequence']} receipt integrity/profile gate failed")
        _need(receipt.get("source_off_control") is (mode == "source-off"),
              f"capture {expected['sequence']} source condition is mislabeled")
        if mode == "source-off":
            source_off = receipt.get("source_off_status", {})
            _need(receipt.get("source_rf_stimulus_commanded_by_capture_host") is False and
                  receipt.get("source_state_gate", {}).get("result") == "PASS" and
                  source_off.get("radio_off_verified") is True and
                  all(source_off.get(key, {}).get("radio") == "off" for key in (
                      "before_receiver_init", "after_receiver_prepare")) and
                  source_off.get("after_capture", {}).get("result") == "PASS" and
                  source_off.get("after_capture", {}).get("radio_off_verified") is True,
                  f"capture {expected['sequence']} source-off control gate failed")
        else:
            control = receipt.get("source_control", {})
            start, gate = control.get("start", {}), control.get("capture_gate_check", {})
            admission, finish = control.get("capture_gate_go_admission", {}), control.get("finish", {})
            _need(receipt.get("source_rf_stimulus_commanded_by_capture_host") is True and
                  "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32" in
                  start.get("arm_ack", "") and
                  "pulse_ms=30" in start.get("start_ack", "") and
                  "channel=1" in start.get("start_ack", "") and
                  "center_mhz=2412" in start.get("start_ack", "") and
                  "apwr_code=32" in start.get("start_ack", "") and
                  gate.get("tx_active_readback") is True and
                  gate.get("tone_gate_register_readback") is True and
                  gate.get("pulse_duration_ms") == 30 and
                  gate.get("ask_code_readback") in {None, 63} and
                  admission.get("result") == "PASS" and
                  isinstance(admission.get("estimated_remaining_after_go_line_us"), int) and
                  admission["estimated_remaining_after_go_line_us"] >= 10_000 and
                  finish.get("shutdown_checks_passed") is True and
                  "reason=rawburst-window-complete" in finish.get("stop_ack", "") and
                  finish.get("final_firmware", {}).get("radio") == "off",
                  f"capture {expected['sequence']} bounded source start/gate/stop evidence failed")

        metric = independent_sample_metric(payload)
        audited.append({"sequence": expected["sequence"], "pair_id": expected["pair_id"],
                        "receiver_alias": alias, "source_mode": mode, **metric,
                        "payload_sha256": _hash(payload_path),
                        "capture_receipt_sha256": _hash(sidecar_path)})
        rows_for_pairs.setdefault(expected["pair_id"], []).append(audited[-1])

    first_receipt = _json(_inside_repo(
        run_path.parent / captures[0]["capture_receipt_file"], "first capture sidecar"))
    _verify_probe(run_order.get("protocol_safety_probes"), identities=identities,
                  first_receipt=first_receipt)

    pairs: list[dict[str, Any]] = []
    for pair_id in sorted(rows_for_pairs):
        members = rows_for_pairs[pair_id]
        _need(len(members) == 2 and
              {row["source_mode"] for row in members} == {"bounded-active", "source-off"},
              f"pair {pair_id} is incomplete")
        active = next(row for row in members if row["source_mode"] == "bounded-active")
        control = next(row for row in members if row["source_mode"] == "source-off")
        _need(active["receiver_alias"] == control["receiver_alias"],
              f"pair {pair_id} changes receiver")
        active_rms = active["mean_removed_lower20_code_norm_rms_normalized"]
        control_rms = control["mean_removed_lower20_code_norm_rms_normalized"]
        ratio = None if control_rms <= 1e-3 else active_rms / control_rms
        pairs.append({"pair_id": pair_id, "receiver_alias": active["receiver_alias"],
                      "bounded_active_sequence": active["sequence"],
                      "source_off_sequence": control["sequence"],
                      "bounded_active_mean_removed_lower20_code_norm_rms": active_rms,
                      "source_off_mean_removed_lower20_code_norm_rms": control_rms,
                      "mean_removed_lower20_code_norm_rms_difference": active_rms - control_rms,
                      "mean_removed_lower20_code_norm_rms_ratio": ratio})
    _need(len(pairs) == 8, "independent calculation requires exactly eight matched pairs")
    ratios = [row["mean_removed_lower20_code_norm_rms_ratio"] for row in pairs]
    valid = [float(value) for value in ratios if value is not None]
    per_receiver: dict[str, dict[str, Any]] = {}
    for alias in ("A", "C"):
        selected = [row for row in pairs if row["receiver_alias"] == alias]
        vals = [row["mean_removed_lower20_code_norm_rms_ratio"] for row in selected
                if row["mean_removed_lower20_code_norm_rms_ratio"] is not None]
        per_receiver[alias] = {
            "pair_count": len(selected), "valid_ratio_count": len(vals),
            "active_higher_count": sum(value > 1 for value in vals),
            "ratio_at_least_3_count": sum(value >= 3 for value in vals),
            "median_ratio": sorted(vals)[len(vals) // 2] if len(vals) == 4 else None,
        }
        if len(vals) == 4:
            per_receiver[alias]["median_ratio"] = (sorted(vals)[1] + sorted(vals)[2]) / 2
    higher_count = sum(value > 1 for value in valid)
    threshold_count = sum(value >= 3 for value in valid)
    if len(valid) != 8:
        metric_disposition = "INCONCLUSIVE"
    elif (threshold_count >= 7 and
          all(per_receiver[a]["ratio_at_least_3_count"] >= 3 for a in ("A", "C"))):
        metric_disposition = "PASS"
    elif (higher_count <= 4 or
          any(per_receiver[a]["active_higher_count"] <= 1 for a in ("A", "C"))):
        metric_disposition = "FAIL"
    else:
        metric_disposition = "INCONCLUSIVE"

    _need(analysis.get("schema") == ANALYSIS_SCHEMA and analysis.get("result") == "PASS" and
          analysis.get("acquisition_integrity_gate") == "PASS" and
          analysis.get("source_command_gate") == "PASS" and
          analysis.get("scientific_disposition") == metric_disposition and
          analysis.get("metric_screen_disposition") == metric_disposition and
          analysis.get("preregistration_sha256") == _hash(plan_path) and
          analysis.get("run_order_sha256") == _hash(run_path) and
          analysis.get("installation_checkpoint_sha256") == _hash(install_path),
          "primary analysis does not bind this run or agree with independent disposition")
    _need(len(analysis.get("capture_audit", [])) == 16 and
          len(analysis.get("pairs", [])) == 8,
          "primary analysis omitted captures or matched-pair metrics")
    primary_captures = analysis.get("capture_audit", [])
    for primary, recomputed in zip(primary_captures, audited):
        _need(primary.get("sequence") == recomputed["sequence"] and
              primary.get("payload_sha256") == recomputed["payload_sha256"] and
              primary.get("capture_receipt_sha256") == recomputed["capture_receipt_sha256"],
              "primary capture audit differs from byte-verified files")
    for primary in analysis["pairs"]:
        independent = next(row for row in pairs if row["pair_id"] == primary.get("pair_id"))
        for field in ("bounded_active_mean_removed_lower20_code_norm_rms",
                      "source_off_mean_removed_lower20_code_norm_rms",
                      "mean_removed_lower20_code_norm_rms_difference"):
            _same_float(primary.get(field), independent[field], f"{primary['pair_id']} {field}")
        if independent["mean_removed_lower20_code_norm_rms_ratio"] is None:
            _need(primary.get("mean_removed_lower20_code_norm_rms_ratio") is None,
                  f"{primary['pair_id']} denominator disposition differs")
        else:
            _same_float(primary.get("mean_removed_lower20_code_norm_rms_ratio"),
                        independent["mean_removed_lower20_code_norm_rms_ratio"],
                        f"{primary['pair_id']} ratio")

    _need(restoration.get("schema") == RESTORE_SCHEMA and
          restoration.get("result") == "PASS" and
          restoration.get("restoration_mode") == "full-run" and
          restoration.get("preregistration_sha256") == _hash(plan_path) and
          restoration.get("installation_checkpoint_sha256") == _hash(install_path) and
          restoration.get("run_order_sha256") == _hash(run_path) and
          restoration.get("ports") == ports and
          restoration.get("usb_identity_sha256_by_alias") == identities and
          restoration.get("restored_profiles_verified") is True and
          restoration.get("all_devices_radio_off_verified") is True,
          "restoration checkpoint does not verify the completed experiment and safe-off state")
    restored_steps = restoration.get("steps", [])
    _need([step.get("board_alias") for step in restored_steps] == ["A", "C"],
          "restoration steps must verify A and C in order")
    for alias, step in zip(("A", "C"), restored_steps):
        artifact = plan["artifacts"][f"restore_{alias}"]
        flash = step.get("flash", {})
        profile = plan["receiver_profiles_before_install"][alias]
        _need(step.get("result") == "PASS" and
              step.get("usb_identity_sha256") == identities[alias] and
              step.get("image_sha256") == artifact["image_sha256"] and
              flash.get("image_sha256") == artifact["image_sha256"] and
              flash.get("readback_sha256") == artifact["image_sha256"] and
              _receiver_status(step.get("post_restore_status", {}), alias=alias,
                               identity=identities[alias], version=profile["version"],
                               baud=profile["baud"], cpu_mhz=profile["cpu_mhz"]),
              f"Board {alias} exact-image restoration/profile gate failed")
    final_restored = restoration.get("final_safe_off_status", {})
    for alias in ("A", "C"):
        profile = plan["receiver_profiles_before_install"][alias]
        _need(_receiver_status(final_restored.get(alias, {}), alias=alias,
                               identity=identities[alias], version=profile["version"],
                               baud=profile["baud"], cpu_mhz=profile["cpu_mhz"]),
              f"final restored Board {alias} is not verified radio-off")
    _need(_source_status(final_restored.get("B", {}), identities["B"]),
          "final Board B source is not verified radio-off")

    report = {
        "schema": VERIFY_SCHEMA, "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_sha256": _hash(plan_path),
        "installation_checkpoint_sha256": _hash(install_path),
        "run_order_sha256": _hash(run_path),
        "analysis_sha256": _hash(analysis_path),
        "restoration_checkpoint_sha256": _hash(restore_path),
        "capture_count": len(audited), "pair_count": len(pairs),
        "acquisition_integrity_gate": "PASS", "source_command_gate": "PASS",
        "metric_screen_disposition": metric_disposition,
        "scientific_disposition": metric_disposition,
        "independent_pair_metrics": pairs,
        "independent_sample_metrics": audited,
        "all_devices_radio_off_verified_after_restore": True,
        "interpretation_boundary": (
            "Independent arithmetic and receipt-chain verification of the preregistered dimensionless signed-lower20 code metric. "
            "This does not establish calibrated RF output, a shared sample clock, sample-rate calibration, RF/sample overlap, "
            "or generic complex-I/Q recovery."),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(output)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--restoration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.preregistration, args.installation_checkpoint,
                        args.run_order, args.analysis, args.restoration, args.output)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
