"""Synthetic-only transaction core for the Board C v2 plan.

This module contains no serial, esptool, filesystem receipt writer, or CLI.
The checked-in Board C plan remains DRAFT_NOT_EXECUTABLE and is rejected by
``admit_checked_in_plan`` before any injected operation can be called. The
transaction functions below accept only explicitly synthetic contracts so the
state machine and recovery behavior can be exercised with fake devices.
"""

from __future__ import annotations

import hashlib
import json
import copy
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Protocol

from .txcontrol import _holdout_tx_is_off
from . import e4_board_c_v2_executable_plan as candidate_builder
from .e4_board_c_v2_executable_plan import (
    E4BoardCExecutablePlanError,
    _make_schedule,
    validate_candidate_changes_only,
    validate_pre_capture_candidate_receipt,
)
from .e4_board_c_v2_plan import (
    DEFAULT_PLAN,
    DEFAULT_TEMPLATES,
    E4BoardCPlanError,
    PINNED_DRAFT_PLAN_SHA256,
    _canonical_text_sha256,
    _compact_json_sha256,
    _validate_roles_and_profiles,
    _validate_schedule,
    load_board_c_v2_draft_plan,
)


BOARD_ORDER = ("Board A", "Board B", "Board C")
EXPECTED_ROLES = {"Board A": "idle", "Board B": "source", "Board C": "receiver"}
EXPECTED_RUNTIME_PROFILES = {
    "Board A": {
        "original": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "session": ("sdr8266-rawburst", "0.1.3", 80, 115200),
    },
    "Board B": {
        "original": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "session": ("sdr8266-tx-fixed-2412", "0.1.16", 80, 115200),
    },
    "Board C": {
        "original": ("sdr8266-rawburst", "0.1.5", 160, 460800),
        "session": ("sdr8266-rx-iqest", "0.1.10", 80, 115200),
    },
}
EXPECTED_CHIP = "ESP8266EX"
EXPECTED_FLASH_BYTES = 4 * 1024 * 1024
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
EXECUTABLE_PLAN_SCHEMA = "sdr8266-e4-board-c-replication-plan-v2-executable"


class E4BoardCV2TransactionError(ValueError):
    """A fail-closed contract, transaction, or synthetic receipt error."""


class E4BoardCV2PlanNotExecutable(E4BoardCV2TransactionError):
    """The pinned plan is a draft or no hardware adapter is available."""


class DeviceOps(Protocol):
    """The narrow operation interface consumed by the synthetic state machine."""

    synthetic_test_double: bool

    def identify(self, alias: str, port: str, baud: int) -> Mapping[str, Any]: ...

    def read_application_image(self, alias: str, port: str) -> bytes: ...

    def write_application_image(self, alias: str, port: str, image: bytes) -> None: ...


class ReceiptSink(Protocol):
    """Required event sink; a write attempt is recorded before an image write."""

    synthetic_test_double: bool

    def record(self, event: Mapping[str, Any]) -> None: ...


@dataclass(frozen=True)
class FirmwareImage:
    firmware: str
    version: str
    cpu_mhz: int
    serial_baud: int
    image: bytes
    chip: str = EXPECTED_CHIP
    flash_bytes: int = EXPECTED_FLASH_BYTES

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.image).hexdigest()


@dataclass(frozen=True)
class BoardContract:
    alias: str
    role: str
    port: str
    original: FirmwareImage
    session: FirmwareImage
    flash_write_allowed: bool


@dataclass(frozen=True)
class SyntheticTransactionContract:
    """Detached fixture contract; never produced from the checked-in draft."""

    plan_sha256: str
    method_sha256: str
    draft_status: str
    physical_execution_permitted: bool
    boards: Mapping[str, BoardContract]
    synthetic_fixture: bool
    tx_start_allowed: bool = False
    pinned_image_hashes: Mapping[str, Mapping[str, str]] | None = None
    seed_receipt_sha256: str | None = None
    schedule_sha256: str | None = None
    accepted_seed: int | None = None
    seed_origin_proof_available: bool = False
    candidate_plan_sha256: str | None = None
    analysis_sha256: str | None = None
    generator_sha256: str | None = None
    template_sha256: str | None = None


def admit_checked_in_plan(
    *,
    plan_path: str = str(DEFAULT_PLAN),
    templates_path: str = str(DEFAULT_TEMPLATES),
    device_ops: DeviceOps | None = None,
    receipt_sink: ReceiptSink | None = None,
) -> tuple[dict[str, Any], str]:
    """Validate the checked-in draft, then stop before all injected callbacks.

    The unused operation and sink arguments make the fail-before-callback
    contract directly testable. This function has no physical implementation,
    even if a future plan is marked executable.
    """
    del device_ops, receipt_sink
    try:
        plan, plan_sha256 = load_board_c_v2_draft_plan(plan_path, templates_path)
    except (E4BoardCPlanError, OSError, ValueError) as exc:
        raise E4BoardCV2PlanNotExecutable("checked-in Board C plan did not pass offline validation") from exc
    if (plan.get("draft_status") != "EXECUTABLE"
            or plan.get("draft_enforcement", {}).get("physical_execution_permitted_from_this_artifact") is not True):
        raise E4BoardCV2PlanNotExecutable(
            "the pinned Board C plan remains DRAFT_NOT_EXECUTABLE; no device callback was run"
        )
    raise E4BoardCV2PlanNotExecutable(
        "the plan is executable, but this repository has no Board C hardware adapter"
    )


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise E4BoardCV2PlanNotExecutable(f"duplicate JSON field: {key}")
        value[key] = item
    return value


