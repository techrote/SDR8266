from __future__ import annotations

import hashlib
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_gain_step_analysis import analyze_raw32_gain_step  # noqa: E402
from verify_raw32_gain_step import (  # noqa: E402
    REFERENCE_CODE_BITS,
    VerificationError,
    _compare_scientific_reference,
    _reference_gain_step_science,
)


def _assignments() -> list[dict[str, object]]:
    return [
        {"capture_id": f"g{gain}-{state}-{rep}",
         "gain_index": gain, "state": state}
        for gain in (0, 1, 2)
        for state in ("source-off", "arm-only", "bounded-active")
        for rep in range(1, 5)
    ]


def _payload(row_bits: str | None = None,
             outside: bool = False) -> bytes:
    words: list[int] = []
    for row in range(32):
        if row_bits is None or row >= 31:
            amplitude = 64
        else:
            amplitude = 192 if row_bits[row] == "1" else 64
        words.extend([amplitude] * 64)
    if outside:
        words[0] = 0x100
    return b"".join(struct.pack("<I", word) for word in words)


def _case(*, endpoint_ids: set[str] | None = None,
          correlated_active_gains: set[int] | None = None,
          inverse_active_gains: set[int] | None = None,
          correlated_control_gains: set[int] | None = None,
          decoy_control_gains: set[int] | None = None,
          integrity_false: set[str] | None = None) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    endpoint_ids = endpoint_ids or set()
    correlated_active_gains = correlated_active_gains or set()
    inverse_active_gains = inverse_active_gains or set()
    correlated_control_gains = correlated_control_gains or set()
    decoy_control_gains = decoy_control_gains or set()
    integrity_false = integrity_false or set()
    assignments = _assignments()
    captures = []
    for assignment in assignments:
        capture_id = str(assignment["capture_id"])
        gain = int(assignment["gain_index"])
        state = str(assignment["state"])
        row_bits = None
        if state == "bounded-active" and gain in correlated_active_gains:
            row_bits = REFERENCE_CODE_BITS
        elif state == "bounded-active" and gain in inverse_active_gains:
            row_bits = "".join("0" if bit == "1" else "1" for bit in REFERENCE_CODE_BITS)
        elif state in {"source-off", "arm-only"} and gain in correlated_control_gains:
            row_bits = REFERENCE_CODE_BITS
        elif state in {"source-off", "arm-only"} and gain in decoy_control_gains:
            row_bits = REFERENCE_CODE_BITS[::-1]
        payload = _payload(row_bits, outside=capture_id in endpoint_ids)
        captures.append({
            **assignment,
            "payload_bytes": payload,
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "integrity_pass": capture_id not in integrity_false,
            "source_event_eligible": True,
        })
    return assignments, captures


def _compare_with_primary(assignments: list[dict[str, object]],
                          captures: list[dict[str, object]],
                          reference: dict[str, object]) -> None:
    primary_rows = []
    for row in captures:
        payload = row["payload_bytes"]
        assert isinstance(payload, bytes)
        words = [word[0] for word in struct.iter_unpack("<I", payload)]
        primary_rows.append({
            **{key: row[key] for key in ("capture_id", "gain_index", "state")},
            "words": words,
            "payload_sha256": row["payload_sha256"],
            "integrity_pass": row["integrity_pass"],
            "source_event_eligible": row["source_event_eligible"],
        })
    primary = analyze_raw32_gain_step(assignments, primary_rows)
    for key in ("scientific_disposition", "candidate_pattern_gain_indices",
                "endpoint_rule_gain_indices", "qualifying_gain_indices",
                "gain0_baseline", "source_association_gate_by_gain",
                "source_association_qualifying_gain_indices",
                "controlled_source_expansion", "outcome_reasons", "by_gain"):
        if key in {"source_association_gate_by_gain"}:
            # Float values are compared below with a small numeric tolerance.
            for gain in ("0", "1", "2"):
                expected_gate = primary[key][gain]
                actual_gate = reference[key][gain]
                for score_key in ("active_scores_absolute_correlation",
                                  "control_scores_absolute_correlation"):
                    for expected, actual in zip(expected_gate[score_key],
                                                actual_gate[score_key]):
                        if expected is None:
                            assert actual is None
                        else:
                            assert actual is not None
                            assert abs(expected - actual) < 1e-12
                for field in expected_gate:
                    if field not in {"active_scores_absolute_correlation",
                                     "control_scores_absolute_correlation"}:
                        assert expected_gate[field] == actual_gate[field]
        else:
            assert primary[key] == reference[key]
    primary_capture_by_id = {row["capture_id"]: row for row in primary["captures"]}
    reference_capture_by_id = {row["capture_id"]: row for row in reference["captures"]}
    for capture_id, expected in primary_capture_by_id.items():
        actual = reference_capture_by_id[capture_id]
        for key in ("outside_signed9_lane_code_count", "lane_a_outside_signed9_count",
                    "lane_b_outside_signed9_count", "upper12_word_histogram"):
            assert expected[key] == actual[key]
        expected_score = expected["source_association"]
        actual_score = actual["source_association"]
        for key in ("signed_correlation", "absolute_correlation"):
            if expected_score[key] is None:
                assert actual_score[key] is None
            else:
                assert actual_score[key] is not None
                assert abs(expected_score[key] - actual_score[key]) < 1e-12


