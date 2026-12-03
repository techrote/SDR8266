from __future__ import annotations

import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_gain_step_analysis import (  # noqa: E402
    ANALYSIS_SCHEMA,
    EXPECTED_PAYLOAD_BYTES,
    MANIFEST_SCHEMA,
    SCORED_LANE_CODES_PER_BANK,
    WORDS_PER_BANK,
    GainStepAnalysisError,
    analyze_manifest,
    analyze_raw32_gain_step,
)
from sdr8266.raw32_longcode_bank import CODE_BITS  # noqa: E402


def _plan() -> list[dict[str, object]]:
    rows = []
    for gain in (0, 1, 2):
        for state in ("source-off", "arm-only", "bounded-active"):
            for repetition in range(1, 5):
                rows.append({
                    "capture_id": f"g{gain}-{state}-{repetition}",
                    "gain_index": gain,
                    "state": state,
                })
    return rows


def _words(*, outside_at: tuple[int, int] | None = None,
           guard_outside: bool = False) -> list[int]:
    words = [0] * WORDS_PER_BANK
    if outside_at is not None:
        word_index, lane = outside_at
        value = 0x100  # bits 9 and 8 differ: outside signed-9 support.
        words[word_index] = value if lane == 0 else value << 10
    if guard_outside:
        words[31 * 64] = 0x200
    return words


def _words_for_row_code(bits: list[int]) -> list[int]:
    """Make non-clipping row RMS values that follow a supplied 31-chip code."""
    words = [0] * WORDS_PER_BANK
    for row, bit in enumerate(bits):
        amplitude = 192 if bit else 64
        start = row * 64
        words[start:start + 64] = [amplitude] * 64
    return words


def _payload_hash(words: list[int]) -> str:
    payload = b"".join(struct.pack("<I", word) for word in words)
    return hashlib.sha256(payload).hexdigest().upper()


def _records(endpoint_capture_ids: set[str] | None = None,
             *, control_endpoint_ids: set[str] | None = None,
             integrity_false: set[str] | None = None,
             source_ineligible: set[str] | None = None,
             associated_active_gains: set[int] | None = None,
             decoy_control_gains: set[int] | None = None) -> list[dict[str, object]]:
    endpoint_capture_ids = endpoint_capture_ids or set()
    control_endpoint_ids = control_endpoint_ids or set()
    integrity_false = integrity_false or set()
    source_ineligible = source_ineligible or set()
    associated_active_gains = associated_active_gains or set()
    decoy_control_gains = decoy_control_gains or set()
    rows = []
    for assignment in _plan():
        capture_id = str(assignment["capture_id"])
        gain = int(assignment["gain_index"])
        state = str(assignment["state"])
        if state == "bounded-active" and gain in associated_active_gains:
            words = _words_for_row_code([int(bit) for bit in CODE_BITS[:31]])
        elif state in {"source-off", "arm-only"} and gain in decoy_control_gains:
            words = _words_for_row_code([int(bit) for bit in CODE_BITS[:31]][::-1])
        else:
            words = _words()
        if capture_id in endpoint_capture_ids or capture_id in control_endpoint_ids:
            words[0] = (words[0] & ~0x3FF) | 0x100
        rows.append({
            **assignment,
            "words": words,
            "payload_sha256": _payload_hash(words),
            "integrity_pass": capture_id not in integrity_false,
            "source_event_eligible": capture_id not in source_ineligible,
        })
    return rows


