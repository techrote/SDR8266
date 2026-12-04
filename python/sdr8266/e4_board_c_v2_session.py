"""Build a completed Board C v2 session from one immutable evidence snapshot.

This is an offline join/finalization step.  It does not inspect the filesystem,
discover ports, draw seeds, open serial devices, provision firmware, capture
samples, or transmit RF.  Callers supply the exact bytes that both validators
must consume.  A completed result is produced only after the physical receipt
replay, capture finalizer, and independent capture replay all pass.

The optional CLI accepts a ``sdr8266-e4-board-c-v2-session-input-v1`` JSON
descriptor with exact fields ``plan``, ``capture_manifest``, ``templates``,
``seed_receipt``, ``prepare_terminal``, ``restore_terminal``, ``preflight``,
``runtime_preflight``, ``postrun``, and ``ports_by_board`` plus ``schema``.
Every path is normalized relative POSIX text under ``--evidence-root``; the
capture manifest supplies the row-file paths and each terminal supplies its
own journal directory.  Successful output is a new, overwrite-protected ZIP.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from . import e4_board_c_v2_bundle as bundle
from . import e4_board_c_v2_finalizer as finalizer
from . import e4_board_c_v2_freeze as freeze
from . import e4_board_c_v2_replay_oracle as replay_oracle


SESSION_BUILDER_SCHEMA = "sdr8266-e4-board-c-v2-session-builder-v1"
ARCHIVE_REPLAY_SCHEMA = "sdr8266-e4-board-c-v2-archive-replay-v1"
_PHYSICAL_BUNDLE_FIELDS = frozenset({
    "seed_receipt_bytes", "ports_by_board", "transaction_evidence_files",
    "prepare_terminal_path", "restore_terminal_path", "preflight_receipt_bytes",
    "runtime_preflight_receipt_bytes", "postrun_receipt_bytes",
})
INPUT_DESCRIPTOR_SCHEMA = "sdr8266-e4-board-c-v2-session-input-v1"
_INPUT_DESCRIPTOR_FIELDS = frozenset({
    "schema", "plan", "capture_manifest", "templates", "seed_receipt",
    "prepare_terminal", "restore_terminal", "preflight", "runtime_preflight",
    "postrun", "ports_by_board",
})


class E4BoardCV2SessionBuildError(ValueError):
    """The supplied bytes do not form one complete, replayable session."""


@dataclass(frozen=True)
class BuiltE4BoardCV2Session:
    """A fully validated session and the two independent offline reports."""

    session_bytes: bytes
    finalizer_report: dict[str, Any]
    replay_report: dict[str, Any]
    build_receipt: dict[str, Any]
    finalizer_report_bytes: bytes
    replay_report_bytes: bytes
    archive_replay_bytes: bytes
    input_descriptor_bytes: bytes
    input_files: tuple[tuple[str, bytes], ...]


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json_bytes(value: Any) -> bytes:
    try:
        return (json.dumps(value, separators=(",", ":"), ensure_ascii=False,
                           allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise E4BoardCV2SessionBuildError("session document is not finite JSON") from exc


def _require_bytes(raw: Any, label: str) -> bytes:
    if type(raw) is not bytes or not raw:
        raise E4BoardCV2SessionBuildError(f"{label} must be nonempty immutable bytes")
    return raw


def _snapshot_byte_map(value: Any, label: str) -> dict[str, bytes]:
    if not isinstance(value, Mapping):
        raise E4BoardCV2SessionBuildError(f"{label} must map normalized paths to bytes")
    result: dict[str, bytes] = {}
    for path, raw in value.items():
        if not isinstance(path, str) or path in result:
            raise E4BoardCV2SessionBuildError(f"{label} has a duplicate or non-string path")
        bundle._safe_relative_path(path, f"{label} path")
        if type(raw) is not bytes:
            raise E4BoardCV2SessionBuildError(f"{label} values must be immutable bytes")
        result[path] = raw
    return result


def _snapshot_physical_bundle(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _PHYSICAL_BUNDLE_FIELDS:
        raise E4BoardCV2SessionBuildError(
            "physical evidence fields differ from the reviewed Board C v2 contract",
        )
    result = dict(value)
    for field in (
        "seed_receipt_bytes", "preflight_receipt_bytes",
        "runtime_preflight_receipt_bytes", "postrun_receipt_bytes",
    ):
        result[field] = _require_bytes(result[field], field)
    result["transaction_evidence_files"] = _snapshot_byte_map(
        result["transaction_evidence_files"], "transaction evidence",
    )
    ports = result["ports_by_board"]
    if not isinstance(ports, Mapping):
        raise E4BoardCV2SessionBuildError("ports_by_board must be an explicit three-board map")
    result["ports_by_board"] = dict(ports)
    if not isinstance(result["prepare_terminal_path"], str) or not isinstance(result["restore_terminal_path"], str):
        raise E4BoardCV2SessionBuildError("prepare and restore terminal paths must be strings")
    return result


def _verify_source_inventory(plan: Mapping[str, Any], seed_receipt_bytes: bytes) -> str:
    """Require the currently loaded validation toolchain's source tree to match the freeze."""
    try:
        seed_receipt = bundle._strict_object(seed_receipt_bytes, "seed receipt")
    except bundle.E4BoardCV2BundleError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc
    rows = seed_receipt.get("required_source_identities")
    if not isinstance(rows, list):
        raise E4BoardCV2SessionBuildError("seed receipt lacks the frozen required source identities")
    expected_paths = set(freeze.REQUIRED_REVIEW_SOURCE_PATHS)
    expected: dict[str, str] = {}
    normalized_rows: list[dict[str, str]] = []
    for row in rows:
        if (not isinstance(row, Mapping) or set(row) != {"path", "sha256"}
                or not isinstance(row.get("path"), str)
                or row["path"] not in expected_paths
                or row["path"] in expected
                or not isinstance(row.get("sha256"), str)
                or len(row["sha256"]) != 64
                or any(char not in "0123456789abcdef" for char in row["sha256"])):
            raise E4BoardCV2SessionBuildError("seed receipt source identity inventory is malformed")
        expected[row["path"]] = row["sha256"]
        normalized_rows.append({"path": row["path"], "sha256": row["sha256"]})
    normalized_rows.sort(key=lambda row: row["path"])
    if set(expected) != expected_paths or rows != normalized_rows:
        raise E4BoardCV2SessionBuildError("seed receipt source identity paths/order differ from the registered inventory")
    manifest_sha256 = freeze._compact_json_sha256(normalized_rows)
    required_by_path = expected
    qualification = seed_receipt.get("qualification_receipt")
    frozen_inputs = plan.get("frozen_inputs")
    seed_frozen_inputs = seed_receipt.get("frozen_inputs")
    plan_provenance = plan.get("execution_seed_provenance")
    if (seed_receipt.get("required_source_identities_sha256") != manifest_sha256
            or not isinstance(qualification, Mapping)
            or qualification.get("required_source_identities") != normalized_rows
            or not isinstance(frozen_inputs, Mapping)
            or frozen_inputs.get("required_source_identities_sha256") != manifest_sha256
            or not isinstance(seed_frozen_inputs, Mapping)
            or seed_frozen_inputs.get("required_source_identities_sha256") != manifest_sha256
            or not isinstance(plan_provenance, Mapping)
            or plan_provenance.get("required_source_identities_sha256") != manifest_sha256):
        raise E4BoardCV2SessionBuildError("plan and seed receipt do not bind the same frozen source inventory")

    frozen_source_paths = {
        "draft_sha256": freeze.DRAFT_PATH,
        "method_sha256": freeze.METHOD_PATH,
        "generator_sha256": freeze.GENERATOR_PATH,
        "template_sha256": freeze.TEMPLATE_PATH,
    }
    for field, path in frozen_source_paths.items():
        if (frozen_inputs.get(field) != required_by_path[path]
                or seed_frozen_inputs.get(field) != required_by_path[path]):
            raise E4BoardCV2SessionBuildError(
                f"frozen_inputs.{field} does not match required source identity {path}",
            )

    analysis_rows = seed_receipt.get("analysis_source_identities")
    expected_analysis_paths = set(freeze.ANALYSIS_SOURCE_PATHS)
    if (not isinstance(analysis_rows, list)
            or len(analysis_rows) != len(expected_analysis_paths)):
        raise E4BoardCV2SessionBuildError("seed receipt lacks its exact frozen analysis source identities")
    normalized_analysis_rows: list[dict[str, str]] = []
    seen_analysis_paths: set[str] = set()
    for row in analysis_rows:
        if (not isinstance(row, Mapping) or set(row) != {"path", "sha256"}
                or not isinstance(row.get("path"), str)
                or row["path"] not in expected_analysis_paths
                or row["path"] in seen_analysis_paths
                or not isinstance(row.get("sha256"), str)):
            raise E4BoardCV2SessionBuildError("seed receipt analysis source identity inventory is malformed")
        seen_analysis_paths.add(row["path"])
        normalized_analysis_rows.append({"path": row["path"], "sha256": row["sha256"]})
    normalized_analysis_rows.sort(key=lambda row: row["path"])
    if (analysis_rows != normalized_analysis_rows
            or {row["path"] for row in normalized_analysis_rows} != expected_analysis_paths
            or any(required_by_path[row["path"]] != row["sha256"] for row in normalized_analysis_rows)):
        raise E4BoardCV2SessionBuildError(
            "analysis source identities differ from the registered required source inventory",
        )
    analysis_manifest_sha256 = freeze._compact_json_sha256(normalized_analysis_rows)
    if (seed_receipt.get("analysis_source_manifest_sha256") != analysis_manifest_sha256
            or frozen_inputs.get("analysis_source_manifest_sha256") != analysis_manifest_sha256
            or seed_frozen_inputs.get("analysis_source_manifest_sha256") != analysis_manifest_sha256
            or plan_provenance.get("analysis_source_manifest_sha256") != analysis_manifest_sha256):
        raise E4BoardCV2SessionBuildError(
            "plan and seed receipt do not bind the registered analysis source identities",
        )
    try:
        current = freeze._current_required_source_identity_map()
    except freeze.E4BoardCV2FreezeError as exc:
        raise E4BoardCV2SessionBuildError(f"current validation source inventory is unavailable: {exc}") from exc
    if current != expected:
        raise E4BoardCV2SessionBuildError(
            "current validation source/toolchain bytes differ from the frozen seed identity inventory",
        )
    return manifest_sha256


