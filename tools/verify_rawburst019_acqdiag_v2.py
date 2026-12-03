#!/usr/bin/env python3
"""Independent standard-library verifier for the RAW32 0.1.9 A/C screen.

This tool deliberately does not import the replay parser or primary analyzer.
It validates the preregistration/installation/run/analysis/restoration chain,
confines capture references to the run directory, decodes the lower-20 signed
A/B fields directly from RAW32 bytes, and independently reproduces the fixed
per-pair and per-receiver code-domain RMS screens. A PASS is not an RF, timing,
or calibration claim.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import zlib
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PLAN_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-preregistration/1"
RUN_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-run-order/1"
INSTALL_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-installation/1"
RESTORE_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-restoration/1"
ANALYSIS_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-analysis/1"
VERIFY_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-independent-verification/1"
SAMPLE_COUNT = 2048
CAPTURE_COUNT = 8
PAYLOAD_BYTES = SAMPLE_COUNT * 4
PREFILL_TEXT = "0x5AA"
RMS_FLOOR = 0.001
MIN_RATIO = 3.0
FLOAT_TOLERANCE = 2e-12
SHA256_RE = re.compile(r"^[0-9A-Fa-f]{64}$")
ALIASES = ("A", "B", "C")
RECEIVERS = ("A", "C")


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number is not accepted: {value}")


def _finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"non-finite JSON number is not accepted: {value}")
    return result


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key is not accepted: {key}")
        result[key] = value
    return result


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=_reject_constant,
        parse_float=_finite_float,
        object_pairs_hook=_unique_object,
    )
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _input_file(path: Path, *, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository: {path}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is not a file: {resolved}")
    return resolved


def _repo_file(value: str, *, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} path must be a non-empty repository-relative string")
    win = PureWindowsPath(value)
    posix = PurePosixPath(value.replace("\\", "/"))
    if win.is_absolute() or win.drive or posix.is_absolute() or ".." in posix.parts:
        raise ValueError(f"{label} path must stay relative to the repository: {value}")
    resolved = (ROOT / Path(*posix.parts)).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the repository: {value}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is not a file: {resolved}")
    return resolved


def _run_file(value: str, *, run_dir: Path, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} must be a non-empty run-relative string")
    normalized = value.replace("\\", "/")
    win = PureWindowsPath(value)
    rel = PurePosixPath(normalized)
    if (win.is_absolute() or win.drive or rel.is_absolute() or
            ".." in rel.parts or not rel.parts):
        raise ValueError(f"{label} must be a run-relative path without traversal: {value}")
    base = run_dir.resolve()
    resolved = (base / Path(*rel.parts)).resolve()
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"{label} escapes the run directory: {value}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is not a file: {resolved}")
    return resolved


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _hash(value: Any, *, label: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ValueError(f"{label} must be a 64-character SHA-256")
    return value.upper()


def _equal(observed: Any, expected: Any, label: str) -> None:
    if isinstance(expected, bool):
        valid_type = isinstance(observed, bool)
    elif isinstance(expected, int):
        valid_type = isinstance(observed, int) and not isinstance(observed, bool)
    elif isinstance(expected, float):
        valid_type = (isinstance(observed, (int, float)) and
                      not isinstance(observed, bool) and
                      math.isfinite(float(observed)))
    else:
        valid_type = type(observed) is type(expected)
    if not valid_type or observed != expected:
        raise ValueError(f"{label} differs: observed={observed!r}, expected={expected!r}")


def _close(observed: Any, expected: Any, label: str) -> None:
    for role, value in (("observed", observed), ("expected", expected)):
        if (not isinstance(value, (int, float)) or isinstance(value, bool) or
                not math.isfinite(float(value))):
            raise ValueError(f"{label} {role} value must be finite: {value!r}")
    if not math.isclose(float(observed), float(expected), rel_tol=FLOAT_TOLERANCE,
                        abs_tol=FLOAT_TOLERANCE):
        raise ValueError(f"{label} differs: observed={observed!r}, expected={expected!r}")


def _expected_schedule() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    pairs = (
        ("A-P1", "A", 1, "active-first"),
        ("C-P1", "C", 1, "off-first"),
        ("C-P2", "C", 2, "active-first"),
        ("A-P2", "A", 2, "off-first"),
    )
    for pair_id, alias, replicate, order in pairs:
        modes = ("bounded-active", "source-off") if order == "active-first" else (
            "source-off", "bounded-active")
        for mode in modes:
            rows.append({
                "sequence": len(rows) + 1,
                "pair_id": pair_id,
                "pair_order": order,
                "receiver_alias": alias,
                "replicate": replicate,
                "source_mode": mode,
                "receiver_pll_offset_units": 0,
                "source_pll_offset_units": 0,
                "channel": 1,
                "prefill": PREFILL_TEXT,
                "sample_count": SAMPLE_COUNT,
            })
    return rows


def _validate_schedule(value: Any, *, label: str) -> list[dict[str, Any]]:
    expected = _expected_schedule()
    if not isinstance(value, list) or len(value) != len(expected):
        raise ValueError(f"{label} must contain the exact eight-row A/C schedule")
    for index, expected_row in enumerate(expected):
        row = value[index]
        if not isinstance(row, dict):
            raise ValueError(f"{label} row {index + 1} must be an object")
        _equal(row, expected_row, f"{label} row {index + 1}")
    return expected


def _artifact(plan: dict[str, Any], name: str, *, expected_specimen: str | None = None
              ) -> tuple[Path, str, int]:
    entry = plan.get("artifacts", {}).get(name)
    if not isinstance(entry, dict):
        raise ValueError(f"plan is missing artifact {name}")
    path = _repo_file(entry.get("image_file"), label=f"{name} image")
    digest = _hash(entry.get("image_sha256"), label=f"{name} image SHA-256")
    size = entry.get("image_bytes")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise ValueError(f"{name} image_bytes must be a positive integer")
    if _sha256(path) != digest or path.stat().st_size != size:
        raise ValueError(f"{name} image does not match its frozen SHA-256/length")
    receipt_path = _repo_file(entry.get("receipt_file"), label=f"{name} build receipt")
    receipt_hash = _hash(entry.get("receipt_sha256"), label=f"{name} receipt SHA-256")
    if _sha256(receipt_path) != receipt_hash:
        raise ValueError(f"{name} build receipt SHA-256 differs from the plan")
    receipt = _json(receipt_path)
    if (receipt.get("result") != "PASS" or
            receipt.get("sha256", "").upper() != digest or
            receipt.get("bytes") != size):
        raise ValueError(f"{name} build receipt does not bind the exact image")
    recorded_image = receipt.get("image_file", receipt.get("firmware_file"))
    accepted_image_names = {path.name, entry["image_file"]}
    if (not isinstance(recorded_image, str) or
            recorded_image.replace("\\", "/") not in accepted_image_names):
        raise ValueError(f"{name} build receipt image path differs from the frozen image")
    if expected_specimen is not None and receipt.get("specimen") != expected_specimen:
        raise ValueError(f"{name} build receipt specimen differs")
    return path, digest, size


def _identities(plan: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    scope = plan.get("device_scope", {})
    ports = scope.get("selected_ports")
    identities = plan.get("usb_identity_sha256_by_alias")
    if not isinstance(ports, dict) or set(ports) != set(ALIASES):
        raise ValueError("plan must bind exactly the A/B/C port locators")
    if not isinstance(identities, dict) or set(identities) != set(ALIASES):
        raise ValueError("plan must bind exactly the A/B/C USB fingerprints")
    normalized_ports: dict[str, str] = {}
    normalized_ids: dict[str, str] = {}
    for alias in ALIASES:
        port = ports[alias]
        if not isinstance(port, str) or not port:
            raise ValueError(f"plan Board {alias} port must be non-empty")
        normalized_ports[alias] = port
        normalized_ids[alias] = _hash(identities[alias], label=f"Board {alias} identity")
    if len({port.casefold() for port in normalized_ports.values()}) != 3:
        raise ValueError("plan A/B/C ports must be distinct")
    if len(set(normalized_ids.values())) != 3:
        raise ValueError("plan A/B/C USB identities must be distinct")
    if (scope.get("esp32_s3_operation") is not False or
            scope.get("pico_or_esp8285_operation") is not False or
            scope.get("ports_are_locators") is not True):
        raise ValueError("plan scope must exclude S3/Pico and treat ports as locators")
    return normalized_ports, normalized_ids


def _verify_plan(plan: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], list[dict[str, Any]],
                                                    dict[str, str], dict[str, int]]:
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("unsupported v2 plan or plan is not a frozen NOT-RUN preregistration")
    ports, identities = _identities(plan)
    schedule = _validate_schedule(plan.get("schedule"), label="plan schedule")
    analysis = plan.get("fixed_analysis", {}).get("content", {})
    _equal(analysis.get("control_rms_floor"), RMS_FLOOR,
           "registered control RMS floor")
    _equal(analysis.get("minimum_active_to_off_rms_ratio"), MIN_RATIO,
           "registered active/off ratio threshold")

    profiles = plan.get("receiver_profiles_during_run")
    if not isinstance(profiles, dict) or set(profiles) != set(RECEIVERS):
        raise ValueError("plan must bind receiver profiles for exactly A and C")
    for alias in RECEIVERS:
        profile = profiles[alias]
        expected = {
            "firmware": "sdr8266-rawburst",
            "version": "0.1.9",
            "cpu_mhz": 80,
            "serial_baud": 115200,
            "serial_format": "8N1",
            "channel": 1,
            "sample_count": SAMPLE_COUNT,
            "prefill": PREFILL_TEXT,
            "receiver_pll_offset_units": 0,
            "capture_encoding": "raw32-le-u32",
        }
        if not isinstance(profile, dict):
            raise ValueError(f"Board {alias} receiver profile must be an object")
        if "board_alias" in profile:
            _equal(profile.get("board_alias"), alias,
                   f"Board {alias} receiver profile board_alias")
        for key, expected_value in expected.items():
            _equal(profile.get(key), expected_value, f"Board {alias} receiver profile {key}")
    source = plan.get("source_profile")
    if not isinstance(source, dict):
        raise ValueError("plan source_profile must be an object")
    expected_source = {
        "board_alias": "B",
        "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.18",
        "cpu_mhz": 80,
        "serial_baud": 115200,
        "channel": 1,
        "nominal_channel_center_mhz": 2412,
        "tone_k": 0,
        "apwr_code": 32,
        "ask_code": 63,
        "pll_offset_units": 0,
        "commanded_gate_pulse_ms": 30,
        "sdk_timer_gate_deadline_ms": 100,
        "duration_scope": (
            "firmware commands a 30 ms tone-gate pulse and advertises a 100 ms ESP8266 "
            "SDK timer callback as a software fallback; it is not a hardware-timed "
            "guarantee or an RF-duration measurement"),
        "maximum_bounded_events": 4,
        "start_disabled": True,
    }
    for key, expected_value in expected_source.items():
        _equal(source.get(key), expected_value, f"Board B source profile {key}")
    fixed_analysis = plan.get("fixed_analysis")
    if not isinstance(fixed_analysis, dict):
        raise ValueError("plan fixed_analysis must be an object")
    source_state = fixed_analysis.get("source_state_validation")
    if not isinstance(source_state, dict):
        raise ValueError("plan source_state_validation must be an object")
    expected_source_state = {
        "maximum_explicit_tx_events": 4,
        "commanded_gate_pulse_ms": 30,
        "sdk_timer_gate_deadline_ms": 100,
        "duration_scope": expected_source["duration_scope"],
        "minimum_host_estimated_go_admission_margin_us": 10_000,
    }
    for key, expected_value in expected_source_state.items():
        _equal(source_state.get(key), expected_value,
               f"source-state plan {key}")
    for key, alias in (("port_at_preflight", "B"),):
        _equal(source.get(key), ports[alias], f"Board B source {key}")
    _equal(_hash(source.get("usb_identity_sha256"), label="source identity"),
           identities["B"], "Board B source identity")

    image_hashes: dict[str, str] = {}
    image_sizes: dict[str, int] = {}
    for name, specimen in (
            ("rawburst019_target", "rx-rawburst-raw32-prepare-go-0.1.9"),
            ("restore_A", "rx-rawburst-0.1.3"),
            ("restore_C", "rx-rawburst-460800-0.1.5")):
        _, digest, size = _artifact(plan, name, expected_specimen=specimen)
        image_hashes[name], image_sizes[name] = digest, size
    return ports, identities, schedule, image_hashes, image_sizes


def _profile(status: dict[str, Any], *, alias: str, port: str, identity: str,
             version: str, target: bool, label: str) -> None:
    if not isinstance(status, dict):
        raise ValueError(f"{label} Board {alias} status must be an object")
    _equal(status.get("result"), "PASS", f"{label} Board {alias} result")
    _equal(status.get("port"), port, f"{label} Board {alias} port")
    _equal(_hash(status.get("usb_identity_sha256"), label=f"{label} Board {alias} identity"),
           identity, f"{label} Board {alias} identity")
    _equal(status.get("radio_off_verified"), True, f"{label} Board {alias} radio-off")
    expected_host_baud = 460800 if alias == "C" and not target else 115200
    if alias == "B" and status.get("host_baud") is None:
        # The fixed-TX status receipt schema omits the serial setting. Its
        # preflight and frozen source profile bind 115200; the status helper
        # uses its pinned DEFAULT_BAUD. Keep this limitation explicit below.
        pass
    else:
        _equal(status.get("host_baud"), expected_host_baud,
               f"{label} Board {alias} host baud")
    firmware = status.get("firmware")
    if not isinstance(firmware, dict):
        raise ValueError(f"{label} Board {alias} firmware status is missing")
    common = {"chip": "ESP8266EX", "flash_bytes": 4_194_304, "radio": "off"}
    if alias in RECEIVERS:
        if target:
            expected = {
                **common, "firmware": "sdr8266-rawburst", "version": "0.1.9",
                "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
                "rx_pll_offset_units": 0, "raw32_encoding": "raw32-le-u32",
                "raw32_prepare_go": True, "raw32_ready_lease_ms": 1500,
            }
        elif alias == "A":
            expected = {**common, "firmware": "sdr8266-rawburst", "version": "0.1.3",
                        "cpu_mhz": 80, "rx_pll_offset_units": 0}
        else:
            expected = {**common, "firmware": "sdr8266-rawburst", "version": "0.1.5",
                        "cpu_mhz": 160, "serial_baud": 460800,
                        "serial_format": "8N1", "rx_pll_offset_units": 0}
    else:
        expected = {
            **common, "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "cpu_mhz": 80, "channel": 0, "center_mhz": 0,
            "tx_pll_offset_units": 0, "apwr_code": 32, "ask": 63,
            "shutdown_checks_passed": True,
        }
    for key, value in expected.items():
        _equal(firmware.get(key), value, f"{label} Board {alias} firmware {key}")


def _verify_flash_step(step: dict[str, Any], *, alias: str, port: str,
                       identity: str, digest: str, size: int,
                       image_file: str, label: str) -> None:
    _equal(step.get("board_alias"), alias, f"{label} Board {alias} alias")
    _equal(step.get("port"), port, f"{label} Board {alias} port")
    _equal(_hash(step.get("usb_identity_sha256"), label=f"{label} Board {alias} identity"),
           identity, f"{label} Board {alias} identity")
    _equal(step.get("result"), "PASS", f"{label} Board {alias} step result")
    flash = step.get("flash")
    if not isinstance(flash, dict):
        raise ValueError(f"{label} Board {alias} is missing flash readback")
    _equal(flash.get("image_file"), image_file,
           f"{label} Board {alias} flash image path")
    for key, value in {
        "write_verify": "PASS",
        "image_sha256": digest,
        "readback_sha256": digest,
        "readback_bytes": size,
        "readback_sha256_check": "PASS",
    }.items():
        observed = flash.get(key)
        if key.endswith("sha256"):
            observed = _hash(observed, label=f"{label} Board {alias} flash {key}")
        _equal(observed, value, f"{label} Board {alias} flash {key}")


def _status_map(value: Any, *, ports: dict[str, str], identities: dict[str, str],
                targets: bool | dict[str, bool], label: str) -> None:
    if not isinstance(value, dict) or set(value) != set(ALIASES):
        raise ValueError(f"{label} must contain exactly A/B/C status rows")
    for alias in ALIASES:
        is_target = targets if isinstance(targets, bool) else targets[alias]
        _profile(value[alias], alias=alias, port=ports[alias], identity=identities[alias],
                 version="0.1.9" if is_target else "baseline", target=is_target, label=label)


def _verify_installation(installation: dict[str, Any], *, plan: dict[str, Any],
                         plan_hash: str, ports: dict[str, str],
                         identities: dict[str, str], image_hashes: dict[str, str],
                         image_sizes: dict[str, int]) -> None:
    if (installation.get("schema") != INSTALL_SCHEMA or installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != plan_hash or
            installation.get("installed_profiles_verified") is not True or
            installation.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation result/schema/plan binding does not pass")
    _equal(installation.get("ports"), ports, "installation port map")
    _equal(installation.get("usb_identity_sha256_by_alias"), identities,
           "installation USB identity map")
    _equal(installation.get("target_image_sha256"), image_hashes["rawburst019_target"],
           "installation target image SHA-256")
    _equal(installation.get("target_image_file"),
           plan["artifacts"]["rawburst019_target"]["image_file"],
           "installation target image file")
    _equal(installation.get("restore_image_sha256_by_alias"),
           {alias: image_hashes[f"restore_{alias}"] for alias in RECEIVERS},
           "installation restoration image hashes")
    _equal(installation.get("profiles_verified"), ["A", "C"],
           "installation verified receiver profiles")
    _equal(installation.get("installation_order"), ["A", "C"], "installation order")
    _status_map(installation.get("pre_install_status"), ports=ports, identities=identities,
                targets=False, label="pre-install status")
    _status_map(installation.get("final_safe_off_status"), ports=ports,
                identities=identities, targets={"A": True, "B": False, "C": True},
                label="post-install final safe-off")
    steps = installation.get("steps")
    if not isinstance(steps, list) or [row.get("board_alias") for row in steps] != ["A", "C"]:
        raise ValueError("installation must contain ordered exact A/C target writes")
    for step, alias in zip(steps, RECEIVERS):
        _verify_flash_step(step, alias=alias, port=ports[alias], identity=identities[alias],
                           digest=image_hashes["rawburst019_target"],
                           size=image_sizes["rawburst019_target"],
                           image_file=plan["artifacts"]["rawburst019_target"]["image_file"],
                           label="installation")
        _profile(step.get("post_install_status", {}), alias=alias, port=ports[alias],
                 identity=identities[alias], version="0.1.9", target=True,
                 label="post-install")


def _verify_restoration(restoration: dict[str, Any], *, plan: dict[str, Any], plan_hash: str,
                        installation_hash: str, run_hash: str,
                        ports: dict[str, str], identities: dict[str, str],
                        image_hashes: dict[str, str], image_sizes: dict[str, int]) -> None:
    if (restoration.get("schema") != RESTORE_SCHEMA or restoration.get("result") != "PASS" or
            restoration.get("restored_profile_verified_by_alias") != {"A": True, "C": True} or
            restoration.get("restored_profile_verified") is not True or
            restoration.get("all_devices_radio_off_verified") is not True or
            restoration.get("preregistration_sha256") != plan_hash or
            restoration.get("installation_checkpoint_sha256") != installation_hash or
            restoration.get("run_order_sha256") != run_hash):
        raise ValueError("restoration result/schema/hash chain does not pass")
    _equal(restoration.get("ports"), ports, "restoration port map")
    _equal(restoration.get("usb_identity_sha256_by_alias"), identities,
           "restoration USB identity map")
    _equal(restoration.get("restoration_order"), ["A", "C"], "restoration order")
    _status_map(restoration.get("final_safe_off_status"), ports=ports,
                identities=identities, targets=False, label="restoration final safe-off")
    steps = restoration.get("steps")
    if not isinstance(steps, list) or [row.get("board_alias") for row in steps] != ["A", "C"]:
        raise ValueError("restoration must contain ordered exact A/C image restores")
    for step, alias in zip(steps, RECEIVERS):
        artifact = "restore_A" if alias == "A" else "restore_C"
        _equal(step.get("image_file"), plan["artifacts"][artifact]["image_file"],
               f"restoration Board {alias} step image path")
        _equal(_hash(step.get("image_sha256"), label=f"restoration Board {alias} step image hash"),
               image_hashes[artifact], f"restoration Board {alias} step image hash")
        _verify_flash_step(step, alias=alias, port=ports[alias], identity=identities[alias],
                           digest=image_hashes[artifact], size=image_sizes[artifact],
                           image_file=plan["artifacts"][artifact]["image_file"],
                           label="restoration")
        _profile(step.get("post_restore_status", {}), alias=alias, port=ports[alias],
                 identity=identities[alias], version="baseline", target=False,
                 label="post-restoration")


def _signed10(value: int) -> int:
    field = value & 0x3FF
    return field - 1024 if field & 0x200 else field


def independent_metrics(payload: bytes) -> dict[str, Any]:
    """Decode 2,048 RAW32 words and derive the v2 mean/RMS statistics."""
    if len(payload) != PAYLOAD_BYTES:
        raise ValueError(f"payload length is {len(payload)}; expected {PAYLOAD_BYTES}")
    values: list[complex] = []
    for (word,) in struct.iter_unpack("<I", payload):
        a = _signed10(word & 0x3FF)
        b = _signed10((word >> 10) & 0x3FF)
        values.append(complex(a / 512.0, -b / 512.0))
    mean = sum(values, 0j) / SAMPLE_COUNT
    rms = math.sqrt(sum(abs(value - mean) ** 2 for value in values) / SAMPLE_COUNT)
    if not (math.isfinite(mean.real) and math.isfinite(mean.imag) and math.isfinite(rms)):
        raise ValueError("decoded code metrics are non-finite")
    return {
        "sample_count": SAMPLE_COUNT,
        "normalized_complex_mean": {"real": mean.real, "imag": mean.imag},
        "mean_removed_rms_normalized_code_units": rms,
        "low_ac_content_at_control_floor": rms <= RMS_FLOOR,
    }


def _verify_capture_sidecar(row: dict[str, Any], sidecar: dict[str, Any], *,
                            schedule: dict[str, Any], ports: dict[str, str],
                            identities: dict[str, str], payload: bytes,
                            payload_sha: str, sidecar_path_name: str,
                            payload_path_name: str) -> None:
    sequence = schedule["sequence"]
    alias = schedule["receiver_alias"]
    mode = schedule["source_mode"]
    source_off = mode == "source-off"
    # The schedule sequence labels the eight host-side run rows. RAW32's token
    # sequence is firmware-boot-local and is read from the captured sidecar.
    protocol_sequence = sidecar.get("capture_sequence")
    if (not isinstance(protocol_sequence, int) or isinstance(protocol_sequence, bool) or
            protocol_sequence <= 0):
        raise ValueError(f"capture {sequence} protocol sequence must be a positive integer")
    for value, expected, label in (
            (sidecar.get("result"), "PASS", "sidecar result"),
            (sidecar.get("channel"), 1, "sidecar channel"),
            (sidecar.get("sample_count"), SAMPLE_COUNT, "sidecar sample count"),
            (sidecar.get("received_sample_count"), SAMPLE_COUNT, "sidecar received sample count"),
            (sidecar.get("payload_bytes"), PAYLOAD_BYTES, "sidecar payload bytes"),
            (sidecar.get("payload_sha256", "").upper(), payload_sha, "sidecar payload hash"),
            (sidecar.get("source_off_control"), source_off, "sidecar source-off marker"),
            (sidecar.get("source_port_usb_identity_sha256"), identities["B"], "sidecar source fingerprint"),
            (sidecar.get("capture_port"), ports[alias], "sidecar receiver port"),
            (sidecar.get("capture_port_usb_identity_sha256"), identities[alias], "sidecar receiver fingerprint"),
            (sidecar.get("receiver_pll_offset_units_requested"), 0, "sidecar requested receiver offset"),
            (sidecar.get("source_pll_offset_units_requested"), 0, "sidecar requested source offset"),
            (sidecar.get("encoding"), "raw32-le-u32", "sidecar encoding"),
            (sidecar.get("serial_baud"), 115200, "sidecar serial baud"),
            (sidecar.get("serial_format"), "8N1", "sidecar serial format"),
            (sidecar.get("payload_file"), payload_path_name, "sidecar payload reference"),
            (sidecar.get("receipt_file"), sidecar_path_name, "sidecar receipt reference"),
    ):
        _equal(value, expected, f"capture {sequence} {label}")
    _equal(sidecar.get("claim_class"), "PHYSICAL-FINITE-RAWBURST",
           f"capture {sequence} claim class")
    device = sidecar.get("device")
    if not isinstance(device, dict):
        raise ValueError(f"capture {sequence} lacks receiver firmware identity")
    for key, value in {
        "chip": "ESP8266EX", "firmware": "sdr8266-rawburst", "version": "0.1.9",
        "cpu_mhz": 80, "flash_bytes": 4_194_304, "raw32_capable": True,
        "raw32_encoding": "raw32-le-u32", "raw32_prepare_go": True,
        "raw32_ready_lease_ms": 1500,
    }.items():
        _equal(device.get(key), value, f"capture {sequence} receiver {key}")

    crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    for key in ("payload_crc32_expected", "payload_crc32_actual"):
        _equal(str(sidecar.get(key, "")).upper(), crc, f"capture {sequence} {key}")
    _equal(sidecar.get("payload_crc32_algorithm"),
           "CRC-32/ISO-HDLC over all four little-endian bytes per sample word",
           f"capture {sequence} CRC algorithm")
    checks = sidecar.get("capture_end_checks", {})
    for key, value in {"changed": SAMPLE_COUNT, "guard": 0, "outside": 0, "radio_off": 1}.items():
        _equal(checks.get(key), value, f"capture {sequence} end check {key}")
    gates = sidecar.get("capture_integrity_gates", {})
    for key in ("firmware_success_path", "crc32_match", "exact_sample_count",
                "outside_buffer_zero", "guard_zero",
                "target_unwritten_and_overrun_error_gates_passed", "radio_off"):
        _equal(gates.get(key), True, f"capture {sequence} integrity gate {key}")
    prep = sidecar.get("raw32_prepare_go", {})
    ready = prep.get("ready", {})
    end = prep.get("end_wire_fields", {})
    _equal(prep.get("go_attempted"), True, f"capture {sequence} GO attempted")
    _equal(prep.get("go_write_complete"), True, f"capture {sequence} GO write")
    _equal(ready, sidecar.get("receiver_preparation"),
           f"capture {sequence} READY receipt duplication")
    for obj, expected in ((ready, {"result": "READY", "sequence": protocol_sequence,
                                  "sample_count": SAMPLE_COUNT, "prefill": "5AA",
                                  "prefill_readback_words": SAMPLE_COUNT,
                                  "prefill_readback_mismatches": 0}),
                          (end, {"seq": str(protocol_sequence), "changed": str(SAMPLE_COUNT),
                                 "prefill": "5AA", "prefill_words": str(SAMPLE_COUNT),
                                 "prefill_mismatches": "0", "guard": "0",
                                 "outside": "0", "radio_off": "1"})):
        for key, value in expected.items():
            _equal(obj.get(key), value, f"capture {sequence} READY/end {key}")
    _equal(prep.get("trailer_sequence"), protocol_sequence,
           f"capture {sequence} trailer sequence")
    ready_nonce = ready.get("nonce")
    if not isinstance(ready_nonce, str) or not re.fullmatch(r"[0-9A-F]{8}", ready_nonce):
        raise ValueError(f"capture {sequence} READY nonce is malformed")
    _equal(end.get("nonce"), ready_nonce, f"capture {sequence} token nonce")
    _equal(prep.get("trailer_nonce"), ready_nonce, f"capture {sequence} trailer nonce")
    _equal(sidecar.get("radio_state_after_capture"), "off", f"capture {sequence} receiver final radio")

    ready_wire = prep.get("ready_wire_fields", {})
    end_wire = prep.get("end_wire_fields", {})
    expected_prefill_crc = _prefill_crc32("5AA", protocol_sequence)
    for key, value in {
        "seq": str(protocol_sequence), "count": str(SAMPLE_COUNT), "nonce": ready_nonce,
        "prefill": "5AA", "lease_ms": "1500", "prefill_words": str(SAMPLE_COUNT),
        "prefill_mismatches": "0", "crc32": expected_prefill_crc,
    }.items():
        _equal(ready_wire.get(key), value, f"capture {sequence} READY wire {key}")
    for key, value in {
        "seq": str(protocol_sequence), "changed": str(SAMPLE_COUNT), "nonce": ready_nonce,
        "prefill": "5AA", "prefill_words": str(SAMPLE_COUNT),
        "prefill_mismatches": "0", "prefill_crc32": expected_prefill_crc,
        "guard": "0", "outside": "0", "radio_off": "1",
    }.items():
        _equal(end_wire.get(key), value, f"capture {sequence} END wire {key}")
    _equal(ready.get("lease_ms"), 1500, f"capture {sequence} READY lease")
    _equal(ready.get("prefill_crc32"), expected_prefill_crc,
           f"capture {sequence} READY prefill CRC")
    _equal(ready.get("prefill_crc32_host_expected"), expected_prefill_crc,
           f"capture {sequence} host prefill CRC")
    source_scope = prep.get("source_association_scope")
    if not isinstance(source_scope, str) or not source_scope.strip():
        raise ValueError(f"capture {sequence} lacks a declared source association scope")

    if source_off:
        state_gate = sidecar.get("source_state_gate", {})
        _equal(state_gate.get("result"), "PASS", f"capture {sequence} source-state gate")
        _equal(sidecar.get("source_rf_stimulus_commanded_by_capture_host"), False,
               f"capture {sequence} source-off commanded stimulus")
        off = sidecar.get("source_off_status", {})
        _equal(off.get("radio_off_verified"), True, f"capture {sequence} source-off status")
        for key in ("before_receiver_init", "after_receiver_prepare"):
            firmware = off.get(key, {})
            _equal(firmware.get("radio"), "off", f"capture {sequence} source off {key}")
        after = off.get("after_capture", {})
        _equal(after.get("result"), "PASS", f"capture {sequence} source-off after result")
        _equal(after.get("radio_off_verified"), True,
               f"capture {sequence} source-off after status")
        _equal(after.get("firmware", {}).get("radio"), "off",
               f"capture {sequence} source-off after firmware")
        source_control = sidecar.get("source_control")
        if source_control is not None:
            if not isinstance(source_control, dict):
                raise ValueError(f"capture {sequence} source-off control receipt is malformed")
            active_keys = {"start", "capture_gate_check", "capture_gate_go_admission", "finish"}
            if active_keys.intersection(source_control):
                raise ValueError(f"capture {sequence} source-off row contains active-source control")
    else:
        _equal(sidecar.get("source_rf_stimulus_commanded_by_capture_host"), True,
               f"capture {sequence} active stimulus marker")
        control = sidecar.get("source_control", {})
        start = control.get("start", {})
        gate = control.get("capture_gate_check", {})
        admission = control.get("capture_gate_go_admission", {})
        finish = control.get("finish", {})
        _equal(gate.get("pulse_duration_ms"), 30, f"capture {sequence} active duration")
        _equal(gate.get("tx_active_readback"), True, f"capture {sequence} TX active readback")
        _equal(gate.get("tone_gate_register_readback"), True,
               f"capture {sequence} tone gate readback")
        _equal(admission.get("result"), "PASS", f"capture {sequence} GO admission")
        estimate = admission.get("estimated_remaining_after_go_line_us")
        required = admission.get("required_remaining_after_go_line_us")
        if (not isinstance(estimate, int) or isinstance(estimate, bool) or
                not isinstance(required, int) or isinstance(required, bool) or
                required != 10_000 or estimate < required):
            raise ValueError(f"capture {sequence} active GO margin is not a PASS")
        start_ack = start.get("start_ack", "")
        if (not isinstance(start_ack, str) or
                any(field not in start_ack for field in (
                    "mode=rawburst-window", "pulse_ms=30", "sdk_timer_gate_deadline_ms=100",
                    "channel=1", "center_mhz=2412", "tone_k=0",
                    "ask=63", "apwr_code=32", "measured_rf_power=false"))):
            raise ValueError(f"capture {sequence} lacks an exact 30 ms start acknowledgement")
        _equal(start.get("source_pll_offset_units_requested"), 0,
               f"capture {sequence} source PLL offset")
        _equal(finish.get("shutdown_checks_passed"), True,
               f"capture {sequence} source shutdown checks")
        _equal(finish.get("pll_offset_center_restore_verified"), True,
               f"capture {sequence} source PLL center restoration")
        stop_ack = finish.get("stop_ack", "")
        if (not isinstance(stop_ack, str) or "TX_STOPPED" not in stop_ack or
                "reason=rawburst-window-complete" not in stop_ack or
                "tx_mode=rawburst-window" not in stop_ack):
            raise ValueError(f"capture {sequence} lacks normal TX_STOPPED completion acknowledgement")
        _equal(finish.get("final_firmware", {}).get("radio"), "off",
               f"capture {sequence} source final firmware radio")
        _equal(finish.get("final_firmware", {}).get("shutdown_checks_passed"), True,
               f"capture {sequence} source final shutdown checks")


def _verify_protocol_probes(value: Any) -> None:
    if not isinstance(value, dict):
        raise ValueError("run order lacks protocol safety probes")
    wrong = value.get("wrong_nonce_and_expired_lease", {})
    duplicate = value.get("duplicate_consumed_token", {})
    for key, row in (("wrong_nonce_and_expired_lease", wrong),
                     ("duplicate_consumed_token", duplicate)):
        _equal(row.get("result"), "PASS", f"protocol probe {key}")
        _equal(row.get("valid_go_sent"), False, f"protocol probe {key} valid GO")
        _equal(row.get("radio_off_verified"), True, f"protocol probe {key} radio-off")
    _equal(wrong.get("source_port_opened"), False,
           "wrong-nonce/expired-lease probe did not open the source port")
    for key in ("wrong_nonce_rejection", "expired_ready_rejection"):
        rejection = wrong.get(key, {})
        _equal(rejection.get("result"), "PASS", f"protocol probe {key}")
        response = rejection.get("response", "")
        if not isinstance(response, str) or not response.startswith(
                "ERR RAW32 GO token-or-lease radio_off=1"):
            raise ValueError(f"protocol probe {key} lacks an explicit fail-closed response")
    duplicate_response = duplicate.get("response", "")
    if not isinstance(duplicate_response, str) or not duplicate_response.startswith(
            "ERR RAW32 GO token-or-lease radio_off=1"):
        raise ValueError("duplicate-token probe lacks an explicit fail-closed response")


def _prefill_crc32(prefill: str, sequence: int) -> str:
    """Independently reproduce the firmware's 2,048-word sequence-bound CRC."""
    if prefill != "5AA" or not isinstance(sequence, int) or isinstance(sequence, bool) or sequence <= 0:
        raise ValueError("invalid preregistered prefill token or capture sequence")
    marker = (int(prefill, 16) << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))
    crc = 0
    for index in range(SAMPLE_COUNT):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return f"{crc & 0xFFFFFFFF:08X}"


