from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_asklevel import (
    EXPERIMENT, analyze, make_preregistration, validate_preregistration,
)


def _constant_cap20(i_code: int, sample_count: int = 2048) -> bytes:
    word = i_code & 0x3FF
    packed = sum(word << (20 * index) for index in range(sample_count))
    return packed.to_bytes((sample_count * 20 + 7) // 8, "little")


class RawburstAskLevelAnalysisTests(unittest.TestCase):
    def _fixture(self, root: Path, *, consistent: bool) -> tuple[dict, dict]:
        plan = make_preregistration("2026-11-29T20:00:00+00:00")
        validate_preregistration(plan)
        codes = {"ask63": 100, "ask32": 180, "ook_off_a": 10, "ook_off_b": 12}
        sequence: list[dict] = []
        for item in plan["sequence"]:
            index = int(item["capture_index"])
            state = str(item["state"])
            i_code = codes[state]
            if not consistent and state == "ask32" and int(item["block_index"]) % 2:
                i_code = 100
            payload = _constant_cap20(i_code)
            stem = f"cap-{index:03d}"
            payload_path = root / f"{stem}.cap20"
            sidecar_path = root / f"{stem}.cap20.capture.json"
            payload_path.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest().upper()
            is_ask = state.startswith("ask")
            receipt = {
                "result": "PASS",
                "radio_state_after_capture": "off",
                "payload_sha256": digest,
            }
            receipt["source_control"] = {
                "capture_gate_check": {
                    "pattern_mode": "fixed-ask-level-frame" if is_ask else "fixed-ook-frame",
                    "pattern_gate_expected": 1 if is_ask else 0,
                    "ask_code_readback": item["source_ask_code_expected"],
                    "expected_ask_code": item["source_ask_code_expected"],
                },
                "finish": {
                    "shutdown_checks_passed": True,
                    "pll_offset_center_restore_verified": True,
                },
            }
            sidecar_path.write_text(json.dumps(receipt), encoding="utf-8")
            sequence.append({
                **item,
                "capture_file": payload_path.as_posix(),
                "capture_receipt_file": sidecar_path.as_posix(),
                "capture_result": "PASS",
                "payload_sha256": digest,
            })
        run = {
            "experiment": EXPERIMENT,
            "claim_class": "PHYSICAL",
            "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS",
            "source_radio_off_before_and_after": True,
            "source_initial_status": {"radio": "off", "shutdown_checks_passed": True},
            "source_final_status": {"radio": "off", "shutdown_checks_passed": True},
            "sequence": sequence,
        }
        return plan, run

    def test_preregistered_schedule_has_randomized_four_state_blocks(self) -> None:
        plan = make_preregistration("2026-11-29T20:00:00+00:00")
        validate_preregistration(plan)
        self.assertEqual(len(plan["sequence"]), 48)
        self.assertEqual(plan["decision_rules"]["direction_consistency"],
                         "at least 10 of 12 nonzero ASK32-minus-ASK63 deltas have the same sign")

    def test_analysis_passes_only_with_repeatable_level_separation_over_controls(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan, run = self._fixture(root, consistent=True)
            result = analyze(plan, run, root=root)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["summary"]["direction_consistency_count"], 12)
        self.assertGreater(result["summary"]["effect_ratio"], 3.0)
        self.assertEqual(result["capture_count"], 48)

    def test_analysis_keeps_mixed_effect_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan, run = self._fixture(root, consistent=False)
            result = analyze(plan, run, root=root)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertLess(result["summary"]["direction_consistency_count"], 10)


if __name__ == "__main__":
    unittest.main()