def _input_hashes(
    *, plan_bytes: bytes, capture_manifest_bytes: bytes, templates_bytes: bytes,
    physical: Mapping[str, Any], evidence_files: Mapping[str, bytes],
) -> dict[str, Any]:
    """Record the identities of the already-snapshotted inputs without reopening them."""
    return {
        "plan_sha256": _sha256(plan_bytes),
        "capture_manifest_sha256": _sha256(capture_manifest_bytes),
        "templates_sha256": _sha256(templates_bytes),
        "seed_receipt_sha256": _sha256(physical["seed_receipt_bytes"]),
        "state_receipts": {
            phase: _sha256(physical[field])
            for phase, field in (
                ("preflight", "preflight_receipt_bytes"),
                ("runtime_preflight", "runtime_preflight_receipt_bytes"),
                ("postrun", "postrun_receipt_bytes"),
            )
        },
        "transaction_evidence": {
            path: _sha256(raw)
            for path, raw in sorted(physical["transaction_evidence_files"].items())
        },
        "capture_evidence": {
            path: _sha256(raw) for path, raw in sorted(evidence_files.items())
        },
    }


def _archive_input_snapshot(
    *, descriptor_bytes: bytes | None, plan_bytes: bytes,
    capture_manifest_bytes: bytes, templates_bytes: bytes,
    physical: Mapping[str, Any], evidence_files: Mapping[str, bytes],
) -> tuple[bytes, tuple[tuple[str, bytes], ...]]:
    """Bind one exact descriptor to every supplied input path and byte string."""
    if descriptor_bytes is None:
        descriptor = {
            "schema": INPUT_DESCRIPTOR_SCHEMA,
            "plan": "session-builder/plan.json",
            "capture_manifest": "session-builder/capture-manifest.json",
            "templates": "session-builder/templates.json",
            "seed_receipt": "session-builder/seed-receipt.json",
            "prepare_terminal": physical["prepare_terminal_path"],
            "restore_terminal": physical["restore_terminal_path"],
            "preflight": "session-builder/preflight.json",
            "runtime_preflight": "session-builder/runtime-preflight.json",
            "postrun": "session-builder/postrun.json",
            "ports_by_board": dict(physical["ports_by_board"]),
        }
        descriptor_raw = _json_bytes(descriptor)
    else:
        descriptor_raw = _require_bytes(descriptor_bytes, "input descriptor")
        try:
            descriptor = bundle._strict_object(descriptor_raw, "session input descriptor")
        except bundle.E4BoardCV2BundleError as exc:
            raise E4BoardCV2SessionBuildError(str(exc)) from exc
        if (set(descriptor) != _INPUT_DESCRIPTOR_FIELDS
                or descriptor.get("schema") != INPUT_DESCRIPTOR_SCHEMA):
            raise E4BoardCV2SessionBuildError("input descriptor schema or field set is not exact")

    if descriptor.get("ports_by_board") != dict(physical["ports_by_board"]):
        raise E4BoardCV2SessionBuildError("input descriptor ports differ from the supplied physical evidence")
    if (descriptor.get("prepare_terminal") != physical["prepare_terminal_path"]
            or descriptor.get("restore_terminal") != physical["restore_terminal_path"]):
        raise E4BoardCV2SessionBuildError("input descriptor terminal paths differ from supplied transaction evidence")

    artifacts: dict[str, bytes] = {}

    def add(relative: Any, raw: Any, label: str) -> None:
        try:
            path = bundle._safe_relative_path(relative, f"archive {label} path")
        except bundle.E4BoardCV2BundleError as exc:
            raise E4BoardCV2SessionBuildError(str(exc)) from exc
        if type(raw) is not bytes:
            raise E4BoardCV2SessionBuildError(f"archive {label} must be supplied as immutable bytes")
        previous = artifacts.get(path)
        if previous is not None and previous != raw:
            raise E4BoardCV2SessionBuildError(f"archive input path collision has different bytes: {path}")
        artifacts[path] = raw

    for field, raw in (
        ("plan", plan_bytes),
        ("capture_manifest", capture_manifest_bytes),
        ("templates", templates_bytes),
        ("seed_receipt", physical["seed_receipt_bytes"]),
        ("preflight", physical["preflight_receipt_bytes"]),
        ("runtime_preflight", physical["runtime_preflight_receipt_bytes"]),
        ("postrun", physical["postrun_receipt_bytes"]),
    ):
        add(descriptor.get(field), raw, field)
    for path, raw in physical["transaction_evidence_files"].items():
        add(path, raw, "transaction evidence")
    for path, raw in evidence_files.items():
        add(path, raw, "capture evidence")
    return descriptor_raw, tuple(sorted(artifacts.items()))


