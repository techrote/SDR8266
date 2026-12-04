"""Explicitly freeze a Board C v2 plan after a reviewed toolchain is ready.

Importing this module is inert.  ``freeze_board_c_v2_plan`` is the only entry
point that can request seed bytes, and it first requires a PASS review receipt
whose full source inventory matches the registered path set and whose
``toolchain_qualified`` and ``session_ready`` flags are both true.  The
function returns canonical plan and receipt bytes; it never writes files,
opens hardware, or performs serial operations.

The review receipt is an attestation supplied by the caller, not a digital
signature or proof of physical state. Its source-review and exact-PR
qualification fields are schema-checked and hash-bound, but this offline
module cannot query GitHub or authenticate the reviewer. The downstream live
adapter must rehash every identity in ``required_source_identities`` and
verify exact firmware images before it constructs a physical contract. The registered
source inventory includes the physical capture/state/replay modules, their
runtime dependencies, focused test files, exact board images and build
receipts. Any code, test, image or receipt change requires a fresh review
receipt before a production seed draw.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import e4_board_c_v2_executable_plan as schedule_generator
from . import e4_board_c_v2_finalizer as finalizer
from . import e4_board_c_v2_plan as plan_validator
from . import e4_board_c_v2_replay_oracle as replay_oracle


TOOLCHAIN_REVIEW_SCHEMA = "sdr8266-e4-board-c-v2-toolchain-review-v1"
SEED_RECEIPT_SCHEMA = "sdr8266-e4-board-c-v2-seed-draw-receipt-v1"
FROZEN_PLAN_SCHEMA = finalizer.PLAN_SCHEMA
FROZEN_PLAN_STATUS = "FROZEN_EXECUTABLE"
FROZEN_PLAN_CLAIM_CLASS = "FROZEN_EXECUTABLE_PLAN"
FROZEN_PLAN_REASON = (
    "The bound source-review and exact-PR qualification attestations, complete reviewed-source inventory, and "
    "production host-OS CSPRNG seed are recorded in this frozen artifact. This plan is eligible only for the bounded operation described "
    "here after fresh operation-time A/B/C identity and radio-off checks. Physical execution remains NOT-RUN; "
    "capture integrity, source association, information recovery, and calibrated RF interpretation remain separate "
    "gates. The plan makes no calibrated RF claim."
)
FROZEN_COMPLETED_BEFORE_PHYSICAL_EXECUTION = (
    "The qualification attestation records successful required host, firmware, and Windows/Linux offline-lab jobs for one exact PR head/base before this seed was drawn.",
    "An independent review recorded exact hashes for the complete registered 75-path source, test, firmware, and build inventory.",
    "The host OS CSPRNG seed, canonical 36-row plan, schedule digest, and detached receipt were generated and accepted by the frozen-plan validator, capture-finalizer admission, and independent replay admission.",
)
FROZEN_REQUIRED_BEFORE_PHYSICAL_EXECUTION = (
    "Immediately before preparation, re-enumerate endpoints and positively identify only Boards A/B/C; verify current locators, exact original image identities, role-specific baud profiles, and radio-off state. Record the original-state receipt bound to the plan and selected ports. Do not open unmatched or excluded endpoints.",
    "Prepare only the pinned Board B/Board C session images and require an anchored READY prepare terminal and journal. Before capture, require the plan/port-bound original-state receipt and a fresh plan/port-bound runtime_preflight receipt with all boards identified and radio-off.",
    "Only after those receipts pass, execute the single frozen 36-row schedule without retries or replacements, enforcing the plan's bounded TX and stop behavior.",
    "Restore all original images, verify exact image readback and all source/receiver radio-off states, record the plan/port-bound postrun state receipt, then finalize the archived bytes and run independent replay.",
)
SEED_STATUS = "HOST_CSPRNG_SEED_RECORDED"
SEED_DOMAIN = "unsigned big-endian uint32 in 1..2^32-1; zero draws are rejected"
SEED_ENCODING = "unsigned big-endian uint32"
MAX_SEED_DRAW_ATTEMPTS = 64
QUALIFIED_REPOSITORY = "techrote/SDR8266"
QUALIFIED_PR_NUMBER = 28
REQUIRED_QUALIFICATION_RUNS = {
    "push_qualification": {
        "workflow_file": ".github/workflows/qualification.yml",
        "event": "push",
        "jobs": {"host-windows": "success", "firmware": "success"},
    },
    "pr_qualification": {
        "workflow_file": ".github/workflows/qualification.yml",
        "event": "pull_request",
        "jobs": {"host-windows": "success", "firmware": "success"},
    },
    "receiver_inference_offline_lab": {
        "workflow_file": ".github/workflows/receiver-inference.yml",
        "event": "pull_request",
        "jobs": {"ubuntu-24.04": "success", "windows-latest": "success"},
    },
}

REPO_ROOT = Path(__file__).resolve().parents[2]
DRAFT_PATH = "research/receiver-inference-002/e4-board-c-replication-draft-plan.json"
METHOD_PATH = "research/receiver-inference-002/E4-BOARD-C-REPLICATION-DRAFT.md"
TEMPLATE_PATH = "research/receiver-inference-002/e4-prospective-templates.json"
GENERATOR_PATH = "python/sdr8266/e4_board_c_v2_executable_plan.py"
PLAN_VALIDATOR_PATH = "python/sdr8266/e4_board_c_v2_plan.py"
FREEZER_PATH = "python/sdr8266/e4_board_c_v2_freeze.py"
FINALIZER_PATH = "python/sdr8266/e4_board_c_v2_finalizer.py"
BUNDLE_FINALIZER_PATH = "python/sdr8266/e4_board_c_v2_bundle.py"
SESSION_BUILDER_PATH = "python/sdr8266/e4_board_c_v2_session.py"
PHYSICAL_REPLAY_PATH = "python/sdr8266/e4_board_c_v2_physical_replay.py"
CAPTURE_REPLAY_ORACLE_PATH = "python/sdr8266/e4_board_c_v2_replay_oracle.py"
CAPTURE_PATH = "python/sdr8266/e4_board_c_v2_capture.py"
STATE_RECEIPT_PATH = "python/sdr8266/e4_board_c_v2_state.py"
IDENTITY_PATH = "python/sdr8266/e4_board_c_v2_identity.py"
PROVISION_PATH = "python/sdr8266/e4_board_c_v2_provision.py"
SIMULATOR_PATH = "python/sdr8266/e4_board_c_v2_transaction.py"
JOURNAL_PATH = "python/sdr8266/e4_board_c_v2_journal.py"
LIVE_CONTROLLER_PATH = "python/sdr8266/e4_board_c_v2_live.py"
DRAFT_ORACLE_PATH = "tests/e4_board_c_v2_plan_oracle.py"
EXECUTABLE_PLAN_ORACLE_PATH = "tests/e4_board_c_v2_executable_plan_oracle.py"
IDENTITY_TOOL_PATH = "tools/e4_board_c_v2_identity.py"

RUNTIME_DEPENDENCY_PATHS = (
    "python/sdr8266/ask.py",
    "python/sdr8266/artifacts.py",
    "python/sdr8266/formats.py",
    "python/sdr8266/pilot.py",
    "python/sdr8266/protocol.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/receipt_redaction.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
)

REVIEW_TEST_PATHS = (
    "tests/test_e4_board_c_v2_capture.py",
    "tests/test_e4_board_c_v2_executable_plan.py",
    "tests/test_e4_board_c_v2_finalizer.py",
    "tests/test_e4_board_c_v2_freeze.py",
    "tests/test_e4_board_c_v2_identity.py",
    "tests/test_e4_board_c_v2_journal.py",
    "tests/test_e4_board_c_v2_live.py",
    "tests/test_e4_board_c_v2_physical_replay.py",
    "tests/test_e4_board_c_v2_plan.py",
    "tests/test_e4_board_c_v2_provision.py",
    "tests/test_e4_board_c_v2_replay_oracle.py",
    "tests/test_e4_board_c_v2_session.py",
    "tests/test_e4_board_c_v2_state.py",
    "tests/test_e4_board_c_v2_transaction.py",
)

REVIEW_FIRMWARE_PATHS = (
    "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
    "dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin",
    "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
    "dist/rx-0.1.10/sdr8266-rx-iqest-0.1.10.bin",
    "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
    "evidence/build/rx-rawburst-0.1.3.json",
    "evidence/build/tx-fixed-2412-0.1.16.json",
    "evidence/build/tx-fixed-2412-0.1.18.json",
    "evidence/build/rx-iqest-0.1.10.json",
    "evidence/build/rx-rawburst-460800-0.1.5.json",
    "evidence/build/pinned-firmware-provenance.json",
)

REVIEW_FIRMWARE_PROVENANCE_PATHS = (
    ".gitattributes",
    ".github/workflows/qualification.yml",
    "requirements-build.txt",
    "requirements.txt",
    "research/receiver-inference-002/PINNED-FIRMWARE-PROVENANCE.md",
    "tools/firmware_receipts.py",
    "tools/qualify_pinned_firmware_provenance.py",
    "tools/pinned_firmware_provenance_candidates.json",
    "tests/test_firmware_receipts.py",
    "tests/test_pinned_firmware_provenance.py",
    "tests/test_txcontrol.py",
)

REVIEW_QUALIFICATION_PATHS = (
    ".github/workflows/receiver-inference.yml",
)

PRIMARY_NODE_ANALYSIS_PATH = "research/receiver-inference-002/e4_prospective_holdout.mjs"
PRIMARY_PYTHON_ANALYSIS_PATH = "tests/e4_prospective_holdout_oracle.py"
ALIGNED_ENERGY_METHOD_PATH = "research/receiver-inference-002/E4-IQ-ALIGNED-ENERGY-METHOD.md"
ALIGNED_ENERGY_NODE_PATH = "research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs"
ALIGNED_ENERGY_PYTHON_PATH = "research/receiver-inference-002/e4_iq_energy_coupling_oracle.py"
FIXED_LAG_METHOD_PATH = "research/receiver-inference-002/E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md"
FIXED_LAG_NODE_PATH = "research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs"
FIXED_LAG_PYTHON_PATH = "research/receiver-inference-002/e4_iq_energy_fixed_lag_oracle.py"

ANALYSIS_SOURCE_PATHS = (
    PRIMARY_NODE_ANALYSIS_PATH,
    PRIMARY_PYTHON_ANALYSIS_PATH,
    ALIGNED_ENERGY_NODE_PATH,
    ALIGNED_ENERGY_PYTHON_PATH,
    FIXED_LAG_NODE_PATH,
    FIXED_LAG_PYTHON_PATH,
)

# This is the exact review inventory for the current Board C v2 bundle. The
# live adapter rechecks every entry, including the physical capture writer,
# state/receipt logic, transport dependencies, focused tests and the exact
# session/restore images with their build receipts. Any change invalidates a
# frozen review receipt and requires a fresh review before a real seed draw.
REQUIRED_REVIEW_SOURCE_PATHS = tuple(sorted({
    DRAFT_PATH,
    METHOD_PATH,
    TEMPLATE_PATH,
    GENERATOR_PATH,
    PLAN_VALIDATOR_PATH,
    FREEZER_PATH,
    FINALIZER_PATH,
    BUNDLE_FINALIZER_PATH,
    SESSION_BUILDER_PATH,
    PHYSICAL_REPLAY_PATH,
    CAPTURE_REPLAY_ORACLE_PATH,
    CAPTURE_PATH,
    STATE_RECEIPT_PATH,
    IDENTITY_PATH,
    PROVISION_PATH,
    SIMULATOR_PATH,
    JOURNAL_PATH,
    LIVE_CONTROLLER_PATH,
    DRAFT_ORACLE_PATH,
    EXECUTABLE_PLAN_ORACLE_PATH,
    IDENTITY_TOOL_PATH,
    *RUNTIME_DEPENDENCY_PATHS,
    *REVIEW_TEST_PATHS,
    *REVIEW_FIRMWARE_PATHS,
    *REVIEW_FIRMWARE_PROVENANCE_PATHS,
    *REVIEW_QUALIFICATION_PATHS,
    *ANALYSIS_SOURCE_PATHS,
}))

# Firmware images are the only binary entries in the reviewed source
# inventory. Hash them byte-for-byte; normalize CRLF to LF for every other
# registered source path so Windows checkout settings cannot change source
# identities.
BINARY_REVIEW_SOURCE_PATHS = frozenset(
    path for path in REQUIRED_REVIEW_SOURCE_PATHS if path.lower().endswith(".bin")
)

BYTE_VALIDATED_SOURCE_PATHS = tuple(sorted({
    DRAFT_PATH,
    METHOD_PATH,
    TEMPLATE_PATH,
    GENERATOR_PATH,
    *ANALYSIS_SOURCE_PATHS,
}))

DEFAULT_PLAN_OUTPUT_PATH = "executable-plan.json"
DEFAULT_SEED_RECEIPT_OUTPUT_PATH = "seed-draw-receipt.json"


class E4BoardCV2FreezeError(ValueError):
    """Raised when the reviewed source bundle or frozen plan is inconsistent."""


class E4BoardCV2SeedDrawError(E4BoardCV2FreezeError):
    """Raised when seed bytes cannot produce a valid nonzero uint32."""

    def __init__(self, message: str, raw_seed_draws: Sequence[bytes] = ()) -> None:
        super().__init__(message)
        self.raw_seed_draws_hex = tuple(draw.hex() for draw in raw_seed_draws)


@dataclass(frozen=True)
class FrozenPlanBundle:
    """Canonical plan and detached seed receipt returned by an explicit freeze."""

    plan: Mapping[str, Any]
    plan_bytes: bytes
    plan_sha256: str
    seed_receipt: Mapping[str, Any]
    seed_receipt_bytes: bytes
    seed_receipt_sha256: str
    schedule_sha256: str
    seed: int
    required_source_identities: tuple[Mapping[str, str], ...]
    test_fixture_only: bool


@dataclass(frozen=True)
class ValidatedFrozenPlan(FrozenPlanBundle):
    """A frozen bundle accepted by both Board C v2 plan admission paths."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.replace(b"\r\n", b"\n"))