def _parse_finite_float(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"non-finite JSON number: {token}")
    return value


def _parse_json(data: bytes, label: str) -> dict[str, Any]:
    if type(data) is not bytes or not data:
        raise E4BoardCV2PlanNotExecutable(f"{label} must be nonempty raw bytes")
    try:
        value = json.loads(
            data.decode("utf-8"), object_pairs_hook=_json_object,
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
            parse_float=_parse_finite_float,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise E4BoardCV2PlanNotExecutable(f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise E4BoardCV2PlanNotExecutable(f"{label} root must be an object")
    return value


def _valid_utc_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or value != value.strip():
        return False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)", value) is None:
        return False
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0)


def admit_executable_transaction_contract(
    *,
    candidate_plan_bytes: bytes,
    candidate_receipt_bytes: bytes,
    frozen_plan_bytes: bytes,
    method_bytes: bytes,
    generator_bytes: bytes,
    template_bytes: bytes,
    analysis_source_bytes: Mapping[str, bytes],
    images_by_board: Mapping[str, Mapping[str, bytes]],
    ports_by_board: Mapping[str, str],
) -> SyntheticTransactionContract:
    """Bind a candidate receipt to a separate freeze and exact firmware bytes.

    The existing candidate validator checks recorded seed/source claims. The
    registered generator is then rerun and the rows/order are compared before
    a synthetic contract is returned. Caller-supplied draw bytes remain
    unverified as OS-CSPRNG output. This function has no device callbacks.
    """
    for label, value in (
        ("method", method_bytes), ("generator", generator_bytes), ("template", template_bytes),
    ):
        if type(value) is not bytes or not value:
            raise E4BoardCV2PlanNotExecutable(f"{label} must be supplied as nonempty frozen bytes")
    try:
        draft, base_sha256 = load_board_c_v2_draft_plan()
        candidate = _parse_json(candidate_plan_bytes, "seeded candidate")
        candidate_receipt = _parse_json(candidate_receipt_bytes, "candidate receipt")
        validate_candidate_changes_only(draft, candidate)
        validate_pre_capture_candidate_receipt(candidate, candidate_receipt, plan_bytes=candidate_plan_bytes)
    except (E4BoardCPlanError, E4BoardCExecutablePlanError, OSError, ValueError) as exc:
        raise E4BoardCV2PlanNotExecutable("candidate and receipt failed offline validation") from exc

    if not _valid_utc_timestamp(candidate_receipt.get("timestamp_utc")):
        raise E4BoardCV2PlanNotExecutable("candidate receipt timestamp_utc must be valid explicit UTC ISO-8601")
    if candidate_receipt.get("base_draft", {}).get("canonical_sha256") != base_sha256:
        raise E4BoardCV2PlanNotExecutable("candidate receipt is based on a different pinned draft")
    candidate_hash = candidate_receipt["plan"]["sha256"]
    candidate_receipt_hash = _sha256(candidate_receipt_bytes)
    seed = candidate["seed"]
    schedule_sha256 = _compact_json_sha256(candidate["schedule"])
    method_sha256 = _canonical_text_sha256(method_bytes)
    generator_sha256 = _canonical_text_sha256(generator_bytes)
    template_sha256 = _canonical_text_sha256(template_bytes)
    try:
        implementation_sha256 = _canonical_text_sha256(Path(candidate_builder.__file__).read_bytes())
    except OSError as exc:
        raise E4BoardCV2PlanNotExecutable("cannot verify the registered schedule generator source") from exc
    if generator_sha256 != implementation_sha256:
        raise E4BoardCV2PlanNotExecutable("supplied generator bytes differ from the generator used at this seam")
    analysis_sha256 = candidate_receipt["analysis_sha256"]
    if (candidate_receipt["method"].get("sha256") != method_sha256
            or candidate_receipt["generator"].get("sha256") != generator_sha256
            or candidate_receipt["template"].get("sha256") != template_sha256):
        raise E4BoardCV2PlanNotExecutable("supplied method/generator/template bytes differ from the candidate receipt")
    analyses = candidate_receipt["analysis_sources"]
    if (not isinstance(analysis_source_bytes, Mapping)
            or set(analysis_source_bytes) != {item["path"] for item in analyses}):
        raise E4BoardCV2PlanNotExecutable("analysis byte map must match every receipt source path exactly")
    for item in analyses:
        raw = analysis_source_bytes[item["path"]]
        if type(raw) is not bytes or _canonical_text_sha256(raw) != item["sha256"]:
            raise E4BoardCV2PlanNotExecutable("supplied analysis source differs from the candidate receipt")

    plan = _parse_json(frozen_plan_bytes, "frozen executable plan")
    enforcement = plan.get("draft_enforcement")
    if (plan.get("schema") != EXECUTABLE_PLAN_SCHEMA
            or plan.get("draft_status") != "FROZEN_EXECUTABLE"
            or plan.get("claim_class") != "FROZEN_EXECUTABLE_PLAN"
            or not isinstance(enforcement, dict)
            or enforcement.get("physical_execution_permitted_from_this_artifact") is not True):
        raise E4BoardCV2PlanNotExecutable("candidate remains non-executable; a separate frozen plan is required")
    plan_hash = _sha256(frozen_plan_bytes)
    if (plan.get("candidate_plan_sha256") != candidate_hash
            or plan.get("candidate_receipt_sha256") != candidate_receipt_hash
            or plan.get("analysis_sha256") != analysis_sha256
            or plan.get("seed") != seed
            or plan.get("schedule") != candidate["schedule"]
            or plan.get("design", {}).get("profile_order_by_block")
            != candidate["design"].get("profile_order_by_block")):
        raise E4BoardCV2PlanNotExecutable("frozen plan does not bind the validated candidate, seed and schedule")

    frozen_inputs = plan.get("frozen_inputs")
    expected_inputs = {
        "method_sha256": method_sha256,
        "generator_sha256": generator_sha256,
        "template_sha256": template_sha256,
        "schedule_sha256": schedule_sha256,
        "analysis_sha256": analysis_sha256,
    }
    if (not isinstance(frozen_inputs, dict)
            or any(frozen_inputs.get(key) != value for key, value in expected_inputs.items())
            or plan.get("schedule_sha256") != schedule_sha256
            or plan.get("reference_template_sha256") != template_sha256):
        raise E4BoardCV2PlanNotExecutable("frozen plan hash manifest differs from admitted source bytes")
    seed_binding = plan.get("execution_seed_provenance")
    expected_binding = {
        "status": "RECORDED_CLAIM_ONLY_ORIGIN_UNPROVEN",
        "candidate_plan_sha256": candidate_hash,
        "candidate_receipt_sha256": candidate_receipt_hash,
        "accepted_seed": seed,
        "raw_seed_draws_hex": candidate_receipt["raw_seed_draws_hex"],
        "draw_origin": "CALLER_SUPPLIED_BYTES; OS CSPRNG ORIGIN NOT PROVEN",
        "schedule_sha256": schedule_sha256,
    }
    if seed_binding != expected_binding:
        raise E4BoardCV2PlanNotExecutable("frozen plan seed claims differ from the validated pre-capture receipt")

    # Re-run the repository's registered generator instead of trusting a
    # rehashed candidate schedule. The validator above checks receipt links.
    generated_rows, generated_order = _make_schedule(seed, draft)
    if (candidate["schedule"] != generated_rows
            or candidate["design"].get("profile_order_by_block") != generated_order):
        raise E4BoardCV2PlanNotExecutable("candidate schedule/order differ from seed regeneration")
    normalized = copy.deepcopy(plan)
    allowed = {
        "schema", "claim_class", "draft_status", "seed", "schedule", "schedule_sha256",
        "draft_enforcement", "frozen_inputs", "execution_seed_provenance",
        "candidate_plan_sha256", "candidate_receipt_sha256", "analysis_sha256",
    }
    for key in allowed:
        if key in draft:
            normalized[key] = copy.deepcopy(draft[key])
        else:
            normalized.pop(key, None)
    normalized["design"]["profile_order_by_block"] = copy.deepcopy(draft["design"]["profile_order_by_block"])
    if normalized != draft:
        raise E4BoardCV2PlanNotExecutable("frozen plan changed a method, role, geometry or protocol field")
    try:
        _validate_roles_and_profiles(plan)
        _validate_schedule(plan)
    except (E4BoardCPlanError, KeyError, TypeError, ValueError) as exc:
        raise E4BoardCV2PlanNotExecutable("frozen plan role/profile/schedule checks failed") from exc

    if (not isinstance(ports_by_board, Mapping) or set(ports_by_board) != set(BOARD_ORDER)
            or any(not isinstance(ports_by_board[alias], str)
                   or re.fullmatch(r"COM[1-9][0-9]*", ports_by_board[alias], re.IGNORECASE) is None
                   for alias in BOARD_ORDER)
            or len({ports_by_board[alias].casefold() for alias in BOARD_ORDER}) != len(BOARD_ORDER)):
        raise E4BoardCV2PlanNotExecutable("each board needs a distinct explicit COM locator")
    if not isinstance(images_by_board, Mapping) or set(images_by_board) != set(BOARD_ORDER):
        raise E4BoardCV2PlanNotExecutable("image map must cover all three boards")

    boards: dict[str, BoardContract] = {}
    pinned: dict[str, dict[str, str]] = {}
    for alias in BOARD_ORDER:
        phases = images_by_board[alias]
        if not isinstance(phases, Mapping) or set(phases) != {"original", "session"}:
            raise E4BoardCV2PlanNotExecutable(f"{alias} image map must contain original and session")
        profiles: dict[str, FirmwareImage] = {}
        pinned[alias] = {}
        for phase in ("original", "session"):
            raw = phases[phase]
            profile = plan["role_profiles"][alias][phase]
            digest = hashlib.sha256(raw).hexdigest() if type(raw) is bytes else ""
            expected_digest = profile["app_image_sha256"]
            if not raw or digest != expected_digest:
                raise E4BoardCV2PlanNotExecutable(f"{alias} {phase} image does not match the plan-pinned SHA-256")
            pinned[alias][phase] = expected_digest
            profiles[phase] = FirmwareImage(
                profile["firmware"], profile["version"], profile["cpu_mhz"], profile["serial_baud"], raw,
            )
        if alias == "Board A" and not _same_image_profile(profiles["original"], profiles["session"]):
            raise E4BoardCV2PlanNotExecutable("Board A must retain its exact verify-only original profile")
        if alias in {"Board B", "Board C"} and _same_image_profile(profiles["original"], profiles["session"]):
            raise E4BoardCV2PlanNotExecutable(f"{alias} session profile must differ from its original")
        boards[alias] = BoardContract(
            alias=alias, role=EXPECTED_ROLES[alias], port=ports_by_board[alias],
            original=profiles["original"], session=profiles["session"],
            flash_write_allowed=alias != "Board A",
        )
    return SyntheticTransactionContract(
        plan_sha256=plan_hash, method_sha256=method_sha256,
        draft_status="SYNTHETIC_EXECUTABLE_FIXTURE", physical_execution_permitted=False,
        boards=boards, synthetic_fixture=True, pinned_image_hashes=pinned,
        seed_receipt_sha256=candidate_receipt_hash, schedule_sha256=schedule_sha256,
        accepted_seed=seed, seed_origin_proof_available=False,
        candidate_plan_sha256=candidate_hash, analysis_sha256=analysis_sha256,
        generator_sha256=generator_sha256, template_sha256=template_sha256,
    )


