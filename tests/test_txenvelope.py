import sys
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txenvelope import (analyze_e4_envelope_groups, analyze_envelope_groups,
                                envelope_segments, matches_gate_pattern,
                                rms_envelope, scalar_mean_envelope)
from sdr8266.formats import write_cf32

_ANALYZER_SPEC = importlib.util.spec_from_file_location(
    "analyze_tx_envelope", ROOT / "tools" / "analyze_tx_envelope.py")
_ANALYZER = importlib.util.module_from_spec(_ANALYZER_SPEC)
_ANALYZER_SPEC.loader.exec_module(_ANALYZER)


class TxEnvelopeTests(unittest.TestCase):
    def test_e4_scalar_envelope_resolves_deterministic_gate_pattern(self):
        rates = (6_625.0, 6_125.0)
        baseline = np.full(512, 7_000, dtype=np.uint32)
        active = np.full(512, 7_000, dtype=np.uint32)
        for start_ms in (5, 25, 45, 65):
            start = int(round(rates[1] * start_ms / 1000.0))
            width = int(round(rates[1] * 10 / 1000.0))
            active[start:start + width] = 6_400_000
        baseline_meta = {"sample_rate_hz_derived": rates[0],
                         "capture_mode": "physical-rx-finite-iq-estimator",
                         "claim_class": "PHYSICAL"}
        active_meta = {"sample_rate_hz_derived": rates[1],
                       "capture_mode": "physical-rx-finite-iq-estimator",
                       "claim_class": "PHYSICAL"}
        result = analyze_e4_envelope_groups(
            [(baseline, baseline_meta)], [(active, active_meta)])
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["sample_rate_hz_derived"]["baseline"], [rates[0]])
        self.assertEqual(result["sample_rate_hz_derived"]["active"], [rates[1]])
        self.assertTrue(result["active_captures"][0]["matches_expected_gate_pattern"])
        self.assertFalse(result["absolute_rf_measurement"])
        np.testing.assert_allclose(scalar_mean_envelope(np.arange(12), 4_000, 1),
                                   [1.5, 5.5, 9.5])

    def test_envelope_segments_recover_four_known_gates(self):
        fs = 10_000
        iq = np.zeros(fs // 10, dtype=np.complex128)
        for start_ms in (5, 25, 45, 65):
            start = int(fs * start_ms / 1000)
            iq[start:start + fs // 100] = 1.0 + 0.0j
        env = rms_envelope(iq, fs, block_ms=1.0)
        segments = envelope_segments(env, threshold=0.5, block_ms=1.0)
        self.assertEqual(len(segments), 4)
        self.assertTrue(matches_gate_pattern(segments))

    def test_analysis_uses_baseline_derived_threshold_and_marks_missing_pattern(self):
        fs = 10_000
        baseline = np.full(1000, 0.001 + 0.0j)
        active = np.full(1000, 0.001 + 0.0j)
        active[:700] = 0.1 + 0.0j
        metadata = {"sample_rate_hz": fs, "capture_mode": "physical-rx-finite-iq-estimator",
                    "claim_class": "PHYSICAL"}
        result = analyze_envelope_groups([(baseline, metadata)], [(active, metadata)])
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertAlmostEqual(result["baseline_p99_dimensionless"], 0.001)
        self.assertEqual(result["active_captures"][0]["high_segments"], [
            {"start_ms": 0.0, "end_ms": 70.0, "duration_ms": 70.0}])
        self.assertFalse(result["active_captures"][0]["matches_expected_gate_pattern"])
        self.assertFalse(result["absolute_rf_measurement"])

    def test_capture_specific_sample_rates_resolve_short_burst_pattern(self):
        rates = (26_500.0, 24_500.0)

        def baseline(rate):
            return np.full(int(rate * 0.08), 0.001 + 0.0j, dtype=np.complex128)

        def burst(rate):
            samples = np.zeros(int(rate * 0.08), dtype=np.complex128)
            for start_ms in (5, 25, 45, 65):
                start = int(round(rate * start_ms / 1000.0))
                width = int(round(rate * 10 / 1000.0))
                samples[start:start + width] = 0.1 + 0.0j
            return samples

        baseline_meta = [{"sample_rate_hz": rates[0], "capture_mode": "physical",
                          "claim_class": "PHYSICAL"}]
        active_meta = [{"sample_rate_hz": rates[1], "capture_mode": "physical",
                        "claim_class": "PHYSICAL"}]
        result = analyze_envelope_groups(
            [(baseline(rates[0]), baseline_meta[0])],
            [(burst(rates[1]), active_meta[0])],
        )
        self.assertEqual(result["result"], "PASS")
        self.assertIsNone(result["sample_rate_hz"])
        self.assertEqual(result["sample_rate_hz_range"], {
            "minimum": rates[1], "maximum": rates[0],
        })
        self.assertEqual(result["sample_rates_hz"], {
            "baseline": [rates[0]], "active": [rates[1]],
        })
        self.assertTrue(result["active_captures"][0]["matches_expected_gate_pattern"])

    def test_file_analyzer_accepts_short_captures_and_reports_actual_identity(self):
        baseline_rate = 26_500.0
        active_rate = 24_500.0
        firmware = {"firmware": "sdr8266-rx-iqest", "version": "0.1.10",
                    "chip": "ESP8266EX", "cpu_mhz": 80}
        common = {
            "capture_mode": "physical-rx-finite-iq-estimator",
            "claim_class": "PHYSICAL",
            "device_alias": "Board A",
            "firmware": firmware,
            "estimator_window_k": 10,
            "sample_decimation": 1,
            "requested_pll_offset_units": 0,
            "sequence_gaps": 0,
            "crc_errors": 0,
        }
        baseline = np.full(2048, 0.001 + 0.0j, dtype=np.complex128)
        active = np.zeros(2048, dtype=np.complex128)
        for start_ms in (5, 25, 45, 65):
            start = int(round(active_rate * start_ms / 1000.0))
            width = int(round(active_rate * 10 / 1000.0))
            active[start:start + width] = 0.1 + 0.0j

        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            base = Path(directory)
            baseline_path = base / "baseline.cf32"
            active_path = base / "active.cf32"
            write_cf32(baseline_path, baseline, baseline_rate,
                       {**common, "owned_source_label": "Board B radio off"})
            write_cf32(active_path, active, active_rate,
                       {**common, "owned_source_label": "Board B fixed 2412 MHz toneburst"})

            def add_e4(iq_path, rate, is_active):
                e4_rate = rate / 4
                raw_samples = np.full(512, 7_000, dtype="<u4")
                if is_active:
                    for start_ms in (5, 25, 45, 65):
                        start = int(round(e4_rate * start_ms / 1000.0))
                        width = int(round(e4_rate * 10 / 1000.0))
                        raw_samples[start:start + width] = 6_400_000
                raw = raw_samples.tobytes()
                e4_path = iq_path.with_suffix(".e4u32")
                e4_path.write_bytes(raw)
                e4_metadata = {
                    "format": "SDR8266-E4U32-v1",
                    "endianness": "little",
                    "raw_file": e4_path.name,
                    "sample_count": int(raw_samples.size),
                    "paired_iq_file": iq_path.name,
                    "raw_sha256": hashlib.sha256(raw).hexdigest(),
                    "iq_sample_stride": 4,
                    "raw_acquisition_sample_count": 2048,
                    "device_alias": "Board A",
                    "estimator_window_k": 10,
                    "sample_decimation": 1,
                    "requested_pll_offset_units": 0,
                    "e4_sample_rate_hz_derived": e4_rate,
                }
                e4_path.with_suffix(".e4u32.json").write_text(
                    json.dumps(e4_metadata), encoding="utf-8")

            add_e4(baseline_path, baseline_rate, False)
            add_e4(active_path, active_rate, True)
            report = _ANALYZER.analyze([baseline_path], [active_path])

        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["receiver"], {
            "device_alias": "Board A",
            "firmware": "sdr8266-rx-iqest",
            "version": "0.1.10",
            "chip": "ESP8266EX",
            "cpu_mhz": 80,
        })
        self.assertEqual(report["source_descriptions"], ["Board B fixed 2412 MHz toneburst"])
        self.assertEqual(report["capture_configuration"], {
            "sample_count": 2048,
            "estimator_window_k": 10,
            "sample_decimation": 1,
        })
        self.assertEqual(report["e4_envelope_analysis"]["result"], "PASS")
        self.assertEqual(len(report["e4_inputs"]["active"]), 1)
        self.assertEqual(report["e4_envelope_analysis"]["active_captures"][0]["capture_mode"],
                         "physical-rx-finite-iq-estimator")
        self.assertEqual(len(report["e4_envelope_analysis"]["active_captures"][0]["input_sha256"]),
                         64)
        self.assertEqual(len(report["e4_envelope_analysis"]["active_captures"][0]["sidecar_sha256"]),
                         64)

    def test_invalid_sample_rates_and_empty_files_fail_closed(self):
        with self.assertRaises(ValueError):
            rms_envelope(np.ones(10, dtype=np.complex64), 0)
        with self.assertRaises(ValueError):
            rms_envelope(np.array([], dtype=np.complex64), 1000)


if __name__ == "__main__":
    unittest.main()
