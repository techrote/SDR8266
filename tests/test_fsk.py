import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.fsk import (  # noqa: E402
    DEFAULT_DEVIATION_HZ,
    FSK_FRAME,
    SYMBOL_RATE_BPS,
    crc8,
    decode_2fsk,
    frame_bits,
    make_frame,
    modulate_2fsk,
)
from sdr8266.formats import write_cf32


class TwoFskTests(unittest.TestCase):
    def _signal(self, *, cfo=0.0, phase=0.0, noise=0.0, seed=8266,
                frame=FSK_FRAME, sample_rate=1116.0, prefix=0):
        signal = modulate_2fsk(
            frame_bits(frame), sample_rate,
            carrier_offset_hz=cfo, phase_rad=phase, noise_rms=noise, seed=seed,
        )
        if prefix:
            # A steady unmodulated preamble-like background exercises the timing
            # search without hiding the test frame behind undefined zero phase.
            phase_axis = np.arange(prefix) * (2 * np.pi * cfo / sample_rate)
            lead = np.exp(1j * phase_axis)
            signal = np.concatenate((lead, signal))
        return signal

    def test_fixed_frame_crc_and_bit_order(self):
        self.assertEqual(FSK_FRAME.hex(), "55d301a5f5")
        self.assertEqual(crc8(bytes.fromhex("d301a5")), 0xF5)
        self.assertEqual(frame_bits()[:8].tolist(), [0, 1, 0, 1, 0, 1, 0, 1])

    def test_decodes_noiseless_frame_without_phase_or_amplitude_reference(self):
        result = decode_2fsk(0.37 * self._signal(cfo=71.0, phase=2.6), 1116.0)
        self.assertEqual(result["result"], "PASS")
        selected = result["selected_candidate"]
        self.assertTrue(selected["crc_valid"])
        self.assertTrue(selected["expected_frame_match"])
        self.assertAlmostEqual(selected["estimated_carrier_offset_hz_record_relative"], 71.0, delta=1.0)
        self.assertAlmostEqual(selected["estimated_deviation_hz_record_relative"],
                               DEFAULT_DEVIATION_HZ, delta=1.0)

    def test_recovers_with_negative_cfo_noise_and_fractional_symbol_period(self):
        result = decode_2fsk(
            self._signal(cfo=-93.0, phase=-1.8, noise=0.12, seed=1802, prefix=137),
            1116.0,
        )
        self.assertEqual(result["result"], "PASS")
        selected = result["selected_candidate"]
        self.assertAlmostEqual(selected["estimated_carrier_offset_hz_record_relative"],
                               -93.0, delta=5.0)
        self.assertAlmostEqual(selected["symbol_rate_bps_estimate"], SYMBOL_RATE_BPS,
                               delta=0.5)
        # Timing is measured from symbol interiors; its edge estimate is only
        # identifiable to the guard aperture without transition-shape modeling.
        self.assertLessEqual(abs(selected["frame_start_sample"] - 137), 8)

    def test_auto_recovers_conjugated_iq_and_reports_original_record_cfo(self):
        original = self._signal(cfo=71.0, phase=1.3, noise=0.03, seed=881)
        inverted = np.conjugate(original)
        result = decode_2fsk(inverted, 1116.0, iq_sense="auto")
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["iq_sense_requested"], "auto")
        self.assertEqual(result["iq_sense_selected"], "inverted")
        self.assertEqual(result["iq_sense_representative"], "inverted")
        self.assertFalse(result["iq_sense_ambiguous"])
        self.assertEqual(result["iq_sense_trials"]["inverted"]["result"], "PASS")
        self.assertNotEqual(result["iq_sense_trials"]["normal"]["result"], "PASS")
        self.assertAlmostEqual(
            result["selected_candidate"]["estimated_carrier_offset_hz_record_relative"],
            -71.0,
            delta=1.0,
        )
        explicit = decode_2fsk(inverted, 1116.0, iq_sense="inverted")
        self.assertEqual(explicit["result"], "PASS")
        self.assertEqual(explicit["iq_sense_selected"], "inverted")

    def test_auto_preserves_frame_recovery_and_reports_both_senses(self):
        normal = self._signal(cfo=27.0)
        mixed = np.concatenate((normal, np.conjugate(normal)))
        result = decode_2fsk(mixed, 1116.0, iq_sense="auto")
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["expected_frame_match"])
        self.assertEqual(result["selected_candidate"]["frame_hex"], FSK_FRAME.hex())
        self.assertTrue(result["iq_sense_ambiguous"])
        self.assertEqual(result["iq_sense_selected"], "ambiguous")
        self.assertIn(result["iq_sense_representative"], ("normal", "inverted"))
        self.assertTrue(result["iq_sense_trials"]["normal"]["expected_frame_match"])
        self.assertTrue(result["iq_sense_trials"]["inverted"]["expected_frame_match"])
        starts = [
            result["iq_sense_trials"][sense]["selected_candidate"]["frame_start_sample"]
            for sense in ("normal", "inverted")
        ]
        self.assertNotEqual(starts[0], starts[1])

    def test_auto_unexpected_crc_frame_in_one_sense_stays_inconclusive(self):
        unexpected = make_frame(sequence=2, payload=0x3C)
        inverted = np.conjugate(self._signal(frame=unexpected, cfo=27.0))
        result = decode_2fsk(inverted, 1116.0, iq_sense="auto")
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertFalse(result["expected_frame_match"])
        self.assertTrue(result["crc_valid"])
        self.assertEqual(result["iq_sense_selected"], "inverted")
        candidate = result["iq_sense_trials"]["inverted"]["selected_candidate"]
        self.assertEqual(candidate["frame_hex"], unexpected.hex())
        self.assertTrue(candidate["crc_valid"])
        self.assertFalse(candidate["expected_frame_match"])
        self.assertNotEqual(result["iq_sense_trials"]["normal"]["result"], "PASS")

    def test_invalid_iq_sense_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "iq_sense"):
            decode_2fsk(self._signal(), 1116.0, iq_sense="swap")

    def test_crc_valid_but_unexpected_profile_is_inconclusive(self):
        other = make_frame(sequence=2, payload=0x3C)
        result = decode_2fsk(self._signal(frame=other, cfo=44.0, noise=0.06), 1116.0)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertTrue(result["crc_valid"])
        self.assertFalse(result["expected_frame_match"])
        self.assertEqual(result["selected_candidate"]["frame_hex"], other.hex())

    def test_noise_only_does_not_pass_crc_frame_gate(self):
        rng = np.random.default_rng(4302)
        noise = (rng.normal(size=4096) + 1j * rng.normal(size=4096)).astype(np.complex64)
        result = decode_2fsk(noise, 1116.0)
        self.assertNotEqual(result["result"], "PASS")
        self.assertFalse(result["crc_valid"])
        self.assertEqual(result["result"], "INCONCLUSIVE")

    def test_truncated_frame_cannot_pass(self):
        complete = self._signal(cfo=25.0)
        result = decode_2fsk(complete[:-100], 1116.0)
        self.assertNotEqual(result["result"], "PASS")

    def test_custom_frame_rejects_invalid_crc(self):
        bad = bytearray(FSK_FRAME)
        bad[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "valid CRC"):
            decode_2fsk(self._signal(), 1116.0, expected_frame=bytes(bad))

    def test_alias_prone_modulation_and_invalid_timing_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "0.45"):
            modulate_2fsk(frame_bits(), 1116.0, deviation_hz=600.0)
        with self.assertRaisesRegex(ValueError, "at least five"):
            decode_2fsk(np.ones(256, dtype=np.complex64), 100.0, symbol_rate_bps=30.0)
        with self.assertRaisesRegex(ValueError, "bounded timing-search"):
            decode_2fsk(self._signal(), 1116.0, clock_search_fraction=0.5)
        with self.assertRaisesRegex(ValueError, "one-dimensional"):
            decode_2fsk(np.zeros((256, 2), dtype=np.complex64), 1116.0)

    def test_cf32_replay_cli_writes_hash_bound_offline_result(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            capture = root / "frame.cf32"
            output = root / "frame.replay.json"
            write_cf32(capture, self._signal(cfo=31.0, phase=0.7), 1116.0,
                       {"claim_class": "SIMULATED", "sample_rate_is_physical_measurement": False})
            completed = subprocess.run(
                [sys.executable, str(ROOT / "tools/replay_2fsk.py"),
                 "--input", str(capture), "--output", str(output),
                 "--iq-sense", "auto"],
                cwd=ROOT, text=True, capture_output=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["result"], "PASS")
            self.assertEqual(report["iq_sense_requested"], "auto")
            self.assertEqual(report["iq_sense_selected"], "normal")
            self.assertFalse(report["iq_sense_ambiguous"])
            self.assertIn("inverted", report["iq_sense_trials"])
            self.assertFalse(report["hardware_accessed"])
            self.assertEqual(report["inputs"]["cf32_file"], capture.name)
            self.assertEqual(len(report["inputs"]["cf32_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
