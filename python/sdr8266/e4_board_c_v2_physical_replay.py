"""Offline replay of Board C v2 physical prepare/restore receipts.

This module is deliberately path/byte-only.  It does not import any device,
serial, esptool, or RF control code.  It checks the live adapter's terminal
receipts against the frozen plan, supplied port map, and fsynced hash-chain
journals.  A PASS means those supplied records are internally consistent; it
does not independently prove that a claimed physical operation occurred.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from . import e4_board_c_v2_finalizer as finalizer
from . import e4_board_c_v2_freeze as freezer
from . import e4_board_c_v2_executable_plan as schedule_generator
from .e4_board_c_v2_journal import JournalReplay, verify_journal


REPLAY_SCHEMA = "sdr8266-e4-board-c-v2-physical-transaction-replay-v1"
PREPARE_ADMISSION_SCHEMA = "sdr8266-e4-board-c-v2-physical-prepare-admission-v1"
TERMINAL_SCHEMA = "sdr8266-e4-board-c-v2-transaction-terminal-v1"
SEED_RECEIPT_SCHEMA = "sdr8266-e4-board-c-v2-seed-draw-receipt-v1"
BOARD_ORDER = ("Board A", "Board B", "Board C")
WRITE_ORDER = ("Board B", "Board C")
_SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
_PORT_RE = re.compile(r"COM[1-9][0-9]*\Z", re.IGNORECASE)


class E4BoardCV2PhysicalReplayError(ValueError):
    """A fail-closed physical receipt replay error with a stable failure code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _reject(code: str, message: str) -> None:
    raise E4BoardCV2PhysicalReplayError(code, message)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _strict_json(raw: bytes, label: str) -> dict[str, Any]:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                _reject("invalid_json", f"{label} contains a duplicate JSON key")
            result[key] = value
        return result

    if type(raw) is not bytes or not raw:
        _reject("invalid_json", f"{label} must be nonempty bytes")
    try:
        value = json.loads(
            raw.decode("utf-8"), object_pairs_hook=pairs,
            parse_constant=lambda token: _reject("invalid_json", f"{label} contains {token}"),
        )
    except E4BoardCV2PhysicalReplayError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise E4BoardCV2PhysicalReplayError("invalid_json", f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        _reject("invalid_json", f"{label} root must be an object")
    return value


def _safe_ports(value: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(value, Mapping) or set(value) != set(BOARD_ORDER):
        _reject("invalid_port_map", "port map must identify Board A, Board B, and Board C exactly once")
    ports: dict[str, str] = {}
    for alias in BOARD_ORDER:
        port = value[alias]
        if not isinstance(port, str) or _PORT_RE.fullmatch(port.strip()) is None:
            _reject("invalid_port_map", f"{alias} must use an explicit COM locator")
        ports[alias] = port.strip().upper()
    if len(set(ports.values())) != len(BOARD_ORDER):
        _reject("duplicate_port", "Board A, Board B, and Board C must use distinct COM locators")
    return ports


def _read_evidence_file(root: Path, relative: str, label: str) -> bytes:
    if (not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative):
        _reject("unsafe_evidence_path", f"{label} path must be normalized relative POSIX")
    rel = PurePosixPath(relative)
    if rel.is_absolute() or rel.as_posix() != relative or any(part in {"", ".", ".."} for part in rel.parts):
        _reject("unsafe_evidence_path", f"{label} path escapes or is not normalized")
    candidate = root
    try:
        for index, part in enumerate(rel.parts):
            candidate = candidate / part
            if candidate.is_symlink():
                _reject("unsafe_evidence_path", f"{label} path contains a symlink")
            if index < len(rel.parts) - 1 and not candidate.is_dir():
                _reject("missing_evidence", f"{label} parent directory is unavailable")
        if not candidate.is_file():
            _reject("missing_evidence", f"{label} is not a regular file")
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
        return resolved.read_bytes()
    except E4BoardCV2PhysicalReplayError:
        raise
    except (OSError, ValueError) as exc:
        raise E4BoardCV2PhysicalReplayError("missing_evidence", f"{label} is unavailable beneath the evidence root") from exc


def _load_terminal(raw: bytes, phase: str, *, plan: Mapping[str, Any], plan_hash: str,
                   schedule_hash: str, seed_receipt_hash: str, seed: int,
                   ports: Mapping[str, str]) -> dict[str, Any]:
    label = f"{phase} terminal receipt"
    receipt = _strict_json(raw, label)
    required = {
        "schema", "phase", "result", "claim_class", "physical_execution_permitted_by_plan",
        "plan_sha256", "schedule_sha256", "seed_receipt_sha256", "accepted_seed", "ports_by_board",
        "profiles_by_board", "board_results", "journal_relative_dir", "journal_event_count",
        "journal_last_event_sha256", "tx_arm_commands_sent", "tx_start_commands_sent",
        "radio_measurement", "rf_output_calibration",
    }
    if set(receipt) != required:
        _reject("terminal_schema_mismatch", f"{label} field set differs from the reviewed terminal schema")
    expected_result = "READY" if phase == "prepare" else "RESTORED"
    if (receipt.get("schema") != TERMINAL_SCHEMA or receipt.get("phase") != phase
            or receipt.get("claim_class") != "PHYSICAL_FLASH_PREPARE_RESTORE_RECEIPT"
            or receipt.get("physical_execution_permitted_by_plan") is not True):
        _reject("terminal_schema_mismatch", f"{label} does not identify a physical {phase} terminal")
    if receipt.get("result") != expected_result:
        code = (
            "prepare_rolled_back" if phase == "prepare" and receipt.get("result") in {"ROLLED_BACK", "RESTORE_REQUIRED"}
            else "prepare_not_ready" if phase == "prepare" else "restore_not_complete"
        )
        _reject(code, f"{label} result must be {expected_result}")
    if (receipt.get("plan_sha256") != plan_hash
            or receipt.get("schedule_sha256") != schedule_hash
            or receipt.get("seed_receipt_sha256") != seed_receipt_hash
            or type(receipt.get("accepted_seed")) is not int
            or receipt.get("accepted_seed") != seed):
        _reject("plan_binding_mismatch", f"{label} does not bind the exact plan, schedule, seed receipt, and seed")
    if receipt.get("ports_by_board") != dict(ports):
        _reject("port_binding_mismatch", f"{label} port map differs from the supplied A/B/C port map")
    expected_profiles = {
        alias: {
            "role": plan["role_profiles"][alias]["role"],
            "original_sha256": plan["role_profiles"][alias]["original"]["app_image_sha256"],
            "session_sha256": plan["role_profiles"][alias]["session"]["app_image_sha256"],
        }
        for alias in BOARD_ORDER
    }
    if receipt.get("profiles_by_board") != expected_profiles:
        _reject("profile_binding_mismatch", f"{label} profile/image map differs from the frozen plan")
    if receipt.get("board_results") != {alias: "PASS" for alias in BOARD_ORDER}:
        _reject("final_readback_failed", f"{label} does not report PASS for every board")
    if (type(receipt.get("journal_event_count")) is not int
            or receipt["journal_event_count"] <= 0
            or not isinstance(receipt.get("journal_last_event_sha256"), str)
            or _SHA_RE.fullmatch(receipt["journal_last_event_sha256"]) is None):
        _reject("invalid_journal_anchor", f"{label} journal count/hash anchor is invalid")
    if (type(receipt.get("tx_arm_commands_sent")) is not int or receipt["tx_arm_commands_sent"] != 0
            or type(receipt.get("tx_start_commands_sent")) is not int or receipt["tx_start_commands_sent"] != 0):
        _reject("unexpected_tx", f"{label} must prove no TX arm or start command was issued by the adapter")
    if receipt.get("radio_measurement") != "NOT_RUN" or receipt.get("rf_output_calibration") != "NOT_RUN":
        _reject("unsupported_rf_claim", f"{label} makes an unsupported RF measurement or calibration claim")
    journal_dir = receipt.get("journal_relative_dir")
    if not isinstance(journal_dir, str) or not journal_dir:
        _reject("invalid_journal_anchor", f"{label} journal path is missing")
    expected_terminal_name = "prepare-terminal.json" if phase == "prepare" else "restore-terminal.json"
    rel = PurePosixPath(journal_dir)
    if ("\\" in journal_dir or ":" in journal_dir or rel.is_absolute()
            or rel.as_posix() != journal_dir or any(part in {"", ".", ".."} for part in rel.parts)):
        _reject("unsafe_evidence_path", f"{label} journal directory is not a safe relative POSIX path")
    return receipt


def _expected_bindings(plan: Mapping[str, Any], plan_hash: str, schedule_hash: str,
                       seed_receipt_hash: str) -> dict[str, str]:
    frozen = plan.get("frozen_inputs")
    if not isinstance(frozen, dict):
        _reject("plan_invalid", "frozen plan has no frozen_inputs object")
    values = {
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
        "method_sha256": frozen.get("method_sha256"),
        "candidate_plan_sha256": plan_hash,
        "seed_receipt_sha256": seed_receipt_hash,
        "analysis_sha256": frozen.get("analysis_source_manifest_sha256"),
        "generator_sha256": frozen.get("generator_sha256"),
        "template_sha256": frozen.get("template_sha256"),
    }
    if any(not isinstance(digest, str) or _SHA_RE.fullmatch(digest) is None
           for digest in values.values()):
        _reject("plan_invalid", "frozen plan does not contain all journal-bound SHA-256 inputs")
    return values  # type: ignore[return-value]


def _validate_plan_and_seed(plan_bytes: bytes, seed_receipt_bytes: bytes) -> tuple[
        dict[str, Any], str, str, int, str]:
    """Validate the frozen plan and complete production-shaped seed receipt.

    This verifies the receipt's internal provenance and inventory links.  The
    document is not a signed source attestation, so it cannot prove that the
    claimed bytes actually came from the host CSPRNG.
    """
    if type(plan_bytes) is not bytes or type(seed_receipt_bytes) is not bytes:
        _reject("invalid_inputs", "plan and seed receipt must be immutable bytes")
    plan, plan_hash, schedule_hash = finalizer._validate_executable_plan(plan_bytes)
    seed_receipt = _strict_json(seed_receipt_bytes, "seed draw receipt")
    seed = plan.get("seed")
    seed_receipt_hash = _sha256(seed_receipt_bytes)

    try:
        expected_schedule, expected_order_rows = schedule_generator._make_schedule(seed, plan)
    except Exception as exc:
        raise E4BoardCV2PhysicalReplayError(
            "seed_receipt_mismatch", "frozen schedule could not be regenerated from the accepted seed",
        ) from exc
    if (plan.get("schedule") != expected_schedule
            or plan.get("design", {}).get("profile_order_by_block") != expected_order_rows):
        _reject("seed_receipt_mismatch", "frozen schedule or profile orders are not generated by the accepted seed")

    def mismatch(condition: bool, message: str) -> None:
        if not condition:
            _reject("seed_receipt_mismatch", message)

    expected_receipt_fields = {
        "schema", "claim_class", "status", "draw_origin", "draw_api", "test_fixture_only",
        "physical_operations", "hardware_accessed", "radio_emission", "toolchain_qualified",
        "session_ready", "seed_encoding", "seed_domain", "raw_seed_draws_hex", "raw_draw_count",
        "rejected_zero_draw_indexes", "accepted_draw_index", "accepted_seed", "seed", "draw_tool",
        "timestamp_utc", "host_runtime", "qualification_receipt", "qualification_receipt_sha256",
        "required_source_identities", "required_source_identities_sha256", "input_source_identities",
        "analysis_source_identities", "analysis_source_manifest_sha256", "frozen_inputs", "schedule",
        "candidate_plan", "candidate_plan_sha256", "plan_relative_path", "seed_receipt_relative_path",
    }
    mismatch(set(seed_receipt) == expected_receipt_fields,
             "seed receipt field set differs from the complete production freeze schema")
    try:
        serialized_receipt = (json.dumps(seed_receipt, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise E4BoardCV2PhysicalReplayError("seed_receipt_mismatch", "seed receipt is not finite canonical JSON") from exc
    mismatch(serialized_receipt == seed_receipt_bytes,
             "seed receipt bytes are not the canonical freeze serialization")
    mismatch(
        seed_receipt.get("schema") == SEED_RECEIPT_SCHEMA
        and seed_receipt.get("claim_class") == "PRE_CAPTURE_BOARD_C_V2_SEED_DRAW"
        and seed_receipt.get("status") == "HOST_CSPRNG_SEED_RECORDED"
        and seed_receipt.get("draw_origin") == "HOST_OS_CSPRNG"
        and seed_receipt.get("draw_api") == "os.urandom(4)"
        and seed_receipt.get("test_fixture_only") is False
        and seed_receipt.get("physical_operations") == "NOT_RUN"
        and seed_receipt.get("hardware_accessed") is False
        and seed_receipt.get("radio_emission") is False
        and seed_receipt.get("toolchain_qualified") is True
        and seed_receipt.get("session_ready") is True,
        "seed receipt is not a production host-CSPRNG freeze receipt",
    )
    mismatch(
        seed_receipt.get("seed_encoding") == freezer.SEED_ENCODING
        and seed_receipt.get("seed_domain") == freezer.SEED_DOMAIN,
        "seed encoding or domain differs from the registered freeze contract",
    )
    mismatch(
        seed_receipt.get("candidate_plan_sha256") == plan_hash
        and type(seed_receipt.get("seed")) is int and seed_receipt.get("seed") == seed
        and type(seed_receipt.get("accepted_seed")) is int and seed_receipt.get("accepted_seed") == seed,
        "seed receipt does not bind the exact frozen plan and accepted seed",
    )

    draw_tool = seed_receipt.get("draw_tool")
    timestamp = seed_receipt.get("timestamp_utc")
    runtime = seed_receipt.get("host_runtime")
    if (not isinstance(draw_tool, str) or not draw_tool.strip()
            or not isinstance(timestamp, str) or not timestamp.endswith("Z")):
        _reject("seed_receipt_mismatch", "seed receipt draw context is incomplete or not explicit UTC")
    try:
        parsed_timestamp = datetime.fromisoformat(timestamp[:-1] + "+00:00")
    except ValueError as exc:
        raise E4BoardCV2PhysicalReplayError(
            "seed_receipt_mismatch", "seed receipt timestamp_utc is not valid ISO-8601 UTC",
        ) from exc
    mismatch(parsed_timestamp.utcoffset() == timedelta(0), "seed receipt timestamp_utc must be UTC")
    if (not isinstance(runtime, Mapping) or not runtime
            or any(not isinstance(key, str) or not key.strip() for key in runtime)
            or any(not isinstance(value, str) or not value.strip() for value in runtime.values())):
        _reject("seed_receipt_mismatch", "seed receipt host_runtime must contain nonempty string fields")

    provenance = plan.get("execution_seed_provenance")
    draws = seed_receipt.get("raw_seed_draws_hex")
    draw_index = seed_receipt.get("accepted_draw_index")
    rejected_indexes = seed_receipt.get("rejected_zero_draw_indexes")
    valid_draws = (
        isinstance(draws, list) and len(draws) > 0
        and all(isinstance(draw, str) and re.fullmatch(r"[0-9a-f]{8}", draw) for draw in draws)
        and type(draw_index) is int and draw_index == len(draws) - 1
        and isinstance(rejected_indexes, list)
        and all(type(index) is int for index in rejected_indexes)
        and rejected_indexes == list(range(draw_index))
        and all(draw == "00000000" for draw in draws[:-1])
        and int(draws[-1], 16) == seed
        and type(seed_receipt.get("raw_draw_count")) is int
        and seed_receipt.get("raw_draw_count") == len(draws)
    )
    mismatch(valid_draws, "seed receipt raw draws do not contain the first nonzero big-endian uint32")
    mismatch(
        isinstance(provenance, dict)
        and set(provenance) == {
            "status", "seed_encoding", "seed_domain", "accepted_seed", "raw_seed_draws_hex",
            "rejected_zero_draw_indexes", "accepted_draw_index", "draw_tool", "timestamp_utc",
            "host_runtime", "draw_api", "test_fixture_only", "qualification_receipt_sha256",
            "required_source_identities_sha256", "analysis_source_manifest_sha256", "schedule_sha256",
        },
        "plan execution_seed_provenance differs from the complete freeze schema",
    )
    provenance_expected = {
        "status": "HOST_CSPRNG_SEED_RECORDED", "seed_encoding": freezer.SEED_ENCODING,
        "seed_domain": freezer.SEED_DOMAIN, "accepted_seed": seed,
        "raw_seed_draws_hex": draws, "rejected_zero_draw_indexes": rejected_indexes,
        "accepted_draw_index": draw_index, "draw_tool": draw_tool,
        "timestamp_utc": timestamp, "host_runtime": dict(runtime),
        "draw_api": "os.urandom(4)", "test_fixture_only": False,
    }
    for key, expected in provenance_expected.items():
        mismatch(type(provenance.get(key)) is type(expected) and provenance.get(key) == expected,
                 f"plan execution_seed_provenance.{key} differs from the seed receipt")

    qualification = seed_receipt.get("qualification_receipt")
    if not isinstance(qualification, Mapping):
        _reject("seed_receipt_mismatch", "seed receipt lacks its reviewed qualification receipt")
    if (qualification.get("schema") != freezer.TOOLCHAIN_REVIEW_SCHEMA
            or qualification.get("status") != "PASS"
            or qualification.get("toolchain_qualified") is not True
            or qualification.get("session_ready") is not True
            or not isinstance(qualification.get("review_id"), str)
            or not qualification.get("review_id", "").strip()
            or not isinstance(qualification.get("reviewer"), str)
            or not qualification.get("reviewer", "").strip()):
        _reject("seed_receipt_mismatch", "qualification receipt is not a reviewed toolchain/session PASS")
    review_timestamp = qualification.get("reviewed_at_utc")
    if not isinstance(review_timestamp, str) or not review_timestamp.endswith("Z"):
        _reject("seed_receipt_mismatch", "qualification receipt reviewed_at_utc must be explicit UTC")
    try:
        review_time = datetime.fromisoformat(review_timestamp[:-1] + "+00:00")
    except ValueError as exc:
        raise E4BoardCV2PhysicalReplayError(
            "seed_receipt_mismatch", "qualification receipt reviewed_at_utc is not valid ISO-8601 UTC",
        ) from exc
    mismatch(review_time.utcoffset() == timedelta(0), "qualification receipt reviewed_at_utc must be UTC")

    def identity_rows(value: Any, label: str, expected_paths: tuple[str, ...]) -> list[dict[str, str]]:
        if not isinstance(value, list) or len(value) != len(expected_paths):
            _reject("seed_receipt_mismatch", f"{label} must contain the exact registered source inventory")
        rows: list[dict[str, str]] = []
        seen: set[str] = set()
        for index, item in enumerate(value):
            if not isinstance(item, Mapping) or set(item) != {"path", "sha256"}:
                _reject("seed_receipt_mismatch", f"{label} row {index} must contain path and sha256 only")
            path, digest = item.get("path"), item.get("sha256")
            if not isinstance(path, str) or path not in expected_paths or path in seen:
                _reject("seed_receipt_mismatch", f"{label} has an unknown or duplicate source path")
            if not isinstance(digest, str) or _SHA_RE.fullmatch(digest) is None:
                _reject("seed_receipt_mismatch", f"{label} has an invalid SHA-256")
            seen.add(path)
            rows.append({"path": path, "sha256": digest})
        if seen != set(expected_paths):
            _reject("seed_receipt_mismatch", f"{label} paths differ from the registered inventory")
        return sorted(rows, key=lambda row: row["path"])

    required_paths = tuple(freezer.REQUIRED_REVIEW_SOURCE_PATHS)
    required_rows = identity_rows(
        qualification.get("required_source_identities"),
        "qualification source identities", required_paths,
    )
    receipt_required_rows = identity_rows(
        seed_receipt.get("required_source_identities"),
        "seed receipt source identities", required_paths,
    )
    mismatch(required_rows == receipt_required_rows,
             "seed receipt source identities differ from the PASS qualification receipt")
    required_source_digest = freezer._compact_json_sha256(required_rows)
    mismatch(seed_receipt.get("required_source_identities_sha256") == required_source_digest,
             "required source identity manifest digest is invalid")
    mismatch(provenance.get("required_source_identities_sha256") == required_source_digest,
             "plan seed provenance does not bind the required source identity manifest")

    required_by_path = {row["path"]: row["sha256"] for row in required_rows}
    input_rows = identity_rows(
        seed_receipt.get("input_source_identities"),
        "supplied byte-source identities", tuple(freezer.BYTE_VALIDATED_SOURCE_PATHS),
    )
    if any(required_by_path[row["path"]] != row["sha256"] for row in input_rows):
        _reject("seed_receipt_mismatch", "supplied byte-source identities differ from the reviewed source inventory")
    analysis_rows = identity_rows(
        seed_receipt.get("analysis_source_identities"),
        "analysis source identities", tuple(freezer.ANALYSIS_SOURCE_PATHS),
    )
    mismatch(
        all(required_by_path[row["path"]] == row["sha256"] for row in analysis_rows),
        "analysis source identities differ from the registered required source inventory",
    )
    analysis_digest = freezer._compact_json_sha256(analysis_rows)
    mismatch(seed_receipt.get("analysis_source_manifest_sha256") == analysis_digest,
             "analysis source manifest digest is invalid")
    mismatch(provenance.get("analysis_source_manifest_sha256") == analysis_digest,
             "plan seed provenance does not bind the analysis source manifest")

    try:
        review_bytes = freezer._stable_json_bytes(dict(qualification))
    except Exception as exc:
        raise E4BoardCV2PhysicalReplayError(
            "seed_receipt_mismatch", "qualification receipt is not finite canonical JSON",
        ) from exc
    qualification_digest = _sha256(review_bytes)
    mismatch(seed_receipt.get("qualification_receipt_sha256") == qualification_digest,
             "qualification receipt digest is invalid")
    mismatch(provenance.get("qualification_receipt_sha256") == qualification_digest,
             "plan seed provenance does not bind the qualification receipt")

    frozen_expected = {
        "draft_sha256": None,
        "method_sha256": None,
        "generator_sha256": None,
        "template_sha256": None,
        "analysis_source_manifest_sha256": analysis_digest,
        "required_source_identities_sha256": required_source_digest,
        "qualification_receipt_sha256": qualification_digest,
        "schedule_sha256": schedule_hash,
    }
    plan_frozen = plan.get("frozen_inputs")
    receipt_frozen = seed_receipt.get("frozen_inputs")
    if not isinstance(plan_frozen, Mapping) or not isinstance(receipt_frozen, Mapping):
        _reject("seed_receipt_mismatch", "plan and seed receipt must carry frozen input provenance")
    mismatch(set(plan_frozen) == set(frozen_expected) and set(receipt_frozen) == set(frozen_expected),
             "frozen input provenance field set differs from the freeze schema")
    for field in ("draft_sha256", "method_sha256", "generator_sha256", "template_sha256"):
        value = plan_frozen.get(field)
        if not isinstance(value, str) or _SHA_RE.fullmatch(value) is None:
            _reject("seed_receipt_mismatch", f"frozen_inputs.{field} is not a SHA-256")
        frozen_expected[field] = value
    frozen_source_paths = {
        "draft_sha256": freezer.DRAFT_PATH,
        "method_sha256": freezer.METHOD_PATH,
        "generator_sha256": freezer.GENERATOR_PATH,
        "template_sha256": freezer.TEMPLATE_PATH,
    }
    for field, path in frozen_source_paths.items():
        mismatch(
            frozen_expected[field] == required_by_path[path],
            f"frozen_inputs.{field} does not match required source identity {path}",
        )
    mismatch(dict(receipt_frozen) == frozen_expected and dict(plan_frozen) == frozen_expected,
             "plan and seed receipt frozen input provenance differs")
    mismatch(
        seed_receipt.get("schedule") == {"rows": plan.get("schedule"), "sha256": schedule_hash}
        and provenance.get("schedule_sha256") == schedule_hash,
        "seed receipt does not bind the exact generated schedule",
    )
    mismatch(
        seed_receipt.get("candidate_plan") == {
            "path": freezer.DEFAULT_PLAN_OUTPUT_PATH,
            "schema": freezer.FROZEN_PLAN_SCHEMA,
            "sha256": plan_hash,
            "byte_length": len(plan_bytes),
        }
        and seed_receipt.get("plan_relative_path") == freezer.DEFAULT_PLAN_OUTPUT_PATH
        and seed_receipt.get("seed_receipt_relative_path") == freezer.DEFAULT_SEED_RECEIPT_OUTPUT_PATH,
        "seed receipt full candidate-plan descriptor differs from the frozen plan bytes",
    )
    return plan, plan_hash, schedule_hash, seed, seed_receipt_hash
    return plan, plan_hash, schedule_hash, seed, seed_receipt_hash


def _journal(root: Path, terminal: Mapping[str, Any], expected_bindings: Mapping[str, str],
             phase: str) -> tuple[JournalReplay, bytes]:
    relative = terminal["journal_relative_dir"]
    try:
        replay = verify_journal(
            root,
            relative,
            expected_bindings=expected_bindings,
            expected_event_count=terminal["journal_event_count"],
            expected_last_event_sha256=terminal["journal_last_event_sha256"],
        )
        raw = _read_evidence_file(root, f"{relative}/events.jsonl", f"{phase} journal")
    except Exception as exc:
        if isinstance(exc, E4BoardCV2PhysicalReplayError):
            raise
        raise E4BoardCV2PhysicalReplayError("journal_anchor_mismatch", f"{phase} journal failed anchored replay") from exc
    if len(replay.events) != terminal["journal_event_count"] or replay.last_event_sha256 != terminal["journal_last_event_sha256"]:
        _reject("journal_anchor_mismatch", f"{phase} journal differs from the terminal count/hash anchor")
    return replay, raw


def _event_records(replay: JournalReplay) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for row in replay.events:
        event = row.get("event")
        if not isinstance(event, Mapping):
            _reject("journal_semantics_invalid", "journal event is not an object")
        normalized = dict(event)
        if "tx_start_commands_sent" in normalized and normalized["tx_start_commands_sent"] != 0:
            _reject("unexpected_tx", "journal records a nonzero TX start command count")
        events.append(normalized)
    return events


def _check_common_board_event(event: Mapping[str, Any], alias: str, profile_name: str,
                              image_sha: str, ports: Mapping[str, str], *,
                              require_radio_off: bool = True) -> None:
    if (event.get("board") != alias or event.get("profile") != profile_name
            or event.get("image_sha256") != image_sha
            or event.get("port_locator") != ports[alias]):
        _reject("journal_profile_mismatch", f"journal classification for {alias} differs from the plan/profile/port")
    if require_radio_off and (event.get("radio_state") != "off" or event.get("radio_off_verified") is not True):
        _reject("radio_off_not_verified", f"journal does not verify {alias} radio off")


def _board_write_events(events: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    writes = [(index, event) for index, event in enumerate(events)
              if event.get("event") == "write_attempt"]
    if any(event.get("board") == "Board A" for _index, event in writes):
        _reject("board_a_write_prohibited", "journal records a flash write attempt on read-only Board A")
    return writes


def _verify_prepare_journal(events: list[dict[str, Any]], plan: Mapping[str, Any],
                            ports: Mapping[str, str], terminal: Mapping[str, Any]) -> None:
    writes = _board_write_events(events)
    preflight_positions = [index for index, event in enumerate(events)
                           if event.get("phase") == "preflight" and event.get("event") == "verified"]
    if writes and preflight_positions and min(index for index, _event in writes) < max(preflight_positions):
        _reject("prepare_write_intent_order_invalid", "write intent precedes completion of original A/B/C preflight")
    expected_sequence = [
        ("prepare", "started"),
        *( ("preflight", "verified") for _alias in BOARD_ORDER ),
        ("prepare", "prewrite_off_verified"),
        ("prepare", "write_attempt"), ("prepare", "verified"),
        ("prepare", "write_attempt"), ("prepare", "verified"),
        *( ("final_prepare", "verified") for _alias in BOARD_ORDER ),
        ("prepare", "complete"),
    ]
    sequence_without_estop = [
        (event.get("phase"), event.get("event")) for event in events
        if event.get("event") not in {"estop_attempt", "estop_verified"}
    ]
    if sequence_without_estop != expected_sequence:
        _reject("prepare_journal_sequence_invalid", "prepare journal contains missing, extra, or reordered events")
    if not events or events[0].get("phase") != "prepare" or events[0].get("event") != "started":
        _reject("prepare_journal_sequence_invalid", "prepare journal must begin with prepare/started")
    if events[0].get("result") != "IN_PROGRESS":
        _reject("prepare_journal_sequence_invalid", "prepare journal start event is malformed")
    if any(event.get("event") in {"failed", "incomplete"} or event.get("phase") == "rollback"
           for event in events):
        _reject("prepare_rollback_or_failure", "a rolled-back or failed preparation cannot prove READY")
    prewrite = [(index, event) for index, event in enumerate(events)
                if event.get("phase") == "prepare" and event.get("event") == "prewrite_off_verified"]
    if len(prewrite) != 1:
        _reject("prepare_prewrite_off_missing", "Board B write requires one fresh pre-write source-off record")
    prewrite_index, prewrite_event = prewrite[0]
    original_b_sha = plan["role_profiles"]["Board B"]["original"]["app_image_sha256"]
    _check_common_board_event(
        prewrite_event, "Board B", "original", original_b_sha, ports,
    )
    if prewrite_event.get("tx_start_commands_sent") != 0:
        _reject("prepare_prewrite_off_invalid", "pre-write source-off record must prove no TX start command")

    preflight = [(index, event) for index, event in enumerate(events)
                 if event.get("phase") == "preflight" and event.get("event") == "verified"]
    if [event.get("board") for _index, event in preflight] != list(BOARD_ORDER):
        _reject("prepare_original_preflight_incomplete", "prepare must verify original A/B/C before any writes")
    for alias, (_index, event) in zip(BOARD_ORDER, preflight):
        expected = plan["role_profiles"][alias]["original"]["app_image_sha256"]
        _check_common_board_event(event, alias, "original", expected, ports)
    if [event.get("board") for _index, event in writes] != list(WRITE_ORDER):
        _reject("prepare_write_set_invalid", "prepare writes must be exactly Board B then Board C")
    if prewrite_index + 1 != writes[0][0]:
        _reject("prepare_prewrite_off_not_adjacent", "Board B source-off record must directly precede its durable write intent")
    last_preflight_index = preflight[-1][0]
    for (write_index, write), alias in zip(writes, WRITE_ORDER):
        expected_sha = plan["role_profiles"][alias]["session"]["app_image_sha256"]
        if write_index <= last_preflight_index:
            _reject("prepare_write_intent_order_invalid", "write intent precedes completion of original A/B/C preflight")
        _check_common_board_event(write, alias, "session", expected_sha, ports, require_radio_off=False)
        if write.get("flash_write_attempted") is not True:
            _reject("prepare_write_intent_missing", f"{alias} write event is not a durable write intent")
        verified = [(index, event) for index, event in enumerate(events)
                    if event.get("phase") == "prepare" and event.get("event") == "verified"
                    and event.get("board") == alias]
        if len(verified) != 1 or verified[0][0] <= write_index:
            _reject("prepare_readback_missing", f"{alias} session image lacks a post-write radio-off readback")
        _check_common_board_event(verified[0][1], alias, "session", expected_sha, ports)
    estop_pending: list[tuple[str, str, int]] = []
    for index, event in enumerate(events):
        if event.get("event") == "estop_attempt":
            if (event.get("phase") != "prepare" or event.get("board") != "Board B"
                    or event.get("profile") != "original"
                    or event.get("port_locator") != ports["Board B"]
                    or event.get("tx_start_commands_sent") != 0
                    or index >= prewrite_index):
                _reject("prepare_estop_invalid", "pre-write ESTOP must target admitted original Board B before off proof")
            estop_pending.append((event["phase"], event["profile"], index))
        elif event.get("event") == "estop_verified":
            matching = [item for item in estop_pending
                        if item[0] == event.get("phase") and item[1] == event.get("profile")]
            if (not matching or event.get("phase") != "prepare"
                    or event.get("board") != "Board B"
                    or event.get("profile") != "original"
                    or event.get("port_locator") != ports["Board B"]
                    or event.get("radio_state") != "off"
                    or event.get("radio_off_verified") is not True
                    or event.get("tx_start_commands_sent") != 0
                    or index >= prewrite_index):
                _reject("prepare_estop_unverified", "pre-write ESTOP lacks a matching fresh Board B off readback")
            estop_pending.remove(matching[-1])
    if estop_pending:
        _reject("prepare_estop_unverified", "pre-write Board B ESTOP attempt has no verified off readback")
    final = [(index, event) for index, event in enumerate(events)
             if event.get("phase") == "final_prepare" and event.get("event") == "verified"]
    if [event.get("board") for _index, event in final] != list(BOARD_ORDER):
        _reject("prepare_final_readback_missing", "prepare requires final radio-off/readback records for A/B/C")
    for alias, (_index, event) in zip(BOARD_ORDER, final):
        profile = "original" if alias == "Board A" else "session"
        digest = plan["role_profiles"][alias][profile]["app_image_sha256"]
        _check_common_board_event(event, alias, profile, digest, ports)
    if any(index <= max(write_index for write_index, _event in writes) for index, _event in final):
        _reject("prepare_final_order_invalid", "final verification must follow both session write/readback sequences")
    if events[-1].get("phase") != "prepare" or events[-1].get("event") != "complete" \
            or events[-1].get("result") != "READY" \
            or events[-1].get("final_verification") != {alias: "PASS" for alias in BOARD_ORDER}:
        _reject("prepare_terminal_event_mismatch", "prepare journal does not end in anchored READY/PASS")


def _admit_prepare(
    *,
    plan_bytes: bytes,
    seed_receipt_bytes: bytes,
    ports_by_board: Mapping[str, str],
    evidence_root: str | Path,
    prepare_terminal_path: str,
) -> dict[str, Any]:
    """Return validated prepare artifacts for the public API and full replay."""
    plan, plan_hash, schedule_hash, seed, seed_receipt_hash = _validate_plan_and_seed(
        plan_bytes, seed_receipt_bytes,
    )
    ports = _safe_ports(ports_by_board)
    try:
        root = Path(evidence_root).resolve(strict=True)
    except (OSError, RuntimeError, TypeError) as exc:
        raise E4BoardCV2PhysicalReplayError(
            "invalid_evidence_root", "evidence root must be an existing directory",
        ) from exc
    if not root.is_dir():
        _reject("invalid_evidence_root", "evidence root must be a directory")
    prepare_raw = _read_evidence_file(root, prepare_terminal_path, "prepare terminal receipt")
    prepare = _load_terminal(
        prepare_raw, "prepare", plan=plan, plan_hash=plan_hash,
        schedule_hash=schedule_hash, seed_receipt_hash=seed_receipt_hash,
        seed=seed, ports=ports,
    )
    expected_prepare_path = f"{prepare['journal_relative_dir']}/prepare-terminal.json"
    if prepare_terminal_path != expected_prepare_path:
        _reject("terminal_path_mismatch", "prepare terminal must be stored beside its anchored journal")
    common_bindings = _expected_bindings(plan, plan_hash, schedule_hash, seed_receipt_hash)
    prepare_replay, prepare_journal_bytes = _journal(root, prepare, common_bindings, "prepare")
    prepare_events = _event_records(prepare_replay)
    _verify_prepare_journal(prepare_events, plan, ports, prepare)
    return {
        "plan": plan,
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
        "seed": seed,
        "seed_receipt_sha256": seed_receipt_hash,
        "ports_by_board": ports,
        "evidence_root": root,
        "prepare_terminal": prepare,
        "prepare_terminal_bytes": prepare_raw,
        "prepare_journal_bytes": prepare_journal_bytes,
        "common_bindings": common_bindings,
    }


def admit_e4_board_c_v2_prepare_receipt(
    *,
    plan_bytes: bytes,
    seed_receipt_bytes: bytes,
    ports_by_board: Mapping[str, str],
    evidence_root: str | Path,
    prepare_terminal_path: str,
) -> dict[str, Any]:
    """Admit an anchored READY preparation receipt without a restore receipt.

    This is an offline, byte/path-only check.  PASS means the frozen plan,
    complete production-shaped seed receipt, terminal receipt, selected A/B/C ports, and exact
    hash-chained prepare journal agree.  It does not authenticate physical
    actions and never opens hardware.
    """
    try:
        admitted = _admit_prepare(
            plan_bytes=plan_bytes,
            seed_receipt_bytes=seed_receipt_bytes,
            ports_by_board=ports_by_board,
            evidence_root=evidence_root,
            prepare_terminal_path=prepare_terminal_path,
        )
        receipt = admitted["prepare_terminal_bytes"]
        journal = admitted["prepare_journal_bytes"]
        return {
            "schema": PREPARE_ADMISSION_SCHEMA,
            "result": "PASS",
            "claim_class": "OFFLINE_PHYSICAL_PREPARE_ADMISSION",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "plan_sha256": admitted["plan_sha256"],
            "schedule_sha256": admitted["schedule_sha256"],
            "seed_receipt_sha256": admitted["seed_receipt_sha256"],
            "prepare_terminal_sha256": _sha256(receipt),
            "prepare_journal_sha256": _sha256(journal),
            "ports_by_board": admitted["ports_by_board"],
            "board_results": {alias: "PASS" for alias in BOARD_ORDER},
            "interpretation_limit": (
                "admission validates the complete receipt structure and journal links; it cannot prove OS CSPRNG origin or independently authenticate physical actions"
            ),
        }
    except E4BoardCV2PhysicalReplayError as exc:
        return {
            "schema": PREPARE_ADMISSION_SCHEMA,
            "result": "FAIL",
            "claim_class": "OFFLINE_PHYSICAL_PREPARE_ADMISSION",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "failure": {"code": exc.code, "message": str(exc)},
        }
    except finalizer.E4BoardCV2FinalizerError:
        return {
            "schema": PREPARE_ADMISSION_SCHEMA,
            "result": "FAIL",
            "claim_class": "OFFLINE_PHYSICAL_PREPARE_ADMISSION",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "failure": {"code": "plan_invalid", "message": "frozen plan failed independent plan admission"},
        }
    except Exception:
        return {
            "schema": PREPARE_ADMISSION_SCHEMA,
            "result": "FAIL",
            "claim_class": "OFFLINE_PHYSICAL_PREPARE_ADMISSION",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "failure": {"code": "replay_internal_error", "message": "physical prepare admission failed closed"},
        }


def _verify_restore_journal(events: list[dict[str, Any]], plan: Mapping[str, Any],
                            ports: Mapping[str, str], terminal: Mapping[str, Any],
                            prep_terminal_hash: str, prep_journal_hash: str,
                            prep_event_count: int) -> None:
    if not events or events[0].get("phase") != "restore" or events[0].get("event") != "preparation_linked":
        _reject("restore_preparation_link_missing", "restore journal must begin by linking the READY preparation")
    linked = events[0]
    if (linked.get("preparation_journal_sha256") != prep_journal_hash
            or linked.get("preparation_receipt_sha256") != prep_terminal_hash
            or linked.get("preparation_event_count") != prep_event_count):
        _reject("restore_preparation_link_mismatch", "restore journal preparation link differs from the READY prepare artifacts")

    classifications = [(index, event) for index, event in enumerate(events)
                       if event.get("phase") == "restore_classify" and event.get("event") == "verified"]
    if [event.get("board") for _index, event in classifications] != list(BOARD_ORDER):
        _reject("restore_classification_incomplete", "restore must classify A/B/C exactly once before writes")
    classification_by_board: dict[str, tuple[int, str]] = {}
    for index, event in classifications:
        alias = event.get("board")
        profile = event.get("profile")
        if profile not in {"original", "session"}:
            _reject("unknown_profile_classification", f"{alias} has an unknown or partial image classification")
        if alias == "Board A" and profile != "original":
            _reject("board_a_profile_mismatch", "Board A must remain on its exact original image")
        expected_sha = plan["role_profiles"][alias][profile]["app_image_sha256"]
        _check_common_board_event(event, alias, profile, expected_sha, ports)
        classification_by_board[alias] = (index, profile)

    allowed_events = {
        ("restore", "preparation_linked"),
        ("restore_classify", "verified"),
        ("restore_classify", "preflash_off"),
        ("restore", "started"),
        ("restore_preflight", "verified"),
        ("restore", "prewrite_off_verified"),
        ("restore", "write_attempt"),
        ("restore", "verified"),
        ("final_restore", "verified"),
        ("restore", "complete"),
        ("restore_classify", "estop_attempt"),
        ("restore_classify", "estop_verified"),
        ("restore_preflight", "estop_attempt"),
        ("restore_preflight", "estop_verified"),
        ("restore", "estop_attempt"),
        ("restore", "estop_verified"),
        ("final_restore", "estop_attempt"),
        ("final_restore", "estop_verified"),
    }
    if any((event.get("phase"), event.get("event")) not in allowed_events for event in events):
        _reject("restore_journal_sequence_invalid", "restore journal contains an unsupported event")
    preflash_off = [(index, event) for index, event in enumerate(events)
                    if event.get("phase") == "restore_classify" and event.get("event") == "preflash_off"]
    if len(preflash_off) != 1:
        _reject("restore_source_off_missing", "restore must durably verify Board B off before flash access")
    preflash_index, preflash_event = preflash_off[0]
    if (preflash_event.get("board") != "Board B"
            or preflash_event.get("profile") not in {"original", "session"}
            or preflash_event.get("port_locator") != ports["Board B"]
            or preflash_event.get("radio_state") != "off"
            or preflash_event.get("radio_off_verified") is not True):
        _reject("restore_source_off_invalid", "pre-flash source-off event is not bound to Board B and its selected port")
    board_b_classification_index, board_b_classification = classification_by_board.get(
        "Board B", (-1, "unknown"),
    )
    if (preflash_index >= board_b_classification_index
            or preflash_event.get("profile") != board_b_classification):
        _reject("restore_source_off_order_invalid", "Board B must be verified off before its exact image classification")
    expected_sequence = [
        ("restore", "preparation_linked"),
        *( ("restore_classify", "verified") for _alias in BOARD_ORDER ),
        ("restore", "started"),
        *( ("restore_preflight", "verified") for _alias in BOARD_ORDER ),
    ]
    for alias in WRITE_ORDER:
        if classification_by_board[alias][1] == "session":
            if alias == "Board B":
                expected_sequence.append(("restore", "prewrite_off_verified"))
            expected_sequence.extend((("restore", "write_attempt"), ("restore", "verified")))
    expected_sequence.extend((
        *( ("final_restore", "verified") for _alias in BOARD_ORDER ),
        ("restore", "complete"),
    ))
    sequence_without_estop = [
        (event.get("phase"), event.get("event")) for event in events
        if event.get("event") not in {"estop_attempt", "estop_verified", "preflash_off"}
    ]
    if sequence_without_estop != expected_sequence:
        _reject("restore_journal_sequence_invalid", "restore journal has missing, extra, or reordered state events")

    prewrite = [(index, event) for index, event in enumerate(events)
                if event.get("phase") == "restore" and event.get("event") == "prewrite_off_verified"]
    if classification_by_board["Board B"][1] == "session":
        if len(prewrite) != 1:
            _reject("restore_prewrite_off_missing", "Board B restoration write requires a fresh source-off record")
        prewrite_index, prewrite_event = prewrite[0]
        session_b_sha = plan["role_profiles"]["Board B"]["session"]["app_image_sha256"]
        _check_common_board_event(prewrite_event, "Board B", "session", session_b_sha, ports)
        if prewrite_event.get("tx_start_commands_sent") != 0:
            _reject("restore_prewrite_off_invalid", "pre-write source-off record must prove no TX start command")
    elif prewrite:
        _reject("restore_prewrite_off_unexpected", "no Board B write means no pre-write source-off record is valid")

    if any(event.get("event") == "failed" for event in events):
        _reject("restore_failed_event", "restore journal contains a failed event")
    writes = _board_write_events(events)
    expected_write_aliases = [alias for alias in WRITE_ORDER if classification_by_board[alias][1] == "session"]
    if [event.get("board") for _index, event in writes] != expected_write_aliases:
        _reject("restore_write_set_invalid", "restore must write only session-classified B/C boards, in B/C order")
    board_b_writes = [(index, event) for index, event in writes if event.get("board") == "Board B"]
    if board_b_writes and prewrite[0][0] + 1 != board_b_writes[0][0]:
        _reject("restore_prewrite_off_not_adjacent", "Board B source-off record must directly precede its durable write intent")
    final_classification_index = max(index for index, _event in classifications)
    restore_started = [(index, event) for index, event in enumerate(events)
                       if event.get("phase") == "restore" and event.get("event") == "started"]
    if len(restore_started) != 1 or restore_started[0][0] <= final_classification_index:
        _reject("restore_classification_order_invalid", "all three exact image classifications must precede restoration")
    restore_preflight = [(index, event) for index, event in enumerate(events)
                         if event.get("phase") == "restore_preflight" and event.get("event") == "verified"]
    if [event.get("board") for _index, event in restore_preflight] != list(BOARD_ORDER):
        _reject("restore_preflight_incomplete", "restore requires off/readback verification of classified A/B/C")
    for alias, (_index, event) in zip(BOARD_ORDER, restore_preflight):
        profile = classification_by_board[alias][1]
        digest = plan["role_profiles"][alias][profile]["app_image_sha256"]
        _check_common_board_event(event, alias, profile, digest, ports)
    first_write_index = min((index for index, _event in writes), default=len(events))
    if (any(index >= first_write_index for index, _event in restore_preflight)
            or any(index >= first_write_index for index, _event in classifications)):
        _reject("restore_write_intent_order_invalid", "restore write intent precedes complete classification/off preflight")

    for write_index, write in writes:
        alias = write["board"]
        original_sha = plan["role_profiles"][alias]["original"]["app_image_sha256"]
        _check_common_board_event(write, alias, "original", original_sha, ports, require_radio_off=False)
        if write.get("flash_write_attempted") is not True:
            _reject("restore_write_intent_missing", f"{alias} restoration lacks a durable write intent")
        verified = [(index, event) for index, event in enumerate(events)
                    if event.get("phase") == "restore" and event.get("event") == "verified"
                    and event.get("board") == alias]
        if len(verified) != 1 or verified[0][0] <= write_index:
            _reject("restore_readback_missing", f"{alias} original image lacks post-write radio-off readback")
        _check_common_board_event(verified[0][1], alias, "original", original_sha, ports)
    final = [(index, event) for index, event in enumerate(events)
             if event.get("phase") == "final_restore" and event.get("event") == "verified"]
    if [event.get("board") for _index, event in final] != list(BOARD_ORDER):
        _reject("restore_final_readback_missing", "restore requires final original-image/radio-off readbacks for A/B/C")
    for alias, (_index, event) in zip(BOARD_ORDER, final):
        digest = plan["role_profiles"][alias]["original"]["app_image_sha256"]
        _check_common_board_event(event, alias, "original", digest, ports)
    if any(index <= max((write_index for write_index, _event in writes), default=-1)
           for index, _event in final):
        _reject("restore_final_order_invalid", "final original-image verification must follow all restoration writes")
    if events[-1].get("phase") != "restore" or events[-1].get("event") != "complete" \
            or events[-1].get("result") != "RESTORED" \
            or events[-1].get("final_verification") != {alias: "PASS" for alias in BOARD_ORDER}:
        _reject("restore_terminal_event_mismatch", "restore journal does not end in anchored RESTORED/PASS")

    # A TX ESTOP is an allowed radio-off recovery during restoration, but any
    # attempt must be paired with an explicit radio-off verification. It is
    # never a start path and all TX start counters above must remain zero.
    pending: list[tuple[str, str, str]] = []
    for event in events:
        if event.get("event") == "estop_attempt":
            if event.get("phase") not in {"restore_classify", "restore_preflight", "restore", "final_restore"} \
                    or event.get("board") != "Board B":
                _reject("restore_recovery_invalid", "TX ESTOP is allowed only as Board B radio-off recovery")
            if event.get("profile") not in {"original", "session"} or event.get("port_locator") != ports["Board B"]:
                _reject("restore_recovery_invalid", "TX ESTOP recovery is not bound to Board B's classified profile/port")
            if (event.get("phase") == "restore"
                    and (classification_by_board["Board B"][1] != "session"
                         or event.get("profile") != "session")):
                _reject("restore_recovery_invalid", "pre-write ESTOP must target the classified session Board B")
            if event.get("tx_start_commands_sent") != 0:
                _reject("restore_recovery_invalid", "ESTOP recovery record may not claim any TX start command")
            pending.append((event["phase"], event["profile"], event["port_locator"]))
        elif event.get("event") == "estop_verified":
            marker = (event.get("phase"), event.get("profile"), event.get("port_locator"))
            if marker not in pending or event.get("board") != "Board B" or event.get("radio_state") != "off" \
                    or event.get("radio_off_verified") is not True \
                    or event.get("tx_start_commands_sent") != 0:
                _reject("restore_recovery_invalid", "TX ESTOP recovery lacks a matching Board B radio-off readback")
            pending.remove(marker)
    if pending:
        _reject("restore_recovery_unverified", "TX ESTOP attempt has no verified radio-off completion")


def replay_e4_board_c_v2_physical_receipts(
    *,
    plan_bytes: bytes,
    seed_receipt_bytes: bytes,
    ports_by_board: Mapping[str, str],
    evidence_root: str | Path,
    prepare_terminal_path: str,
    restore_terminal_path: str,
) -> dict[str, Any]:
    """Replay successful prepare and restore evidence without device access.

    Receipt paths are normalized POSIX paths beneath ``evidence_root``.  The
    terminal receipts anchor journals that are independently checked with
    :func:`verify_journal`.  Every failure returns ``result='FAIL'`` and a
    stable ``failure.code``; no exception detail containing local paths or
    external identifiers is returned.
    """
    try:
        admitted = _admit_prepare(
            plan_bytes=plan_bytes,
            seed_receipt_bytes=seed_receipt_bytes,
            ports_by_board=ports_by_board,
            evidence_root=evidence_root,
            prepare_terminal_path=prepare_terminal_path,
        )
        plan = admitted["plan"]
        plan_hash = admitted["plan_sha256"]
        schedule_hash = admitted["schedule_sha256"]
        seed_receipt_hash = admitted["seed_receipt_sha256"]
        ports = admitted["ports_by_board"]
        root = admitted["evidence_root"]
        prepare = admitted["prepare_terminal"]
        prepare_raw = admitted["prepare_terminal_bytes"]
        prepare_journal_bytes = admitted["prepare_journal_bytes"]
        common_bindings = admitted["common_bindings"]
        restore_raw = _read_evidence_file(root, restore_terminal_path, "restore terminal receipt")
        restore = _load_terminal(
            restore_raw, "restore", plan=plan, plan_hash=plan_hash,
            schedule_hash=schedule_hash, seed_receipt_hash=seed_receipt_hash,
            seed=admitted["seed"], ports=ports,
        )
        if prepare["journal_relative_dir"] == restore["journal_relative_dir"]:
            _reject("journal_directory_reused", "prepare and restore must use distinct transaction journals")
        for terminal, path, filename in (
            (prepare, prepare_terminal_path, "prepare-terminal.json"),
            (restore, restore_terminal_path, "restore-terminal.json"),
        ):
            expected_path = f"{terminal['journal_relative_dir']}/{filename}"
            if path != expected_path:
                _reject("terminal_path_mismatch", "terminal receipt must be stored beside its anchored journal")

        restore_bindings = {
            **common_bindings,
            "preparation_journal_sha256": _sha256(prepare_journal_bytes),
            "preparation_receipt_sha256": _sha256(prepare_raw),
        }
        restore_replay, _restore_journal_bytes = _journal(root, restore, restore_bindings, "restore")
        restore_events = _event_records(restore_replay)
        _verify_restore_journal(
            restore_events, plan, ports, restore,
            _sha256(prepare_raw), _sha256(prepare_journal_bytes), prepare["journal_event_count"],
        )
        return {
            "schema": REPLAY_SCHEMA,
            "result": "PASS",
            "claim_class": "OFFLINE_PHYSICAL_RECEIPT_REPLAY",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "plan_sha256": plan_hash,
            "schedule_sha256": schedule_hash,
            "seed_receipt_sha256": seed_receipt_hash,
            "prepare_terminal_sha256": _sha256(prepare_raw),
            "prepare_journal_sha256": _sha256(prepare_journal_bytes),
            "restore_terminal_sha256": _sha256(restore_raw),
            "restore_journal_sha256": _sha256(_read_evidence_file(
                root, f"{restore['journal_relative_dir']}/events.jsonl", "restore journal",
            )),
            "ports_by_board": dict(ports),
            "final_board_results": {alias: "PASS" for alias in BOARD_ORDER},
            "interpretation_limit": (
                "the replay validates the complete receipt structure and journal links; it cannot prove OS CSPRNG origin or independently authenticate physical actions"
            ),
        }
    except E4BoardCV2PhysicalReplayError as exc:
        return {
            "schema": REPLAY_SCHEMA,
            "result": "FAIL",
            "claim_class": "OFFLINE_PHYSICAL_RECEIPT_REPLAY",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "failure": {"code": exc.code, "message": str(exc)},
        }
    except finalizer.E4BoardCV2FinalizerError:
        return {
            "schema": REPLAY_SCHEMA,
            "result": "FAIL",
            "claim_class": "OFFLINE_PHYSICAL_RECEIPT_REPLAY",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "failure": {"code": "plan_invalid", "message": "frozen plan failed independent plan admission"},
        }
    except Exception:
        return {
            "schema": REPLAY_SCHEMA,
            "result": "FAIL",
            "claim_class": "OFFLINE_PHYSICAL_RECEIPT_REPLAY",
            "physical_operations": "NONE",
            "hardware_accessed": False,
            "radio_emission": False,
            "seed_origin_proof_available": False,
            "failure": {"code": "replay_internal_error", "message": "physical receipt replay failed closed"},
        }