def _archive_replay_metadata(
    descriptor_bytes: bytes, seed_receipt_bytes: bytes,
    source_manifest_sha256: str,
) -> bytes:
    """Describe the checkout-bound replay contract for an exported ZIP."""
    try:
        descriptor = bundle._strict_object(descriptor_bytes, "session input descriptor")
        seed_receipt = bundle._strict_object(seed_receipt_bytes, "seed receipt")
        seed_path = bundle._safe_relative_path(descriptor.get("seed_receipt"), "seed receipt member")
    except bundle.E4BoardCV2BundleError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc
    source_member = f"input/evidence-root/{seed_path}"
    extract_root = "<EXTRACT_ROOT>"
    output_path = "<REPLAYED_SESSION>.zip"
    module_command = (
        "python -m sdr8266.e4_board_c_v2_session --input "
        f"\"{extract_root}/input/session-input.json\" --evidence-root "
        f"\"{extract_root}/input/evidence-root\" --output \"{output_path}\""
    )
    windows_module_command = (
        "python -m sdr8266.e4_board_c_v2_session --input "
        f"\"{extract_root}\\input\\session-input.json\" --evidence-root "
        f"\"{extract_root}\\input\\evidence-root\" --output \"{output_path}\""
    )
    command_argv = [
        "python", "-m", "sdr8266.e4_board_c_v2_session",
        "--input", f"{extract_root}/input/session-input.json",
        "--evidence-root", f"{extract_root}/input/evidence-root",
        "--output", output_path,
    ]
    return _json_bytes({
        "schema": ARCHIVE_REPLAY_SCHEMA,
        "replay_mode": "SEPARATELY_OBTAINED_MATCHING_CHECKOUT_REQUIRED",
        "validator_source_included": False,
        "replay_requirement": (
            "Replay requires a separately obtained matching SDR8266 checkout whose current registered source identities "
            "match the frozen identity manifest in the archived seed receipt. The archive contains evidence and "
            "reports, not validator source files."
        ),
        "source_manifest": {
            "member": source_member,
            "seed_receipt_sha256": _sha256(seed_receipt_bytes),
            "required_source_identities_sha256": source_manifest_sha256,
            "identity_semantics": (
                "registered non-firmware paths normalize CRLF to LF; registered firmware .bin paths are byte-exact"
            ),
            "required_source_identity_count": len(seed_receipt.get("required_source_identities", [])),
        },
        "replay_command": {
            "working_directory": "matching repository root",
            "environment": {"PYTHONPATH": "python"},
            "argv": command_argv,
            "posix_shell": f"PYTHONPATH=python {module_command}",
            "windows_powershell": f"$env:PYTHONPATH = 'python'; {windows_module_command}",
            "placeholders": {
                "<EXTRACT_ROOT>": "directory containing the extracted input/ and input/evidence-root/ members",
                "<REPLAYED_SESSION>.zip": "new output path; it must not already exist",
            },
        },
    })


