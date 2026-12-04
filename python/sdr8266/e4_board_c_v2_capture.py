"""One-pass ESP8266 Board C v2 capture producer.

This adapter writes the frozen 36-row capture exactly once and keeps capture
integrity, source-state evidence, and radio/sample interpretation separate.
Physical calls require a frozen executable plan, matching preflight receipts,
three distinct positively selected ESP8266 endpoints, and an explicit operator
flag. A failed row is retained and stops the schedule; it is never retried.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Callable, Iterator, Mapping, Protocol

from . import e4_board_c_v2_identity as identity
from . import e4_board_c_v2_freeze as freeze
from . import e4_board_c_v2_live as live
from . import e4_board_c_v2_physical_replay as physical_replay
from . import e4_board_c_v2_replay_oracle as replay


_REPO_ROOT = Path(__file__).resolve().parents[2]
_EVIDENCE_ROOT = _REPO_ROOT / "evidence" / "physical" / "receiver-inference-002"
_CAPTURE_SCHEMA = "sdr8266-e4-board-c-v2-capture-incomplete-v1"
_DEVICE_STATE_SCHEMA = "sdr8266-e4-board-c-v2-device-state-v1"
_SIDECAR_SCHEMA = "sdr8266-e4-board-c-v2-capture-sidecar-v1"
_SOURCE_STATE_SCHEMA = "sdr8266-e4-board-c-v2-row-source-state-v1"
_BINDING_SCHEMA = "sdr8266-e4-board-c-v2-capture-binding-v1"
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
_ROW_ID_RE = re.compile(r"^e4c-b[0-9]{2}-p[0-2]-(?:on|off)$")
_ROLE_MAP = {"receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A"}
_ENVIRONMENT = {
    "antenna_center_spacing_cm_adjacent_stations": 31,
    "board_edge_gap_cm": 29,
    "antenna_trace_direction": "same direction on all three boards",
    "board_orientation": "facing down",
    "mounting_surface": "artexed gypsum board ceiling",
    "steel_curtain_rail": "approximately 20 cm below the boards",
    "nearby_power_cable": {
        "operator_report": "close and parallel to the boards; supplies a couple of amps",
        "clearance_cm": "not measured",
        "parallel_length_cm": "not measured",
        "current_spectrum": "not measured",
        "causal_interpretation": "none",
    },
}


class E4BoardCV2CaptureError(RuntimeError):
    """Plan, preflight, output, or one-row capture failure."""

    def __init__(self, message: str, *, physical_io_started: bool = False):
        super().__init__(message)
        self.physical_io_started = physical_io_started


class CaptureDeviceOps(Protocol):
    """Injected physical boundary. Unit tests provide fakes for all methods."""

    def verify_selected_endpoints(self) -> None: ...
    def idle_board_status(self, port: str) -> Mapping[str, Any]: ...
    def capture_active_row(self, planned: Mapping[str, Any], receiver_port: str,
                           source_port: str, output_prefix: Path) -> Mapping[str, Any]: ...
    def capture_off_row(self, planned: Mapping[str, Any], receiver_port: str,
                        source_port: str, output_prefix: Path) -> Mapping[str, Any]: ...
    def disarm_receiver(self, receiver_port: str) -> Mapping[str, Any]: ...


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def _strict_json(raw: bytes, label: str) -> dict[str, Any]:
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    if type(raw) is not bytes or not raw:
        raise E4BoardCV2CaptureError(f"{label} must be nonempty bytes")
    try:
        parsed = json.loads(
            raw.decode("utf-8", errors="strict"), object_pairs_hook=object_pairs,
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise E4BoardCV2CaptureError(f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(parsed, dict):
        raise E4BoardCV2CaptureError(f"{label} root must be an object")
    return parsed


def _read_runtime_receipts(
    plan: Mapping[str, Any], plan_hash: str, preflight_bytes: bytes,
    runtime_preflight_bytes: bytes, ports_by_board: Mapping[str, str],
) -> tuple[dict[str, Any], dict[str, Any], str]:
    receipts: list[dict[str, Any]] = []
    for phase, raw, profile_phase in (
        ("preflight", preflight_bytes, "original"),
        ("runtime_preflight", runtime_preflight_bytes, "session"),
    ):
        value = _strict_json(raw, phase + " device-state receipt")
        expected = {
            "schema": _DEVICE_STATE_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
            "phase": phase, "plan_sha256": plan_hash, "all_radios_off_verified": True,
        }
        if any(type(value.get(key)) is not type(wanted) or value.get(key) != wanted
               for key, wanted in expected.items()):
            raise E4BoardCV2CaptureError(f"{phase} receipt is not a PASS for this frozen plan")
        if value.get("ports_by_board") != dict(ports_by_board):
            raise E4BoardCV2CaptureError(f"{phase} receipt does not bind the selected A/B/C port map")
        boards = value.get("boards")
        if not isinstance(boards, dict) or set(boards) != set(replay.ROLES):
            raise E4BoardCV2CaptureError(f"{phase} receipt must identify A, B, and C exactly once")
        for alias in replay.ROLES:
            try:
                board = replay._state_info(
                    boards[alias], alias, plan["role_profiles"][alias][profile_phase],
                    f"{phase}.{alias}",
                )
                if alias == "Board B":
                    replay._tx_off(
                        board, plan["role_profiles"][alias][profile_phase]["version"],
                        f"{phase}.{alias}",
                    )
            except Exception as exc:
                raise E4BoardCV2CaptureError(
                    f"{phase} receipt failed exact image/profile/off checks"
                ) from exc
        replay._utc(value.get("created_utc"), phase + ".created_utc")
        receipts.append(value)
    pre, runtime = receipts
    if not replay._utc(pre["created_utc"], "preflight.created_utc") < replay._utc(
            runtime["created_utc"], "runtime_preflight.created_utc"):
        raise E4BoardCV2CaptureError("original and session preflight receipts are not time ordered")
    return pre, runtime, replay._compact_json_sha256(runtime)


def _verify_capture_source_identities(seed_receipt_bytes: bytes) -> str:
    """Rehash the complete reviewed operational source set before capture."""
    receipt = _strict_json(seed_receipt_bytes, "seed draw receipt")
    rows = receipt.get("required_source_identities")
    if not isinstance(rows, list):
        raise E4BoardCV2CaptureError("seed receipt lacks reviewed source identities")
    identities: dict[str, str] = {}
    for row in rows:
        if (not isinstance(row, Mapping) or set(row) != {"path", "sha256"}
                or not isinstance(row.get("path"), str)
                or not isinstance(row.get("sha256"), str)
                or not _SHA_RE.fullmatch(row["sha256"])
                or row["path"] in identities):
            raise E4BoardCV2CaptureError("seed receipt source identity list is malformed")
        identities[row["path"]] = row["sha256"]
    if set(identities) != set(freeze.REQUIRED_REVIEW_SOURCE_PATHS):
        raise E4BoardCV2CaptureError("seed receipt source inventory is stale or incomplete")
    try:
        live._verify_reviewed_source_bytes(identities)
    except Exception as exc:
        raise E4BoardCV2CaptureError("a reviewed physical-capture source changed after freeze") from exc
    return replay._compact_json_sha256(rows)


def _normalize_load_observations(
    load_state_at_start: str, load_state_by_block: Mapping[int, str] | None,
) -> dict[str, Any]:
    def text_value(value: Any, label: str) -> str:
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 160:
            raise E4BoardCV2CaptureError(f"{label} must be nonempty text of at most 160 characters")
        normalized = value.strip()
        return "unknown" if normalized.casefold() == "unknown" else normalized

    start = text_value(load_state_at_start, "load state at session start")
    supplied = {} if load_state_by_block is None else dict(load_state_by_block)
    normalized: dict[str, str] = {}
    for block in range(1, 7):
        value = supplied.get(block, "unknown")
        normalized[str(block)] = text_value(value, f"load state for block {block}")
    if any(type(block) is not int or block not in range(1, 7) for block in supplied):
        raise E4BoardCV2CaptureError("block load observations must use block numbers 1 through 6")
    switching: dict[str, str] = {}
    previous = start
    for block in range(1, 7):
        current = normalized[str(block)]
        if previous == "unknown" or current == "unknown":
            switching[str(block)] = "unknown"
        elif current == previous:
            switching[str(block)] = "no change observed"
        else:
            switching[str(block)] = f"state changed from {previous} to {current}"
        previous = current
    return {
        "method": "operator observation; unknown when state cannot be observed",
        "load_state_at_session_start": start,
        "load_state_by_block": normalized,
        "noted_switching_by_block": switching,
    }


def _validate_capture_location(evidence_root: str | Path, capture_dir: str | Path) -> tuple[Path, Path, str]:
    root = Path(evidence_root).resolve(strict=True)
    if not root.is_dir():
        raise E4BoardCV2CaptureError("evidence root must be an existing directory")
    raw = str(capture_dir)
    relative = Path(capture_dir)
    win = PureWindowsPath(raw)
    if (not raw or relative.is_absolute() or win.is_absolute() or win.drive
            or any(part in {"", ".", ".."} for part in relative.parts)):
        raise E4BoardCV2CaptureError("capture directory must be a safe relative evidence child")
    parent = root.joinpath(*relative.parts[:-1]) if len(relative.parts) > 1 else root
    try:
        resolved_parent = parent.resolve(strict=True)
        resolved_parent.relative_to(root)
    except (OSError, ValueError) as exc:
        raise E4BoardCV2CaptureError("capture directory parent is unavailable or escapes evidence root") from exc
    target = resolved_parent / relative.parts[-1]
    if target.exists():
        raise E4BoardCV2CaptureError("capture output directory already exists; refusing reuse")
    return root, target, PurePosixPath(*relative.parts).as_posix()


def _atomic_json(path: Path, value: Any, *, exclusive: bool = False) -> None:
    payload = _json_bytes(value)
    if exclusive:
        try:
            with path.open("xb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            raise E4BoardCV2CaptureError("new capture evidence file could not be written durably") from exc
        return
    temp = path.with_name(path.name + ".tmp")
    try:
        with temp.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise E4BoardCV2CaptureError("capture manifest update could not be written durably") from exc


def _file_ref(evidence_root: Path, path: Path) -> dict[str, str]:
    resolved = path.resolve(strict=True)
    try:
        relative = resolved.relative_to(evidence_root).as_posix()
    except ValueError as exc:
        raise E4BoardCV2CaptureError("capture artifact escaped the evidence root") from exc
    if "\\" in relative or PurePosixPath(relative).is_absolute():
        raise E4BoardCV2CaptureError("capture artifact path is not a relative POSIX path")
    return {"path": relative, "sha256": _sha256(resolved.read_bytes())}


def _capture_artifact_paths(
    prefix: Path, receipt: Mapping[str, Any],
) -> tuple[Path, Path, Path, Path, Path]:
    raw_path = prefix.with_name(prefix.name + ".e4u32")
    sidecar_path = prefix.with_name(prefix.name + ".capture.json")
    cf32_path = prefix.with_name(prefix.name + ".cf32")
    cf32_metadata_path = prefix.with_name(prefix.name + ".cf32.json")
    e4 = receipt.get("e4_series")
    if not isinstance(e4, Mapping) or not isinstance(e4.get("metadata_file"), str):
        raise E4BoardCV2CaptureError("RX capture receipt lacks an E4 metadata file")
    if e4["metadata_file"] != prefix.name + ".e4u32.json":
        raise E4BoardCV2CaptureError("RX capture receipt points outside the exact E4 row path")
    if (receipt.get("complex_file") != cf32_path.name
            or receipt.get("metadata_file") != cf32_metadata_path.name):
        raise E4BoardCV2CaptureError("RX capture receipt points outside the exact CF32 row paths")
    metadata_path = prefix.with_name(e4["metadata_file"])
    for path in (raw_path, sidecar_path, metadata_path, cf32_path, cf32_metadata_path):
        if not path.is_file():
            raise E4BoardCV2CaptureError("one or more required RX artifacts are missing")
    if len(raw_path.read_bytes()) != 4096:
        raise E4BoardCV2CaptureError("E4 raw file is not exactly 1024 little-endian uint32 values")
    if len(cf32_path.read_bytes()) != 4096 * 2 * 4:
        raise E4BoardCV2CaptureError("CF32 raw file is not exactly 4096 interleaved complex float32 samples")
    return raw_path, sidecar_path, metadata_path, cf32_path, cf32_metadata_path


def _validate_idle_status(value: Any, plan: Mapping[str, Any], label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise E4BoardCV2CaptureError(f"{label} Board A status is unavailable")
    profile = plan["role_profiles"]["Board A"]["session"]
    try:
        replay._status_time(dict(value), "Board A", plan, label)
    except Exception as exc:
        raise E4BoardCV2CaptureError(f"{label} Board A did not verify radio-off") from exc
    if value.get("query_baud") != profile["serial_baud"]:
        raise E4BoardCV2CaptureError(f"{label} Board A status baud differs from its frozen profile")
    return dict(value)


def _make_source_state(
    planned: Mapping[str, Any], plan_hash: str, outcome: Mapping[str, Any],
) -> dict[str, Any]:
    pre = outcome.get("pre_info")
    post = outcome.get("post_info")
    trace = outcome.get("command_trace")
    active = planned.get("role") == "active"
    control = outcome.get("transmission_control") if active else None
    pre_public = dict(pre) if isinstance(pre, Mapping) else None
    post_public = dict(post) if isinstance(post, Mapping) else None
    safe_trace = list(trace) if isinstance(trace, list) else []
    state: dict[str, Any] = {
        "schema": _SOURCE_STATE_SCHEMA, "claim_class": "PHYSICAL",
        "result": ("PASS" if pre_public is not None and post_public is not None
                   and isinstance(trace, list) else "FAIL"),
        "plan_sha256": plan_hash, "device_alias": "Board B",
        "capture_id": planned["capture_id"], "sequence": planned["sequence"],
        "role": planned["role"], "phase": "post_active" if active else "off_capture",
        "created_utc": _utc_now(), "pre_info": pre_public, "post_info": post_public,
        "command_trace": safe_trace,
        "tx_start_count": sum(1 for item in safe_trace if isinstance(item, str)
                              and item.upper().startswith("TX START ")),
        "start_command_sent": bool(control and control.get("start_command_sent") is True),
        "start_verified": bool(control and control.get("start_verified") is True),
        "frame_complete_verified": bool(control and control.get("frame_complete_verified") is True),
        "stop_verified": bool(control and control.get("stop_verified") is True) if active else False,
        "estop_command_sent": bool(control and control.get("estop_command_sent") is True),
        "frame_profile_id": planned["profile"] if active else None,
        "frame_hex": planned.get("expected_frame_hex") if active else None,
        "transmission_control": dict(control) if isinstance(control, Mapping) else None,
    }
    if not active and pre_public is not None and post_public is not None:
        try:
            replay._source_state_off(state["pre_info"], "source-off pre INFO")
            replay._source_state_off(state["post_info"], "source-off post INFO")
            state["stop_verified"] = True
        except Exception:
            state["result"] = "FAIL"
    try:
        if pre_public is None or post_public is None or not isinstance(trace, list):
            raise E4BoardCV2CaptureError("row lacks both source INFO readbacks or its command trace")
        replay._verify_source_state(state, planned, plan_hash)
    except Exception:
        state["result"] = "FAIL"
    return state


def _write_row_files(
    *, evidence_root: Path, prefix: Path, planned: Mapping[str, Any],
    plan_hash: str, schedule_hash: str, outcome: Mapping[str, Any],
    idle_pre: Mapping[str, Any], idle_post: Mapping[str, Any], started_utc: str,
) -> tuple[dict[str, Any] | None, str | None]:
    row_identity = {key: planned[key] for key in (
        "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
        "profile", "role", "active_first", "expected_frame_hex",
    )}
    source_state = _make_source_state(planned, plan_hash, outcome)
    source_state_path = prefix.with_name(prefix.name + ".source-state.json")
    _atomic_json(source_state_path, source_state, exclusive=True)
    record: dict[str, Any] = {
        **row_identity, "idle_board_pre_info": dict(idle_pre),
        "idle_board_post_info": dict(idle_post),
        "source_state": _file_ref(evidence_root, source_state_path),
    }
    receipt = outcome.get("capture_receipt")
    if not isinstance(receipt, Mapping):
        record["artifact_validation"] = {"result": "FAIL", "failure_code": "receiver_capture_receipt_missing"}
        return record, "receiver_capture_receipt_missing"
    try:
        raw_path, sidecar_path, metadata_path, cf32_path, cf32_metadata_path = _capture_artifact_paths(
            prefix, receipt,
        )
        fixed_receipt = {
            "claim_class": "PHYSICAL", "device_alias": "Board C", "channel": 1,
            "requested_samples": 4096, "received_samples": 4096,
            "sample_decimation": 16, "window_k": 11,
            "receiver_prepared_before_capture": True,
            "receiver_prepare_pll_offset_units": 0,
        }
        if any(receipt.get(key) != value for key, value in fixed_receipt.items()):
            raise E4BoardCV2CaptureError("RX receipt differs from the fixed Board C capture settings")
        firmware = receipt.get("firmware")
        expected_firmware = {
            "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
            "version": "0.1.10", "radio": "off",
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
            "rx_pll_offset_units": 0,
        }
        if not isinstance(firmware, Mapping) or any(
                firmware.get(key) != value for key, value in expected_firmware.items()):
            raise E4BoardCV2CaptureError("RX INFO does not match the pinned fixed-gain Board C profile")
        if receipt.get("result") != "PASS":
            raise E4BoardCV2CaptureError("RX capture receipt does not report a complete integrity PASS")
        e4_receipt = receipt.get("e4_series")
        if not isinstance(e4_receipt, Mapping):
            raise E4BoardCV2CaptureError("RX receipt lacks the E4 register series identity")
        raw_digest = _sha256(raw_path.read_bytes())
        metadata_digest = _sha256(metadata_path.read_bytes())
        cf32_digest = _sha256(cf32_path.read_bytes())
        cf32_metadata_digest = _sha256(cf32_metadata_path.read_bytes())
        if any((
            e4_receipt.get("raw_file") != raw_path.name,
            e4_receipt.get("raw_sha256") != raw_digest,
            e4_receipt.get("metadata_file") != metadata_path.name,
            e4_receipt.get("metadata_sha256") != metadata_digest,
            e4_receipt.get("sample_count") != 1024,
            e4_receipt.get("sample_stride") != 4,
            e4_receipt.get("paired_iq_file") not in {None, cf32_path.name},
            receipt.get("complex_sha256") != cf32_digest,
            receipt.get("metadata_sha256") != cf32_metadata_digest,
        )):
            raise E4BoardCV2CaptureError("RX receipt does not bind the finite E4 and CF32 files")
        metadata = _strict_json(metadata_path.read_bytes(), "RX E4 metadata")
        expected_metadata = {
            "format": "SDR8266-E4U32-v1", "endianness": "little",
            "register": "0x600005E4", "raw_file": raw_path.name,
            "raw_sha256": raw_digest, "sample_count": 1024,
            "iq_sample_stride": 4, "sample_decimation": 16,
            "estimator_window_k": 11, "paired_iq_file": cf32_path.name,
        }
        if any(metadata.get(key) != value for key, value in expected_metadata.items()):
            raise E4BoardCV2CaptureError("RX metadata does not match the raw E4 sample contract")
        cf32_metadata = _strict_json(cf32_metadata_path.read_bytes(), "RX CF32 metadata")
        expected_cf32_metadata = {
            "format": "complex-f32-le-interleaved-iq",
            "claim_class": "PHYSICAL", "device_alias": "Board C",
            "sample_count": 4096, "iq_order": "I,Q",
            "scale": "dimensionless linear; not calibrated RF amplitude",
            "capture_mode": "physical-rx-finite-iq-estimator",
            "estimator_channel": 1, "estimator_window_k": 11,
            "sample_decimation": 16, "requested_pll_offset_units": 0,
            "receiver_prepare_pll_offset_units": 0,
        }
        if any(cf32_metadata.get(key) != value for key, value in expected_cf32_metadata.items()):
            raise E4BoardCV2CaptureError("RX CF32 metadata differs from the fixed IQ_EST capture contract")
        cf32_rate = cf32_metadata.get("sample_rate_hz")
        e4_rate = e4_receipt.get("sample_rate_hz_derived")
        if (not isinstance(cf32_rate, (int, float)) or isinstance(cf32_rate, bool)
                or not 0 < float(cf32_rate) < float("inf")
                or not isinstance(e4_rate, (int, float)) or isinstance(e4_rate, bool)
                or abs(float(cf32_rate) / 4.0 - float(e4_rate))
                > max(1e-9, abs(float(e4_rate)) * 1e-9)):
            raise E4BoardCV2CaptureError("paired CF32 cadence does not match the fixed E4 stride")
        cf32_metadata["e4_holdout"] = {
            key: planned[key] for key in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                "profile", "role", "active_first", "expected_frame_hex",
            )
        }
        _atomic_json(cf32_metadata_path, cf32_metadata)
        cf32_metadata_digest = _sha256(cf32_metadata_path.read_bytes())
        sample_rate = e4_receipt.get("sample_rate_hz_derived")
        if (not isinstance(sample_rate, (int, float)) or isinstance(sample_rate, bool)
                or not 0 < float(sample_rate) < float("inf")):
            raise E4BoardCV2CaptureError("RX-derived cadence must be a positive finite number")
        sidecar = _strict_json(sidecar_path.read_bytes(), "RX capture sidecar")
        sidecar.update({
            "schema": _SIDECAR_SCHEMA, "claim_class": "PHYSICAL",
            "device_alias": "Board C", "channel": 1, "requested_samples": 4096,
            "received_samples": 4096, "sample_decimation": 16, "window_k": 11,
            "receiver_prepared_before_capture": True,
            "receiver_prepare_pll_offset_units": 0,
            "transmitter_state_verified_off": source_state["result"] == "PASS",
            "transmission_control": source_state.get("transmission_control"),
            "complex_file": cf32_path.name, "complex_sha256": cf32_digest,
            "metadata_file": cf32_metadata_path.name,
            "metadata_sha256": cf32_metadata_digest,
            "complex_metadata_file": cf32_metadata_path.name,
            "complex_metadata_sha256": cf32_metadata_digest,
            "e4_holdout": {key: planned[key] for key in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                "profile", "role", "active_first", "expected_frame_hex",
            )},
        })
        if sidecar.get("receiver_preparation") is None:
            raise E4BoardCV2CaptureError("RX fixed-gain receiver preparation is missing")
        _atomic_json(sidecar_path, sidecar)
        record.update({
            "raw": _file_ref(evidence_root, raw_path),
            "sidecar": _file_ref(evidence_root, sidecar_path),
            "metadata": _file_ref(evidence_root, metadata_path),
            "cf32": _file_ref(evidence_root, cf32_path),
            "cf32_metadata": _file_ref(evidence_root, cf32_metadata_path),
        })
        completed_utc = _utc_now()
        binding_path = prefix.with_name(prefix.name + ".capture-binding.json")
        binding = {
            "schema": _BINDING_SCHEMA, "claim_class": "PHYSICAL",
            "result": "PASS" if source_state["result"] == "PASS" else "FAIL",
            "plan_sha256": plan_hash, "schedule_sha256": schedule_hash,
            **row_identity, "receiver_alias": "Board C",
            "source_alias": "Board B", "idle_alias": "Board A",
            "started_utc": started_utc, "completed_utc": completed_utc,
            "raw": record["raw"], "sidecar": record["sidecar"],
            "metadata": record["metadata"], "cf32": record["cf32"],
            "cf32_metadata": record["cf32_metadata"],
            "source_state": record["source_state"],
        }
        _atomic_json(binding_path, binding, exclusive=True)
        record["binding"] = _file_ref(evidence_root, binding_path)
        record["artifact_validation"] = {"result": "PASS"}
        if source_state["result"] != "PASS" or sidecar.get("transmitter_state_verified_off") is not True:
            return record, "source_state_or_radio_off_gate_failed"
        if sidecar.get("result") != "PASS":
            return record, "receiver_capture_integrity_failed"
        if idle_pre.get("result") != "PASS" or idle_post.get("result") != "PASS":
            return record, "idle_board_radio_off_gate_failed"
        return record, None
    except Exception as exc:
        code = getattr(exc, "code", "row_artifact_validation_failed")
        record["artifact_validation"] = {"result": "FAIL", "failure_code": str(code)[:96]}
        return record, code


def run_e4_board_c_v2_capture(
    *, plan_bytes: bytes, seed_receipt_bytes: bytes,
    prepare_terminal_path: str,
    preflight_receipt_bytes: bytes,
    runtime_preflight_receipt_bytes: bytes, ports_by_board: Mapping[str, str],
    capture_dir: str | Path, evidence_root: str | Path = _EVIDENCE_ROOT,
    operator_confirmed_physical_capture: bool = False,
    device_ops: CaptureDeviceOps | None = None,
    load_state_at_start: str = "unknown",
    load_state_by_block: Mapping[int, str] | None = None,
) -> dict[str, Any]:
    """Capture once after source, READY-prepare and port-bound state admission."""
    if operator_confirmed_physical_capture is not True:
        raise E4BoardCV2CaptureError("physical capture requires explicit operator confirmation")
    if device_ops is None:
        raise E4BoardCV2CaptureError("physical capture requires an explicit device adapter")
    try:
        ports = identity._normalize_port_map(ports_by_board)
        plan, plan_hash, schedule_hash, _seed, seed_receipt_hash = physical_replay._validate_plan_and_seed(
            plan_bytes, seed_receipt_bytes,
        )
    except Exception as exc:
        raise E4BoardCV2CaptureError(
            "frozen plan, production seed receipt or explicit three-board port map is invalid",
        ) from exc
    if plan.get("roles") != {
        "receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A",
        "station_by_board": replay.STATIONS,
    }:
        raise E4BoardCV2CaptureError("capture requires exactly A-idle / B-source / C-receiver")
    source_manifest_hash = _verify_capture_source_identities(seed_receipt_bytes)
    prepare_admission = physical_replay.admit_e4_board_c_v2_prepare_receipt(
        plan_bytes=plan_bytes, seed_receipt_bytes=seed_receipt_bytes,
        ports_by_board=ports, evidence_root=evidence_root,
        prepare_terminal_path=prepare_terminal_path,
    )
    if (prepare_admission.get("result") != "PASS"
            or prepare_admission.get("plan_sha256") != plan_hash
            or prepare_admission.get("schedule_sha256") != schedule_hash
            or prepare_admission.get("seed_receipt_sha256") != seed_receipt_hash
            or prepare_admission.get("ports_by_board") != ports):
        raise E4BoardCV2CaptureError(
            "capture requires a READY prepare receipt and journal admitted for this seed, plan and port map",
        )
    _preflight, _runtime, runtime_hash = _read_runtime_receipts(
        plan, plan_hash, preflight_receipt_bytes, runtime_preflight_receipt_bytes, ports,
    )
    load_observations = _normalize_load_observations(load_state_at_start, load_state_by_block)
    evidence, output, relative_dir = _validate_capture_location(evidence_root, capture_dir)
    output.mkdir()
    manifest_path = output / "capture-manifest.incomplete.json"
    manifest: dict[str, Any] = {
        "schema": _CAPTURE_SCHEMA, "claim_class": "PHYSICAL",
        "result": "CAPTURE_IN_PROGRESS", "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash, "runtime_preflight_sha256": runtime_hash,
        "preflight_sha256": _sha256(preflight_receipt_bytes),
        "seed_receipt_sha256": seed_receipt_hash,
        "required_source_manifest_sha256": source_manifest_hash,
        "prepare_terminal_sha256": prepare_admission["prepare_terminal_sha256"],
        "prepare_journal_sha256": prepare_admission["prepare_journal_sha256"],
        "prepare_terminal_path": prepare_terminal_path,
        "ports_by_board": dict(ports),
        "roles": dict(_ROLE_MAP), "created_utc": _utc_now(),
        "environment": {**_ENVIRONMENT, **load_observations},
        "capture_started_utc": None, "capture_completed_utc": None,
        "planned_rows": len(plan["schedule"]), "completed_rows": 0, "retained_rows": 0,
        "capture_complete": False, "replay_ready": False,
        "restoration_status": "PENDING_EXTERNAL_RESTORE_AND_READBACK",
        "records": [], "failure": None,
    }
    _atomic_json(manifest_path, manifest, exclusive=True)
    failure: dict[str, Any] | None = None
    started_any: str | None = None
    physical_io_started = False
    try:
        physical_io_started = True
        device_ops.verify_selected_endpoints()
        for planned in plan["schedule"]:
            sequence, capture_id = planned.get("sequence"), planned.get("capture_id")
            if (type(sequence) is not int or not isinstance(capture_id, str)
                    or not _ROW_ID_RE.fullmatch(capture_id)):
                raise E4BoardCV2CaptureError("frozen schedule contains an unsafe capture identifier")
            row_started = _utc_now()
            if started_any is None:
                started_any = row_started
                manifest["capture_started_utc"] = row_started
            prefix = output / f"row-{sequence:02d}-{capture_id}"
            suffixes = (".partial.s26wire", ".s26wire", ".cf32", ".cf32.json",
                        ".e4u32", ".e4u32.json", ".capture.json",
                        ".source-state.json", ".capture-binding.json")
            if any(prefix.with_name(prefix.name + suffix).exists() for suffix in suffixes):
                raise E4BoardCV2CaptureError("row output exists; refusing artifact overwrite")
            idle_pre: dict[str, Any] | None = None
            idle_post: dict[str, Any] | None = None
            outcome: Mapping[str, Any] = {}
            row_failure: str | None = None
            try:
                physical_io_started = True
                device_ops.verify_selected_endpoints()
                idle_pre = _validate_idle_status(
                    device_ops.idle_board_status(ports["Board A"]), plan, capture_id + " idle pre",
                )
                if planned["role"] == "active":
                    outcome = device_ops.capture_active_row(
                        planned, ports["Board C"], ports["Board B"], prefix,
                    )
                else:
                    outcome = device_ops.capture_off_row(
                        planned, ports["Board C"], ports["Board B"], prefix,
                    )
            except Exception as exc:
                row_failure = getattr(exc, "code", "capture_operation_failed")
            finally:
                try:
                    device_ops.verify_selected_endpoints()
                    idle_post = _validate_idle_status(
                        device_ops.idle_board_status(ports["Board A"]), plan, capture_id + " idle post",
                    )
                except Exception:
                    row_failure = row_failure or "idle_board_post_status_failed"
            if not isinstance(outcome, Mapping):
                outcome = {}
            if idle_pre is None:
                idle_pre = {"result": "FAIL", "claim_class": "PHYSICAL",
                            "device_alias": "Board A", "action": "status",
                            "radio_off_verified": False, "created_utc": _utc_now()}
            if idle_post is None:
                idle_post = {"result": "FAIL", "claim_class": "PHYSICAL",
                             "device_alias": "Board A", "action": "status",
                             "radio_off_verified": False, "created_utc": _utc_now()}
            record, artifact_failure = _write_row_files(
                evidence_root=evidence, prefix=prefix, planned=planned,
                plan_hash=plan_hash, schedule_hash=schedule_hash, outcome=outcome,
                idle_pre=idle_pre, idle_post=idle_post, started_utc=row_started,
            )
            if record is not None:
                manifest["records"].append(record)
                manifest["retained_rows"] = len(manifest["records"])
            row_failure = row_failure or outcome.get("failure_code") or artifact_failure
            if row_failure:
                failure = {"sequence": sequence, "capture_id": capture_id,
                           "failure_code": str(row_failure)[:96]}
                manifest["failure"] = failure
                break
            manifest["completed_rows"] += 1
            _atomic_json(manifest_path, manifest)
        manifest["capture_completed_utc"] = _utc_now()
        if failure is None and manifest["completed_rows"] == len(plan["schedule"]):
            manifest["capture_complete"] = True
            manifest["result"] = "CAPTURE_COMPLETE_RESTORATION_PENDING"
        else:
            manifest["capture_complete"] = False
            manifest["result"] = "FAIL"
            manifest["failure"] = manifest.get("failure") or {"failure_code": "schedule_incomplete"}
    except Exception as exc:
        failure = {"failure_code": getattr(exc, "code", "capture_session_failed")}
        manifest["failure"] = failure
        manifest["result"] = "FAIL"
        manifest["capture_complete"] = False
        manifest["capture_completed_utc"] = _utc_now()
    finally:
        try:
            physical_io_started = True
            disarm = device_ops.disarm_receiver(ports["Board C"])
            manifest["receiver_disarm_result"] = (
                "PASS" if isinstance(disarm, Mapping) and disarm.get("result") == "PASS"
                and disarm.get("sdk_opmode_readback") == "off"
                and disarm.get("firmware", {}).get("radio") == "off" else "FAIL"
            )
        except Exception:
            manifest["receiver_disarm_result"] = "FAIL"
        if manifest.get("capture_complete") is True and manifest["receiver_disarm_result"] != "PASS":
            manifest["capture_complete"] = False
            manifest["result"] = "FAIL"
            manifest["failure"] = {"failure_code": "receiver_final_disarm_not_verified"}
        manifest["capture_completed_utc"] = manifest.get("capture_completed_utc") or _utc_now()
        manifest["capture_started_utc"] = manifest.get("capture_started_utc") or manifest["capture_completed_utc"]
        manifest["replay_ready"] = False
        manifest["physical_io_started"] = physical_io_started
        _atomic_json(manifest_path, manifest)
    return {**manifest, "manifest_path": manifest_path,
            "capture_relative_dir": relative_dir,
            "physical_io_started": physical_io_started}


class Esp8266BoardCV2CaptureOps:
    """Real, role-pinned adapter for bounded Board B ASK and Board C RX rows."""

    def __init__(self, ports_by_board: Mapping[str, str], *,
                 port_enumerator: Callable[[], Any] | None = None):
        from serial.tools import list_ports
        from .serialbench import _connect

        self.ports = identity._normalize_port_map(ports_by_board)
        self.port_enumerator = port_enumerator or list_ports.comports
        self._connect = _connect

    def verify_selected_endpoints(self) -> None:
        _descriptors, status = identity._enumerate_selected(self.ports, self.port_enumerator)
        if any(status[alias].get("enumeration_result") != "PASS"
               for alias in identity.BOARD_ORDER):
            raise E4BoardCV2CaptureError("selected ports are not the three verified CH340 endpoints")

    def _read_idle_info(self, port: str) -> dict[str, Any]:
        from .rawburst_capture import _request_rawburst_info

        self.verify_selected_endpoints()
        with self._connect(port, 115200, timeout=0.25) as ser:
            info = _request_rawburst_info(ser)
        if (info.get("chip") != "ESP8266EX"
                or info.get("firmware") != "sdr8266-rawburst"
                or info.get("version") != "0.1.3"
                or info.get("radio") != "off"):
            raise E4BoardCV2CaptureError("Board A failed exact rawburst 0.1.3 radio-off status")
        return identity._public_info(info)

    def idle_board_status(self, port: str) -> Mapping[str, Any]:
        info = self._read_idle_info(port)
        return {
            "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board A",
            "action": "status", "created_utc": _utc_now(), "query_baud": 115200,
            "firmware": info, "radio_off_verified": True,
        }

    @contextmanager
    def _source(self, port: str) -> Iterator[Any]:
        self.verify_selected_endpoints()
        with self._connect(port, 115200, timeout=0.25) as ser:
            yield ser

    @staticmethod
    def _new_control(planned: Mapping[str, Any], start_command: str) -> dict[str, Any]:
        frame = str(planned["expected_frame_hex"])
        profile = int(planned["profile"])
        return {
            "device_alias": "Board B", "firmware": None,
            "arm_command_sent": False, "arm_command": "TX ARM LOW_POWER_ISM_2412",
            "arm_response": None, "start_command_sent": False,
            "start_command": start_command, "start_response": None,
            "start_verified": False, "frame_stop_response": None,
            "estop_command_sent": False, "estop_response": None,
            "frame_complete_verified": False, "stop_verified": False,
            "final_info": None, "host_natural_stop_wait_timeout_s": None,
            "host_natural_stop_wait_elapsed_s": None,
            "configuration": {
                "channel": 1, "center_frequency_hz": 2_412_000_000,
                "tone_code": 0, "apwr_code": 32, "frame_modulation": "ASK",
                "ask_mark": 32, "ask_space": 63, "tone_gate": "enabled for both symbols",
                "space_is_attenuated_carrier": True, "frame_profile_id": profile,
                "frame_hex": frame, "symbol_rate_bps": 100.0 / 3.0,
                "frame_duration_s": 1.2, "hard_gate_deadline_ms": 1400,
                "absolute_rf_power_measured": False,
            },
        }

    def capture_off_row(self, planned: Mapping[str, Any], receiver_port: str,
                        source_port: str, output_prefix: Path) -> Mapping[str, Any]:
        from .rxwire import capture_rx
        from .txcontrol import _holdout_tx_is_off, _public_info, _read_tx_info

        result: dict[str, Any] = {
            "capture_receipt": None, "transmission_control": None,
            "command_trace": [], "pre_info": None, "post_info": None,
            "failure_code": None,
        }
        with self._source(source_port) as ser:
            try:
                pre = _public_info(_read_tx_info(ser))
                result["pre_info"] = pre
                result["command_trace"].append("INFO")
                if not _holdout_tx_is_off(pre):
                    self._estop_if_known_board_b(ser, pre, result["command_trace"])
                    raise E4BoardCV2CaptureError("Board B was not radio-off before source-off row")
                result["capture_receipt"] = capture_rx(
                    receiver_port, "Board C", channel=1, sample_count=4096,
                    window_k=11,
                    owned_source_label=(
                        "Board B fixed ASK transmitter freshly verified radio-off; "
                        "no TX ARM or START issued"
                    ),
                    output_prefix=output_prefix, timeout_s=8.0, prepare_receiver=True,
                    decimation=16, gain_profile="sp8esa-rf0-vga0",
                    pll_offset_units=0, capture_moments=False,
                )
            except Exception as exc:
                result["failure_code"] = getattr(exc, "code", "source_off_capture_failed")
            finally:
                try:
                    post = _public_info(_read_tx_info(ser))
                    result["post_info"] = post
                    result["command_trace"].append("INFO")
                    if not _holdout_tx_is_off(post):
                        result["failure_code"] = result["failure_code"] or "source_off_post_status_failed"
                except Exception:
                    result["failure_code"] = result["failure_code"] or "source_off_post_status_failed"
        return result

    @staticmethod
    def _estop_if_known_board_b(ser: Any, info: Mapping[str, Any],
                                command_trace: list[str],
                                control: dict[str, Any] | None = None) -> str | None:
        """Issue STOP-only recovery only for the positively identified B TX images."""
        from .txcontrol import _ESTOP_COMMAND, _read_line

        if (info.get("chip") != "ESP8266EX"
                or info.get("firmware") != "sdr8266-tx-fixed-2412"
                or info.get("version") not in {"0.1.16", "0.1.18"}):
            return None
        command_trace.append("TX ESTOP")
        if control is not None:
            control["estop_command_sent"] = True
        ser.reset_input_buffer()
        ser.write(_ESTOP_COMMAND)
        response = _read_line(ser, 2.0, "TX_STOPPED ")
        if control is not None:
            control["estop_response"] = response
        return response

    def capture_active_row(self, planned: Mapping[str, Any], receiver_port: str,
                           source_port: str, output_prefix: Path) -> Mapping[str, Any]:
        import time
        from .rxwire import capture_rx
        from .txcontrol import (
            _ARM_ACK, _ARM_COMMAND, _ESTOP_COMMAND, _frame_completion_passed,
            _holdout_tx_is_off, _public_info, _read_e4_natural_stop, _read_line,
            _read_tx_info, _select_ask_frame_tx_profile, _shutdown_fields_passed,
            _shutdown_response_passed, get_ask_frame_profile,
        )

        profile_id = int(planned["profile"])
        frame = get_ask_frame_profile(profile_id)
        if frame.hex() != planned.get("expected_frame_hex"):
            raise E4BoardCV2CaptureError("scheduled frame differs from the fixed TX profile")
        result: dict[str, Any] = {
            "capture_receipt": None, "transmission_control": None,
            "command_trace": [], "pre_info": None, "post_info": None,
            "failure_code": None,
        }
        with self._source(source_port) as ser:
            initial = _public_info(_read_tx_info(ser))
            trace = ["INFO"]
            tx_profile: Mapping[str, Any] | None = None
            control: dict[str, Any] | None = None
            start_command_at: float | None = None
            start_ack_at: float | None = None

            def start_after_rx_request() -> None:
                nonlocal start_command_at, start_ack_at
                time.sleep(0.250)
                info = _public_info(_read_tx_info(ser))
                if not _holdout_tx_is_off(info):
                    self._estop_if_known_board_b(ser, info, trace, control)
                    raise E4BoardCV2CaptureError("Board B was not radio-off immediately before ARM")
                if tx_profile is None or control is None:
                    raise E4BoardCV2CaptureError("fixed ASK source profile was not admitted")
                control["firmware"] = info
                result["pre_info"] = info
                ser.reset_input_buffer()
                control["arm_command_sent"] = True
                trace.append("TX ARM LOW_POWER_ISM_2412")
                ser.write(_ARM_COMMAND)
                arm = _read_line(ser, 3.0, "TX_ARMED ")
                control["arm_response"] = arm
                if arm != _ARM_ACK:
                    raise E4BoardCV2CaptureError("Board B ARM acknowledgment differs from the fixed profile")
                control["start_command_sent"] = True
                trace.append(control["start_command"])
                start_command_at = time.monotonic()
                ser.write(tx_profile["start_command"])
                start = _read_line(ser, 2.0, "TX_STARTING ")
                control["start_response"] = start
                if not (start.startswith(tx_profile["start_prefix"])
                        and start.endswith(" measured_rf_power=false")):
                    raise E4BoardCV2CaptureError("Board B START acknowledgment differs from the fixed frame")
                control["start_verified"] = True
                start_ack_at = time.monotonic()

            try:
                if not _holdout_tx_is_off(initial):
                    self._estop_if_known_board_b(ser, initial, trace)
                    raise E4BoardCV2CaptureError("Board B was not radio-off before active capture")
                tx_profile = _select_ask_frame_tx_profile(initial, profile_id, frame)
                start_command = tx_profile["start_command"].decode("ascii").strip()
                control = self._new_control(planned, start_command)
                result["capture_receipt"] = capture_rx(
                    receiver_port, "Board C", channel=1, sample_count=4096,
                    window_k=11,
                    owned_source_label=(
                        f"Board B fixed 2412 MHz ASK profile {profile_id} frame {frame.hex()}; "
                        "one bounded 1.2 s frame; owner-authorized 2.4 GHz ISM experiment"
                    ),
                    output_prefix=output_prefix, timeout_s=8.0, prepare_receiver=True,
                    after_capture_request=start_after_rx_request,
                    decimation=16, gain_profile="sp8esa-rf0-vga0",
                    pll_offset_units=0, capture_moments=False,
                )
            except Exception as exc:
                result["failure_code"] = getattr(exc, "code", "active_capture_failed")
            finally:
                if control is not None and control["arm_command_sent"]:
                    try:
                        stop, wait_timeout, wait_elapsed = _read_e4_natural_stop(
                            ser,
                            tx_start_verified_monotonic_s=start_ack_at,
                            tx_start_command_sent_monotonic_s=start_command_at,
                        )
                        control["host_natural_stop_wait_timeout_s"] = wait_timeout
                        control["host_natural_stop_wait_elapsed_s"] = wait_elapsed
                        control["frame_stop_response"] = stop
                        trace.append("RX " + stop)
                        control["frame_complete_verified"] = _frame_completion_passed(
                            stop, "fixed-ask-frame", profile_id,
                        )
                        if not (_shutdown_fields_passed(stop)
                                and control["frame_complete_verified"]):
                            control["estop_command_sent"] = True
                            trace.append("TX ESTOP")
                            ser.reset_input_buffer()
                            ser.write(_ESTOP_COMMAND)
                            control["estop_response"] = _read_line(ser, 2.0, "TX_STOPPED ")
                    except Exception:
                        result["failure_code"] = result["failure_code"] or "source_stop_unverified"
                        if not control["estop_command_sent"]:
                            control["estop_command_sent"] = True
                            trace.append("TX ESTOP")
                            try:
                                ser.reset_input_buffer()
                                ser.write(_ESTOP_COMMAND)
                                control["estop_response"] = _read_line(ser, 2.0, "TX_STOPPED ")
                            except Exception:
                                control["estop_response"] = None
                try:
                    final = _public_info(_read_tx_info(ser))
                    if control is not None:
                        control["final_info"] = final
                    result["post_info"] = final
                    trace.append("INFO")
                    if control is not None:
                        natural_stop = bool(
                            control["frame_complete_verified"]
                            and control["estop_command_sent"] is False
                            and control["frame_stop_response"]
                            and _shutdown_fields_passed(control["frame_stop_response"])
                        )
                        estop_stop = bool(
                            control["estop_command_sent"] and control["estop_response"]
                            and _shutdown_response_passed(control["estop_response"])
                        )
                        control["stop_verified"] = bool(
                            (natural_stop or estop_stop) and _holdout_tx_is_off(final)
                        )
                    if not _holdout_tx_is_off(final):
                        result["failure_code"] = result["failure_code"] or "source_final_off_status_failed"
                except Exception:
                    result["failure_code"] = result["failure_code"] or "source_final_info_failed"

            result["pre_info"] = result.get("pre_info") or (
                control.get("firmware") if control is not None else None
            ) or initial
            result["transmission_control"] = control
            result["command_trace"] = trace
        return result

    def disarm_receiver(self, receiver_port: str) -> Mapping[str, Any]:
        from .rxwire import disarm_rx

        self.verify_selected_endpoints()
        return disarm_rx(receiver_port)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the frozen Board C v2 capture schedule")
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--seed-receipt", required=True, type=Path,
                        help="production OS-CSPRNG receipt paired with --plan")
    parser.add_argument("--prepare-terminal", required=True,
                        help="READY prepare-terminal path relative to the physical evidence root")
    parser.add_argument("--preflight", required=True, type=Path)
    parser.add_argument("--runtime-preflight", required=True, type=Path)
    parser.add_argument("--capture-dir", required=True,
                        help="new relative child beneath evidence/physical/receiver-inference-002")
    parser.add_argument("--board-a-port", required=True)
    parser.add_argument("--board-b-port", required=True)
    parser.add_argument("--board-c-port", required=True)
    parser.add_argument("--load-state-at-start", default="unknown",
                        help="operator-observed load state, or 'unknown'")
    parser.add_argument("--block-load-state", action="append", default=[], metavar="BLOCK=STATE",
                        help="operator-observed load state for a block 1..6; repeat as needed")
    parser.add_argument("--execute-physical-capture", action="store_true",
                        help="explicitly authorize the frozen physical capture session")
    return parser


def _parse_block_load_state_args(values: list[str]) -> dict[int, str]:
    result: dict[int, str] = {}
    for item in values:
        block_text, separator, state_text = item.partition("=")
        if not separator or not block_text.isdecimal() or not state_text.strip():
            raise E4BoardCV2CaptureError("--block-load-state must use BLOCK=STATE")
        block = int(block_text)
        if block not in range(1, 7) or block in result:
            raise E4BoardCV2CaptureError("--block-load-state must name each block 1..6 at most once")
        result[block] = state_text.strip()
    return result


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    port_map = {"Board A": args.board_a_port, "Board B": args.board_b_port,
                "Board C": args.board_c_port}
    try:
        plan_bytes = args.plan.read_bytes()
        seed_receipt_bytes = args.seed_receipt.read_bytes()
        preflight_receipt_bytes = args.preflight.read_bytes()
        runtime_preflight_receipt_bytes = args.runtime_preflight.read_bytes()
        block_load_states = _parse_block_load_state_args(args.block_load_state)
    except Exception as exc:
        print(json.dumps({
            "schema": _CAPTURE_SCHEMA, "result": "BLOCKED",
            "failure_type": type(exc).__name__, "physical_io_started": False,
        }, indent=2, sort_keys=True))
        return 2
    try:
        result = run_e4_board_c_v2_capture(
            plan_bytes=plan_bytes, seed_receipt_bytes=seed_receipt_bytes,
            prepare_terminal_path=args.prepare_terminal,
            preflight_receipt_bytes=preflight_receipt_bytes,
            runtime_preflight_receipt_bytes=runtime_preflight_receipt_bytes,
            ports_by_board=port_map, capture_dir=args.capture_dir,
            operator_confirmed_physical_capture=args.execute_physical_capture,
            device_ops=Esp8266BoardCV2CaptureOps(port_map),
            load_state_at_start=args.load_state_at_start,
            load_state_by_block=block_load_states,
        )
    except Exception as exc:
        print(json.dumps({
            "schema": _CAPTURE_SCHEMA, "result": "BLOCKED",
            "failure_type": type(exc).__name__,
            "physical_io_started": getattr(exc, "physical_io_started", None),
        }, indent=2, sort_keys=True))
        return 2
    serializable = dict(result)
    serializable["manifest_path"] = str(serializable["manifest_path"])
    print(json.dumps(serializable, indent=2, sort_keys=True, allow_nan=False))
    return 0 if result.get("capture_complete") is True else 2


if __name__ == "__main__":  # pragma: no cover - CLI wrapper
    raise SystemExit(main())
