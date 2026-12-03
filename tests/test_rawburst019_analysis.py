from __future__ import annotations

import struct
import unittest
from typing import Any

from python.sdr8266.rawburst019_analysis import analyze, sample_metrics

SAMPLE_COUNT = 2048


def _pack_codes(a_values: list[int], b_values: list[int] | None = None) -> bytes:
    if b_values is None:
        b_values = [0] * len(a_values)
    words = [((b & 0x3FF) << 10) | (a & 0x3FF)
             for a, b in zip(a_values, b_values)]
    return struct.pack(f"<{len(words)}I", *words)


def _alternating(amplitude: int, count: int = SAMPLE_COUNT) -> bytes:
    return _pack_codes([amplitude if i % 2 == 0 else -amplitude
                        for i in range(count)])


def _captures(ratios: dict[str, list[float]] | None = None,
              *, control_amplitudes: dict[str, list[int]] | None = None,
              source_gate: str = "PASS", integrity_gate: str = "PASS") -> dict[str, Any]:
    """Construct the fixed 16-row schedule with easy code RMS ratios."""
    if ratios is None:
        ratios = {"A": [3.0] * 4, "C": [3.0] * 4}
    if control_amplitudes is None:
        control_amplitudes = {"A": [2] * 4, "C": [2] * 4}
    captures = []
    sequence = 1
    for alias in ("A", "C"):
        for pair_index, ratio in enumerate(ratios[alias], start=1):
            pair_id = f"{alias}-P{pair_index}"
            control_amp = control_amplitudes[alias][pair_index - 1]
            control_payload = _alternating(control_amp)
            active_amp = round(control_amp * ratio)
            active_payload = _alternating(active_amp)
            active = {
                "sequence": sequence,
                "pair_id": pair_id,
                "receiver_alias": alias,
                "source_mode": "bounded-active",
                "block": (pair_index - 1) // 2 + 1,
                "prefill": "0x5AA",
                "payload": active_payload,
            }
            sequence += 1
            control = {
                "sequence": sequence,
                "pair_id": pair_id,
                "receiver_alias": alias,
                "source_mode": "source-off",
                "block": (pair_index - 1) // 2 + 1,
                "prefill": "0x5AA",
                "payload": control_payload,
            }
            sequence += 1
            captures.extend((active, control))
    return {
        "captures": captures,
        "acquisition_integrity_gate": integrity_gate,
        "source_command_gate": source_gate,
    }


def _run(fixture: dict[str, Any]) -> dict[str, Any]:
    return analyze(
        fixture["captures"],
        acquisition_integrity_gate=fixture["acquisition_integrity_gate"],
        source_command_gate=fixture["source_command_gate"],
    )


class Rawburst019AnalysisTests(unittest.TestCase):
    def test_signed_component_unpacking_and_mean_removal(self) -> None:
        payload = _pack_codes([5, -5] * (SAMPLE_COUNT // 2), [-3, 3] * (SAMPLE_COUNT // 2))
        metrics = sample_metrics(payload)
        self.assertEqual(metrics["component_a_mean_code"], 0.0)
        self.assertEqual(metrics["component_b_mean_code"], 0.0)
        self.assertAlmostEqual(
            metrics["mean_removed_lower20_code_norm_rms_normalized"],
            (34 ** 0.5) / 512,
        )

    def test_constant_offset_is_removed_from_primary_metric(self) -> None:
        payload = _pack_codes([100] * SAMPLE_COUNT, [-50] * SAMPLE_COUNT)
        metrics = sample_metrics(payload)
        self.assertEqual(metrics["mean_removed_lower20_code_norm_rms_normalized"], 0.0)
        self.assertGreater(metrics["lower20_code_norm_rms_normalized"], 0.0)

    def test_registered_threshold_includes_exactly_three_to_one(self) -> None:
        result = _run(_captures())
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["metric_screen_disposition"], "PASS")
        self.assertEqual(result["scientific_disposition"], "PASS")
        self.assertEqual(result["ratio_at_least_3_count"], 8)
        self.assertTrue(all(
            row["mean_removed_lower20_code_norm_rms_ratio"] == 3.0
            for row in result["pairs"]
        ))

    def test_only_five_strong_pairs_is_inconclusive(self) -> None:
        result = _run(_captures({"A": [3, 3, 0, 0], "C": [3, 3, 3, 0]}))
        self.assertEqual(result["active_higher_count"], 5)
        self.assertEqual(result["ratio_at_least_3_count"], 5)
        self.assertEqual(result["metric_screen_disposition"], "INCONCLUSIVE")

    def test_four_positive_pairs_fails_fixed_negative_rule(self) -> None:
        result = _run(_captures({"A": [3, 3, 0, 0], "C": [3, 3, 0, 0]}))
        self.assertEqual(result["active_higher_count"], 4)
        self.assertEqual(result["metric_screen_disposition"], "FAIL")

    def test_a_receiver_with_one_positive_pair_fails_even_when_total_is_five(self) -> None:
        result = _run(_captures({"A": [3, 0, 0, 0], "C": [3, 3, 3, 3]}))
        self.assertEqual(result["active_higher_count"], 5)
        self.assertEqual(result["metric_screen_disposition"], "FAIL")
        self.assertEqual(result["per_receiver"]["A"]["active_higher_count"], 1)

    def test_off_denominator_at_floor_yields_inconclusive_not_clamped_ratio(self) -> None:
        fixture = _captures()
        fixture["captures"][1]["payload"] = bytes(SAMPLE_COUNT * 4)
        result = _run(fixture)
        self.assertIsNone(result["pairs"][0]["mean_removed_lower20_code_norm_rms_ratio"])
        self.assertEqual(result["valid_ratio_count"], 7)
        self.assertEqual(result["metric_screen_disposition"], "INCONCLUSIVE")

    def test_failed_independent_gate_suppresses_scientific_pass(self) -> None:
        fixture = _captures(source_gate="FAIL")
        result = _run(fixture)
        self.assertEqual(result["metric_screen_disposition"], "PASS")
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["scientific_disposition"], "INCONCLUSIVE")

    def test_wrong_capture_count_and_sequence_are_rejected(self) -> None:
        fixture = _captures()
        with self.assertRaisesRegex(ValueError, "exactly 16 captures"):
            analyze(fixture["captures"][:-1], acquisition_integrity_gate="PASS",
                    source_command_gate="PASS")
        fixture = _captures()
        fixture["captures"][0]["sequence"] = 2
        with self.assertRaisesRegex(ValueError, "duplicate capture sequence"):
            _run(fixture)

    def test_unmatched_pair_or_receiver_is_rejected(self) -> None:
        fixture = _captures()
        fixture["captures"][1]["source_mode"] = "bounded-active"
        with self.assertRaisesRegex(ValueError, "exactly one active"):
            _run(fixture)
        fixture = _captures()
        fixture["captures"][1]["receiver_alias"] = "C"
        with self.assertRaisesRegex(ValueError, "changes receiver"):
            _run(fixture)

    def test_mismatched_optional_pair_settings_are_rejected(self) -> None:
        fixture = _captures()
        fixture["captures"][1]["prefill"] = "0xA55"
        with self.assertRaisesRegex(ValueError, "matched prefill"):
            _run(fixture)

    def test_wrong_sample_count_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "expected 2048"):
            sample_metrics(bytes(4))


if __name__ == "__main__":
    unittest.main()
