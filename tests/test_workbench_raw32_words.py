from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest
import zlib
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_word_view import (
    raw32_word_page,
    raw32_word_page_count,
    read_raw32_word_view,
)
from sdr8266.rawburst_replay import RAW32_ENCODING, RAW32_NORMALIZATION, read_raw32

sys.path.insert(0, str(ROOT / "tools"))
from workbench import SDRWorkbench
from qualify_workbench_layout import sizes_for_screen


class _Button:
    def __init__(self) -> None:
        self.state = "disabled"

    def configure(self, **kwargs) -> None:
        self.state = kwargs.get("state", self.state)


class _Window:
    def __init__(self) -> None:
        self.title_text = ""

    def title(self, text: str) -> None:
        self.title_text = text


class _Label:
    def __init__(self) -> None:
        self.text = ""

    def configure(self, **kwargs) -> None:
        self.text = kwargs.get("text", self.text)


class Raw32WordViewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_capture(self, path: Path, words: list[int], sequence: int = 1) -> None:
        payload = b"".join(word.to_bytes(4, "little") for word in words)
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        receipt = {
            "result": "PASS",
            "encoding": RAW32_ENCODING,
            "complex_convention": "I=A/512, Q=-B/512",
            "normalization": RAW32_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000,
            "sample_rate_is_physical_measurement": False,
            "continuity_status": "finite snapshot; clock unmeasured",
            "radio_state_after_capture": "off",
            "sample_count": len(words),
            "received_sample_count": len(words),
            "capture_sequence": sequence,
            "payload_bytes": len(payload),
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
            "payload_crc32_algorithm": (
                "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"),
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "capture_end_checks": {
                "changed": len(words), "outside": 0, "guard": 0, "radio_off": 1,
            },
            "device": {
                "firmware": "sdr8266-rawburst",
                "version": "0.1.7",
                "chip": "ESP8266EX",
                "flash_bytes": 4_194_304,
                "cpu_mhz": 80,
                "capture_map_safe": True,
                "raw32_capable": True,
                "raw32_encoding": RAW32_ENCODING,
            },
        }
        path.write_bytes(payload)
        Path(f"{path}.capture.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf-8")

    def _workbench_for_file(self, path: Path) -> SDRWorkbench:
        iq, metadata = read_raw32(path)
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = False
        app._sample_generation = 4
        app._frequency_view_limits = None
        app.read_raw32 = Mock(return_value=(iq, metadata))
        app.read_raw32_word_view = read_raw32_word_view
        app.read_cap20 = Mock()
        app.read_cf32 = Mock()
        app.iq = np.asarray([9 + 9j])
        app.metadata = {"sample_rate_hz": 24_000.0}
        app.rate = 24_000.0
        app.source_name = "prior.cf32"
        app.data_origin = "REPLAY"
        app.capture_receipt = None
        app.logs = []
        app._diag_text = None
        app._log = app.logs.append
        app.apply = Mock()
        app._raw32_words_button = _Button()
        app._raw32_word_window = None
        app.root = object()
        app.serial_state = "offline"
        app.connect_device = Mock()
        app.capture_with_operator_source = Mock()
        with patch("workbench.filedialog.askopenfilename", return_value=str(path)), \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()
        show_error.assert_not_called()
        return app

    def test_reader_preserves_exact_words_and_paging_shows_opaque_bit_context(self) -> None:
        words = [0x01234567, 0x80000000, 0xFFFFFFFF]
        path = self.root / "words.raw32"
        self.write_capture(path, words)

        view = read_raw32_word_view(path)
        self.assertEqual(view.words, tuple(words))
        self.assertEqual(view.payload_sha256, hashlib.sha256(path.read_bytes()).hexdigest().upper())
        self.assertEqual(view.metadata["sample_count"], 3)
        self.assertEqual(raw32_word_page_count(3, 2), 2)

        first = raw32_word_page(view.words, 0, 2)
        second = raw32_word_page(view.words, 1, 2)
        self.assertEqual(
            [(row.index, row.word_hex, row.opaque_bits) for row in first],
            [(0, "01234567", "00000001001000110100010101100111"),
             (1, "80000000", "10000000000000000000000000000000")],
        )
        self.assertEqual(
            [(row.index, row.word_hex, row.opaque_bits) for row in second],
            [(2, "FFFFFFFF", "11111111111111111111111111111111")],
        )
        with self.assertRaisesRegex(ValueError, "outside"):
            raw32_word_page(view.words, 2, 2)

    def test_raw32_load_enables_word_view_and_non_raw_load_clears_it(self) -> None:
        path = self.root / "capture.raw32"
        self.write_capture(path, [0x01020304, 0xAABBCCDD])
        app = self._workbench_for_file(path)

        self.assertEqual(app.current_raw32_path, path.resolve())
        self.assertEqual(app._raw32_words, (0x01020304, 0xAABBCCDD))
        self.assertEqual(app._raw32_words_button.state, "normal")
        self.assertEqual(app.serial_state, "offline")
        app.connect_device.assert_not_called()
        app.capture_with_operator_source.assert_not_called()

        previous_words = app._raw32_words
        app.read_raw32 = Mock(side_effect=ValueError("changed capture rejected"))
        with patch("workbench.filedialog.askopenfilename",
                   return_value=str(self.root / "invalid.raw32")), \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()
        show_error.assert_called_once()
        self.assertEqual(app.current_raw32_path, path.resolve())
        self.assertEqual(app._raw32_words, previous_words)
        self.assertEqual(app._raw32_words_button.state, "normal")

        app.read_cf32 = Mock(return_value=(
            np.asarray([1 + 2j], dtype=np.complex64),
            {"sample_rate_hz": 12_000.0},
        ))
        with patch("workbench.filedialog.askopenfilename",
                   return_value=str(self.root / "replacement.cf32")), \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()

        show_error.assert_not_called()
        self.assertIsNone(app.current_raw32_path)
        self.assertEqual(app._raw32_words, ())
        self.assertEqual(app._raw32_words_button.state, "disabled")

    def test_reloading_raw32_updates_an_open_modeless_view_and_resets_page(self) -> None:
        first = self.root / "first.raw32"
        second = self.root / "second.raw32"
        self.write_capture(first, [0x00000001])
        self.write_capture(second, [0x00000002])
        first_view = read_raw32_word_view(first)
        second_view = read_raw32_word_view(second)
        app = SDRWorkbench.__new__(SDRWorkbench)
        app._raw32_words_button = _Button()
        app._raw32_word_window = _Window()
        app._raw32_word_identity_label = _Label()
        app._raw32_page_index = 7
        app._raw32_word_window_is_open = Mock(return_value=True)
        app._render_raw32_word_page = Mock()

        app._set_raw32_word_source(first, first_view)
        app._set_raw32_word_source(second, second_view)

        self.assertEqual(app._raw32_word_window.title_text, "RAW32 words · second.raw32")
        self.assertIn(second_view.payload_sha256, app._raw32_word_identity_label.text)
        self.assertEqual(app._raw32_page_index, 0)
        self.assertEqual(app._raw32_words, second_view.words)
        self.assertEqual(app._raw32_words_button.state, "normal")
        self.assertEqual(app._render_raw32_word_page.call_count, 2)

    def test_detail_open_revalidates_payload_and_receipt_identity(self) -> None:
        for changed_part in ("payload", "receipt"):
            with self.subTest(changed_part=changed_part):
                path = self.root / f"changed-{changed_part}.raw32"
                self.write_capture(path, [0x11223344, 0x55667788])
                app = self._workbench_for_file(path)

                if changed_part == "payload":
                    self.write_capture(path, [0x11223345, 0x55667788])
                else:
                    receipt_path = Path(f"{path}.capture.json")
                    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                    receipt["continuity_status"] = "edited after replay"
                    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

                with patch("workbench.messagebox.showerror") as show_error:
                    app.open_raw32_word_view()

                show_error.assert_called_once()
                self.assertIn("RAW32 word view unavailable", show_error.call_args.args[0])
                self.assertIsNone(app.current_raw32_path)
                self.assertEqual(app._raw32_words, ())
                self.assertEqual(app._raw32_words_button.state, "disabled")
                app.connect_device.assert_not_called()
                app.capture_with_operator_source.assert_not_called()

    def test_real_tk_word_window_fits_pages_and_leaves_plot_modeless(self) -> None:
        try:
            probe = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"native Tk display is unavailable: {exc}")
        try:
            screen_width, screen_height = probe.winfo_screenwidth(), probe.winfo_screenheight()
        finally:
            probe.destroy()
        try:
            sizes = sizes_for_screen(screen_width, screen_height)
        except RuntimeError as exc:
            self.skipTest(str(exc))

        path = self.root / "layout.raw32"
        self.write_capture(path, [((index * 0x01020304) & 0xFFFFFFFF)
                                  for index in range(45)])
        for name, geometry, min_plot_width, min_plot_height in sizes:
            with self.subTest(main_window_size=name):
                app = None
                try:
                    with patch("sdr8266.serialbench.candidates", return_value=[]):
                        app = SDRWorkbench(ROOT, geometry)
                    root = app.root
                    root.attributes("-alpha", 0.0)
                    root.deiconify()
                    root.update()
                    plot = app.canvas.get_tk_widget()
                    title = next(widget for widget in root.winfo_children()
                                 if widget.grid_info().get("row") == 0)
                    self.assertLessEqual(title.winfo_reqwidth(), title.winfo_width())
                    self.assertGreaterEqual(plot.winfo_width(), min_plot_width)
                    self.assertGreaterEqual(plot.winfo_height(), min_plot_height)

                    with patch("workbench.filedialog.askopenfilename",
                               return_value=str(path)):
                        app.load_file()
                    plot_geometry = plot.winfo_geometry()
                    plot_limits = app.ax_spectrum.get_xlim()
                    app.open_raw32_word_view()
                    window = app._raw32_word_window
                    self.assertIsNotNone(window)
                    window.attributes("-alpha", 0.0)
                    root.update()

                    self.assertTrue(window.winfo_viewable())
                    self.assertIsNone(root.grab_current())
                    header = window.winfo_children()[0]
                    header_text = header.winfo_children()[0].cget("text")
                    self.assertIn("little-endian", header_text)
                    self.assertIn(app._raw32_source_identity[0],
                                  app._raw32_word_identity_label.cget("text"))
                    x, y = window.winfo_rootx(), window.winfo_rooty()
                    self.assertGreaterEqual(x, 0)
                    self.assertGreaterEqual(y, 0)
                    self.assertLessEqual(x + window.winfo_width(), screen_width)
                    self.assertLessEqual(y + window.winfo_height(), screen_height)
                    self.assertEqual(plot.winfo_geometry(), plot_geometry)
                    self.assertEqual(app.ax_spectrum.get_xlim(), plot_limits)

                    app._raw32_next_button.invoke()
                    root.update_idletasks()
                    self.assertIn("Page 2 / 3", app._raw32_word_page_label.cget("text"))
                    first_item = app._raw32_word_tree.get_children()[0]
                    self.assertEqual(
                        app._raw32_word_tree.item(first_item, "values")[0], "20")
                    app._raw32_previous_button.invoke()
                    root.update_idletasks()
                    self.assertIn("Page 1 / 3", app._raw32_word_page_label.cget("text"))
                    app.hide_raw32_word_view()
                    self.assertFalse(window.winfo_viewable())
                    app.open_raw32_word_view()
                    root.update_idletasks()
                    self.assertTrue(window.winfo_viewable())
                finally:
                    if app is not None:
                        app.root.destroy()


if __name__ == "__main__":
    unittest.main()
