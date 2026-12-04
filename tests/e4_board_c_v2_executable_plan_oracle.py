"""Independent standard-library verifier for synthetic Board C v2 candidates.

This oracle intentionally does not import the candidate generator. It checks
the pinned draft, seed bytes, schedule reconstruction, immutable plan fields,
source identities and detached receipt. It cannot prove CSPRNG provenance.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DRAFT_PATH = ROOT / "research/receiver-inference-002/e4-board-c-replication-draft-plan.json"
TEMPLATE_PATH = ROOT / "research/receiver-inference-002/e4-prospective-templates.json"
METHOD_PATH = ROOT / "research/receiver-inference-002/E4-BOARD-C-REPLICATION-DRAFT.md"
ANALYSIS_PATHS = (
    ROOT / "research/receiver-inference-002/e4_prospective_holdout.mjs",
    ROOT / "tests/e4_prospective_holdout_oracle.py",
)
GENERATOR_PATH = ROOT / "python/sdr8266/e4_board_c_v2_executable_plan.py"
PINNED_DRAFT_CANONICAL_SHA256 = "de18d57aea21a74fd33b07aac17b618c2032155552cb7b3f22ad0abb1cb0af01"
PINNED_TEMPLATE_SHA256 = "2597bb1f289163775b7d74c0269cf5c5114dab250b73e0b1f9561e13d6165778"
GENERATOR_VERSION = "sdr8266-e4-board-c-v2-candidate-generator/1"
CANDIDATE_SCHEMA = "sdr8266-e4-board-c-replication-plan-v2-seeded-candidate"
RECEIPT_SCHEMA = "sdr8266-e4-board-c-v2-pre-capture-candidate-receipt-v1"
SEED_DOMAIN = "unsigned big-endian uint32 in 1..2^32-1; zero is rejected"
DRAW_ORIGIN = "CALLER_SUPPLIED_BYTES; OS CSPRNG ORIGIN NOT PROVEN"
MASK32 = 0xFFFFFFFF
UINT32_RANGE = 1 << 32


class CandidateVerificationError(ValueError):
    """Raised when candidate content and its detached provenance disagree."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.replace(b"\r\n", b"\n"))


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _compact_json_sha256(value: Any) -> str:
    data = json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return _sha256(data)


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CandidateVerificationError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise CandidateVerificationError(f"non-finite JSON value is forbidden: {value}")


def _load_json_object(path: Path, label: str) -> tuple[bytes, dict[str, Any]]:
    raw = path.read_bytes()
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_nonfinite,
        )
    except CandidateVerificationError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CandidateVerificationError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise CandidateVerificationError(f"{label} root must be an object")
    return raw, value


def _repo_relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _source_identity(path: Path) -> dict[str, str]:
    return {"path": _repo_relative(path), "sha256": _canonical_text_sha256(path.read_bytes())}


def _is_explicit_utc_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z", value
    ) is None:
        return False
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return False
    return parsed.utcoffset() == timedelta(0)


class _IndependentXorShift32:
    """Reimplementation of the preregistered unsigned xorshift32 stream."""

    def __init__(self, seed: int) -> None:
        if type(seed) is not int or not 1 <= seed <= MASK32:
            raise CandidateVerificationError("seed must be a nonzero uint32")
        self.state = seed

    def next_uint32(self) -> int:
        value = self.state
        value ^= (value << 13) & MASK32
        value &= MASK32
        value ^= value >> 17
        value &= MASK32
        value ^= (value << 5) & MASK32
        value &= MASK32
        self.state = value
        return value

    def next_index(self, limit: int) -> int:
        if type(limit) is not int or not 1 <= limit <= UINT32_RANGE:
            raise CandidateVerificationError("invalid rejection-sampling limit")
        cutoff = UINT32_RANGE - (UINT32_RANGE % limit)
        value = self.next_uint32()
        while value >= cutoff:
            value = self.next_uint32()
        return value % limit


def _shuffle(items: list[Any], rng: _IndependentXorShift32) -> list[Any]:
    shuffled = list(items)
    for index in range(len(shuffled) - 1, 0, -1):
        other = rng.next_index(index + 1)
        shuffled[index], shuffled[other] = shuffled[other], shuffled[index]
    return shuffled