def _metrics_match(primary: dict[str, Any], independent: dict[str, Any], *, sequence: int
                   ) -> float:
    if not isinstance(primary, dict):
        raise ValueError(f"analysis capture {sequence} metrics are missing")
    for key in ("sample_count", "low_ac_content_at_control_floor"):
        _equal(primary.get(key), independent[key], f"analysis capture {sequence} {key}")
    mean = primary.get("normalized_complex_mean", {})
    _close(mean.get("real"), independent["normalized_complex_mean"]["real"],
           f"analysis capture {sequence} mean real")
    _close(mean.get("imag"), independent["normalized_complex_mean"]["imag"],
           f"analysis capture {sequence} mean imag")
    _close(primary.get("mean_removed_rms_normalized_code_units"),
           independent["mean_removed_rms_normalized_code_units"],
           f"analysis capture {sequence} mean-removed RMS")
    return abs(float(primary["mean_removed_rms_normalized_code_units"]) -
               independent["mean_removed_rms_normalized_code_units"])


def _pair_screen(pair_id: str, alias: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) != 2:
        raise ValueError(f"pair {pair_id} does not have exactly two rows")
    active = next((row for row in rows if row["source_mode"] == "bounded-active"), None)
    off = next((row for row in rows if row["source_mode"] == "source-off"), None)
    if active is None or off is None or any(row["receiver_alias"] != alias for row in rows):
        raise ValueError(f"pair {pair_id} is not one same-receiver active/off pair")
    active_rms = active["metrics"]["mean_removed_rms_normalized_code_units"]
    off_rms = off["metrics"]["mean_removed_rms_normalized_code_units"]
    if off_rms <= RMS_FLOOR:
        ratio, result = None, "INCONCLUSIVE"
    else:
        ratio = active_rms / off_rms
        result = "PASS" if ratio >= MIN_RATIO else "FAIL"
    return {
        "pair_id": pair_id,
        "receiver_alias": alias,
        "active_rms_normalized_code_units": active_rms,
        "source_off_rms_normalized_code_units": off_rms,
        "control_rms_floor_normalized_code_units": RMS_FLOOR,
        "active_to_off_rms_ratio": ratio,
        "minimum_ratio": MIN_RATIO,
        "result": result,
        "scope": "paired commanded-source-state code-domain AC RMS screen",
    }