def _validate_contract(
    contract: SyntheticTransactionContract,
    ops: DeviceOps,
    sink: ReceiptSink,
) -> None:
    if not isinstance(contract, SyntheticTransactionContract) or contract.synthetic_fixture is not True:
        raise E4BoardCV2TransactionError("transaction simulation requires a synthetic-only contract")
    if (contract.draft_status != "SYNTHETIC_EXECUTABLE_FIXTURE"
            or contract.physical_execution_permitted is not False):
        raise E4BoardCV2PlanNotExecutable("transaction fixture must remain synthetic and physically non-executable")
    if (getattr(ops, "synthetic_test_double", None) is not True
            or getattr(sink, "synthetic_test_double", None) is not True):
        raise E4BoardCV2TransactionError(
            "simulation accepts only explicitly marked synthetic device and receipt test doubles"
        )
    if (not isinstance(contract.plan_sha256, str) or not HASH_RE.fullmatch(contract.plan_sha256)
            or not isinstance(contract.method_sha256, str) or not HASH_RE.fullmatch(contract.method_sha256)):
        raise E4BoardCV2TransactionError("plan and method identities must be lowercase SHA-256 values")
    for value in (
        contract.seed_receipt_sha256, contract.schedule_sha256, contract.candidate_plan_sha256,
        contract.analysis_sha256, contract.generator_sha256, contract.template_sha256,
    ):
        if value is not None and (not isinstance(value, str) or HASH_RE.fullmatch(value) is None):
            raise E4BoardCV2TransactionError("admitted candidate identities must be lowercase SHA-256 values")
    if contract.tx_start_allowed is not False:
        raise E4BoardCV2TransactionError("transaction contract must prohibit TX START")
    if not isinstance(contract.boards, Mapping) or set(contract.boards) != set(BOARD_ORDER):
        raise E4BoardCV2TransactionError("contract must bind Board A, Board B, and Board C exactly once")
    if (contract.pinned_image_hashes is not None
            and set(contract.pinned_image_hashes) != set(BOARD_ORDER)):
        raise E4BoardCV2TransactionError("plan-pinned image hashes must cover the three boards exactly")
    if contract.seed_origin_proof_available is not False:
        raise E4BoardCV2TransactionError("seed origin cannot be proven by this synthetic transaction core")

    ports: set[str] = set()
    for alias in BOARD_ORDER:
        board = contract.boards[alias]
        if not isinstance(board, BoardContract) or board.alias != alias:
            raise E4BoardCV2TransactionError("board contract alias mismatch")
        if board.role != EXPECTED_ROLES[alias]:
            raise E4BoardCV2TransactionError(f"{alias} role differs from the fixed idle/source/receiver map")
        if (not isinstance(board.port, str) or not re.fullmatch(r"COM[1-9][0-9]*", board.port, re.IGNORECASE)
                or board.port.casefold() in ports):
            raise E4BoardCV2TransactionError("board ports must be unique explicit COM locators")
        ports.add(board.port.casefold())
        if board.flash_write_allowed is not (alias != "Board A"):
            raise E4BoardCV2TransactionError("Board A is verify-only; only B and C may have write permission")
        _validate_image(board.original, alias, "original")
        _validate_image(board.session, alias, "session")
        for phase, profile in (("original", board.original), ("session", board.session)):
            expected_profile = EXPECTED_RUNTIME_PROFILES[alias][phase]
            actual_profile = (profile.firmware, profile.version, profile.cpu_mhz, profile.serial_baud)
            if actual_profile != expected_profile:
                raise E4BoardCV2TransactionError(
                    f"{alias} {phase} runtime profile differs from the frozen v2 role map"
                )
        if contract.pinned_image_hashes is not None:
            phases = contract.pinned_image_hashes.get(alias)
            if (not isinstance(phases, Mapping) or set(phases) != {"original", "session"}
                    or phases["original"] != board.original.sha256
                    or phases["session"] != board.session.sha256):
                raise E4BoardCV2TransactionError(f"{alias} image bytes differ from the plan-pinned hashes")

    control = contract.boards["Board A"]
    if not _same_image_profile(control.original, control.session):
        raise E4BoardCV2TransactionError("Board A session must be identical to its original idle profile")
    for alias in ("Board B", "Board C"):
        board = contract.boards[alias]
        if _same_image_profile(board.original, board.session):
            raise E4BoardCV2TransactionError(f"{alias} must have distinct original and session profiles")


