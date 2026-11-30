from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from analyze_rawburst_cadence_scan import (  # noqa: E402
    _capture_budget, analyze_scan, linear_fit,
)
from sdr8266.ccount_calibration import analyze_clock_samples  # noqa: E402
from run_rawburst_cadence_scan import (  # noqa: E402
    PREREGISTRATION, SAMPLE_COUNTS, load_preregistration,
)


class RawBurstCadenceTests(unittest.TestCase):
    def test_board_c_alias_is_available_in_status_and_clock_tools(self) -> None:
        for script in ("rawburst_info.py", "calibrate_rawburst_ccount.py"):
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, str(ROOT / "tools" / script), "--help"],
                    cwd=ROOT, capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("{A,B,C}", result.stdout)

    def test_linear_fit_reports_exact_slope_and_intercept(self) -> None:
        fit = linear_fit([128, 256, 512, 1024], [1256, 1512, 2024, 3048])
        self.assertAlmostEqual(fit["slope"], 2.0)
        self.assertAlmostEqual(fit["intercept"], 1000.0)
        self.assertAlmostEqual(fit["r_squared"], 1.0)

    def test_gate_budget_subtracts_host_uart_and_target_counter_intervals(self) -> None:
        receipt = {
            "command_recognition_to_capture_counter_start_cpu_cycles": 8000,
            "capture_counter_start_to_done_cpu_cycles": 4000,
            "device": {"cpu_mhz": 80},
            "source_control": {
                "capture_gate_check": {
                    "remaining_us_lower_bound_at_host_reply": 25_000,
                },
                "capture_timing": {
                    "gate_readback_reply_to_cap20_write_ms": 0.25,
                },
            },
        }
        budget = _capture_budget(receipt, 128, 115_200)
        self.assertEqual(budget["cap20_line_bytes"], 10)
        self.assertAlmostEqual(budget["ccount_elapsed_us_at_reported_clock"], 150.0)
        self.assertAlmostEqual(budget["nominal_estimated_margin_through_done_us"],
                               25_000 - 250 - (10 * 10 / 115_200 * 1_000_000) - 150)

    def _write_complete_synthetic_run(self, directory: Path) -> tuple[Path, list[Path]]:
        plan, plan_hash = load_preregistration(PREREGISTRATION)
        method = plan["method"]
        captures = []
        artifact_paths: list[Path] = []
        for schedule in method["schedule"]:
            index = schedule["capture_index"]
            count = schedule["sample_count"]
            block = schedule["block_index"]
            payload = bytes((count * 20 + 7) // 8)
            payload_name = f"cadence-{index:02d}.cap20"
            receipt_name = payload_name + ".capture.json"
            payload_path = directory / payload_name
            receipt_path = directory / receipt_name
            payload_path.write_bytes(payload)
            payload_hash = hashlib.sha256(payload).hexdigest().upper()
            capture_cycles = 1000 + 2 * count + block
            start_cycles = 1200 + block
            receipt = {
                "result": "PASS",
                "device": {
                    "firmware": "sdr8266-rawburst", "version": "0.1.2",
                    "chip": "ESP8266EX", "cpu_mhz": 80,
                },
                "channel": 1,
                "sample_count": count,
                "payload_bytes": len(payload),
                "payload_sha256": payload_hash,
                "capture_counter_start_to_done_cpu_cycles": capture_cycles,
                "command_recognition_to_capture_counter_start_cpu_cycles": start_cycles,
                "radio_state_after_capture": "off",
                "source_control": {
                    "start": {
                        "initial_firmware": {
                            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                        },
                    },
                    "capture_gate_check": {
                        "tx_active_readback": True,
                        "tone_gate_register_readback": True,
                        "remaining_us_lower_bound_at_host_reply": 25_000,
                    },
                    "capture_timing": {
                        "gate_readback_reply_to_cap20_write_ms": 0.2,
                    },
                    "finish": {"shutdown_checks_passed": True},
                },
            }
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            artifact_paths.extend([payload_path, receipt_path])
            captures.append({
                **schedule,
                "payload_file": payload_name,
                "capture_receipt_file": receipt_name,
                "result": "PASS",
                "payload_sha256": payload_hash,
                "capture_counter_start_to_done_cpu_cycles": capture_cycles,
                "command_recognition_to_capture_counter_start_cpu_cycles": start_cycles,
            })
        run = {
            "schema": "sdr8266-rawburst-cadence-run/1",
            "claim_class": "PHYSICAL-FINITE-RAWBURST-TIMING",
            "preregistration_sha256": plan_hash,
            "preregistration_file": PREREGISTRATION.resolve().relative_to(ROOT).as_posix(),
            "schedule": method["schedule"],
            "sample_counts": SAMPLE_COUNTS,
            "block_count": method["block_count"],
            "baud": 115_200,
            "capture_count_completed": len(captures),
            "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS",
            "sample_rate_hz_user_supplied": 40_000_000,
            "captures": captures,
        }
        run_path = directory / "scan-run.json"
        run_path.write_text(json.dumps(run), encoding="utf-8")
        artifact_paths.append(run_path)
        hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest().upper()
                  for path in artifact_paths}
        (directory / "artifact-hashes.json").write_text(
            json.dumps(hashes), encoding="utf-8")
        return run_path, [directory / capture["payload_file"] for capture in captures]

    def test_analyzer_verifies_and_reports_complete_deterministic_run(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            self._write_complete_synthetic_run(directory)
            receipt = analyze_scan(directory)
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["capture_integrity"], "PASS")
        cadence = receipt["relative_cpu_cycle_cadence"]
        self.assertAlmostEqual(
            cadence["ordinary_least_squares_cycles_vs_requested_samples"]["slope"], 2.0)
        self.assertAlmostEqual(cadence["per_block_slope_population_cv"], 0.0)
        self.assertEqual(receipt["absolute_sample_rate_hz"]["result"], "INCONCLUSIVE")
        self.assertEqual(
            receipt["source_gate_timing"]["dispositions"]["direct_gate_readback_at_acquisition_instant"],
            "NOT_AVAILABLE")

    def test_analyzer_rejects_payload_hash_mismatch_before_fit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            _, payload_paths = self._write_complete_synthetic_run(directory)
            payload_paths[0].write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                analyze_scan(directory)

    def test_ccount_clock_fit_unwraps_counter_and_recovers_known_rate(self) -> None:
        samples = []
        base_counter = 0xF0000000
        for index in range(101):
            midpoint_ns = 1_000_000_000 + index * 100_000_000
            counter = (base_counter + index * 8_000_000) & 0xFFFFFFFF
            samples.append({
                "sequence": index + 1,
                "ccount": counter,
                "host_send_monotonic_ns": midpoint_ns - 1_000_000,
                "host_reply_monotonic_ns": midpoint_ns + 1_000_000,
            })
        receipt = analyze_clock_samples(samples)
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["counter_wraps"], 1)
        self.assertAlmostEqual(receipt["overall_fit"]["cycles_per_second"], 80_000_000.0)
        self.assertAlmostEqual(receipt["overall_fit"]["r_squared"], 1.0)

    def test_ccount_clock_fit_excludes_long_brackets_and_rejects_sequence_gap(self) -> None:
        samples = []
        for index in range(101):
            midpoint_ns = 2_000_000_000 + index * 100_000_000
            half = 15_000_000 if index == 30 else 1_000_000
            samples.append({
                "sequence": index + 1,
                "ccount": (index * 8_000_000) & 0xFFFFFFFF,
                "host_send_monotonic_ns": midpoint_ns - half,
                "host_reply_monotonic_ns": midpoint_ns + half,
            })
        receipt = analyze_clock_samples(samples)
        self.assertEqual(receipt["samples_excluded_for_rtt"], 1)
        samples[12]["sequence"] = 99
        with self.assertRaisesRegex(ValueError, "sequence"):
            analyze_clock_samples(samples)


if __name__ == "__main__":
    unittest.main()
