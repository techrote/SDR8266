"""Build an offline executable-plan candidate from the pinned Board C draft.

This module never draws randomness, opens hardware, or writes files. The caller
must supply a nonzero uint32 and the corresponding raw four-byte draw sequence.
The resulting sidecar binds those bytes and all plan inputs, but replay cannot
prove that the supplied bytes originated from an OS CSPRNG.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import permutations
from pathlib import Path
from typing import Any, Mapping, Sequence

from .e4_board_c_v2_plan import (
    DEFAULT_PLAN,
    DEFAULT_TEMPLATES,
    _canonical_text_sha256,
    load_board_c_v2_draft_plan,
)


GENERATOR_VERSION = "sdr8266-e4-board-c-v2-candidate-generator/1"
EXECUTABLE_CANDIDATE_SCHEMA = "sdr8266-e4-board-c-replication-plan-v2-seeded-candidate"
RECEIPT_SCHEMA = "sdr8266-e4-board-c-v2-pre-capture-candidate-receipt-v1"
SEED_DOMAIN_DESCRIPTION = "unsigned big-endian uint32 in 1..2^32-1; zero is rejected"
UINT32_RANGE = 1 << 32
REFERENCE_DRAFT_SEED = 20261204

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_METHOD = REPO_ROOT / "research/receiver-inference-002/E4-BOARD-C-REPLICATION-DRAFT.md"
DEFAULT_ANALYSIS_SOURCES = (
    REPO_ROOT / "research/receiver-inference-002/e4_prospective_holdout.mjs",
    REPO_ROOT / "tests/e4_prospective_holdout_oracle.py",
)


class E4BoardCExecutablePlanError(ValueError):
    """Raised when a candidate plan or its supplied provenance is invalid."""


@dataclass(frozen=True)
class ExecutablePlanCandidate:
    """Serialized plan and detached receipt, neither of which operates hardware."""

    plan: dict[str, Any]
    plan_bytes: bytes
    plan_sha256: str
    schedule_sha256: str
    receipt: dict[str, Any]
    receipt_bytes: bytes
    receipt_sha256: str


class _XorShift32:
    """The frozen xorshift32 stream with unbiased bounded integer selection."""

    def __init__(self, seed: int) -> None:
        if type(seed) is not int or not 1 <= seed <= 0xFFFFFFFF:
            raise E4BoardCExecutablePlanError("seed must be a nonzero uint32")
        self._state = seed

    def next_uint32(self) -> int:
        state = self._state
        state ^= (state << 13) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        state ^= state >> 17
        state &= 0xFFFFFFFF
        state ^= (state << 5) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        self._state = state
        return state

    def next_int(self, limit: int) -> int:
        if type(limit) is not int or not 1 <= limit <= UINT32_RANGE:
            raise E4BoardCExecutablePlanError("invalid bounded-random limit")
        cutoff = UINT32_RANGE - (UINT32_RANGE % limit)
        value = self.next_uint32()
        while value >= cutoff:
            value = self.next_uint32()
        return value % limit


def _shuffle(values: Sequence[Any], rng: _XorShift32) -> list[Any]:
    result = list(values)
    for index in range(len(result) - 1, 0, -1):
        other = rng.next_int(index + 1)
        result[index], result[other] = result[other], result[index]
    return result


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _compact_json_sha256(value: Any) -> str:
    encoded = json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return _sha256(encoded)


def _serialize_json(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _repo_path_label(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        # Never persist a user-specific absolute path in the receipt.
        return "external/" + resolved.name


def _source_identity(path: str | Path) -> dict[str, str]:
    source_path = Path(path)
    try:
        raw = source_path.read_bytes()
    except OSError as exc:
        raise E4BoardCExecutablePlanError("cannot read a method, analysis, template, or generator source") from exc
    return {
        "path": _repo_path_label(source_path),
        "sha256": _canonical_text_sha256(raw),
    }


def _utc_timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise E4BoardCExecutablePlanError("receipt timestamp must be an explicit UTC ISO-8601 value ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise E4BoardCExecutablePlanError("receipt timestamp is not valid ISO-8601 UTC") from exc
    if parsed.utcoffset() != timedelta(0):
        raise E4BoardCExecutablePlanError("receipt timestamp must use UTC")
    return value


def _validate_receipt_context(context: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(context, Mapping):
        raise E4BoardCExecutablePlanError("receipt context must be supplied explicitly")
    draw_tool = context.get("draw_tool")
    host_runtime = context.get("host_runtime")
    if not isinstance(draw_tool, str) or not draw_tool.strip():
        raise E4BoardCExecutablePlanError("receipt context requires a nonempty draw_tool")
    if (not isinstance(host_runtime, Mapping) or not host_runtime
            or any(not isinstance(key, str) or not key for key in host_runtime)
            or any(not isinstance(value, str) or not value for value in host_runtime.values())):
        raise E4BoardCExecutablePlanError("receipt context requires string host/runtime fields")
    try:
        runtime_copy = json.loads(json.dumps(dict(host_runtime), ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise E4BoardCExecutablePlanError("host/runtime receipt fields must be JSON-safe") from exc
    return {
        "draw_tool": draw_tool.strip(),
        "timestamp_utc": _utc_timestamp(context.get("timestamp_utc")),
        "host_runtime": runtime_copy,
    }


def _validate_raw_seed_draws(seed: int, raw_seed_draws: Sequence[bytes]) -> tuple[list[bytes], int]:
    if type(seed) is not int or not 1 <= seed <= 0xFFFFFFFF:
        raise E4BoardCExecutablePlanError("seed must be a nonzero uint32")
    if isinstance(raw_seed_draws, (bytes, bytearray, str)) or not isinstance(raw_seed_draws, Sequence):
        raise E4BoardCExecutablePlanError("raw_seed_draws must be a finite sequence of four-byte draws")
    if not raw_seed_draws:
        raise E4BoardCExecutablePlanError("at least one raw seed draw is required")
    draws: list[bytes] = []
    for index, draw in enumerate(raw_seed_draws):
        if type(draw) is not bytes or len(draw) != 4:
            raise E4BoardCExecutablePlanError(f"raw seed draw {index} must be exactly four bytes")
        draws.append(draw)
    for index, draw in enumerate(draws[:-1]):
        if draw != b"\x00\x00\x00\x00":
            raise E4BoardCExecutablePlanError(
                f"raw seed draw {index} is nonzero but is followed by another draw"
            )
    accepted = int.from_bytes(draws[-1], byteorder="big", signed=False)
    if accepted == 0:
        raise E4BoardCExecutablePlanError("raw seed draws contain no accepted nonzero uint32")
    if accepted != seed:
        raise E4BoardCExecutablePlanError("accepted raw draw does not match the explicitly supplied seed")
    return draws, len(draws) - 1


def _make_schedule(seed: int, draft: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    profiles = [0, 1, 2]
    blocks = [1, 2, 3, 4, 5, 6]
    rng = _XorShift32(seed)
    all_orders = _shuffle(list(permutations(profiles)), rng)
    active_first_by_profile: dict[int, set[int]] = {}
    for profile in profiles:
        active_first_by_profile[profile] = set(_shuffle(blocks, rng)[:3])

    frames = draft["fixed_protocol"]["frames"]
    rows: list[dict[str, Any]] = []
    order_rows: list[dict[str, Any]] = []
    for block, profile_order in enumerate(all_orders, start=1):
        order_rows.append({"block": block, "profile_order": list(profile_order)})
        for slot_index, profile in enumerate(profile_order, start=1):
            active_first = block in active_first_by_profile[profile]
            pair_order = ("active", "off") if active_first else ("off", "active")
            pair_id = f"b{block:02d}-p{profile}"
            for role in pair_order:
                sequence = len(rows) + 1
                rows.append({
                    "sequence": sequence,
                    "capture_id": (
                        f"e4c-b{block:02d}-p{profile}-" + ("on" if role == "active" else "off")
                    ),
                    "block": block,
                    "pair_index_in_block": slot_index,
                    "pair_id": pair_id,
                    "profile": profile,
                    "role": role,
                    "active_first": active_first,
                    "expected_frame_hex": frames[str(profile)] if role == "active" else None,
                })
    _validate_generated_schedule(rows, order_rows)
    return rows, order_rows


def _validate_generated_schedule(
    schedule: Sequence[Mapping[str, Any]], order_rows: Sequence[Mapping[str, Any]],
) -> None:
    if len(schedule) != 36 or len(order_rows) != 6:
        raise E4BoardCExecutablePlanError("generated schedule must have six blocks and 36 rows")
    expected_permutations = {tuple(value) for value in permutations((0, 1, 2))}
    observed_orders: dict[int, list[int]] = {}
    for row in order_rows:
        block = row.get("block")
        order = row.get("profile_order")
        if type(block) is not int or block not in range(1, 7):
            raise E4BoardCExecutablePlanError("generated block-order row has an invalid block")
        if not isinstance(order, list) or tuple(order) not in expected_permutations:
            raise E4BoardCExecutablePlanError("generated block order is not a profile permutation")
        if block in observed_orders:
            raise E4BoardCExecutablePlanError("generated block order repeats a block")
        observed_orders[block] = order
    if (set(observed_orders) != set(range(1, 7))
            or {tuple(value) for value in observed_orders.values()} != expected_permutations):
        raise E4BoardCExecutablePlanError("generated schedule must use every profile permutation once")

    pairs: dict[str, list[Mapping[str, Any]]] = {}
    profile_active_first = {profile: 0 for profile in range(3)}
    profile_pair_counts = {profile: 0 for profile in range(3)}
    observed_by_block: dict[int, list[int]] = {block: [] for block in range(1, 7)}
    for index, row in enumerate(schedule, start=1):
        block = row.get("block")
        profile = row.get("profile")
        role = row.get("role")
        if (row.get("sequence") != index or type(block) is not int or type(profile) is not int
                or block != ((index - 1) // 6) + 1 or profile not in range(3)
                or role not in {"active", "off"} or type(row.get("active_first")) is not bool):
            raise E4BoardCExecutablePlanError(f"generated row {index} has an invalid sequence, block, profile or role")
        if profile not in observed_by_block[block]:
            observed_by_block[block].append(profile)
        pair_id = f"b{block:02d}-p{profile}"
        if row.get("pair_id") != pair_id or row.get("capture_id") != (
                f"e4c-{pair_id}-" + ("on" if role == "active" else "off")):
            raise E4BoardCExecutablePlanError(f"generated row {index} has an invalid pair/capture identity")
        pairs.setdefault(pair_id, []).append(row)
        if role == "active":
            profile_pair_counts[profile] += 1
            if row["active_first"]:
                profile_active_first[profile] += 1
    if any(observed_by_block[block] != observed_orders[block] for block in range(1, 7)):
        raise E4BoardCExecutablePlanError("generated schedule rows differ from the declared block profile orders")
    if len(pairs) != 18:
        raise E4BoardCExecutablePlanError("generated schedule must contain 18 matched pairs")
    for pair_id, pair in pairs.items():
        if (len(pair) != 2 or pair[1]["sequence"] != pair[0]["sequence"] + 1
                or pair[0]["role"] == pair[1]["role"]
                or pair[0]["active_first"] != pair[1]["active_first"]):
            raise E4BoardCExecutablePlanError(f"generated pair {pair_id} is not adjacent and balanced")
        expected_roles = ["active", "off"] if pair[0]["active_first"] else ["off", "active"]
        if [row["role"] for row in pair] != expected_roles:
            raise E4BoardCExecutablePlanError(f"generated pair {pair_id} order contradicts active_first")
    if (any(count != 6 for count in profile_pair_counts.values())
            or any(count != 3 for count in profile_active_first.values())):
        raise E4BoardCExecutablePlanError("each profile must have six pairs with three active-first pairs")


def validate_candidate_changes_only(
    validated_draft: Mapping[str, Any], candidate_plan: Mapping[str, Any],
) -> None:
    """Reject candidate mutations outside schedule/seed/status/provenance fields."""
    if not isinstance(validated_draft, Mapping) or not isinstance(candidate_plan, Mapping):
        raise E4BoardCExecutablePlanError("draft and candidate plans must be mappings")
    normalized = copy.deepcopy(dict(candidate_plan))
    allowed_top_level = {"schema", "claim_class", "draft_status", "seed", "schedule", "schedule_sha256"}
    for key in allowed_top_level:
        if key not in validated_draft or key not in normalized:
            raise E4BoardCExecutablePlanError(f"candidate is missing allowed field {key}")
        normalized[key] = copy.deepcopy(validated_draft[key])
    try:
        normalized["design"]["profile_order_by_block"] = copy.deepcopy(
            validated_draft["design"]["profile_order_by_block"]
        )
        normalized["randomization"]["seed_provenance"] = copy.deepcopy(
            validated_draft["randomization"]["seed_provenance"]
        )
    except (KeyError, TypeError) as exc:
        raise E4BoardCExecutablePlanError("candidate is missing the permitted schedule/provenance sections") from exc
    if candidate_plan.get("physical_execution_permitted") is not False:
        raise E4BoardCExecutablePlanError("candidate must explicitly prohibit physical execution")
    normalized.pop("physical_execution_permitted", None)
    if normalized != dict(validated_draft):
        raise E4BoardCExecutablePlanError(
            "generated plan differs from the validated draft in an immutable field or an unapproved field"
        )


def validate_pre_capture_candidate_receipt(
    candidate_plan: Mapping[str, Any],
    receipt: Mapping[str, Any],
    *,
    plan_bytes: bytes | None = None,
) -> None:
    """Check the detached receipt's internal hash/seed links, not CSPRNG origin."""
    if not isinstance(candidate_plan, Mapping) or not isinstance(receipt, Mapping):
        raise E4BoardCExecutablePlanError("candidate plan and receipt must be mappings")
    if (candidate_plan.get("schema") != EXECUTABLE_CANDIDATE_SCHEMA
            or candidate_plan.get("claim_class") != "SYNTHETIC_DRAFT_PLAN_CANDIDATE_NO_HARDWARE"
            or candidate_plan.get("draft_status") != "SEEDED_CANDIDATE_NOT_EXECUTABLE"
            or candidate_plan.get("physical_execution_permitted") is not False
            or candidate_plan.get("hardware_accessed") is not False
            or candidate_plan.get("radio_emission") is not False
            or receipt.get("schema") != RECEIPT_SCHEMA
            or receipt.get("claim_class") != "SYNTHETIC_DRAFT_CANDIDATE_NO_HARDWARE"
            or receipt.get("status") != "PRE_CAPTURE_CANDIDATE_NOT_CSPRNG_ATTESTATION"
            or receipt.get("draw_origin") != "CALLER_SUPPLIED_BYTES; OS CSPRNG ORIGIN NOT PROVEN"
            or receipt.get("physical_execution_permitted") is not False
            or receipt.get("radio_emission") is not False):
        raise E4BoardCExecutablePlanError("candidate or receipt status claims exceed the offline synthetic scope")

    try:
        seed = candidate_plan["seed"]
        draws_hex = receipt["raw_seed_draws_hex"]
        if not isinstance(draws_hex, list) or any(not isinstance(value, str) for value in draws_hex):
            raise TypeError("raw draws must be a string list")
        draws = [bytes.fromhex(value) for value in draws_hex]
        _, accepted_index = _validate_raw_seed_draws(seed, draws)
        plan_doc = receipt["plan"]
        schedule_sha256 = _compact_json_sha256(candidate_plan["schedule"])
        provenance = candidate_plan["randomization"]["seed_provenance"]
        canonical_plan_bytes = _serialize_json(dict(candidate_plan))
        if plan_bytes is not None and (type(plan_bytes) is not bytes or plan_bytes != canonical_plan_bytes):
            raise E4BoardCExecutablePlanError("candidate plan bytes are not its canonical serialization")
        plan_payload = canonical_plan_bytes
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, E4BoardCExecutablePlanError):
            raise
        raise E4BoardCExecutablePlanError("candidate receipt is missing bound seed or plan fields") from exc

    if (receipt.get("seed_encoding") != "unsigned big-endian uint32"
            or receipt.get("seed_domain") != SEED_DOMAIN_DESCRIPTION
            or receipt.get("accepted_seed") != seed
            or receipt.get("accepted_draw_index") != accepted_index
            or receipt.get("rejected_zero_draw_indexes") != list(range(accepted_index))
            or receipt.get("schedule_sha256") != schedule_sha256
            or not isinstance(plan_doc, Mapping)
            or plan_doc.get("schema") != candidate_plan.get("schema")
            or plan_doc.get("sha256") != _sha256(plan_payload)
            or provenance.get("accepted_seed") != seed
            or provenance.get("raw_seed_draws_hex") != draws_hex
            or provenance.get("accepted_draw_index") != accepted_index
            or provenance.get("rejected_zero_draw_indexes") != list(range(accepted_index))
            or provenance.get("schedule_sha256") != schedule_sha256
            or provenance.get("method_sha256") != receipt.get("method", {}).get("sha256")
            or provenance.get("analysis_sha256") != receipt.get("analysis_sha256")
            or provenance.get("generator_source_sha256") != receipt.get("generator", {}).get("sha256")
            or provenance.get("template_sha256") != receipt.get("template", {}).get("sha256")
            or candidate_plan.get("reference_template_sha256") != receipt.get("template", {}).get("sha256")):
        raise E4BoardCExecutablePlanError("pre-capture receipt does not bind this candidate plan and seed")

    for field in ("base_draft", "method", "generator", "template"):
        section = receipt.get(field)
        if not isinstance(section, Mapping) or not re.fullmatch(r"[0-9a-f]{64}", str(section.get("sha256", ""))):
            if field == "base_draft":
                digest = section.get("canonical_sha256") if isinstance(section, Mapping) else None
            else:
                digest = None
            if field != "base_draft" or not re.fullmatch(r"[0-9a-f]{64}", str(digest or "")):
                raise E4BoardCExecutablePlanError(f"receipt {field} identity must include a lowercase SHA-256")
    if not re.fullmatch(r"[0-9a-f]{64}", str(receipt.get("analysis_sha256", ""))):
        raise E4BoardCExecutablePlanError("receipt analysis identity must be a lowercase SHA-256")
    analyses = receipt.get("analysis_sources")
    if (not isinstance(analyses, list) or not analyses
            or any(not isinstance(item, Mapping)
                   or not re.fullmatch(r"[0-9a-f]{64}", str(item.get("sha256", ""))) for item in analyses)
            or _compact_json_sha256(analyses) != receipt.get("analysis_sha256")):
        raise E4BoardCExecutablePlanError("receipt analysis source manifest hash is invalid")