def build_e4_board_c_v2_session(
    *, plan_bytes: bytes, capture_manifest_bytes: bytes,
    evidence_files: Mapping[str, bytes], templates_bytes: bytes,
    physical_evidence_bundle: Mapping[str, Any],
    input_descriptor_bytes: bytes | None = None,
) -> BuiltE4BoardCV2Session:
    """Build and independently validate one completed Board C v2 session.

    All inputs are snapshotted as immutable bytes/maps at entry.  The exact
    same plan, capture, row-evidence, and template objects are sent to the
    finalizer and independent replay oracle.  The existing checked-in DRAFT
    plan is rejected by the executable-plan validator before any output is
    constructed; this function never creates a production seed.
    """
    plan_raw = _require_bytes(plan_bytes, "plan")
    capture_raw = _require_bytes(capture_manifest_bytes, "capture manifest")
    templates_raw = _require_bytes(templates_bytes, "reference templates")
    rows = _snapshot_byte_map(evidence_files, "capture evidence")
    physical = _snapshot_physical_bundle(physical_evidence_bundle)

    try:
        plan_document = bundle._strict_object(plan_raw, "executable plan")
    except bundle.E4BoardCV2BundleError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc
    source_manifest_sha256 = _verify_source_inventory(
        plan_document, physical["seed_receipt_bytes"],
    )

    try:
        plan, plan_hash, schedule_hash = finalizer._validate_executable_plan(plan_raw)
    except finalizer.E4BoardCV2FinalizerError as exc:
        raise E4BoardCV2SessionBuildError(f"candidate is not executable: {exc}") from exc

    try:
        capture_doc = finalizer._parse_json(capture_raw, "incomplete capture manifest")
    except finalizer.E4BoardCV2FinalizerError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc
    if (capture_doc.get("schema") != finalizer.CAPTURE_SCHEMA
            or capture_doc.get("claim_class") != "PHYSICAL"
            or capture_doc.get("plan_sha256") != plan_hash
            or capture_doc.get("schedule_sha256") != schedule_hash
            or capture_doc.get("result") != "CAPTURE_COMPLETE_RESTORATION_PENDING"
            or capture_doc.get("capture_complete") is not True
            or capture_doc.get("planned_rows") != 36
            or capture_doc.get("completed_rows") != 36
            or not isinstance(capture_doc.get("records"), list)
            or len(capture_doc["records"]) != 36):
        raise E4BoardCV2SessionBuildError(
            "capture manifest is not the complete 36-row pending-restoration run for this plan",
        )

    try:
        states, _state_times = bundle._state_receipts(
            plan_bytes=plan_raw,
            preflight_receipt_bytes=physical["preflight_receipt_bytes"],
            runtime_preflight_receipt_bytes=physical["runtime_preflight_receipt_bytes"],
            postrun_receipt_bytes=physical["postrun_receipt_bytes"],
        )
        physical_binding = bundle.build_session_physical_evidence_claim(
            plan_bytes=plan_raw,
            seed_receipt_bytes=physical["seed_receipt_bytes"],
            ports_by_board=physical["ports_by_board"],
            transaction_evidence_files=physical["transaction_evidence_files"],
            prepare_terminal_path=physical["prepare_terminal_path"],
            restore_terminal_path=physical["restore_terminal_path"],
            capture_manifest_bytes=capture_raw,
            preflight_receipt_bytes=physical["preflight_receipt_bytes"],
            runtime_preflight_receipt_bytes=physical["runtime_preflight_receipt_bytes"],
            postrun_receipt_bytes=physical["postrun_receipt_bytes"],
        )
    except (bundle.E4BoardCV2BundleError, finalizer.E4BoardCV2FinalizerError) as exc:
        raise E4BoardCV2SessionBuildError(f"physical session evidence cannot be bound: {exc}") from exc

    # Each state document above is derived from the exact raw receipt bytes.
    # Finalizer and oracle independently revalidate this snapshot and the
    # timestamp ordering against prepare, capture, and restore journals.
    session = {
        "schema": finalizer.SESSION_SCHEMA,
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "plan_sha256": plan_hash,
        "receiver_board": "Board C",
        "source_board": "Board B",
        "idle_board": "Board A",
        "identities_verified": True,
        "all_radios_off_verified": True,
        "original_images_restored_and_read_back": True,
        "preflight": states["preflight"],
        "runtime_preflight": states["runtime_preflight"],
        "postrun": states["postrun"],
        "physical_evidence": physical_binding,
    }
    session_raw = _json_bytes(session)
    # All byte maps are private snapshots.  The exact same object references
    # are deliberately passed through both independent acceptance paths.
    finalizer_report = finalizer.finalize_e4_board_c_v2(
        plan_raw, capture_raw, session_raw, rows,
        physical_evidence_bundle=physical,
    )
    if (finalizer_report.get("result") != "PASS"
            or finalizer_report.get("replay_ready") is not True
            or finalizer_report.get("physical_operations_by_finalizer") != "NONE"
            or finalizer_report.get("physical_execution_permitted") is not False
            or finalizer_report.get("radio_emission_by_finalizer") is not False):
        failure = finalizer_report.get("failure")
        message = failure.get("message") if isinstance(failure, dict) else "finalizer did not return a complete PASS"
        raise E4BoardCV2SessionBuildError(f"capture finalizer rejected the session: {message}")

    try:
        replay_report = replay_oracle.replay_e4_board_c_v2(
            plan_raw, capture_raw, session_raw, rows, templates_raw,
        )
    except replay_oracle.E4BoardCV2ReplayOracleError as exc:
        raise E4BoardCV2SessionBuildError(f"independent capture replay rejected the session: {exc}") from exc
    if (replay_report.get("result") != "PASS"
            or replay_report.get("physical_operations") != "NONE"
            or replay_report.get("hardware_accessed") is not False
            or replay_report.get("radio_emission") is not False):
        raise E4BoardCV2SessionBuildError("independent capture replay did not return a side-effect-free PASS")

    if _verify_source_inventory(plan, physical["seed_receipt_bytes"]) != source_manifest_sha256:
        raise E4BoardCV2SessionBuildError("validation source inventory changed during session building")

    hashes = _input_hashes(
        plan_bytes=plan_raw, capture_manifest_bytes=capture_raw,
        templates_bytes=templates_raw, physical=physical, evidence_files=rows,
    )
    descriptor_raw, input_files = _archive_input_snapshot(
        descriptor_bytes=input_descriptor_bytes,
        plan_bytes=plan_raw,
        capture_manifest_bytes=capture_raw,
        templates_bytes=templates_raw,
        physical=physical,
        evidence_files=rows,
    )
    archive_replay_raw = _archive_replay_metadata(
        descriptor_raw, physical["seed_receipt_bytes"], source_manifest_sha256,
    )
    finalizer_raw = _report_bytes(finalizer_report, "finalizer report")
    replay_raw = _report_bytes(replay_report, "independent replay report")
    hashes["descriptor_sha256"] = _sha256(descriptor_raw)
    hashes["files"] = {path: _sha256(raw) for path, raw in input_files}
    receipt = {
        "schema": SESSION_BUILDER_SCHEMA,
        "result": "PASS",
        "claim_class": "OFFLINE_COMPLETED_SESSION_BUNDLE_VALIDATION",
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
        "capture_state": "CAPTURE_COMPLETE_RESTORATION_PENDING",
        "restoration_gate": "PASS_REPLAYED_RESTORE_AND_POSTRUN_READBACK",
        "finalizer_gate": "PASS",
        "independent_replay_gate": "PASS",
        "shape_gate": replay_report.get("shape_gate", {}).get("status"),
        "input_sha256": hashes,
        "output_sha256": {
            "session.json": _sha256(session_raw),
            "capture-finalizer.json": _sha256(finalizer_raw),
            "independent-replay.json": _sha256(replay_raw),
            "archive-replay.json": _sha256(archive_replay_raw),
        },
        "required_source_identities_sha256": source_manifest_sha256,
        "same_input_bytes_sent_to_both_validators": True,
        "physical_operations": "NONE",
        "hardware_accessed": False,
        "radio_emission": False,
        "production_seed_drawn": False,
        "interpretation_limit": (
            "PASS means the supplied byte bundle passed both offline validators; "
            "it does not authenticate physical origin or calibrate RF/sample timing"
        ),
    }
    return BuiltE4BoardCV2Session(
        session_bytes=session_raw,
        finalizer_report=finalizer_report,
        replay_report=replay_report,
        build_receipt=receipt,
        finalizer_report_bytes=finalizer_raw,
        replay_report_bytes=replay_raw,
        archive_replay_bytes=archive_replay_raw,
        input_descriptor_bytes=descriptor_raw,
        input_files=input_files,
    )