class Raw32GainStepVerifierReferenceTests(unittest.TestCase):
    def test_upper12_histogram_is_independently_replayed_and_tampering_is_rejected(self):
        assignments, captures = _case()
        # Put distinct opaque upper-word values in ordinary data and the guard
        # row. The fixed signed-lane discriminator must remain untouched.
        first = captures[0]
        payload = bytearray(first["payload_bytes"])
        struct.pack_into("<I", payload, 0, 0x003 << 20)
        struct.pack_into("<I", payload, 4, 0x005 << 20)
        struct.pack_into("<I", payload, 31 * 64 * 4, 0xABC << 20)
        first["payload_bytes"] = bytes(payload)
        first["payload_sha256"] = hashlib.sha256(payload).hexdigest().upper()

        reference = _reference_gain_step_science(assignments, captures)
        histogram = reference["captures"][0]["upper12_word_histogram"]
        self.assertEqual(histogram["word_count"], 2048)
        self.assertTrue(histogram["guard_row_31_included"])
        self.assertEqual(histogram["value_counts"], [
            {"value_hex": "0x000", "count": 2045},
            {"value_hex": "0x003", "count": 1},
            {"value_hex": "0x005", "count": 1},
            {"value_hex": "0xABC", "count": 1},
        ])
        control_cell = reference["by_gain"]["0"]["states"]["source-off"]
        self.assertEqual(control_cell["upper12_word_histogram"]["word_count"], 8192)
        self.assertEqual(sum(row["count"] for row in
                             control_cell["upper12_word_histogram"]["value_counts"]), 8192)
        self.assertEqual(reference["captures"][0]["outside_signed9_lane_code_count"], 0)
        _compare_with_primary(assignments, captures, reference)

        primary_rows = []
        for row in captures:
            words = [word[0] for word in struct.iter_unpack("<I", row["payload_bytes"])]
            primary_rows.append({
                **{key: row[key] for key in ("capture_id", "gain_index", "state")},
                "words": words,
                "payload_sha256": row["payload_sha256"],
                "integrity_pass": row["integrity_pass"],
                "source_event_eligible": row["source_event_eligible"],
            })
        primary = analyze_raw32_gain_step(assignments, primary_rows)
        with tempfile.TemporaryDirectory() as temporary:
            manifest_path = Path(temporary) / "analysis-manifest.json"
            manifest_path.write_bytes(b"hash-bound synthetic manifest")
            primary["input_manifest"] = {
                "file": manifest_path.name,
                "sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest().upper(),
                "payload_directory": ".",
            }
            _compare_scientific_reference(primary, reference, manifest_path)

            primary["captures"][0]["upper12_word_histogram"]["value_counts"][0]["count"] += 1
            with self.assertRaisesRegex(VerificationError,
                                        "differs from independent reference"):
                _compare_scientific_reference(primary, reference, manifest_path)

    def test_two_active_endpoints_qualify_only_with_clean_candidate_controls_and_gain0(self):
        endpoints = {"g1-bounded-active-1", "g1-bounded-active-3"}
        assignments, captures = _case(endpoint_ids=endpoints)
        reference = _reference_gain_step_science(assignments, captures)
        self.assertEqual(reference["scientific_disposition"], "PASS")
        self.assertEqual(reference["qualifying_gain_indices"], [1])
        self.assertEqual(reference["controlled_source_expansion"]["disposition"],
                         "INCONCLUSIVE")
        _compare_with_primary(assignments, captures, reference)

    def test_candidate_control_endpoint_blocks_endpoint_claim(self):
        endpoints = {"g1-bounded-active-1", "g1-bounded-active-3", "g1-arm-only-2"}
        assignments, captures = _case(endpoint_ids=endpoints)
        reference = _reference_gain_step_science(assignments, captures)
        self.assertEqual(reference["scientific_disposition"], "INCONCLUSIVE")
        self.assertEqual(reference["qualifying_gain_indices"], [])
        self.assertFalse(reference["by_gain"]["1"]["fixed_rule_satisfied_for_candidate_gain"])
        _compare_with_primary(assignments, captures, reference)

    def test_gain0_active_or_control_endpoint_blocks_gain_dependent_expansion(self):
        gain1_endpoints = {"g1-bounded-active-1", "g1-bounded-active-3"}
        for baseline_id in ("g0-bounded-active-4", "g0-source-off-2"):
            with self.subTest(baseline_id=baseline_id):
                assignments, captures = _case(endpoint_ids=gain1_endpoints | {baseline_id})
                reference = _reference_gain_step_science(assignments, captures)
                self.assertEqual(reference["scientific_disposition"], "INCONCLUSIVE")
                self.assertEqual(reference["qualifying_gain_indices"], [])
                self.assertFalse(reference["gain0_baseline"]["clean"])
                _compare_with_primary(assignments, captures, reference)

    def test_noncandidate_gain_control_endpoint_clears_qualification_and_blocks_dispositions(self):
        endpoints = {"g1-bounded-active-1", "g1-bounded-active-3", "g2-source-off-2"}
        assignments, captures = _case(
            endpoint_ids=endpoints,
            correlated_active_gains={1},
            decoy_control_gains={1},
        )
        reference = _reference_gain_step_science(assignments, captures)

        self.assertEqual(reference["candidate_pattern_gain_indices"], [1])
        self.assertTrue(reference["by_gain"]["1"]["local_candidate_pattern_satisfied"])
        self.assertFalse(reference["by_gain"]["1"]["fixed_rule_satisfied_for_candidate_gain"])
        self.assertEqual(reference["by_gain"]["1"]["matched_control_outside_code_count"], 0)
        self.assertFalse(reference["all_controls_have_zero_outside_codes_across_all_gains"])
        self.assertEqual(reference["endpoint_rule_gain_indices"], [])
        self.assertEqual(reference["qualifying_gain_indices"], [])
        self.assertEqual(reference["scientific_disposition"], "INCONCLUSIVE")
        self.assertEqual(reference["source_association_gate_by_gain"]["1"]["result"], "PASS")
        self.assertEqual(reference["controlled_source_expansion"]["disposition"],
                         "INCONCLUSIVE")
        self.assertEqual(reference["controlled_source_expansion"]["qualifying_gain_indices"], [])
        _compare_with_primary(assignments, captures, reference)

    def test_fixed_zero_lag_correlation_accepts_either_polarity(self):
        for gain, inverted in ((1, False), (2, True)):
            with self.subTest(gain=gain, inverted=inverted):
                if inverted:
                    assignments, captures = _case(inverse_active_gains={gain})
                else:
                    assignments, captures = _case(correlated_active_gains={gain})
                reference = _reference_gain_step_science(assignments, captures)
                active_scores = reference["source_association_gate_by_gain"][str(gain)][
                    "active_scores_absolute_correlation"]
                self.assertTrue(all(score is not None and score > 0.999999
                                    for score in active_scores))
                signed = reference["captures"][
                    next(index for index, row in enumerate(reference["captures"])
                         if row["gain_index"] == gain and row["state"] == "bounded-active")
                ]["source_association"]["signed_correlation"]
                self.assertAlmostEqual(signed, -1.0 if inverted else 1.0, places=12)
                self.assertEqual(reference["source_association_gate_by_gain"][str(gain)][
                    "all_four_active_at_or_above_threshold"], True)
                _compare_with_primary(assignments, captures, reference)

    def test_matched_controls_fail_association_even_when_active_code_matches(self):
        assignments, captures = _case(
            correlated_active_gains={1}, correlated_control_gains={1})
        reference = _reference_gain_step_science(assignments, captures)
        gate = reference["source_association_gate_by_gain"]["1"]
        self.assertEqual(gate["result"], "FAIL")
        self.assertTrue(gate["all_four_active_at_or_above_threshold"])
        self.assertFalse(gate["all_eight_controls_below_threshold"])
        self.assertEqual(gate["controls_at_or_above_threshold"], 8)
        _compare_with_primary(assignments, captures, reference)

    def test_nonvarying_rows_are_not_scored(self):
        assignments, captures = _case()
        reference = _reference_gain_step_science(assignments, captures)
        score = reference["captures"][0]["source_association"]
        self.assertIsNone(score["signed_correlation"])
        self.assertIsNone(score["absolute_correlation"])
        self.assertEqual(score["score_gate"], "NOT-SCORED")
        _compare_with_primary(assignments, captures, reference)


if __name__ == "__main__":
    unittest.main()