def _expected_schedule(seed: int, draft: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rng = _IndependentXorShift32(seed)
    profile_permutations = list(itertools.permutations((0, 1, 2)))
    block_orders = _shuffle(profile_permutations, rng)
    active_first_by_profile = {
        profile: set(_shuffle([1, 2, 3, 4, 5, 6], rng)[:3])
        for profile in (0, 1, 2)
    }
    frame_hex = draft["fixed_protocol"]["frames"]
    rows: list[dict[str, Any]] = []
    declared_orders: list[dict[str, Any]] = []
    for block, order in enumerate(block_orders, start=1):
        declared_orders.append({"block": block, "profile_order": list(order)})
        for pair_index, profile in enumerate(order, start=1):
            active_first = block in active_first_by_profile[profile]
            roles = ("active", "off") if active_first else ("off", "active")
            pair_id = f"b{block:02d}-p{profile}"
            for role in roles:
                rows.append({
                    "sequence": len(rows) + 1,
                    "capture_id": f"e4c-{pair_id}-" + ("on" if role == "active" else "off"),
                    "block": block,
                    "pair_index_in_block": pair_index,
                    "pair_id": pair_id,
                    "profile": profile,
                    "role": role,
                    "active_first": active_first,
                    "expected_frame_hex": frame_hex[str(profile)] if role == "active" else None,
                })
    return rows, declared_orders


def _assert_immutable_fields(draft: Mapping[str, Any], candidate: Mapping[str, Any]) -> None:
    normalized = copy.deepcopy(dict(candidate))
    permitted_top = {
        "schema", "claim_class", "draft_status", "seed", "schedule", "schedule_sha256",
    }
    for key in permitted_top:
        if key not in normalized or key not in draft:
            raise CandidateVerificationError(f"candidate is missing permitted field {key}")
        normalized[key] = copy.deepcopy(draft[key])
    if candidate.get("physical_execution_permitted") is not False:
        raise CandidateVerificationError("candidate must explicitly prohibit physical execution")
    normalized.pop("physical_execution_permitted", None)
    try:
        normalized["design"]["profile_order_by_block"] = copy.deepcopy(
            draft["design"]["profile_order_by_block"]
        )
        normalized["randomization"]["seed_provenance"] = copy.deepcopy(
            draft["randomization"]["seed_provenance"]
        )
    except (KeyError, TypeError) as exc:
        raise CandidateVerificationError("candidate is missing declared schedule/provenance fields") from exc
    if normalized != dict(draft):
        raise CandidateVerificationError("candidate mutates an immutable protocol, role, image, or analysis field")


def _verify_seed_draws(seed: int, draws_hex: Any, receipt: Mapping[str, Any]) -> list[bytes]:
    if type(seed) is not int or not 1 <= seed <= MASK32:
        raise CandidateVerificationError("candidate seed must be a nonzero uint32")
    if (not isinstance(draws_hex, list) or not draws_hex
            or any(not isinstance(item, str) or re.fullmatch(r"[0-9a-f]{8}", item) is None
                   for item in draws_hex)):
        raise CandidateVerificationError("raw seed draws must be lowercase eight-digit hex strings")
    draws = [bytes.fromhex(item) for item in draws_hex]
    if any(draw != b"\x00\x00\x00\x00" for draw in draws[:-1]):
        raise CandidateVerificationError("every rejected raw seed draw must be zero")
    accepted = int.from_bytes(draws[-1], "big", signed=False)
    accepted_index = len(draws) - 1
    rejected_indexes = list(range(accepted_index))
    if accepted == 0 or accepted != seed:
        raise CandidateVerificationError("accepted big-endian draw does not equal the candidate seed")
    if (receipt.get("accepted_seed") != seed
            or receipt.get("accepted_draw_index") != accepted_index
            or receipt.get("rejected_zero_draw_indexes") != rejected_indexes
            or receipt.get("seed_encoding") != "unsigned big-endian uint32"
            or receipt.get("seed_domain") != SEED_DOMAIN):
        raise CandidateVerificationError("receipt seed encoding or rejected-draw accounting differs")
    return draws


def _verify_source_manifest(receipt: Mapping[str, Any]) -> None:
    expected_method = _source_identity(METHOD_PATH)
    expected_template = _source_identity(TEMPLATE_PATH)
    expected_generator = _source_identity(GENERATOR_PATH)
    expected_analysis = sorted((_source_identity(path) for path in ANALYSIS_PATHS), key=lambda item: item["path"])
    if receipt.get("method") != expected_method:
        raise CandidateVerificationError("method identity does not match the current frozen draft text")
    if receipt.get("template") != expected_template or expected_template["sha256"] != PINNED_TEMPLATE_SHA256:
        raise CandidateVerificationError("template identity does not match the pinned template artifact")
    generator = receipt.get("generator")
    if (not isinstance(generator, Mapping)
            or generator.get("version") != GENERATOR_VERSION
            or {"path": generator.get("path"), "sha256": generator.get("sha256")} != expected_generator):
        raise CandidateVerificationError("generator identity does not match the candidate builder source")
    analyses = receipt.get("analysis_sources")
    if analyses != expected_analysis or receipt.get("analysis_sha256") != _compact_json_sha256(expected_analysis):
        raise CandidateVerificationError("analysis source identities or manifest hash differ")


def verify_candidate(
    candidate_plan: Mapping[str, Any],
    receipt: Mapping[str, Any],
    *,
    plan_bytes: bytes | None = None,
    receipt_bytes: bytes | None = None,
    draft_path: Path = DRAFT_PATH,
) -> dict[str, Any]:
    """Independently verify an offline seeded candidate and detached receipt."""
    if not isinstance(candidate_plan, Mapping) or not isinstance(receipt, Mapping):
        raise CandidateVerificationError("candidate and receipt roots must be mappings")
    raw_draft, draft = _load_json_object(draft_path, "pinned Board C draft")
    canonical_draft_sha = _canonical_text_sha256(raw_draft)
    if canonical_draft_sha != PINNED_DRAFT_CANONICAL_SHA256:
        raise CandidateVerificationError("checked-in Board C draft differs from its pinned canonical hash")
    if (draft.get("draft_status") != "DRAFT_NOT_EXECUTABLE"
            or draft.get("physical_operations") != "NOT_RUN"
            or draft.get("hardware_accessed") is not False
            or draft.get("radio_emission") is not False):
        raise CandidateVerificationError("base plan is not the pinned non-executable hardware-free draft")

    if (candidate_plan.get("schema") != CANDIDATE_SCHEMA
            or candidate_plan.get("claim_class") != "SYNTHETIC_DRAFT_PLAN_CANDIDATE_NO_HARDWARE"
            or candidate_plan.get("draft_status") != "SEEDED_CANDIDATE_NOT_EXECUTABLE"
            or candidate_plan.get("physical_execution_permitted") is not False
            or candidate_plan.get("hardware_accessed") is not False
            or candidate_plan.get("radio_emission") is not False
            or receipt.get("schema") != RECEIPT_SCHEMA
            or receipt.get("claim_class") != "SYNTHETIC_DRAFT_CANDIDATE_NO_HARDWARE"
            or receipt.get("status") != "PRE_CAPTURE_CANDIDATE_NOT_CSPRNG_ATTESTATION"
            or receipt.get("draw_origin") != DRAW_ORIGIN
            or receipt.get("physical_execution_permitted") is not False
            or receipt.get("radio_emission") is not False):
        raise CandidateVerificationError("candidate or receipt claims exceed the explicitly offline synthetic scope")

    _assert_immutable_fields(draft, candidate_plan)
    seed = candidate_plan.get("seed")
    draws = _verify_seed_draws(seed, receipt.get("raw_seed_draws_hex"), receipt)
    if receipt.get("raw_seed_draws_hex") != candidate_plan.get("randomization", {}).get("seed_provenance", {}).get("raw_seed_draws_hex"):
        raise CandidateVerificationError("candidate seed provenance and detached receipt raw draws differ")

    expected_schedule, expected_order = _expected_schedule(seed, draft)
    if candidate_plan.get("schedule") != expected_schedule:
        raise CandidateVerificationError("candidate schedule differs from independent seeded reconstruction")
    if candidate_plan.get("design", {}).get("profile_order_by_block") != expected_order:
        raise CandidateVerificationError("candidate declared block orders differ from independent reconstruction")
    schedule_sha = _compact_json_sha256(expected_schedule)
    if (candidate_plan.get("schedule_sha256") != schedule_sha
            or receipt.get("schedule_sha256") != schedule_sha):
        raise CandidateVerificationError("candidate or receipt schedule hash is incorrect")

    plan_payload = _json_bytes(dict(candidate_plan))
    receipt_payload = _json_bytes(dict(receipt))
    if plan_bytes is not None and (type(plan_bytes) is not bytes or plan_bytes != plan_payload):
        raise CandidateVerificationError("plan file bytes are not the canonical candidate serialization")
    if receipt_bytes is not None and (type(receipt_bytes) is not bytes or receipt_bytes != receipt_payload):
        raise CandidateVerificationError("receipt file bytes are not the canonical JSON serialization")
    plan_sha = _sha256(plan_payload)
    receipt_sha = _sha256(receipt_payload)
    plan_binding = receipt.get("plan")
    if (not isinstance(plan_binding, Mapping)
            or plan_binding.get("path") != "e4-board-c-replication-executable-candidate.json"
            or plan_binding.get("schema") != CANDIDATE_SCHEMA
            or plan_binding.get("sha256") != plan_sha):
        raise CandidateVerificationError("receipt does not bind the full serialized plan")

    expected_draft_identity = {
        "path": _repo_relative(draft_path),
        "canonical_sha256": canonical_draft_sha,
        "raw_sha256": _sha256(raw_draft),
    }
    if receipt.get("base_draft") != expected_draft_identity:
        raise CandidateVerificationError("receipt does not bind the exact pinned draft source")
    _verify_source_manifest(receipt)

    provenance = candidate_plan.get("randomization", {}).get("seed_provenance")
    context_fields = ("draw_tool", "timestamp_utc", "host_runtime")
    if (not isinstance(provenance, Mapping)
            or provenance.get("status") != "CALLER_SUPPLIED_DRAW_BYTES_ORIGIN_UNVERIFIED"
            or provenance.get("accepted_seed") != seed
            or provenance.get("seed_domain") != SEED_DOMAIN
            or provenance.get("raw_seed_draws_hex") != receipt.get("raw_seed_draws_hex")
            or provenance.get("accepted_draw_index") != receipt.get("accepted_draw_index")
            or provenance.get("rejected_zero_draw_indexes") != receipt.get("rejected_zero_draw_indexes")
            or provenance.get("generator_version") != GENERATOR_VERSION
            or provenance.get("method_sha256") != receipt.get("method", {}).get("sha256")
            or provenance.get("analysis_sha256") != receipt.get("analysis_sha256")
            or provenance.get("generator_source_sha256") != receipt.get("generator", {}).get("sha256")
            or provenance.get("template_sha256") != receipt.get("template", {}).get("sha256")
            or provenance.get("schedule_sha256") != schedule_sha
            or any(provenance.get(key) != receipt.get(key) for key in context_fields)
            or provenance.get("without_recorded_draw") != (
                "assignment enumeration is conditional/model-based; this offline builder does not attest CSPRNG origin"
            )):
        raise CandidateVerificationError("candidate provenance does not match the detached receipt context")
    if (not isinstance(receipt.get("draw_tool"), str) or not receipt.get("draw_tool")
            or not isinstance(receipt.get("host_runtime"), Mapping) or not receipt.get("host_runtime")
            or any(not isinstance(key, str) or not key for key in receipt["host_runtime"])
            or any(not isinstance(value, str) or not value for value in receipt["host_runtime"].values())
            or not _is_explicit_utc_timestamp(receipt.get("timestamp_utc"))):
        raise CandidateVerificationError("receipt draw context is missing or not explicit UTC")

    return {
        "result": "PASS",
        "claim_class": "OFFLINE_SEEDED_CANDIDATE_NO_HARDWARE",
        "physical_execution_permitted": False,
        "csprng_origin_proven": False,
        "seed": seed,
        "raw_draw_count": len(draws),
        "rejected_zero_draw_count": len(draws) - 1,
        "schedule_rows": len(expected_schedule),
        "schedule_sha256": schedule_sha,
        "plan_sha256": plan_sha,
        "receipt_sha256": receipt_sha,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path, help="candidate plan JSON path")
    parser.add_argument("--receipt", required=True, type=Path, help="detached candidate receipt JSON path")
    args = parser.parse_args(argv)
    try:
        plan_bytes, plan = _load_json_object(args.plan, "candidate plan")
        receipt_bytes, receipt = _load_json_object(args.receipt, "candidate receipt")
        result = verify_candidate(plan, receipt, plan_bytes=plan_bytes, receipt_bytes=receipt_bytes)
    except (CandidateVerificationError, OSError, ValueError) as exc:
        print(json.dumps({"result": "FAIL", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
