"""Post-hoc, hash-checked lower-word exploration for RAW32 0.1.8 captures."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import struct
import zlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_RUN_SCHEMA = "sdr8266-rawburst018-prefill-run-order/1"
EXPECTED_PLAN_SCHEMA = "sdr8266-rawburst018-prefill-preregistration/1"
EXPECTED_ANALYSIS_SCHEMA = "sdr8266-rawburst018-prefill-analysis/1"
EXPECTED_SAMPLE_COUNT = 2048
MIN_CONTROL_RMS_NORMALIZED = 1e-6
SCHEDULE_FIELDS = ("sequence", "block", "pair_id", "pair_order", "prefill",
                   "receiver_alias", "source_mode")
ANALYZER_CLI_PATH = ROOT / "tools" / "analyze_rawburst018_low20_posthoc.py"


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _hash_file(path: Path) -> str:
    return _hash_bytes(path.read_bytes())


def _read_json(path: Path, label: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _repo_path(path: str | Path, label: str) -> Path:
    candidate = Path(path)
    resolved = candidate.resolve() if candidate.is_absolute() else (ROOT / candidate).resolve()
    if not resolved.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} must stay inside the repository")
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is missing: {resolved}")
    return resolved


def _capture_file(run_dir: Path, name: Any, label: str) -> Path:
    if (not isinstance(name, str) or not name or name in {".", ".."} or
            "/" in name or "\\" in name):
        raise ValueError(f"{label} must be a capture filename without path components")
    path = (run_dir / name).resolve()
    if not path.is_relative_to(run_dir.resolve()) or not path.is_file():
        raise FileNotFoundError(f"{label} is missing from the run directory: {name}")
    return path


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value - 0x400 if value & 0x200 else value


def sample_metrics(payload: bytes) -> dict[str, Any]:
    """Summarize the repository's two signed-10 lower lanes without RF units."""
    if not payload or len(payload) % 4:
        raise ValueError("RAW32 payload must contain complete little-endian words")
    count = len(payload) // 4
    words = struct.unpack(f"<{count}I", payload)
    a_values = [_signed10(word) for word in words]
    b_values = [_signed10(word >> 10) for word in words]
    mean_a = math.fsum(a_values) / count
    mean_b = math.fsum(b_values) / count
    norm_scale = 512.0
    norm_rms = math.sqrt(math.fsum(a * a + b * b
                                   for a, b in zip(a_values, b_values)) / count) / norm_scale
    centered_rms = math.sqrt(math.fsum((a - mean_a) ** 2 + (b - mean_b) ** 2
                                       for a, b in zip(a_values, b_values)) / count) / norm_scale
    upper = Counter(word >> 20 for word in words)
    return {
        "sample_count": count,
        "component_a_mean_code": mean_a,
        "component_b_mean_code": mean_b,
        "lower20_code_norm_rms_normalized": norm_rms,
        "mean_removed_lower20_code_norm_rms_normalized": centered_rms,
        "component_a_unique_code_count": len(set(a_values)),
        "component_b_unique_code_count": len(set(b_values)),
        "upper12_histogram": {f"0x{key:03X}": value for key, value in sorted(upper.items())},
    }


def _median(values: list[float]) -> float:
    if not values:
        raise ValueError("cannot summarize an empty set")
    return float(statistics.median(values))


def _range(values: list[float]) -> dict[str, float]:
    if not values:
        raise ValueError("cannot summarize an empty set")
    return {"minimum": min(values), "median": _median(values), "maximum": max(values)}


def _ratio(active: float, control: float, pair_id: str, metric: str) -> float:
    if not math.isfinite(active) or not math.isfinite(control):
        raise ValueError(f"pair {pair_id} has a non-finite {metric} metric")
    if control <= MIN_CONTROL_RMS_NORMALIZED:
        raise ValueError(
            f"pair {pair_id} {metric} control RMS is at/below the frozen numerical floor "
            f"({MIN_CONTROL_RMS_NORMALIZED:g} normalized code units)"
        )
    return active / control