def _verify_analysis(analysis: dict[str, Any], *, plan_hash: str,
                     installation_hash: str, run_hash: str, restoration_hash: str,
                     independent_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if (analysis.get("schema") != ANALYSIS_SCHEMA or
            analysis.get("analysis_result") != "PASS" or
            analysis.get("preregistration_sha256") != plan_hash or
            analysis.get("installation_checkpoint_sha256") != installation_hash or
            analysis.get("run_order_sha256") != run_hash or
            analysis.get("restoration_sha256") != restoration_hash or
            analysis.get("capture_count") != CAPTURE_COUNT):
        raise ValueError("analysis schema/result/hash-chain/capture-count does not pass")
    summary_rows = analysis.get("captures")
    if not isinstance(summary_rows, list) or len(summary_rows) != 8:
        raise ValueError("analysis must retain eight capture metric summaries")
    max_diff = 0.0
    for index, independent in enumerate(independent_rows):
        summary = summary_rows[index]
        for key in ("sequence", "pair_id", "receiver_alias", "source_mode"):
            _equal(summary.get(key), independent[key],
                   f"analysis row {index + 1} {key}")
        max_diff = max(max_diff, _metrics_match(
            summary.get("metrics", {}), independent["metrics"],
            sequence=independent["sequence"]))

    grouped: dict[str, list[dict[str, Any]]] = {"A-P1": [], "A-P2": [],
                                                "C-P1": [], "C-P2": []}
    for row in independent_rows:
        grouped[row["pair_id"]].append(row)
    pair_rows = [
        _pair_screen("A-P1", "A", grouped["A-P1"]),
        _pair_screen("C-P1", "C", grouped["C-P1"]),
        _pair_screen("C-P2", "C", grouped["C-P2"]),
        _pair_screen("A-P2", "A", grouped["A-P2"]),
    ]
    _compare_pair_summaries(analysis.get("pair_results"), pair_rows)
    receiver_results: dict[str, dict[str, Any]] = {}
    primary_receivers = analysis.get("receiver_results")
    if not isinstance(primary_receivers, dict) or set(primary_receivers) != set(RECEIVERS):
        raise ValueError("analysis receiver summaries must contain exactly A and C")
    for alias in RECEIVERS:
        pairs = [row for row in pair_rows if row["receiver_alias"] == alias]
        results = [row["result"] for row in pairs]
        disposition = "FAIL" if "FAIL" in results else (
            "INCONCLUSIVE" if "INCONCLUSIVE" in results else "PASS")
        primary = primary_receivers[alias]
        _equal(primary.get("receiver_alias"), alias, f"analysis Board {alias} alias")
        _equal(primary.get("pair_count"), 2, f"analysis Board {alias} pair count")
        _equal(primary.get("result"), disposition, f"analysis Board {alias} disposition")
        _compare_pair_summaries(primary.get("pair_results"), pairs)
        receiver_results[alias] = {"pair_count": 2, "result": disposition}
    results = [row["result"] for row in receiver_results.values()]
    overall = "FAIL" if "FAIL" in results else (
        "INCONCLUSIVE" if "INCONCLUSIVE" in results else "PASS")
    _equal(analysis.get("scientific_disposition"), overall, "analysis overall disposition")
    _equal(analysis.get("no_cross_receiver_averaging"), True,
           "analysis no-cross-receiver-averaging marker")
    gates = analysis.get("gates", {})
    _equal(gates.get("acquisition_integrity"), "PASS",
           "analysis acquisition-integrity summary")
    _equal(gates.get("source_state_validation"), "PASS",
           "analysis source-state summary")
    _equal(gates.get("per_receiver_code_domain_screen"), overall,
           "analysis per-receiver gate summary")
    _equal(gates.get("overall_replication"), overall, "analysis replication summary")
    return pair_rows, {"scientific_disposition": overall,
                       "receiver_results": receiver_results,
                       "maximum_capture_rms_difference": max_diff}


def _compare_pair_summaries(observed: Any, expected: list[dict[str, Any]]) -> None:
    if not isinstance(observed, list) or len(observed) != len(expected):
        raise ValueError("analysis pair summary count differs from independent replay")
    for index, (row, target) in enumerate(zip(observed, expected), start=1):
        if not isinstance(row, dict):
            raise ValueError(f"analysis pair summary {index} must be an object")
        for key in ("pair_id", "receiver_alias", "control_rms_floor_normalized_code_units",
                    "minimum_ratio", "result"):
            _equal(row.get(key), target[key], f"analysis pair {index} {key}")
        for key in ("active_rms_normalized_code_units", "source_off_rms_normalized_code_units"):
            _close(row.get(key), target[key], f"analysis pair {index} {key}")
        if target["active_to_off_rms_ratio"] is None:
            _equal(row.get("active_to_off_rms_ratio"), None,
                   f"analysis pair {index} active/off ratio")
        else:
            _close(row.get("active_to_off_rms_ratio"), target["active_to_off_rms_ratio"],
                   f"analysis pair {index} active/off ratio")


def verify(run_order_path: Path, analysis_path: Path, preregistration_path: Path,
           installation_path: Path, restoration_path: Path) -> dict[str, Any]:
    run_order_path = _input_file(run_order_path, label="run order")
    analysis_path = _input_file(analysis_path, label="analysis")
    preregistration_path = _input_file(preregistration_path, label="preregistration")
    installation_path = _input_file(installation_path, label="installation checkpoint")
    restoration_path = _input_file(restoration_path, label="restoration")
    plan = _json(preregistration_path)
    installation = _json(installation_path)
    order = _json(run_order_path)
    analysis = _json(analysis_path)
    restoration = _json(restoration_path)
    plan_hash = _sha256(preregistration_path)
    installation_hash = _sha256(installation_path)
    run_hash = _sha256(run_order_path)
    analysis_hash = _sha256(analysis_path)
    restoration_hash = _sha256(restoration_path)
    ports, identities, schedule, image_hashes, image_sizes = _verify_plan(plan)

    outputs = plan.get("outputs", {})
    planned_paths = {
        "preregistration": preregistration_path,
        "installation_checkpoint": installation_path,
        "run_order": run_order_path,
        "analysis": analysis_path,
        "restoration_checkpoint": restoration_path,
    }
    for key, actual in planned_paths.items():
        relative = outputs.get(key)
        if not isinstance(relative, str) or (ROOT / relative).resolve() != actual.resolve():
            raise ValueError(f"{key} path differs from the frozen plan output map")

    if (order.get("schema") != RUN_SCHEMA or order.get("result") != "PASS" or
            order.get("failure") is not None or
            order.get("completed_sequence_count") != CAPTURE_COUNT or
            order.get("all_devices_radio_off_verified") is not True or
            order.get("preregistration_sha256") != plan_hash or
            order.get("installation_checkpoint_sha256") != installation_hash):
        raise ValueError("run-order result/schema/plan/install/final-off binding does not pass")
    _equal(order.get("ports"), ports, "run-order port map")
    _equal(order.get("usb_identity_sha256_by_alias"), identities,
           "run-order USB identity map")
    _equal(order.get("target_image_sha256"), image_hashes["rawburst019_target"],
           "run-order target image SHA-256")
    _equal(order.get("preregistration_file"), outputs["preregistration"],
           "run-order preregistration reference")
    _equal(order.get("installation_checkpoint_file"), outputs["installation_checkpoint"],
           "run-order installation reference")
    expected = _validate_schedule(order.get("expected_schedule"), label="run-order expected schedule")
    captures = order.get("captures")
    if not isinstance(captures, list) or len(captures) != CAPTURE_COUNT:
        raise ValueError("run-order must contain eight captures in schedule order")
    _equal(order.get("active_event_count"), 4, "run-order bounded source event count")
    _equal(order.get("active_event_count_scope"),
           "Completed bounded-active capture rows with passing source start/gate/stop and post-capture off receipts; not independent RF measurement.",
           "run-order bounded source event count scope")
    _equal(order.get("active_event_attempt_count"), 4,
           "run-order bounded source attempt count")
    _verify_protocol_probes(order.get("protocol_safety_probes"))
    _status_map(order.get("final_status"), ports=ports, identities=identities,
                targets={"A": True, "B": False, "C": True}, label="run final status")

    run_dir = run_order_path.parent
    independent_rows: list[dict[str, Any]] = []
    capture_nonces: set[str] = set()
    for index, (row, schedule_row) in enumerate(zip(captures, expected), start=1):
        if not isinstance(row, dict):
            raise ValueError(f"run-order capture {index} must be an object")
        for key, value in schedule_row.items():
            _equal(row.get(key), value, f"run-order capture {index} {key}")
        _equal(row.get("result"), "PASS", f"run-order capture {index} result")
        alias = schedule_row["receiver_alias"]
        for key, value in (
                ("receiver_port", ports[alias]),
                ("receiver_usb_identity_sha256", identities[alias]),
                ("source_alias", "B"), ("source_port", ports["B"]),
                ("source_usb_identity_sha256", identities["B"])):
            _equal(row.get(key), value, f"run-order capture {index} {key}")
        _profile(row.get("receiver_status_before", {}), alias=alias, port=ports[alias],
                 identity=identities[alias], version="0.1.9", target=True,
                 label=f"capture {index} receiver before")
        _profile(row.get("receiver_status_after", {}), alias=alias, port=ports[alias],
                 identity=identities[alias], version="0.1.9", target=True,
                 label=f"capture {index} receiver after")
        _profile(row.get("source_status_before", {}), alias="B", port=ports["B"],
                 identity=identities["B"], version="0.1.18", target=False,
                 label=f"capture {index} source before")
        _profile(row.get("source_status_after", {}), alias="B", port=ports["B"],
                 identity=identities["B"], version="0.1.18", target=False,
                 label=f"capture {index} source after")
        payload_path = _run_file(row.get("payload_file"), run_dir=run_dir,
                                 label=f"capture {index} payload")
        sidecar_path = _run_file(row.get("capture_receipt_file"), run_dir=run_dir,
                                 label=f"capture {index} sidecar")
        payload = payload_path.read_bytes()
        sidecar = _json(sidecar_path)
        payload_hash = _sha256(payload_path)
        sidecar_hash = _sha256(sidecar_path)
        _equal(_hash(row.get("payload_sha256"), label=f"capture {index} payload hash"),
               payload_hash, f"capture {index} payload hash")
        _equal(_hash(row.get("capture_receipt_sha256"), label=f"capture {index} sidecar hash"),
               sidecar_hash, f"capture {index} sidecar hash")
        _equal(row.get("capture_result"), sidecar, f"capture {index} embedded sidecar")
        _verify_capture_sidecar(
            row, sidecar, schedule=schedule_row, ports=ports, identities=identities,
            payload=payload, payload_sha=payload_hash,
            sidecar_path_name=sidecar_path.name, payload_path_name=payload_path.name)
        nonce = sidecar["raw32_prepare_go"]["ready"]["nonce"]
        if nonce in capture_nonces:
            raise ValueError(f"capture {index} reuses a RAW32 one-shot nonce")
        capture_nonces.add(nonce)
        metrics = independent_metrics(payload)
        independent_rows.append({
            "sequence": schedule_row["sequence"],
            "protocol_sequence": sidecar["capture_sequence"],
            "protocol_nonce": nonce,
            "pair_id": schedule_row["pair_id"],
            "receiver_alias": alias,
            "source_mode": schedule_row["source_mode"],
            "payload_file": row["payload_file"],
            "payload_sha256": payload_hash,
            "capture_receipt_file": row["capture_receipt_file"],
            "capture_receipt_sha256": sidecar_hash,
            "payload_crc32_iso_hdlc": f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}",
            "metrics": metrics,
        })

    pair_rows, analysis_summary = _verify_analysis(
        analysis, plan_hash=plan_hash, installation_hash=installation_hash,
        run_hash=run_hash, restoration_hash=restoration_hash,
        independent_rows=independent_rows)
    _verify_installation(installation, plan=plan, plan_hash=plan_hash, ports=ports,
                         identities=identities, image_hashes=image_hashes,
                         image_sizes=image_sizes)
    _verify_restoration(restoration, plan=plan, plan_hash=plan_hash,
                        installation_hash=installation_hash, run_hash=run_hash,
                        ports=ports, identities=identities, image_hashes=image_hashes,
                        image_sizes=image_sizes)
    return {
        "schema": VERIFY_SCHEMA,
        "result": "PASS",
        "verifier_source_file": Path(__file__).resolve().relative_to(ROOT).as_posix(),
        "verifier_source_sha256": _sha256(Path(__file__).resolve()),
        "planned_verifier_source_sha256": plan.get("implementation_file_sha256", {}).get(
            "tools/verify_rawburst019_acqdiag_v2.py"),
        "verification_notes": [
            "The run-order sequence labels host captures 1..8; each RAW32 protocol sequence is boot-local and is cross-checked against its READY, END, trailer, and independently recomputed prefill CRC fields.",
            "Board B TX status/ESTOP receipts do not encode host baud; the preflight and frozen source profile state 115200, and the shared TX control helper uses DEFAULT_BAUD=115200."
        ],
        "preregistration_sha256": plan_hash,
        "installation_sha256": installation_hash,
        "run_order_sha256": run_hash,
        "analysis_sha256": analysis_hash,
        "restoration_sha256": restoration_hash,
        "scientific_disposition": analysis_summary["scientific_disposition"],
        "gates": {
            "plan_schedule_and_identity": "PASS",
            "installation_exact_a_c_target_readback": "PASS",
            "all_eight_payload_sidecar_sha_crc_count_guard": "PASS",
            "independent_signed_lower20_replay": "PASS",
            "analysis_capture_and_pair_summaries": "PASS",
            "protocol_safety_and_source_off_active_stop": "PASS",
            "restoration_exact_a_c_image_readback": "PASS",
            "final_a_b_c_radio_off": "PASS",
        },
        "capture_results": independent_rows,
        "pair_results": pair_rows,
        "receiver_results": analysis_summary["receiver_results"],
        "maximum_capture_rms_difference_from_primary":
            analysis_summary["maximum_capture_rms_difference"],
        "interpretation_boundary": (
            "Independent byte, receipt, and code-domain arithmetic verification only; "
            "not independent RF detection, calibrated RF output, sample-clock calibration, "
            "or exact RF/capture overlap."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--restoration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.run_order, args.analysis, args.preregistration,
                        args.installation_checkpoint, args.restoration)
        output = args.output.resolve()
        output.relative_to(ROOT.resolve())
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                          encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
