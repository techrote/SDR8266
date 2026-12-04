"""Plan-bound, fail-closed ESP8266 prepare/restore for the Board C v2 study.

The simulator in :mod:`e4_board_c_v2_transaction` remains synthetic-only.
This module is the separate, explicit physical adapter.  It has no capture,
TX ARM, or TX START path.  Every flash write is preceded by an fsynced journal
intent and followed by exact application-image readback plus a fresh
radio-off profile query.  A physical run still requires a frozen plan bundle,
the reviewed source identities, and an explicit operator confirmation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any, Callable, Mapping, Protocol

from . import e4_board_c_v2_freeze as freeze
from . import e4_board_c_v2_identity as identity
from . import e4_board_c_v2_provision as offline_provision
from . import e4_board_c_v2_transaction as transaction
from .e4_board_c_v2_journal import (
    E4BoardCV2Journal,
    E4BoardCV2JournalError,
    JournalIntegrityError,
    JournalPathError,
    verify_journal,
)
from .rawburst_capture import _parse_info as _parse_rawburst_info
from .txcontrol import _holdout_tx_is_off, _read_tx_info, operate_tx_fixture


_REPO_ROOT = Path(__file__).resolve().parents[2]
_EVIDENCE_ROOT = _REPO_ROOT / "evidence" / "physical" / "receiver-inference-002"
_FLASH_BYTES = 4 * 1024 * 1024
_ESPTOOL_VERSION = "4.14.0"
_BOARD_ORDER = transaction.BOARD_ORDER
_WRITE_ORDER = ("Board B", "Board C")
_READBACK_ROOT = _REPO_ROOT / "evidence" / "physical" / "receiver-inference-002"
_TERMINAL_SCHEMA = "sdr8266-e4-board-c-v2-transaction-terminal-v1"
_PORT_RE = re.compile(r"COM[1-9][0-9]*\Z", re.IGNORECASE)
_SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
_REQUIRED_REVIEWED_SOURCES = frozenset(freeze.REQUIRED_REVIEW_SOURCE_PATHS)


class E4BoardCV2LiveError(RuntimeError):
    """A validation, physical operation, or restoration failure."""


class _StageFailure(E4BoardCV2LiveError):
    def __init__(self, phase: str, code: str, board: str | None = None):
        super().__init__(code)
        self.phase = phase
        self.code = code
        self.board = board


@dataclass(frozen=True)
class FrozenPlanInputs:
    """Exact bytes required by the independent frozen-plan admission seam."""

    plan_bytes: bytes
    seed_receipt_bytes: bytes
    draft_bytes: bytes
    method_bytes: bytes
    generator_bytes: bytes
    template_bytes: bytes
    analysis_source_bytes: Mapping[str, bytes]


@dataclass(frozen=True)
class _LivePlan:
    plan: Mapping[str, Any]
    plan_sha256: str
    seed_receipt_sha256: str
    schedule_sha256: str
    accepted_seed: int
    method_sha256: str
    candidate_plan_sha256: str
    analysis_sha256: str
    generator_sha256: str
    template_sha256: str
    boards: Mapping[str, transaction.BoardContract]
    source_identities: Mapping[str, str]

    def journal_bindings(self, *, preparation_journal_sha256: str | None = None,
                         preparation_receipt_sha256: str | None = None) -> dict[str, str]:
        result = {
            "plan_sha256": self.plan_sha256,
            "schedule_sha256": self.schedule_sha256,
            "method_sha256": self.method_sha256,
            "candidate_plan_sha256": self.candidate_plan_sha256,
            "seed_receipt_sha256": self.seed_receipt_sha256,
            "analysis_sha256": self.analysis_sha256,
            "generator_sha256": self.generator_sha256,
            "template_sha256": self.template_sha256,
        }
        if preparation_journal_sha256 is not None:
            result["preparation_journal_sha256"] = preparation_journal_sha256
        if preparation_receipt_sha256 is not None:
            result["preparation_receipt_sha256"] = preparation_receipt_sha256
        return result


class PhysicalDeviceOps(Protocol):
    """Narrow physical boundary. Implementations must not expose TX start."""

    def verify_selected_endpoints(self) -> None: ...

    def identify(self, alias: str, port: str, profile: transaction.FirmwareImage) -> Mapping[str, Any]: ...

    def flash_bytes(self, alias: str, port: str) -> int: ...

    def read_application_image(self, alias: str, port: str, length: int) -> bytes: ...

    def write_application_image(self, alias: str, port: str, profile: transaction.FirmwareImage) -> None: ...

    def estop_tx(self, alias: str, port: str) -> Mapping[str, Any]: ...


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _strict_json(raw: bytes, label: str) -> dict[str, Any]:
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate JSON field")
            value[key] = item
        return value

    if type(raw) is not bytes or not raw:
        raise E4BoardCV2LiveError(f"{label} must be nonempty bytes")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=object_pairs,
                           parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise E4BoardCV2LiveError(f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise E4BoardCV2LiveError(f"{label} root must be an object")
    return value


def _source_identity_map(validated: Any) -> dict[str, str]:
    raw = getattr(validated, "required_source_identities", None)
    if isinstance(raw, Mapping):
        identities = dict(raw)
    elif isinstance(raw, (list, tuple)):
        identities = {}
        for item in raw:
            if not isinstance(item, Mapping) or not {"path", "sha256"}.issubset(item):
                raise E4BoardCV2LiveError("frozen-plan review source identity is malformed")
            path = item["path"]
            digest = item["sha256"]
            if not isinstance(path, str) or not isinstance(digest, str):
                raise E4BoardCV2LiveError("frozen-plan review source identity is malformed")
            if path in identities:
                raise E4BoardCV2LiveError("frozen-plan review source path is duplicated")
            identities[path] = digest
    else:
        raise E4BoardCV2LiveError("frozen-plan bundle lacks complete reviewed source identities")
    if not _REQUIRED_REVIEWED_SOURCES.issubset(identities):
        raise E4BoardCV2LiveError("toolchain review omits a required Board C v2 physical source")
    for path, digest in identities.items():
        if (not isinstance(path, str) or not path or PureWindowsPath(path).is_absolute()
                or Path(path).is_absolute() or ".." in Path(path).parts
                or not isinstance(digest, str) or not _SHA_RE.fullmatch(digest)):
            raise E4BoardCV2LiveError("toolchain review source identity is invalid")
    return dict(sorted(identities.items()))


def _verify_reviewed_source_bytes(identities: Mapping[str, str], repo_root: Path = _REPO_ROOT) -> None:
    root = repo_root.resolve(strict=True)
    for relative, expected in identities.items():
        path = (root / Path(relative)).resolve(strict=True)
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise E4BoardCV2LiveError("reviewed source path escapes the current repository") from exc
        try:
            actual = freeze._source_sha256(relative, path.read_bytes())
        except OSError as exc:
            raise E4BoardCV2LiveError("reviewed source file is unavailable") from exc
        if actual != expected:
            raise E4BoardCV2LiveError(f"reviewed toolchain source changed: {relative}")


def _validate_frozen_inputs(inputs: FrozenPlanInputs) -> Any:
    try:
        from .e4_board_c_v2_freeze import validate_frozen_plan_bundle
    except ImportError as exc:
        raise E4BoardCV2LiveError("the frozen-plan validator is unavailable") from exc
    try:
        validated = validate_frozen_plan_bundle(
            inputs.plan_bytes,
            inputs.seed_receipt_bytes,
            draft_bytes=inputs.draft_bytes,
            method_bytes=inputs.method_bytes,
            generator_bytes=inputs.generator_bytes,
            template_bytes=inputs.template_bytes,
            analysis_source_bytes=inputs.analysis_source_bytes,
        )
    except Exception as exc:
        raise E4BoardCV2LiveError("frozen-plan bundle admission failed") from exc
    if getattr(validated, "test_fixture_only", True) is not False:
        raise E4BoardCV2LiveError("test-fixture frozen plans cannot be used for physical work")
    identities = _source_identity_map(validated)
    _verify_reviewed_source_bytes(identities)
    return validated


def _profile(alias: str, phase: str, profile: Mapping[str, Any], image: bytes) -> transaction.FirmwareImage:
    if type(image) is not bytes or not image:
        raise E4BoardCV2LiveError(f"{alias} {phase} firmware image is empty")
    if _sha256(image) != profile.get("app_image_sha256"):
        raise E4BoardCV2LiveError(f"{alias} {phase} image hash differs from the frozen plan")
    try:
        return transaction.FirmwareImage(
            firmware=profile["firmware"],
            version=profile["version"],
            cpu_mhz=profile["cpu_mhz"],
            serial_baud=profile["serial_baud"],
            image=image,
            chip=transaction.EXPECTED_CHIP,
            flash_bytes=_FLASH_BYTES,
        )
    except (KeyError, TypeError) as exc:
        raise E4BoardCV2LiveError(f"{alias} {phase} profile is incomplete") from exc


def _build_live_plan(validated: Any, ports: Mapping[str, str], *,
                     image_paths: Mapping[str, Mapping[str, Path]] | None = None) -> _LivePlan:
    normalized_ports = identity._normalize_port_map(ports)
    plan = getattr(validated, "plan", None)
    if not isinstance(plan, Mapping):
        raise E4BoardCV2LiveError("validated frozen-plan mapping is unavailable")
    frozen_inputs = plan.get("frozen_inputs")
    enforcement = plan.get("draft_enforcement")
    if (plan.get("draft_status") != "FROZEN_EXECUTABLE"
            or plan.get("claim_class") != "FROZEN_EXECUTABLE_PLAN"
            or not isinstance(frozen_inputs, Mapping)
            or not isinstance(enforcement, Mapping)
            or enforcement.get("physical_execution_permitted_from_this_artifact") is not True):
        raise E4BoardCV2LiveError("plan is not an admitted frozen executable artifact")
    image_paths = offline_provision._IMAGE_PATHS if image_paths is None else image_paths
    if set(image_paths) != set(_BOARD_ORDER):
        raise E4BoardCV2LiveError("local firmware image paths must cover exactly the three boards")
    boards: dict[str, transaction.BoardContract] = {}
    for alias in _BOARD_ORDER:
        phases = image_paths[alias]
        if not isinstance(phases, Mapping) or set(phases) != {"original", "session"}:
            raise E4BoardCV2LiveError(f"{alias} local image map is incomplete")
        plan_phases = plan.get("role_profiles", {}).get(alias)
        if not isinstance(plan_phases, Mapping):
            raise E4BoardCV2LiveError(f"{alias} frozen role profile is missing")
        images: dict[str, transaction.FirmwareImage] = {}
        for phase in ("original", "session"):
            path = Path(phases[phase]).resolve(strict=True)
            try:
                path.relative_to(_REPO_ROOT.resolve(strict=True))
                raw = path.read_bytes()
            except (ValueError, OSError) as exc:
                raise E4BoardCV2LiveError(f"{alias} {phase} pinned image is missing or outside the repository") from exc
            images[phase] = _profile(alias, phase, plan_phases[phase], raw)
        if alias == "Board A" and images["original"].image != images["session"].image:
            raise E4BoardCV2LiveError("Board A is verify-only and its original/session images must be identical")
        if alias in _WRITE_ORDER and images["original"].image == images["session"].image:
            raise E4BoardCV2LiveError(f"{alias} must have distinct original and session images")
        boards[alias] = transaction.BoardContract(
            alias=alias,
            role=transaction.EXPECTED_ROLES[alias],
            port=normalized_ports[alias],
            original=images["original"],
            session=images["session"],
            flash_write_allowed=alias in _WRITE_ORDER,
        )

    def sha_field(name: str, *, frozen_input: bool = False) -> str:
        value = frozen_inputs.get(name) if frozen_input else getattr(validated, name, None)
        if not isinstance(value, str) or not _SHA_RE.fullmatch(value):
            raise E4BoardCV2LiveError(f"validated frozen-plan {name} is missing")
        return value

    seed = getattr(validated, "seed", None)
    if type(seed) is not int or not 1 <= seed <= 0xFFFFFFFF:
        raise E4BoardCV2LiveError("validated frozen-plan seed is not a nonzero uint32")
    identities = _source_identity_map(validated)
    return _LivePlan(
        plan=dict(plan),
        plan_sha256=sha_field("plan_sha256"),
        seed_receipt_sha256=sha_field("seed_receipt_sha256"),
        schedule_sha256=sha_field("schedule_sha256"),
        accepted_seed=seed,
        method_sha256=sha_field("method_sha256", frozen_input=True),
        candidate_plan_sha256=sha_field("plan_sha256"),
        analysis_sha256=sha_field("analysis_source_manifest_sha256", frozen_input=True),
        generator_sha256=sha_field("generator_sha256", frozen_input=True),
        template_sha256=sha_field("template_sha256", frozen_input=True),
        boards=boards,
        source_identities=identities,
    )


def _board_state(
    ops: PhysicalDeviceOps,
    board: transaction.BoardContract,
    profile: transaction.FirmwareImage,
    *,
    check_flash_capacity: bool,
    allow_tx_estop: bool,
    abort_if_tx_estop: bool = False,
    journal: E4BoardCV2Journal,
    phase: str,
) -> Mapping[str, Any]:
    """Prove runtime/off, capacity and exact app bytes, then recheck runtime."""
    info = ops.identify(board.alias, board.port, profile)
    try:
        transaction._check_runtime(info, board.alias, profile)
    except transaction.E4BoardCV2TransactionError as exc:
        if not (allow_tx_estop and board.alias == "Board B"
                and info.get("chip") == profile.chip
                and info.get("firmware") == profile.firmware
                and info.get("version") == profile.version):
            raise _StageFailure(phase, "runtime_or_radio_off_mismatch", board.alias) from exc
        journal.record({
            "phase": phase,
            "event": "estop_attempt",
            "board": board.alias,
            "profile": "original" if profile.version == "0.1.18" else "session",
            "port_locator": board.port,
            "radio_state": _radio_state(info),
            "tx_start_commands_sent": 0,
        })
        try:
            stop = ops.estop_tx(board.alias, board.port)
        except Exception as stop_exc:
            raise _StageFailure(phase, "tx_estop_failed", board.alias) from stop_exc
        if (not isinstance(stop, Mapping) or stop.get("result") != "PASS"
                or stop.get("radio_off_verified") is not True):
            raise _StageFailure(phase, "tx_estop_not_verified", board.alias)
        journal.record({
            "phase": phase,
            "event": "estop_verified",
            "board": board.alias,
            "profile": "original" if profile.version == "0.1.18" else "session",
            "port_locator": board.port,
            "radio_state": "off",
            "radio_off_verified": True,
            "tx_start_commands_sent": 0,
        })
        info = ops.identify(board.alias, board.port, profile)
        try:
            transaction._check_runtime(info, board.alias, profile)
        except transaction.E4BoardCV2TransactionError as final_exc:
            raise _StageFailure(phase, "radio_off_not_verified_after_estop", board.alias) from final_exc
        if abort_if_tx_estop:
            raise _StageFailure(phase, "source_was_active_at_prepare_preflight", board.alias)

    if check_flash_capacity:
        try:
            actual_capacity = ops.flash_bytes(board.alias, board.port)
        except Exception as exc:
            raise _StageFailure(phase, "flash_id_failed", board.alias) from exc
        if type(actual_capacity) is not int or actual_capacity != _FLASH_BYTES:
            raise _StageFailure(phase, "flash_capacity_mismatch", board.alias)
    try:
        actual = ops.read_application_image(board.alias, board.port, len(profile.image))
    except Exception as exc:
        raise _StageFailure(phase, "application_readback_failed", board.alias) from exc
    if type(actual) is not bytes or actual != profile.image or _sha256(actual) != profile.sha256:
        raise _StageFailure(phase, "application_image_mismatch", board.alias)
    # Flash reads can reset the MCU. Fresh INFO/off is mandatory after each.
    info = ops.identify(board.alias, board.port, profile)
    try:
        transaction._check_runtime(info, board.alias, profile)
    except transaction.E4BoardCV2TransactionError as exc:
        raise _StageFailure(phase, "post_readback_runtime_or_radio_off_mismatch", board.alias) from exc
    return info


def _radio_state(info: Mapping[str, Any]) -> str:
    state = info.get("radio")
    return state if state in {"off", "on"} else "unknown"


def _write_profile(
    ops: PhysicalDeviceOps,
    journal: E4BoardCV2Journal,
    board: transaction.BoardContract,
    profile_name: str,
    profile: transaction.FirmwareImage,
    *,
    phase: str,
    before_write: Callable[[], None] | None = None,
) -> None:
    if not board.flash_write_allowed:
        raise _StageFailure(phase, "board_flash_write_prohibited", board.alias)
    # This event is fsynced by the journal before the physical write callback.
    journal.record({
        "phase": phase,
        "event": "write_attempt",
        "board": board.alias,
        "profile": profile_name,
        "image_sha256": profile.sha256,
        "port_locator": board.port,
        "flash_write_attempted": True,
        "tx_start_commands_sent": 0,
    })
    if before_write is not None:
        before_write()
    try:
        ops.write_application_image(board.alias, board.port, profile)
    except Exception as exc:
        raise _StageFailure(phase, "flash_write_failed", board.alias) from exc


def _record_verified(
    journal: E4BoardCV2Journal,
    board: transaction.BoardContract,
    profile_name: str,
    profile: transaction.FirmwareImage,
    *,
    phase: str,
) -> None:
    journal.record({
        "phase": phase,
        "event": "verified",
        "board": board.alias,
        "profile": profile_name,
        "image_sha256": profile.sha256,
        "port_locator": board.port,
        "radio_state": "off",
        "radio_off_verified": True,
        "tx_start_commands_sent": 0,
    })


def _ensure_board_b_source_off_before_flash_read(
    ops: PhysicalDeviceOps,
    board: transaction.BoardContract,
    journal: E4BoardCV2Journal,
    *,
    phase: str,
) -> str:
    """Check/stop the known TX source before esptool can reset it on open."""
    info = ops.identify(board.alias, board.port, board.original)
    version = info.get("version")
    if (info.get("chip") != transaction.EXPECTED_CHIP
            or info.get("firmware") != "sdr8266-tx-fixed-2412"
            or version not in {"0.1.16", "0.1.18"}):
        raise _StageFailure(phase, "source_profile_not_admitted", board.alias)
    profile_name = "original" if version == "0.1.18" else "session"
    if not _holdout_tx_is_off(info, original=(profile_name == "original")):
        journal.record({
            "phase": phase,
            "event": "estop_attempt",
            "board": board.alias,
            "profile": profile_name,
            "port_locator": board.port,
            "radio_state": _radio_state(info),
            "tx_start_commands_sent": 0,
        })
        try:
            stop = ops.estop_tx(board.alias, board.port)
        except Exception as exc:
            raise _StageFailure(phase, "tx_estop_failed_before_flash_read", board.alias) from exc
        if (not isinstance(stop, Mapping) or stop.get("result") != "PASS"
                or stop.get("radio_off_verified") is not True):
            raise _StageFailure(phase, "tx_estop_not_verified_before_flash_read", board.alias)
        info = ops.identify(board.alias, board.port, board.original)
        if (info.get("chip") != transaction.EXPECTED_CHIP
                or info.get("firmware") != "sdr8266-tx-fixed-2412"
                or info.get("version") != version
                or not _holdout_tx_is_off(info, original=(profile_name == "original"))):
            raise _StageFailure(phase, "tx_off_not_verified_before_flash_read", board.alias)
        journal.record({
            "phase": phase,
            "event": "estop_verified",
            "board": board.alias,
            "profile": profile_name,
            "port_locator": board.port,
            "radio_state": "off",
            "radio_off_verified": True,
            "tx_start_commands_sent": 0,
        })
    journal.record({
        "phase": phase,
        "event": "preflash_off",
        "board": board.alias,
        "profile": profile_name,
        "port_locator": board.port,
        "radio_state": "off",
        "radio_off_verified": True,
        "tx_start_commands_sent": 0,
    })
    return profile_name


def _tx_profile_identity_matches(
    info: Mapping[str, Any], profile: transaction.FirmwareImage,
) -> bool:
    """Require INFO to identify the exact admitted Board B TX profile."""
    if not isinstance(info, Mapping):
        return False
    expected: dict[str, Any] = {
        "chip": profile.chip,
        "flash_bytes": profile.flash_bytes,
        "firmware": profile.firmware,
        "version": profile.version,
        "cpu_mhz": profile.cpu_mhz,
    }
    for field, value in expected.items():
        actual = info.get(field)
        if field in {"flash_bytes", "cpu_mhz"} and type(actual) is not int:
            return False
        if actual != value:
            return False
    if ("serial_baud" in info
            and (type(info["serial_baud"]) is not int
                 or info["serial_baud"] != profile.serial_baud)):
        return False
    if "serial_format" in info and info["serial_format"] != "8N1":
        return False
    return True


def _ensure_board_b_source_off_before_flash_write(
    ops: PhysicalDeviceOps,
    board: transaction.BoardContract,
    profile: transaction.FirmwareImage,
    journal: E4BoardCV2Journal,
    *,
    phase: str,
) -> None:
    """Freshly prove B's exact TX profile off immediately before a flash write.

    If an admitted Board B TX image has been re-armed since preflight, send
    only the bounded ESTOP recovery and require a fresh INFO/off readback.
    The durable ``prewrite_off_verified`` event is followed by the write
    intent; no serial/device operation occurs between that event and the
    actual application-image write.
    """
    if (board.alias != "Board B"
            or profile.firmware != "sdr8266-tx-fixed-2412"
            or profile.version not in {"0.1.16", "0.1.18"}):
        raise _StageFailure(phase, "prewrite_tx_profile_not_admitted", board.alias)
    profile_name = "original" if profile.version == "0.1.18" else "session"
    try:
        info = ops.identify(board.alias, board.port, profile)
    except Exception as exc:
        raise _StageFailure(phase, "prewrite_source_info_failed", board.alias) from exc
    if not _tx_profile_identity_matches(info, profile):
        raise _StageFailure(phase, "prewrite_source_profile_mismatch", board.alias)

    try:
        transaction._check_runtime(info, board.alias, profile)
    except transaction.E4BoardCV2TransactionError:
        journal.record({
            "phase": phase,
            "event": "estop_attempt",
            "board": board.alias,
            "profile": profile_name,
            "port_locator": board.port,
            "radio_state": _radio_state(info),
            "tx_start_commands_sent": 0,
        })
        try:
            stop = ops.estop_tx(board.alias, board.port)
        except Exception as exc:
            raise _StageFailure(phase, "prewrite_tx_estop_failed", board.alias) from exc
        if (not isinstance(stop, Mapping) or stop.get("result") != "PASS"
                or stop.get("radio_off_verified") is not True):
            raise _StageFailure(phase, "prewrite_tx_estop_not_verified", board.alias)
        try:
            info = ops.identify(board.alias, board.port, profile)
            transaction._check_runtime(info, board.alias, profile)
        except Exception as exc:
            raise _StageFailure(phase, "prewrite_source_off_readback_failed", board.alias) from exc
        journal.record({
            "phase": phase,
            "event": "estop_verified",
            "board": board.alias,
            "profile": profile_name,
            "port_locator": board.port,
            "radio_state": "off",
            "radio_off_verified": True,
            "tx_start_commands_sent": 0,
        })

    journal.record({
        "phase": phase,
        "event": "prewrite_off_verified",
        "board": board.alias,
        "profile": profile_name,
        "image_sha256": profile.sha256,
        "port_locator": board.port,
        "radio_state": "off",
        "radio_off_verified": True,
        "tx_start_commands_sent": 0,
    })


def _verify_all(
    contract: _LivePlan,
    ops: PhysicalDeviceOps,
    journal: E4BoardCV2Journal,
    phase_by_board: Mapping[str, str],
    *,
    phase: str,
    check_flash_capacity: bool,
    allow_tx_estop: bool = False,
) -> dict[str, str]:
    results: dict[str, str] = {}
    for alias in _BOARD_ORDER:
        board = contract.boards[alias]
        profile_name = phase_by_board[alias]
        profile = board.original if profile_name == "original" else board.session
        try:
            _board_state(
                ops, board, profile, check_flash_capacity=check_flash_capacity,
                allow_tx_estop=allow_tx_estop, journal=journal, phase=phase,
            )
        except Exception as exc:
            results[alias] = "FAIL"
            journal.record({
                "phase": phase,
                "event": "failed",
                "board": alias,
                "profile": profile_name,
                "failure_type": type(exc).__name__,
                "failure_code": getattr(exc, "code", "verification_failed"),
                "port_locator": board.port,
                "radio_state": "unknown",
            })
            continue
        results[alias] = "PASS"
        _record_verified(journal, board, profile_name, profile, phase=phase)
    return results


def _classify_current_profile(
    contract: _LivePlan,
    ops: PhysicalDeviceOps,
    journal: E4BoardCV2Journal,
    board: transaction.BoardContract,
    *,
    phase: str,
    allow_tx_estop: bool,
) -> str:
    """Classify only exact admitted image bytes; unknown images are never written."""
    matched: list[str] = []
    profile_names = ("original",) if board.alias == "Board A" else ("original", "session")
    for profile_name in profile_names:
        profile = board.original if profile_name == "original" else board.session
        try:
            actual = ops.read_application_image(board.alias, board.port, len(profile.image))
        except Exception as exc:
            raise _StageFailure(phase, "classification_readback_failed", board.alias) from exc
        if type(actual) is bytes and actual == profile.image and _sha256(actual) == profile.sha256:
            matched.append(profile_name)
    if len(matched) != 1:
        raise _StageFailure(phase, "unknown_or_ambiguous_application_image", board.alias)
    profile_name = matched[0]
    profile = board.original if profile_name == "original" else board.session
    info = ops.identify(board.alias, board.port, profile)
    try:
        transaction._check_runtime(info, board.alias, profile)
    except transaction.E4BoardCV2TransactionError as exc:
        if not (allow_tx_estop and board.alias == "Board B"
                and info.get("chip") == profile.chip
                and info.get("firmware") == profile.firmware
                and info.get("version") == profile.version):
            raise _StageFailure(phase, "classified_profile_runtime_or_radio_off_mismatch", board.alias) from exc
        # _board_state performs the only allowed STOP/ESTOP recovery and then
        # repeats readback plus status. It never exposes ARM or START.
        info = _board_state(
            ops, board, profile, check_flash_capacity=False,
            allow_tx_estop=True, journal=journal, phase=phase,
        )
    if phase == "restore_classify":
        # _check_runtime above accepted this exact INFO/off readback; persist
        # it on the classification event because independent replay requires
        # each board's image classification to carry its own radio-off proof.
        journal.record({
            "phase": phase,
            "event": "verified",
            "board": board.alias,
            "profile": profile_name,
            "image_sha256": profile.sha256,
            "port_locator": board.port,
            "radio_state": _radio_state(info),
            "radio_off_verified": info.get("radio") == "off",
            "tx_start_commands_sent": 0,
        })
    return profile_name


def _terminal_bytes(
    contract: _LivePlan,
    *,
    result: str,
    journal: E4BoardCV2Journal,
    ports: Mapping[str, str],
    phase: str,
    board_results: Mapping[str, str],
    evidence_root: str | Path,
) -> bytes:
    root = Path(evidence_root).resolve(strict=True)
    try:
        journal_relative_dir = journal.transaction_dir.resolve(strict=True).relative_to(root).as_posix()
    except (OSError, ValueError) as exc:
        raise E4BoardCV2LiveError("transaction journal directory is outside the evidence root") from exc
    receipt = {
        "schema": _TERMINAL_SCHEMA,
        "phase": phase,
        "result": result,
        "claim_class": "PHYSICAL_FLASH_PREPARE_RESTORE_RECEIPT",
        "physical_execution_permitted_by_plan": True,
        "plan_sha256": contract.plan_sha256,
        "schedule_sha256": contract.schedule_sha256,
        "seed_receipt_sha256": contract.seed_receipt_sha256,
        "accepted_seed": contract.accepted_seed,
        "ports_by_board": dict(ports),
        "profiles_by_board": {
            alias: {
                "role": contract.boards[alias].role,
                "original_sha256": contract.boards[alias].original.sha256,
                "session_sha256": contract.boards[alias].session.sha256,
            }
            for alias in _BOARD_ORDER
        },
        "board_results": dict(board_results),
        "journal_relative_dir": journal_relative_dir,
        "journal_event_count": journal.sequence,
        "journal_last_event_sha256": journal.last_event_sha256,
        "tx_arm_commands_sent": 0,
        "tx_start_commands_sent": 0,
        "radio_measurement": "NOT_RUN",
        "rf_output_calibration": "NOT_RUN",
    }
    return (json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _write_terminal_exclusive(directory: Path, filename: str, data: bytes) -> Path:
    if filename not in {"prepare-terminal.json", "restore-terminal.json"}:
        raise E4BoardCV2LiveError("unsupported terminal receipt name")
    path = directory / filename
    try:
        with path.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise E4BoardCV2LiveError("terminal receipt already exists; refusing overwrite") from exc
    except OSError as exc:
        raise E4BoardCV2LiveError("terminal receipt could not be written and synced") from exc
    return path


def _finish_transaction(
    contract: _LivePlan,
    journal: E4BoardCV2Journal,
    *,
    result: str,
    ports: Mapping[str, str],
    phase: str,
    board_results: Mapping[str, str],
    evidence_root: str | Path,
) -> dict[str, Any]:
    journal.record({
        "phase": phase,
        "event": "complete" if result in {"READY", "RESTORED", "ROLLED_BACK"} else "incomplete",
        "result": result,
        "tx_start_commands_sent": 0,
        "final_verification": dict(board_results),
    })
    terminal = _terminal_bytes(
        contract, result=result, journal=journal, ports=ports,
        phase=phase, board_results=board_results, evidence_root=evidence_root,
    )
    directory = journal.transaction_dir
    try:
        journal.close()
    except E4BoardCV2JournalError as exc:
        raise E4BoardCV2LiveError("journal close did not confirm durable state; session status is unresolved") from exc
    filename = "prepare-terminal.json" if phase == "prepare" else "restore-terminal.json"
    terminal_path = _write_terminal_exclusive(directory, filename, terminal)
    return {
        "schema": _TERMINAL_SCHEMA,
        "result": result,
        "phase": phase,
        "journal": directory / "events.jsonl",
        "terminal_receipt": terminal_path,
        "journal_event_count": json.loads(terminal)["journal_event_count"],
        "journal_last_event_sha256": json.loads(terminal)["journal_last_event_sha256"],
        "board_results": dict(board_results),
        "tx_arm_commands_sent": 0,
        "tx_start_commands_sent": 0,
    }


def _prepare_state_machine(
    contract: _LivePlan,
    ops: PhysicalDeviceOps,
    journal: E4BoardCV2Journal,
    ports: Mapping[str, str],
    evidence_root: str | Path,
) -> dict[str, Any]:
    journal.record({"phase": "prepare", "event": "started", "result": "IN_PROGRESS",
                    "tx_start_commands_sent": 0})
    try:
        ops.verify_selected_endpoints()
    except Exception as exc:
        journal.record({"phase": "prepare", "event": "failed", "failure_type": type(exc).__name__,
                        "failure_code": getattr(exc, "code", "selected_endpoint_check_failed")})
        return _finish_transaction(contract, journal, result="FAILED_PRECHECK", ports=ports,
                                   phase="prepare", board_results={alias: "NOT_RUN" for alias in _BOARD_ORDER},
                                   evidence_root=evidence_root)

    # Prove all three original states before the first image write.
    for alias in _BOARD_ORDER:
        board = contract.boards[alias]
        try:
            _board_state(
                ops, board, board.original, check_flash_capacity=True,
                allow_tx_estop=(alias == "Board B"), abort_if_tx_estop=(alias == "Board B"),
                journal=journal, phase="preflight",
            )
        except Exception as exc:
            journal.record({"phase": "preflight", "event": "failed", "board": alias,
                            "profile": "original", "failure_type": type(exc).__name__,
                            "failure_code": getattr(exc, "code", "original_preflight_failed"),
                            "port_locator": board.port, "radio_state": "unknown"})
            return _finish_transaction(contract, journal, result="FAILED_PRECHECK", ports=ports,
                                       phase="prepare", board_results={
                                           current: "PASS" if current in _BOARD_ORDER[:_BOARD_ORDER.index(alias)] else "FAIL"
                                           if current == alias else "NOT_RUN"
                                           for current in _BOARD_ORDER
                                       }, evidence_root=evidence_root)
        journal.record({"phase": "preflight", "event": "verified", "board": alias,
                        "profile": "original", "image_sha256": board.original.sha256,
                        "port_locator": board.port, "radio_state": "off", "radio_off_verified": True})

    attempted: list[str] = []
    failure: Exception | None = None
    for alias in _WRITE_ORDER:
        board = contract.boards[alias]
        try:
            if alias == "Board B":
                _ensure_board_b_source_off_before_flash_write(
                    ops, board, board.original, journal, phase="prepare",
                )
            _write_profile(ops, journal, board, "session", board.session, phase="prepare",
                           before_write=lambda alias=alias: attempted.append(alias))
            _board_state(ops, board, board.session, check_flash_capacity=False,
                         allow_tx_estop=False, journal=journal, phase="prepare")
            _record_verified(journal, board, "session", board.session, phase="prepare")
        except Exception as exc:
            failure = exc
            break

    if failure is None:
        final = {"Board A": "original", "Board B": "session", "Board C": "session"}
        checks = _verify_all(contract, ops, journal, final, phase="final_prepare",
                             check_flash_capacity=False)
        if all(value == "PASS" for value in checks.values()):
            return _finish_transaction(contract, journal, result="READY", ports=ports,
                                       phase="prepare", board_results=checks,
                                       evidence_root=evidence_root)
        failure = _StageFailure("final_prepare", "final_profile_or_off_verification_failed")

    journal.record({"phase": "prepare", "event": "failed",
                    "failure_type": type(failure).__name__,
                    "failure_code": getattr(failure, "code", "prepare_failed")})
    rollback: dict[str, str] = {}
    for alias in reversed(attempted):
        board = contract.boards[alias]
        try:
            current = _classify_current_profile(contract, ops, journal, board,
                                                phase="rollback", allow_tx_estop=False)
            if current == "session":
                if alias == "Board B":
                    _ensure_board_b_source_off_before_flash_write(
                        ops, board, board.session, journal, phase="rollback",
                    )
                _write_profile(ops, journal, board, "original", board.original, phase="rollback")
                _board_state(ops, board, board.original, check_flash_capacity=False,
                             allow_tx_estop=False, journal=journal, phase="rollback")
                _record_verified(journal, board, "original", board.original, phase="rollback")
            rollback[alias] = "PASS"
        except Exception as exc:
            rollback[alias] = type(exc).__name__ if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,79}", type(exc).__name__) else "FAIL"
            try:
                journal.record({"phase": "rollback", "event": "failed", "board": alias,
                                "failure_type": type(exc).__name__,
                                "failure_code": getattr(exc, "code", "rollback_failed"),
                                "port_locator": board.port, "radio_state": "unknown"})
            except E4BoardCV2JournalError:
                raise
    originals = {alias: "original" for alias in _BOARD_ORDER}
    final_results = _verify_all(contract, ops, journal, originals, phase="final_rollback",
                                check_flash_capacity=False)
    result = "ROLLED_BACK" if all(x == "PASS" for x in final_results.values()) else "RESTORE_REQUIRED"
    if rollback:
        final_results = {**final_results, **{alias: value for alias, value in rollback.items() if value != "PASS"}}
    return _finish_transaction(contract, journal, result=result, ports=ports,
                               phase="prepare", board_results=final_results,
                               evidence_root=evidence_root)


def _load_prepare_receipt(
    contract: _LivePlan,
    prepared_dir: str | Path,
    ports: Mapping[str, str],
    evidence_root: str | Path,
) -> tuple[dict[str, Any], bytes, Any]:
    root = Path(evidence_root).resolve(strict=True)
    rel = Path(prepared_dir)
    if rel.is_absolute() or PureWindowsPath(str(prepared_dir)).is_absolute() or ".." in rel.parts:
        raise E4BoardCV2LiveError("prepared directory must be a relative evidence path")
    directory = (root / rel).resolve(strict=True)
    try:
        directory.relative_to(root)
    except ValueError as exc:
        raise E4BoardCV2LiveError("prepared directory escapes the evidence root") from exc
    receipt_path = directory / "prepare-terminal.json"
    try:
        raw = receipt_path.read_bytes()
    except OSError as exc:
        raise E4BoardCV2LiveError("hash-bound READY preparation receipt is unavailable") from exc
    receipt = _strict_json(raw, "prepare terminal receipt")
    required = {
        "schema", "phase", "result", "claim_class", "physical_execution_permitted_by_plan",
        "plan_sha256", "schedule_sha256", "seed_receipt_sha256", "accepted_seed", "ports_by_board",
        "profiles_by_board", "board_results", "journal_relative_dir", "journal_event_count",
        "journal_last_event_sha256", "tx_arm_commands_sent", "tx_start_commands_sent",
        "radio_measurement", "rf_output_calibration",
    }
    if set(receipt) != required or receipt.get("schema") != _TERMINAL_SCHEMA:
        raise E4BoardCV2LiveError("prepare terminal receipt has an unsupported schema/field set")
    if (receipt.get("phase") != "prepare" or receipt.get("result") != "READY"
            or receipt.get("physical_execution_permitted_by_plan") is not True
            or receipt.get("plan_sha256") != contract.plan_sha256
            or receipt.get("schedule_sha256") != contract.schedule_sha256
            or receipt.get("seed_receipt_sha256") != contract.seed_receipt_sha256
            or receipt.get("accepted_seed") != contract.accepted_seed
            or receipt.get("ports_by_board") != dict(ports)
            or receipt.get("tx_arm_commands_sent") != 0
            or receipt.get("tx_start_commands_sent") != 0):
        raise E4BoardCV2LiveError("prepare receipt is not READY for this exact frozen plan and port map")
    if (type(receipt.get("journal_event_count")) is not int or receipt["journal_event_count"] <= 0
            or not isinstance(receipt.get("journal_last_event_sha256"), str)
            or not _SHA_RE.fullmatch(receipt["journal_last_event_sha256"])):
        raise E4BoardCV2LiveError("prepare receipt terminal journal anchor is invalid")
    journal_rel = receipt.get("journal_relative_dir")
    if not isinstance(journal_rel, str) or Path(journal_rel).as_posix() != rel.as_posix():
        raise E4BoardCV2LiveError("prepare receipt points at a different transaction journal")
    expected_profiles = {
        alias: {
            "role": contract.boards[alias].role,
            "original_sha256": contract.boards[alias].original.sha256,
            "session_sha256": contract.boards[alias].session.sha256,
        }
        for alias in _BOARD_ORDER
    }
    if receipt.get("profiles_by_board") != expected_profiles:
        raise E4BoardCV2LiveError("prepare receipt image/profile bindings differ from the frozen plan")
    try:
        replay = verify_journal(
            root, rel,
            expected_bindings=contract.journal_bindings(),
            expected_event_count=receipt["journal_event_count"],
            expected_last_event_sha256=receipt["journal_last_event_sha256"],
        )
    except (E4BoardCV2JournalError, OSError) as exc:
        raise E4BoardCV2LiveError("preparation event journal did not replay against its terminal anchor") from exc
    if (not replay.events
            or replay.events[-1].get("event", {}).get("phase") != "prepare"
            or replay.events[-1].get("event", {}).get("event") != "complete"
            or replay.events[-1].get("event", {}).get("result") != "READY"):
        raise E4BoardCV2LiveError("preparation journal does not end in an anchored READY event")
    return receipt, raw, replay


def _restore_state_machine(
    contract: _LivePlan,
    ops: PhysicalDeviceOps,
    journal: E4BoardCV2Journal,
    ports: Mapping[str, str],
    classifications: Mapping[str, str],
    evidence_root: str | Path,
) -> dict[str, Any]:
    journal.record({"phase": "restore", "event": "started", "result": "IN_PROGRESS",
                    "tx_start_commands_sent": 0})
    # All three exact images, identities and off states are classified before
    # the first restoration write. Board A is always readback-only.
    for alias in _BOARD_ORDER:
        board = contract.boards[alias]
        profile_name = classifications[alias]
        profile = board.original if profile_name == "original" else board.session
        try:
            _board_state(ops, board, profile, check_flash_capacity=True,
                         allow_tx_estop=(alias == "Board B"), journal=journal, phase="restore_preflight")
        except Exception as exc:
            journal.record({"phase": "restore_preflight", "event": "failed", "board": alias,
                            "profile": profile_name, "failure_type": type(exc).__name__,
                            "failure_code": getattr(exc, "code", "restore_preflight_failed"),
                            "port_locator": board.port, "radio_state": "unknown"})
            statuses = {name: "PASS" if name in _BOARD_ORDER[:_BOARD_ORDER.index(alias)] else
                        "FAIL" if name == alias else "NOT_RUN" for name in _BOARD_ORDER}
            return _finish_transaction(contract, journal, result="FAILED_PRECHECK", ports=ports,
                                       phase="restore", board_results=statuses,
                                       evidence_root=evidence_root)
        _record_verified(journal, board, profile_name, profile, phase="restore_preflight")

    # B/C only; an already-original image is verified and skipped.
    for alias in _WRITE_ORDER:
        if classifications[alias] == "original":
            continue
        board = contract.boards[alias]
        try:
            if alias == "Board B":
                _ensure_board_b_source_off_before_flash_write(
                    ops, board, board.session, journal, phase="restore",
                )
            _write_profile(ops, journal, board, "original", board.original, phase="restore")
            _board_state(ops, board, board.original, check_flash_capacity=False,
                         allow_tx_estop=False, journal=journal, phase="restore")
            _record_verified(journal, board, "original", board.original, phase="restore")
        except Exception as exc:
            journal.record({"phase": "restore", "event": "failed", "board": alias,
                            "profile": "original", "failure_type": type(exc).__name__,
                            "failure_code": getattr(exc, "code", "restore_write_or_readback_failed"),
                            "port_locator": board.port, "radio_state": "unknown"})
            # Continue to restore the other eligible board; both were
            # positively classified before any write.

    expected = {alias: "original" for alias in _BOARD_ORDER}
    checks = _verify_all(contract, ops, journal, expected, phase="final_restore",
                         check_flash_capacity=False, allow_tx_estop=True)
    result = "RESTORED" if all(value == "PASS" for value in checks.values()) else "RESTORE_INCOMPLETE"
    return _finish_transaction(contract, journal, result=result, ports=ports,
                               phase="restore", board_results=checks,
                               evidence_root=evidence_root)


def prepare_physical_session(
    *,
    inputs: FrozenPlanInputs,
    ports_by_board: Mapping[str, str],
    transaction_dir: str | Path,
    evidence_root: str | Path = _EVIDENCE_ROOT,
    operator_confirmed_physical_prepare: bool = False,
    device_ops: PhysicalDeviceOps | None = None,
    image_paths: Mapping[str, Mapping[str, Path]] | None = None,
    journal_factory: Callable[..., E4BoardCV2Journal] = E4BoardCV2Journal.create,
) -> dict[str, Any]:
    """Verify and install the exact B-source/C-receiver plan profiles.

    Calling this function is an explicit physical operation; the additional
    boolean mirrors the CLI's required ``--execute-physical-prepare`` switch.
    The new directory/journal is durably created before endpoint enumeration
    or any serial/flash operation. A/C are never flash-written.
    """
    validated = _validate_frozen_inputs(inputs)
    contract = _build_live_plan(validated, ports_by_board, image_paths=image_paths)
    ports = {alias: contract.boards[alias].port for alias in _BOARD_ORDER}
    if operator_confirmed_physical_prepare is not True:
        raise E4BoardCV2LiveError("physical prepare requires explicit operator confirmation")
    root = Path(evidence_root).resolve(strict=True)
    if device_ops is None:
        raise E4BoardCV2LiveError("physical device adapter construction requires the CLI execution path")
    journal = journal_factory(root, transaction_dir, bindings=contract.journal_bindings())
    # If the initial fsynced event cannot be written, this stops before the
    # first endpoint enumeration or serial/flash operation.
    try:
        return _prepare_state_machine(contract, device_ops, journal, ports, root)
    except E4BoardCV2JournalError:
        try:
            journal.close()
        finally:
            raise
    except Exception as exc:
        try:
            journal.record({"phase": "prepare", "event": "failed",
                            "failure_type": type(exc).__name__,
                            "failure_code": getattr(exc, "code", "unexpected_failure")})
            # An unexpected exception can happen after a write was attempted.
            # Never label this preflight-safe or claim rollback; require exact
            # image classification and restoration through the anchored path.
            return _finish_transaction(contract, journal, result="RESTORE_REQUIRED", ports=ports,
                                       phase="prepare", board_results={alias: "UNKNOWN" for alias in _BOARD_ORDER},
                                       evidence_root=root)
        except E4BoardCV2JournalError:
            try:
                journal.close()
            finally:
                raise


def restore_physical_session(
    *,
    inputs: FrozenPlanInputs,
    ports_by_board: Mapping[str, str],
    prepared_dir: str | Path,
    transaction_dir: str | Path,
    evidence_root: str | Path = _EVIDENCE_ROOT,
    operator_confirmed_physical_restore: bool = False,
    device_ops: PhysicalDeviceOps | None = None,
    image_paths: Mapping[str, Mapping[str, Path]] | None = None,
    journal_factory: Callable[..., E4BoardCV2Journal] = E4BoardCV2Journal.create,
) -> dict[str, Any]:
    """Restore B/C to their exact pre-session app images; verify A read-only."""
    validated = _validate_frozen_inputs(inputs)
    contract = _build_live_plan(validated, ports_by_board, image_paths=image_paths)
    ports = {alias: contract.boards[alias].port for alias in _BOARD_ORDER}
    if operator_confirmed_physical_restore is not True:
        raise E4BoardCV2LiveError("physical restore requires explicit operator confirmation")
    if device_ops is None:
        raise E4BoardCV2LiveError("physical device adapter construction requires the CLI execution path")
    receipt, receipt_bytes, prepared_replay = _load_prepare_receipt(
        contract, prepared_dir, ports, evidence_root,
    )
    prepare_journal_path = Path(evidence_root) / Path(prepared_dir) / "events.jsonl"
    try:
        prepare_journal_sha256 = _sha256(prepare_journal_path.read_bytes())
    except OSError as exc:
        raise E4BoardCV2LiveError("preparation journal is unavailable for restore binding") from exc
    restore_bindings = contract.journal_bindings(
        preparation_journal_sha256=prepare_journal_sha256,
        preparation_receipt_sha256=_sha256(receipt_bytes),
    )
    root = Path(evidence_root).resolve(strict=True)
    journal = journal_factory(root, transaction_dir, bindings=restore_bindings)
    try:
        journal.record({"phase": "restore", "event": "preparation_linked",
                        "preparation_journal_sha256": prepare_journal_sha256,
                        "preparation_receipt_sha256": _sha256(receipt_bytes),
                        "preparation_event_count": receipt["journal_event_count"],
                        "tx_start_commands_sent": 0})
        device_ops.verify_selected_endpoints()
        classifications: dict[str, str] = {}
        for alias in _BOARD_ORDER:
            board = contract.boards[alias]
            try:
                if alias == "Board B":
                    _ensure_board_b_source_off_before_flash_read(
                        device_ops, board, journal, phase="restore_classify",
                    )
                device_ops.flash_bytes(alias, board.port)
                classifications[alias] = _classify_current_profile(
                    contract, device_ops, journal, board, phase="restore_classify",
                    allow_tx_estop=(alias == "Board B"),
                )
                if alias == "Board A" and classifications[alias] != "original":
                    raise _StageFailure("restore_classify", "verify_only_board_not_original", alias)
            except Exception as exc:
                journal.record({"phase": "restore_classify", "event": "failed", "board": alias,
                                "failure_type": type(exc).__name__,
                                "failure_code": getattr(exc, "code", "profile_classification_failed"),
                                "port_locator": board.port, "radio_state": "unknown"})
                return _finish_transaction(
                    contract, journal, result="FAILED_PRECHECK", ports=ports,
                    phase="restore", board_results={
                        current: "PASS" if current in _BOARD_ORDER[:_BOARD_ORDER.index(alias)] else
                        "FAIL" if current == alias else "NOT_RUN" for current in _BOARD_ORDER
                    }, evidence_root=root,
                )
        return _restore_state_machine(contract, device_ops, journal, ports, classifications, root)
    except E4BoardCV2JournalError:
        try:
            journal.close()
        finally:
            raise
    except Exception as exc:
        try:
            journal.record({"phase": "restore", "event": "failed",
                            "failure_type": type(exc).__name__,
                            "failure_code": getattr(exc, "code", "unexpected_failure")})
            return _finish_transaction(contract, journal, result="RESTORE_INCOMPLETE", ports=ports,
                                       phase="restore", board_results={alias: "UNKNOWN" for alias in _BOARD_ORDER},
                                       evidence_root=root)
        except E4BoardCV2JournalError:
            try:
                journal.close()
            finally:
                raise


class Esp8266LiveOps:
    """Real ESP8266 transport adapter with no TX ARM/START method."""

    def __init__(
        self,
        ports_by_board: Mapping[str, str],
        scratch_root: str | Path,
        *,
        port_enumerator: Callable[[], Any] | None = None,
        serial_factory: Callable[..., Any] | None = None,
        process_runner: Callable[..., Any] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        from serial.tools import list_ports
        from .serialbench import _connect

        self.ports = identity._normalize_port_map(ports_by_board)
        self.scratch_root = Path(scratch_root).resolve(strict=True)
        self.port_enumerator = port_enumerator or list_ports.comports
        self.serial_factory = serial_factory or _connect
        self.process_runner = process_runner or subprocess.run
        self.monotonic = monotonic
        self._esptool_checked = False

    def verify_selected_endpoints(self) -> None:
        _descriptors, status = identity._enumerate_selected(self.ports, self.port_enumerator)
        if any(status[alias].get("enumeration_result") != "PASS" for alias in _BOARD_ORDER):
            raise _StageFailure("enumeration", "selected_ch340_endpoint_not_verified")

    def _esptool(self, args: list[str], *, port: str | None = None, timeout: int = 120) -> Any:
        if port is not None:
            self.verify_selected_endpoints()
        command = [sys.executable, "-m", "esptool", "--chip", "esp8266"]
        if port is not None:
            command.extend(["--port", port, "--baud", "115200"])
        command.extend(args)
        try:
            result = self.process_runner(command, capture_output=True, text=True,
                                         timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            raise _StageFailure("esptool", "esptool_command_unavailable") from exc
        if getattr(result, "returncode", 1) != 0:
            raise _StageFailure("esptool", "esptool_command_failed")
        return result

    def _check_esptool(self) -> None:
        if self._esptool_checked:
            return
        result = self._esptool(["version"], timeout=30)
        output = f"{getattr(result, 'stdout', '')}\n{getattr(result, 'stderr', '')}"
        if _ESPTOOL_VERSION not in output:
            raise _StageFailure("toolchain", "esptool_version_mismatch")
        self._esptool_checked = True

    def identify(self, alias: str, port: str, profile: transaction.FirmwareImage) -> Mapping[str, Any]:
        self.verify_selected_endpoints()
        baud = profile.serial_baud
        if alias == "Board C" and profile.firmware == "sdr8266-rawburst" and profile.version == "0.1.5":
            baud = 460800
        try:
            with self.serial_factory(port, baud, timeout=0.25) as ser:
                ser.reset_input_buffer()
                if profile.firmware == "sdr8266-rawburst":
                    command, prefix = b"INFO?\n", b"INFO "
                    info = self._read_prefixed_info(ser, command, prefix, rawburst=True)
                elif profile.firmware == "sdr8266-tx-fixed-2412":
                    info = _read_tx_info(ser)
                elif profile.firmware == "sdr8266-rx-iqest":
                    info = self._read_rx_info(ser)
                else:
                    raise _StageFailure("identity", "unsupported_firmware_profile", alias)
        except _StageFailure:
            raise
        except Exception as exc:
            raise _StageFailure("identity", "serial_info_exchange_failed", alias) from exc
        return info

    def _read_prefixed_info(self, ser: Any, request: bytes, prefix: bytes, *, rawburst: bool) -> dict[str, Any]:
        for _attempt in range(3):
            try:
                ser.write(request)
                ser.flush()
            except Exception as exc:
                raise _StageFailure("identity", "info_command_failed") from exc
            deadline = self.monotonic() + 1.5
            while self.monotonic() < deadline:
                try:
                    line = ser.readline()
                except Exception as exc:
                    raise _StageFailure("identity", "info_read_failed") from exc
                if not line or not line.startswith(prefix):
                    continue
                try:
                    return (_parse_rawburst_info(line.rstrip(b"\r\n")) if rawburst
                            else json.loads(line.decode("utf-8")))
                except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise _StageFailure("identity", "info_payload_invalid") from exc
        raise _StageFailure("identity", "info_timeout")

    def _read_rx_info(self, ser: Any) -> dict[str, Any]:
        for _attempt in range(3):
            try:
                ser.write(b"INFO\n")
                ser.flush()
            except Exception as exc:
                raise _StageFailure("identity", "info_command_failed") from exc
            deadline = self.monotonic() + 1.5
            while self.monotonic() < deadline:
                try:
                    line = ser.readline()
                except Exception as exc:
                    raise _StageFailure("identity", "info_read_failed") from exc
                if not line:
                    continue
                try:
                    info = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if isinstance(info, dict) and info.get("type") in {"info", "hello"}:
                    return info
        raise _StageFailure("identity", "info_timeout")

    def flash_bytes(self, alias: str, port: str) -> int:
        self._check_esptool()
        result = self._esptool(["flash_id"], port=port, timeout=60)
        text = f"{getattr(result, 'stdout', '')}\n{getattr(result, 'stderr', '')}"
        match = re.search(r"Detected flash size:\s*(\d+)\s*(KB|MB)", text, re.IGNORECASE)
        if match is None:
            raise _StageFailure("flash_id", "flash_capacity_unreported", alias)
        factor = 1024 if match.group(2).upper() == "KB" else 1024 * 1024
        return int(match.group(1)) * factor

    def read_application_image(self, alias: str, port: str, length: int) -> bytes:
        self._check_esptool()
        if type(length) is not int or not 0 < length <= _FLASH_BYTES:
            raise _StageFailure("readback", "invalid_application_length", alias)
        try:
            with tempfile.TemporaryDirectory(prefix=".e4-board-c-v2-read-", dir=self.scratch_root) as temp_dir:
                destination = Path(temp_dir) / "application.bin"
                self._esptool(["read_flash", "0x000000", hex(length), str(destination)],
                              port=port, timeout=120)
                payload = destination.read_bytes()
        except _StageFailure:
            raise
        except Exception as exc:
            raise _StageFailure("readback", "application_readback_file_invalid", alias) from exc
        if len(payload) != length:
            raise _StageFailure("readback", "application_readback_length_mismatch", alias)
        return payload

    def write_application_image(self, alias: str, port: str,
                                profile: transaction.FirmwareImage) -> None:
        self._check_esptool()
        if alias not in _WRITE_ORDER:
            raise _StageFailure("flash_write", "board_flash_write_prohibited", alias)
        if _sha256(profile.image) != profile.sha256 or not profile.image:
            raise _StageFailure("flash_write", "target_image_hash_invalid", alias)
        try:
            with tempfile.TemporaryDirectory(prefix=".e4-board-c-v2-write-", dir=self.scratch_root) as temp_dir:
                image_path = Path(temp_dir) / "application.bin"
                with image_path.open("xb") as stream:
                    stream.write(profile.image)
                    stream.flush()
                    os.fsync(stream.fileno())
                self._esptool([
                    "write_flash", "--flash_size", "keep", "--flash_mode", "keep",
                    "--verify", "0x000000", str(image_path),
                ], port=port, timeout=180)
        except _StageFailure:
            raise
        except Exception as exc:
            raise _StageFailure("flash_write", "flash_write_failed", alias) from exc

    def estop_tx(self, alias: str, port: str) -> Mapping[str, Any]:
        if alias != "Board B":
            raise _StageFailure("tx_stop", "estop_is_board_b_only", alias)
        self.verify_selected_endpoints()
        try:
            return operate_tx_fixture(port, alias, "estop")
        except Exception as exc:
            raise _StageFailure("tx_stop", "firmware_estop_failed", alias) from exc


def _load_frozen_inputs_from_directory(bundle_dir: str | Path, repo_root: Path = _REPO_ROOT) -> FrozenPlanInputs:
    """Load a saved freeze bundle without normalizing any source/input bytes."""
    directory = Path(bundle_dir).resolve(strict=True)
    if not directory.is_dir():
        raise E4BoardCV2LiveError("freeze bundle path must be a directory")
    plan_path = directory / "executable-plan.json"
    seed_receipt_path = directory / "seed-draw-receipt.json"
    required = {
        "draft": repo_root / "research/receiver-inference-002/e4-board-c-replication-draft-plan.json",
        "method": repo_root / "research/receiver-inference-002/E4-BOARD-C-REPLICATION-DRAFT.md",
        "generator": repo_root / "python/sdr8266/e4_board_c_v2_executable_plan.py",
        "template": repo_root / "research/receiver-inference-002/e4-prospective-templates.json",
    }
    analysis_paths = (
        "research/receiver-inference-002/e4_prospective_holdout.mjs",
        "tests/e4_prospective_holdout_oracle.py",
        "research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs",
        "research/receiver-inference-002/e4_iq_energy_coupling_oracle.py",
        "research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs",
        "research/receiver-inference-002/e4_iq_energy_fixed_lag_oracle.py",
    )
    try:
        return FrozenPlanInputs(
            plan_bytes=plan_path.read_bytes(),
            seed_receipt_bytes=seed_receipt_path.read_bytes(),
            draft_bytes=required["draft"].read_bytes(),
            method_bytes=required["method"].read_bytes(),
            generator_bytes=required["generator"].read_bytes(),
            template_bytes=required["template"].read_bytes(),
            analysis_source_bytes={path: (repo_root / Path(path)).read_bytes() for path in analysis_paths},
        )
    except OSError as exc:
        raise E4BoardCV2LiveError("freeze bundle or a registered plan-analysis input is unavailable") from exc


def _port_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--board-a-port", required=True, help="current left Board A COM locator")
    parser.add_argument("--board-b-port", required=True, help="current middle Board B COM locator")
    parser.add_argument("--board-c-port", required=True, help="current right Board C COM locator")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fail-closed Board C v2 ESP8266 prepare/restore adapter")
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare", help="install the pinned B-source/C-receiver profiles")
    prepare.add_argument("--bundle-dir", required=True, type=Path,
                         help="directory containing executable-plan.json and seed-draw-receipt.json")
    _port_args(prepare)
    prepare.add_argument("--transaction-dir", required=True,
                         help="new relative child beneath evidence/physical/receiver-inference-002")
    prepare.add_argument("--execute-physical-prepare", action="store_true",
                         help="explicitly authorize the reversible Board B/C image writes for this run")
    restore = sub.add_parser("restore", help="restore original images after an anchored READY preparation")
    restore.add_argument("--bundle-dir", required=True, type=Path)
    restore.add_argument("--prepared-dir", required=True,
                         help="relative preparation directory containing a READY terminal receipt")
    _port_args(restore)
    restore.add_argument("--transaction-dir", required=True)
    restore.add_argument("--execute-physical-restore", action="store_true",
                         help="explicitly authorize exact-image Board B/C restoration")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ports = {"Board A": args.board_a_port, "Board B": args.board_b_port, "Board C": args.board_c_port}
    try:
        inputs = _load_frozen_inputs_from_directory(args.bundle_dir)
        if args.command == "prepare":
            result = prepare_physical_session(
                inputs=inputs, ports_by_board=ports, transaction_dir=args.transaction_dir,
                operator_confirmed_physical_prepare=args.execute_physical_prepare,
                device_ops=Esp8266LiveOps(ports, _EVIDENCE_ROOT),
            )
        else:
            result = restore_physical_session(
                inputs=inputs, ports_by_board=ports, prepared_dir=args.prepared_dir,
                transaction_dir=args.transaction_dir,
                operator_confirmed_physical_restore=args.execute_physical_restore,
                device_ops=Esp8266LiveOps(ports, _EVIDENCE_ROOT),
            )
    except Exception as exc:
        result = {"schema": _TERMINAL_SCHEMA, "result": "BLOCKED", "failure_type": type(exc).__name__,
                  "physical_io_started": None}
        print(json.dumps(result, indent=2, sort_keys=True))
        return 2
    serializable = dict(result)
    for field in ("journal", "terminal_receipt"):
        if field in serializable:
            serializable[field] = str(serializable[field])
    print(json.dumps(serializable, indent=2, sort_keys=True))
    return 0 if result.get("result") in {"READY", "RESTORED", "ROLLED_BACK"} else 2


if __name__ == "__main__":  # pragma: no cover - exercised through CLI smoke tests
    raise SystemExit(main())