def analyze(preregistration_path: str | Path, run_order_path: str | Path,
            registered_analysis_path: str | Path) -> dict[str, Any]:
    """Revalidate a completed screen and report paired low-20 metrics post hoc."""
    plan_path = _repo_path(preregistration_path, "preregistration")
    order_path = _repo_path(run_order_path, "run-order receipt")
    registered_path = _repo_path(registered_analysis_path, "registered analysis")
    plan = _read_json(plan_path, "preregistration")
    order = _read_json(order_path, "run-order receipt")
    registered = _read_json(registered_path, "registered analysis")
    if plan.get("schema") != EXPECTED_PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("preregistration must be the frozen 0.1.8 NOT-RUN plan")
    if order.get("schema") != EXPECTED_RUN_SCHEMA or order.get("result") != "PASS":
        raise ValueError("run-order must be a complete passing 0.1.8 acquisition")
    if order.get("preregistration_sha256") != _hash_file(plan_path):
        raise ValueError("run-order does not bind the supplied preregistration")
    if registered.get("schema") != EXPECTED_ANALYSIS_SCHEMA:
        raise ValueError("registered analysis schema does not match the 0.1.8 analyzer")
    if (registered.get("run_order_sha256") != _hash_file(order_path) or
            registered.get("preregistration_sha256") != _hash_file(plan_path)):
        raise ValueError("registered analysis does not bind the supplied run and plan")
    if (registered.get("result") != "PASS" or
            registered.get("scientific_disposition") != "FAIL"):
        raise ValueError("registered integrity PASS and scientific gate FAIL must remain unchanged")
    if (order.get("completed_sequence_count") != 32 or
            len(order.get("captures", [])) != 32 or
            order.get("all_devices_radio_off_verified") is not True):
        raise ValueError("run-order does not contain all 32 captures and final safe-off")
    schedule = plan.get("schedule")
    if (not isinstance(schedule, list) or len(schedule) != 32 or
            order.get("expected_schedule") != schedule):
        raise ValueError("run-order schedule differs from the frozen preregistration")
    expected_by_sequence: dict[int, dict[str, Any]] = {}
    for expected in schedule:
        if not isinstance(expected, dict):
            raise ValueError("frozen schedule rows must be objects")
        seq = expected.get("sequence")
        if not isinstance(seq, int) or seq in expected_by_sequence:
            raise ValueError("frozen schedule must have unique integer sequence numbers")
        expected_by_sequence[seq] = expected
    if sorted(expected_by_sequence) != list(range(1, 33)):
        raise ValueError("frozen schedule sequence must be exactly 1..32")
    if order.get("target_image_sha256") != plan.get("target_image_sha256"):
        raise ValueError("run-order target image differs from the frozen plan")

    run_dir = order_path.parent
    identity_map = order.get("usb_identity_sha256_by_alias")
    if not isinstance(identity_map, dict) or set(identity_map) != {"A", "B", "C"}:
        raise ValueError("run-order is missing its complete A/B/C identity map")
    receivers = plan.get("receivers", {})
    source_profile = plan.get("source_profile", {})
    expected_identities = {
        "A": receivers.get("A", {}).get("usb_identity_sha256"),
        "B": source_profile.get("usb_identity_sha256"),
        "C": receivers.get("C", {}).get("usb_identity_sha256"),
    }
    if identity_map != expected_identities:
        raise ValueError("run-order device identities differ from the frozen plan")

    captures: dict[int, dict[str, Any]] = {}
    upper_histogram: Counter[int] = Counter()
    profile = plan.get("receiver_profile_during_run", {})
    for row in order["captures"]:
        seq = row.get("sequence")
        if not isinstance(seq, int) or seq in captures or row.get("result") != "PASS":
            raise ValueError("capture rows must have unique integer sequence numbers and PASS status")
        expected = expected_by_sequence.get(seq)
        if (expected is None or any(row.get(key) != expected.get(key)
                                    for key in SCHEDULE_FIELDS)):
            raise ValueError(f"capture {seq} identity/condition differs from frozen schedule")
        alias = row.get("receiver_alias")
        if alias not in {"A", "C"} or row.get("source_alias") != "B":
            raise ValueError(f"capture {seq} has an unexpected source/receiver alias")
        if (row.get("receiver_usb_identity_sha256") != identity_map[alias] or
                row.get("source_usb_identity_sha256") != identity_map["B"] or
                row.get("capture_encoding") != "raw32" or
                row.get("sample_count") != EXPECTED_SAMPLE_COUNT or
                row.get("prefill") not in {"0x5AA", "0xA55"} or
                row.get("source_mode") not in {"bounded-active", "source-off"}):
            raise ValueError(f"capture {seq} identity/profile/condition differs from the screen")
        payload_path = _capture_file(run_dir, row.get("payload_file"), f"capture {seq} payload")
        sidecar_path = _capture_file(
            run_dir, row.get("capture_receipt_file"), f"capture {seq} sidecar")
        payload = payload_path.read_bytes()
        sidecar_bytes = sidecar_path.read_bytes()
        sidecar = _read_json(sidecar_path, f"capture {seq} sidecar")
        payload_sha = _hash_bytes(payload)
        sidecar_sha = _hash_bytes(sidecar_bytes)
        payload_crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        if (len(payload) != EXPECTED_SAMPLE_COUNT * 4 or
                payload_sha != row.get("payload_sha256") or
                payload_sha != sidecar.get("payload_sha256") or
                sidecar_sha != row.get("capture_receipt_sha256") or
                sidecar.get("result") != "PASS" or
                sidecar.get("encoding") != "raw32-le-u32" or
                sidecar.get("sample_count") != EXPECTED_SAMPLE_COUNT or
                sidecar.get("payload_crc32_expected") != payload_crc or
                sidecar.get("payload_crc32_actual") != payload_crc or
                sidecar.get("capture_port_usb_identity_sha256") != identity_map[alias] or
                sidecar.get("prefill_readback", {}).get("result") != "PASS"):
            raise ValueError(f"capture {seq} payload, sidecar, CRC or prefill integrity mismatch")
        device = sidecar.get("device", {})
        if (sidecar.get("capture_sequence") != row.get("capture_sequence") or
                sidecar.get("prefill_readback", {}).get("firmware_capture_sequence") !=
                row.get("capture_sequence") or
                sidecar.get("channel") != profile.get("channel") or
                sidecar.get("serial_baud") != profile.get("serial_baud") or
                sidecar.get("raw32_prefill_requested") != expected["prefill"] or
                sidecar.get("raw32_prefill_echoed") != expected["prefill"] or
                sidecar.get("source_off_control") != (expected["source_mode"] == "source-off") or
                device.get("firmware") != profile.get("firmware") or
                device.get("version") != profile.get("version") or
                device.get("cpu_mhz") != profile.get("cpu_mhz")):
            raise ValueError(f"capture {seq} sidecar condition/profile differs from frozen schedule")
        source_control = sidecar.get("source_control")
        if row["source_mode"] == "bounded-active":
            gate = source_control.get("capture_gate_check", {}) if isinstance(source_control, dict) else {}
            finish = source_control.get("finish", {}) if isinstance(source_control, dict) else {}
            if (sidecar.get("source_off_control") is not False or
                    sidecar.get("source_port_usb_identity_sha256") != identity_map["B"] or
                    gate.get("tx_active_readback") is not True or
                    gate.get("tone_gate_register_readback") is not True or
                    finish.get("shutdown_checks_passed") is not True):
                raise ValueError(f"active capture {seq} lacks source gate/stop evidence")
        elif (sidecar.get("source_off_control") is not True or
              sidecar.get("source_port_usb_identity_sha256") is not None):
            raise ValueError(f"source-off capture {seq} does not have an explicit source-off control")
        metrics = sample_metrics(payload)
        for key, value in metrics["upper12_histogram"].items():
            upper_histogram[int(key[2:], 16)] += value
        captures[seq] = {
            "row": row,
            "metrics": metrics,
            "payload_sha256": payload_sha,
            "capture_receipt_sha256": sidecar_sha,
            "source_gate_remaining_us_at_firmware_readback": (
                source_control.get("capture_gate_check", {}).get(
                    "remaining_us_at_firmware_readback") if row["source_mode"] == "bounded-active" else None
            ),
            "source_gate_remaining_us_lower_bound_at_host_reply": (
                source_control.get("capture_gate_check", {}).get(
                    "remaining_us_lower_bound_at_host_reply") if row["source_mode"] == "bounded-active" else None
            ),
            "gate_reply_to_capture_command_write_ms": (
                source_control.get("capture_timing", {}).get(
                    "gate_readback_reply_to_capture_command_write_ms") if row["source_mode"] == "bounded-active" else None
            ),
            "receiver_command_to_capture_start_cycles": sidecar.get(
                "command_recognition_to_capture_counter_start_cpu_cycles"),
            "receiver_reported_cpu_mhz": sidecar.get(
                "command_recognition_to_capture_counter_start_cpu_mhz_reported"),
        }

    grouped: dict[str, dict[str, int]] = {}
    for seq, record in captures.items():
        row = record["row"]
        pair_id = row.get("pair_id")
        if not isinstance(pair_id, str) or not pair_id:
            raise ValueError(f"capture {seq} has no matched pair identifier")
        by_mode = grouped.setdefault(pair_id, {})
        mode = row["source_mode"]
        if mode in by_mode:
            raise ValueError(f"pair {pair_id} repeats {mode}")
        by_mode[mode] = seq
    if len(grouped) != 16 or any(set(pair) != {"bounded-active", "source-off"}
                                 for pair in grouped.values()):
        raise ValueError("the screen must contain 16 complete adjacent active/off pairs")

    pairs: list[dict[str, Any]] = []
    for pair_id in sorted(grouped):
        pair = grouped[pair_id]
        active = captures[pair["bounded-active"]]
        control = captures[pair["source-off"]]
        active_row = active["row"]
        control_row = control["row"]
        if any(active_row.get(key) != control_row.get(key)
               for key in ("block", "receiver_alias", "prefill", "pair_id")):
            raise ValueError(f"pair {pair_id} changes its block, receiver or selected prefill")
        active_metrics = active["metrics"]
        control_metrics = control["metrics"]
        pairs.append({
            "pair_id": pair_id,
            "block": active_row["block"],
            "receiver_alias": active_row["receiver_alias"],
            "prefill": active_row["prefill"],
            "bounded_active_sequence": active_row["sequence"],
            "source_off_sequence": control_row["sequence"],
            "bounded_active_lower20_code_norm_rms": active_metrics[
                "lower20_code_norm_rms_normalized"],
            "source_off_lower20_code_norm_rms": control_metrics[
                "lower20_code_norm_rms_normalized"],
            "lower20_code_norm_rms_ratio": _ratio(
                active_metrics["lower20_code_norm_rms_normalized"],
                control_metrics["lower20_code_norm_rms_normalized"], pair_id,
                "uncentered"),
            "bounded_active_mean_removed_lower20_code_norm_rms": active_metrics[
                "mean_removed_lower20_code_norm_rms_normalized"],
            "source_off_mean_removed_lower20_code_norm_rms": control_metrics[
                "mean_removed_lower20_code_norm_rms_normalized"],
            "mean_removed_lower20_code_norm_rms_ratio": _ratio(
                active_metrics["mean_removed_lower20_code_norm_rms_normalized"],
                control_metrics["mean_removed_lower20_code_norm_rms_normalized"], pair_id,
                "mean-removed"),
            "gate_remaining_us_at_firmware_readback": active[
                "source_gate_remaining_us_at_firmware_readback"],
            "gate_remaining_us_lower_bound_at_host_reply": active[
                "source_gate_remaining_us_lower_bound_at_host_reply"],
            "gate_reply_to_capture_command_write_ms": active[
                "gate_reply_to_capture_command_write_ms"],
        })

    def summarize(selected: list[dict[str, Any]], key: str) -> dict[str, Any]:
        ratios = [float(row[key]) for row in selected]
        return {
            "pair_count": len(selected),
            "active_higher_count": sum(value > 1.0 for value in ratios),
            "paired_ratio": _range(ratios),
        }

    per_receiver = {}
    for alias in ("A", "C"):
        selected = [row for row in pairs if row["receiver_alias"] == alias]
        if len(selected) != 8:
            raise ValueError(f"receiver {alias} does not have eight matched pairs")
        per_receiver[alias] = {
            "lower20_code_norm_rms": summarize(selected, "lower20_code_norm_rms_ratio"),
            "mean_removed_lower20_code_norm_rms": summarize(
                selected, "mean_removed_lower20_code_norm_rms_ratio"),
        }
    all_gate_remaining = [float(row["gate_remaining_us_lower_bound_at_host_reply"])
                          for row in pairs]
    source_gate_firmware = [float(row["gate_remaining_us_at_firmware_readback"])
                            for row in pairs]
    all_command_cycles = [float(record["receiver_command_to_capture_start_cycles"])
                          for record in captures.values()]

    return {
        "schema": "sdr8266-rawburst018-low20-posthoc-analysis/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "DERIVED-POSTHOC",
        "result": "PASS",
        "scientific_disposition": "EXPLORATORY_NOT_CONFIRMATORY",
        "registered_screen_result": registered["result"],
        "registered_screen_scientific_disposition": registered["scientific_disposition"],
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_sha256": _hash_file(plan_path),
        "run_order_sha256": _hash_file(order_path),
        "registered_analysis_sha256": _hash_file(registered_path),
        "analysis_implementation_sha256": {
            "module": _hash_file(Path(__file__).resolve()),
            "cli": _hash_file(ANALYZER_CLI_PATH),
        },
        "target_image_sha256": order["target_image_sha256"],
        "capture_count": len(captures),
        "payload_integrity": "all payload/sidecar hashes, lengths, CRCs and prefill readback gates revalidated",
        "upper12_histogram_over_all_samples": {
            f"0x{key:03X}": count for key, count in sorted(upper_histogram.items())
        },
        "metric_definition": {
            "source": "RAW32 lower 20 bits, interpreted only with the repository's CAP20-LSB20-S10 code convention",
            "component_a": "signed two's-complement bits 0..9",
            "component_b": "signed two's-complement bits 10..19",
            "normalization": "divide both integer codes by 512; dimensionless code scale",
            "primary_exploratory_metric": "sqrt(mean(A^2 + B^2)) after the 1/512 code normalization; no mean removal",
            "secondary_exploratory_metric": "sqrt(mean((A-mean(A))^2 + (B-mean(B))^2)) after the 1/512 code normalization",
            "interpretation": "code-domain paired response only; not calibrated RF amplitude, ADC voltage, field strength, sample rate, or generic complex-I/Q demodulation",
        },
        "timing_scope": {
            "active_gate_remaining_us_lower_bound_at_host_reply": _range(all_gate_remaining),
            "active_gate_remaining_us_at_firmware_readback": _range(source_gate_firmware),
            "receiver_command_to_capture_start_cpu_cycles": _range(all_command_cycles),
            "interpretation": "separate firmware/host timing observations; not a shared RF/sample clock or independent measurement of radiation",
        },
        "pair_count": len(pairs),
        "paired_lower20_code_norm_rms_ratio": summarize(pairs, "lower20_code_norm_rms_ratio"),
        "paired_mean_removed_lower20_code_norm_rms_ratio": summarize(
            pairs, "mean_removed_lower20_code_norm_rms_ratio"),
        "per_receiver": per_receiver,
        "pairs": pairs,
        "interpretation_boundary": (
            "The preregistered 0.1.8 prefill-follow gate remains FAIL. These lower-20 results were selected after inspecting the same captures and are post-hoc descriptive evidence only. "
            "All words had upper bits 0x003; no upper-bit prefill-following was observed. The source was a bounded, software-commanded Board B event and its gate/stop states were firmware readbacks. "
            "This analysis does not establish calibrated RF power, exact RF-to-sample overlap, sample-clock calibration, or a generic I/Q receive path."
        ),
    }
