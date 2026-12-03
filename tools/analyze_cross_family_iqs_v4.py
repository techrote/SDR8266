#!/usr/bin/env python3
"""Analyze a frozen V4 COM16 IQS / COM24 bounded-source run on sample indices."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import importlib.util
import itertools
import json
import math
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


NS_PER_SECOND = 1_000_000_000
NS_PER_MS = 1_000_000
SCHEMA = "sdr8266-cross-family-iqs-v4-preregistration/1"
ANALYSIS_SCHEMA = "sdr8266-cross-family-iqs-v4-sample-index-analysis/1"
EXPECTED_IQS_COMMAND = "RX IQS 4500 128 8 6"
EXPECTED_IQS_CONFIG = "IQS 16000000 128 8 7 0 2412"
EXPECTED_TX_START = "TX START RAWBURST_WINDOW"
EXPECTED_SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
RANDOMIZATION_ALGORITHM = "HMAC-SHA256-rejection-v1"
RANDOMIZATION_DOMAIN = b"SDR8266-V4-PAIR-ORDER-v1\x00"
MOCK_SCHEMA = "sdr8266-cross-family-iqs-v4-mock-rehearsal/3"
LOCK_SCHEMA = "sdr8266-cross-family-iqs-v4-execution-lock/1"
RUNNER_RELATIVE = Path("specimens/s3-rabbit-hole/tools/cross_family_iqs_v4_pilot.py")
V3_PROTOCOL_RELATIVE = Path("specimens/s3-rabbit-hole/tools/cross_family_iqs_tx_pilot.py")
FOCUSED_TESTS_RELATIVE = Path("tests/test_cross_family_iqs_v4_pilot.py")
FOCUSED_ANALYSIS_TESTS_RELATIVE = Path("tests/test_cross_family_iqs_v4.py")
DEFAULT_PREREG_RELATIVE = Path(
    "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json"
)
SAFE_RX_RELATIVE = Path("specimens/s3-rabbit-hole/artifacts/esp-sdr-s3-safe-rx-0.1.0.bin")
TX_ARTIFACT_RELATIVE = Path("dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin")
IQS_DURATION_US = 4_500_000
IQS_DURATION_TOLERANCE_US = 10_000
EXPECTED_SAMPLE_COUNT = 562_500
SAMPLE_COUNT_TOLERANCE_PERCENT = 1
TX_018_SOURCE_COMMIT = "950ade37d992d943d8e8b8e66c29164a57739e96"
TX_018_SOURCE_SHA256 = "4DF5E35AD5E4BB9EA74E51C19C69B88C37A55F09BED6499ABA82CF56D80CA54E"
TX_018_PLATFORMIO_SHA256 = "A00A01649356ED89C09AAF2D56F4645136DD572B5DB419FDA542E29598060C8A"


def _has_identify_then_estop_readback_trace(commands: list[str]) -> bool:
    try:
        first_info = commands.index("INFO")
        first_tg = commands.index("TX GATE?")
        estop = commands.index("TX ESTOP")
    except ValueError:
        return False
    after_estop = commands[estop + 1 :]
    post_info = [index for index, command in enumerate(after_estop) if command == "INFO"]
    post_tg = [index for index, command in enumerate(after_estop) if command == "TX GATE?"]
    return first_info < first_tg < estop and any(
        info_index < tg_index for info_index in post_info for tg_index in post_tg
    )


class V4AnalysisError(ValueError):
    """The V4 preregistration or run receipt does not satisfy its input contract."""


def _load_v3_analysis(repository_root: Path) -> Any:
    path = repository_root / "tools" / "analyze_cross_family_iqs_tx_pilot.py"
    spec = importlib.util.spec_from_file_location("cross_family_iqs_v3_analysis", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load shared IQS parser at {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def canonical_assignments() -> list[list[list[str]]]:
    return [
        [list(("ON", "OFF") if index in selected else ("OFF", "ON")) for index in range(5)]
        for selected in itertools.combinations(range(5), 2)
    ]


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def derive_assignment_index(seed_hex: str, preregistration_sha256: str) -> tuple[int, int]:
    try:
        seed = bytes.fromhex(seed_hex)
        preregistration = bytes.fromhex(preregistration_sha256)
    except (TypeError, ValueError) as exc:
        raise V4AnalysisError("randomization seed or preregistration hash is not hexadecimal") from exc
    if len(seed) != 32 or len(preregistration) != 32:
        raise V4AnalysisError("randomization seed and preregistration hash must each be 32 bytes")
    range_size = 1 << 256
    accept_below = range_size - range_size % 10
    for counter in itertools.count():
        message = RANDOMIZATION_DOMAIN + preregistration + counter.to_bytes(8, "big")
        value = int.from_bytes(hmac.new(seed, message, hashlib.sha256).digest(), "big")
        if value < accept_below:
            return value % 10, counter
    raise AssertionError("unreachable")


def resolve_repo_path(relative: str, *, label: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise V4AnalysisError(f"{label} path must remain repository-relative")
    root = Path(__file__).resolve().parents[1]
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise V4AnalysisError(f"{label} path resolves outside the repository") from exc
    return resolved


def validate_pinned_receipt_ref(preregistration: dict[str, Any], key: str) -> tuple[Path, str]:
    ref = preregistration.get(key)
    if not isinstance(ref, dict):
        raise V4AnalysisError(f"V4 preregistration must pin {key}")
    relative = ref.get("path")
    digest = ref.get("sha256")
    if not isinstance(relative, str) or not relative:
        raise V4AnalysisError(f"V4 preregistration {key} must contain a relative path")
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdefABCDEF" for c in digest):
        raise V4AnalysisError(f"V4 preregistration {key} must contain a SHA-256")
    path = resolve_repo_path(relative, label=key)
    if not path.is_file() or sha256_file(path) != digest.upper():
        raise V4AnalysisError(f"pinned {key} is missing or hash-mismatched")
    return path, digest.upper()


def validate_v4_plan(preregistration: dict[str, Any]) -> dict[str, Any]:
    """Check the V4 schema and return only its fixed analysis constants."""
    if preregistration.get("schema") != SCHEMA:
        raise V4AnalysisError("preregistration schema is not the V4 sample-index plan")
    timing = preregistration.get("timing_model", {})
    origin = timing.get("origin_parameter", {})
    anchor = timing.get("anchor", "")
    analysis = preregistration.get("analysis_plan", {})
    threshold = analysis.get("thresholds", {})
    schedule = preregistration.get("experimental_schedule", {})
    devices = preregistration.get("devices_and_fixed_configuration", {})
    receiver = devices.get("receiver", {})
    source = devices.get("source", {})
    rate = receiver.get("nominal_pair_rate_hz")
    if rate != 125_000:
        raise V4AnalysisError("V4 sample-index analysis requires the preregistered 125000 pair/s rate")
    primary_axis = timing.get("primary_axis", "").lower()
    definition = origin.get("definition", "")
    interval = timing.get("frame_eligibility", {}).get("primary_time_interval", "")
    if "sample_index only" not in primary_axis or "host frame-completion timestamps" not in primary_axis:
        raise V4AnalysisError("V4 primary axis must be sample_index and must exclude per-frame host timestamps")
    if "F0" not in definition or "F0 - D" not in definition or "125000" not in definition:
        raise V4AnalysisError("V4 origin definition must explicitly state F0 - D + n/125000 seconds")
    if "seconds" not in definition.lower() or "positive" not in origin.get("sign", "").lower():
        raise V4AnalysisError("V4 origin units and positive-delay sign must be explicit")
    if "first valid" not in anchor.lower() or "sample_index" not in anchor or "0" not in anchor:
        raise V4AnalysisError("V4 F0 anchor must identify the first valid frame at sample_index zero")
    if "[F0-D+s/125000" not in interval or "(s+c)/125000)" not in interval:
        raise V4AnalysisError("V4 frame interval must explicitly use its half-open sample-index extent")

    start_ms = float(origin.get("grid_start_ms", math.nan))
    end_ms = float(origin.get("grid_end_ms", math.nan))
    step_ms = float(origin.get("grid_step_ms", math.nan))
    points = origin.get("grid_points")
    exact = "D_k = 4.096 ms + k * 1.024 ms" in origin.get("exact_grid_rule", "")
    if (start_ms, end_ms, step_ms, points, exact) != (4.096, 24.576, 1.024, 21, True):
        raise V4AnalysisError("V4 origin grid differs from the fixed 4.096..24.576 ms, 1.024 ms, 21-point rule")
    grid_ns = [int(round(start_ms * NS_PER_MS)) + index * int(round(step_ms * NS_PER_MS)) for index in range(points)]
    if grid_ns[-1] != int(round(end_ms * NS_PER_MS)):
        raise V4AnalysisError("V4 origin grid endpoint does not match its declared range")

    minimum_match = re.search(
        r"at least\s+(\d+)\s+complete eligible frames",
        timing.get("frame_eligibility", {}).get("per_condition_minimum", ""),
        re.IGNORECASE,
    )
    if minimum_match is None:
        raise V4AnalysisError("V4 frame-coverage minimum must state a numeric complete-frame count")
    minimum_frames = int(minimum_match.group(1))
    if minimum_frames != 3:
        raise V4AnalysisError("this V4 analyzer is pinned to the preregistered minimum of three complete frames")

    expected_thresholds = {
        "valid_pairs": 5,
        "positive_pair_deltas": 4,
        "minimum_median_pair_delta_db": 3.0,
        "maximum_exact_lag_adjusted_p": 0.10,
        "interior_origin_required": True,
    }
    if any(threshold.get(key) != value for key, value in expected_thresholds.items()):
        raise V4AnalysisError("V4 effect/decision thresholds differ from the fixed preregistration")
    if receiver.get("port") != "COM16" or receiver.get("device") != "ESP32-S3" or receiver.get("command") != EXPECTED_IQS_COMMAND:
        raise V4AnalysisError("V4 receiver identity or IQS command differs from COM16 safe-RX")
    if receiver.get("configuration_line") != EXPECTED_IQS_CONFIG or receiver.get("revision") != "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty":
        raise V4AnalysisError("V4 receiver configuration or safe-RX revision differs from the pinned image")
    if receiver.get("sample_format") != "Interleaved signed 8-bit I,Q complex pairs":
        raise V4AnalysisError("V4 receiver sample format differs from signed complex IQS pairs")
    if source.get("port") != "COM24" or source.get("device") != "ESP8266EX" or source.get("firmware") != "sdr8266-tx-fixed-2412 0.1.18":
        raise V4AnalysisError("V4 source is not the pinned COM24 ESP8266EX TX 0.1.18 image")
    if source.get("profile") != "LOW_POWER_ISM_2412" or source.get("one_shot_mode") != "RAWBURST_WINDOW" or source.get("pulse_ms") != 30:
        raise V4AnalysisError("V4 source profile or 30 ms one-shot settings differ from the fixed plan")
    if schedule.get("condition_windows", {}).get("duration_ms") != 30:
        raise V4AnalysisError("V4 OFF and ON condition windows must each be exactly 30 ms")
    condition_windows = schedule.get("condition_windows", {})
    if "30 ms" not in str(condition_windows.get("off", "")) or "30 ms" not in str(condition_windows.get("on", "")):
        raise V4AnalysisError("V4 OFF and ON condition-window text must state 30 ms")
    if analysis.get("metric_id") != "UNCTR_MEAN_I2_PLUS_Q2_PER_IQS_FRAME_V1":
        raise V4AnalysisError("V4 primary metric ID differs from the registered uncentered IQ power metric")
    metric = str(analysis.get("primary_frame_metric", "")).lower()
    effect = str(analysis.get("pair_effect", "")).lower()
    statistic = str(analysis.get("origin_selection", "")).lower()
    null_space = analysis.get("exact_randomization_null", {}).get("space", "")
    if not all(term in metric for term in ("uncentered", "i^2+q^2", "signed 8-bit")):
        raise V4AnalysisError("V4 primary frame metric text differs from the registered signed-IQ power metric")
    if not all(term in effect for term in ("median", "delta_db", "arithmetic mean", "five")):
        raise V4AnalysisError("V4 pair effect/statistic text differs from five paired median-power deltas")
    if "complete fixed 21-point" not in statistic or "maximum" not in statistic:
        raise V4AnalysisError("V4 origin-selection statistic differs from the fixed complete-grid maximum")
    if "all 10 balanced assignments" not in null_space:
        raise V4AnalysisError("V4 exact randomization space must enumerate all ten balanced schedules")
    if analysis.get("tie_rule") != "all_maximizing_origins_must_pass_effect_thresholds":
        raise V4AnalysisError("V4 preregistration must apply effect thresholds at every maximizing origin")
    if analysis.get("iqsend_elapsed_target_us") != IQS_DURATION_US or analysis.get("iqsend_elapsed_tolerance_ms") != 10:
        raise V4AnalysisError("V4 IQSEND elapsed-time target/tolerance differ from the registered 4.5 s ±10 ms")
    if analysis.get("expected_sample_count") != EXPECTED_SAMPLE_COUNT or analysis.get("sample_count_tolerance_percent") != SAMPLE_COUNT_TOLERANCE_PERCENT:
        raise V4AnalysisError("V4 sample extent target/tolerance differ from the registered 562500 ±1 percent")
    randomization = schedule.get("randomization", {})
    if randomization.get("seed_to_index_algorithm") != RANDOMIZATION_ALGORITHM or randomization.get("assignments") != canonical_assignments():
        raise V4AnalysisError("V4 randomization algorithm or canonical ten-order list is not pinned")
    randomization_draw = str(randomization.get("draw", ""))
    seed_encoding = str(randomization.get("seed_and_hash_encoding", ""))
    required_draw_terms = (
        "HMAC-SHA256", "SDR8266-V4-PAIR-ORDER-v1", "NUL", "raw 32-byte preregistration SHA-256",
        "uint64_be(counter)", "2^256-(2^256 mod 10)", "reject x>=limit", "selected_index=x mod 10",
        "precede COM24 open",
    )
    if not all(term in randomization_draw for term in required_draw_terms):
        raise V4AnalysisError("V4 randomization draw/domain/counter/rejection-sampling contract is incomplete")
    if "32 bytes from the OS CSPRNG" not in seed_encoding or "compact UTF-8 JSON" not in seed_encoding or "no spaces" not in seed_encoding:
        raise V4AnalysisError("V4 randomization seed and hash encoding must be explicit")
    receiver_sha = receiver.get("sha256")
    source_sha = source.get("artifact_sha256")
    for label, value in (("safe-RX", receiver_sha), ("TX", source_sha)):
        if not isinstance(value, str) or len(value) != 64 or any(char not in "0123456789abcdefABCDEF" for char in value):
            raise V4AnalysisError(f"V4 plan must bind a 64-digit {label} artifact SHA-256")
    receiver_artifact = receiver.get("artifact")
    if not isinstance(receiver_artifact, str) or resolve_repo_path(receiver_artifact, label="safe-RX artifact") != resolve_repo_path(SAFE_RX_RELATIVE.as_posix(), label="safe-RX artifact"):
        raise V4AnalysisError("V4 safe-RX artifact path differs from the fixed adaptation")
    if sha256_file(resolve_repo_path(receiver_artifact, label="safe-RX artifact")) != receiver_sha.upper():
        raise V4AnalysisError("local safe-RX artifact hash differs from the preregistered image")
    if sha256_file(resolve_repo_path(TX_ARTIFACT_RELATIVE.as_posix(), label="TX artifact")) != source_sha.upper():
        raise V4AnalysisError("local COM24 TX image hash differs from the preregistered artifact")
    validate_pinned_receipt_ref(preregistration, "source_off_admission_receipt")
    validate_pinned_receipt_ref(preregistration, "installation_source_receipt")
    return {
        "sample_rate_hz": rate,
        "sample_period_ns": NS_PER_SECOND // rate,
        "grid_ns": grid_ns,
        "minimum_frames": minimum_frames,
        "thresholds": expected_thresholds,
        "receiver_artifact_sha256": receiver_sha.upper(),
        "source_artifact_sha256": source_sha.upper(),
    }


def validate_frozen_status(preregistration: dict[str, Any]) -> None:
    status = str(preregistration.get("status", "")).upper()
    if "FROZEN" not in status or any(marker in status for marker in ("DRAFT", "HOLD")):
        raise V4AnalysisError("V4 preregistration is not frozen; status must be FROZEN before capture analysis")


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise V4AnalysisError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise V4AnalysisError(f"{label} root must be a JSON object")
    return value


def validate_installation_source_receipt(
    preregistration: dict[str, Any], fixed: dict[str, Any]
) -> dict[str, Any]:
    path, digest = validate_pinned_receipt_ref(preregistration, "installation_source_receipt")
    receipt = _load_json(path, "pinned installation/source receipt")
    if receipt.get("schema") != "sdr8266-v4-installation-source-receipt/1" or receipt.get("result") != "PASS":
        raise V4AnalysisError("pinned installation/source receipt is not PASS")
    receiver_sha = receipt.get("receiver_artifact_sha256")
    source_sha = receipt.get("source_artifact_sha256")
    if not isinstance(receiver_sha, str) or receiver_sha.upper() != fixed["receiver_artifact_sha256"]:
        raise V4AnalysisError("installation receipt safe-RX SHA differs from the V4 plan")
    if not isinstance(source_sha, str) or source_sha.upper() != fixed["source_artifact_sha256"]:
        raise V4AnalysisError("installation receipt TX SHA differs from the V4 plan")
    if not isinstance(receipt.get("limits"), str) or not receipt["limits"].strip():
        raise V4AnalysisError("installation/source receipt must describe its evidence limits")

    def records(container: Any, label: str, roles: set[str]) -> dict[str, bytes]:
        if not isinstance(container, dict) or not isinstance(container.get("records"), list):
            raise V4AnalysisError(f"{label} provenance records are malformed")
        collected: dict[str, bytes] = {}
        for row in container["records"]:
            if not isinstance(row, dict) or not all(isinstance(row.get(key), str) for key in ("role", "path", "sha256")):
                raise V4AnalysisError(f"{label} provenance row is malformed")
            evidence = resolve_repo_path(row["path"], label=f"{label} provenance")
            if not evidence.is_file() or sha256_file(evidence) != row["sha256"].upper():
                raise V4AnalysisError(f"{label} provenance evidence hash mismatch: {row['path']}")
            if row["role"] in collected:
                raise V4AnalysisError(f"duplicate {label} provenance role {row['role']}")
            collected[row["role"]] = evidence.read_bytes()
        if roles - collected.keys():
            raise V4AnalysisError(f"{label} provenance missing roles: {sorted(roles - collected.keys())}")
        return collected

    receiver = receipt.get("receiver_provenance", {})
    source = receipt.get("source_provenance", {})
    if not isinstance(receiver, dict) or not isinstance(source, dict):
        raise V4AnalysisError("installation/source provenance sections must be objects")
    if receiver.get("image_write_verified") is not True or receiver.get("image_write_bytes") != 661_968:
        raise V4AnalysisError("historical safe-RX installation receipt lacks the verified app-write extent")
    receiver_records = records(receiver, "safe-RX", {"safe_rx_install_log"})
    install_log = receiver_records["safe_rx_install_log"].decode("utf-8", errors="replace")
    if "Wrote 661968 bytes" not in install_log or "Hash of data verified." not in install_log:
        raise V4AnalysisError("safe-RX install log lacks the app-only write and hash verification")
    if source.get("flash_bytes") != 289_728 or source.get("flash_verification") != "Hash of data verified.":
        raise V4AnalysisError("TX installation receipt lacks the fixed hash-verified flash extent")
    source_records = records(source, "COM24 TX", {
        "tx_build_receipt", "tx_flash_log", "tx_postflash_status", "tx_safeoff_status", "tx_pre_source_status",
    })
    try:
        build = json.loads(source_records["tx_build_receipt"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise V4AnalysisError("TX build provenance receipt is malformed") from exc
    build_sha = build.get("sha256") if isinstance(build, dict) else None
    if not isinstance(build, dict) or build.get("result") != "PASS" or build.get("bytes") != 289_728 or not isinstance(build_sha, str) or build_sha.upper() != fixed["source_artifact_sha256"]:
        raise V4AnalysisError("TX build receipt does not bind the exact preregistered artifact")
    flash_log = source_records["tx_flash_log"].decode("utf-8", errors="replace")
    if "Wrote 289728 bytes" not in flash_log or "Hash of data verified." not in flash_log:
        raise V4AnalysisError("TX flash log lacks the fixed write size and hash verification")

    def status_ok(raw: bytes, *, require_gate: bool) -> bool:
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False
        stack = [document]
        objects: list[dict[str, Any]] = []
        strings: list[str] = []
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                objects.append(item)
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, str):
                strings.append(item)
        identity = any(row.get("firmware") == "sdr8266-tx-fixed-2412" and row.get("version") == "0.1.18" and row.get("chip") == "ESP8266EX" for row in objects)
        off = any(row.get("radio") == "off" and row.get("shutdown_checks_passed") is True and row.get("tone_gate_off_readback") is True and row.get("pbus_teardown_ok") is True and row.get("manual_mode_off_readback") is True and row.get("wifi_off_readback") is True for row in objects)
        gate = any(row == {"active": 0, "gate": 0, "index": 0, "remaining_us": 0} for row in objects) or "TG 0 0 0 0" in strings
        return identity and off and (gate or not require_gate)

    if not status_ok(source_records["tx_postflash_status"], require_gate=False) or not status_ok(source_records["tx_safeoff_status"], require_gate=False):
        raise V4AnalysisError("TX post-flash/safe-off status lacks exact identity or shutdown readback")
    if not status_ok(source_records["tx_pre_source_status"], require_gate=True):
        raise V4AnalysisError("TX pre-source receipt lacks exact identity, radio-off, or TG-off readback")
    return {
        "path": path.as_posix(),
        "sha256": digest,
        "result": "PASS",
        "receiver_artifact_sha256": fixed["receiver_artifact_sha256"],
        "source_artifact_sha256": fixed["source_artifact_sha256"],
        "limits": receipt["limits"],
    }


def validate_source_off_receipt(
    preregistration: dict[str, Any], fixed: dict[str, Any], shared: Any
) -> dict[str, Any]:
    path, digest = validate_pinned_receipt_ref(preregistration, "source_off_admission_receipt")
    receipt = _load_json(path, "pinned source-off admission receipt")
    if receipt.get("result") != "PASS" or receipt.get("mode") != "receiver-only":
        raise V4AnalysisError("pinned source-off admission receipt is not a PASS receiver-only run")
    ports = receipt.get("ports", {})
    if not isinstance(ports, dict):
        raise V4AnalysisError("source-off receipt port inventory is malformed")
    if ports.get("receiver") != "COM16" or ports.get("source") is not None:
        raise V4AnalysisError("source-off admission must use COM16 only and leave COM24 unopened")
    if receipt.get("source_port_opened") is not False or receipt.get("source_start_writes") != 0 or receipt.get("potential_source_starts") != 0:
        raise V4AnalysisError("source-off admission receipt records a possible source access/start")
    identity = receipt.get("receiver_identity", {})
    if not isinstance(identity, dict):
        raise V4AnalysisError("source-off receiver identity is malformed")
    if identity.get("revision") != "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty" or identity.get("profile") != "esp32s3" or "RX_IQS" not in identity.get("capabilities", []):
        raise V4AnalysisError("source-off receipt receiver identity differs from safe-RX")
    if not str(identity.get("initial_safeinfo", "")).endswith(EXPECTED_SAFEINFO) or identity.get("safeinfo_after_tune") != EXPECTED_SAFEINFO:
        raise V4AnalysisError("source-off receipt did not keep COM16 radio off through tuning")
    iqs = receipt.get("iqs", {})
    if not isinstance(iqs, dict):
        raise V4AnalysisError("source-off IQS receipt is malformed")
    if iqs.get("command") != EXPECTED_IQS_COMMAND or iqs.get("duration_ms") != 4500 or iqs.get("config") != {
        "input_rate_hz": 16_000_000, "decimation": 128, "bits": 8, "shift": 7, "mode": 0, "center_mhz": 2412,
    }:
        raise V4AnalysisError("source-off admission IQS command/configuration differs from V4")
    device = iqs.get("device_report", {})
    if not isinstance(device, dict):
        raise V4AnalysisError("source-off IQSEND report is malformed")
    if abs(device.get("elapsed_us", -1) - IQS_DURATION_US) > IQS_DURATION_TOLERANCE_US:
        raise V4AnalysisError("source-off IQSEND elapsed_us falls outside 4.5 s ±10 ms")
    if any(device.get(key) != 0 for key in ("status", "drops", "abandoned", "stopped_by_host")):
        raise V4AnalysisError("source-off IQSEND reports errors, drops, abandons, or a host stop")
    samples = iqs.get("sample_count")
    tolerance = EXPECTED_SAMPLE_COUNT * SAMPLE_COUNT_TOLERANCE_PERCENT / 100
    if not isinstance(samples, int) or abs(samples - EXPECTED_SAMPLE_COUNT) > tolerance:
        raise V4AnalysisError("source-off IQS sample extent falls outside 562500 ±1 percent")
    if iqs.get("errors") or iqs.get("rxidle") != "RXIDLE" or iqs.get("final_safeinfo") != EXPECTED_SAFEINFO:
        raise V4AnalysisError("source-off IQS stream or final radio-off teardown failed")
    raw_name = iqs.get("raw_stream")
    if not isinstance(raw_name, str) or Path(raw_name).name != raw_name:
        raise V4AnalysisError("source-off raw IQS filename is not a local file name")
    raw_path = path.parent / raw_name
    if not raw_path.is_file() or sha256_file(raw_path) != iqs.get("raw_stream_sha256"):
        raise V4AnalysisError("source-off raw IQS SHA-256 differs from the receipt")
    try:
        frames = shared.parse_iqs_frames(raw_path.read_bytes(), iqs.get("frames", []))
        validate_frame_continuity(frames)
    except Exception as exc:
        raise V4AnalysisError(f"source-off raw IQS CRC/sample-index continuity failed: {exc}") from exc
    parsed_count = sum(frame.count for frame in frames)
    if len(frames) != iqs.get("frame_count") or len(frames) != device.get("frames") or parsed_count != samples:
        raise V4AnalysisError("source-off IQS raw frame/sample extent differs from its summary")
    return {
        "path": path.as_posix(), "sha256": digest, "result": "PASS",
        "raw_iqs_path": raw_path.as_posix(), "raw_iqs_sha256": iqs["raw_stream_sha256"],
        "frame_count": len(frames), "sample_count": parsed_count, "elapsed_us": device["elapsed_us"],
    }


def validate_randomization_receipt(
    randomization: Any, *, preregistration_sha256: str, source_open_call_ns: Any
) -> dict[str, Any]:
    if not isinstance(randomization, dict):
        raise V4AnalysisError("run lacks the V4 seed/order randomization receipt")
    if randomization.get("algorithm") != RANDOMIZATION_ALGORITHM:
        raise V4AnalysisError("run randomization algorithm differs from the frozen plan")
    seed_hex = randomization.get("seed_hex")
    if not isinstance(seed_hex, str) or len(seed_hex) != 64:
        raise V4AnalysisError("randomization seed must contain exactly 32 bytes")
    try:
        seed = bytes.fromhex(seed_hex)
    except ValueError as exc:
        raise V4AnalysisError("randomization seed is not hexadecimal") from exc
    if randomization.get("seed_sha256") != sha256_bytes(seed):
        raise V4AnalysisError("randomization seed hash is invalid")
    assignments = canonical_assignments()
    assignments_hash = sha256_bytes(canonical_json(assignments))
    if randomization.get("assignments") != assignments or randomization.get("assignments_sha256") != assignments_hash:
        raise V4AnalysisError("run randomization assignment list/hash differs from the canonical ten orders")
    if randomization.get("preregistration_sha256") != preregistration_sha256.upper():
        raise V4AnalysisError("randomization draw is not bound to the frozen preregistration bytes")
    index, counter = derive_assignment_index(seed_hex, preregistration_sha256)
    if randomization.get("counter") != counter or randomization.get("selected_index") != index:
        raise V4AnalysisError("randomization selected index is not reproducible from the recorded seed")
    selected_order = assignments[index]
    selected_hash = sha256_bytes(canonical_json(selected_order))
    if randomization.get("selected_order") != selected_order or randomization.get("selected_order_sha256") != selected_hash:
        raise V4AnalysisError("randomization selected order/hash is not reproducible from the recorded seed")
    draw_ns = randomization.get("draw_complete_perf_counter_ns")
    boundary_ns = randomization.get("source_port_open_perf_counter_ns")
    if not isinstance(draw_ns, int) or not isinstance(boundary_ns, int) or draw_ns >= boundary_ns:
        raise V4AnalysisError("randomization draw must precede the recorded COM24 open boundary")
    if not isinstance(source_open_call_ns, int) or source_open_call_ns < boundary_ns:
        raise V4AnalysisError("actual COM24 open call must follow the same-clock randomization boundary")
    return {"seed_hex": seed_hex, "selected_index": index, "selected_order": selected_order, "draw_ns": draw_ns, "source_open_call_ns": source_open_call_ns}


def validate_iqs_duration_and_extent(iqs: dict[str, Any]) -> None:
    device = iqs.get("device_report", {})
    if not isinstance(device, dict):
        raise V4AnalysisError("IQSEND device report is malformed")
    elapsed_us = device.get("elapsed_us")
    if not isinstance(elapsed_us, int) or abs(elapsed_us - IQS_DURATION_US) > IQS_DURATION_TOLERANCE_US:
        raise V4AnalysisError("IQSEND elapsed_us falls outside the preregistered 4.5 s ±10 ms tolerance")
    samples = iqs.get("sample_count")
    tolerance = EXPECTED_SAMPLE_COUNT * SAMPLE_COUNT_TOLERANCE_PERCENT / 100
    if not isinstance(samples, int) or abs(samples - EXPECTED_SAMPLE_COUNT) > tolerance:
        raise V4AnalysisError("IQS sample extent falls outside the preregistered 562500 ±1 percent tolerance")
    if any(device.get(key) != 0 for key in ("status", "drops", "abandoned", "stopped_by_host")):
        raise V4AnalysisError("IQSEND reports error status, dropped/abandoned samples, or a host stop")


def validate_condition_window_event(event: dict[str, Any]) -> None:
    condition = event.get("condition")
    if condition == "OFF":
        start_ns = event.get("window_start_ns")
        end_ns = event.get("window_end_ns")
        if not isinstance(start_ns, int) or not isinstance(end_ns, int) or end_ns - start_ns != 30_000_000 or event.get("window_ms") != 30.0:
            raise V4AnalysisError("V4 source-OFF window is not exactly 30 ms")
        pre_gate = event.get("pre_gate", {})
        post_gate = event.get("post_gate", {})
        if not isinstance(pre_gate, dict) or not isinstance(post_gate, dict) or pre_gate.get("reply") != "TG 0 0 0 0" or post_gate.get("reply") != "TG 0 0 0 0":
            raise V4AnalysisError("an OFF observation lacks exact source gate-off readbacks")
    elif condition == "ON":
        start = event.get("start", {})
        ack = start.get("ack", {}) if isinstance(start, dict) else {}
        if not isinstance(start, dict) or event.get("pulse_ms") != 30 or ack.get("pulse_ms") not in ("30", 30) or not isinstance(start.get("ack_ns"), int):
            raise V4AnalysisError("V4 source-ON window is not exactly 30 ms from the validated START acknowledgement")
    else:
        raise V4AnalysisError("run receipt contains an unknown source condition")


def validate_execution_lock_and_mock(
    *,
    run: dict[str, Any],
    preregistration: dict[str, Any],
    preregistration_path: Path,
    run_receipt_path: Path,
    fixed: dict[str, Any],
    source_off_gate: dict[str, Any],
    installation_gate: dict[str, Any],
) -> dict[str, Any]:
    inputs = run.get("inputs", {})
    if not isinstance(inputs, dict):
        raise V4AnalysisError("run receipt lacks its lock-bound input inventory")
    lock_name = run.get("execution_lock")
    if lock_name != "execution-lock.json" or inputs.get("execution_lock") != lock_name:
        raise V4AnalysisError("V4 run must link its adjacent execution-lock.json")
    lock_path = (run_receipt_path.parent / lock_name).resolve()
    if lock_path.parent != run_receipt_path.parent.resolve() or not lock_path.is_file():
        raise V4AnalysisError("V4 execution lock is missing or outside the run directory")
    lock_sha = sha256_file(lock_path)
    if run.get("execution_lock_sha256") != lock_sha or inputs.get("execution_lock_sha256") != lock_sha:
        raise V4AnalysisError("V4 run receipt lock SHA-256 is missing or mismatched")
    lock = _load_json(lock_path, "V4 execution lock")
    prereg_sha = sha256_file(preregistration_path)
    if lock.get("schema") != LOCK_SCHEMA or lock.get("preregistration_sha256") != prereg_sha:
        raise V4AnalysisError("execution lock schema or frozen plan hash is invalid")
    if run.get("preregistration_sha256") != prereg_sha or run.get("frozen_preregistration_sha256") != prereg_sha or inputs.get("preregistration_sha256") != prereg_sha:
        raise V4AnalysisError("run receipt is not bound to the exact frozen preregistration")

    root = Path(__file__).resolve().parents[1]
    expected_code_hashes = {
        "runner_sha256": sha256_file(root / RUNNER_RELATIVE),
        "shared_v3_protocol_sha256": sha256_file(root / V3_PROTOCOL_RELATIVE),
        "analyzer_sha256": sha256_file(Path(__file__).resolve()),
        "mock_source_sha256": sha256_file(root / RUNNER_RELATIVE),
        "focused_test_source_sha256": sha256_file(root / FOCUSED_TESTS_RELATIVE),
        "focused_analysis_test_source_sha256": sha256_file(root / FOCUSED_ANALYSIS_TESTS_RELATIVE),
    }
    for key, actual in expected_code_hashes.items():
        if lock.get(key) != actual:
            raise V4AnalysisError(f"execution lock {key} does not match the analyzed source revision")
    if lock.get("receiver_artifact_sha256") != fixed["receiver_artifact_sha256"] or lock.get("source_artifact_sha256") != fixed["source_artifact_sha256"]:
        raise V4AnalysisError("execution lock firmware image hashes differ from the frozen plan")

    def same_file(reference: Any, expected_path: Path, label: str) -> None:
        if not isinstance(reference, str) or Path(reference).resolve() != expected_path.resolve():
            raise V4AnalysisError(f"{label} path does not match the preregistered evidence file")

    source_off_path, source_off_sha = validate_pinned_receipt_ref(preregistration, "source_off_admission_receipt")
    installation_path, installation_sha = validate_pinned_receipt_ref(preregistration, "installation_source_receipt")
    same_file(lock.get("source_off_admission_receipt"), source_off_path, "execution-lock source-off receipt")
    same_file(lock.get("installation_source_receipt"), installation_path, "execution-lock installation receipt")
    if lock.get("source_off_admission_receipt_sha256") != source_off_sha or lock.get("installation_source_receipt_sha256") != installation_sha:
        raise V4AnalysisError("execution lock does not bind the exact pinned pre-admission receipts")
    same_file(run.get("source_off_admission_receipt"), source_off_path, "run source-off receipt")
    same_file(run.get("installation_source_receipt"), installation_path, "run installation receipt")
    same_file(inputs.get("source_off_admission_receipt"), source_off_path, "run input source-off receipt")
    same_file(inputs.get("installation_source_receipt"), installation_path, "run input installation receipt")
    if run.get("source_off_admission_receipt_sha256") != source_off_sha or inputs.get("source_off_admission_receipt_sha256") != source_off_sha:
        raise V4AnalysisError("run receipt source-off hash differs from the preregistration pin")
    if run.get("installation_source_receipt_sha256") != installation_sha or inputs.get("installation_source_receipt_sha256") != installation_sha:
        raise V4AnalysisError("run receipt installation hash differs from the preregistration pin")
    if lock.get("source_off_raw_iqs_sha256") != source_off_gate["raw_iqs_sha256"]:
        raise V4AnalysisError("execution lock does not bind the source-off raw IQS hash")

    mock_path_value = inputs.get("mock_rehearsal_receipt")
    mock_sha = inputs.get("mock_rehearsal_receipt_sha256")
    if not isinstance(mock_path_value, str) or not isinstance(mock_sha, str):
        raise V4AnalysisError("run receipt does not pin its mock rehearsal receipt")
    mock_path = Path(mock_path_value).resolve()
    if not mock_path.is_file() or sha256_file(mock_path) != mock_sha.upper():
        raise V4AnalysisError("run mock-rehearsal receipt is missing or hash-mismatched")
    if lock.get("mock_rehearsal_receipt_sha256") != mock_sha.upper() or run.get("mock_rehearsal_receipt_sha256") != mock_sha.upper():
        raise V4AnalysisError("run and execution lock do not bind the same mock rehearsal receipt")
    if inputs.get("analyzer_sha256") != expected_code_hashes["analyzer_sha256"] or inputs.get("controller_sha256") != expected_code_hashes["runner_sha256"] or inputs.get("focused_test_source_sha256") != expected_code_hashes["focused_test_source_sha256"] or inputs.get("focused_analysis_test_source_sha256") != expected_code_hashes["focused_analysis_test_source_sha256"]:
        raise V4AnalysisError("run input inventory source-code hashes differ from the execution lock")

    mock = _load_json(mock_path, "V4 mock rehearsal receipt")
    if mock.get("schema") != MOCK_SCHEMA or mock.get("result") != "PASS" or mock.get("preregistration_sha256") != prereg_sha:
        raise V4AnalysisError("V4 mock rehearsal is not a PASS for this exact frozen plan")
    required_admission_bindings = {
        "source_off_admission_receipt": source_off_path.relative_to(root).as_posix(),
        "source_off_admission_receipt_sha256": source_off_sha,
        "source_off_raw_iqs_sha256": source_off_gate["raw_iqs_sha256"],
        "installation_source_receipt": installation_path.relative_to(root).as_posix(),
        "installation_source_receipt_sha256": installation_sha,
        "receiver_artifact_sha256": fixed["receiver_artifact_sha256"],
        "source_artifact_sha256": fixed["source_artifact_sha256"],
    }
    if any(mock.get(key) != expected for key, expected in required_admission_bindings.items()):
        raise V4AnalysisError("V4 mock receipt does not bind the preregistered source-off/install evidence and image hashes")
    expected_deadline_model = {
        "firmware": "sdr8266-tx-fixed-2412 0.1.18",
        "source_path": "specimens/tx/src/main.cpp",
        "source_commit": TX_018_SOURCE_COMMIT,
        "source_sha256": TX_018_SOURCE_SHA256,
        "platformio_path": "specimens/tx/platformio.ini",
        "platformio_sha256": TX_018_PLATFORMIO_SHA256,
        "source_artifact_sha256": fixed["source_artifact_sha256"],
        "pulse_ms": 30,
        "sdk_timer_deadline_ms": 100,
        "timer_callback_semantics": "hardGateOff clears the hardware tone gate and sets sdkTimerGateFired",
        "main_loop_cleanup_semantics": "updateRawburstWindow observes sdkTimerGateFired and calls stopTx(hard-timeout)",
        "mock_link_loss_wait_ms": 125,
    }
    if mock.get("firmware_deadline_model") != expected_deadline_model:
        raise V4AnalysisError("V4 mock deadline model is not bound to the reviewed TX 0.1.18 firmware source/image")
    if mock.get("hardware_access") is not False or mock.get("physical_device_io") is not False or mock.get("com_ports_opened") != [] or mock.get("physical_port_open_calls") != 0 or mock.get("rf_transmissions") != 0:
        raise V4AnalysisError("V4 mock rehearsal receipt does not prove no hardware/COM/RF access")
    required_checks = (
        "all_ten_schedules_complete", "start_ack_timeout_aborts_without_retry", "disconnect_aborts_without_retry",
        "active_disconnect_waits_for_deadline_reconnects_and_verifies_off_without_retry",
        "active_disconnect_identified_tg_failure_estops_then_verifies_off",
        "active_disconnect_identity_failure_withholds_estop",
        "active_disconnect_estop_or_final_readback_failure_blocks_safe_success",
        "tx_stop_and_readback_failure_aborts", "iqs_loss_aborts_and_estops", "source_reset_aborts_safe_off",
        "initial_off_verification_failure_estops_and_rechecks", "prestart_off_verification_failure_estops_without_start",
        "final_off_verification_failure_estops_and_rechecks", "reader_readiness_failure_estops_before_source_start",
        "reader_join_receipt_failure_estops_and_rechecks",
    )
    checks = mock.get("checks", {})
    if not isinstance(checks, dict) or any(checks.get(key) is not True for key in required_checks):
        raise V4AnalysisError("V4 mock rehearsal omits one or more required schedule/fault-path passes")
    failure_paths = mock.get("failure_paths", {})
    if not isinstance(failure_paths, dict):
        raise V4AnalysisError("V4 mock rehearsal active-disconnect paths are malformed")
    active = failure_paths.get("active_disconnect", {})
    if not isinstance(active, dict):
        raise V4AnalysisError("V4 mock active-disconnect path is malformed")
    active_recovery = active.get("link_recovery_receipt", {}) if isinstance(active, dict) else {}
    active_commands = active.get("commands", []) if isinstance(active, dict) else []
    active_log = active.get("command_log", []) if isinstance(active, dict) else []
    active_events = active.get("firmware_events", []) if isinstance(active, dict) else []
    if not isinstance(active_recovery, dict) or not isinstance(active_log, list):
        raise V4AnalysisError("V4 mock active-disconnect recovery/readback receipt is malformed")
    source_plan = preregistration.get("devices_and_fixed_configuration", {}).get("source", {})
    firmware_parts = str(source_plan.get("firmware", "")).split()
    expected_source_identity = {
        "firmware": firmware_parts[0] if firmware_parts else None,
        "version": firmware_parts[1] if len(firmware_parts) > 1 else None,
        "chip": source_plan.get("device"),
        "cpu_mhz": 80,
        "flash_bytes": 4_194_304,
        "ask": source_plan.get("reported_fixed_values", {}).get("ask"),
        "apwr_code": source_plan.get("reported_fixed_values", {}).get("apwr_code"),
    }

    def require_expected_source_identity(recovery: dict[str, Any], label: str) -> None:
        identity = recovery.get("identity")
        if (
            not isinstance(identity, dict)
            or any(identity.get(key) != expected for key, expected in expected_source_identity.items())
            or "rawburst-window" not in identity.get("capabilities", "")
        ):
            raise V4AnalysisError(f"{label} lacks fresh INFO identity matching the frozen COM24 source")

    require_expected_source_identity(active_recovery, "active-disconnect recovery")
    fresh_commands = {
        row.get("command") for row in active_log
        if isinstance(row, dict) and row.get("connection_generation") == 1
    }
    if not (
        active.get("aborted") is True
        and active.get("source_start_writes") == 1
        and active.get("potential_starts") == 1
        and isinstance(active_commands, list)
        and active_commands.count(EXPECTED_TX_START) == 1
        and active.get("reconnect_attempts") == 1
        and active.get("source_off") is True
        and active_recovery.get("reconnected") is True
        and active_recovery.get("identity_verified") is True
        and active_recovery.get("link_loss_phase") == "active_pulse_after_tx_start_ack"
        and active_recovery.get("deadline_wait_ms") == 125
        and active_recovery.get("fresh_gate_off") is True
        and active_recovery.get("fresh_radio_off") is True
        and active_recovery.get("source_off") is True
        and _has_identify_then_estop_readback_trace([
            row.get("command", "") for row in active_log
            if isinstance(row, dict) and row.get("connection_generation") == 1
        ])
        and {"TX ESTOP", "TX GATE?", "INFO"}.issubset(fresh_commands)
        and sum(
            row.get("command") == EXPECTED_TX_START for row in active_log
            if isinstance(row, dict) and row.get("connection_generation") == 1
        ) == 0
        and isinstance(active_events, list)
        and len(active_events) == 1
        and active_events[0].get("deadline_ms") == 100
        and active_events[0].get("tone_gate_cleared") is True
        and active_events[0].get("main_loop_stop_reason") == "hard-timeout"
    ):
        raise V4AnalysisError("V4 mock does not prove deadline-bounded active-link recovery and fresh off readback")
    tg_failure = failure_paths.get("active_disconnect_identified_tg_failure", {})
    tg_recovery = tg_failure.get("link_recovery_receipt", {}) if isinstance(tg_failure, dict) else {}
    tg_commands = tg_failure.get("command_log", []) if isinstance(tg_failure, dict) else []
    tg_generation_commands = [
        row.get("command") for row in tg_commands
        if isinstance(row, dict) and row.get("connection_generation") == 1
    ]
    if isinstance(tg_recovery, dict):
        require_expected_source_identity(tg_recovery, "identified-device TG-failure recovery")
    if not (
        isinstance(tg_failure, dict)
        and isinstance(tg_recovery, dict)
        and tg_failure.get("aborted") is True
        and tg_failure.get("source_start_writes") == 1
        and tg_failure.get("potential_starts") == 1
        and tg_failure.get("reconnect_attempts") == 1
        and tg_failure.get("estop_writes") == 1
        and tg_failure.get("source_off") is True
        and tg_recovery.get("identity_verified") is True
        and isinstance(tg_recovery.get("pre_estop_tg_error"), str)
        and tg_recovery.get("estop_attempted") is True
        and tg_recovery.get("fresh_gate_off") is True
        and tg_recovery.get("fresh_radio_off") is True
        and tg_recovery.get("source_off") is True
        and _has_identify_then_estop_readback_trace(tg_generation_commands)
        and "INFO" in tg_generation_commands
        and "TX ESTOP" in tg_generation_commands
        and tg_generation_commands.count("TX GATE?") >= 2
    ):
        raise V4AnalysisError("V4 mock identified-device TG failure does not ESTOP once and verify fresh off")
    identity_failure = failure_paths.get("active_disconnect_identity_failure", {})
    identity_recovery = identity_failure.get("link_recovery_receipt", {}) if isinstance(identity_failure, dict) else {}
    identity_log = identity_failure.get("command_log", []) if isinstance(identity_failure, dict) else []
    if not (
        isinstance(identity_failure, dict)
        and isinstance(identity_recovery, dict)
        and identity_failure.get("aborted") is True
        and identity_failure.get("source_start_writes") == 1
        and identity_failure.get("reconnect_attempts") == 1
        and identity_failure.get("estop_writes") == 0
        and identity_failure.get("source_off") is False
        and identity_recovery.get("identity_verified") is False
        and identity_recovery.get("estop_attempted") is False
        and identity_recovery.get("source_off") is False
        and isinstance(identity_recovery.get("identity_error"), str)
        and isinstance(identity_recovery.get("identity"), dict)
        and identity_recovery["identity"].get("version") != expected_source_identity["version"]
        and not any(isinstance(row, dict) and row.get("command") == "TX ESTOP" for row in identity_log)
    ):
        raise V4AnalysisError("V4 mock identity failure does not withhold ESTOP and remain unverified")
    for name, expected_reconnected, expected_estops in (
        ("active_disconnect_reconnect_failure", False, 0),
        ("active_disconnect_estop_readback_failure", True, 1),
    ):
        failed = failure_paths.get(name, {})
        if not isinstance(failed, dict):
            raise V4AnalysisError(f"V4 mock active-disconnect {name} path is malformed")
        failed_recovery = failed.get("link_recovery_receipt", {}) if isinstance(failed, dict) else {}
        failed_commands = failed.get("commands", []) if isinstance(failed, dict) else []
        if not isinstance(failed_recovery, dict):
            raise V4AnalysisError(f"V4 mock active-disconnect {name} recovery receipt is malformed")
        if not (
            failed.get("aborted") is True
            and failed.get("source_start_writes") == 1
            and failed.get("potential_starts") == 1
            and isinstance(failed_commands, list)
            and failed_commands.count(EXPECTED_TX_START) == 1
            and failed.get("reconnect_attempts") == 1
            and failed.get("estop_writes") == expected_estops
            and failed.get("source_off") is False
            and failed.get("link_recovery_failed") is True
            and failed_recovery.get("reconnected") is expected_reconnected
            and failed_recovery.get("source_off") is False
            and (
                name == "active_disconnect_reconnect_failure"
                or (
                    failed_recovery.get("identity_verified") is True
                    and failed_recovery.get("estop_attempted") is True
                    and _has_identify_then_estop_readback_trace([
                        row.get("command", "") for row in failed.get("command_log", [])
                        if isinstance(row, dict) and row.get("connection_generation") == 1
                    ])
                )
            )
        ):
            raise V4AnalysisError(f"V4 mock active-disconnect {name} does not stay fail-closed")
    if mock.get("assignments") != canonical_assignments() or mock.get("assignments_sha256") != sha256_bytes(canonical_json(canonical_assignments())):
        raise V4AnalysisError("V4 mock rehearsal does not bind the canonical assignment enumeration")
    implementation = mock.get("implementation_sha256", {})
    if not isinstance(implementation, dict):
        raise V4AnalysisError("V4 mock implementation hash inventory is malformed")
    required_impl = {
        "runner": expected_code_hashes["runner_sha256"],
        "mock_source": expected_code_hashes["mock_source_sha256"],
        "analyzer": expected_code_hashes["analyzer_sha256"],
        "shared_v3_protocol": expected_code_hashes["shared_v3_protocol_sha256"],
        "focused_tests": expected_code_hashes["focused_test_source_sha256"],
        "focused_analysis_tests": expected_code_hashes["focused_analysis_test_source_sha256"],
    }
    if any(implementation.get(key) != value for key, value in required_impl.items()):
        raise V4AnalysisError("V4 mock receipt is not bound to the analyzed runner/analyzer/V3/tests")

    randomization = run.get("randomization")
    if randomization != lock.get("randomization"):
        raise V4AnalysisError("run randomization receipt differs from the pre-open execution lock")
    source_call_ns = run.get("source_port_open_call_perf_counter_ns")
    selected = validate_randomization_receipt(
        randomization,
        preregistration_sha256=prereg_sha,
        source_open_call_ns=source_call_ns,
    )
    if not run.get("source_port_opened") or not isinstance(source_call_ns, int):
        raise V4AnalysisError("run receipt does not record COM24 open after the locked randomization draw")
    if randomization.get("mock_rehearsal_receipt_sha256") != mock_sha.upper():
        raise V4AnalysisError("randomization receipt is not bound to the approved mock rehearsal")
    observed_order = [pair.get("order") for pair in run.get("pairs", [])]
    if observed_order != selected["selected_order"]:
        raise V4AnalysisError("physical run pair order differs from its seed-derived selected order")
    binding = lock.get("randomization_binding", {})
    if binding.get("seed_sha256") != randomization.get("seed_sha256") or binding.get("assignments_sha256") != randomization.get("assignments_sha256") or binding.get("selected_order_sha256") != randomization.get("selected_order_sha256"):
        raise V4AnalysisError("execution lock randomization hash chain is incomplete or mismatched")
    return {
        "execution_lock_path": lock_path.as_posix(),
        "execution_lock_sha256": lock_sha,
        "mock_rehearsal_path": mock_path.as_posix(),
        "mock_rehearsal_sha256": mock_sha.upper(),
        "randomization": selected,
        "implementation_sha256": expected_code_hashes,
    }


def event_interval(event: dict[str, Any], shared_analysis: Any) -> tuple[int, int, str]:
    """Use the frozen controller event proxy for each 30 ms condition window."""
    try:
        return shared_analysis.event_interval(event)
    except (KeyError, TypeError, ValueError) as exc:
        raise V4AnalysisError(f"invalid V4 source-condition interval: {exc}") from exc


def validate_frame_continuity(frames: list[Any]) -> None:
    if not frames:
        raise V4AnalysisError("capture contains no valid IQS frames")
    if frames[0].sample_index != 0:
        raise V4AnalysisError("the first valid V4 frame must have sample_index=0")
    for previous, current in zip(frames, frames[1:]):
        if current.sequence != ((previous.sequence + 1) & 0xFFFFFFFF):
            raise V4AnalysisError("IQS frame sequence is not continuous")
        if current.sample_index != previous.sample_index + previous.count:
            raise V4AnalysisError("IQS sample_index extents contain a gap or overlap")
        if previous.count <= 0:
            raise V4AnalysisError("IQS frame count must be positive")
    if frames[-1].count <= 0:
        raise V4AnalysisError("IQS frame count must be positive")


def sample_interval_ns(frame: Any, f0_ns: int, delay_ns: int, sample_period_ns: int) -> tuple[int, int]:
    """Map the frame's half-open sample extent; later host times are deliberately ignored."""
    start = f0_ns - delay_ns + frame.sample_index * sample_period_ns
    end = f0_ns - delay_ns + (frame.sample_index + frame.count) * sample_period_ns
    return start, end