def _validate_image(profile: FirmwareImage, alias: str, phase: str) -> None:
    if not isinstance(profile, FirmwareImage):
        raise E4BoardCV2TransactionError(f"{alias} {phase} profile must be a pinned image")
    if (profile.chip != EXPECTED_CHIP or type(profile.flash_bytes) is not int
            or profile.flash_bytes != EXPECTED_FLASH_BYTES):
        raise E4BoardCV2TransactionError(f"{alias} {phase} must bind ESP8266EX and exact 4 MiB flash")
    if (not isinstance(profile.firmware, str) or not profile.firmware
            or not isinstance(profile.version, str) or not profile.version):
        raise E4BoardCV2TransactionError(f"{alias} {phase} firmware identity is incomplete")
    if (type(profile.cpu_mhz) is not int or profile.cpu_mhz not in (80, 160)
            or type(profile.serial_baud) is not int or profile.serial_baud not in (115200, 460800)):
        raise E4BoardCV2TransactionError(f"{alias} {phase} CPU/baud profile is invalid")
    if type(profile.image) is not bytes or not profile.image:
        raise E4BoardCV2TransactionError(f"{alias} {phase} application image must be nonempty bytes")


def _same_image_profile(left: FirmwareImage, right: FirmwareImage) -> bool:
    return (
        left.firmware, left.version, left.cpu_mhz, left.serial_baud,
        left.chip, left.flash_bytes, left.image,
    ) == (
        right.firmware, right.version, right.cpu_mhz, right.serial_baud,
        right.chip, right.flash_bytes, right.image,
    )


