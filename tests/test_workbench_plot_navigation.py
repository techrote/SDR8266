from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from tools.workbench import (
    SDRWorkbench,
    pan_frequency_limits,
    zoom_frequency_limits,
)


class _Axis:
    def __init__(self, limits: tuple[float, float]) -> None:
        self.limits = limits

    def get_xlim(self) -> tuple[float, float]:
        return self.limits

    def set_xlim(self, left: float, right: float) -> None:
        self.limits = (left, right)


class _Value:
    def __init__(self, value: str) -> None:
        self.value = value

    def get(self) -> str:
        return self.value

    def set(self, value: str) -> None:
        self.value = value


class WorkbenchPlotNavigationTests(unittest.TestCase):
    def test_pointer_centered_zoom_keeps_anchor_and_stays_within_full_band(self):
        limits = zoom_frequency_limits((-10.0, 10.0), 5.0, 0.5, (-12.0, 12.0))
        self.assertEqual(limits, (-2.5, 7.5))
        self.assertAlmostEqual(limits[0] + 0.75 * (limits[1] - limits[0]), 5.0)

        edge_limits = zoom_frequency_limits((-12.0, 12.0), 12.0, 0.5,
                                            (-12.0, 12.0))
        self.assertEqual(edge_limits, (0.0, 12.0))

    def test_zoom_out_and_pan_clamp_to_full_band_without_changing_window_width(self):
        zoomed_out = zoom_frequency_limits((-4.0, 4.0), 0.0, 10.0,
                                           (-12.0, 12.0))
        self.assertEqual(zoomed_out, (-12.0, 12.0))

        shifted = pan_frequency_limits((-5.0, 5.0), 4.0, (-12.0, 12.0))
        self.assertEqual(shifted, (-1.0, 9.0))
        edge_clamped = pan_frequency_limits((-5.0, 5.0), 20.0, (-12.0, 12.0))
        self.assertEqual(edge_clamped, (2.0, 12.0))

    def test_invalid_view_geometry_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "increasing"):
            zoom_frequency_limits((1.0, 1.0), 1.0, 0.8, (-12.0, 12.0))
        with self.assertRaisesRegex(ValueError, "positive"):
            zoom_frequency_limits((-1.0, 1.0), 0.0, 0.0, (-12.0, 12.0))
        with self.assertRaisesRegex(ValueError, "finite"):
            pan_frequency_limits((-1.0, 1.0), float("nan"), (-12.0, 12.0))

    def _app(self) -> SDRWorkbench:
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.rate = 24_000.0
        app.ax_spectrum = _Axis((-5.0, 5.0))
        app.ax_waterfall = _Axis((-5.0, 5.0))
        app.figure = SimpleNamespace(canvas=SimpleNamespace(draw_idle=Mock()))
        app._frequency_view_limits = (-5.0, 5.0)
        app._plot_pan_start = None
        return app

    def test_scroll_over_either_plot_zooms_both_shared_views(self):
        app = self._app()
        app._on_plot_scroll(SimpleNamespace(
            inaxes=app.ax_waterfall, xdata=0.0, step=1, button="up"))

        expected = (-4.0, 4.0)
        self.assertEqual(app.ax_spectrum.get_xlim(), expected)
        self.assertEqual(app._frequency_view_limits, expected)
        app.figure.canvas.draw_idle.assert_called_once()

    def test_scroll_and_button_input_outside_plot_axes_is_ignored(self):
        app = self._app()
        outside = object()
        app._on_plot_scroll(SimpleNamespace(
            inaxes=outside, xdata=0.0, step=1, button="up"))
        app._on_plot_press(SimpleNamespace(
            inaxes=outside, xdata=0.0, button=1, dblclick=False))
        app._on_plot_press(SimpleNamespace(
            inaxes=app.ax_spectrum, xdata=0.0, button=3, dblclick=False))

        self.assertEqual(app.ax_spectrum.get_xlim(), (-5.0, 5.0))
        self.assertIsNone(app._plot_pan_start)
        app.figure.canvas.draw_idle.assert_not_called()

    def test_left_drag_pans_across_shared_axes_and_release_ends_gesture(self):
        app = self._app()
        app._on_plot_press(SimpleNamespace(
            inaxes=app.ax_spectrum, xdata=0.0, button=1, dblclick=False))
        app._on_plot_motion(SimpleNamespace(
            inaxes=app.ax_waterfall, xdata=-2.0))
        self.assertEqual(app.ax_spectrum.get_xlim(), (-3.0, 7.0))
        self.assertEqual(app._frequency_view_limits, (-3.0, 7.0))

        app._on_plot_release(SimpleNamespace(button=1))
        app._on_plot_motion(SimpleNamespace(
            inaxes=app.ax_spectrum, xdata=-4.0))
        self.assertEqual(app.ax_spectrum.get_xlim(), (-3.0, 7.0))
        self.assertIsNone(app._plot_pan_start)

    def test_double_click_restores_full_band(self):
        app = self._app()
        app._on_plot_press(SimpleNamespace(
            inaxes=app.ax_waterfall, xdata=0.0, button=1, dblclick=True))

        self.assertEqual(app.ax_spectrum.get_xlim(), (-12.0, 12.0))
        self.assertEqual(app._frequency_view_limits, (-12.0, 12.0))
        self.assertIsNone(app._plot_pan_start)
        app.figure.canvas.draw_idle.assert_called_once()

    def test_dsp_apply_preserves_zoomed_frequency_view(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.iq = np.ones(16, dtype=np.complex128)
        app.rate = 24_000.0
        app.metadata = {"gap_count": None, "dropped_samples": None}
        app.data_origin = "CAPTURE REPLAY"
        app.source_name = "capture.cap20"
        app.mode_var = _Value("NFM")
        app.offset_var = _Value("0")
        app.cutoff_var = _Value("3000")
        app.deviation_var = _Value("1500")
        app.beat_var = _Value("700")
        app.gain_var = SimpleNamespace(get=lambda: -12.0)
        app._frequency_view_limits = (-2.0, 3.0)
        app.ax_spectrum = SimpleNamespace(
            clear=Mock(), plot=Mock(), axvline=Mock(), set_ylabel=Mock(),
            set_title=Mock(), set_xlim=Mock(), grid=Mock(),
        )
        app.ax_waterfall = SimpleNamespace(
            clear=Mock(), imshow=Mock(), set_ylabel=Mock(), set_xlabel=Mock(),
            set_yticks=Mock(), set_yticklabels=Mock(),
            set_xlim=Mock(),
        )
        app.figure = SimpleNamespace(canvas=SimpleNamespace(draw_idle=Mock()))
        app.dsp = SimpleNamespace(spectrum=Mock(return_value=(
            np.asarray([-1.0, 0.0, 1.0]), np.asarray([-30.0, -20.0, -30.0]),
        )))
        app._process_audio = Mock(return_value=np.zeros(16))
        app._waterfall = Mock(return_value=(
            np.asarray([-1.0, 0.0, 1.0]), np.asarray([0.00025, 0.00075]),
            np.zeros((2, 3)),
        ))
        app.processing_var = _Value("")
        app.status_var = _Value("")
        app.audio_delay = 64
        app.audio_output_rate_hz = 48_000.0
        app.audio_duration_s = 16 / 48_000.0
        app.audio_source_duration_s = 16 / 24_000.0
        app.audio_status = "TOO-SHORT"
        app.last_report = {}
        app._refresh_diagnostics = Mock()

        app.apply()

        self.assertEqual(app._frequency_view_limits, (-2.0, 3.0))
        app.ax_spectrum.set_xlim.assert_called_with(-2.0, 3.0)
        app.ax_waterfall.set_xlim.assert_called_with(-2.0, 3.0)
        app.ax_waterfall.set_yticks.assert_called_once_with([0.5, 1.5])
        app.ax_waterfall.set_yticklabels.assert_called_once_with(["250", "750"])
        app.ax_waterfall.set_ylabel.assert_called_once_with(
            "Capture time · µs (metadata Fs)"
        )

    def test_waterfall_time_centres_are_absolute_when_only_the_tail_is_shown(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.iq = np.ones(100_000, dtype=np.complex128)
        app.rate = 40_000_000.0
        from sdr8266.spectrogram import finite_spectrogram
        app.finite_spectrogram = finite_spectrogram

        frequencies, times, matrix = app._waterfall()

        frame_count = 1 + (app.iq.size - 1024) // 512
        first_start = (frame_count - 100) * 512
        last_start = (frame_count - 1) * 512
        self.assertEqual(matrix.shape, (100, 1024))
        self.assertEqual(frequencies.size, matrix.shape[1])
        self.assertAlmostEqual(times[0], (first_start + 511.5) / app.rate)
        self.assertAlmostEqual(times[-1], (last_start + 511.5) / app.rate)

    def test_new_synthetic_input_resets_frequency_view(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.rate = 24_000.0
        app.fixtures = SimpleNamespace(make_fixture=Mock(return_value=(
            np.asarray([1.0 + 0.0j]), {"sample_rate_hz": 24_000.0},
        )))
        app._sample_generation = 3
        app._frequency_view_limits = (-2.0, 3.0)
        app.iq = np.asarray([0.0 + 0.0j])
        app.metadata = {}
        app.source_name = "old capture"
        app.data_origin = "CAPTURE REPLAY"
        app.capture_receipt = {"result": "PASS"}
        app.mode_var = _Value("AM")
        app.deviation_var = _Value("0")
        app.cutoff_var = _Value("0")
        app.offset_var = _Value("0")
        app._log = Mock()
        app.apply = Mock()

        app.make_synthetic()

        self.assertIsNone(app._frequency_view_limits)
        self.assertEqual(app._sample_generation, 4)
        app.apply.assert_called_once()


if __name__ == "__main__":
    unittest.main()
