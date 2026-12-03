import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from sdr8266 import dsp
from sdr8266.formats import read_wav, write_wav
from workbench import SDRWorkbench


class _Value:
    def __init__(self, value=None):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class WorkbenchAudioTests(unittest.TestCase):
    def make_app(self, count, rate):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.dsp = dsp
        app.iq = np.zeros(count, dtype=np.complex128)
        app.rate = float(rate)
        app.mode_var = _Value("AM")
        app.offset_var = _Value("0")
        app.cutoff_var = _Value("3000")
        app.min_replay_ms_var = _Value("250")
        app.deviation_var = _Value("1500")
        app.beat_var = _Value("700")
        app.gain_var = _Value(0.0)
        app.metadata = {
            "sample_rate_hz_user_supplied": float(rate),
            "sample_rate_is_physical_measurement": False,
            "gap_count": None,
            "dropped_samples": None,
        }
        app.data_origin = "CAPTURE REPLAY"
        app.source_name = "test.raw32"
        app.audio = np.empty(0, dtype=np.float64)
        app.audio_delay = 0
        app.audio_output_rate_hz = float(app.AUDIO_OUTPUT_RATE_HZ)
        app.audio_duration_s = 0.0
        app.audio_source_duration_s = 0.0
        app.audio_minimum_duration_s = app.MIN_AUDIO_DURATION_S
        app.audio_status = "NOT-PROCESSED"
        app.last_report = {}
        app.write_wav = Mock()
        app._wav_tmp = Path("monitor.wav")
        app.logs = []
        app._log = app.logs.append
        return app

    def prepare_apply(self, app):
        app.figure = SimpleNamespace(canvas=Mock())
        app.ax_spectrum = Mock()
        app.ax_waterfall = Mock()
        app._waterfall = Mock(return_value=(
            np.linspace(-12, 12, 64), np.asarray([0.005, 0.015]),
            np.zeros((2, 64), dtype=np.float64)))
        app._frequency_view_limits = None
        app.status_var = _Value("")
        app.processing_var = _Value("")
        app._refresh_diagnostics = Mock()

    def test_apply_reports_output_rate_duration_and_assumed_input_rate(self):
        app = self.make_app(9600, 24000)
        self.prepare_apply(app)

        app.apply()

        self.assertEqual(app._sample_rate_basis_label(), "assumed")
        self.assertEqual(app.last_report["sample_rate_basis"], "assumed")
        self.assertEqual(app.last_report["audio_sample_rate_hz"], 48000.0)
        self.assertEqual(app.last_report["audio_samples"], 19200)
        self.assertAlmostEqual(app.last_report["audio_source_duration_s"], 0.4)
        self.assertAlmostEqual(app.last_report["audio_duration_s"], 0.4)
        self.assertEqual(app.last_report["audio_minimum_duration_s"], 0.25)
        self.assertEqual(app.last_report["audio_status"], "READY")
        self.assertIn("48 kHz", app.processing_var.value)
        self.assertIn("READY", app.processing_var.value)

    def test_apply_preserves_measured_input_rate_basis_in_receipt(self):
        app = self.make_app(9600, 24000)
        app.metadata.pop("sample_rate_hz_user_supplied")
        app.metadata["sample_rate_is_physical_measurement"] = True
        self.prepare_apply(app)

        app.apply()

        self.assertEqual(app.last_report["sample_rate_basis"], "measured")

    def test_selected_minimum_changes_ready_disposition_and_receipt(self):
        app = self.make_app(4800, 24000)
        app.min_replay_ms_var.set("100")
        self.prepare_apply(app)

        app.apply()

        self.assertEqual(app.last_report["audio_status"], "READY")
        self.assertAlmostEqual(app.last_report["audio_minimum_duration_s"], 0.1)

    def test_apply_marks_short_capture_too_short_and_keeps_duration(self):
        app = self.make_app(4096, 40_000_000)
        self.prepare_apply(app)

        app.apply()

        self.assertEqual(app.last_report["audio_status"], "TOO-SHORT")
        self.assertEqual(app.last_report["audio_samples"], 5)
        self.assertAlmostEqual(app.last_report["audio_source_duration_s"], 4096 / 40_000_000)
        self.assertLessEqual(
            abs(app.last_report["audio_duration_s"] - app.last_report["audio_source_duration_s"]),
            0.5 / 48000,
        )
        self.assertIn("TOO-SHORT", app.processing_var.value)

    def test_short_capture_export_does_not_prompt_or_write_wav(self):
        app = self.make_app(4096, 40_000_000)

        with patch("workbench.filedialog.asksaveasfilename") as save_dialog, \
             patch("workbench.messagebox.showerror") as show_error:
            app.save_audio()

        save_dialog.assert_not_called()
        app.write_wav.assert_not_called()
        show_error.assert_called_once()
        self.assertIn("TOO-SHORT", show_error.call_args.args[1])

    def test_short_capture_playback_does_not_start_audio(self):
        app = self.make_app(4096, 40_000_000)
        winsound = Mock()

        with patch.dict(sys.modules, {"winsound": winsound}), \
             patch("workbench.messagebox.showerror") as show_error:
            app.play_audio()

        app.write_wav.assert_not_called()
        winsound.PlaySound.assert_not_called()
        show_error.assert_called_once()
        self.assertIn("TOO-SHORT", show_error.call_args.args[1])

    def test_one_millisecond_setting_allows_only_captures_at_or_above_floor(self):
        too_short = self.make_app(39_999, 40_000_000)
        too_short.min_replay_ms_var.set("1")
        too_short._process_audio()
        self.assertEqual(too_short.audio_status, "TOO-SHORT")
        self.assertAlmostEqual(too_short.audio_source_duration_s, 0.999975e-3)

        at_floor = self.make_app(40_000, 40_000_000)
        at_floor.min_replay_ms_var.set("1")
        at_floor._process_audio()
        self.assertEqual(at_floor.audio_status, "READY")
        self.assertEqual(at_floor.audio.size, 48)

    def test_minimum_cannot_be_set_below_one_millisecond(self):
        app = self.make_app(4096, 40_000_000)
        app.min_replay_ms_var.set("0")

        with self.assertRaisesRegex(ValueError, "between 1 and 60,000 ms"):
            app._process_audio()
        app.write_wav.assert_not_called()

    def test_invalid_minimum_replay_duration_is_rejected_before_dsp(self):
        app = self.make_app(4096, 40_000_000)
        for value in ("0", "-1", "60001", "nan", "not-a-number"):
            with self.subTest(value=value):
                app.min_replay_ms_var.set(value)
                with self.assertRaisesRegex(ValueError, "minimum replay duration"):
                    app._process_audio()

    def test_long_enough_capture_starts_48khz_playback(self):
        app = self.make_app(9600, 24000)
        winsound = Mock(SND_FILENAME=2, SND_ASYNC=1)

        with patch.dict(sys.modules, {"winsound": winsound}), \
             patch("workbench.messagebox.showerror") as show_error:
            app.play_audio()

        show_error.assert_not_called()
        app.write_wav.assert_called_once()
        path, audio, rate = app.write_wav.call_args.args[:3]
        self.assertEqual(path, app._wav_tmp)
        self.assertEqual(audio.size, 19200)
        self.assertEqual(rate, 48000)
        self.assertEqual(app.write_wav.call_args.kwargs["peak"], 0.25)
        winsound.PlaySound.assert_called_once_with(
            str(app._wav_tmp), winsound.SND_FILENAME | winsound.SND_ASYNC)

    def test_audio_export_writes_48khz_pcm16_and_limited_provenance_sidecar(self):
        app = self.make_app(9600, 24000)
        app.write_wav = write_wav
        app.data_origin = "SYNTHETIC"
        app.metadata["claim_class"] = "HOST-SYNTHETIC-ANALYTIC"

        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "audio.wav"
            with patch("workbench.filedialog.asksaveasfilename", return_value=str(wav_path)):
                app.save_audio()

            self.assertTrue(wav_path.is_file())
            sidecar_path = Path(f"{wav_path}.json")
            self.assertTrue(sidecar_path.is_file())
            audio, rate = read_wav(wav_path)
            self.assertEqual(rate, 48000)
            self.assertEqual(audio.size, 19200)
            with wave.open(str(wav_path), "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getsampwidth(), 2)
                self.assertEqual(wav.getcomptype(), "NONE")

            sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
            self.assertEqual(sidecar, {
                "schema": "SDR8266-WAV-PROVENANCE-1",
                "audio_format": "mono PCM16",
                "input_sample_rate_hz": 24000.0,
                "input_sample_rate_basis": "generated",
                "input_sample_count": 9600,
                "input_duration_s": 0.4,
                "output_sample_rate_hz": 48000.0,
                "output_sample_count": 19200,
                "output_duration_s": 0.4,
                "mode": "AM",
                "audio_cutoff_hz": 3000.0,
                "audio_gain_db": 0.0,
                "filter_delay_samples_trimmed": 64,
                "minimum_replay_duration_s": 0.25,
                "status": "READY",
                "claim_class": "HOST-SYNTHETIC-ANALYTIC",
            })


if __name__ == "__main__":
    unittest.main()
