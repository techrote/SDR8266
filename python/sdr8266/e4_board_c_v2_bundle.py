"""Fail-closed offline binding for a completed Board C v2 evidence bundle.

The byte-only physical replay remains the authority for prepare/restore
journal structure. This module materializes only the four caller-supplied
terminal/journal files in a fresh temporary directory and invokes that replay
itself; a caller-provided PASS report is never accepted as proof.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Mapping


BINDING_SCHEMA = "sdr8266-e4-board-c-v2-completed-physical-bundle-v1"
_PHASES = ("preflight", "runtime_preflight", "postrun")


class E4BoardCV2BundleError(ValueError):
    """The supplied physical and capture evidence is not one completed bundle."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _compact_sha256(value: Any) -> str:
    raw = json.dumps(value, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf-8")
    return _sha256(raw)


def _safe_relative_path(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise E4BoardCV2BundleError(f"{label} must be a normalized relative POSIX path")
    path = PurePosixPath(value)
    if (path.is_absolute() or path.as_posix() != value
            or any(part in {"", ".", ".."} for part in path.parts)):
        raise E4BoardCV2BundleError(f"{label} must be a normalized relative POSIX path")
    return value


def _strict_object(raw: bytes, label: str) -> dict[str, Any]:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    if type(raw) is not bytes or not raw:
        raise E4BoardCV2BundleError(f"{label} must be nonempty bytes")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"), object_pairs_hook=pairs,
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise E4BoardCV2BundleError(f"{label} is not strict finite UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise E4BoardCV2BundleError(f"{label} must be a JSON object")
    return value


def _journal_time_bounds(journal_bytes: bytes, label: str) -> tuple[datetime, datetime]:
    if type(journal_bytes) is not bytes or not journal_bytes.endswith(b"\n"):
        raise E4BoardCV2BundleError(f"{label} is not a complete JSONL journal")
    lines = journal_bytes.splitlines()
    if not lines:
        raise E4BoardCV2BundleError(f"{label} is empty")
    try:
        times: list[datetime] = []
        for line in lines:
            record = json.loads(line.decode("utf-8", errors="strict"))
            value = record["recorded_utc"]
            if not isinstance(value, str) or not value.endswith("Z"):
                raise ValueError("missing UTC timestamp")
            times.append(datetime.fromisoformat(value[:-1] + "+00:00"))
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise E4BoardCV2BundleError(f"{label} has an invalid UTC timestamp") from exc
    if any(current < previous for previous, current in zip(times, times[1:])):
        raise E4BoardCV2BundleError(f"{label} timestamps are not chronological")
    return times[0], times[-1]


def _verified_physical_replay(
    *, plan_bytes: bytes, seed_receipt_bytes: bytes,
    ports_by_board: Mapping[str, str],
    transaction_evidence_files: Mapping[str, bytes],
    prepare_terminal_path: str, restore_terminal_path: str,
) -> tuple[dict[str, Any], dict[str, bytes], datetime, datetime, datetime]:
    """Replay the exact caller-supplied transaction bytes in a private temp root."""
    from . import e4_board_c_v2_physical_replay as physical_replay

    prepare_path = _safe_relative_path(prepare_terminal_path, "prepare terminal path")
    restore_path = _safe_relative_path(restore_terminal_path, "restore terminal path")
    if prepare_path == restore_path:
        raise E4BoardCV2BundleError("prepare and restore terminal paths must be distinct")
    if not isinstance(transaction_evidence_files, Mapping):
        raise E4BoardCV2BundleError("transaction evidence must map relative paths to bytes")
    files: dict[str, bytes] = {}
    for raw_path, payload in transaction_evidence_files.items():
        path = _safe_relative_path(raw_path, "transaction evidence path")
        if type(payload) is not bytes or path in files:
            raise E4BoardCV2BundleError("transaction evidence paths and byte values must be unique")
        files[path] = payload

    if prepare_path not in files or restore_path not in files:
        raise E4BoardCV2BundleError("both prepare and restore terminal bytes are required")
    prepare_doc = _strict_object(files[prepare_path], "prepare terminal")
    restore_doc = _strict_object(files[restore_path], "restore terminal")
    prepare_dir = prepare_doc.get("journal_relative_dir")
    restore_dir = restore_doc.get("journal_relative_dir")
    if not isinstance(prepare_dir, str) or not isinstance(restore_dir, str):
        raise E4BoardCV2BundleError("both terminal receipts must name their journals")
    prepare_journal_path = _safe_relative_path(f"{prepare_dir}/events.jsonl", "prepare journal path")
    restore_journal_path = _safe_relative_path(f"{restore_dir}/events.jsonl", "restore journal path")
    expected_paths = {prepare_path, restore_path, prepare_journal_path, restore_journal_path}
    if len(expected_paths) != 4 or set(files) != expected_paths:
        raise E4BoardCV2BundleError("transaction evidence must contain exactly both terminals and both journals")

    with tempfile.TemporaryDirectory(prefix="sdr8266-e4-v2-bundle-") as temp_name:
        root = Path(temp_name).resolve(strict=True)
        for relative, payload in files.items():
            target = root.joinpath(*PurePosixPath(relative).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        replay = physical_replay.replay_e4_board_c_v2_physical_receipts(
            plan_bytes=plan_bytes,
            seed_receipt_bytes=seed_receipt_bytes,
            ports_by_board=ports_by_board,
            evidence_root=root,
            prepare_terminal_path=prepare_path,
            restore_terminal_path=restore_path,
        )

    if (replay.get("schema") != physical_replay.REPLAY_SCHEMA
            or replay.get("result") != "PASS"
            or replay.get("claim_class") != "OFFLINE_PHYSICAL_RECEIPT_REPLAY"
            or replay.get("physical_operations") != "NONE"
            or replay.get("hardware_accessed") is not False
            or replay.get("radio_emission") is not False
            or replay.get("seed_origin_proof_available") is not False):
        failure = replay.get("failure")
        code = failure.get("code") if isinstance(failure, dict) else "replay_failed"
        raise E4BoardCV2BundleError(f"prepare/restore evidence replay failed: {code}")
    if replay.get("ports_by_board") != dict(ports_by_board):
        raise E4BoardCV2BundleError("physical receipt replay did not retain the explicit port map")
    if replay.get("final_board_results") != {alias: "PASS" for alias in ("Board A", "Board B", "Board C")}:
        raise E4BoardCV2BundleError("restore replay did not verify all original images and radio-off states")

    _prepare_started, prepare_completed = _journal_time_bounds(
        files[prepare_journal_path], "prepare journal",
    )
    restore_started, restore_completed = _journal_time_bounds(
        files[restore_journal_path], "restore journal",
    )
    return replay, files, prepare_completed, restore_started, restore_completed


def _state_receipts(
    *, plan_bytes: bytes,
    preflight_receipt_bytes: bytes,
    runtime_preflight_receipt_bytes: bytes,
    postrun_receipt_bytes: bytes,
) -> tuple[dict[str, dict[str, Any]], dict[str, datetime]]:
    from . import e4_board_c_v2_finalizer as finalizer

    plan, plan_hash, _schedule_hash = finalizer._validate_executable_plan(plan_bytes)
    raw_by_phase = {
        "preflight": preflight_receipt_bytes,
        "runtime_preflight": runtime_preflight_receipt_bytes,
        "postrun": postrun_receipt_bytes,
    }
    docs: dict[str, dict[str, Any]] = {}
    times: dict[str, datetime] = {}
    for phase in _PHASES:
        parsed = finalizer._parse_json(raw_by_phase[phase], f"{phase} state receipt")
        document, created = finalizer._validate_device_receipt(
            parsed, phase, plan, plan_hash,
        )
        docs[phase] = document
        times[phase] = created
    return docs, times


def _binding(
    *, replay: Mapping[str, Any], files: Mapping[str, bytes],
    prepare_terminal_path: str, restore_terminal_path: str,
    preflight_receipt_bytes: bytes, runtime_preflight_receipt_bytes: bytes,
    postrun_receipt_bytes: bytes,
) -> dict[str, Any]:
    prepare_journal_path = f"{_strict_object(files[prepare_terminal_path], 'prepare terminal')['journal_relative_dir']}/events.jsonl"
    restore_journal_path = f"{_strict_object(files[restore_terminal_path], 'restore terminal')['journal_relative_dir']}/events.jsonl"
    runtime_doc = _strict_object(runtime_preflight_receipt_bytes, "runtime preflight receipt")
    return {
        "schema": BINDING_SCHEMA,
        "seed_receipt_sha256": replay["seed_receipt_sha256"],
        "ports_by_board": replay["ports_by_board"],
        "prepare": {
            "terminal_path": prepare_terminal_path,
            "terminal_sha256": replay["prepare_terminal_sha256"],
            "journal_path": prepare_journal_path,
            "journal_sha256": replay["prepare_journal_sha256"],
        },
        "restore": {
            "terminal_path": restore_terminal_path,
            "terminal_sha256": replay["restore_terminal_sha256"],
            "journal_path": restore_journal_path,
            "journal_sha256": replay["restore_journal_sha256"],
        },
        "state_receipts": {
            "preflight_sha256": _sha256(preflight_receipt_bytes),
            "runtime_preflight_sha256": _sha256(runtime_preflight_receipt_bytes),
            "runtime_preflight_compact_sha256": _compact_sha256(runtime_doc),
            "postrun_sha256": _sha256(postrun_receipt_bytes),
        },
    }


def build_session_physical_evidence_binding(
    *, plan_bytes: bytes, seed_receipt_bytes: bytes,
    ports_by_board: Mapping[str, str],
    transaction_evidence_files: Mapping[str, bytes],
    prepare_terminal_path: str, restore_terminal_path: str,
    preflight_receipt_bytes: bytes,
    runtime_preflight_receipt_bytes: bytes,
    postrun_receipt_bytes: bytes,
) -> dict[str, Any]:
    """Build the hash binding for a session after independently replaying inputs.

    This helper returns identities only. Finalization replays the supplied
    files again and never trusts this returned object as a replay result.
    """
    replay, files, _prepare_time, _restore_started, _restore_time = _verified_physical_replay(
        plan_bytes=plan_bytes, seed_receipt_bytes=seed_receipt_bytes,
        ports_by_board=ports_by_board,
        transaction_evidence_files=transaction_evidence_files,
        prepare_terminal_path=prepare_terminal_path,
        restore_terminal_path=restore_terminal_path,
    )
    _state_receipts(
        plan_bytes=plan_bytes,
        preflight_receipt_bytes=preflight_receipt_bytes,
        runtime_preflight_receipt_bytes=runtime_preflight_receipt_bytes,
        postrun_receipt_bytes=postrun_receipt_bytes,
    )
    return _binding(
        replay=replay, files=files,
        prepare_terminal_path=prepare_terminal_path,
        restore_terminal_path=restore_terminal_path,
        preflight_receipt_bytes=preflight_receipt_bytes,
        runtime_preflight_receipt_bytes=runtime_preflight_receipt_bytes,
        postrun_receipt_bytes=postrun_receipt_bytes,
    )


def validate_completed_session_bundle(
    *, plan_bytes: bytes, capture_manifest: Mapping[str, Any],
    session: Mapping[str, Any], seed_receipt_bytes: bytes,
    ports_by_board: Mapping[str, str],
    transaction_evidence_files: Mapping[str, bytes],
    prepare_terminal_path: str, restore_terminal_path: str,
    preflight_receipt_bytes: bytes,
    runtime_preflight_receipt_bytes: bytes,
    postrun_receipt_bytes: bytes,
) -> dict[str, Any]:
    """Replay and bind physical transaction, capture, and three state receipts."""
    replay, files, prepare_completed, restore_started, restore_completed = _verified_physical_replay(
        plan_bytes=plan_bytes, seed_receipt_bytes=seed_receipt_bytes,
        ports_by_board=ports_by_board,
        transaction_evidence_files=transaction_evidence_files,
        prepare_terminal_path=prepare_terminal_path,
        restore_terminal_path=restore_terminal_path,
    )
    states, state_times = _state_receipts(
        plan_bytes=plan_bytes,
        preflight_receipt_bytes=preflight_receipt_bytes,
        runtime_preflight_receipt_bytes=runtime_preflight_receipt_bytes,
        postrun_receipt_bytes=postrun_receipt_bytes,
    )
    from . import e4_board_c_v2_finalizer as finalizer

    for phase, raw in (
        ("preflight", preflight_receipt_bytes),
        ("runtime_preflight", runtime_preflight_receipt_bytes),
        ("postrun", postrun_receipt_bytes),
    ):
        if session.get(phase) != states[phase]:
            raise E4BoardCV2BundleError(f"session {phase} snapshot differs from its supplied raw receipt bytes")

    expected_binding = _binding(
        replay=replay, files=files,
        prepare_terminal_path=prepare_terminal_path,
        restore_terminal_path=restore_terminal_path,
        preflight_receipt_bytes=preflight_receipt_bytes,
        runtime_preflight_receipt_bytes=runtime_preflight_receipt_bytes,
        postrun_receipt_bytes=postrun_receipt_bytes,
    )
    if session.get("physical_evidence") != expected_binding:
        raise E4BoardCV2BundleError("session physical_evidence hashes/paths do not match replayed raw inputs")

    expected_capture_fields = {
        "seed_receipt_sha256": replay["seed_receipt_sha256"],
        "ports_by_board": replay["ports_by_board"],
        "prepare_terminal_path": prepare_terminal_path,
        "prepare_terminal_sha256": replay["prepare_terminal_sha256"],
        "prepare_journal_sha256": replay["prepare_journal_sha256"],
        "preflight_sha256": _sha256(preflight_receipt_bytes),
        "runtime_preflight_sha256": _compact_sha256(states["runtime_preflight"]),
    }
    if any(capture_manifest.get(key) != value for key, value in expected_capture_fields.items()):
        raise E4BoardCV2BundleError("capture manifest is not bound to seed, ports, prepare replay and pre/runtime state")

    capture_started = finalizer._utc(capture_manifest.get("capture_started_utc"), "capture_started_utc")
    capture_completed = finalizer._utc(capture_manifest.get("capture_completed_utc"), "capture_completed_utc")
    if not (prepare_completed < state_times["runtime_preflight"] < capture_started <= capture_completed):
        raise E4BoardCV2BundleError("prepare/runtime state does not precede the exact capture interval")
    if not (capture_completed < restore_started <= restore_completed <= state_times["postrun"]):
        raise E4BoardCV2BundleError("restore journal and postrun readback must follow capture completion")
    if state_times["preflight"] >= state_times["runtime_preflight"]:
        raise E4BoardCV2BundleError("original preflight must precede runtime preflight")

    return replay
