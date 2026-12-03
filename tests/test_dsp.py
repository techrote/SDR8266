import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import dsp
from sdr8266.formats import read_cf32, read_wav, write_cf32, write_wav


class DSPTests(unittest.TestCase):
    def test_complex_tone_sign_and_tuning_convention(self):
        fs = 48000
        x = dsp.complex_tone(fs, 3000, 0.5)
        hz, db = dsp.spectrum(x, fs)
        self.assertAlmostEqual(float(hz[np.argmax(db)]), 3000, delta=2)
        tuned = dsp.tune(x, fs, 3000)
        self.assertGreater(abs(np.mean(tuned)), 0.999)

    def test_am_demod_recovers_expected_audio_tone(self):
        fs = 48000
        t = np.arange(fs) / fs
        audio = 0.4 * np.sin(2 * np.pi * 1000 * t)
        iq = dsp.am_modulate(audio, modulation_index=0.6)
        recovered = dsp.am_demodulate(iq, fs, cutoff_hz=3000, taps=65)[256:]
        hz, db = dsp.spectrum(recovered.astype(np.complex128), fs)
        self.assertAlmostEqual(abs(float(hz[np.argmax(db)])), 1000, delta=2)
        amp = float(np.sqrt(2) * dsp.rms(recovered))
        self.assertAlmostEqual(amp, 0.6, delta=0.02)

    def test_nfm_phase_difference_matches_known_audio(self):
        fs = 48000
        t = np.arange(fs) / fs
        audio = np.sin(2 * np.pi * 800 * t)
        iq = dsp.nfm_modulate(audio, fs, deviation_hz=1200)
        recovered = dsp.nfm_demodulate(iq, fs, 1200, cutoff_hz=3000, taps=65)
        delay = 32  # (taps - 1) / 2 samples for this linear-phase FIR.
        ref = audio[256 - delay:-delay]
        got = recovered[256:]
        corr = np.corrcoef(ref, got)[0, 1]
        self.assertGreater(corr, 0.995)
        self.assertAlmostEqual(float(np.sqrt(2) * dsp.rms(got)), 1.0, delta=0.03)

    def test_ssb_suppresses_opposite_complex_sideband(self):
        fs = 48000
        t = np.arange(fs) / fs
        audio = np.cos(2 * np.pi * 1200 * t)
        usb = dsp.ssb_modulate(audio, "usb")
        lsb = dsp.ssb_modulate(audio, "lsb")
        spec_usb = np.fft.fft(usb)
        spec_lsb = np.fft.fft(lsb)
        pos, neg = abs(spec_usb[1200]), abs(spec_usb[-1200])
        self.assertGreater(pos / max(neg, 1e-12), 1e8)
        self.assertGreater(abs(spec_lsb[-1200]) / max(abs(spec_lsb[1200]), 1e-12), 1e8)

    def test_dc_iq_imbalance_quantization_and_seeded_noise(self):
        x = dsp.complex_tone(12000, 900, 0.25, amplitude=1.2) + (0.1 + 0.2j)
        corrected = dsp.dc_correct(x)
        self.assertLess(abs(np.mean(corrected)), 1e-12)
        distorted = dsp.add_iq_imbalance(corrected, gain_error=0.05, phase_error_deg=3)
        q = dsp.quantize_iq(distorted, bits=4, full_scale=1.0)
        self.assertLessEqual(float(np.max(np.abs(q.real))), 1.0)
        a = dsp.add_awgn(q, 20, seed=77)
        b = dsp.add_awgn(q, 20, seed=77)
        np.testing.assert_array_equal(a, b)

    def test_resample_retains_tone_and_sample_count(self):
        fs_in = 48000
        t = np.arange(4800) / fs_in
        x = np.sin(2 * np.pi * 2000 * t)
        out = dsp.resample_sinc(x, fs_in, 24000)
        self.assertEqual(out.size, 2400)
        hz = np.fft.rfftfreq(out.size, 1 / 24000)
        amplitude = np.abs(np.fft.rfft(out * np.hanning(out.size)))
        self.assertAlmostEqual(float(hz[np.argmax(amplitude)]), 2000, delta=10)

    def test_resample_lowpass_suppresses_alias_without_losing_passband(self):
        fs_in = 192000
        duration = 0.4
        t = np.arange(int(fs_in * duration), dtype=np.float64) / fs_in
        passband = 0.4 * np.sin(2 * np.pi * 2000 * t)
        stopband = 0.4 * np.sin(2 * np.pi * 30000 * t)
        out = dsp.resample_sinc(passband + stopband, fs_in, 48000, cutoff_hz=8000)
        trim = 960  # 20 ms at each edge, fixed before observing the result.
        core = out[trim:-trim]
        sample_times = np.arange(trim, out.size - trim, dtype=np.float64) / 48000

        def peak_at(samples, frequency_hz):
            return 2.0 * abs(np.mean(
                samples * np.exp(-2j * np.pi * frequency_hz * sample_times)))

        pass_peak = peak_at(core, 2000)
        alias_peak = peak_at(core, 18000)  # 30 kHz folds to 18 kHz at 48 kHz.
        self.assertAlmostEqual(pass_peak, 0.4, delta=0.01)
        self.assertLess(alias_peak / pass_peak, 0.001)  # at least 60 dB suppression

    def test_large_ratio_resample_preserves_capture_duration(self):
        fs_in = 40_000_000
        count_in = 400_123
        duration_in = count_in / fs_in
        t = np.arange(count_in, dtype=np.float64) / fs_in
        x = np.sin(2 * np.pi * 5000 * t)
        out = dsp.resample_sinc(x, fs_in, 48000, cutoff_hz=10000)
        expected_count = max(1, int(round(count_in * 48000 / fs_in)))

        self.assertEqual(out.size, expected_count)
        self.assertLessEqual(abs(out.size / 48000 - duration_in), 0.5 / 48000)

    def test_resample_rejects_cutoffs_outside_valid_nyquist_range(self):
        samples = np.ones(64, dtype=np.float64)
        for cutoff_hz in (0.0, -1.0, float("nan"), 24_000.0):
            with self.subTest(cutoff_hz=cutoff_hz):
                with self.assertRaisesRegex(ValueError, "cutoff_hz"):
                    dsp.resample_sinc(samples, 48_000, 48_000,
                                      cutoff_hz=cutoff_hz)

    def test_resample_rejects_cutoff_that_exceeds_kernel_limit(self):
        samples = np.ones(64, dtype=np.float64)
        with self.assertRaisesRegex(ValueError, "16,385-tap limit"):
            dsp.resample_sinc(
                samples, 40_000_000, 48_000, cutoff_hz=1e-9,
            )

    def test_resample_rejects_underflowed_cutoff_ratio(self):
        samples = np.ones(64, dtype=np.float64)
        with self.assertRaisesRegex(ValueError, "cutoff/rate ratio"):
            dsp.resample_sinc(
                samples, 40_000_000, 48_000, cutoff_hz=1e-320,
            )

    def test_fir_group_delay_and_spectrum(self):
        fs = 16000
        low = dsp.complex_tone(fs, 500, 0.4)
        high = dsp.complex_tone(fs, 5000, 0.4)
        h = dsp.design_lowpass(1500, fs, 65)
        y_low = dsp.fir_filter(low, h)[128:]
        y_high = dsp.fir_filter(high, h)[128:]
        self.assertGreater(dsp.rms(y_low), 0.65)
        self.assertLess(dsp.rms(y_high), 0.03)

    def test_cf32_metadata_and_conservative_wav_roundtrip(self):
        iq = dsp.complex_tone(8000, 500, 0.1, amplitude=0.4)
        with tempfile.TemporaryDirectory() as temp:
            cf, meta = write_cf32(Path(temp) / "capture.cf32", iq, 8000,
                                  {"fixture": "unit-test"})
            reread, info = read_cf32(cf)
            self.assertEqual(info["fixture"], "unit-test")
            np.testing.assert_allclose(reread, iq, rtol=1e-7, atol=1e-7)
            wav = write_wav(Path(temp) / "audio.wav", np.ones(800), 8000)
            audio, rate = read_wav(wav)
            self.assertEqual(rate, 8000)
            self.assertLessEqual(float(np.max(np.abs(audio))), 0.501)
            self.assertTrue(meta.is_file())


if __name__ == "__main__":
    unittest.main()