def frame_window_stats(
    *,
    frames: list[Any],
    start_ns: int,
    end_ns: int,
    f0_ns: int,
    delay_ns: int,
    sample_period_ns: int,
) -> dict[str, Any]:
    selected = []
    for frame in frames:
        sample_start_ns, sample_end_ns = sample_interval_ns(
            frame, f0_ns, delay_ns, sample_period_ns
        )
        if sample_start_ns >= start_ns and sample_end_ns <= end_ns:
            selected.append(frame)
    if not selected:
        return {"frame_count": 0, "frame_sequences": [], "sample_indices": [], "sample_count": 0, "median_frame_power_code2": None}
    return {
        "frame_count": len(selected),
        "frame_sequences": [frame.sequence for frame in selected],
        "sample_indices": [frame.sample_index for frame in selected],
        "sample_count": sum(frame.count for frame in selected),
        "median_frame_power_code2": statistics.median(frame.mean_power_code2 for frame in selected),
        "mean_frame_power_code2": statistics.mean(frame.mean_power_code2 for frame in selected),
    }


def inconclusive_result(reason: str, *, integrity_errors: list[str] | None = None) -> dict[str, Any]:
    return {
        "disposition": "INCONCLUSIVE",
        "reason": reason,
        "integrity_errors": integrity_errors or [],
        "coverage": {"full_grid_pass": False, "minimum_complete_frames_per_condition_per_pair": 3, "points": []},
        "origin_search": {"eligible_origin_count": 0, "selected_delay_ms": None, "all_maximizing_delays_ms": []},
        "paired_results_at_selected_origin": [],
        "decision_checks": {"integrity_pass": False, "full_grid_coverage_pass": False, "five_pairs_valid": False},
    }


