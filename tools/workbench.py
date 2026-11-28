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
from typing import Any

import numpy as np
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure


def launch(repo_root: Path, geometry: str = "1180x760") -> None:
    sys.path.insert(0, str(repo_root / "python"))
    app = SDRWorkbench(repo_root, geometry)
    app.root.mainloop()


class SDRWorkbench:
    MODES = ("AM", "NFM", "USB", "LSB", "CW")

    def __init__(self, repo_root: Path, geometry: str = "1180x760") -> None:
        from sdr8266 import dsp, fixtures
        from sdr8266.formats import read_cf32, write_cf32, write_wav
        from sdr8266.serialbench import candidates, identify_exchange

        self.dsp = dsp
        self.fixtures = fixtures
        self.read_cf32 = read_cf32
        self.write_cf32 = write_cf32
        self.write_wav = write_wav
        self.list_candidates = candidates
        self.identify_exchange = identify_exchange
        self.repo_root = repo_root
        self.root = tk.Tk()
        self.root.title("SDR8266 · Narrowband Research Workbench")
        self.root.geometry(geometry)
        self.root.minsize(900, 580)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.iq = np.empty(0, dtype=np.complex128)
        self.rate = 24000.0
        self.metadata: dict[str, Any] = {}
        self.source_name = "No capture loaded"
        self.audio = np.empty(0, dtype=np.float64)
        self.audio_delay = 0
        self.last_report: dict[str, Any] = {}
        self.serial_info: dict[str, Any] | None = None
        self.last_exchange: dict[str, Any] | None = None
        self.serial_state = "offline"
        self.logs: list[str] = []
        self._diagnostics: tk.Toplevel | None = None
        self._diag_text: tk.Text | None = None
        self._wav_tmp = Path(tempfile.gettempdir()) / "sdr8266-workbench-monitor.wav"
        self.mode_var = tk.StringVar(value="NFM")
        self.offset_var = tk.StringVar(value="0")
        self.cutoff_var = tk.StringVar(value="3000")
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
        ttk.Label(title, text="Narrowband research workbench · receive-only", foreground="#555555").grid(row=0, column=1, padx=(8, 10), sticky="e")
        ttk.Button(title, text="Open IQ…", command=self.load_file).grid(row=0, column=2, padx=2)
        ttk.Button(title, text="Synthetic", command=self.make_synthetic).grid(row=0, column=3, padx=2)
        ttk.Button(title, text="Save IQ…", command=self.save_iq).grid(row=0, column=4, padx=2)
        ttk.Button(title, text="Save WAV…", command=self.save_audio).grid(row=0, column=5, padx=2)
        ttk.Button(title, text="Receipt…", command=self.save_receipt).grid(row=0, column=6, padx=2)
        ttk.Button(title, text="Diagnostics", command=self.toggle_diagnostics).grid(row=0, column=7, padx=(6, 0))

        device = ttk.LabelFrame(root, text="Device · USB-to-UART", padding=(7, 4))
        device.grid(row=1, column=0, sticky="ew", padx=8, pady=(3, 2))
        ttk.Label(device, text="CH340 port").grid(row=0, column=0, padx=(0, 5))
        self.port_combo = ttk.Combobox(device, textvariable=self.port_var, width=12, state="readonly")
        self.port_combo.grid(row=0, column=1, padx=2)
        ttk.Button(device, text="Refresh", command=self.refresh_ports).grid(row=0, column=2, padx=2)
        ttk.Label(device, text="Diagnostic link · 115200 8N1").grid(row=0, column=3, padx=(10, 4))
        ttk.Button(device, text="Verify ID", command=self.connect_device).grid(row=0, column=4, padx=2)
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

        plot_frame = ttk.Frame(root, padding=(8, 1, 8, 2))
        plot_frame.grid(row=3, column=0, sticky="nsew")
        plot_frame.columnconfigure(0, weight=1)
        plot_frame.rowconfigure(0, weight=1)
        self.figure = Figure(figsize=(10, 6), dpi=100, constrained_layout=True)
        self.ax_spectrum = self.figure.add_subplot(211)
        self.ax_waterfall = self.figure.add_subplot(212, sharex=self.ax_spectrum)
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_frame)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")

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
        self._log(f"Found {len(ports)} CH340 bridge candidate(s); no other COM class is shown.")

    def connect_device(self) -> None:
        port = self.port_var.get().strip()
        if not port:
            messagebox.showinfo("No CH340 board", "Replay and synthetic analysis remain available without a connected board.")
            return
        self.serial_state = "connecting"
        self.device_state_label.configure(text="Connecting…", foreground="#8a6d1d")
        self.status_var.set("Checking selected CH340 port · one INFO request, then close")
        self._log(f"Opening explicitly selected {port} at 115200 8N1 for one INFO request.")

        def worker() -> None:
            try:
                info, exchange = self.identify_exchange(port, 115200)
                self.root.after(0, lambda: self._connect_result(info, exchange, None))
            except Exception as exc:
                self.root.after(0, lambda error=str(exc): self._connect_result(None, None, error))

        threading.Thread(target=worker, daemon=True).start()

    def _connect_result(self, info: dict[str, Any] | None,
                        exchange: dict[str, Any] | None, error: str | None) -> None:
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
        self.serial_info = None
        self.serial_state = "offline"
        self.device_state_label.configure(text="Offline · replay ready", foreground="#3a6b41")
        self.status_var.set("Replay mode · no board required")
        self._log("Cleared the displayed identity; the serial port was already closed and no RF control was sent.")

    def load_file(self) -> None:
        path = filedialog.askopenfilename(title="Open complex I/Q capture",
                                         filetypes=(("SDR8266 CF32", "*.cf32"),
                                                    ("Complex samples", "*.cfile *.iq"),
                                                    ("All files", "*.*")))
        if not path:
            return
        try:
            iq, metadata = self.read_cf32(path)
            self.iq = iq
            self.metadata = metadata
            self.rate = float(metadata["sample_rate_hz"])
            self.source_name = Path(path).name
            self._log(f"Loaded {self.source_name}: {iq.size} complex samples at {self.rate:g} samples/s.")
            self.apply()
        except Exception as exc:
            self._log(f"Open failed: {exc}")
            messagebox.showerror("Cannot open capture", str(exc))

    def make_synthetic(self) -> None:
        self.rate = 24000.0
        self.iq, self.metadata = self.fixtures.make_fixture("nfm", self.rate, 2.0, 1000.0, 8266)
        self.source_name = "Original synthetic NFM · 1 kHz + 1.5 kHz audio"
        self.mode_var.set("NFM")
        self.deviation_var.set("1500")
        self.cutoff_var.set("3000")
        self.offset_var.set("0")
        self._log("Generated deterministic two-tone synthetic I/Q; no radio or board was used.")
        self.apply()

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
        mode = self.mode_var.get()
        offset = float(self.offset_var.get())
        cutoff = float(self.cutoff_var.get())
        deviation = float(self.deviation_var.get())
        beat = float(self.beat_var.get())
        if cutoff >= self.rate / 2:
            raise ValueError("audio low-pass cutoff must be below half the sample rate")
        self.audio, self.audio_delay = self.dsp.demodulate(
            self.iq, self.rate, mode, offset_hz=offset, cutoff_hz=cutoff,
            deviation_hz=deviation, beat_hz=beat, taps=129)
        return self.audio * (10.0 ** (float(self.gain_var.get()) / 20.0))

    def _waterfall(self) -> tuple[np.ndarray, np.ndarray]:
        nfft = min(1024, max(64, 2 ** int(math.floor(math.log2(max(64, min(1024, self.iq.size)))))))
        hop = max(1, nfft // 2)
        rows = []
        for start in range(0, max(1, self.iq.size - nfft + 1), hop):
            block = self.iq[start:start + nfft]
            if block.size < nfft:
                break
            _, db = self.dsp.spectrum(block, self.rate, nfft)
            rows.append(db)
        if not rows:
            _, db = self.dsp.spectrum(self.iq, self.rate, min(max(2, self.iq.size), nfft))
            rows = [db]
        matrix = np.asarray(rows[-100:])
        freqs = np.fft.fftshift(np.fft.fftfreq(matrix.shape[1], 1.0 / self.rate))
        return freqs, matrix

    def apply(self) -> None:
        if self.iq.size == 0:
            return
        started = time.perf_counter()
        try:
            audio = self._process_audio()
            freqs, db = self.dsp.spectrum(self.iq, self.rate, min(4096, self.iq.size))
            wf_freqs, waterfall = self._waterfall()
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
        self.ax_spectrum.set_title(f"{self.source_name}   ·   {self.rate / 1000:g} kS/s   ·   {self.mode_var.get()}", loc="left", fontsize=10)
        self.ax_spectrum.set_xlim(-self.rate / 2000, self.rate / 2000)
        self.ax_spectrum.grid(True, alpha=0.2)
        self.ax_waterfall.imshow(waterfall, aspect="auto", origin="lower", cmap="inferno",
                                 extent=(wf_freqs[0] / 1000, wf_freqs[-1] / 1000, 0, waterfall.shape[0]),
                                 vmin=-100, vmax=0, interpolation="nearest")
        self.ax_waterfall.set_ylabel("Capture time · windows")
        self.ax_waterfall.set_xlabel("Complex-baseband frequency · kHz")
        self.ax_waterfall.set_xlim(-self.rate / 2000, self.rate / 2000)
        self.figure.canvas.draw_idle()
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        self.processing_var.set(f"DSP {elapsed_ms:.1f} ms · audio {audio.size} samples · FIR delay {self.audio_delay}")
        gaps = int(self.metadata.get("gap_count", 0))
        dropped = int(self.metadata.get("dropped_samples", 0))
        source_class = "IDENTIFIED DIAGNOSTIC" if self.serial_state == "identified-diagnostic" else "REPLAY"
        self.status_var.set(f"{source_class} · {self.source_name} · {self.rate / 1000:g} kS/s · {self.iq.size:,} samples · gaps {gaps} · dropped {dropped}")
        self.last_report = {
            "source": self.source_name,
            "mode": self.mode_var.get(),
            "sample_rate_hz": self.rate,
            "sample_count": int(self.iq.size),
            "duration_s": float(self.iq.size / self.rate),
            "gaps": gaps,
            "dropped_samples": dropped,
            "digital_tune_hz": float(self.offset_var.get()),
            "audio_cutoff_hz": float(self.cutoff_var.get()),
            "audio_samples": int(audio.size),
            "filter_delay_samples_trimmed": self.audio_delay,
            "dsp_update_ms": elapsed_ms,
            "claim_class": "NATIVE-EXECUTED",
        }
        self._refresh_diagnostics()

    def save_audio(self) -> None:
        if self.iq.size == 0:
            return
        path = filedialog.asksaveasfilename(defaultextension=".wav",
                                           filetypes=(("Mono PCM16 WAV", "*.wav"),))
        if not path:
            return
        try:
            audio = self._process_audio()
            self.write_wav(path, audio, self.rate, peak=0.5)
            self._log(f"Saved mono PCM16 WAV at {self.rate:g} Hz with a -6 dBFS peak ceiling.")
        except Exception as exc:
            self._log(f"WAV export failed: {exc}")
            messagebox.showerror("WAV export failed", str(exc))

    def play_audio(self) -> None:
        try:
            import winsound
            audio = self._process_audio()
            self.write_wav(self._wav_tmp, audio, self.rate, peak=0.25)
            winsound.PlaySound(str(self._wav_tmp), winsound.SND_FILENAME | winsound.SND_ASYNC)
            self._log("Started conservative asynchronous WAV monitoring at a -12 dBFS peak ceiling.")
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
        self.stop_audio()
        try:
            self._wav_tmp.unlink(missing_ok=True)
        except OSError:
            pass
        self.root.destroy()


if __name__ == "__main__":
    launch(Path(__file__).resolve().parents[1])