def _report_bytes(value: Mapping[str, Any], label: str) -> bytes:
    return _json_bytes(dict(value))


def _verify_built_archive_source_binding(result: BuiltE4BoardCV2Session) -> None:
    """Reconstruct and rerun a Built result before accepting it for publication."""
    try:
        if (type(result.session_bytes) is not bytes
                or type(result.finalizer_report_bytes) is not bytes
                or type(result.replay_report_bytes) is not bytes
                or type(result.archive_replay_bytes) is not bytes
                or type(result.input_descriptor_bytes) is not bytes
                or type(result.input_files) is not tuple
                or not isinstance(result.build_receipt, Mapping)):
            raise E4BoardCV2SessionBuildError("Built session fields are not immutable validated artifacts")
        snapshot: dict[str, bytes] = {}
        for item in result.input_files:
            if (type(item) is not tuple or len(item) != 2 or not isinstance(item[0], str)
                    or type(item[1]) is not bytes):
                raise E4BoardCV2SessionBuildError("Built session input files are malformed")
            relative = bundle._safe_relative_path(item[0], "built input path")
            if relative != item[0] or relative in snapshot:
                raise E4BoardCV2SessionBuildError("Built session input paths are noncanonical or duplicated")
            snapshot[relative] = item[1]
        if result.input_files != tuple(sorted(snapshot.items())):
            raise E4BoardCV2SessionBuildError("Built session input files are not in canonical path order")
        descriptor = bundle._strict_object(result.input_descriptor_bytes, "session input descriptor")
        if (set(descriptor) != _INPUT_DESCRIPTOR_FIELDS
                or descriptor.get("schema") != INPUT_DESCRIPTOR_SCHEMA):
            raise E4BoardCV2SessionBuildError("Built session descriptor schema or fields are invalid")
        plan_path = bundle._safe_relative_path(descriptor.get("plan"), "archived plan path")
        def read(relative: Any, label: str) -> bytes:
            path = bundle._safe_relative_path(relative, f"built {label} path")
            try:
                return snapshot[path]
            except KeyError as exc:
                raise E4BoardCV2SessionBuildError(f"Built session is missing {label}: {path}") from exc

        plan_raw = read(plan_path, "plan")
        capture_raw = read(descriptor.get("capture_manifest"), "capture manifest")
        templates_raw = read(descriptor.get("templates"), "reference templates")
        seed_raw = read(descriptor.get("seed_receipt"), "seed receipt")
        plan_document = bundle._strict_object(plan_raw, "archived executable plan")
        replay_doc = bundle._strict_object(result.archive_replay_bytes, "archive replay metadata")

        transactions: dict[str, bytes] = {}
        for field in ("prepare_terminal", "restore_terminal"):
            terminal_path = bundle._safe_relative_path(descriptor.get(field), f"{field} path")
            terminal_raw = read(terminal_path, field)
            terminal = bundle._strict_object(terminal_raw, field)
            journal_dir = terminal.get("journal_relative_dir")
            if not isinstance(journal_dir, str):
                raise E4BoardCV2SessionBuildError(f"Built {field} lacks its journal directory")
            journal_path = bundle._safe_relative_path(f"{journal_dir}/events.jsonl", f"{field} journal path")
            transactions[terminal_path] = terminal_raw
            transactions[journal_path] = read(journal_path, f"{field} journal")

        capture_doc = finalizer._parse_json(capture_raw, "archived capture manifest")
        capture_records = capture_doc.get("records")
        if not isinstance(capture_records, list):
            raise E4BoardCV2SessionBuildError("Built capture manifest records are not an array")
        capture_evidence: dict[str, bytes] = {}
        for index, record in enumerate(capture_records, start=1):
            if not isinstance(record, Mapping):
                raise E4BoardCV2SessionBuildError(f"Built capture record {index} is malformed")
            for kind in ("raw", "sidecar", "metadata", "cf32", "cf32_metadata", "source_state", "binding"):
                reference = record.get(kind)
                if not isinstance(reference, Mapping):
                    raise E4BoardCV2SessionBuildError(f"Built capture record {index} lacks {kind}")
                relative = reference.get("path")
                payload = read(relative, f"capture {index} {kind}")
                previous = capture_evidence.get(relative)
                if previous is not None and previous != payload:
                    raise E4BoardCV2SessionBuildError("Built capture evidence path aliases different bytes")
                capture_evidence[relative] = payload

        physical = {
            "seed_receipt_bytes": seed_raw,
            "ports_by_board": descriptor.get("ports_by_board"),
            "transaction_evidence_files": transactions,
            "prepare_terminal_path": descriptor.get("prepare_terminal"),
            "restore_terminal_path": descriptor.get("restore_terminal"),
            "preflight_receipt_bytes": read(descriptor.get("preflight"), "preflight receipt"),
            "runtime_preflight_receipt_bytes": read(descriptor.get("runtime_preflight"), "runtime preflight receipt"),
            "postrun_receipt_bytes": read(descriptor.get("postrun"), "postrun receipt"),
        }
        reconstructed = build_e4_board_c_v2_session(
            plan_bytes=plan_raw,
            capture_manifest_bytes=capture_raw,
            evidence_files=capture_evidence,
            templates_bytes=templates_raw,
            physical_evidence_bundle=physical,
            input_descriptor_bytes=result.input_descriptor_bytes,
        )
        if (
            result.session_bytes != reconstructed.session_bytes
            or _report_bytes(result.finalizer_report, "built finalizer report") != reconstructed.finalizer_report_bytes
            or result.finalizer_report_bytes != reconstructed.finalizer_report_bytes
            or _report_bytes(result.replay_report, "built replay report") != reconstructed.replay_report_bytes
            or result.replay_report_bytes != reconstructed.replay_report_bytes
            or result.archive_replay_bytes != reconstructed.archive_replay_bytes
            or result.input_descriptor_bytes != reconstructed.input_descriptor_bytes
            or result.input_files != reconstructed.input_files
            or _report_bytes(result.build_receipt, "built receipt") != _report_bytes(reconstructed.build_receipt, "recomputed receipt")
        ):
            raise E4BoardCV2SessionBuildError(
                "Built session result differs from exact input reconstruction and offline revalidation",
            )
        source_manifest_sha256 = _verify_source_inventory(plan_document, seed_raw)
        if (source_manifest_sha256 != result.build_receipt.get("required_source_identities_sha256")
                or replay_doc.get("schema") != ARCHIVE_REPLAY_SCHEMA
                or replay_doc.get("replay_mode") != "SEPARATELY_OBTAINED_MATCHING_CHECKOUT_REQUIRED"
                or replay_doc.get("validator_source_included") is not False
                or not isinstance(replay_doc.get("source_manifest"), Mapping)
                or replay_doc["source_manifest"].get("member") != f"input/evidence-root/{descriptor['seed_receipt']}"
                or replay_doc["source_manifest"].get("required_source_identities_sha256") != source_manifest_sha256):
            raise E4BoardCV2SessionBuildError("archive replay metadata or frozen source binding is inconsistent")
    except E4BoardCV2SessionBuildError:
        raise
    except (KeyError, TypeError, ValueError, bundle.E4BoardCV2BundleError, finalizer.E4BoardCV2FinalizerError) as exc:
        raise E4BoardCV2SessionBuildError(f"archive source-binding inputs are incomplete or invalid: {exc}") from exc