def maximizing_effect_gate(
    observed_best_lags_ms: list[float],
    observed_mean_by_lag: list[dict[str, Any]],
    thresholds: dict[str, Any],
) -> tuple[list[dict[str, Any]], bool, bool]:
    point_deltas_by_ns = {
        int(round(point["lag_ms"] * NS_PER_MS)): point["pair_deltas_db"]
        for point in observed_mean_by_lag
    }
    effects: list[dict[str, Any]] = []
    for delay_ms in observed_best_lags_ms:
        delay_ns = int(round(delay_ms * NS_PER_MS))
        deltas = point_deltas_by_ns.get(delay_ns)
        effects.append({
            "delay_ms": delay_ns / NS_PER_MS,
            "pair_deltas_db": deltas,
            "positive_pairs": sum(delta > 0 for delta in deltas) if deltas else None,
            "median_pair_delta_db": statistics.median(deltas) if deltas else None,
        })
    all_positive = bool(effects) and all(
        row["positive_pairs"] is not None and row["positive_pairs"] >= thresholds["positive_pair_deltas"]
        for row in effects
    )
    all_median = bool(effects) and all(
        row["median_pair_delta_db"] is not None and row["median_pair_delta_db"] >= thresholds["minimum_median_pair_delta_db"]
        for row in effects
    )
    return effects, all_positive, all_median