def build_executable_plan_candidate(
    *,
    seed: int,
    raw_seed_draws: Sequence[bytes],
    receipt_context: Mapping[str, Any],
    draft_plan_path: str | Path = DEFAULT_PLAN,
    templates_path: str | Path = DEFAULT_TEMPLATES,
    method_path: str | Path = DEFAULT_METHOD,
    analysis_paths: Sequence[str | Path] = DEFAULT_ANALYSIS_SOURCES,
) -> ExecutablePlanCandidate:
    """Build a deterministic, hardware-inert plan candidate and detached receipt.

    The pinned draft loader must accept the base plan. This API requires the
    seed and raw draw bytes from its caller; it has no implicit seed draw. A
    successful result is only a candidate: the current draft method/toolchain
    and hardware adapter still require their own qualification.
    """
    draws, accepted_draw_index = _validate_raw_seed_draws(seed, raw_seed_draws)
    context = _validate_receipt_context(receipt_context)
    draft, base_draft_sha256 = load_board_c_v2_draft_plan(draft_plan_path, templates_path)

    method_identity = _source_identity(method_path)
    if not analysis_paths:
        raise E4BoardCExecutablePlanError("at least one analysis source must be pinned")
    analysis_identities = sorted(
        (_source_identity(path) for path in analysis_paths), key=lambda item: item["path"]
    )
    if len({item["path"] for item in analysis_identities}) != len(analysis_identities):
        raise E4BoardCExecutablePlanError("analysis source paths must be unique")
    analysis_sha256 = _compact_json_sha256(analysis_identities)
    template_identity = _source_identity(templates_path)
    if template_identity["sha256"] != draft["reference_template_sha256"]:
        raise E4BoardCExecutablePlanError("template artifact changed after draft validation")
    generator_identity = _source_identity(Path(__file__))

    schedule, order_rows = _make_schedule(seed, draft)
    schedule_sha256 = _compact_json_sha256(schedule)
    if seed == REFERENCE_DRAFT_SEED and schedule != draft["schedule"]:
        raise E4BoardCExecutablePlanError(
            "reference seed 20261204 no longer reproduces the checked-in draft schedule"
        )

    plan = copy.deepcopy(draft)
    plan["schema"] = EXECUTABLE_CANDIDATE_SCHEMA
    plan["claim_class"] = "SYNTHETIC_DRAFT_PLAN_CANDIDATE_NO_HARDWARE"
    plan["draft_status"] = "SEEDED_CANDIDATE_NOT_EXECUTABLE"
    plan["physical_execution_permitted"] = False
    plan["seed"] = seed
    plan["schedule"] = schedule
    plan["schedule_sha256"] = schedule_sha256
    plan["design"]["profile_order_by_block"] = order_rows
    plan["randomization"]["seed_provenance"] = {
        "status": "CALLER_SUPPLIED_DRAW_BYTES_ORIGIN_UNVERIFIED",
        "purpose": "deterministic executable-plan candidate only; no physical execution is authorized",
        "seed_domain": SEED_DOMAIN_DESCRIPTION,
        "accepted_seed": seed,
        "raw_seed_draws_hex": [draw.hex() for draw in draws],
        "rejected_zero_draw_indexes": list(range(accepted_draw_index)),
        "accepted_draw_index": accepted_draw_index,
        "draw_tool": context["draw_tool"],
        "timestamp_utc": context["timestamp_utc"],
        "host_runtime": context["host_runtime"],
        "method_sha256": method_identity["sha256"],
        "analysis_sha256": analysis_sha256,
        "generator_version": GENERATOR_VERSION,
        "generator_source_sha256": generator_identity["sha256"],
        "template_sha256": template_identity["sha256"],
        "schedule_sha256": schedule_sha256,
        "without_recorded_draw": (
            "assignment enumeration is conditional/model-based; this offline builder does not attest CSPRNG origin"
        ),
    }
    validate_candidate_changes_only(draft, plan)

    plan_bytes = _serialize_json(plan)
    plan_sha256 = _sha256(plan_bytes)
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "claim_class": "SYNTHETIC_DRAFT_CANDIDATE_NO_HARDWARE",
        "status": "PRE_CAPTURE_CANDIDATE_NOT_CSPRNG_ATTESTATION",
        "draw_origin": "CALLER_SUPPLIED_BYTES; OS CSPRNG ORIGIN NOT PROVEN",
        "seed_encoding": "unsigned big-endian uint32",
        "seed_domain": SEED_DOMAIN_DESCRIPTION,
        "raw_seed_draws_hex": [draw.hex() for draw in draws],
        "rejected_zero_draw_indexes": list(range(accepted_draw_index)),
        "accepted_draw_index": accepted_draw_index,
        "accepted_seed": seed,
        **context,
        "base_draft": {
            "path": _repo_path_label(Path(draft_plan_path)),
            "canonical_sha256": base_draft_sha256,
            "raw_sha256": _sha256(Path(draft_plan_path).read_bytes()),
        },
        "method": method_identity,
        "analysis_sources": analysis_identities,
        "analysis_sha256": analysis_sha256,
        "generator": {
            "version": GENERATOR_VERSION,
            **generator_identity,
        },
        "template": template_identity,
        "schedule_sha256": schedule_sha256,
        "plan": {
            "path": "e4-board-c-replication-executable-candidate.json",
            "schema": EXECUTABLE_CANDIDATE_SCHEMA,
            "sha256": plan_sha256,
        },
        "physical_execution_permitted": False,
        "radio_emission": False,
    }
    receipt_bytes = _serialize_json(receipt)
    return ExecutablePlanCandidate(
        plan=plan,
        plan_bytes=plan_bytes,
        plan_sha256=plan_sha256,
        schedule_sha256=schedule_sha256,
        receipt=receipt,
        receipt_bytes=receipt_bytes,
        receipt_sha256=_sha256(receipt_bytes),
    )