def _verify_archive_receipt_hashes(
    result: BuiltE4BoardCV2Session,
    artifacts: Mapping[str, bytes],
) -> None:
    """Check every receipt input/output digest against exact would-be ZIP members."""
    receipt = result.build_receipt
    input_hashes = receipt.get("input_sha256")
    output_hashes = receipt.get("output_sha256")
    input_fields = {
        "plan_sha256", "capture_manifest_sha256", "templates_sha256", "seed_receipt_sha256",
        "state_receipts", "transaction_evidence", "capture_evidence", "descriptor_sha256", "files",
    }
    output_fields = {"session.json", "capture-finalizer.json", "independent-replay.json", "archive-replay.json"}
    if (not isinstance(input_hashes, Mapping) or set(input_hashes) != input_fields
            or not isinstance(output_hashes, Mapping) or set(output_hashes) != output_fields):
        raise E4BoardCV2SessionBuildError("Built session receipt hash field set is invalid")

    descriptor_raw = artifacts.get("input/session-input.json")
    if type(descriptor_raw) is not bytes:
        raise E4BoardCV2SessionBuildError("archive is missing its exact input descriptor bytes")
    try:
        descriptor = bundle._strict_object(descriptor_raw, "archived session input descriptor")
    except bundle.E4BoardCV2BundleError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc

    def member_bytes(relative: Any, label: str) -> bytes:
        try:
            path = bundle._safe_relative_path(relative, f"{label} path")
        except bundle.E4BoardCV2BundleError as exc:
            raise E4BoardCV2SessionBuildError(str(exc)) from exc
        member = f"input/evidence-root/{path}"
        raw = artifacts.get(member)
        if type(raw) is not bytes:
            raise E4BoardCV2SessionBuildError(f"archive is missing the {label} member: {member}")
        return raw

    direct_inputs = {
        "plan_sha256": (descriptor.get("plan"), "plan"),
        "capture_manifest_sha256": (descriptor.get("capture_manifest"), "capture manifest"),
        "templates_sha256": (descriptor.get("templates"), "reference templates"),
        "seed_receipt_sha256": (descriptor.get("seed_receipt"), "seed receipt"),
    }
    for field, (relative, label) in direct_inputs.items():
        if input_hashes.get(field) != _sha256(member_bytes(relative, label)):
            raise E4BoardCV2SessionBuildError(f"receipt input digest does not match archived {label} bytes")
    if input_hashes.get("descriptor_sha256") != _sha256(descriptor_raw):
        raise E4BoardCV2SessionBuildError("receipt descriptor digest does not match archived descriptor bytes")

    state_receipts = input_hashes.get("state_receipts")
    expected_states = {"preflight": "preflight", "runtime_preflight": "runtime_preflight", "postrun": "postrun"}
    if not isinstance(state_receipts, Mapping) or set(state_receipts) != set(expected_states):
        raise E4BoardCV2SessionBuildError("receipt state-receipt hash fields are invalid")
    for phase, descriptor_field in expected_states.items():
        if state_receipts.get(phase) != _sha256(member_bytes(descriptor.get(descriptor_field), f"{phase} receipt")):
            raise E4BoardCV2SessionBuildError(f"receipt {phase} digest does not match archived bytes")

    for field in ("transaction_evidence", "capture_evidence", "files"):
        rows = input_hashes.get(field)
        if not isinstance(rows, Mapping):
            raise E4BoardCV2SessionBuildError(f"receipt {field} hashes are malformed")
        for relative, digest in rows.items():
            if not isinstance(relative, str) or digest != _sha256(member_bytes(relative, f"{field} input")):
                raise E4BoardCV2SessionBuildError(f"receipt {field} digest does not match archived bytes: {relative}")

    expected_file_hashes = {
        relative: _sha256(raw)
        for relative, raw in result.input_files
    }
    if dict(input_hashes["files"]) != expected_file_hashes:
        raise E4BoardCV2SessionBuildError("receipt file inventory differs from exact archived input bytes")

    for member, digest in output_hashes.items():
        raw = artifacts.get(member)
        if type(raw) is not bytes or digest != _sha256(raw):
            raise E4BoardCV2SessionBuildError(f"receipt output digest does not match exact {member} member bytes")