def analyze_sample_index_windows(
    *,
    frames: list[Any],
    pairs: list[dict[str, Any]],
    f0_ns: int,
    preregistration: dict[str, Any],
    capture_integrity_ok: bool = True,
    integrity_errors: list[str] | None = None,
) -> dict[str, Any]:
    """Run the fixed V4 origin search on sample-index extents and source windows."""
    plan = validate_v4_plan(preregistration)
    if not capture_integrity_ok:
        return inconclusive_result("IQS capture integrity gate failed; no source-association statistic is eligible.", integrity_errors=integrity_errors)
    try:
        validate_frame_continuity(frames)
        if f0_ns != frames[0].host_complete_ns:
            raise V4AnalysisError("F0 must be the first valid frame's host completion timestamp")
        if len(pairs) != 5:
            raise V4AnalysisError("V4 requires exactly five randomized source-condition pairs")
        events_by_pair: list[list[tuple[int, int, str]]] = []
        recorded_orders: list[tuple[str, str]] = []
        shared = _load_v3_analysis(Path(__file__).resolve().parents[1])
        for index, pair in enumerate(pairs, start=1):
            events = pair.get("events", [])
            order = tuple(pair.get("order", []))
            if pair.get("pair") != index or len(events) != 2 or len(order) != 2:
                raise V4AnalysisError(f"pair {index} is incomplete or out of order")
            if tuple(event.get("condition") for event in events) != order:
                raise V4AnalysisError(f"pair {index} order does not match its event list")
            if set(order) != {"OFF", "ON"}:
                raise V4AnalysisError(f"pair {index} must contain one OFF and one ON interval")
            event_rows = [event_interval(event, shared) for event in events]
            events_by_pair.append(event_rows)
            recorded_orders.append(order)
        observed_order = tuple(recorded_orders)
        on_off_count = sum(order == ("ON", "OFF") for order in observed_order)
        if on_off_count != 2 or observed_order not in shared.balanced_orders(5, 2):
            raise V4AnalysisError("V4 run order is not one of the ten balanced assignments")
    except V4AnalysisError as exc:
        return inconclusive_result(str(exc), integrity_errors=integrity_errors)

    windows_by_delay: dict[int, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    coverage_points: list[dict[str, Any]] = []
    for delay_ns in plan["grid_ns"]:
        per_pair: list[tuple[dict[str, Any], dict[str, Any]]] = []
        counts: list[int] = []
        for pair_events in events_by_pair:
            condition_stats = [
                frame_window_stats(
                    frames=frames,
                    start_ns=start_ns,
                    end_ns=end_ns,
                    f0_ns=f0_ns,
                    delay_ns=delay_ns,
                    sample_period_ns=plan["sample_period_ns"],
                )
                for start_ns, end_ns, _anchor in pair_events
            ]
            counts.extend(row["frame_count"] for row in condition_stats)
            per_pair.append((condition_stats[0], condition_stats[1]))
        point_pass = all(count >= plan["minimum_frames"] for count in counts) and len(counts) == 10
        coverage_points.append({
            "delay_ms": delay_ns / NS_PER_MS,
            "frame_counts_in_recorded_pair_order": counts,
            "pass": point_pass,
        })
        windows_by_delay[delay_ns] = per_pair

    full_grid_coverage = all(point["pass"] for point in coverage_points)
    try:
        search = shared.exact_randomization_search(
            windows_by_delay,
            plan["grid_ns"],
            observed_order,
            minimum_frames=plan["minimum_frames"],
            on_off_count=2,
        )
    except ValueError as exc:
        return inconclusive_result(f"V4 power/effect analysis could not be completed: {exc}")
    selected_delay_ns = (
        int(round(search["selected_lag_ms"] * NS_PER_MS))
        if search["selected_lag_ms"] is not None else None
    )
    pair_results: list[dict[str, Any]] = []
    selected_windows = windows_by_delay.get(selected_delay_ns, []) if selected_delay_ns is not None else []
    if selected_delay_ns is not None:
        for index, (first, second) in enumerate(selected_windows):
            order = observed_order[index]
            by_condition = {order[0]: first, order[1]: second}
            delta = search["selected_pair_deltas_db"][index] if search["selected_pair_deltas_db"] else None
            pair_results.append({
                "pair": index + 1,
                "recorded_order": list(order),
                "off_window": by_condition["OFF"],
                "on_window": by_condition["ON"],
                "delta_db": delta,
                "positive": delta > 0 if delta is not None else None,
            })

    observed_point_deltas = {
        int(round(point["lag_ms"] * NS_PER_MS)): point["pair_deltas_db"]
        for point in search["observed_mean_by_lag"]
    }
    per_pair_windows_by_delay = []
    for delay_ns in plan["grid_ns"]:
        point_pairs = []
        for index, (first, second) in enumerate(windows_by_delay[delay_ns]):
            order = observed_order[index]
            by_condition = {order[0]: first, order[1]: second}
            deltas_at_point = observed_point_deltas.get(delay_ns)
            delta = deltas_at_point[index] if deltas_at_point is not None else None
            point_pairs.append({
                "pair": index + 1,
                "recorded_order": list(order),
                "off_window": by_condition["OFF"],
                "on_window": by_condition["ON"],
                "delta_db": delta,
            })
        per_pair_windows_by_delay.append({
            "delay_ms": delay_ns / NS_PER_MS,
            "pairs": point_pairs,
        })

    maximizing_delays_ns = [int(round(ms * NS_PER_MS)) for ms in search["observed_best_lags_ms"]]
    start_ns, end_ns = plan["grid_ns"][0], plan["grid_ns"][-1]
    every_best_is_interior = bool(maximizing_delays_ns) and all(
        delay not in {start_ns, end_ns} for delay in maximizing_delays_ns
    )
    selected_deltas = search["selected_pair_deltas_db"]
    selected_positive_pairs = sum(delta > 0 for delta in selected_deltas)
    selected_median_effect = statistics.median(selected_deltas) if selected_deltas else None
    thresholds = plan["thresholds"]
    maximizing_effects, all_maximizers_pass_positive, all_maximizers_pass_median = maximizing_effect_gate(
        search["observed_best_lags_ms"], search["observed_mean_by_lag"], thresholds
    )
    checks = {
        "integrity_pass": True,
        "sample_index_continuity_pass": True,
        "five_pairs_valid": len(pair_results) == thresholds["valid_pairs"] and all(
            row["off_window"]["frame_count"] >= plan["minimum_frames"]
            and row["on_window"]["frame_count"] >= plan["minimum_frames"]
            for row in pair_results
        ),
        "full_grid_coverage_pass": full_grid_coverage,
        "minimum_positive_pairs_met_at_every_maximizing_origin": all_maximizers_pass_positive,
        "minimum_median_pair_delta_met_at_every_maximizing_origin": all_maximizers_pass_median,
        "max_statistic_p_met": search["lag_adjusted_exact_p"] is not None and search["lag_adjusted_exact_p"] <= thresholds["maximum_exact_lag_adjusted_p"],
        "every_maximizing_origin_is_interior": every_best_is_interior,
        "full_21_origin_grid_used": search["lag_grid_complete"] and search["eligible_lag_count"] == 21,
    }
    candidate = all(checks.values())
    return {
        "disposition": "EXPLORATORY_SOURCE_ASSOCIATION_LEAD" if candidate else "INCONCLUSIVE",
        "claim_scope": "Relative uncalibrated S3 native IQ sample-code power associated with the registered source windows only; no calibrated RF, spectral, sensitivity, or compliance claim.",
        "timing_model": {
            "axis": "sample_index only",
            "f0_host_frame_complete_ns": f0_ns,
            "mapping": "sample_time_ns(n) = F0 - D_ns + n * 8000; frame interval is half-open [start,end).",
            "sample_rate_hz_nominal": plan["sample_rate_hz"],
            "sample_period_ns_nominal": plan["sample_period_ns"],
            "later_host_complete_ns_used_for_membership": False,
            "delay_grid_ms": [delay / NS_PER_MS for delay in plan["grid_ns"]],
            "delay_grid_ns": plan["grid_ns"],
        },
        "coverage": {
            "minimum_complete_frames_per_condition_per_pair": plan["minimum_frames"],
            "full_grid_pass": full_grid_coverage,
            "points": coverage_points,
        },
        "origin_search": {
            "eligible_origin_count": search["eligible_lag_count"],
            "full_grid_evaluable": search["lag_grid_complete"],
            "selected_delay_ms": search["selected_lag_ms"],
            "all_maximizing_delays_ms": search["observed_best_lags_ms"],
            "boundary_maximum": not every_best_is_interior if maximizing_delays_ns else None,
            "observed_mean_delta_by_delay": search["observed_mean_by_lag"],
        },
        "paired_results_at_selected_origin": pair_results,
        "per_pair_windows_by_origin": per_pair_windows_by_delay,
        "maximizing_origin_effect_checks": maximizing_effects,
        "summary": {
            "mean_paired_delta_db": search["selected_mean_delta_db"],
            "selected_origin_median_paired_delta_db_descriptive": selected_median_effect,
            "selected_origin_positive_pairs_descriptive": selected_positive_pairs,
            "lag_adjusted_exact_p": search["lag_adjusted_exact_p"],
        },
        "exact_randomization": {
            "procedure": "Enumerate all ten balanced assignments with two ON-then-OFF pairs; repeat the complete 21-origin search for each assignment and compare permutation maxima with the observed maximum.",
            "observed_pair_order": [list(order) for order in observed_order],
            "permutation_maxima": search["permutation_maxima"],
            "p_value": search["lag_adjusted_exact_p"],
        },
        "decision_checks": checks,
        "integrity_errors": integrity_errors or [],
    }


def analyze_capture(
    *,
    run_receipt_path: Path,
    preregistration_path: Path,
    preflight_path: Path,
    post_source_status_path: Path,
    final_hardware_status_path: Path,
    output_json: Path,
) -> dict[str, Any]:
    """Analyze a completed receipt; failed gates are emitted as INCONCLUSIVE."""
    prereg = json.loads(preregistration_path.read_text(encoding="utf-8"))
    fixed = validate_v4_plan(prereg)
    run = json.loads(run_receipt_path.read_text(encoding="utf-8"))
    preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
    post_source = json.loads(post_source_status_path.read_text(encoding="utf-8"))
    final_hardware = json.loads(final_hardware_status_path.read_text(encoding="utf-8"))
    result: dict[str, Any]
    errors: list[str] = []
    admission_evidence: dict[str, Any] | None = None
    try:
        validate_frozen_status(prereg)
        frozen_prereg_hash = run.get("frozen_preregistration_sha256", run.get("preregistration_sha256"))
        if frozen_prereg_hash != sha256_file(preregistration_path):
            raise V4AnalysisError("run receipt does not bind to the exact frozen V4 preregistration hash")
        shared = _load_v3_analysis(Path(__file__).resolve().parents[1])
        source_off_gate = validate_source_off_receipt(prereg, fixed, shared)
        installation_gate = validate_installation_source_receipt(prereg, fixed)
        execution_gate = validate_execution_lock_and_mock(
            run=run,
            preregistration=prereg,
            preregistration_path=preregistration_path,
            run_receipt_path=run_receipt_path,
            fixed=fixed,
            source_off_gate=source_off_gate,
            installation_gate=installation_gate,
        )
        if run.get("preflight") != preflight_path.name or run.get("post_source_status") != post_source_status_path.name or run.get("final_hardware_status") != final_hardware_status_path.name:
            raise V4AnalysisError("analyzer sidecars do not match the run-receipt links")
        if any(path.resolve().parent != run_receipt_path.resolve().parent for path in (preflight_path, post_source_status_path, final_hardware_status_path)):
            raise V4AnalysisError("analyzer sidecars must come from the same run directory as the receipt")
        admission_evidence = {
            "source_off": source_off_gate,
            "installation_source": installation_gate,
            "execution_and_mock": execution_gate,
        }
        if run.get("result") != "PASS" or run.get("iqs_command") != EXPECTED_IQS_COMMAND:
            raise V4AnalysisError("run result or bounded IQS command differs from V4")
        if run.get("iqs_duration_ms") != 4500 or run.get("iqs_config_line") != EXPECTED_IQS_CONFIG:
            raise V4AnalysisError("IQS duration or configuration differs from V4")
        iqs_config = run.get("iqs", {}).get("config", {})
        expected_iqs_config = {
            "input_rate_hz": 16_000_000,
            "decimation": 128,
            "bits": 8,
            "shift": 7,
            "mode": 0,
            "center_mhz": 2412,
        }
        if run.get("iqs", {}).get("command") != EXPECTED_IQS_COMMAND or run.get("iqs", {}).get("duration_ms") != 4500:
            raise V4AnalysisError("nested IQS command/duration disagrees with V4")
        if any(iqs_config.get(key) != value for key, value in expected_iqs_config.items()):
            raise V4AnalysisError("nested IQS sample format or tuning differs from V4")
        validate_iqs_duration_and_extent(run.get("iqs", {}))
        device_receipt = run.get("iqs", {}).get("device_report", {})
        sample_extent = run.get("iqs", {}).get("sample_count")
        if run.get("source_start_writes") != 5 or run.get("potential_source_starts") != 5:
            raise V4AnalysisError("run receipt does not account for exactly five potential source starts")
        if preflight.get("result") != "PASS" or post_source.get("result") != "PASS" or final_hardware.get("result") != "PASS":
            raise V4AnalysisError("preflight, source postflight, or final hardware restoration gate failed")
        if post_source.get("radio_off") is not True or post_source.get("gate_off") is not True:
            raise V4AnalysisError("COM24 post-source status is not radio/gate off")
        if final_hardware.get("COM16_radio_uninitialized_off") is not True or final_hardware.get("COM24_radio_gate_off") is not True:
            raise V4AnalysisError("final COM16/COM24 safe-off restoration check failed")
        preflight_rx = preflight.get("COM16", {})
        preflight_tx = preflight.get("COM24", {})
        if preflight_rx.get("initial_safeinfo") != EXPECTED_SAFEINFO or preflight_rx.get("safeinfo_after_tune") != EXPECTED_SAFEINFO:
            raise V4AnalysisError("preflight did not verify the S3 safe-radio-off state before and after tuning")
        if any(preflight_tx.get(key) != value for key, value in {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18", "chip": "ESP8266EX",
            "ask": 63, "apwr_code": 32, "radio": "off",
        }.items()):
            raise V4AnalysisError("preflight source identity/profile differs from V4")
        if preflight_rx.get("artifact_sha256") != fixed["receiver_artifact_sha256"] or preflight_rx.get("revision") != "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty":
            raise V4AnalysisError("COM16 preflight does not bind the exact safe-RX image/revision")
        if preflight_tx.get("artifact_sha256") != fixed["source_artifact_sha256"] or preflight_tx.get("profile") != "LOW_POWER_ISM_2412":
            raise V4AnalysisError("COM24 preflight does not bind the exact fixed TX artifact/profile")
        if preflight_tx.get("gate") != {"active": 0, "gate": 0, "index": 0, "remaining_us": 0}:
            raise V4AnalysisError("preflight source gate is not off")
        receiver_identity = run.get("receiver_identity", {})
        if receiver_identity.get("profile") != "esp32s3" or "RX_IQS" not in receiver_identity.get("capabilities", []):
            raise V4AnalysisError("receiver identity/capabilities do not match the safe S3 IQS path")
        if receiver_identity.get("artifact_sha256") != fixed["receiver_artifact_sha256"] or receiver_identity.get("revision") != "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty":
            raise V4AnalysisError("receiver identity does not bind the pinned safe-RX image/revision")
        if receiver_identity.get("initial_safeinfo") != EXPECTED_SAFEINFO or receiver_identity.get("safeinfo_after_tune") != EXPECTED_SAFEINFO:
            raise V4AnalysisError("receiver did not remain radio-off through startup and tuning")
        source_identity = run.get("source_identity_before_iqs", {})
        expected_source = {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18", "chip": "ESP8266EX",
            "ask": 63, "apwr_code": 32, "radio": "off",
        }
        if any(source_identity.get(key) != value for key, value in expected_source.items()):
            raise V4AnalysisError("COM24 source identity or fixed source profile differs from V4")
        if source_identity.get("artifact_sha256") != fixed["source_artifact_sha256"] or source_identity.get("profile") != "LOW_POWER_ISM_2412":
            raise V4AnalysisError("COM24 source identity does not bind the exact fixed LOW_POWER_ISM_2412 artifact")
        if source_identity.get("gate") != {"active": 0, "gate": 0, "index": 0, "remaining_us": 0}:
            raise V4AnalysisError("COM24 did not begin with the source gate off")
        final_source = run.get("final_source_off", {})
        if final_source.get("radio") != "off" or final_source.get("gate") != source_identity.get("gate"):
            raise V4AnalysisError("run receipt does not end with a verified source-off state")
        iqs = run["iqs"]
        device = iqs["device_report"]
        if iqs.get("result") != "PASS" or iqs.get("errors") or iqs.get("rxidle") != "RXIDLE" or iqs.get("final_safeinfo") != EXPECTED_SAFEINFO:
            raise V4AnalysisError("IQS stream or safe radio-off teardown failed")
        if any(device.get(key) != 0 for key in ("status", "drops", "abandoned", "stopped_by_host")):
            raise V4AnalysisError("IQSEND reports status, dropped, abandoned, or host-stopped work")
        if device.get("frames") != iqs.get("frame_count") or len(iqs.get("frames", [])) != iqs.get("frame_count"):
            raise V4AnalysisError("IQS receipt frame counts disagree")
        raw_name = iqs.get("raw_stream")
        if not isinstance(raw_name, str) or Path(raw_name).name != raw_name:
            raise V4AnalysisError("run raw IQS filename is not local to the run directory")
        raw_path = run_receipt_path.parent / raw_name
        raw_hash = sha256_file(raw_path)
        if raw_hash != iqs.get("raw_stream_sha256"):
            raise V4AnalysisError("raw IQS SHA-256 differs from the run receipt")
        shared = _load_v3_analysis(Path(__file__).resolve().parents[1])
        frames = shared.parse_iqs_frames(raw_path.read_bytes(), iqs["frames"])
        if not frames or frames[0].sample_index != 0:
            raise V4AnalysisError("V4 requires the first valid frame to start at sample_index zero")
        if sum(frame.count for frame in frames) != iqs.get("sample_count"):
            raise V4AnalysisError("parsed IQS sample count differs from the run receipt")
        if len(run.get("pairs", [])) != 5:
            raise V4AnalysisError("V4 run receipt must contain five source-condition pairs")
        for pair_index, pair in enumerate(run["pairs"], start=1):
            if pair.get("pair") != pair_index or len(pair.get("events", [])) != 2 or pair.get("order") != [event.get("condition") for event in pair.get("events", [])]:
                raise V4AnalysisError("V4 pair/event records are incomplete or out of chronological order")
            if set(pair["order"]) != {"OFF", "ON"}:
                raise V4AnalysisError("each V4 pair must contain one OFF and one ON event")
            for event in pair.get("events", []):
                if event.get("condition") == "ON":
                    validate_condition_window_event(event)
                    shared.validate_on_event(event)
                elif event.get("condition") == "OFF":
                    validate_condition_window_event(event)
                else:
                    raise V4AnalysisError("run receipt contains an unknown source condition")
        result = analyze_sample_index_windows(
            frames=frames,
            pairs=run.get("pairs", []),
            f0_ns=frames[0].host_complete_ns,
            preregistration=prereg,
            capture_integrity_ok=True,
        )
        result["capture_integrity"] = {
            "result": iqs["result"],
            "frame_count": len(frames),
            "sample_count": sum(frame.count for frame in frames),
            "raw_iqs": raw_path.as_posix(),
            "raw_iqs_sha256": raw_hash,
            "device_report": device,
            "crc_sequence_index_flags_errors": 0,
        }
    except (KeyError, TypeError, ValueError, OSError, AttributeError, IndexError, UnicodeDecodeError) as exc:
        errors.append(str(exc))
        result = inconclusive_result(
            f"V4 capture input validation failed: {exc}",
            integrity_errors=errors,
        )
        result["capture_integrity"] = {"result": "FAIL_OR_UNVERIFIABLE", "errors": errors}

    result.update({
        "schema": ANALYSIS_SCHEMA,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "inputs": {
            "preregistration": preregistration_path.as_posix(),
            "preregistration_sha256": sha256_file(preregistration_path),
            "run_receipt": run_receipt_path.as_posix(),
            "run_receipt_sha256": sha256_file(run_receipt_path),
            "preflight": preflight_path.as_posix(),
            "preflight_sha256": sha256_file(preflight_path),
            "post_source_status": post_source_status_path.as_posix(),
            "post_source_status_sha256": sha256_file(post_source_status_path),
            "final_hardware_status": final_hardware_status_path.as_posix(),
            "final_hardware_status_sha256": sha256_file(final_hardware_status_path),
        },
        "note": "This analyzer performs computational reduction only. It makes no RF calibration, waveform, sensitivity, spectrum, or regulatory-compliance claim.",
    })
    if admission_evidence is not None:
        result["admission_evidence"] = admission_evidence
    if output_json.exists():
        raise V4AnalysisError(f"refusing to overwrite existing analysis artifact: {output_json}")
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-receipt", type=Path, required=True)
    parser.add_argument(
        "--preregistration",
        type=Path,
        default=Path(__file__).resolve().parents[1] / DEFAULT_PREREG_RELATIVE,
    )
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--post-source-status", type=Path, required=True)
    parser.add_argument("--final-hardware-status", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    args = parser.parse_args()
    result = analyze_capture(
        run_receipt_path=args.run_receipt,
        preregistration_path=args.preregistration,
        preflight_path=args.preflight,
        post_source_status_path=args.post_source_status,
        final_hardware_status_path=args.final_hardware_status,
        output_json=args.output_json,
    )
    print(json.dumps({
        "disposition": result["disposition"],
        "selected_delay_ms": result.get("origin_search", {}).get("selected_delay_ms"),
        "mean_paired_delta_db": result.get("summary", {}).get("mean_paired_delta_db"),
        "selected_origin_median_paired_delta_db_descriptive": result.get("summary", {}).get("selected_origin_median_paired_delta_db_descriptive"),
        "exact_p": result.get("summary", {}).get("lag_adjusted_exact_p"),
        "output_json": args.output_json.as_posix(),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