def _check_runtime(info: Mapping[str, Any], alias: str, profile: FirmwareImage) -> None:
    if not isinstance(info, Mapping):
        raise E4BoardCV2TransactionError(f"{alias} INFO response is not an object")
    expected = {
        "chip": profile.chip,
        "flash_bytes": profile.flash_bytes,
        "firmware": profile.firmware,
        "version": profile.version,
        "cpu_mhz": profile.cpu_mhz,
        "radio": "off",
    }
    for field, value in expected.items():
        actual = info.get(field)
        if field in {"flash_bytes", "cpu_mhz"}:
            if type(actual) is not int:
                raise E4BoardCV2TransactionError(f"{alias} {field} INFO is not an exact integer")
        if actual != value:
            raise E4BoardCV2TransactionError(f"{alias} {field} INFO differs from the pinned {profile.version} profile")
    # The query baud is supplied by the admitted host profile to identify().
    # Some deployed INFO implementations omit the baud/format fields, so they
    # are cross-checked when present rather than treated as universal fields.
    if "serial_baud" in info:
        actual_baud = info["serial_baud"]
        if type(actual_baud) is not int or actual_baud != profile.serial_baud:
            raise E4BoardCV2TransactionError(
                f"{alias} reported serial baud differs from the selected {profile.version} host profile"
            )
    if "serial_format" in info and info["serial_format"] != "8N1":
        raise E4BoardCV2TransactionError(f"{alias} reported serial format must be 8N1")
    if (alias == "Board C" and profile.firmware == "sdr8266-rawburst"
            and profile.version == "0.1.5"
            and (info.get("serial_baud") != 460800 or info.get("serial_format") != "8N1")):
        raise E4BoardCV2TransactionError(
            "Board C rawburst 0.1.5 must explicitly report 460800 baud and serial format 8N1"
        )
    if alias == "Board B" and not _holdout_tx_is_off(
        dict(info), original=profile.version == "0.1.18",
    ):
        raise E4BoardCV2TransactionError(
            "Board B TX must report tx_window_ms=0 and every shutdown predicate as verified"
        )