class Raw32GainStepAnalysisTests(unittest.TestCase):
    def test_signed9_boundaries_are_in_range_and_guard_row_is_excluded(self):
        words = _words(guard_outside=True)
        # Both signed-9 boundary codes are represented in fixed data rows.
        words[0] = 0x0FF | (0x300 << 10)
        rows = _plan()
        records = _records()
        records[0]["words"] = words
        records[0]["payload_sha256"] = _payload_hash(words)

        result = analyze_raw32_gain_step(rows, records)

        self.assertEqual(result["schema"], ANALYSIS_SCHEMA)
        self.assertEqual(result["captures"][0]["lane_code_denominator"],
                         SCORED_LANE_CODES_PER_BANK)
        self.assertEqual(result["captures"][0]["outside_signed9_lane_code_count"], 0)

    def test_bit9_differing_from_bit8_is_counted_per_lane(self):
        words = [0] * WORDS_PER_BANK
        words[0] = 0x100 | (0x200 << 10)
        words[1] = 0x0FF | (0x300 << 10)
        # Also place a differing code in row 30 and one in excluded row 31.
        words[30 * 64 + 63] = 0x1FF
        words[31 * 64] = 0x200
        records = _records()
        records[0]["words"] = words
        records[0]["payload_sha256"] = _payload_hash(words)

        result = analyze_raw32_gain_step(_plan(), records)

        self.assertEqual(result["captures"][0]["outside_signed9_lane_code_count"], 3)
        self.assertEqual(result["captures"][0]["lane_a_outside_signed9_count"], 2)
        self.assertEqual(result["captures"][0]["lane_b_outside_signed9_count"], 1)

    def test_upper12_histograms_cover_full_capture_and_aggregate_by_gain_state(self):
        records = _records()
        words = records[0]["words"]
        self.assertIsInstance(words, list)
        words[0] = 0x003 << 20
        words[1] = 0x005 << 20
        # Upper-word diagnostics cover the full transported bank, including
        # row 31, even though that row remains excluded from fixed lane gates.
        words[31 * 64] = 0xABC << 20
        records[0]["payload_sha256"] = _payload_hash(words)

        result = analyze_raw32_gain_step(_plan(), records)

        capture = result["captures"][0]
        histogram = capture["upper12_word_histogram"]
        self.assertEqual(histogram["field"], "word >> 20")
        self.assertEqual(histogram["bit_positions_zero_based"], list(range(20, 32)))
        self.assertEqual(histogram["rows_zero_based_inclusive"], list(range(32)))
        self.assertTrue(histogram["guard_row_31_included"])
        self.assertEqual(histogram["word_count"], WORDS_PER_BANK)
        self.assertEqual(histogram["value_counts"], [
            {"value_hex": "0x000", "count": 2045},
            {"value_hex": "0x003", "count": 1},
            {"value_hex": "0x005", "count": 1},
            {"value_hex": "0xABC", "count": 1},
        ])
        self.assertEqual(sum(row["count"] for row in histogram["value_counts"]),
                         WORDS_PER_BANK)
        self.assertEqual(capture["outside_signed9_lane_code_count"], 0)

        aggregate = result["by_gain"]["0"]["states"]["source-off"]
        aggregate_histogram = aggregate["upper12_word_histogram"]
        self.assertEqual(aggregate_histogram["capture_count"], 4)
        self.assertEqual(aggregate_histogram["capture_ids"], [
            f"g0-source-off-{rep}" for rep in range(1, 5)
        ])
        self.assertEqual(aggregate_histogram["word_count"], 4 * WORDS_PER_BANK)
        self.assertEqual(aggregate_histogram["value_counts"], [
            {"value_hex": "0x000", "count": 4 * WORDS_PER_BANK - 3},
            {"value_hex": "0x003", "count": 1},
            {"value_hex": "0x005", "count": 1},
            {"value_hex": "0xABC", "count": 1},
        ])
        self.assertEqual(sum(row["count"] for row in aggregate_histogram["value_counts"]),
                         4 * WORDS_PER_BANK)

    def test_two_active_replicates_with_clean_controls_pass(self):
        active = {f"g1-bounded-active-{rep}" for rep in (1, 3)}
        result = analyze_raw32_gain_step(_plan(), _records(active))

        self.assertEqual(result["scientific_disposition"], "PASS")
        self.assertEqual(result["qualifying_gain_indices"], [1])
        self.assertEqual(result["outcome_reasons"], [
            "FIXED_ENDPOINT_RULE_WITH_CLEAN_GAIN0_BASELINE_SATISFIED",
        ])
        self.assertEqual(result["controlled_source_expansion"]["disposition"], "INCONCLUSIVE")

    def test_gain2_can_qualify_independently(self):
        active = {f"g2-bounded-active-{rep}" for rep in (2, 4)}
        result = analyze_raw32_gain_step(_plan(), _records(active))
        self.assertEqual(result["scientific_disposition"], "PASS")
        self.assertEqual(result["qualifying_gain_indices"], [2])

    def test_no_active_endpoints_is_inconclusive(self):
        result = analyze_raw32_gain_step(_plan(), _records())
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
        self.assertIn("NO_GAIN_1_OR_2_ENDPOINT_RULE_WITH_CLEAN_GAIN0_BASELINE",
                      result["outcome_reasons"])

    def test_only_one_active_capture_is_inconclusive(self):
        result = analyze_raw32_gain_step(
            _plan(), _records({"g1-bounded-active-2"}),
        )
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
        self.assertEqual(result["by_gain"]["1"]["active_captures_with_any_outside_code"], 1)

    def test_candidate_gain_matched_control_endpoint_makes_result_inconclusive(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-3"}
        result = analyze_raw32_gain_step(
            _plan(), _records(active, control_endpoint_ids={"g1-arm-only-1"}),
        )
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
        self.assertFalse(result["by_gain"]["1"]["fixed_rule_satisfied_for_candidate_gain"])
        self.assertIn("NO_GAIN_1_OR_2_ENDPOINT_RULE_WITH_CLEAN_GAIN0_BASELINE",
                      result["outcome_reasons"])

    def test_gain0_control_endpoint_contaminates_baseline_and_blocks_expansion(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-3"}
        result = analyze_raw32_gain_step(
            _plan(), _records(active, control_endpoint_ids={"g0-source-off-2"}),
        )
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
        self.assertEqual(result["qualifying_gain_indices"], [])
        self.assertEqual(result["gain0_control_outside_signed9_lane_code_count"], 1)
        self.assertFalse(result["gain0_controls_have_zero_outside_codes"])
        self.assertFalse(result["gain0_baseline"]["clean"])
        self.assertEqual(result["by_gain"]["0"]["matched_control_outside_code_count"], 1)
        self.assertEqual(result["by_gain"]["1"]["matched_control_outside_code_count"], 0)
        self.assertIn("GAIN0_CONTROL_BASELINE_CONTAMINATED",
                      result["outcome_reasons"])

    def test_gain0_active_baseline_endpoint_blocks_gain_dependent_expansion(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-2"}
        result = analyze_raw32_gain_step(
            _plan(), _records(active, control_endpoint_ids={"g0-bounded-active-4"}),
        )
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
        self.assertEqual(result["qualifying_gain_indices"], [])
        self.assertEqual(result["gain0_baseline"]["active_outside_signed9_lane_code_count"], 1)
        self.assertIn("GAIN0_ACTIVE_BASELINE_CONTAMINATED", result["outcome_reasons"])

    def test_candidate_gain_needs_all_eight_own_controls_clean(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-2"}
        result = analyze_raw32_gain_step(
            _plan(), _records(active, control_endpoint_ids={"g1-source-off-4"}),
        )
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
        self.assertEqual(result["by_gain"]["1"]["matched_control_outside_code_count"], 1)

    def test_failed_integrity_keeps_counts_but_blocks_positive(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-2"}
        result = analyze_raw32_gain_step(
            _plan(), _records(active, integrity_false={"g1-bounded-active-1"}),
        )
        self.assertEqual(result["analysis_result"], "PASS")
        self.assertEqual(result["acquisition_integrity_gate"], "FAIL")
        self.assertEqual(result["endpoint_rule_gain_indices"], [1])
        self.assertEqual(result["qualifying_gain_indices"], [])
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")

    def test_source_ineligibility_blocks_positive(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-2"}
        result = analyze_raw32_gain_step(
            _plan(), _records(active, source_ineligible={"g1-bounded-active-2"}),
        )
        self.assertEqual(result["source_event_eligibility_gate"], "FAIL")
        self.assertEqual(result["endpoint_rule_gain_indices"], [1])
        self.assertEqual(result["qualifying_gain_indices"], [])
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")

    def test_fixed_source_association_is_separate_from_endpoint_result(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-2"}
        result = analyze_raw32_gain_step(_plan(), _records(active))
        self.assertEqual(result["scientific_disposition"], "PASS")
        self.assertEqual(result["qualifying_gain_indices"], [1])
        self.assertEqual(result["source_association_gate_by_gain"]["1"]["result"], "FAIL")
        self.assertEqual(result["controlled_source_expansion"]["disposition"], "INCONCLUSIVE")
        self.assertEqual(result["controlled_source_expansion"]["qualifying_gain_indices"], [])

    def test_fully_qualifying_controlled_source_gain_requires_both_independent_screens(self):
        active = {f"g1-bounded-active-{rep}" for rep in (1, 3)}
        result = analyze_raw32_gain_step(
            _plan(),
            _records(
                active,
                associated_active_gains={0, 1, 2},
                decoy_control_gains={0, 1, 2},
            ),
        )
        self.assertEqual(result["scientific_disposition"], "PASS")
        self.assertEqual(result["source_association_gate_by_gain"]["1"]["result"], "PASS")
        self.assertEqual(result["controlled_source_expansion"]["disposition"], "PASS")
        self.assertEqual(result["controlled_source_expansion"]["qualifying_gain_indices"], [1])
        self.assertTrue(result["captures"][0]["source_association"]["alignment_search"] is False)
        self.assertEqual(result["captures"][0]["source_association"]["threshold"], 0.80)

    def test_control_endpoint_at_another_gain_blocks_both_positive_dispositions(self):
        active = {"g1-bounded-active-1", "g1-bounded-active-2"}
        result = analyze_raw32_gain_step(
            _plan(),
            _records(
                active,
                control_endpoint_ids={"g2-source-off-1"},
                associated_active_gains={1},
                decoy_control_gains={1},
            ),
        )

        # The same-gain candidate pattern remains diagnostic, but the full fixed
        # rule and both positive dispositions require global control cleanliness.
        self.assertTrue(result["by_gain"]["1"]["local_candidate_pattern_satisfied"])
        self.assertFalse(result["by_gain"]["1"]["fixed_rule_satisfied_for_candidate_gain"])
        self.assertEqual(result["by_gain"]["1"]["matched_control_outside_code_count"], 0)
        self.assertFalse(result["all_controls_have_zero_outside_codes_across_all_gains"])
        self.assertEqual(result["candidate_pattern_gain_indices"], [1])
        self.assertEqual(result["endpoint_rule_gain_indices"], [])
        self.assertEqual(result["qualifying_gain_indices"], [])
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
        self.assertEqual(result["source_association_gate_by_gain"]["1"]["result"], "PASS")
        self.assertEqual(result["controlled_source_expansion"]["disposition"], "INCONCLUSIVE")
        self.assertEqual(
            result["controlled_source_expansion"]["local_endpoint_pattern_and_association_gain_indices"],
            [1],
        )
        self.assertEqual(
            result["controlled_source_expansion"]["endpoint_rule_and_association_gain_indices"],
            [],
        )
        self.assertEqual(result["controlled_source_expansion"]["qualifying_gain_indices"], [])
        self.assertIn("CONTROL_ENDPOINTS_PRESENT_ACROSS_GAINS", result["outcome_reasons"])
        self.assertIn("CONTROL_ENDPOINTS_PRESENT_ACROSS_GAINS",
                      result["controlled_source_expansion"]["result_reasons"])

    def test_payload_hash_mismatch_is_rejected(self):
        records = _records()
        records[0]["payload_sha256"] = "0" * 64
        with self.assertRaisesRegex(GainStepAnalysisError, "SHA-256 differs"):
            analyze_raw32_gain_step(_plan(), records)

    def test_missing_plan_assignment_is_rejected(self):
        plan = _plan()
        plan.pop()
        with self.assertRaisesRegex(GainStepAnalysisError, "exactly 36"):
            analyze_raw32_gain_step(plan, _records())

    def test_duplicate_plan_cell_capture_id_is_rejected(self):
        plan = _plan()
        plan[-1]["capture_id"] = plan[-2]["capture_id"]
        with self.assertRaisesRegex(GainStepAnalysisError, "duplicate capture_id"):
            analyze_raw32_gain_step(plan, _records())

    def test_incomplete_or_duplicate_cell_is_rejected(self):
        plan = _plan()
        plan[-1]["state"] = "source-off"
        with self.assertRaisesRegex(GainStepAnalysisError, "must contain exactly four"):
            analyze_raw32_gain_step(plan, _records())

    def test_missing_capture_record_is_rejected(self):
        records = _records()
        records.pop()
        with self.assertRaisesRegex(GainStepAnalysisError, "exactly 36"):
            analyze_raw32_gain_step(_plan(), records)

    def test_record_condition_must_match_frozen_plan(self):
        records = _records()
        records[0]["gain_index"] = 2
        with self.assertRaisesRegex(GainStepAnalysisError, "condition differs"):
            analyze_raw32_gain_step(_plan(), records)

    def test_manifest_loads_and_hash_binds_raw_little_endian_payloads(self):
        plan = _plan()
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            captures = []
            payload = bytes(EXPECTED_PAYLOAD_BYTES)
            digest = hashlib.sha256(payload).hexdigest().upper()
            for assignment in plan:
                filename = f"{assignment['capture_id']}.raw32"
                (base / filename).write_bytes(payload)
                captures.append({
                    **assignment,
                    "payload_file": filename,
                    "payload_sha256": digest,
                    "integrity_pass": True,
                    "source_event_eligible": True,
                })
            manifest = {
                "schema": MANIFEST_SCHEMA,
                "plan": {"assignments": plan},
                # Runner output order may differ from the preregistered plan.
                "captures": list(reversed(captures)),
            }
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")

            result = analyze_manifest(path)

            self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")
            self.assertEqual(result["capture_count"], 36)
            self.assertEqual(result["captures"][0]["payload_sha256"], digest)
            self.assertEqual(result["captures"][0]["capture_id"], plan[0]["capture_id"])
            self.assertEqual(result["captures"][0]["payload_file"],
                             f"{plan[0]['capture_id']}.raw32")

    def test_manifest_rejects_payload_path_escape(self):
        plan = _plan()
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            captures = []
            for assignment in plan:
                captures.append({
                    **assignment,
                    "payload_file": "../escape.raw32",
                    "payload_sha256": "0" * 64,
                    "integrity_pass": True,
                    "source_event_eligible": True,
                })
            path = base / "manifest.json"
            path.write_text(json.dumps({
                "schema": MANIFEST_SCHEMA,
                "plan": {"assignments": plan},
                "captures": captures,
            }), encoding="utf-8")
            with self.assertRaisesRegex(GainStepAnalysisError, "escapes"):
                analyze_manifest(path)

    def test_cli_help_documents_manifest_contract(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "analyze_raw32_gain_step.py"), "--help"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("integrity_pass", completed.stdout)
        self.assertIn("source_event_eligible", completed.stdout)
        self.assertIn("bounded-active", completed.stdout)
        self.assertIn("zero outside codes in all 24 controls", completed.stdout)
        self.assertIn("all 36 integrity/source-event gates", completed.stdout)


if __name__ == "__main__":
    unittest.main()