def write_session_bundle_archive(
    destination: str | os.PathLike[str],
    result: BuiltE4BoardCV2Session,
) -> Path:
    """Atomically publish a reproducible ZIP bundle, refusing every overwrite.

    The archive is first completed in a temporary sibling, then linked into
    place with exclusive-create semantics.  If staging or publication fails,
    no partial PASS artifact appears at the requested destination.
    """
    if (not isinstance(result, BuiltE4BoardCV2Session)
            or not isinstance(result.build_receipt, Mapping)
            or result.build_receipt.get("result") != "PASS"):
        raise E4BoardCV2SessionBuildError("only a fully validated PASS result can be written")
    target = Path(destination).absolute()
    parent = target.parent.resolve(strict=True)
    target = parent / target.name
    if target.exists() or target.is_symlink():
        raise E4BoardCV2SessionBuildError("destination already exists; refusing to overwrite")
    _verify_built_archive_source_binding(result)

    artifacts = {
        "build-receipt.json": _report_bytes(result.build_receipt, "build receipt"),
        "archive-replay.json": result.archive_replay_bytes,
        "capture-finalizer.json": result.finalizer_report_bytes,
        "independent-replay.json": result.replay_report_bytes,
        "session.json": result.session_bytes,
        "input/session-input.json": result.input_descriptor_bytes,
    }
    for relative, payload in result.input_files:
        try:
            safe_relative = bundle._safe_relative_path(relative, "archive input path")
        except bundle.E4BoardCV2BundleError as exc:
            raise E4BoardCV2SessionBuildError(str(exc)) from exc
        archive_name = f"input/evidence-root/{safe_relative}"
        if archive_name in artifacts:
            raise E4BoardCV2SessionBuildError("archive input path collides with a report member")
        artifacts[archive_name] = payload
    _verify_archive_receipt_hashes(result, artifacts)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=parent,
    )
    os.close(fd)
    temporary = Path(temporary_name)
    published = False
    try:
        with zipfile.ZipFile(temporary, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, payload in sorted(artifacts.items()):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o600 << 16
                archive.writestr(info, payload)
        with temporary.open("rb+") as staged:
            os.fsync(staged.fileno())
        # os.link is an atomic create-if-absent operation on the same volume.
        # It fails if a destination appeared after the first existence check.
        os.link(temporary, target)
        published = True
    except FileExistsError as exc:
        raise E4BoardCV2SessionBuildError("destination appeared during publication; refusing to overwrite") from exc
    except OSError as exc:
        raise E4BoardCV2SessionBuildError(f"could not atomically publish session archive: {exc}") from exc
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            # The published hard link, if any, is already complete and safe.
            pass
    if not published:
        raise E4BoardCV2SessionBuildError("session archive was not published")
    return target


def _read_root_relative(root: Path, relative: str) -> bytes:
    """Read one normalized artifact path, rejecting symlinks and root escape."""
    try:
        rel = bundle._safe_relative_path(relative, "input artifact path")
    except bundle.E4BoardCV2BundleError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc
    candidate = root
    for part in Path(rel).parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise E4BoardCV2SessionBuildError("input artifact paths may not contain symlinks")
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise E4BoardCV2SessionBuildError("input artifact path is missing or escapes the evidence root") from exc
    if not resolved.is_file():
        raise E4BoardCV2SessionBuildError("input artifact path is not a regular file")
    return resolved.read_bytes()


def _load_cli_snapshot(descriptor_path: str | os.PathLike[str], evidence_root: str | os.PathLike[str]) -> dict[str, Any]:
    """Load each path named by a small relative-path descriptor exactly once."""
    descriptor_file = Path(descriptor_path).resolve(strict=True)
    root = Path(evidence_root).resolve(strict=True)
    if not root.is_dir():
        raise E4BoardCV2SessionBuildError("evidence root must be a directory")
    descriptor_bytes = descriptor_file.read_bytes()
    try:
        descriptor = bundle._strict_object(descriptor_bytes, "session input descriptor")
    except bundle.E4BoardCV2BundleError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc
    if (set(descriptor) != _INPUT_DESCRIPTOR_FIELDS
            or descriptor.get("schema") != INPUT_DESCRIPTOR_SCHEMA):
        raise E4BoardCV2SessionBuildError("input descriptor schema or field set is not exact")
    ports = descriptor.get("ports_by_board")
    if not isinstance(ports, Mapping) or set(ports) != {"Board A", "Board B", "Board C"}:
        raise E4BoardCV2SessionBuildError("input descriptor requires explicit A/B/C port identities")

    cache: dict[str, bytes] = {}

    def read(relative: Any, label: str) -> bytes:
        if not isinstance(relative, str):
            raise E4BoardCV2SessionBuildError(f"input descriptor {label} must be a relative POSIX path")
        try:
            normalized = bundle._safe_relative_path(relative, f"input descriptor {label}")
        except bundle.E4BoardCV2BundleError as exc:
            raise E4BoardCV2SessionBuildError(str(exc)) from exc
        if normalized not in cache:
            cache[normalized] = _read_root_relative(root, normalized)
        return cache[normalized]

    plan_raw = read(descriptor["plan"], "plan")
    capture_raw = read(descriptor["capture_manifest"], "capture_manifest")
    templates_raw = read(descriptor["templates"], "templates")
    seed_raw = read(descriptor["seed_receipt"], "seed_receipt")
    prepare_path = descriptor["prepare_terminal"]
    restore_path = descriptor["restore_terminal"]
    prepare_raw = read(prepare_path, "prepare_terminal")
    restore_raw = read(restore_path, "restore_terminal")
    try:
        prepare_doc = bundle._strict_object(prepare_raw, "prepare terminal")
        restore_doc = bundle._strict_object(restore_raw, "restore terminal")
        prepare_dir = prepare_doc.get("journal_relative_dir")
        restore_dir = restore_doc.get("journal_relative_dir")
        if not isinstance(prepare_dir, str) or not isinstance(restore_dir, str):
            raise ValueError("transaction terminal has no journal directory")
        prepare_journal = bundle._safe_relative_path(f"{prepare_dir}/events.jsonl", "prepare journal path")
        restore_journal = bundle._safe_relative_path(f"{restore_dir}/events.jsonl", "restore journal path")
    except (bundle.E4BoardCV2BundleError, ValueError) as exc:
        raise E4BoardCV2SessionBuildError(f"transaction terminal cannot locate its journal: {exc}") from exc
    transaction_files = {
        prepare_path: prepare_raw,
        prepare_journal: read(prepare_journal, "prepare journal"),
        restore_path: restore_raw,
        restore_journal: read(restore_journal, "restore journal"),
    }

    physical = {
        "seed_receipt_bytes": seed_raw,
        "ports_by_board": dict(ports),
        "transaction_evidence_files": transaction_files,
        "prepare_terminal_path": prepare_path,
        "restore_terminal_path": restore_path,
        "preflight_receipt_bytes": read(descriptor["preflight"], "preflight"),
        "runtime_preflight_receipt_bytes": read(descriptor["runtime_preflight"], "runtime_preflight"),
        "postrun_receipt_bytes": read(descriptor["postrun"], "postrun"),
    }
    try:
        capture_doc = finalizer._parse_json(capture_raw, "incomplete capture manifest")
    except finalizer.E4BoardCV2FinalizerError as exc:
        raise E4BoardCV2SessionBuildError(str(exc)) from exc
    records = capture_doc.get("records")
    if not isinstance(records, list):
        raise E4BoardCV2SessionBuildError("capture manifest records are not an array")
    rows: dict[str, bytes] = {}
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise E4BoardCV2SessionBuildError(f"capture row {index} is not an object")
        for kind in ("raw", "sidecar", "metadata", "cf32", "cf32_metadata", "source_state", "binding"):
            reference = record.get(kind)
            if not isinstance(reference, dict):
                raise E4BoardCV2SessionBuildError(f"capture row {index} lacks its {kind} reference")
            relative = reference.get("path")
            if not isinstance(relative, str):
                raise E4BoardCV2SessionBuildError(f"capture row {index} {kind} path is missing")
            rows[relative] = read(relative, f"capture row {index} {kind}")

    return {
        "input_descriptor_bytes": descriptor_bytes,
        "plan_bytes": plan_raw,
        "capture_manifest_bytes": capture_raw,
        "evidence_files": rows,
        "templates_bytes": templates_raw,
        "physical_evidence_bundle": physical,
        "descriptor_sha256": _sha256(descriptor_bytes),
        "input_read_count": len(cache),
    }


def main(argv: list[str] | None = None) -> int:
    """Build a session archive from a reviewed relative-path input descriptor."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="relative-path JSON input descriptor")
    parser.add_argument("--evidence-root", required=True, help="root directory for all evidence paths")
    parser.add_argument("--output", required=True, help="new ZIP archive path; existing destinations are rejected")
    args = parser.parse_args(argv)
    try:
        snapshot = _load_cli_snapshot(args.input, args.evidence_root)
        result = build_e4_board_c_v2_session(
            plan_bytes=snapshot["plan_bytes"],
            capture_manifest_bytes=snapshot["capture_manifest_bytes"],
            evidence_files=snapshot["evidence_files"],
            templates_bytes=snapshot["templates_bytes"],
            physical_evidence_bundle=snapshot["physical_evidence_bundle"],
            input_descriptor_bytes=snapshot["input_descriptor_bytes"],
        )
        destination = write_session_bundle_archive(args.output, result)
        archive_digest = hashlib.sha256()
        with destination.open("rb") as archive_file:
            for chunk in iter(lambda: archive_file.read(1024 * 1024), b""):
                archive_digest.update(chunk)
        print(json.dumps({
            "result": "PASS", "archive": str(destination),
            "archive_sha256": archive_digest.hexdigest(),
            "session_sha256": _sha256(result.session_bytes),
            "descriptor_sha256": result.build_receipt["input_sha256"]["descriptor_sha256"],
            "input_files_read_once": snapshot["input_read_count"],
            "physical_operations": "NONE", "hardware_accessed": False,
            "radio_emission": False,
        }, separators=(",", ":")))
        return 0
    except (E4BoardCV2SessionBuildError, OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({
            "result": "FAIL", "error": str(exc), "physical_operations": "NONE",
            "hardware_accessed": False, "radio_emission": False,
        }, separators=(",", ":")), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