def _readback(ops: DeviceOps, alias: str, port: str, profile: FirmwareImage) -> None:
    actual = ops.read_application_image(alias, port)
    if type(actual) is not bytes or actual != profile.image:
        raise E4BoardCV2TransactionError(f"{alias} full application readback differs from the pinned image")
    if hashlib.sha256(actual).hexdigest() != profile.sha256:
        raise E4BoardCV2TransactionError(f"{alias} full application readback hash mismatch")


def _emit(sink: ReceiptSink, events: list[dict[str, Any]], event: dict[str, Any], contract: SyntheticTransactionContract) -> None:
    document = {
        "schema": "sdr8266-e4-board-c-v2-synthetic-transaction-event-v1",
        "claim_class": "SYNTHETIC_TEST_ONLY",
        "event_index": len(events) + 1,
        "plan_sha256": contract.plan_sha256,
        "method_sha256": contract.method_sha256,
        "seed_receipt_sha256": contract.seed_receipt_sha256,
        "schedule_sha256": contract.schedule_sha256,
        "candidate_plan_sha256": contract.candidate_plan_sha256,
        "analysis_sha256": contract.analysis_sha256,
        "generator_sha256": contract.generator_sha256,
        "template_sha256": contract.template_sha256,
        "seed_origin_proof_available": False,
        "seed_provenance_validation": "RECORDED_CLAIM_ONLY_ORIGIN_UNPROVEN",
        **event,
    }
    try:
        sink.record(dict(document))
    except Exception as exc:
        raise ReceiptSinkFailure("transaction event could not be recorded") from exc
    events.append(document)


def _outcome(
    contract: SyntheticTransactionContract,
    status: str,
    events: list[dict[str, Any]],
    attempted: list[str],
    **extra: Any,
) -> dict[str, Any]:
    return {
        "schema": "sdr8266-e4-board-c-v2-synthetic-transaction-v1",
        "claim_class": "SYNTHETIC_TEST_ONLY",
        "status": status,
        "plan_sha256": contract.plan_sha256,
        "method_sha256": contract.method_sha256,
        "seed_receipt_sha256": contract.seed_receipt_sha256,
        "schedule_sha256": contract.schedule_sha256,
        "candidate_plan_sha256": contract.candidate_plan_sha256,
        "analysis_sha256": contract.analysis_sha256,
        "generator_sha256": contract.generator_sha256,
        "template_sha256": contract.template_sha256,
        "accepted_seed": contract.accepted_seed,
        "seed_origin_proof_available": False,
        "seed_provenance_validation": "RECORDED_CLAIM_ONLY_ORIGIN_UNPROVEN",
        "ports_by_board": {alias: contract.boards[alias].port for alias in BOARD_ORDER},
        "image_hashes_by_board": {
            alias: {
                "original": contract.boards[alias].original.sha256,
                "session": contract.boards[alias].session.sha256,
            }
            for alias in BOARD_ORDER
        },
        "events": list(events),
        "attempted_write_boards": list(attempted),
        "board_a_write_count": 0,
        "tx_start_commands_sent": 0,
        **extra,
    }


def _preflight_board(ops: DeviceOps, board: BoardContract, profile: FirmwareImage) -> None:
    info = ops.identify(board.alias, board.port, profile.serial_baud)
    _check_runtime(info, board.alias, profile)
    _readback(ops, board.alias, board.port, profile)
    # Flash readback can reset the MCU; require a fresh radio-off identity.
    post_readback_info = ops.identify(board.alias, board.port, profile.serial_baud)
    _check_runtime(post_readback_info, board.alias, profile)


def _attempt_rollback(
    contract: SyntheticTransactionContract,
    ops: DeviceOps,
    sink: ReceiptSink,
    events: list[dict[str, Any]],
    attempted: list[str],
) -> dict[str, str]:
    results: dict[str, str] = {}
    for alias in reversed(attempted):
        board = contract.boards[alias]
        original = board.original
        try:
            phase, current = _current_profile(ops, board)
            if phase == "original":
                results[alias] = "PASS_ALREADY_ORIGINAL"
                _emit(sink, events, {"phase": "rollback", "event": "already_original", "board": alias}, contract)
                continue
            if current.sha256 != board.session.sha256:
                raise E4BoardCV2TransactionError("rollback classification is not the exact admitted session image")
            _emit(sink, events, {
                "phase": "rollback",
                "event": "write_attempt",
                "board": alias,
                "image_sha256": original.sha256,
            }, contract)
            ops.write_application_image(alias, board.port, original.image)
            _preflight_board(ops, board, original)
            results[alias] = "PASS"
            _emit(sink, events, {"phase": "rollback", "event": "verified", "board": alias}, contract)
        except Exception as exc:
            results[alias] = "BLOCKED_RECEIPT" if isinstance(exc, ReceiptSinkFailure) else "FAIL"
            # Keep trying to restore earlier attempted boards. The failed row
            # contains only an exception class, never raw serial/error text.
            try:
                _emit(sink, events, {
                    "phase": "rollback",
                    "event": "failed",
                    "board": alias,
                    "failure_type": type(exc).__name__,
                }, contract)
            except Exception:
                pass
    return results


