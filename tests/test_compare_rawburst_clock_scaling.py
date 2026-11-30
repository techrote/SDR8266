from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from compare_rawburst_clock_scaling import compare  # noqa: E402


class RawburstClockScalingComparisonTests(unittest.TestCase):
    def _run(self, *, slope_160: float, cycles_160: float) -> dict[str, object]:
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            directory = Path(temporary)
            clock_plan = directory / "clock-plan.json"
            clock_plan.write_text(json.dumps({
                "specimen": {"required_firmware": "sdr8266-rawburst 0.1.4"},
            }), encoding="utf-8")
            clock_plan_relative = clock_plan.relative_to(ROOT).as_posix()
            clock_plan_hash = hashlib.sha256(clock_plan.read_bytes()).hexdigest().upper()
            scan80 = directory / "scan-80.json"
            clock80 = directory / "clock-80.json"
            scan_plan = directory / "scan-plan.json"
            scan_plan.write_text(json.dumps({
                "schema": "sdr8266-rawburst-cadence-preregistration/1",
                "specimens": {"receiver": {
                    "board": "C", "required_firmware": "sdr8266-rawburst 0.1.4",
                    "cpu_mhz_reported": 160,
                }},
                "predeclared_gates": {"clock_scaling_interpretation": {
                    "reference_80mhz_scan": scan80.relative_to(ROOT).as_posix(),
                    "reference_80mhz_calibration": clock80.relative_to(ROOT).as_posix(),
                    "reference_160mhz_clock_calibration_preregistration": clock_plan_relative,
                    "wall_clock_cadence_invariant_ratio_interval": [0.9, 1.1],
                    "cpu_cycle_cadence_invariant_ratio_interval": [0.45, 0.55],
                }},
            }), encoding="utf-8")
            scan_plan_hash = hashlib.sha256(scan_plan.read_bytes()).hexdigest().upper()
            scan160 = directory / "scan-160.json"
            clock160 = directory / "clock-160.json"
            scan80.write_text(json.dumps({
                "schema": "sdr8266-rawburst-cadence-analysis/1",
                "capture_integrity": "PASS",
                "relative_cpu_cycle_cadence": {
                    "result": "PASS",
                    "ordinary_least_squares_cycles_vs_requested_samples": {"slope": 2.0},
                },
            }), encoding="utf-8")
            clock80.write_text(json.dumps({
                "schema": "sdr8266-ccount-clock-calibration/1", "result": "PASS",
                "radio_enabled": False,
                "firmware_before": {"version": "0.1.3", "cpu_mhz": 80},
                "firmware_after": {"version": "0.1.3", "cpu_mhz": 80, "radio": "off"},
                "analysis": {"result": "PASS", "overall_fit": {
                    "cycles_per_second": 80_000_000.0, "r_squared": 1.0,
                }},
            }), encoding="utf-8")
            scan160.write_text(json.dumps({
                "schema": "sdr8266-rawburst-cadence-analysis/1",
                "capture_integrity": "PASS",
                "relative_cpu_cycle_cadence": {
                    "result": "PASS",
                    "ordinary_least_squares_cycles_vs_requested_samples": {"slope": slope_160},
                },
                "preregistration_file": scan_plan.relative_to(ROOT).as_posix(),
                "preregistration_sha256": scan_plan_hash,
            }), encoding="utf-8")
            clock160.write_text(json.dumps({
                "schema": "sdr8266-ccount-clock-calibration/1", "result": "PASS",
                "radio_enabled": False,
                "firmware_before": {"version": "0.1.4", "cpu_mhz": 160},
                "firmware_after": {"version": "0.1.4", "cpu_mhz": 160, "radio": "off"},
                "analysis": {"result": "PASS", "overall_fit": {
                    "cycles_per_second": cycles_160, "r_squared": 1.0,
                }},
                "preregistration_file": clock_plan_relative,
                "preregistration_sha256": clock_plan_hash,
            }), encoding="utf-8")
            return compare(scan80, clock80, scan160, clock160, scan_plan)

    def test_wall_clock_invariant_ratio(self) -> None:
        result = self._run(slope_160=4.0, cycles_160=160_000_000.0)
        self.assertEqual(result["result"], "PASS_WALL_CLOCK_CADENCE_INVARIANT")
        self.assertAlmostEqual(
            result["ratio_160_to_80_normalized_microseconds_per_requested_word"], 1.0)
        self.assertEqual(result["absolute_rf_sample_rate_hz"], "INCONCLUSIVE")

    def test_cpu_cycle_invariant_ratio(self) -> None:
        result = self._run(slope_160=2.0, cycles_160=160_000_000.0)
        self.assertEqual(result["result"], "PASS_CPU_CYCLE_CADENCE_INVARIANT")
        self.assertAlmostEqual(
            result["ratio_160_to_80_normalized_microseconds_per_requested_word"], 0.5)

    def test_other_ratio_stays_inconclusive(self) -> None:
        result = self._run(slope_160=3.0, cycles_160=160_000_000.0)
        self.assertEqual(result["result"], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
