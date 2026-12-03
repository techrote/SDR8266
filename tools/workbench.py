#!/usr/bin/env python3
"""Replay-first, receive-only Windows SDR8266 research instrument."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

if TYPE_CHECKING:
    from sdr8266.raw32_word_view import Raw32WordView


def zoom_frequency_limits(current: tuple[float, float], anchor: float,
                          factor: float,
                          bounds: tuple[float, float]) -> tuple[float, float]:
    """Zoom a shared baseband-frequency window around the pointer, within bounds."""
    left, right = map(float, current)
    bound_left, bound_right = map(float, bounds)
    if not all(math.isfinite(value) for value in
               (left, right, anchor, factor, bound_left, bound_right)):
        raise ValueError("plot limits, anchor and zoom factor must be finite")
    if right <= left or bound_right <= bound_left:
        raise ValueError("plot and full-band limits must be increasing")
    if factor <= 0:
        raise ValueError("zoom factor must be positive")

    full_span = bound_right - bound_left
    old_span = min(right - left, full_span)
    min_span = max(full_span * 1e-6, 1e-9)
    new_span = min(full_span, max(min_span, old_span * factor))
    anchor_fraction = min(1.0, max(0.0, (anchor - left) / (right - left)))
    new_left = anchor - anchor_fraction * new_span
    new_right = new_left + new_span
    if new_left < bound_left:
        new_left, new_right = bound_left, bound_left + new_span
    if new_right > bound_right:
        new_left, new_right = bound_right - new_span, bound_right
    return float(new_left), float(new_right)


def pan_frequency_limits(start: tuple[float, float], delta_frequency: float,
                         bounds: tuple[float, float]) -> tuple[float, float]:
    """Shift a frequency window by the pointer delta, clamped to the full band."""
    left, right = map(float, start)
    bound_left, bound_right = map(float, bounds)
    if not all(math.isfinite(value) for value in
               (left, right, delta_frequency, bound_left, bound_right)):
        raise ValueError("plot limits and pan delta must be finite")
    if right <= left or bound_right <= bound_left:
        raise ValueError("plot and full-band limits must be increasing")

    full_span = bound_right - bound_left
    span = min(right - left, full_span)
    new_left = min(bound_right - span, max(bound_left, left + delta_frequency))
    return float(new_left), float(new_left + span)


def launch(repo_root: Path, geometry: str = "1180x760") -> None:
    sys.path.insert(0, str(repo_root / "python"))
    app = SDRWorkbench(repo_root, geometry)
    app.root.mainloop()


class AudioTooShortError(ValueError):
    """Raised when a finite capture is too short for useful audio replay."""


class SDRWorkbench:
    MODES = ("AM", "NFM", "USB", "LSB", "CW")
    AUDIO_OUTPUT_RATE_HZ = 48_000
    MIN_AUDIO_DURATION_S = 0.25
    MIN_AUDIO_MINIMUM_MS = 1
    MAX_AUDIO_MINIMUM_MS = 60_000
    RAW32_WORDS_PER_PAGE = 20

    def __init__(self, repo_root: Path, geometry: str = "1180x760") -> None:
        from sdr8266 import dsp, fixtures
        from sdr8266.formats import read_cf32, write_cf32, write_wav
        from sdr8266.rawburst_replay import read_cap20, read_raw32
        from sdr8266.raw32_word_view import (
            Raw32WordView, raw32_word_page, raw32_word_page_count,
            read_raw32_word_view,
        )
        from sdr8266.spectrogram import finite_spectrogram
        from sdr8266.serialbench import candidates, identify_exchange
        from sdr8266.workbench_capture import capture_with_operator_source

        self.dsp = dsp
        self.fixtures = fixtures
        self.read_cf32 = read_cf32
        self.read_cap20 = read_cap20
        self.read_raw32 = read_raw32
        self.read_raw32_word_view = read_raw32_word_view
        self.raw32_word_page = raw32_word_page
        self.raw32_word_page_count = raw32_word_page_count
        self.finite_spectrogram = finite_spectrogram
        self.write_cf32 = write_cf32
        self.write_wav = write_wav
        self.list_candidates = candidates
        self.identify_exchange = identify_exchange
        self.capture_with_operator_source = capture_with_operator_source
        self.repo_root = repo_root
        self.root = tk.Tk()
        self.root.title("SDR8266 · RX Research Workbench")
        self.root.geometry(geometry)
        self.root.minsize(900, 580)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.iq = np.empty(0, dtype=np.complex128)
        self.rate = 24000.0
        self.metadata: dict[str, Any] = {}
        self.source_name = "No capture loaded"
        self.data_origin = "SYNTHETIC"
        self.capture_receipt: dict[str, Any] | None = None
        self.audio = np.empty(0, dtype=np.float64)
        self.audio_delay = 0
        self.audio_output_rate_hz = float(self.AUDIO_OUTPUT_RATE_HZ)
        self.audio_duration_s = 0.0
        self.audio_source_duration_s = 0.0
        self.audio_minimum_duration_s = self.MIN_AUDIO_DURATION_S
        self.audio_status = "NOT-PROCESSED"
        self.last_report: dict[str, Any] = {}
        self.serial_info: dict[str, Any] | None = None
        self.last_exchange: dict[str, Any] | None = None
        self.serial_state = "offline"
        self.logs: list[str] = []
        self._diagnostics: tk.Toplevel | None = None
        self._diag_text: tk.Text | None = None
        self.current_raw32_path: Path | None = None
        self._raw32_source_identity: tuple[str, str] | None = None
        self._raw32_words: tuple[int, ...] = ()
        self._raw32_page_index = 0
        self._raw32_word_window: tk.Toplevel | None = None
        self._raw32_word_tree: ttk.Treeview | None = None
        self._raw32_word_page_label: ttk.Label | None = None
        self._raw32_word_identity_label: ttk.Label | None = None
        self._raw32_previous_button: ttk.Button | None = None
        self._raw32_next_button: ttk.Button | None = None
        self._capture_dialog: tk.Toplevel | None = None
        self._capture_button: ttk.Button | None = None
        self.capture_busy = False
        self._sample_generation = 0
        self._frequency_view_limits: tuple[float, float] | None = None
        self._plot_pan_start: tuple[float, tuple[float, float]] | None = None
        self._capture_previous_status: str | None = None
        self.capture_action_button: ttk.Button | None = None
        self._capture_status_var: tk.StringVar | None = None
        self._capture_port_combos: list[ttk.Combobox] = []
        self._verify_id_button: ttk.Button | None = None
        self._raw32_words_button: ttk.Button | None = None
        self._identity_generation = 0
        self._wav_tmp = Path(tempfile.gettempdir()) / "sdr8266-workbench-monitor.wav"
        self.mode_var = tk.StringVar(value="NFM")
        self.offset_var = tk.StringVar(value="0")
        self.cutoff_var = tk.StringVar(value="3000")
        self.min_replay_ms_var = tk.StringVar(
            value=str(round(self.MIN_AUDIO_DURATION_S * 1000)))
        self.deviation_var = tk.StringVar(value="1500")
        self.beat_var = tk.StringVar(value="700")
        self.gain_var = tk.DoubleVar(value=-12.0)
        self.port_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Replay mode · synthetic data works without a board")
        self.processing_var = tk.StringVar(value="DSP idle")
        self._build_ui()
        self.refresh_ports()
        self.make_synthetic()

    def _build_ui(self) -> None:
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(3, weight=1)

        title = ttk.Frame(root, padding=(8, 6, 8, 2))
        title.grid(row=0, column=0, sticky="ew")
        title.columnconfigure(0, weight=1)
        ttk.Label(title, text="SDR8266", font=("Segoe UI", 16, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(title, text="Receive-only", foreground="#555555").grid(row=0, column=1, padx=(8, 10), sticky="e")
        self.capture_action_button = ttk.Button(title, text="Capture…", command=self.open_capture_dialog)
        self.capture_action_button.grid(row=0, column=2, padx=2)
        open_iq_button = ttk.Button(title, text="Open…", command=self.load_file)
        open_iq_button.grid(row=0, column=3, padx=2)
        synthetic_button = ttk.Button(title, text="Synthetic", command=self.make_synthetic)
        synthetic_button.grid(row=0, column=4, padx=2)
        ttk.Button(title, text="Save IQ…", command=self.save_iq).grid(row=0, column=5, padx=2)
        ttk.Button(title, text="Save WAV…", command=self.save_audio).grid(row=0, column=6, padx=2)
        ttk.Button(title, text="Receipt…", command=self.save_receipt).grid(row=0, column=7, padx=2)
        self._raw32_words_button = ttk.Button(
            title, text="Words…", command=self.open_raw32_word_view, state="disabled")
        self._raw32_words_button.grid(row=0, column=8, padx=(6, 0))
        ttk.Button(title, text="Diagnostics", command=self.toggle_diagnostics).grid(row=0, column=9, padx=(4, 0))

        device = ttk.LabelFrame(root, text="Device · USB-to-UART", padding=(7, 4))
        device.grid(row=1, column=0, sticky="ew", padx=8, pady=(3, 2))
        ttk.Label(device, text="CH340 port").grid(row=0, column=0, padx=(0, 5))
        self.port_combo = ttk.Combobox(device, textvariable=self.port_var, width=12, state="readonly")
        self.port_combo.grid(row=0, column=1, padx=2)
        ttk.Button(device, text="Refresh", command=self.refresh_ports).grid(row=0, column=2, padx=2)
        ttk.Label(device, text="Diagnostic link · 115200 8N1").grid(row=0, column=3, padx=(10, 4))
        self._verify_id_button = ttk.Button(device, text="Verify ID", command=self.connect_device)
        self._verify_id_button.grid(row=0, column=4, padx=2)
        ttk.Button(device, text="Clear ID", command=self.disconnect_device).grid(row=0, column=5, padx=2)
        self.device_state_label = ttk.Label(device, text="Offline · replay ready", foreground="#3a6b41")
        self.device_state_label.grid(row=0, column=6, padx=(12, 0), sticky="w")

        controls = ttk.LabelFrame(root, text="Tuning and demodulation", padding=(7, 4))
        controls.grid(row=2, column=0, sticky="ew", padx=8, pady=(2, 4))
        ttk.Label(controls, text="Tune (Hz)").grid(row=0, column=0, padx=(0, 4))
        ttk.Entry(controls, textvariable=self.offset_var, width=10).grid(row=0, column=1, padx=2)
        ttk.Label(controls, text="Mode").grid(row=0, column=2, padx=(9, 4))
        ttk.Combobox(controls, textvariable=self.mode_var, width=7, values=self.MODES,
                     state="readonly").grid(row=0, column=3, padx=2)
        ttk.Label(controls, text="Audio LPF (Hz)").grid(row=0, column=4, padx=(9, 4))
        ttk.Entry(controls, textvariable=self.cutoff_var, width=8).grid(row=0, column=5, padx=2)
        ttk.Label(controls, text="FM dev (Hz)").grid(row=0, column=6, padx=(9, 4))
        ttk.Entry(controls, textvariable=self.deviation_var, width=8).grid(row=0, column=7, padx=2)
        ttk.Label(controls, text="CW beat (Hz)").grid(row=0, column=8, padx=(9, 4))
        ttk.Entry(controls, textvariable=self.beat_var, width=7).grid(row=0, column=9, padx=2)
        ttk.Button(controls, text="Apply", command=self.apply).grid(row=0, column=10, padx=(8, 2))
        ttk.Label(controls, text="Audio gain").grid(row=1, column=0, padx=(0, 2), pady=(3, 0), sticky="w")
        ttk.Scale(controls, variable=self.gain_var, from_=-30.0, to=0.0, length=115,
                  orient="horizontal").grid(row=1, column=1, columnspan=2, padx=2, pady=(3, 0), sticky="w")
        ttk.Button(controls, text="Play", command=self.play_audio).grid(row=1, column=3, padx=(8, 2), pady=(3, 0), sticky="w")
        ttk.Button(controls, text="Stop", command=self.stop_audio).grid(row=1, column=4, padx=2, pady=(3, 0), sticky="w")
        ttk.Label(controls, text="Min replay (ms)").grid(row=1, column=5, padx=(9, 3), pady=(3, 0), sticky="e")
        ttk.Spinbox(
            controls, from_=self.MIN_AUDIO_MINIMUM_MS,
            to=self.MAX_AUDIO_MINIMUM_MS, increment=50,
            textvariable=self.min_replay_ms_var, width=7,
        ).grid(row=1, column=6, padx=2, pady=(3, 0), sticky="w")

        plot_frame = ttk.Frame(root, padding=(8, 1, 8, 2))
        plot_frame.grid(row=3, column=0, sticky="nsew")
        plot_frame.columnconfigure(0, weight=1)
        plot_frame.rowconfigure(0, weight=1)
        self.figure = Figure(figsize=(10, 6), dpi=100, constrained_layout=True)
        self.ax_spectrum = self.figure.add_subplot(211)
        self.ax_waterfall = self.figure.add_subplot(212, sharex=self.ax_spectrum)
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_frame)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
        self.canvas.mpl_connect("scroll_event", self._on_plot_scroll)
        self.canvas.mpl_connect("button_press_event", self._on_plot_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_plot_motion)
        self.canvas.mpl_connect("button_release_event", self._on_plot_release)

        footer = ttk.Frame(root, padding=(8, 2, 8, 6))
        footer.grid(row=4, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status_var).grid(row=0, column=0, sticky="w")
        ttk.Label(footer, textvariable=self.processing_var).grid(row=0, column=1, sticky="e", padx=(12, 0))

    def _log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.logs.append(f"{stamp} {message}")
        self.logs = self.logs[-120:]
        self._refresh_diagnostics()

    def refresh_ports(self) -> None:
        found = self.list_candidates()
        ports = [item["port"] for item in found]
        self.port_combo.configure(values=ports)
        if self.port_var.get() not in ports:
            self.port_var.set(ports[0] if ports else "")
        self._refresh_capture_ports(ports)
        self._log(f"Found {len(ports)} CH340 bridge candidate(s); no other COM class is shown.")

    def _refresh_capture_ports(self, ports: list[str] | None = None) -> None:
        if ports is None:
            ports = [item["port"] for item in self.list_candidates()]
        for combo in self._capture_port_combos:
            try:
                if combo.winfo_exists():
                    current = combo.get()
                    combo.configure(values=ports)
                    if current not in ports:
                        combo.set(ports[0] if ports else "")
            except tk.TclError:
                continue

    def open_capture_dialog(self) -> None:
        if self._capture_dialog and self._capture_dialog.winfo_exists():
            self._capture_dialog.lift()
            return
        ports = [item["port"] for item in self.list_candidates()]
        dialog = tk.Toplevel(self.root)
        dialog.title("Finite RX capture · owned beacon")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.columnconfigure(2, weight=1)
        dialog.columnconfigure(5, weight=1)
        self._capture_dialog = dialog
        self._capture_port_combos = []

        rx_board = tk.StringVar(value="A")
        source_board = tk.StringVar(value="B")
        preferred_rx = "COM21" if "COM21" in ports else (ports[0] if ports else "")
        preferred_source = "COM24" if "COM24" in ports else (
            next((port for port in ports if port != preferred_rx), "")
        )
        rx_port = tk.StringVar(value=preferred_rx)
        source_port = tk.StringVar(value=preferred_source)
        sample_count = tk.StringVar(value="1024")
        window_k = tk.StringVar(value="12")
        source_started = tk.BooleanVar(value=False)
        source_instructions_var = tk.StringVar()
        self._capture_status_var = tk.StringVar(
            value="Ready · the GUI controls only the receiver."
        )

        def update_source_instructions(*_args: object) -> None:
            source_instructions_var.set(
                f"Start a bounded external source session, then capture within 24 s: "
                f"python tools/sdr8266.py ap-fixture --board {source_board.get()} "
                f"--port {source_port.get() or '<COM port>'} --action session --session-ms 24000. "
                "Wait for AP_STARTED; the CLI holds the source UART and this screen never opens it."
            )

        source_board.trace_add("write", update_source_instructions)
        source_port.trace_add("write", update_source_instructions)
        update_source_instructions()

        ttk.Label(dialog, text="Receiver").grid(row=0, column=0, padx=(10, 5), pady=(10, 4), sticky="w")
        ttk.Combobox(dialog, textvariable=rx_board, width=4, values=("A", "B"),
                     state="readonly").grid(row=0, column=1, padx=2, pady=(10, 4))
        rx_combo = ttk.Combobox(dialog, textvariable=rx_port, width=10, values=ports,
                                state="readonly")
        rx_combo.grid(row=0, column=2, padx=2, pady=(10, 4), sticky="w")
        self._capture_port_combos.append(rx_combo)

        ttk.Label(dialog, text="Owned source").grid(row=1, column=0, padx=(10, 5), pady=4, sticky="w")
        ttk.Combobox(dialog, textvariable=source_board, width=4, values=("A", "B"),
                     state="readonly").grid(row=1, column=1, padx=2, pady=4)
        source_combo = ttk.Combobox(dialog, textvariable=source_port, width=10, values=ports,
                                    state="readonly")
        source_combo.grid(row=1, column=2, padx=2, pady=4, sticky="w")
        self._capture_port_combos.append(source_combo)

        ttk.Label(dialog, text="Samples").grid(row=0, column=3, padx=(14, 4), pady=(10, 4))
        ttk.Combobox(dialog, textvariable=sample_count, width=7,
                     values=("256", "1024", "2048", "4096"), state="readonly").grid(
                         row=0, column=4, padx=2, pady=(10, 4))
        ttk.Label(dialog, text="k").grid(row=0, column=5, padx=(9, 3), pady=(10, 4))
        ttk.Combobox(dialog, textvariable=window_k, width=4,
                     values=("8", "9", "10", "11", "12"), state="readonly").grid(
                         row=0, column=6, padx=(1, 10), pady=(10, 4))
        ttk.Label(dialog, text="CH13 · 2472 MHz · bounded owned fixture",
                  foreground="#555555").grid(row=1, column=3, columnspan=4,
                                               padx=(14, 10), pady=4, sticky="w")

        ttk.Label(dialog, textvariable=source_instructions_var, wraplength=640,
                  foreground="#555555").grid(row=2, column=0, columnspan=7,
                                               padx=10, pady=(7, 3), sticky="w")
        ttk.Checkbutton(
            dialog, text="I verified AP_STARTED and the external CLI is holding the source UART",
            variable=source_started,
        ).grid(row=3, column=0, columnspan=7, padx=10, pady=(3, 2), sticky="w")
        ttk.Label(dialog, textvariable=self._capture_status_var, wraplength=600,
                  foreground="#444444").grid(row=4, column=0, columnspan=7,
                                               padx=10, pady=(3, 5), sticky="w")
        actions = ttk.Frame(dialog)
        actions.grid(row=5, column=0, columnspan=7, padx=10, pady=(3, 10), sticky="e")
        ttk.Button(actions, text="Refresh ports",
                   command=lambda: self._refresh_capture_ports()).pack(side="left", padx=(0, 8))
        self._capture_button = ttk.Button(
            actions, text="Capture RX", command=lambda: self._start_owned_capture(
                dialog, rx_board, rx_port, source_board, source_port,
                sample_count, window_k, source_started
            )
        )
        self._capture_button.pack(side="left", padx=2)
        ttk.Button(actions, text="Close", command=dialog.destroy).pack(side="left", padx=(2, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.bind("<Destroy>", self._capture_dialog_closed, add="+")
        dialog.update_idletasks()
        width = max(620, dialog.winfo_reqwidth())
        height = dialog.winfo_reqheight()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        dialog.grab_set()

    def _capture_dialog_closed(self, event: tk.Event) -> None:
        if event.widget is self._capture_dialog:
            self._capture_dialog = None
            self._capture_button = None
            self._capture_port_combos = []

    def _set_capture_busy(self, busy: bool) -> None:
        """Prevent overlapping captures while keeping replay controls available."""
        self.capture_busy = busy
        state = "disabled" if busy else "normal"
        controls = [self.capture_action_button, self._capture_button]
        for control in controls:
            if control is None:
                continue
            try:
                if control.winfo_exists():
                    control.configure(state=state)
            except tk.TclError:
                continue
        self._set_verify_id_enabled(not busy)

    def _set_verify_id_enabled(self, enabled: bool) -> None:
        if self._verify_id_button is None:
            return
        try:
            if self._verify_id_button.winfo_exists():
                self._verify_id_button.configure(state="normal" if enabled else "disabled")
        except tk.TclError:
            pass

    def _start_owned_capture(self, dialog: tk.Toplevel,
                             rx_board: tk.StringVar, rx_port: tk.StringVar,
                             source_board: tk.StringVar, source_port: tk.StringVar,
                             sample_count: tk.StringVar, window_k: tk.StringVar,
                             source_started: tk.BooleanVar) -> None:
        if self.capture_busy:
            return
        if self.serial_state == "connecting":
            message = "Wait for Verify ID to finish before capturing."
            self._capture_status_var.set(message)
            self._log(message)
            return
        receiver_alias, source_alias = rx_board.get().strip(), source_board.get().strip()
        receiver_com, source_com = rx_port.get().strip(), source_port.get().strip()
        if receiver_alias == source_alias:
            messagebox.showerror("Select two boards", "The receiver and owned source must be different boards.", parent=dialog)
            return
        if not receiver_com or not source_com or receiver_com.casefold() == source_com.casefold():
            messagebox.showerror("Select two ports", "Choose separate currently enumerated CH340 ports.", parent=dialog)
            return
        try:
            count, k = int(sample_count.get()), int(window_k.get())
        except ValueError:
            messagebox.showerror("Invalid capture", "Choose a sample count and IQ_EST window.", parent=dialog)
            return

        self._set_capture_busy(True)
        capture_generation = self._sample_generation
        self._capture_previous_status = self.status_var.get()
        self._capture_status_var.set(
            "CAPTURING · source start is operator-attested; verifying RX identity and acquiring a finite block…"
        )
        self.status_var.set("FINITE RX · no source port access or RF control · receiver serial port closes after capture")
        self._log(f"Started finite owned-source capture: Board {receiver_alias} RX / Board {source_alias} beacon, {count} results, k={k}.")

        def worker() -> None:
            try:
                receipt = self.capture_with_operator_source(
                    self.repo_root, receiver_alias, receiver_com, source_alias,
                    source_com, source_started.get(), count, k, 8.0,
                )
            except Exception as exc:
                receipt = {"result": "FAIL", "failure": {
                    "type": type(exc).__name__, "message": str(exc),
                }}
            try:
                self.root.after(0, lambda: self._finish_owned_capture(
                    dialog, receipt, receiver_alias, count, k, capture_generation
                ))
            except tk.TclError:
                # A closed UI cannot cancel a physical operation already in
                # progress; the source firmware retains its 30-second bound.
                return

        threading.Thread(target=worker, daemon=True).start()

    def _finish_owned_capture(self, dialog: tk.Toplevel, receipt: dict[str, Any],
                              receiver_alias: str, requested: int, window_k: int,
                              capture_generation: int) -> None:
        self._set_capture_busy(False)
        result = str(receipt.get("result", "FAIL"))
        message = receipt.get("failure", {}).get("message", "")
        if capture_generation != self._sample_generation:
            self.serial_info = None
            self.serial_state = "offline"
            self.last_exchange = {
                "operation": "finite RX result retained as evidence but not applied to newer input",
                "serial_ports_closed_after_capture": True,
                "capture_receipt": receipt,
            }
            status = (f"{result} · current {self.data_origin.lower()} sample set retained; "
                      "capture result is in diagnostics")
            if message:
                status += f" · {message}"
            self._log(
                f"Finite capture {result.lower()} completed after a newer "
                f"{self.data_origin.lower()} sample set was selected; kept the newer "
                "input and retained the capture result in diagnostics."
            )
            try:
                if dialog.winfo_exists() and self._capture_status_var is not None:
                    self._capture_status_var.set(status)
            except tk.TclError:
                pass
            self._capture_previous_status = None
            return
        if result in {"PASS", "INCONCLUSIVE"} and receipt.get("complex_file") and receipt.get("receipt_file"):
            try:
                receipt_path = self.repo_root / Path(receipt["receipt_file"])
                iq_path = receipt_path.parent / receipt["complex_file"]
                iq, metadata = self.read_cf32(iq_path)
                self._sample_generation += 1
                self._frequency_view_limits = None
                self._clear_raw32_word_source()
                self.iq = iq
                self.metadata = metadata
                self.metadata["capture_receipt_file"] = receipt["receipt_file"]
                self.rate = float(metadata["sample_rate_hz"])
                self.source_name = f"Board {receiver_alias} · owned finite RX · {iq.size:,} samples"
                self.data_origin = "CAPTURE REPLAY" if result == "PASS" else "CAPTURE REPLAY · INCONCLUSIVE"
                self.capture_receipt = receipt
                self.serial_info = None
                self.serial_state = "offline"
                self.last_exchange = {
                    "operation": "finite RX with owned standard-Wi-Fi beacon fixture",
                    "serial_ports_closed_after_capture": True,
                    "capture_receipt": receipt,
                }
                self._log(f"Capture {result.lower()}: {iq.size:,}/{requested:,} results loaded; source start was operator-attested; the workbench sent no source commands; {receipt.get('receipt_file')}.")
                self.apply()
                status = f"{result} · {iq.size:,}/{requested:,} results · {self.rate:,.1f} results/s · saved receipt {Path(receipt['receipt_file']).name}"
                if message:
                    status += f" · {message}"
            except Exception as exc:
                result = "FAIL"
                message = f"capture saved but could not load I/Q: {exc}"
                self._log(message)
                status = message
                if (self._capture_previous_status is not None
                        and self._sample_generation == capture_generation):
                    self.status_var.set(self._capture_previous_status)
        else:
            self.capture_receipt = receipt
            status = f"{result} · no complete I/Q block loaded"
            if message:
                status += f" · {message}"
            if (self._capture_previous_status is not None
                    and self._sample_generation == capture_generation):
                self.status_var.set(self._capture_previous_status)
            self._log(f"Finite capture {result.lower()}: {message or 'see physical receipt in diagnostics'}")
        try:
            if dialog.winfo_exists() and self._capture_status_var is not None:
                self._capture_status_var.set(status)
        except tk.TclError:
            pass
        if result not in {"PASS", "INCONCLUSIVE"}:
            messagebox.showerror("RX capture failed", message or "No complete I/Q capture was produced.", parent=self.root)
        self._capture_previous_status = None

    def connect_device(self) -> None:
        if self.serial_state == "connecting":
            return
        port = self.port_var.get().strip()
        if not port:
            messagebox.showinfo("No CH340 board", "Replay and synthetic analysis remain available without a connected board.")
            return
        self._identity_generation += 1
        request_generation = self._identity_generation
        self.serial_state = "connecting"
        self._set_verify_id_enabled(False)
        self.device_state_label.configure(text="Connecting…", foreground="#8a6d1d")
        self.status_var.set("Checking selected CH340 port · one INFO request, then close")
        self._log(f"Opening explicitly selected {port} at 115200 8N1 for one INFO request.")

        def worker() -> None:
            try:
                info, exchange = self.identify_exchange(port, 115200)
            except Exception as exc:
                info, exchange, error = None, None, str(exc)
            else:
                error = None
            try:
                self.root.after(0, lambda: self._connect_result(
                    request_generation, port, info, exchange, error
                ))
            except tk.TclError:
                return

        threading.Thread(target=worker, daemon=True).start()

    def _connect_result(self, request_generation: int, requested_port: str,
                        info: dict[str, Any] | None,
                        exchange: dict[str, Any] | None, error: str | None) -> None:
        if (request_generation != self._identity_generation
                or self.serial_state != "connecting"):
            return
        if requested_port.casefold() != self.port_var.get().strip().casefold():
            self.serial_state = "offline"
            self._set_verify_id_enabled(True)
            self.device_state_label.configure(text="Port changed · identity not applied",
                                              foreground="#8a6d1d")
            self.status_var.set("Selected COM port changed · ignored the stale identity reply")
            self._log(f"Ignored stale identity reply from {requested_port}; selected port changed.")
            return
        self._set_verify_id_enabled(True)
        if error:
            self.serial_state = "error"
            self.serial_info = None
            self.last_exchange = {"request_text": "INFO\n", "error": error,
                                  "serial_port_closed_after_exchange": True}
            self.device_state_label.configure(text="Identity check failed", foreground="#a33b32")
            self.status_var.set("REPLAY · serial identity failed; no serial sample stream started")
            self._log(f"Serial identity failed: {error}")
            return
        self.serial_info = info
        self.last_exchange = exchange
        self.serial_state = "identified-diagnostic"
        assert info is not None
        self.device_state_label.configure(text=f"ID verified · {info.get('cpu_mhz')} MHz · radio off · port closed", foreground="#176b42")
        self.status_var.set("IDENTIFIED DIAGNOSTIC · one-shot INFO complete · port closed · no RX/IQ stream")
        self._log("Firmware reports ESP8266EX diagnostic specimen and radio off; INFO port is closed; samples remain replay/synthetic.")
        self._refresh_diagnostics()

    def disconnect_device(self) -> None:
        self._identity_generation += 1
        self.serial_info = None
        self.serial_state = "offline"
        self._set_verify_id_enabled(True)
        self.device_state_label.configure(text="Offline · replay ready", foreground="#3a6b41")
        self.status_var.set("Replay mode · no board required")
        self._log("Cleared the displayed identity; the serial port was already closed and no RF control was sent.")

    def load_file(self) -> None:
        path = filedialog.askopenfilename(title="Open I/Q capture, CAP20, or RAW32 rawburst",
                                         filetypes=(("RAW32 rawburst + receipt", "*.raw32"),
                                                    ("CAP20 rawburst + receipt", "*.cap20"),
                                                    ("SDR8266 CF32", "*.cf32"),
                                                    ("Complex samples", "*.cfile *.iq"),
                                                    ("All files", "*.*")))
        if not path:
            return
        try:
            suffix = Path(path).suffix.lower()
            is_cap20 = suffix == ".cap20"
            is_raw32 = suffix == ".raw32"
            if is_cap20:
                iq, metadata = self.read_cap20(path)
            elif is_raw32:
                iq, metadata = self.read_raw32(path)
            else:
                iq, metadata = self.read_cf32(path)
            word_view = None
            if is_raw32 and Path(path).is_file():
                # Revalidate the file and receipt while retaining the exact
                # little-endian words. The second read also catches a change
                # between the replay decode above and detail-view setup.
                word_view = self.read_raw32_word_view(path)
                if (word_view.payload_sha256 != metadata.get("source_payload_sha256") or
                        word_view.metadata.get("source_capture_receipt") !=
                        metadata.get("source_capture_receipt")):
                    raise ValueError(
                        "RAW32 payload or receipt changed between replay and word view")
            self._sample_generation += 1
            self._frequency_view_limits = None
            self.iq = iq
            self.metadata = metadata
            self.rate = float(metadata["sample_rate_hz"])
            self.source_name = Path(path).name
            if is_raw32:
                self.data_origin = "RAW32 CAPTURE REPLAY"
            else:
                self.data_origin = "CAPTURE REPLAY" if is_cap20 else "REPLAY"
            self.capture_receipt = (
                metadata.pop("source_capture_receipt", None)
                if is_cap20 or is_raw32 else None
            )
            if word_view is not None:
                self._set_raw32_word_source(Path(path), word_view)
            else:
                self._clear_raw32_word_source()
            self._log(
                f"Loaded {self.source_name}: {iq.size:,} complex samples at "
                f"{self._sample_rate_display()} ({self._sample_rate_basis_label()}); "
                f"continuity {metadata.get('continuity_status', 'not specified')}."
            )
            self.apply()
        except Exception as exc:
            self._log(f"Open failed: {exc}")
            messagebox.showerror("Cannot open capture", str(exc))

    def _set_raw32_word_source(self, path: Path, view: Raw32WordView) -> None:
        """Enable the detail view for one validated payload and receipt pair."""
        self.current_raw32_path = path.resolve()
        self._raw32_source_identity = (view.payload_sha256, view.receipt_sha256)
        self._raw32_words = view.words
        self._raw32_page_index = 0
        button = getattr(self, "_raw32_words_button", None)
        if button is not None:
            button.configure(state="normal")
        if self._raw32_word_window_is_open():
            self._raw32_word_window.title(f"RAW32 words · {self.current_raw32_path.name}")
            if self._raw32_word_identity_label is not None:
                self._raw32_word_identity_label.configure(
                    text=self._raw32_identity_text())
            self._render_raw32_word_page()

    def _clear_raw32_word_source(self) -> None:
        """Clear stale RAW32 details when another input becomes current."""
        self.current_raw32_path = None
        self._raw32_source_identity = None
        self._raw32_words = ()
        self._raw32_page_index = 0
        button = getattr(self, "_raw32_words_button", None)
        if button is not None:
            button.configure(state="disabled")
        window = getattr(self, "_raw32_word_window", None)
        if window is not None:
            try:
                if window.winfo_exists():
                    window.destroy()
            except tk.TclError:
                pass
        self._raw32_word_window = None
        self._raw32_word_tree = None
        self._raw32_word_page_label = None
        self._raw32_word_identity_label = None
        self._raw32_previous_button = None
        self._raw32_next_button = None

    def _raw32_word_window_is_open(self) -> bool:
        window = getattr(self, "_raw32_word_window", None)
        if window is None:
            return False
        try:
            return bool(window.winfo_exists())
        except tk.TclError:
            return False

    def open_raw32_word_view(self) -> None:
        """Open or raise a modeless exact-word view after revalidating its source."""
        path = getattr(self, "current_raw32_path", None)
        identity = getattr(self, "_raw32_source_identity", None)
        if path is None or identity is None or not getattr(self, "_raw32_words", ()):
            return
        try:
            view = self.read_raw32_word_view(path)
            current_identity = (view.payload_sha256, view.receipt_sha256)
            if current_identity != identity:
                raise ValueError(
                    "RAW32 payload or capture receipt changed since replay; "
                    "reopen the file before inspecting its words")
        except Exception as exc:
            self._clear_raw32_word_source()
            self._log(f"RAW32 word view unavailable: {exc}")
            messagebox.showerror("RAW32 word view unavailable", str(exc), parent=self.root)
            return

        self._raw32_words = view.words
        if self._raw32_word_window_is_open():
            self._render_raw32_word_page()
            self._raw32_word_window.deiconify()
            self._raw32_word_window.lift()
            return

        window = tk.Toplevel(self.root)
        self._raw32_word_window = window
        window.title(f"RAW32 words · {path.name}")
        window.geometry("780x620")
        window.minsize(690, 520)
        window.columnconfigure(0, weight=1)
        window.rowconfigure(1, weight=1)
        window.protocol("WM_DELETE_WINDOW", self.hide_raw32_word_view)

        header = ttk.Frame(window, padding=(10, 6, 10, 4))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(
            header,
            text=("File order · zero-based index · 32-bit little-endian words · "
                  "bits are opaque context"),
        ).pack(anchor="w")
        self._raw32_word_identity_label = ttk.Label(
            header, text=self._raw32_identity_text(), font=("Consolas", 8),
            wraplength=640,
        )
        self._raw32_word_identity_label.pack(anchor="w", pady=(3, 0))
        table_frame = ttk.Frame(window, padding=(8, 2, 8, 4))
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        tree = ttk.Treeview(
            table_frame, columns=("index", "hex", "bits"),
            show="headings", height=self.RAW32_WORDS_PER_PAGE,
        )
        tree.heading("index", text="Word index")
        tree.heading("hex", text="Word hex")
        tree.heading("bits", text="Opaque bits [31:0]")
        tree.column("index", width=110, minwidth=90, stretch=False, anchor="e")
        tree.column("hex", width=125, minwidth=115, stretch=False, anchor="center")
        tree.column("bits", width=440, minwidth=360, stretch=True, anchor="w")
        tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=scrollbar.set)
        self._raw32_word_tree = tree

        actions = ttk.Frame(window, padding=(8, 2, 8, 8))
        actions.grid(row=2, column=0, sticky="ew")
        actions.columnconfigure(1, weight=1)
        self._raw32_previous_button = ttk.Button(
            actions, text="‹ Previous", command=lambda: self._change_raw32_word_page(-1))
        self._raw32_previous_button.grid(row=0, column=0, padx=(0, 6))
        self._raw32_word_page_label = ttk.Label(actions, anchor="center")
        self._raw32_word_page_label.grid(row=0, column=1, sticky="ew")
        self._raw32_next_button = ttk.Button(
            actions, text="Next ›", command=lambda: self._change_raw32_word_page(1))
        self._raw32_next_button.grid(row=0, column=2, padx=(6, 0))
        ttk.Button(actions, text="Hide", command=self.hide_raw32_word_view).grid(
            row=0, column=3, padx=(12, 0))
        self._render_raw32_word_page()

    def hide_raw32_word_view(self) -> None:
        """Hide the separate modeless word window while retaining its page."""
        if self._raw32_word_window_is_open():
            self._raw32_word_window.withdraw()

    def _raw32_identity_text(self) -> str:
        identity = getattr(self, "_raw32_source_identity", None)
        if identity is None:
            return ""
        payload_sha256, receipt_sha256 = identity
        return (f"Payload SHA-256 {payload_sha256}  ·  "
                f"Receipt SHA-256 {receipt_sha256}")

    def _change_raw32_word_page(self, delta: int) -> None:
        if not self._raw32_words:
            return
        page_count = self.raw32_word_page_count(
            len(self._raw32_words), self.RAW32_WORDS_PER_PAGE)
        self._raw32_page_index = min(
            page_count - 1, max(0, self._raw32_page_index + delta))
        self._render_raw32_word_page()

    def _render_raw32_word_page(self) -> None:
        tree = getattr(self, "_raw32_word_tree", None)
        if tree is None or not self._raw32_words:
            return
        rows = self.raw32_word_page(
            self._raw32_words, self._raw32_page_index, self.RAW32_WORDS_PER_PAGE)
        for item in tree.get_children():
            tree.delete(item)
        for row in rows:
            tree.insert("", "end", values=(row.index, row.word_hex, row.opaque_bits))
        page_count = self.raw32_word_page_count(
            len(self._raw32_words), self.RAW32_WORDS_PER_PAGE)
        first_index = rows[0].index
        last_index = rows[-1].index
        if self._raw32_word_page_label is not None:
            self._raw32_word_page_label.configure(
                text=(f"Page {self._raw32_page_index + 1} / {page_count} · "
                      f"word indices {first_index}–{last_index} of {len(self._raw32_words)}"))
        if self._raw32_previous_button is not None:
            self._raw32_previous_button.configure(
                state="normal" if self._raw32_page_index > 0 else "disabled")
        if self._raw32_next_button is not None:
            self._raw32_next_button.configure(
                state="normal" if self._raw32_page_index + 1 < page_count else "disabled")

    def make_synthetic(self) -> None:
        self.rate = 24000.0
        iq, metadata = self.fixtures.make_fixture("nfm", self.rate, 2.0, 1000.0, 8266)
        self._sample_generation += 1
        self._frequency_view_limits = None
        self.iq, self.metadata = iq, metadata
        self.source_name = "Original synthetic NFM · 1 kHz + 1.5 kHz audio"
        self.data_origin = "SYNTHETIC"
        self.capture_receipt = None
        self._clear_raw32_word_source()
        self.mode_var.set("NFM")
        self.deviation_var.set("1500")
        self.cutoff_var.set("3000")
        self.offset_var.set("0")
        self._log("Generated deterministic two-tone synthetic I/Q; no radio or board was used.")
        self.apply()

    def _sample_rate_basis_label(self) -> str:
        if self.data_origin == "SYNTHETIC":
            return "generated"
        measured = self.metadata.get("sample_rate_is_physical_measurement")
        if measured is True:
            return "measured"
        if measured is False or self.metadata.get("sample_rate_hz_user_supplied") is not None:
            return "assumed"
        basis = str(self.metadata.get("sample_rate_basis", "")).casefold()
        if any(term in basis for term in ("not measured", "unmeasured", "user-supplied")):
            return "assumed"
        return "metadata"

    def _sample_rate_display(self) -> str:
        if self.rate >= 1_000_000:
            return f"{self.rate / 1_000_000:g} MS/s"
        if self.rate >= 1_000:
            return f"{self.rate / 1_000:g} kS/s"
        return f"{self.rate:g} sample/s"

    def save_iq(self) -> None:
        if self.iq.size == 0:
            return
        path = filedialog.asksaveasfilename(defaultextension=".cf32",
                                           filetypes=(("Complex float32", "*.cf32"),))
        if not path:
            return
        try:
            metadata = dict(self.metadata)
            metadata.update({"capture_mode": "replay-export", "source": self.source_name})
            data, sidecar = self.write_cf32(path, self.iq, self.rate, metadata)
            self._log(f"Exported I/Q and metadata: {data.name}, {sidecar.name}.")
        except Exception as exc:
            self._log(f"I/Q export failed: {exc}")
            messagebox.showerror("Export failed", str(exc))

    def _process_audio(self) -> np.ndarray:
        if self.iq.size == 0:
            raise ValueError("load a capture or generate a synthetic fixture first")
        minimum_duration_s = self._minimum_audio_duration_s()
        mode = self.mode_var.get()
        offset = float(self.offset_var.get())
        cutoff = float(self.cutoff_var.get())
        deviation = float(self.deviation_var.get())
        beat = float(self.beat_var.get())
        if cutoff >= min(self.rate, self.AUDIO_OUTPUT_RATE_HZ) / 2:
            raise ValueError("audio low-pass cutoff must be below both input and 48 kHz output Nyquist")
        demodulated, self.audio_delay = self.dsp.demodulate(
            self.iq, self.rate, mode, offset_hz=offset, cutoff_hz=cutoff,
            deviation_hz=deviation, beat_hz=beat, taps=129)
        # Delay compensation removes the FIR startup interval. Restore that
        # unavailable tail with zeros so the buffer still spans the capture's
        # full N / Fs duration instead of shortening or stretching the event.
        if demodulated.size < self.iq.size:
            demodulated = np.pad(demodulated, (0, self.iq.size - demodulated.size))
        gained = demodulated * (10.0 ** (float(self.gain_var.get()) / 20.0))
        self.audio_source_duration_s = float(self.iq.size / self.rate)
        output_count = max(1, int(round(self.iq.size * self.AUDIO_OUTPUT_RATE_HZ / self.rate)))
        self.audio = self.dsp.resample_sinc(
            gained, self.rate, self.AUDIO_OUTPUT_RATE_HZ,
            cutoff_hz=cutoff, output_count=output_count,
        )
        self.audio_output_rate_hz = float(self.AUDIO_OUTPUT_RATE_HZ)
        self.audio_duration_s = float(self.audio.size / self.audio_output_rate_hz)
        self.audio_minimum_duration_s = minimum_duration_s
        self.audio_status = (
            "READY" if self.audio_source_duration_s >= minimum_duration_s
            else "TOO-SHORT"
        )
        return self.audio

    def _minimum_audio_duration_s(self) -> float:
        """Read and validate the operator-selected minimum replay duration."""
        try:
            duration_ms = float(self.min_replay_ms_var.get())
        except (TypeError, ValueError) as exc:
            raise ValueError("minimum replay duration must be a number of milliseconds") from exc
        if (not math.isfinite(duration_ms) or duration_ms < self.MIN_AUDIO_MINIMUM_MS
                or duration_ms > self.MAX_AUDIO_MINIMUM_MS):
            raise ValueError(
                "minimum replay duration must be between "
                f"{self.MIN_AUDIO_MINIMUM_MS} and "
                f"{self.MAX_AUDIO_MINIMUM_MS:,} ms"
            )
        return duration_ms / 1000.0

    @staticmethod
    def _format_audio_duration(duration_s: float) -> str:
        if duration_s < 0.001:
            return f"{duration_s * 1_000_000:.1f} µs"
        if duration_s < 1.0:
            return f"{duration_s * 1000.0:.1f} ms"
        return f"{duration_s:.3f} s"

    def _require_audio_replay_duration(self) -> None:
        minimum_duration_s = self._minimum_audio_duration_s()
        if self.audio_source_duration_s < minimum_duration_s:
            duration = self._format_audio_duration(self.audio_source_duration_s)
            minimum = self._format_audio_duration(minimum_duration_s)
            raise AudioTooShortError(
                f"TOO-SHORT: capture duration {duration} is below the "
                f"{minimum} minimum for audio replay/export."
            )

    def _audio_export_provenance(self, audio: np.ndarray) -> dict[str, Any]:
        """Return the limited, credential-free metadata for an exported WAV."""
        return {
            "schema": "SDR8266-WAV-PROVENANCE-1",
            "audio_format": "mono PCM16",
            "input_sample_rate_hz": float(self.rate),
            "input_sample_rate_basis": self._sample_rate_basis_label(),
            "input_sample_count": int(self.iq.size),
            "input_duration_s": self.audio_source_duration_s,
            "output_sample_rate_hz": self.audio_output_rate_hz,
            "output_sample_count": int(audio.size),
            "output_duration_s": self.audio_duration_s,
            "mode": str(self.mode_var.get()),
            "audio_cutoff_hz": float(self.cutoff_var.get()),
            "audio_gain_db": float(self.gain_var.get()),
            "filter_delay_samples_trimmed": int(self.audio_delay),
            "minimum_replay_duration_s": float(self.audio_minimum_duration_s),
            "status": self.audio_status,
            "claim_class": self.metadata.get("claim_class", "NATIVE-EXECUTED"),
        }

    def _waterfall(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        nfft = min(1024, max(64, 2 ** int(math.floor(math.log2(max(64, min(1024, self.iq.size)))))))
        hop = max(1, nfft // 2)
        return self.finite_spectrogram(
            self.iq, self.rate, segment_length=nfft, overlap=nfft - hop,
            max_frames=100,
        )

    def _full_frequency_limits(self) -> tuple[float, float]:
        half_rate_khz = self.rate / 2000.0
        return -half_rate_khz, half_rate_khz

    def _set_frequency_limits(self, limits: tuple[float, float]) -> None:
        self._frequency_view_limits = zoom_frequency_limits(
            limits, sum(limits) / 2.0, 1.0, self._full_frequency_limits())
        self.ax_spectrum.set_xlim(*self._frequency_view_limits)
        self.figure.canvas.draw_idle()

    def _plot_event_is_in_view(self, event: Any) -> bool:
        return event.inaxes is self.ax_spectrum or event.inaxes is self.ax_waterfall

    def _on_plot_scroll(self, event: Any) -> None:
        """Scroll zooms frequency only and only while the pointer is over a plot."""
        if not self._plot_event_is_in_view(event) or event.xdata is None:
            return
        step = getattr(event, "step", 0)
        if step > 0 or event.button == "up":
            direction = 1
        elif step < 0 or event.button == "down":
            direction = -1
        else:
            return
        factor = 0.8 if direction > 0 else 1.25
        limits = zoom_frequency_limits(
            self.ax_spectrum.get_xlim(), float(event.xdata), factor,
            self._full_frequency_limits())
        self._set_frequency_limits(limits)

    def _on_plot_press(self, event: Any) -> None:
        if not self._plot_event_is_in_view(event) or event.button != 1:
            return
        if getattr(event, "dblclick", False):
            self.reset_plot_view()
            self._plot_pan_start = None
            return
        if event.xdata is not None:
            self._plot_pan_start = (float(event.xdata),
                                    tuple(map(float, self.ax_spectrum.get_xlim())))

    def _on_plot_motion(self, event: Any) -> None:
        if self._plot_pan_start is None or not self._plot_event_is_in_view(event):
            return
        if event.xdata is None:
            return
        start_x, start_limits = self._plot_pan_start
        limits = pan_frequency_limits(
            start_limits, start_x - float(event.xdata), self._full_frequency_limits())
        self._set_frequency_limits(limits)

    def _on_plot_release(self, event: Any) -> None:
        if event.button == 1:
            self._plot_pan_start = None

    def reset_plot_view(self) -> None:
        self._plot_pan_start = None
        self._set_frequency_limits(self._full_frequency_limits())

    def apply(self) -> None:
        if self.iq.size == 0:
            return
        started = time.perf_counter()
        try:
            audio = self._process_audio()
            freqs, db = self.dsp.spectrum(self.iq, self.rate, min(4096, self.iq.size))
            wf_freqs, wf_times_s, waterfall = self._waterfall()
        except Exception as exc:
            self._log(f"DSP update failed: {exc}")
            messagebox.showerror("DSP setting error", str(exc))
            return
        self.ax_spectrum.clear()
        self.ax_waterfall.clear()
        self.ax_spectrum.plot(freqs / 1000.0, db, color="#1c77a3", linewidth=0.8)
        try:
            tune_hz = float(self.offset_var.get())
            self.ax_spectrum.axvline(tune_hz / 1000.0, color="#c54b3c", linewidth=0.8, linestyle="--")
        except ValueError:
            pass
        self.ax_spectrum.set_ylabel("Level · dBFS")
        rate_display = self._sample_rate_display()
        rate_basis = self._sample_rate_basis_label()
        self.ax_spectrum.set_title(
            f"{self.source_name}   ·   {rate_display} ({rate_basis})   ·   {self.mode_var.get()}",
            loc="left", fontsize=10,
        )
        self.ax_spectrum.set_title(
            "Wheel: zoom · drag: pan · double-click: full band",
            loc="right", fontsize=8, color="#666666",
        )
        requested_view = self._frequency_view_limits or self._full_frequency_limits()
        self._frequency_view_limits = zoom_frequency_limits(
            requested_view, sum(requested_view) / 2.0, 1.0,
            self._full_frequency_limits())
        self.ax_spectrum.set_xlim(*self._frequency_view_limits)
        self.ax_spectrum.grid(True, alpha=0.2)
        self.ax_waterfall.imshow(waterfall, aspect="auto", origin="lower", cmap="inferno",
                                 extent=(wf_freqs[0] / 1000, wf_freqs[-1] / 1000, 0, waterfall.shape[0]),
                                 vmin=-100, vmax=0, interpolation="nearest")
        time_span_s = (float(wf_times_s[-1] - wf_times_s[0])
                       if wf_times_s.size > 1 else float(self.iq.size / self.rate))
        if time_span_s < 0.001:
            time_scale, time_unit = 1_000_000.0, "µs"
        elif time_span_s < 1.0:
            time_scale, time_unit = 1_000.0, "ms"
        else:
            time_scale, time_unit = 1.0, "s"
        time_tick_indices = np.unique(np.rint(np.linspace(
            0, wf_times_s.size - 1, min(5, wf_times_s.size),
        )).astype(int))
        self.ax_waterfall.set_yticks((time_tick_indices + 0.5).tolist())
        self.ax_waterfall.set_yticklabels([
            f"{wf_times_s[index] * time_scale:g}"
            for index in time_tick_indices
        ])
        self.ax_waterfall.set_ylabel(
            f"Capture time · {time_unit} ({rate_basis} Fs)"
        )
        axis_basis = "assumed rate" if rate_basis == "assumed" else f"{rate_basis} rate"
        self.ax_waterfall.set_xlabel(f"Complex-baseband frequency · kHz ({axis_basis})")
        self.ax_waterfall.set_xlim(*self._frequency_view_limits)
        self.figure.canvas.draw_idle()
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        duration_text = self._format_audio_duration(self.audio_duration_s)
        self.processing_var.set(
            f"DSP {elapsed_ms:.1f} ms · audio {audio.size:,} @ 48 kHz · "
            f"{duration_text} · {self.audio_status} · FIR {self.audio_delay}"
        )
        gaps_value = self.metadata.get("gap_count", 0)
        dropped_value = self.metadata.get("dropped_samples", 0)
        gaps = "unknown" if gaps_value is None else str(int(gaps_value))
        dropped = "unknown" if dropped_value is None else str(int(dropped_value))
        gaps_report = None if gaps_value is None else int(gaps_value)
        dropped_report = None if dropped_value is None else int(dropped_value)
        audio_minimum_duration_s = getattr(
            self, "audio_minimum_duration_s", self.MIN_AUDIO_DURATION_S)
        self.status_var.set(
            f"{self.data_origin} · {rate_display} {rate_basis} · {self.iq.size:,} complex · "
            f"gaps {gaps} · drops {dropped}"
        )
        self.last_report = {
            "source": self.source_name,
            "mode": self.mode_var.get(),
            "sample_rate_hz": self.rate,
            "sample_rate_basis": rate_basis,
            "sample_count": int(self.iq.size),
            "duration_s": float(self.iq.size / self.rate),
            "gaps": gaps_report,
            "dropped_samples": dropped_report,
            "digital_tune_hz": float(self.offset_var.get()),
            "audio_cutoff_hz": float(self.cutoff_var.get()),
            "audio_samples": int(audio.size),
            "audio_sample_rate_hz": self.audio_output_rate_hz,
            "audio_duration_s": self.audio_duration_s,
            "audio_source_duration_s": self.audio_source_duration_s,
            "audio_status": self.audio_status,
            "audio_minimum_duration_s": audio_minimum_duration_s,
            "filter_delay_samples_trimmed": self.audio_delay,
            "dsp_update_ms": elapsed_ms,
            "data_origin": self.data_origin,
            "claim_class": self.metadata.get("claim_class", "NATIVE-EXECUTED"),
        }
        self._refresh_diagnostics()

    def save_audio(self) -> None:
        if self.iq.size == 0:
            return
        try:
            audio = self._process_audio()
            self._require_audio_replay_duration()
            path = filedialog.asksaveasfilename(
                defaultextension=".wav", filetypes=(("Mono PCM16 WAV", "*.wav"),))
            if not path:
                return
            self.write_wav(path, audio, self.AUDIO_OUTPUT_RATE_HZ, peak=0.5)
            sidecar_path = Path(path).with_suffix(Path(path).suffix + ".json")
            sidecar_path.write_text(
                json.dumps(self._audio_export_provenance(audio), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            self._log(
                f"Saved mono PCM16 WAV at 48 kHz, {audio.size:,} samples, "
                f"{self._format_audio_duration(self.audio_duration_s)}; input "
                f"{self._sample_rate_display()} ({self._sample_rate_basis_label()}); "
                f"-6 dBFS peak ceiling; provenance {sidecar_path.name}."
            )
        except Exception as exc:
            self._log(f"WAV export failed: {exc}")
            messagebox.showerror("WAV export failed", str(exc))

    def play_audio(self) -> None:
        try:
            audio = self._process_audio()
            self._require_audio_replay_duration()
            import winsound
            self.write_wav(self._wav_tmp, audio, self.AUDIO_OUTPUT_RATE_HZ, peak=0.25)
            winsound.PlaySound(str(self._wav_tmp), winsound.SND_FILENAME | winsound.SND_ASYNC)
            self._log(
                f"Started {self._format_audio_duration(self.audio_duration_s)} mono audio "
                f"at 48 kHz; input {self._sample_rate_display()} "
                f"({self._sample_rate_basis_label()}); -12 dBFS peak ceiling."
            )
        except Exception as exc:
            self._log(f"Audio playback failed: {exc}")
            messagebox.showerror("Audio playback unavailable", str(exc))

    def stop_audio(self) -> None:
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        self._log("Audio playback stopped.")

    def save_receipt(self) -> None:
        if not self.last_report:
            return
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                           filetypes=(("Measurement receipt", "*.json"),))
        if not path:
            return
        receipt = {
            "mission": "SDR8266-WORKBENCH-001",
            "created_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "source_metadata": self.metadata,
            "measurement": self.last_report,
            "physical_capture_receipt": self.capture_receipt,
            "firmware_info": ({k: v for k, v in self.serial_info.items()
                               if k not in {"chip_id", "flash_chip_id"}}
                              if self.serial_info else None),
            "serial_exchange": self.last_exchange,
            "claim_class": "NATIVE-EXECUTED",
        }
        Path(path).write_text(json.dumps(receipt, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
        self._log(f"Saved measurement receipt {Path(path).name}.")

    def toggle_diagnostics(self) -> None:
        if self._diagnostics and self._diagnostics.winfo_exists():
            self._diagnostics.destroy()
            self._diagnostics = None
            self._diag_text = None
            return
        win = tk.Toplevel(self.root)
        win.title("SDR8266 diagnostics · raw metadata and bounded log")
        win.geometry("760x440")
        win.rowconfigure(0, weight=1)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(2, weight=0)
        text = tk.Text(win, wrap="none", font=("Consolas", 9), height=20, width=100)
        ybar = ttk.Scrollbar(win, orient="vertical", command=text.yview)
        xbar = ttk.Scrollbar(win, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set, state="disabled")
        text.grid(row=0, column=0, sticky="nsew")
        ybar.grid(row=0, column=1, sticky="ns")
        xbar.grid(row=1, column=0, sticky="ew")
        actions = ttk.Frame(win, padding=(6, 4))
        actions.grid(row=2, column=0, sticky="ew")
        ttk.Button(actions, text="Copy JSON", command=self.copy_diagnostics).pack(side="left")
        ttk.Button(actions, text="Save JSON…", command=self.export_diagnostics).pack(side="left", padx=(6, 0))
        self._diagnostics, self._diag_text = win, text
        self._refresh_diagnostics()

    def _diagnostics_payload(self) -> dict[str, Any]:
        preview = [{"index": int(i), "i": float(sample.real), "q": float(sample.imag)}
                   for i, sample in enumerate(self.iq[:32])]
        return {
            "capture_metadata": self.metadata,
            "raw_sample_preview_iq": preview,
            "current_measurement": self.last_report,
            "serial_state": self.serial_state,
            "serial_firmware_info": ({k: v for k, v in self.serial_info.items()
                                       if k not in {"chip_id", "flash_chip_id"}}
                                      if self.serial_info else None),
            "last_serial_exchange": self.last_exchange,
            "physical_capture_receipt": self.capture_receipt,
            "logs_last_120": self.logs[-120:],
        }

    def copy_diagnostics(self) -> None:
        try:
            payload = json.dumps(self._diagnostics_payload(), indent=2, sort_keys=True, default=str)
            self.root.clipboard_clear()
            self.root.clipboard_append(payload)
            self._log("Copied redacted diagnostics JSON, including the bounded log, to the clipboard.")
        except Exception as exc:
            self._log(f"Diagnostics copy failed: {exc}")
            messagebox.showerror("Copy failed", str(exc))

    def export_diagnostics(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=(("Diagnostics JSON", "*.json"),))
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self._diagnostics_payload(), indent=2,
                                             sort_keys=True, default=str) + "\n",
                                  encoding="utf-8")
            self._log(f"Saved redacted diagnostics JSON to {Path(path).name}.")
        except Exception as exc:
            self._log(f"Diagnostics export failed: {exc}")
            messagebox.showerror("Export failed", str(exc))

    def _refresh_diagnostics(self) -> None:
        if not self._diag_text or not self._diag_text.winfo_exists():
            return
        self._diag_text.configure(state="normal")
        self._diag_text.delete("1.0", "end")
        self._diag_text.insert("1.0", json.dumps(self._diagnostics_payload(), indent=2,
                                                  sort_keys=True, default=str))
        self._diag_text.configure(state="disabled")

    def close(self) -> None:
        if self.capture_busy:
            messagebox.showinfo(
                "Capture in progress",
                "The finite receiver operation is still running. Its owned source has a 30-second firmware stop bound; wait for the capture or failure receipt before closing.",
                parent=self.root,
            )
            return
        self.stop_audio()
        try:
            self._wav_tmp.unlink(missing_ok=True)
        except OSError:
            pass
        self.root.destroy()


if __name__ == "__main__":
    launch(Path(__file__).resolve().parents[1])
