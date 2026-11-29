import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import write_cf32
from sdr8266.longcode_replay import replay_long_code_pilot
from sdr8266.pilot import FIXED_VECTOR_PILOT_CODE_BITS


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class LongCodeReplayTests(unittest.TestCase):
    def _write_capture(self, root: Path, name: str, active: bool,
                       period_s: float = 0.100,
                       lowif: bool = False) -> Path:
        folder = root / "evidence" / "physical" / "link"
        folder.mkdir(parents=True, exist_ok=True)
        prefix = folder / name
        rng = np.random.default_rng(8266 + int(active))
        sample_rate_hz = 976.5625 if lowif else 582.0
        iq = (rng.normal(size=4096) + 1j * rng.normal(size=4096)).astype(np.complex64)
        if lowif and active:
            time_s = np.arange(4096, dtype=np.float64) / sample_rate_hz
            start_s = 0.183
            indices = np.floor((time_s - start_s) / period_s).astype(np.int64)
            bits = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.int64)
            inside = (indices >= 0) & (indices < bits.size)
            envelope = np.ones(4096, dtype=np.float64)
            envelope[inside] = np.where(bits[indices[inside]] == 1, 0.70, 1.00)
            iq = (envelope * np.exp(1j * (2.0 * np.pi * 317.0 * time_s - 1.1))
                  + 0.08 * (rng.normal(size=4096) + 1j * rng.normal(size=4096)))
            iq = iq.astype(np.complex64)
        cf32_path = prefix.with_suffix(".cf32")
        cf32_meta_path = Path(str(cf32_path) + ".json")
        write_cf32(cf32_path, iq, sample_rate_hz, {
            "capture_mode": ("physical-rx-finite-lowif-iq-est"
                             if lowif else "physical-rx-finite-iq-estimator"),
            "claim_class": "PHYSICAL",
            "device_alias": "Board A",
            "firmware": {"firmware": "sdr8266-rx-iqest", "version": "0.1.10"},
            "low_if": ({"requested_if_hz": 100000, "cic_decimation": 256}
                       if lowif else None),
        })

        e4_rate = sample_rate_hz / 4.0
        e4_count = 1024
        e4 = 25_000_000.0 + 20_000.0 * rng.normal(size=e4_count)
        if active:
            start_s = 0.031
            time_s = np.arange(e4_count) / e4_rate - start_s
            indices = np.floor(time_s / period_s).astype(np.int64)
            bits = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.int64)
            inside = (indices >= 0) & (indices < bits.size)
            e4[inside] += (2 * bits[indices[inside]] - 1) * 500_000.0
        e4 = np.clip(np.rint(e4), 0, 0xFFFFFFFF).astype("<u4")
        e4_path = Path(str(prefix) + ".e4u32")
        e4_path.write_bytes(e4.tobytes())
        e4_meta_path = Path(str(e4_path) + ".json")
        e4_meta_path.write_text(json.dumps({
            "format": "SDR8266-E4U32-v1",
            "endianness": "little",
            "raw_file": e4_path.name,
            "paired_iq_file": cf32_path.name,
            "sample_count": e4_count,
            "iq_sample_stride": 4,
            "e4_sample_rate_hz_derived": e4_rate,
            "raw_sha256": _sha(e4_path),
        }), encoding="utf-8")
        wire_path = Path(str(prefix) + ".s26wire")
        wire_path.write_bytes(b"deterministic wire fixture")

        e4_series = {
            "raw_file": e4_path.name,
            "raw_sha256": _sha(e4_path),
            "metadata_file": e4_meta_path.name,
            "metadata_sha256": _sha(e4_meta_path),
            "sample_count": e4_count,
            "sample_rate_hz_derived": e4_rate,
            "sample_stride": 4,
        }
        capture = {
            "result": "PASS",
            "low_if": ({"requested_if_hz": 100000, "cic_decimation": 256}
                       if lowif else None),
            "device_alias": "Board A",
            "firmware": {"firmware": "sdr8266-rx-iqest", "version": "0.1.10"},
            "complex_file": cf32_path.name,
            "complex_sha256": _sha(cf32_path),
            "metadata_file": cf32_meta_path.name,
            "metadata_sha256": _sha(cf32_meta_path),
            "raw_wire_file": wire_path.name,
            "raw_wire_sha256": _sha(wire_path),
            "e4_series": e4_series,
            "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
            "received_samples": 4096,
            "requested_samples": 4096,
        }
        receipt_path = Path(str(prefix) + ".capture.json")
        receipt_path.write_text(json.dumps(capture), encoding="utf-8")
        return receipt_path.relative_to(root)

    def test_replay_verifies_inputs_and_detects_synthetic_fixed_code(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline = self._write_capture(root, "baseline-01", active=False)
            active = self._write_capture(root, "active-01", active=True)
            comparison = root / "evidence" / "physical" / "link" / "comparison.json"
            comparison.write_text(json.dumps({
                "claim_class": "PHYSICAL",
                "result": "INCONCLUSIVE",
                "baseline_captures": [baseline.as_posix()],
                "active_captures": [active.as_posix()],
                "source_controls": [{"completion_verified": True, "stop_verified": True}],
            }), encoding="utf-8")

            receipt = replay_long_code_pilot(comparison, root)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["capture_integrity"], "PASS")
        self.assertEqual(receipt["source_control_integrity"], "PASS")
        self.assertFalse(receipt["hardware_accessed"])
        self.assertTrue(receipt["pair_results"][0]["e4_raw_register"]["detected"])
        self.assertFalse(receipt["pair_results"][0]["complex_iq"]["detected"])

    def test_replay_rejects_modified_raw_e4_capture(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline = self._write_capture(root, "baseline-01", active=False)
            active = self._write_capture(root, "active-01", active=True)
            comparison = root / "evidence" / "physical" / "link" / "comparison.json"
            comparison.write_text(json.dumps({
                "baseline_captures": [baseline.as_posix()],
                "active_captures": [active.as_posix()],
                "source_controls": [{"completion_verified": True, "stop_verified": True}],
            }), encoding="utf-8")
            active_capture = json.loads((root / active).read_text())
            e4_path = root / active.parent / active_capture["e4_series"]["raw_file"]
            raw = bytearray(e4_path.read_bytes())
            raw[0] ^= 0x01
            e4_path.write_bytes(raw)

            with self.assertRaisesRegex(ValueError, "E4 raw hash mismatch"):
                replay_long_code_pilot(comparison, root)

    def test_replay_can_sweep_e4_symbol_period_tolerance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline = self._write_capture(root, "baseline-01", active=False)
            active = self._write_capture(
                root, "active-01", active=True, period_s=0.102,
            )
            comparison = root / "evidence" / "physical" / "link" / "comparison.json"
            comparison.write_text(json.dumps({
                "claim_class": "PHYSICAL",
                "result": "INCONCLUSIVE",
                "baseline_captures": [baseline.as_posix()],
                "active_captures": [active.as_posix()],
                "source_controls": [{"completion_verified": True, "stop_verified": True}],
            }), encoding="utf-8")

            narrow = replay_long_code_pilot(comparison, root)
            wider = replay_long_code_pilot(
                comparison, root, e4_period_tolerance=0.02,
            )

        self.assertEqual(wider["criteria"]["e4_raw_register"]["period_tolerance_fraction"],
                         0.02)
        self.assertGreater(
            wider["active_captures"][0]["e4_fit"]["signed_correlation"],
            narrow["active_captures"][0]["e4_fit"]["signed_correlation"],
        )
        self.assertAlmostEqual(
            wider["active_captures"][0]["e4_fit"]["observed_symbol_duration_s"],
            0.102,
            delta=0.0006,
        )

    def test_lowif_replay_uses_magnitude_gate_and_keeps_e4_diagnostic_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline = self._write_capture(root, "lowif-baseline-01", active=False, lowif=True)
            active = self._write_capture(root, "lowif-active-01", active=True, lowif=True)
            comparison = root / "evidence" / "physical" / "link" / "comparison-lowif.json"
            comparison.write_text(json.dumps({
                "claim_class": "PHYSICAL",
                "result": "INCONCLUSIVE",
                "receiver_sampling_method": "low-if-iq-magnitude-envelope",
                "baseline_captures": [baseline.as_posix()],
                "active_captures": [active.as_posix()],
                "source_controls": [{"completion_verified": True, "stop_verified": True}],
            }), encoding="utf-8")

            receipt = replay_long_code_pilot(comparison, root)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["fixed_code_detection_by_metric"], {
            "low_if_iq_magnitude_envelope": "PASS",
            "e4_raw_register": "NOT_RUN",
        })
        self.assertIn("low_if_iq_magnitude_envelope", receipt["pair_results"][0])
        self.assertIn("e4_raw_register_diagnostic", receipt["pair_results"][0])


if __name__ == "__main__":
    unittest.main()
