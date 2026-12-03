"""Candidate-only Board C v2 schedule/provenance tests; no real seed draw."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_executable_plan as candidate_builder
from tests.e4_board_c_v2_executable_plan_oracle import (
    CandidateVerificationError,
    verify_candidate,
)


CONTEXT = {
    "draw_tool": "deterministic unit-test vector; not an OS CSPRNG draw",
    "timestamp_utc": "2026-12-03T12:00:00Z",
    "host_runtime": {"os": "synthetic-test", "python": "unit-test"},
}


def _candidate(seed: int = 20261204, draws: list[bytes] | None = None) -> candidate_builder.ExecutablePlanCandidate:
    return candidate_builder.build_executable_plan_candidate(
        seed=seed,
        raw_seed_draws=draws if draws is not None else [seed.to_bytes(4, "big")],
        receipt_context=copy.deepcopy(CONTEXT),
    )


def _serialized(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _relink(candidate: candidate_builder.ExecutablePlanCandidate,
            plan: dict[str, Any], receipt: dict[str, Any]) -> tuple[bytes, bytes]:
    """Recompute dependent digests so a negative checks semantic validation."""
    compact_schedule = json.dumps(
        plan["schedule"], separators=(",", ":"), ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    schedule_sha256 = hashlib.sha256(compact_schedule).hexdigest()
    plan["schedule_sha256"] = schedule_sha256
    plan["randomization"]["seed_provenance"]["schedule_sha256"] = schedule_sha256
    receipt["schedule_sha256"] = schedule_sha256
    plan_bytes = _serialized(plan)
    receipt["plan"]["sha256"] = hashlib.sha256(plan_bytes).hexdigest()
    receipt_bytes = _serialized(receipt)
    return plan_bytes, receipt_bytes


class CandidateConstructionTests(unittest.TestCase):
    def test_reference_seed_reproduces_the_pinned_36_row_draft_schedule(self) -> None:
        result = _candidate()
        draft = json.loads(
            (ROOT / "research/receiver-inference-002/e4-board-c-replication-draft-plan.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(result.plan["schedule"], draft["schedule"])
        self.assertEqual(result.schedule_sha256, draft["schedule_sha256"])
        self.assertEqual(len(result.plan["schedule"]), 36)

    def test_candidate_and_detached_receipt_are_explicitly_non_executable(self) -> None:
        result = _candidate()
        self.assertEqual(result.plan["draft_status"], "SEEDED_CANDIDATE_NOT_EXECUTABLE")
        self.assertEqual(result.plan["claim_class"], "SYNTHETIC_DRAFT_PLAN_CANDIDATE_NO_HARDWARE")
        self.assertIs(result.plan["physical_execution_permitted"], False)
        self.assertIs(result.plan["hardware_accessed"], False)
        self.assertIs(result.plan["radio_emission"], False)
        self.assertIs(result.receipt["physical_execution_permitted"], False)
        self.assertEqual(result.receipt["draw_origin"], "CALLER_SUPPLIED_BYTES; OS CSPRNG ORIGIN NOT PROVEN")

    def test_big_endian_raw_draw_is_linked_to_the_candidate(self) -> None:
        seed = 0x01020304
        result = _candidate(seed, [b"\x00\x00\x00\x00", bytes.fromhex("01020304")])
        provenance = result.plan["randomization"]["seed_provenance"]
        self.assertEqual(result.plan["seed"], seed)
        self.assertEqual(result.receipt["accepted_seed"], seed)
        self.assertEqual(result.receipt["raw_seed_draws_hex"], ["00000000", "01020304"])
        self.assertEqual(result.receipt["rejected_zero_draw_indexes"], [0])
        self.assertEqual(result.receipt["accepted_draw_index"], 1)
        self.assertEqual(provenance["accepted_seed"], seed)

    def test_repeated_generation_is_byte_for_byte_deterministic(self) -> None:
        first = _candidate(0x1234ABCD, [bytes.fromhex("1234abcd")])
        second = _candidate(0x1234ABCD, [bytes.fromhex("1234abcd")])
        self.assertEqual(first.plan_bytes, second.plan_bytes)
        self.assertEqual(first.receipt_bytes, second.receipt_bytes)
        self.assertEqual(first.plan_sha256, second.plan_sha256)
        self.assertEqual(first.receipt_sha256, second.receipt_sha256)

    def test_candidate_changes_are_limited_to_seeded_schedule_and_provenance(self) -> None:
        result = _candidate()
        draft = json.loads(
            (ROOT / "research/receiver-inference-002/e4-board-c-replication-draft-plan.json").read_text(
                encoding="utf-8"
            )
        )
        candidate_builder.validate_candidate_changes_only(draft, result.plan)
        bad = copy.deepcopy(result.plan)
        bad["fixed_protocol"]["receiver"] += "; changed"
        with self.assertRaisesRegex(candidate_builder.E4BoardCExecutablePlanError, "immutable"):
            candidate_builder.validate_candidate_changes_only(draft, bad)

    def test_builder_rejects_invalid_or_non_first_accepted_draws(self) -> None:
        invalid = (
            (0, [b"\x00\x00\x00\x00"]),
            (1, []),
            (1, [b"\x00\x00\x00"]),
            (1, [b"\x00\x00\x00\x00"]),
            (1, [b"\x00\x00\x00\x02", b"\x00\x00\x00\x01"]),
            (2, [b"\x00\x00\x00\x01", b"\x00\x00\x00\x02"]),
        )
        for seed, draws in invalid:
            with self.subTest(seed=seed, draws=draws):
                with self.assertRaises(candidate_builder.E4BoardCExecutablePlanError):
                    _candidate(seed, draws)

    def test_bad_draw_context_is_rejected(self) -> None:
        for context in (
            {},
            {**CONTEXT, "timestamp_utc": "2026-12-03T12:00:00+00:00"},
            {**CONTEXT, "host_runtime": {}},
            {**CONTEXT, "draw_tool": " "},
        ):
            with self.subTest(context=context):
                with self.assertRaises(candidate_builder.E4BoardCExecutablePlanError):
                    candidate_builder.build_executable_plan_candidate(
                        seed=20261204,
                        raw_seed_draws=[(20261204).to_bytes(4, "big")],
                        receipt_context=context,
                    )


class IndependentOracleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.candidate = _candidate()

    def test_independent_oracle_and_generator_receipt_check_pass(self) -> None:
        result = verify_candidate(
            self.candidate.plan,
            self.candidate.receipt,
            plan_bytes=self.candidate.plan_bytes,
            receipt_bytes=self.candidate.receipt_bytes,
        )
        candidate_builder.validate_pre_capture_candidate_receipt(
            self.candidate.plan,
            self.candidate.receipt,
            plan_bytes=self.candidate.plan_bytes,
        )
        self.assertEqual(result["result"], "PASS")
        self.assertFalse(result["csprng_origin_proven"])
        self.assertFalse(result["physical_execution_permitted"])
        self.assertEqual(result["schedule_rows"], 36)

    def test_generator_receipt_check_rejects_noncanonical_plan_bytes(self) -> None:
        with self.assertRaisesRegex(candidate_builder.E4BoardCExecutablePlanError, "canonical serialization"):
            candidate_builder.validate_pre_capture_candidate_receipt(
                self.candidate.plan,
                self.candidate.receipt,
                plan_bytes=self.candidate.plan_bytes + b" ",
            )

    def test_oracle_rejects_mutations_to_every_receipt_hash_binding(self) -> None:
        mutations = {
            "base draft canonical": lambda r: r["base_draft"].update(canonical_sha256="0" * 64),
            "base draft raw": lambda r: r["base_draft"].update(raw_sha256="0" * 64),
            "method source": lambda r: r["method"].update(sha256="0" * 64),
            "analysis manifest": lambda r: r.update(analysis_sha256="0" * 64),
            "analysis file": lambda r: r["analysis_sources"][0].update(sha256="0" * 64),
            "generator source": lambda r: r["generator"].update(sha256="0" * 64),
            "template source": lambda r: r["template"].update(sha256="0" * 64),
            "schedule": lambda r: r.update(schedule_sha256="0" * 64),
            "full plan": lambda r: r["plan"].update(sha256="0" * 64),
        }
        for label, mutate in mutations.items():
            with self.subTest(binding=label):
                receipt = copy.deepcopy(self.candidate.receipt)
                mutate(receipt)
                with self.assertRaises(CandidateVerificationError):
                    verify_candidate(self.candidate.plan, receipt)

    def test_oracle_rejects_seed_status_origin_and_permission_mutations(self) -> None:
        receipt_mutations = (
            lambda r: r.update(accepted_seed=r["accepted_seed"] + 1),
            lambda r: r.update(raw_seed_draws_hex=["00000000"]),
            lambda r: r.update(accepted_draw_index=1),
            lambda r: r.update(status="EXECUTABLE"),
            lambda r: r.update(draw_origin="OS CSPRNG verified"),
            lambda r: r.update(physical_execution_permitted=True),
            lambda r: r.update(timestamp_utc="2026-12-03T12:00:00+01:00"),
            lambda r: r.update(timestamp_utc="2026-02-30T12:00:00Z"),
        )
        for index, mutate in enumerate(receipt_mutations):
            with self.subTest(receipt_mutation=index):
                receipt = copy.deepcopy(self.candidate.receipt)
                mutate(receipt)
                with self.assertRaises(CandidateVerificationError):
                    verify_candidate(self.candidate.plan, receipt)

        plan_mutations = (
            lambda p: p.update(draft_status="EXECUTABLE"),
            lambda p: p.update(physical_execution_permitted=True),
            lambda p: p.update(hardware_accessed=True),
            lambda p: p.update(radio_emission=True),
            lambda p: p.update(seed=p["seed"] + 1),
            lambda p: p.update(schedule_sha256="0" * 64),
        )
        for index, mutate in enumerate(plan_mutations):
            with self.subTest(plan_mutation=index):
                plan = copy.deepcopy(self.candidate.plan)
                mutate(plan)
                with self.assertRaises(CandidateVerificationError):
                    verify_candidate(plan, self.candidate.receipt)

    def test_oracle_rejects_rehashed_schedule_and_immutable_protocol_tampering(self) -> None:
        row_mutations = {
            "pair order": lambda p: p["schedule"].__setitem__(slice(0, 2), list(reversed(p["schedule"][:2]))),
            "capture id": lambda p: p["schedule"][0].update(capture_id="wrong-id"),
            "role": lambda p: p["schedule"][0].update(role="source"),
            "profile": lambda p: p["schedule"][0].update(profile=2),
            "active frame": lambda p: p["schedule"][next(
                i for i, row in enumerate(p["schedule"]) if row["role"] == "active"
            )].update(expected_frame_hex="00"),
            "active-first": lambda p: p["schedule"][0].update(active_first=not p["schedule"][0]["active_first"]),
        }
        for label, mutate in row_mutations.items():
            with self.subTest(schedule_tampering=label):
                plan = copy.deepcopy(self.candidate.plan)
                receipt = copy.deepcopy(self.candidate.receipt)
                mutate(plan)
                plan_bytes, receipt_bytes = _relink(self.candidate, plan, receipt)
                with self.assertRaises(CandidateVerificationError):
                    verify_candidate(plan, receipt, plan_bytes=plan_bytes, receipt_bytes=receipt_bytes)

        immutable = copy.deepcopy(self.candidate.plan)
        immutable["fixed_protocol"]["receiver"] += "; altered"
        plan_bytes, receipt_bytes = _relink(self.candidate, immutable, copy.deepcopy(self.candidate.receipt))
        with self.assertRaisesRegex(CandidateVerificationError, "immutable"):
            verify_candidate(
                immutable,
                copy.deepcopy(self.candidate.receipt),
                plan_bytes=plan_bytes,
                receipt_bytes=receipt_bytes,
            )

    def test_oracle_checks_exact_serialized_plan_and_receipt_bytes(self) -> None:
        bad_plan_bytes = self.candidate.plan_bytes + b" "
        with self.assertRaisesRegex(CandidateVerificationError, "canonical candidate serialization"):
            verify_candidate(
                self.candidate.plan,
                self.candidate.receipt,
                plan_bytes=bad_plan_bytes,
                receipt_bytes=self.candidate.receipt_bytes,
            )
        bad_receipt_bytes = self.candidate.receipt_bytes + b" "
        with self.assertRaisesRegex(CandidateVerificationError, "canonical JSON serialization"):
            verify_candidate(
                self.candidate.plan,
                self.candidate.receipt,
                plan_bytes=self.candidate.plan_bytes,
                receipt_bytes=bad_receipt_bytes,
            )

    def test_standalone_oracle_cli_accepts_only_a_valid_synthetic_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            plan_path = Path(directory) / "candidate.json"
            receipt_path = Path(directory) / "receipt.json"
            plan_path.write_bytes(self.candidate.plan_bytes)
            receipt_path.write_bytes(self.candidate.receipt_bytes)
            completed = subprocess.run(
                [sys.executable, str(ROOT / "tests/e4_board_c_v2_executable_plan_oracle.py"),
                 "--plan", str(plan_path), "--receipt", str(receipt_path)],
                cwd=ROOT, check=False, capture_output=True, text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            self.assertEqual(json.loads(completed.stdout)["result"], "PASS")

    def test_standalone_oracle_cli_rejects_duplicate_json_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            plan_path = Path(directory) / "candidate.json"
            receipt_path = Path(directory) / "receipt.json"
            plan_path.write_text('{"schema":"bad","schema":"duplicate"}\n', encoding="utf-8")
            receipt_path.write_bytes(self.candidate.receipt_bytes)
            completed = subprocess.run(
                [sys.executable, str(ROOT / "tests/e4_board_c_v2_executable_plan_oracle.py"),
                 "--plan", str(plan_path), "--receipt", str(receipt_path)],
                cwd=ROOT, check=False, capture_output=True, text=True,
            )
            self.assertEqual(completed.returncode, 1)
            self.assertEqual(json.loads(completed.stdout)["result"], "FAIL")
            self.assertIn("duplicate JSON object key", completed.stdout)


if __name__ == "__main__":
    unittest.main()