class ReceiptSinkFailure(E4BoardCV2TransactionError):
    """The required pre-write journal could not accept an event."""


def simulate_provision_transaction(
    contract: SyntheticTransactionContract,
    ops: DeviceOps,
    sink: ReceiptSink,
) -> dict[str, Any]:
    """Run the staged provision/rollback state machine against a fake device.

    A complete three-board original readback is required before any write.
    Writes are B then C; attempted writes are journaled before each callback.
    Any failure rewrites all attempted boards in reverse order, never Board A.
    """
    _validate_contract(contract, ops, sink)
    events: list[dict[str, Any]] = []
    attempted: list[str] = []
    for alias in BOARD_ORDER:
        try:
            board = contract.boards[alias]
            _preflight_board(ops, board, board.original)
            _emit(sink, events, {"phase": "preflight", "event": "verified", "board": alias}, contract)
        except ReceiptSinkFailure:
            raise
        except Exception as exc:
            _emit(sink, events, {
                "phase": "preflight",
                "event": "failed",
                "board": alias,
                "failure_type": type(exc).__name__,
            }, contract)
            return _outcome(contract, "FAILED_PRECHECK", events, attempted, failed_board=alias)

    try:
        for alias in ("Board B", "Board C"):
            board = contract.boards[alias]
            target = board.session
            _emit(sink, events, {
                "phase": "provision",
                "event": "write_attempt",
                "board": alias,
                "image_sha256": target.sha256,
            }, contract)
            # Mark before the injected call: a failing write may have partially
            # changed flash and must be included in rollback.
            attempted.append(alias)
            ops.write_application_image(alias, board.port, target.image)
            _readback(ops, alias, board.port, target)
            info = ops.identify(alias, board.port, target.serial_baud)
            _check_runtime(info, alias, target)
            _emit(sink, events, {"phase": "provision", "event": "target_verified", "board": alias}, contract)

        # Final integrated state check includes the untouched A control. The
        # full readback can reset a board, so verify profile/radio-off after it.
        for alias in BOARD_ORDER:
            board = contract.boards[alias]
            expected = board.original if alias == "Board A" else board.session
            _preflight_board(ops, board, expected)
        _emit(sink, events, {"phase": "provision", "event": "ready"}, contract)
        return _outcome(contract, "READY", events, attempted,
                        board_profiles={alias: ("original" if alias == "Board A" else "session")
                                        for alias in BOARD_ORDER})
    except Exception as exc:
        rollback = _attempt_rollback(contract, ops, sink, events, attempted)
        final_verification: dict[str, str] = {}
        if attempted and all(value == "PASS" for value in rollback.values()):
            for alias in BOARD_ORDER:
                try:
                    _preflight_board(ops, contract.boards[alias], contract.boards[alias].original)
                    final_verification[alias] = "PASS"
                except Exception as verify_error:
                    final_verification[alias] = type(verify_error).__name__
        if not attempted:
            status = "FAILED_NO_WRITES"
        elif (all(value == "PASS" for value in rollback.values())
              and all(value == "PASS" for value in final_verification.values())):
            status = "FAILED_ROLLED_BACK"
        else:
            status = "FAILED_ROLLBACK_INCOMPLETE"
        _emit(sink, events, {
            "phase": "provision",
            "event": "failed",
            "failure_type": type(exc).__name__,
            "rollback": rollback,
            "final_verification": final_verification,
        }, contract)
        return _outcome(contract, status, events, attempted,
                        rollback=rollback, final_verification=final_verification,
                        failed_stage="provision-or-final-verification")


def _profile_phase(info: Mapping[str, Any], board: BoardContract) -> str | None:
    for phase, profile in (("original", board.original), ("session", board.session)):
        try:
            _check_runtime(info, board.alias, profile)
        except E4BoardCV2TransactionError:
            continue
        return phase
    return None


def _current_profile(ops: DeviceOps, board: BoardContract) -> tuple[str, FirmwareImage]:
    failures: list[Exception] = []
    for phase, profile in (("original", board.original), ("session", board.session)):
        try:
            info = ops.identify(board.alias, board.port, profile.serial_baud)
        except Exception as exc:
            failures.append(exc)
            continue
        actual_phase = _profile_phase(info, board)
        if actual_phase is None:
            failures.append(E4BoardCV2TransactionError("runtime profile is not admitted"))
            continue
        image = board.original if actual_phase == "original" else board.session
        _readback(ops, board.alias, board.port, image)
        # Re-query at the profile's own baud after the full flash readback.
        verified = ops.identify(board.alias, board.port, image.serial_baud)
        _check_runtime(verified, board.alias, image)
        return actual_phase, image
    raise E4BoardCV2TransactionError(
        f"{board.alias} runtime identity unavailable at either admitted profile baud"
    ) from (failures[-1] if failures else None)


