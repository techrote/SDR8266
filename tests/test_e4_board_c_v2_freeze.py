"""Offline Board C v2 seed-gate and frozen-plan bundle tests.

All seed bytes in these tests are injected or supplied by a mocked
``os.urandom`` call.  No real random draw, serial access, hardware operation,
or file write outside unittest temporary fixtures occurs.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_freeze as freeze


DRAW_CONTEXT = {
    "draw_tool": "unit-test os.urandom seam",
    "timestamp_utc": "2026-12-03T18:00:00Z",
    "host_runtime": {"os": "synthetic-test", "python": "unittest"},
}


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _source_bytes() -> tuple[bytes, bytes, bytes, bytes, dict[str, bytes]]:
    draft = (ROOT / freeze.DRAFT_PATH).read_bytes()
    method = (ROOT / freeze.METHOD_PATH).read_bytes()
    generator = (ROOT / freeze.GENERATOR_PATH).read_bytes()
    template = (ROOT / freeze.TEMPLATE_PATH).read_bytes()
    analysis = {path: (ROOT / path).read_bytes() for path in freeze.ANALYSIS_SOURCE_PATHS}
    return draft, method, generator, template, analysis


def _review_receipt() -> dict[str, Any]:
    draft, method, generator, template, analysis = _source_bytes()
    supplied = {
        freeze.DRAFT_PATH: draft,
        freeze.METHOD_PATH: method,
        freeze.GENERATOR_PATH: generator,
        freeze.TEMPLATE_PATH: template,
        **analysis,
    }
    identities = []
    for path in freeze.REQUIRED_REVIEW_SOURCE_PATHS:
        if path in supplied:
            raw = supplied[path]
        else:
            try:
                raw = (ROOT / path).read_bytes()
            except OSError:
                # The live adapter is being developed in parallel.  A real
                # review cannot use this fixture digest; the adapter will
                # rehash every path before any physical operation.
                raw = ("unit-test-only:" + path).encode("utf-8")
        identities.append({"path": path, "sha256": freeze._source_sha256(path, raw)})
    return {
        "schema": freeze.TOOLCHAIN_REVIEW_SCHEMA,
        "status": "PASS",
        "toolchain_qualified": True,
        "session_ready": True,
        "review_id": "synthetic-test-review-001",
        "reviewer": "unit-test fixture",
        "reviewed_at_utc": "2026-12-03T17:59:00Z",
        "required_source_identities": identities,
        "fixture_only": True,
    }


def _validated_bundle(draws: list[bytes] | None = None) -> freeze.ValidatedFrozenPlan:
    values = list(draws or [bytes.fromhex("01020304")])
    with patch.object(freeze.os, "urandom", side_effect=values) as os_draw:
        result = freeze.freeze_board_c_v2_plan(
            qualification_receipt=_review_receipt(),
            draw_context=copy.deepcopy(DRAW_CONTEXT),
        )
    assert os_draw.call_count == len(values)
    assert isinstance(result, freeze.ValidatedFrozenPlan)
    return result


def _relink_plan_and_receipt(
    plan: dict[str, Any], receipt: dict[str, Any],
) -> tuple[bytes, bytes]:
    plan_bytes = _json_bytes(plan)
    plan_hash = hashlib.sha256(plan_bytes).hexdigest()
    receipt["candidate_plan"] = {
        "path": freeze.DEFAULT_PLAN_OUTPUT_PATH,
        "schema": freeze.FROZEN_PLAN_SCHEMA,
        "sha256": plan_hash,
        "byte_length": len(plan_bytes),
    }
    receipt["candidate_plan_sha256"] = plan_hash
    return plan_bytes, _json_bytes(receipt)


class FreezeGateTests(unittest.TestCase):
    def test_receiver_inference_workflow_is_in_the_review_inventory(self) -> None:
        self.assertEqual(
            freeze.REVIEW_QUALIFICATION_PATHS,
            (".github/workflows/receiver-inference.yml",),
        )
        self.assertIn(
            ".github/workflows/receiver-inference.yml",
            freeze.REQUIRED_REVIEW_SOURCE_PATHS,
        )

    def test_canonical_text_hash_normalizes_crlf_to_lf(self) -> None:
        lf = b"alpha\nbeta\n"
        crlf = b"alpha\r\nbeta\r\n"
        expected = hashlib.sha256(lf).hexdigest()
        self.assertEqual(freeze._canonical_text_sha256(lf), expected)
        self.assertEqual(freeze._canonical_text_sha256(crlf), expected)

    def test_registered_inventory_canonicalizes_every_text_path_but_not_firmware(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in freeze.REQUIRED_REVIEW_SOURCE_PATHS:
                target = root.joinpath(*relative.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                if relative in freeze.BINARY_REVIEW_SOURCE_PATHS:
                    target.write_bytes(b"firmware\r\nbytes")
                else:
                    target.write_bytes(b"text\r\nsource\r\n")
            crlf_map = freeze._current_required_source_identity_map(root)
            for relative in freeze.REQUIRED_REVIEW_SOURCE_PATHS:
                target = root.joinpath(*relative.split("/"))
                if relative not in freeze.BINARY_REVIEW_SOURCE_PATHS:
                    target.write_bytes(b"text\nsource\n")
            lf_map = freeze._current_required_source_identity_map(root)
            self.assertEqual(lf_map, crlf_map)

            binary = next(iter(sorted(freeze.BINARY_REVIEW_SOURCE_PATHS)))
            target = root.joinpath(*binary.split("/"))
            target.write_bytes(b"firmware\nbytes")
            changed_map = freeze._current_required_source_identity_map(root)
            self.assertNotEqual(changed_map[binary], crlf_map[binary])
            self.assertNotEqual(changed_map, crlf_map)

    def test_review_inventory_closes_over_capture_state_runtime_and_pinned_images(self) -> None:
        from sdr8266 import e4_board_c_v2_live as live

        required = set(freeze.REQUIRED_REVIEW_SOURCE_PATHS)
        self.assertEqual(required, set(live._REQUIRED_REVIEWED_SOURCES))
        self.assertIn(freeze.BUNDLE_FINALIZER_PATH, required)
        self.assertEqual(freeze.PHYSICAL_REPLAY_PATH, "python/sdr8266/e4_board_c_v2_physical_replay.py")
        expected = {
            freeze.CAPTURE_PATH,
            freeze.BUNDLE_FINALIZER_PATH,
            freeze.STATE_RECEIPT_PATH,
            freeze.CAPTURE_REPLAY_ORACLE_PATH,
            "python/sdr8266/rawburst_capture.py",
            "python/sdr8266/rxwire.py",
            "python/sdr8266/txcontrol.py",
            "python/sdr8266/serialbench.py",
            "tests/test_e4_board_c_v2_capture.py",
            "tests/test_e4_board_c_v2_state.py",
            "tests/test_e4_board_c_v2_physical_replay.py",
            *freeze.REVIEW_FIRMWARE_PATHS,
        }
        self.assertTrue(expected.issubset(required))
        missing = sorted(path for path in required if not (ROOT / path).is_file())
        self.assertEqual(missing, [])

    def test_review_gate_precedes_any_seed_draw(self) -> None:
        review = _review_receipt()
        review["session_ready"] = False
        calls: list[int] = []

        def drawer(size: int) -> bytes:
            calls.append(size)
            return bytes.fromhex("01020304")

        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "session_ready=true"):
            freeze.freeze_board_c_v2_plan(
                qualification_receipt=review,
                draw_context=copy.deepcopy(DRAW_CONTEXT),
                seed_bytes_drawer=drawer,
            )
        self.assertEqual(calls, [])

    def test_stale_required_source_hash_fails_before_drawing(self) -> None:
        review = _review_receipt()
        next(item for item in review["required_source_identities"]
             if item["path"] == freeze.METHOD_PATH)["sha256"] = "0" * 64
        calls: list[int] = []

        def drawer(size: int) -> bytes:
            calls.append(size)
            return bytes.fromhex("01020304")

        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "review receipt hash does not match current source bytes"):
            freeze.freeze_board_c_v2_plan(
                qualification_receipt=review,
                draw_context=copy.deepcopy(DRAW_CONTEXT),
                seed_bytes_drawer=drawer,
            )
        self.assertEqual(calls, [])

    def test_stale_operational_source_hash_fails_before_drawing(self) -> None:
        review = _review_receipt()
        next(item for item in review["required_source_identities"]
             if item["path"] == freeze.LIVE_CONTROLLER_PATH)["sha256"] = "0" * 64
        calls: list[int] = []

        def drawer(size: int) -> bytes:
            calls.append(size)
            return bytes.fromhex("01020304")

        with self.assertRaisesRegex(
            freeze.E4BoardCV2FreezeError,
            "review receipt hash does not match current source bytes",
        ):
            freeze.freeze_board_c_v2_plan(
                qualification_receipt=review,
                draw_context=copy.deepcopy(DRAW_CONTEXT),
                seed_bytes_drawer=drawer,
            )
        self.assertEqual(calls, [])

    def test_review_source_inventory_must_be_exact(self) -> None:
        review = _review_receipt()
        review["required_source_identities"].pop()
        calls: list[int] = []

        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "complete registered source inventory"):
            freeze.freeze_board_c_v2_plan(
                qualification_receipt=review,
                draw_context=copy.deepcopy(DRAW_CONTEXT),
                seed_bytes_drawer=lambda size: calls.append(size) or bytes.fromhex("01020304"),
            )
        self.assertEqual(calls, [])

    def test_invalid_draw_context_fails_before_seed_draw(self) -> None:
        calls: list[int] = []
        bad_context = {**DRAW_CONTEXT, "timestamp_utc": "2026-12-03T18:00:00+00:00"}
        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "ending in Z"):
            freeze.freeze_board_c_v2_plan(
                qualification_receipt=_review_receipt(),
                draw_context=bad_context,
                seed_bytes_drawer=lambda size: calls.append(size) or bytes.fromhex("01020304"),
            )
        self.assertEqual(calls, [])


class SeedDrawTests(unittest.TestCase):
    def test_host_draw_rejects_zero_then_records_first_nonzero_big_endian(self) -> None:
        result = _validated_bundle([b"\x00\x00\x00\x00", bytes.fromhex("01020304")])
        self.assertEqual(result.seed, 0x01020304)
        self.assertEqual(result.plan["execution_seed_provenance"]["status"], freeze.SEED_STATUS)
        self.assertEqual(result.seed_receipt["raw_seed_draws_hex"], ["00000000", "01020304"])
        self.assertEqual(result.seed_receipt["rejected_zero_draw_indexes"], [0])
        self.assertEqual(result.seed_receipt["accepted_draw_index"], 1)
        self.assertEqual(result.seed_receipt["draw_api"], "os.urandom(4)")
        self.assertIs(result.seed_receipt["test_fixture_only"], False)

    def test_injected_drawer_is_explicitly_test_only(self) -> None:
        values = iter([b"\x00\x00\x00\x00", bytes.fromhex("1234abcd")])
        calls: list[int] = []

        def drawer(size: int) -> bytes:
            calls.append(size)
            return next(values)

        result = freeze.freeze_board_c_v2_plan(
            qualification_receipt=_review_receipt(),
            draw_context=copy.deepcopy(DRAW_CONTEXT),
            seed_bytes_drawer=drawer,
        )
        self.assertIsInstance(result, freeze.FrozenPlanBundle)
        self.assertNotIsInstance(result, freeze.ValidatedFrozenPlan)
        self.assertTrue(result.test_fixture_only)
        self.assertEqual(calls, [4, 4])
        self.assertEqual(result.seed, 0x1234ABCD)
        self.assertEqual(result.seed_receipt["draw_origin"], "TEST_INJECTED_DRAWER")
        self.assertEqual(result.seed_receipt["raw_seed_draws_hex"], ["00000000", "1234abcd"])

        draft, method, generator, template, analysis = _source_bytes()
        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "hardware-inert CSPRNG freeze scope"):
            freeze.validate_frozen_plan_bundle(
                result.plan_bytes,
                result.seed_receipt_bytes,
                draft_bytes=draft,
                method_bytes=method,
                generator_bytes=generator,
                template_bytes=template,
                analysis_source_bytes=analysis,
            )

    def test_zero_exhaustion_is_bounded_and_preserves_rejected_draws(self) -> None:
        calls: list[int] = []

        def zeros(size: int) -> bytes:
            calls.append(size)
            return b"\x00\x00\x00\x00"

        with self.assertRaises(freeze.E4BoardCV2SeedDrawError) as caught:
            freeze.freeze_board_c_v2_plan(
                qualification_receipt=_review_receipt(),
                draw_context=copy.deepcopy(DRAW_CONTEXT),
                seed_bytes_drawer=zeros,
            )
        self.assertEqual(len(calls), freeze.MAX_SEED_DRAW_ATTEMPTS)
        self.assertEqual(len(caught.exception.raw_seed_draws_hex), freeze.MAX_SEED_DRAW_ATTEMPTS)
        self.assertTrue(all(value == "00000000" for value in caught.exception.raw_seed_draws_hex))

    def test_wrong_draw_size_fails_without_reusing_or_modifying_bytes(self) -> None:
        with self.assertRaisesRegex(freeze.E4BoardCV2SeedDrawError, "exactly four") as caught:
            freeze.freeze_board_c_v2_plan(
                qualification_receipt=_review_receipt(),
                draw_context=copy.deepcopy(DRAW_CONTEXT),
                seed_bytes_drawer=lambda size: b"\x01\x02\x03",
            )
        self.assertEqual(caught.exception.raw_seed_draws_hex, ("010203",))


class FrozenBundleValidationTests(unittest.TestCase):
    def test_frozen_plan_is_canonical_and_accepted_by_both_plan_admissions(self) -> None:
        result = _validated_bundle([bytes.fromhex("1234abcd")])
        draft, method, generator, template, analysis = _source_bytes()
        self.assertEqual(result.plan["schema"], freeze.FROZEN_PLAN_SCHEMA)
        self.assertEqual(result.plan["claim_class"], freeze.FROZEN_PLAN_CLAIM_CLASS)
        self.assertEqual(result.plan["draft_status"], freeze.FROZEN_PLAN_STATUS)
        self.assertEqual(result.plan["execution_seed_provenance"]["status"], freeze.SEED_STATUS)
        self.assertEqual(len(result.plan["schedule"]), 36)
        self.assertEqual(result.plan_sha256, hashlib.sha256(result.plan_bytes).hexdigest())
        self.assertEqual(result.seed_receipt_sha256, hashlib.sha256(result.seed_receipt_bytes).hexdigest())

        replayed = freeze.validate_frozen_plan_bundle(
            result.plan_bytes,
            result.seed_receipt_bytes,
            draft_bytes=draft,
            method_bytes=method,
            generator_bytes=generator,
            template_bytes=template,
            analysis_source_bytes=analysis,
        )
        self.assertEqual(replayed.plan_sha256, result.plan_sha256)
        self.assertEqual(replayed.seed_receipt_sha256, result.seed_receipt_sha256)
        self.assertEqual(replayed.schedule_sha256, result.schedule_sha256)
        self.assertEqual(replayed.seed, result.seed)
        self.assertEqual(len(replayed.required_source_identities), len(freeze.REQUIRED_REVIEW_SOURCE_PATHS))

    def test_validator_rejects_any_immutable_protocol_mutation(self) -> None:
        result = _validated_bundle()
        plan = copy.deepcopy(dict(result.plan))
        receipt = copy.deepcopy(dict(result.seed_receipt))
        plan["fixed_protocol"]["source"] += "; changed after freeze"
        plan_bytes, receipt_bytes = _relink_plan_and_receipt(plan, receipt)
        draft, method, generator, template, analysis = _source_bytes()
        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "immutable draft field"):
            freeze.validate_frozen_plan_bundle(
                plan_bytes,
                receipt_bytes,
                draft_bytes=draft,
                method_bytes=method,
                generator_bytes=generator,
                template_bytes=template,
                analysis_source_bytes=analysis,
            )

    def test_validator_reconstructs_schedule_instead_of_trusting_rehashed_rows(self) -> None:
        result = _validated_bundle()
        plan = copy.deepcopy(dict(result.plan))
        receipt = copy.deepcopy(dict(result.seed_receipt))
        plan["schedule"][0]["profile"] = (plan["schedule"][0]["profile"] + 1) % 3
        plan["schedule_sha256"] = freeze._compact_json_sha256(plan["schedule"])
        plan["frozen_inputs"]["schedule_sha256"] = plan["schedule_sha256"]
        plan["execution_seed_provenance"]["schedule_sha256"] = plan["schedule_sha256"]
        plan["randomization"]["seed_provenance"]["schedule_sha256"] = plan["schedule_sha256"]
        receipt["schedule"]["rows"] = copy.deepcopy(plan["schedule"])
        receipt["schedule"]["sha256"] = plan["schedule_sha256"]
        receipt["frozen_inputs"] = copy.deepcopy(plan["frozen_inputs"])
        plan_bytes, receipt_bytes = _relink_plan_and_receipt(plan, receipt)
        draft, method, generator, template, analysis = _source_bytes()
        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "registered generator"):
            freeze.validate_frozen_plan_bundle(
                plan_bytes,
                receipt_bytes,
                draft_bytes=draft,
                method_bytes=method,
                generator_bytes=generator,
                template_bytes=template,
                analysis_source_bytes=analysis,
            )

    def test_validator_rejects_noncanonical_plan_bytes(self) -> None:
        result = _validated_bundle()
        draft, method, generator, template, analysis = _source_bytes()
        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "canonical executable-plan"):
            freeze.validate_frozen_plan_bundle(
                result.plan_bytes + b" ",
                result.seed_receipt_bytes,
                draft_bytes=draft,
                method_bytes=method,
                generator_bytes=generator,
                template_bytes=template,
                analysis_source_bytes=analysis,
            )

    def test_validator_rejects_analysis_byte_changes(self) -> None:
        result = _validated_bundle()
        draft, method, generator, template, analysis = _source_bytes()
        changed = dict(analysis)
        key = freeze.PRIMARY_NODE_ANALYSIS_PATH
        changed[key] = changed[key] + b"\n"
        with self.assertRaisesRegex(freeze.E4BoardCV2FreezeError, "hash does not match supplied source bytes"):
            freeze.validate_frozen_plan_bundle(
                result.plan_bytes,
                result.seed_receipt_bytes,
                draft_bytes=draft,
                method_bytes=method,
                generator_bytes=generator,
                template_bytes=template,
                analysis_source_bytes=changed,
            )


if __name__ == "__main__":
    unittest.main()