def _compact_json_sha256(value: Any) -> str:
    encoded = json.dumps(
        value, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return _sha256(encoded)


def _serialize_json(value: Any) -> bytes:
    try:
        return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise E4BoardCV2FreezeError("artifact is not finite UTF-8 JSON") from exc


def _stable_json_bytes(value: Any) -> bytes:
    def stable(item: Any) -> Any:
        if isinstance(item, dict):
            return {key: stable(item[key]) for key in sorted(item)}
        if isinstance(item, list):
            return [stable(element) for element in item]
        return item

    try:
        return json.dumps(
            stable(value), separators=(",", ":"), ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise E4BoardCV2FreezeError("review receipt is not finite UTF-8 JSON") from exc


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise E4BoardCV2FreezeError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise E4BoardCV2FreezeError(f"non-finite JSON number is not permitted: {value}")


def _parse_json_object(data: bytes, label: str) -> dict[str, Any]:
    if type(data) is not bytes:
        raise E4BoardCV2FreezeError(f"{label} must be supplied as immutable bytes")
    try:
        value = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonfinite,
        )
    except E4BoardCV2FreezeError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise E4BoardCV2FreezeError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise E4BoardCV2FreezeError(f"{label} root must be an object")
    return value


def _valid_sha(value: Any, label: str) -> str:
    if (not isinstance(value, str) or value != value.lower()
            or not re.fullmatch(r"[0-9a-f]{64}", value)):
        raise E4BoardCV2FreezeError(f"{label} must be a lowercase SHA-256")
    return value


def _utc_timestamp(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise E4BoardCV2FreezeError(f"{label} must be an explicit UTC ISO-8601 value ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise E4BoardCV2FreezeError(f"{label} is not valid ISO-8601 UTC") from exc
    if parsed.utcoffset() != timedelta(0):
        raise E4BoardCV2FreezeError(f"{label} must use UTC")
    return value


def _copy_json_mapping(value: Mapping[str, Any], label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise E4BoardCV2FreezeError(f"{label} must be a mapping")
    try:
        copied = json.loads(_stable_json_bytes(dict(value)).decode("utf-8"))
    except E4BoardCV2FreezeError:
        raise
    if not isinstance(copied, dict):
        raise E4BoardCV2FreezeError(f"{label} must be a JSON object")
    return copied


def _read_path_bytes(relative_path: str) -> bytes:
    if (not isinstance(relative_path, str) or "\\" in relative_path or ":" in relative_path
            or Path(relative_path).is_absolute()
            or any(part in {"", ".", ".."} for part in relative_path.split("/"))):
        raise E4BoardCV2FreezeError("source path is not a safe repository-relative POSIX path")
    path = REPO_ROOT.joinpath(*relative_path.split("/"))
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(REPO_ROOT.resolve())
        return resolved.read_bytes()
    except (OSError, ValueError) as exc:
        raise E4BoardCV2FreezeError(f"required source is unavailable: {relative_path}") from exc


def _review_receipt_bytes(value: Mapping[str, Any] | bytes) -> tuple[dict[str, Any], bytes]:
    if type(value) is bytes:
        parsed = _parse_json_object(value, "toolchain review receipt")
        if _serialize_json(parsed) != value:
            raise E4BoardCV2FreezeError("toolchain review receipt must use canonical JSON bytes")
        return parsed, value
    parsed = _copy_json_mapping(value, "toolchain review receipt")
    return parsed, _serialize_json(parsed)


def _context(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise E4BoardCV2FreezeError("draw context must be supplied explicitly")
    draw_tool = value.get("draw_tool")
    host_runtime = value.get("host_runtime")
    if not isinstance(draw_tool, str) or not draw_tool.strip():
        raise E4BoardCV2FreezeError("draw context requires a nonempty draw_tool")
    if (not isinstance(host_runtime, Mapping) or not host_runtime
            or any(not isinstance(key, str) or not key.strip() for key in host_runtime)
            or any(not isinstance(item, str) or not item.strip() for item in host_runtime.values())):
        raise E4BoardCV2FreezeError("draw context requires nonempty string host_runtime fields")
    return {
        "draw_tool": draw_tool.strip(),
        "timestamp_utc": _utc_timestamp(value.get("timestamp_utc"), "draw timestamp_utc"),
        "host_runtime": _copy_json_mapping(host_runtime, "host_runtime"),
    }


def _source_identity(path: str, data: bytes) -> dict[str, str]:
    if type(data) is not bytes:
        raise E4BoardCV2FreezeError(f"source bytes for {path} must be immutable bytes")
    return {"path": path, "sha256": _source_sha256(path, data)}


def _source_sha256(path: str, data: bytes) -> str:
    """Hash one registered source using stable text or exact binary semantics."""
    if type(path) is not str or type(data) is not bytes:
        raise E4BoardCV2FreezeError("source path and bytes have invalid types")
    if path in BINARY_REVIEW_SOURCE_PATHS:
        return _sha256(data)
    if b"\x00" in data:
        raise E4BoardCV2FreezeError(f"non-binary reviewed source contains a NUL byte: {path}")
    return _canonical_text_sha256(data)


def _current_required_source_identity_map(
    repo_root: str | Path = REPO_ROOT,
) -> dict[str, str]:
    """Read the exact registered inventory and return normalized identities."""
    try:
        root = Path(repo_root).resolve(strict=True)
    except OSError as exc:
        raise E4BoardCV2FreezeError("review source root is unavailable") from exc
    identities: dict[str, str] = {}
    for relative in REQUIRED_REVIEW_SOURCE_PATHS:
        candidate = root
        for part in Path(relative).parts:
            candidate = candidate / part
            if candidate.is_symlink():
                raise E4BoardCV2FreezeError(f"reviewed source path may not contain a symlink: {relative}")
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root)
            if not resolved.is_file():
                raise OSError("not a regular file")
            raw = resolved.read_bytes()
        except (OSError, ValueError) as exc:
            raise E4BoardCV2FreezeError(f"reviewed source is unavailable: {relative}") from exc
        identities[relative] = _source_sha256(relative, raw)
    return identities


def _source_inputs(
    *,
    draft_bytes: bytes,
    method_bytes: bytes,
    generator_bytes: bytes,
    template_bytes: bytes,
    analysis_source_bytes: Mapping[str, bytes],
) -> tuple[dict[str, bytes], list[dict[str, str]]]:
    if type(analysis_source_bytes) is not dict and not isinstance(analysis_source_bytes, Mapping):
        raise E4BoardCV2FreezeError("analysis_source_bytes must map exact registered paths to bytes")
    if set(analysis_source_bytes) != set(ANALYSIS_SOURCE_PATHS):
        raise E4BoardCV2FreezeError("analysis_source_bytes must contain exactly the registered analysis paths")
    sources = {
        DRAFT_PATH: draft_bytes,
        METHOD_PATH: method_bytes,
        GENERATOR_PATH: generator_bytes,
        TEMPLATE_PATH: template_bytes,
        **dict(analysis_source_bytes),
    }
    if set(sources) != set(BYTE_VALIDATED_SOURCE_PATHS):
        raise E4BoardCV2FreezeError("registered byte-source inventory is inconsistent")
    identities = [_source_identity(path, sources[path]) for path in BYTE_VALIDATED_SOURCE_PATHS]
    return sources, identities


def _validate_review_attestations(
    review: Mapping[str, Any],
    normalized_rows: Sequence[Mapping[str, str]],
    seed_timestamp_utc: str,
) -> None:
    """Require explicit source-review and exact-PR qualification evidence before a seed draw."""
    source_review = review.get("source_review")
    if not isinstance(source_review, Mapping) or source_review.get("decision") != "PASS":
        raise E4BoardCV2FreezeError("review receipt lacks a PASS source_review attestation")
    source_map = {row["path"]: row["sha256"] for row in normalized_rows}
    if (source_review.get("reviewed_paths") != len(REQUIRED_REVIEW_SOURCE_PATHS)
            or source_review.get("manifest_sha256") != _compact_json_sha256(list(normalized_rows))
            or source_review.get("method_sha256") != source_map.get(METHOD_PATH)
            or source_review.get("draft_sha256") != source_map.get(DRAFT_PATH)):
        raise E4BoardCV2FreezeError("source_review attestation does not match the current registered inventory")
    reviewers = source_review.get("independent_reviewers")
    if (not isinstance(reviewers, list) or not reviewers
            or any(not isinstance(item, str) or not item.strip() for item in reviewers)
            or len(set(reviewers)) != len(reviewers)
            or not isinstance(source_review.get("decision_summary"), str)
            or not source_review["decision_summary"].strip()):
        raise E4BoardCV2FreezeError("source_review attestation lacks independent reviewer details")

    checks = review.get("qualification_checks")
    if (not isinstance(checks, Mapping)
            or checks.get("repository") != QUALIFIED_REPOSITORY
            or checks.get("pr_number") != QUALIFIED_PR_NUMBER):
        raise E4BoardCV2FreezeError("review receipt lacks exact PR #28 qualification evidence")
    head = checks.get("pr_head")
    base = checks.get("pr_base_head")
    if (not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head)
            or not isinstance(base, str) or not re.fullmatch(r"[0-9a-f]{40}", base)
            or head == base):
        raise E4BoardCV2FreezeError("qualification evidence must bind exact PR head and base commits")
    if (source_review.get("reviewed_head") != head
            or source_review.get("reviewed_base_head") != base):
        raise E4BoardCV2FreezeError("source review is not bound to the qualified PR head and base")

    checked_at = checks.get("checked_at_utc")
    _utc_timestamp(checked_at, "qualification_checks.checked_at_utc")
    reviewed_at = review.get("reviewed_at_utc")
    _utc_timestamp(reviewed_at, "reviewed_at_utc")
    seed_at = _utc_timestamp(seed_timestamp_utc, "seed timestamp_utc")
    checked_dt = datetime.fromisoformat(checked_at[:-1] + "+00:00")
    reviewed_dt = datetime.fromisoformat(reviewed_at[:-1] + "+00:00")
    seed_dt = datetime.fromisoformat(seed_at[:-1] + "+00:00")
    if checked_dt > reviewed_dt or reviewed_dt > seed_dt:
        raise E4BoardCV2FreezeError("qualification, source review, and seed timestamps are out of order")

    run_ids: set[int] = set()
    for run_name, expectation in REQUIRED_QUALIFICATION_RUNS.items():
        run = checks.get(run_name)
        if (not isinstance(run, Mapping)
                or type(run.get("run_id")) is not int or run["run_id"] <= 0
                or run.get("conclusion") != "success"):
            raise E4BoardCV2FreezeError(
                f"exact-head qualification is not PASS for required workflow: {run_name}"
            )
        if run["run_id"] in run_ids:
            raise E4BoardCV2FreezeError("qualification run IDs must be distinct")
        run_ids.add(run["run_id"])
        if (run.get("workflow_file") != expectation["workflow_file"]
                or run.get("event") != expectation["event"]
                or run.get("head_sha") != head
                or run.get("base_sha") != (base if expectation["event"] == "pull_request" else None)
                or run.get("jobs") != expectation["jobs"]):
            raise E4BoardCV2FreezeError(
                f"qualification run {run_name} is not bound to its required event, head/base, workflow, and jobs"
            )
        completed_at = run.get("completed_at_utc")
        _utc_timestamp(completed_at, f"qualification_checks.{run_name}.completed_at_utc")
        completed_dt = datetime.fromisoformat(completed_at[:-1] + "+00:00")
        if completed_dt > checked_dt:
            raise E4BoardCV2FreezeError("qualification run completed after its recorded verification time")


def _validate_review_receipt(
    value: Mapping[str, Any] | bytes,
    source_identities: Sequence[Mapping[str, str]],
    *,
    seed_timestamp_utc: str,
) -> tuple[dict[str, Any], bytes, str, tuple[dict[str, str], ...]]:
    review, review_bytes = _review_receipt_bytes(value)
    if (review.get("schema") != TOOLCHAIN_REVIEW_SCHEMA
            or review.get("status") != "PASS"
            or review.get("toolchain_qualified") is not True
            or review.get("session_ready") is not True):
        raise E4BoardCV2FreezeError(
            "seed draw requires a PASS toolchain review with toolchain_qualified=true and session_ready=true"
        )
    review_id = review.get("review_id")
    reviewer = review.get("reviewer")
    if not isinstance(review_id, str) or not review_id.strip():
        raise E4BoardCV2FreezeError("toolchain review receipt requires a nonempty review_id")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise E4BoardCV2FreezeError("toolchain review receipt requires a nonempty reviewer")
    _utc_timestamp(review.get("reviewed_at_utc"), "reviewed_at_utc")

    expected_paths = set(REQUIRED_REVIEW_SOURCE_PATHS)
    rows = review.get("required_source_identities")
    if not isinstance(rows, list) or len(rows) != len(expected_paths):
        raise E4BoardCV2FreezeError("review receipt must pin the complete registered source inventory")
    normalized_rows: list[dict[str, str]] = []
    observed_paths: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping) or set(row) != {"path", "sha256"}:
            raise E4BoardCV2FreezeError(f"review source identity {index} must contain only path and sha256")
        path = row.get("path")
        if not isinstance(path, str) or path not in expected_paths or path in observed_paths:
            raise E4BoardCV2FreezeError(f"review source identity {index} has an unknown or duplicate path")
        observed_paths.add(path)
        normalized_rows.append({"path": path, "sha256": _valid_sha(row.get("sha256"), f"review source {path}")})
    if observed_paths != expected_paths:
        raise E4BoardCV2FreezeError("review receipt source paths differ from the exact registered inventory")
    normalized_rows.sort(key=lambda row: row["path"])

    _validate_review_attestations(review, normalized_rows, seed_timestamp_utc)

    # A PASS review is useful only while every reviewed source is unchanged.
    # The seed drawer is the boundary before which the full operational,
    # firmware, test, image, and build-receipt inventory must be rehashed.
    # Checking only the files used to regenerate the randomized schedule could
    # otherwise consume a production seed under a stale physical adapter or
    # firmware identity; the later live gate would reject it, but too late.
    for row in normalized_rows:
        current_bytes = _read_path_bytes(row["path"])
        if _source_sha256(row["path"], current_bytes) != row["sha256"]:
            raise E4BoardCV2FreezeError(
                f"review receipt hash does not match current source bytes: {row['path']}"
            )

    supplied_by_path = {item["path"]: item["sha256"] for item in source_identities}
    for path, digest in supplied_by_path.items():
        reviewed_digest = next(row["sha256"] for row in normalized_rows if row["path"] == path)
        if reviewed_digest != digest:
            raise E4BoardCV2FreezeError(f"review receipt hash does not match supplied source bytes: {path}")
    review_sha256 = _sha256(_stable_json_bytes(review))
    return review, review_bytes, review_sha256, tuple(normalized_rows)


def _validate_draft_inputs(
    draft_bytes: bytes,
    template_bytes: bytes,
    method_bytes: bytes,
    generator_bytes: bytes,
) -> tuple[dict[str, Any], dict[str, str]]:
    draft = _parse_json_object(draft_bytes, "pinned Board C draft")
    if plan_validator._canonical_text_sha256(draft_bytes) != plan_validator.PINNED_DRAFT_PLAN_SHA256:
        raise E4BoardCV2FreezeError("draft bytes differ from the pinned Board C draft")
    if (draft.get("schema") != plan_validator.PLAN_SCHEMA
            or draft.get("draft_status") != "DRAFT_NOT_EXECUTABLE"
            or draft.get("claim_class") != "DRAFT_PREREGISTRATION_NO_HARDWARE"
            or draft.get("physical_operations") != "NOT_RUN"
            or draft.get("hardware_accessed") is not False
            or draft.get("radio_emission") is not False):
        raise E4BoardCV2FreezeError("base plan must remain the pinned non-executable draft")
    if plan_validator._canonical_text_sha256(template_bytes) != draft.get("reference_template_sha256"):
        raise E4BoardCV2FreezeError("template bytes do not match the draft's frozen template identity")
    try:
        plan_validator._validate_roles_and_profiles(draft)
        plan_validator._validate_schedule(draft)
    except (plan_validator.E4BoardCPlanError, KeyError, TypeError, ValueError) as exc:
        raise E4BoardCV2FreezeError("pinned draft failed its registered role/profile/schedule checks") from exc

    canonical_inputs = {
        "draft_sha256": plan_validator._canonical_text_sha256(draft_bytes),
        "method_sha256": _canonical_text_sha256(method_bytes),
        "generator_sha256": _canonical_text_sha256(generator_bytes),
        "template_sha256": _canonical_text_sha256(template_bytes),
    }
    return draft, canonical_inputs


def _analysis_identities(analysis_source_bytes: Mapping[str, bytes]) -> list[dict[str, str]]:
    identities = [
        {"path": path, "sha256": _canonical_text_sha256(analysis_source_bytes[path])}
        for path in ANALYSIS_SOURCE_PATHS
    ]
    return sorted(identities, key=lambda row: row["path"])


def _draw_seed(
    seed_bytes_drawer: Callable[[int], bytes],
    *,
    max_attempts: int = MAX_SEED_DRAW_ATTEMPTS,
) -> tuple[list[bytes], int, int]:
    if not callable(seed_bytes_drawer):
        raise E4BoardCV2SeedDrawError("seed_bytes_drawer must be callable")
    if type(max_attempts) is not int or max_attempts < 1:
        raise E4BoardCV2SeedDrawError("max_attempts must be a positive integer")
    draws: list[bytes] = []
    for attempt in range(max_attempts):
        try:
            draw = seed_bytes_drawer(4)
        except Exception as exc:  # noqa: BLE001 - preserve a bounded, safe draw failure
            raise E4BoardCV2SeedDrawError(
                f"seed byte drawer failed at draw {attempt}", draws,
            ) from exc
        if type(draw) is not bytes or len(draw) != 4:
            raise E4BoardCV2SeedDrawError(
                f"seed draw {attempt} must be exactly four immutable bytes", (*draws, draw) if type(draw) is bytes else draws,
            )
        draws.append(draw)
        seed = int.from_bytes(draw, byteorder="big", signed=False)
        if seed != 0:
            return draws, seed, attempt
    raise E4BoardCV2SeedDrawError(
        f"no nonzero uint32 seed appeared in {max_attempts} draws; all zero draws were rejected",
        draws,
    )


def _assert_frozen_plan_only_changes_draft_fields(
    draft: Mapping[str, Any], plan: Mapping[str, Any],
) -> None:
    normalized = copy.deepcopy(dict(plan))
    mutable_top = ("schema", "claim_class", "draft_status", "seed", "schedule", "schedule_sha256")
    for key in mutable_top:
        if key not in normalized or key not in draft:
            raise E4BoardCV2FreezeError(f"frozen plan is missing registered mutable field {key}")
        normalized[key] = copy.deepcopy(draft[key])
    try:
        normalized["design"]["profile_order_by_block"] = copy.deepcopy(
            draft["design"]["profile_order_by_block"]
        )
        expected_enforcement = _frozen_draft_enforcement(draft["draft_enforcement"])
        if plan.get("draft_enforcement") != expected_enforcement:
            raise E4BoardCV2FreezeError("frozen plan has stale or mutated execution-enforcement status")
        normalized["draft_enforcement"] = copy.deepcopy(draft["draft_enforcement"])
        normalized.pop("execution_seed_provenance")
        normalized.pop("frozen_inputs")
    except (KeyError, TypeError) as exc:
        raise E4BoardCV2FreezeError("frozen plan is missing a registered schedule/provenance field") from exc
    if normalized != dict(draft):
        raise E4BoardCV2FreezeError("frozen plan mutates an immutable draft field")


def _frozen_draft_enforcement(draft_enforcement: Mapping[str, Any]) -> dict[str, Any]:
    """Replace draft-only pending text with the gates actually left after freeze."""
    if not isinstance(draft_enforcement, Mapping):
        raise E4BoardCV2FreezeError("draft enforcement is unavailable for executable-plan status")
    result = copy.deepcopy(dict(draft_enforcement))
    result["state"] = FROZEN_PLAN_STATUS
    result["physical_execution_permitted_from_this_artifact"] = True
    result["reason"] = FROZEN_PLAN_REASON
    result["completed_before_physical_execution"] = list(FROZEN_COMPLETED_BEFORE_PHYSICAL_EXECUTION)
    result["required_before_physical_execution"] = list(FROZEN_REQUIRED_BEFORE_PHYSICAL_EXECUTION)
    return result


def _seed_draw_links(
    seed: int,
    raw_draws_hex: Any,
    accepted_draw_index: Any,
    rejected_zero_draw_indexes: Any,
    label: str,
) -> list[bytes]:
    if type(seed) is not int or not 1 <= seed <= 0xFFFFFFFF:
        raise E4BoardCV2FreezeError(f"{label} seed must be a nonzero uint32")
    if (not isinstance(raw_draws_hex, list) or not raw_draws_hex
            or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{8}", value)
                   for value in raw_draws_hex)):
        raise E4BoardCV2FreezeError(f"{label} raw draws must be lowercase eight-digit hex strings")
    draws = [bytes.fromhex(value) for value in raw_draws_hex]
    if type(accepted_draw_index) is not int or accepted_draw_index != len(draws) - 1:
        raise E4BoardCV2FreezeError(f"{label} accepted draw index is inconsistent")
    if rejected_zero_draw_indexes != list(range(accepted_draw_index)):
        raise E4BoardCV2FreezeError(f"{label} rejected zero indexes are inconsistent")
    if any(draw != b"\x00\x00\x00\x00" for draw in draws[:-1]):
        raise E4BoardCV2FreezeError(f"{label} rejected draws must all be zero")
    if int.from_bytes(draws[-1], "big", signed=False) != seed:
        raise E4BoardCV2FreezeError(f"{label} accepted raw draw does not match the seed")
    return draws


def _required_source_identity_map(rows: Sequence[Mapping[str, str]]) -> dict[str, str]:
    return {row["path"]: row["sha256"] for row in rows}


def validate_frozen_plan_bundle(
    plan_bytes: bytes,
    seed_receipt_bytes: bytes,
    *,
    draft_bytes: bytes,
    method_bytes: bytes,
    generator_bytes: bytes,
    template_bytes: bytes,
    analysis_source_bytes: Mapping[str, bytes],
) -> ValidatedFrozenPlan:
    """Purely validate canonical frozen-plan and seed-receipt bytes.

    No filesystem, hardware, clock, RNG, or mutation is used.  The caller
    supplies the exact experiment input bytes.  Full review identities for
    the remaining current toolchain are carried in the returned object for the
    live adapter to rehash against its own source tree before any operation.
    """
    plan = _parse_json_object(plan_bytes, "frozen executable plan")
    receipt = _parse_json_object(seed_receipt_bytes, "seed draw receipt")
    if _serialize_json(plan) != plan_bytes:
        raise E4BoardCV2FreezeError("plan bytes are not the canonical executable-plan serialization")
    if _serialize_json(receipt) != seed_receipt_bytes:
        raise E4BoardCV2FreezeError("seed receipt bytes are not canonical JSON")

    sources, input_identities = _source_inputs(
        draft_bytes=draft_bytes,
        method_bytes=method_bytes,
        generator_bytes=generator_bytes,
        template_bytes=template_bytes,
        analysis_source_bytes=analysis_source_bytes,
    )
    draft, canonical = _validate_draft_inputs(
        draft_bytes, template_bytes, method_bytes, generator_bytes,
    )
    analysis_identities = _analysis_identities(analysis_source_bytes)
    analysis_manifest_sha256 = _compact_json_sha256(analysis_identities)
    context = {
        "draw_tool": receipt.get("draw_tool"),
        "timestamp_utc": receipt.get("timestamp_utc"),
        "host_runtime": receipt.get("host_runtime"),
    }
    normalized_context = _context(context)

    review_value = receipt.get("qualification_receipt")
    if not isinstance(review_value, Mapping):
        raise E4BoardCV2FreezeError("seed receipt does not embed its reviewed toolchain receipt")
    reviewed, _review_bytes, review_sha256, required_sources = _validate_review_receipt(
        review_value, input_identities, seed_timestamp_utc=normalized_context["timestamp_utc"],
    )
    required_source_manifest_sha256 = _compact_json_sha256(list(required_sources))
    input_by_path = {item["path"]: item["sha256"] for item in input_identities}
    full_source_map = _required_source_identity_map(required_sources)
    if any(full_source_map.get(path) != digest for path, digest in input_by_path.items()):
        raise E4BoardCV2FreezeError("reviewed source identities do not match the supplied input bytes")

    if (receipt.get("schema") != SEED_RECEIPT_SCHEMA
            or receipt.get("claim_class") != "PRE_CAPTURE_BOARD_C_V2_SEED_DRAW"
            or receipt.get("status") != SEED_STATUS
            or receipt.get("draw_origin") != "HOST_OS_CSPRNG"
            or receipt.get("test_fixture_only") is not False
            or receipt.get("physical_operations") != "NOT_RUN"
            or receipt.get("hardware_accessed") is not False
            or receipt.get("radio_emission") is not False
            or receipt.get("toolchain_qualified") is not True
            or receipt.get("session_ready") is not True):
        raise E4BoardCV2FreezeError("seed receipt exceeds the reviewed, hardware-inert CSPRNG freeze scope")
    if receipt.get("qualification_receipt_sha256") != review_sha256:
        raise E4BoardCV2FreezeError("seed receipt does not bind the complete qualification receipt")
    if receipt.get("required_source_identities") != list(required_sources):
        raise E4BoardCV2FreezeError("seed receipt source identities differ from the qualification receipt")
    if receipt.get("required_source_identities_sha256") != required_source_manifest_sha256:
        raise E4BoardCV2FreezeError("seed receipt source inventory digest is invalid")
    if receipt.get("input_source_identities") != input_identities:
        raise E4BoardCV2FreezeError("seed receipt supplied-source identities differ from the byte bundle")
    if receipt.get("analysis_source_identities") != analysis_identities:
        raise E4BoardCV2FreezeError("seed receipt analysis identities differ from the byte bundle")
    if receipt.get("analysis_source_manifest_sha256") != analysis_manifest_sha256:
        raise E4BoardCV2FreezeError("seed receipt analysis manifest digest is invalid")

    if receipt.get("draw_api") != "os.urandom(4)":
        raise E4BoardCV2FreezeError("accepted plan must identify the host OS CSPRNG API")
    if receipt.get("plan_relative_path") != DEFAULT_PLAN_OUTPUT_PATH:
        raise E4BoardCV2FreezeError("seed receipt plan path is not the registered output name")
    if receipt.get("seed_receipt_relative_path") != DEFAULT_SEED_RECEIPT_OUTPUT_PATH:
        raise E4BoardCV2FreezeError("seed receipt path is not the registered output name")

    seed = receipt.get("accepted_seed")
    draws = _seed_draw_links(
        seed,
        receipt.get("raw_seed_draws_hex"),
        receipt.get("accepted_draw_index"),
        receipt.get("rejected_zero_draw_indexes"),
        "seed receipt",
    )
    if (receipt.get("seed_encoding") != SEED_ENCODING
            or receipt.get("seed_domain") != SEED_DOMAIN
            or receipt.get("seed") != seed
            or receipt.get("raw_draw_count") != len(draws)):
        raise E4BoardCV2FreezeError("seed receipt encoding or draw-count fields are inconsistent")
    _utc_timestamp(normalized_context["timestamp_utc"], "seed receipt timestamp_utc")
    if not isinstance(normalized_context["host_runtime"], Mapping) or not normalized_context["host_runtime"]:
        raise E4BoardCV2FreezeError("seed receipt host_runtime is missing")

    schedule, order_rows = schedule_generator._make_schedule(seed, draft)
    schedule_sha256 = _compact_json_sha256(schedule)
    if (plan.get("schema") != FROZEN_PLAN_SCHEMA
            or plan.get("claim_class") != FROZEN_PLAN_CLAIM_CLASS
            or plan.get("draft_status") != FROZEN_PLAN_STATUS
            or plan.get("seed") != seed or type(plan.get("seed")) is not int):
        raise E4BoardCV2FreezeError("plan does not carry the frozen executable schema/status")
    enforcement = plan.get("draft_enforcement")
    if (not isinstance(enforcement, Mapping)
            or enforcement.get("state") != FROZEN_PLAN_STATUS
            or enforcement.get("physical_execution_permitted_from_this_artifact") is not True):
        raise E4BoardCV2FreezeError("frozen plan lacks the executable admission marker")
    if plan.get("physical_operations") != "NOT_RUN" or plan.get("hardware_accessed") is not False \
            or plan.get("radio_emission") is not False:
        raise E4BoardCV2FreezeError("plan must accurately state that freezing itself did not operate hardware")
    if (plan.get("schedule") != schedule
            or plan.get("design", {}).get("profile_order_by_block") != order_rows
            or plan.get("schedule_sha256") != schedule_sha256
            or _compact_json_sha256(plan.get("schedule")) != schedule_sha256):
        raise E4BoardCV2FreezeError("36-row schedule or schedule digest differs from the registered generator")
    if receipt.get("schedule") != {"rows": schedule, "sha256": schedule_sha256}:
        raise E4BoardCV2FreezeError("seed receipt does not bind the full generated schedule")
    if receipt.get("candidate_plan") != {
        "path": DEFAULT_PLAN_OUTPUT_PATH,
        "schema": FROZEN_PLAN_SCHEMA,
        "sha256": _sha256(plan_bytes),
        "byte_length": len(plan_bytes),
    }:
        raise E4BoardCV2FreezeError("seed receipt does not bind the complete canonical plan bytes")

    _assert_frozen_plan_only_changes_draft_fields(draft, plan)
    expected_frozen = {
        "draft_sha256": canonical["draft_sha256"],
        "method_sha256": canonical["method_sha256"],
        "generator_sha256": canonical["generator_sha256"],
        "template_sha256": canonical["template_sha256"],
        "analysis_source_manifest_sha256": analysis_manifest_sha256,
        "required_source_identities_sha256": required_source_manifest_sha256,
        "qualification_receipt_sha256": review_sha256,
        "schedule_sha256": schedule_sha256,
    }
    if plan.get("frozen_inputs") != expected_frozen:
        raise E4BoardCV2FreezeError("plan frozen_inputs do not match reviewed bytes and generated schedule")
    provenance = plan.get("execution_seed_provenance")
    if not isinstance(provenance, Mapping) or provenance.get("status") != SEED_STATUS:
        raise E4BoardCV2FreezeError("plan execution_seed_provenance lacks HOST_CSPRNG_SEED_RECORDED")
    if (provenance.get("accepted_seed") != seed
            or provenance.get("seed_encoding") != SEED_ENCODING
            or provenance.get("seed_domain") != SEED_DOMAIN
            or provenance.get("raw_seed_draws_hex") != receipt.get("raw_seed_draws_hex")
            or provenance.get("accepted_draw_index") != receipt.get("accepted_draw_index")
            or provenance.get("rejected_zero_draw_indexes") != receipt.get("rejected_zero_draw_indexes")
            or provenance.get("draw_tool") != normalized_context["draw_tool"]
            or provenance.get("timestamp_utc") != normalized_context["timestamp_utc"]
            or provenance.get("host_runtime") != normalized_context["host_runtime"]
            or provenance.get("draw_api") != "os.urandom(4)"
            or provenance.get("test_fixture_only") is not False
            or provenance.get("qualification_receipt_sha256") != review_sha256
            or provenance.get("required_source_identities_sha256") != required_source_manifest_sha256
            or provenance.get("schedule_sha256") != schedule_sha256
            or provenance.get("analysis_source_manifest_sha256") != analysis_manifest_sha256):
        raise E4BoardCV2FreezeError("plan seed provenance does not match the detached receipt")
    if plan.get("randomization", {}).get("seed_provenance") != draft.get("randomization", {}).get("seed_provenance"):
        raise E4BoardCV2FreezeError("frozen plan changed the draft's registered randomization policy")

    if receipt.get("frozen_inputs") != expected_frozen:
        raise E4BoardCV2FreezeError("seed receipt frozen-input identities differ from the plan")
    if receipt.get("candidate_plan_sha256") != _sha256(plan_bytes):
        raise E4BoardCV2FreezeError("seed receipt candidate hash does not match the supplied plan bytes")

    # These are the two registered downstream admissions.  Keeping both calls
    # here means a returned plan is ready for the existing finalizer/replay
    # contracts, while this module still independently recomputes the schedule
    # and source/provenance links above.
    try:
        finalizer._validate_executable_plan(plan_bytes)
    except (finalizer.E4BoardCV2FinalizerError, KeyError, TypeError, ValueError) as exc:
        raise E4BoardCV2FreezeError("frozen plan is rejected by the capture finalizer admission") from exc
    try:
        replay_oracle._validate_plan(plan_bytes)
    except (replay_oracle.E4BoardCV2ReplayOracleError, KeyError, TypeError, ValueError) as exc:
        raise E4BoardCV2FreezeError("frozen plan is rejected by the independent replay admission") from exc

    return ValidatedFrozenPlan(
        plan=copy.deepcopy(plan),
        plan_bytes=plan_bytes,
        plan_sha256=_sha256(plan_bytes),
        seed_receipt=copy.deepcopy(receipt),
        seed_receipt_bytes=seed_receipt_bytes,
        seed_receipt_sha256=_sha256(seed_receipt_bytes),
        schedule_sha256=schedule_sha256,
        seed=seed,
        required_source_identities=tuple(copy.deepcopy(list(required_sources))),
        test_fixture_only=False,
    )


def freeze_board_c_v2_plan(
    *,
    qualification_receipt: Mapping[str, Any] | bytes,
    draw_context: Mapping[str, Any],
    seed_bytes_drawer: Callable[[int], bytes] | None = None,
) -> FrozenPlanBundle | ValidatedFrozenPlan:
    """Explicitly draw one unbiased nonzero uint32 and freeze the plan.

    This function is the only production seed-draw seam.  It has no implicit
    default call or import-time draw.  The default drawer is ``os.urandom``;
    tests may inject a deterministic drawer.  An injected drawer marks the
    returned bundle ``test_fixture_only`` and that bundle is rejected by
    ``validate_frozen_plan_bundle`` and the live adapter.
    """
    # Load and hash every input before the first call to the seed drawer.  This
    # lets the review and readiness gates fail without consuming randomness.
    draft_bytes = _read_path_bytes(DRAFT_PATH)
    method_bytes = _read_path_bytes(METHOD_PATH)
    generator_bytes = _read_path_bytes(GENERATOR_PATH)
    template_bytes = _read_path_bytes(TEMPLATE_PATH)
    analysis_source_bytes = {path: _read_path_bytes(path) for path in ANALYSIS_SOURCE_PATHS}
    source_bytes, input_identities = _source_inputs(
        draft_bytes=draft_bytes,
        method_bytes=method_bytes,
        generator_bytes=generator_bytes,
        template_bytes=template_bytes,
        analysis_source_bytes=analysis_source_bytes,
    )
    draft, canonical = _validate_draft_inputs(
        draft_bytes, template_bytes, method_bytes, generator_bytes,
    )
    # The review receipt's exact path set and every supplied input hash are
    # checked before acquiring seed bytes.
    context = _context(draw_context)
    review, _review_bytes, review_sha256, required_sources = _validate_review_receipt(
        qualification_receipt, input_identities, seed_timestamp_utc=context["timestamp_utc"],
    )

    injected = seed_bytes_drawer is not None
    drawer = seed_bytes_drawer if injected else os.urandom
    raw_draws, seed, accepted_index = _draw_seed(drawer)
    raw_draws_hex = [draw.hex() for draw in raw_draws]
    rejected_indexes = list(range(accepted_index))
    schedule, order_rows = schedule_generator._make_schedule(seed, draft)
    schedule_sha256 = _compact_json_sha256(schedule)
    if seed == schedule_generator.REFERENCE_DRAFT_SEED and schedule != draft["schedule"]:
        raise E4BoardCV2FreezeError(
            "reference seed 20261204 no longer reproduces the pinned draft schedule"
        )

    method_sha256 = _canonical_text_sha256(method_bytes)
    generator_sha256 = _canonical_text_sha256(generator_bytes)
    template_sha256 = _canonical_text_sha256(template_bytes)
    analysis_identities = _analysis_identities(analysis_source_bytes)
    analysis_manifest_sha256 = _compact_json_sha256(analysis_identities)
    required_source_manifest_sha256 = _compact_json_sha256(list(required_sources))
    frozen_inputs = {
        "draft_sha256": canonical["draft_sha256"],
        "method_sha256": method_sha256,
        "generator_sha256": generator_sha256,
        "template_sha256": template_sha256,
        "analysis_source_manifest_sha256": analysis_manifest_sha256,
        "required_source_identities_sha256": required_source_manifest_sha256,
        "qualification_receipt_sha256": review_sha256,
        "schedule_sha256": schedule_sha256,
    }
    provenance = {
        "status": SEED_STATUS,
        "seed_encoding": SEED_ENCODING,
        "seed_domain": SEED_DOMAIN,
        "accepted_seed": seed,
        "raw_seed_draws_hex": raw_draws_hex,
        "rejected_zero_draw_indexes": rejected_indexes,
        "accepted_draw_index": accepted_index,
        "draw_tool": context["draw_tool"],
        "timestamp_utc": context["timestamp_utc"],
        "host_runtime": context["host_runtime"],
        "draw_api": "injected test drawer" if injected else "os.urandom(4)",
        "test_fixture_only": injected,
        "qualification_receipt_sha256": review_sha256,
        "required_source_identities_sha256": required_source_manifest_sha256,
        "analysis_source_manifest_sha256": analysis_manifest_sha256,
        "schedule_sha256": schedule_sha256,
    }

    plan = copy.deepcopy(draft)
    plan["schema"] = FROZEN_PLAN_SCHEMA
    plan["claim_class"] = FROZEN_PLAN_CLAIM_CLASS
    plan["draft_status"] = FROZEN_PLAN_STATUS
    plan["seed"] = seed
    plan["schedule"] = schedule
    plan["schedule_sha256"] = schedule_sha256
    plan["design"]["profile_order_by_block"] = order_rows
    plan["draft_enforcement"] = _frozen_draft_enforcement(draft["draft_enforcement"])
    plan["execution_seed_provenance"] = copy.deepcopy(provenance)
    plan["frozen_inputs"] = frozen_inputs
    plan_bytes = _serialize_json(plan)
    plan_sha256 = _sha256(plan_bytes)

    receipt = {
        "schema": SEED_RECEIPT_SCHEMA,
        "claim_class": "PRE_CAPTURE_BOARD_C_V2_SEED_DRAW",
        "status": SEED_STATUS,
        "draw_origin": "TEST_INJECTED_DRAWER" if injected else "HOST_OS_CSPRNG",
        "draw_api": "injected test drawer" if injected else "os.urandom(4)",
        "test_fixture_only": injected,
        "physical_operations": "NOT_RUN",
        "hardware_accessed": False,
        "radio_emission": False,
        "toolchain_qualified": True,
        "session_ready": True,
        "seed_encoding": SEED_ENCODING,
        "seed_domain": SEED_DOMAIN,
        "raw_seed_draws_hex": raw_draws_hex,
        "raw_draw_count": len(raw_draws),
        "rejected_zero_draw_indexes": rejected_indexes,
        "accepted_draw_index": accepted_index,
        "accepted_seed": seed,
        "seed": seed,
        **context,
        "qualification_receipt": review,
        "qualification_receipt_sha256": review_sha256,
        "required_source_identities": list(required_sources),
        "required_source_identities_sha256": required_source_manifest_sha256,
        "input_source_identities": input_identities,
        "analysis_source_identities": analysis_identities,
        "analysis_source_manifest_sha256": analysis_manifest_sha256,
        "frozen_inputs": frozen_inputs,
        "schedule": {"rows": schedule, "sha256": schedule_sha256},
        "candidate_plan": {
            "path": DEFAULT_PLAN_OUTPUT_PATH,
            "schema": FROZEN_PLAN_SCHEMA,
            "sha256": plan_sha256,
            "byte_length": len(plan_bytes),
        },
        "candidate_plan_sha256": plan_sha256,
        "plan_relative_path": DEFAULT_PLAN_OUTPUT_PATH,
        "seed_receipt_relative_path": DEFAULT_SEED_RECEIPT_OUTPUT_PATH,
    }
    seed_receipt_bytes = _serialize_json(receipt)
    bundle = FrozenPlanBundle(
        plan=copy.deepcopy(plan),
        plan_bytes=plan_bytes,
        plan_sha256=plan_sha256,
        seed_receipt=copy.deepcopy(receipt),
        seed_receipt_bytes=seed_receipt_bytes,
        seed_receipt_sha256=_sha256(seed_receipt_bytes),
        schedule_sha256=schedule_sha256,
        seed=seed,
        required_source_identities=tuple(copy.deepcopy(list(required_sources))),
        test_fixture_only=injected,
    )
    if injected:
        # The deterministic seam exercises draw ordering and zero rejection,
        # but is not a host CSPRNG attestation and cannot be admitted downstream.
        return bundle
    return validate_frozen_plan_bundle(
        plan_bytes,
        seed_receipt_bytes,
        draft_bytes=draft_bytes,
        method_bytes=method_bytes,
        generator_bytes=generator_bytes,
        template_bytes=template_bytes,
        analysis_source_bytes=analysis_source_bytes,
    )