def simulate_restore_transaction(
    contract: SyntheticTransactionContract,
    provision_receipt: Mapping[str, Any],
    current_ports: Mapping[str, str],
    ops: DeviceOps,
    sink: ReceiptSink,
) -> dict[str, Any]:
    """Restore a simulated READY session; partial B/C restore is retryable.

    Unknown profiles, image readback mismatch, a changed port map, or a target
    on Board A fails before any restore write. There is deliberately no
    blind-write recovery path in this simulator.
    """
    _validate_contract(contract, ops, sink)
    expected_ports = {alias: contract.boards[alias].port for alias in BOARD_ORDER}
    if dict(current_ports) != expected_ports:
        raise E4BoardCV2TransactionError("restore port map differs from the plan-bound preparation map")
    expected_images = {
        alias: {
            "original": contract.boards[alias].original.sha256,
            "session": contract.boards[alias].session.sha256,
        }
        for alias in BOARD_ORDER
    }
    if (not isinstance(provision_receipt, Mapping)
            or provision_receipt.get("claim_class") != "SYNTHETIC_TEST_ONLY"
            or provision_receipt.get("status") != "READY"
            or provision_receipt.get("plan_sha256") != contract.plan_sha256
            or provision_receipt.get("method_sha256") != contract.method_sha256
            or provision_receipt.get("seed_receipt_sha256") != contract.seed_receipt_sha256
            or provision_receipt.get("candidate_plan_sha256") != contract.candidate_plan_sha256
            or provision_receipt.get("schedule_sha256") != contract.schedule_sha256
            or provision_receipt.get("analysis_sha256") != contract.analysis_sha256
            or provision_receipt.get("generator_sha256") != contract.generator_sha256
            or provision_receipt.get("template_sha256") != contract.template_sha256
            or provision_receipt.get("ports_by_board") != expected_ports
            or provision_receipt.get("image_hashes_by_board") != expected_images):
        raise E4BoardCV2TransactionError("restore requires this contract's complete READY preparation receipt")

    events: list[dict[str, Any]] = []
    attempted: list[str] = []
    phases: dict[str, str] = {}
    try:
        # Classify and read back every board before the first restore write.
        for alias in BOARD_ORDER:
            board = contract.boards[alias]
            phase, _profile = _current_profile(ops, board)
            if alias == "Board A" and phase != "original":
                raise E4BoardCV2TransactionError("Board A must remain on its original verify-only image")
            phases[alias] = phase
            _emit(sink, events, {"phase": "restore-preflight", "event": "verified", "board": alias,
                                 "profile": phase}, contract)
    except ReceiptSinkFailure:
        raise
    except Exception as exc:
        failed_alias = alias
        _emit(sink, events, {
            "phase": "restore-preflight",
            "event": "failed",
            "board": failed_alias,
            "failure_type": type(exc).__name__,
        }, contract)
        return _outcome(contract, "FAILED_RESTORE_PRECHECK", events, attempted,
                        failed_board=failed_alias, observed_profiles=phases)

    errors: dict[str, str] = {}
    for alias in ("Board B", "Board C"):
        if phases[alias] == "original":
            continue
        board = contract.boards[alias]
        try:
            _emit(sink, events, {
                "phase": "restore",
                "event": "write_attempt",
                "board": alias,
                "image_sha256": board.original.sha256,
            }, contract)
            attempted.append(alias)
            ops.write_application_image(alias, board.port, board.original.image)
            _readback(ops, alias, board.port, board.original)
            info = ops.identify(alias, board.port, board.original.serial_baud)
            _check_runtime(info, alias, board.original)
            _emit(sink, events, {"phase": "restore", "event": "verified", "board": alias}, contract)
        except Exception as exc:
            errors[alias] = type(exc).__name__
            try:
                _emit(sink, events, {"phase": "restore", "event": "failed", "board": alias,
                                     "failure_type": type(exc).__name__}, contract)
            except Exception:
                pass

    try:
        for alias in BOARD_ORDER:
            board = contract.boards[alias]
            _preflight_board(ops, board, board.original)
    except Exception as exc:
        errors.setdefault(alias, type(exc).__name__)

    status = "RESTORED" if not errors else "FAILED_RESTORE_INCOMPLETE"
    _emit(sink, events, {"phase": "restore", "event": status.lower(), "errors": errors}, contract)
    return _outcome(contract, status, events, attempted,
                    restore_errors=errors,
                    final_profiles={alias: "original" for alias in BOARD_ORDER} if not errors else "unverified")
