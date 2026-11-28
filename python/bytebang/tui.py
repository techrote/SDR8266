"""Small real terminal workbench; no curses dependency, including on Windows."""
from __future__ import annotations

from dataclasses import replace
import json
import math
import os
from pathlib import Path
import select
import sys
import time

import numpy as np

from .artifacts import load_capture, save_capture, save_image, write_json
from .cli import configuration, decode_capture
from .encoders import encode_levels, unpack_bits
from .scenes import SCENES, render_scene
from .television import generate_tv

SHADES = " .:-=+*#%@"
PROFILES = ("pal625", "pal-progressive", "tal")
ENCODERS = ("pwm", "pdm", "sigma-delta")
SIZES = ((64, 48), (96, 72), (128, 96), (160, 120), (256, 192), (320, 240))


def character_preview(frame, width=52, height=16):
    values = np.asarray(frame)
    if values.ndim != 2 or values.size == 0:
        raise ValueError("preview requires a nonempty luminance frame")
    yy = np.linspace(0, values.shape[0] - 1, height).astype(int)
    xx = np.linspace(0, values.shape[1] - 1, width).astype(int)
    indices = np.clip(values[np.ix_(yy, xx)].astype(int) * len(SHADES) // 256, 0, len(SHADES) - 1)
    return ["".join(SHADES[int(c)] for c in row) for row in indices]


def signal_preview(frame, encoder, width=52):
    row = np.asarray(frame)[len(frame) // 2].astype(float) / 255
    levels = np.repeat(0.3 + 0.7 * row, 8)
    bits = unpack_bits(encode_levels(levels, method=encoder), len(levels))
    indices = np.linspace(0, len(bits) - 1, width).astype(int)
    return "".join("^" if bit else "_" for bit in bits[indices])


class Workbench:
    def __init__(self, args):
        if not math.isfinite(args.interval) or not 0.02 <= args.interval <= 10:
            raise ValueError("TUI interval must be 0.02..10 seconds")
        if not 0 <= args.ticks <= 10000:
            raise ValueError("TUI tick count outside bounds")
        self.args = args
        self.mode = args.mode
        self.config = configuration(args)
        if args.scene not in SCENES:
            raise ValueError("unknown scene")
        self.scene, self.encoder = args.scene, args.encoder
        self.frame_index = 0
        self.message = "Ready. All output measurements remain unqualified."
        self.running = True
        self.client = None
        self.replay = self.decoded = None
        self.last_preview_seconds = None
        self.last_host_cpu = None
        self.capture_count = 0
        if self.mode == "replay":
            if not args.input:
                raise ValueError("replay requires --input capture directory")
            self.replay = load_capture(args.input)
            self.decoded = decode_capture(self.replay, width=self.config.width, height=self.config.height,
                                          profile="auto", config=self.config if args.config else None)
            self.message = f"Integrity PASS; original source {self.replay.manifest['source']}"
        if self.mode == "live":
            if not args.port:
                raise ValueError("live mode requires an explicit --port")
            from .device import DeviceClient, open_serial
            self.client = DeviceClient(open_serial(args.port))
            try:
                self.client.identify()
            except Exception:
                self.client.close()
                raise
            self.message = "Live telemetry only. This TUI cannot arm or start a device."

    def close(self):
        if self.client:
            self.client.close()

    def capture(self):
        self.args.output.mkdir(parents=True, exist_ok=True)
        target = self.args.output / f"capture-{self.capture_count:04d}"
        while target.exists():
            self.capture_count += 1
            target = self.args.output / f"capture-{self.capture_count:04d}"
        if self.mode == "live":
            target.mkdir()
            write_json(target / "telemetry.json", {
                "source": "LIVE_DEVICE", "evidence_class": "DEVICE_TELEMETRY",
                "identity": self.client.identity, "status": self.client.command("STATUS"),
                "physical_waveform_observation": "NOT_RUN"})
        elif self.mode == "replay":
            target.mkdir()
            save_image(target / "decoded.png", self.decoded.frame)
            write_json(target / "replay.json", {"source": "REPLAY", "diagnostics": self.decoded.diagnostics,
                "original_manifest": self.replay.manifest})
        else:
            wave = generate_tv(self.config, self.scene, self.frame_index, self.encoder)
            save_capture(target, wave)
            decoded = decode_capture(load_capture(target), width=self.config.width,
                                      height=self.config.height, profile=self.config.profile, config=self.config)
            save_image(target / "source.png", wave.source)
            save_image(target / "decoded.png", decoded.frame)
            write_json(target / "decode.json", decoded.diagnostics)
        self.capture_count += 1
        self.message = f"Saved {target}"

    def handle(self, key):
        key = key.strip().upper()
        if key in ("X", "Q", "ESC"):
            self.running = False
            return
        if key == "C":
            self.capture()
            return
        if key == "S" and self.mode == "live":
            self.client.stop()
            self.message = "Software STOPPED verified. Physical output was not observed."
            return
        if self.mode != "simulation":
            self.message = "Only C capture, S live stop, and X exit apply in this mode."
            return
        if key == "1":
            profile = PROFILES[(PROFILES.index(self.config.profile) + 1) % len(PROFILES)]
            self.config = replace(self.config, profile=profile, total_lines=None, line_us=64.0,
                                  sync_us=4.7, active_start_us=10.5, active_end_us=62.5, line_repeat=1)
        elif key == "2":
            self.encoder = ENCODERS[(ENCODERS.index(self.encoder) + 1) % len(ENCODERS)]
        elif key == "3":
            self.scene = SCENES[(SCENES.index(self.scene) + 1) % len(SCENES)]
        elif key == "4":
            current = (self.config.width, self.config.height)
            size = SIZES[(SIZES.index(current) + 1) % len(SIZES)] if current in SIZES else SIZES[0]
            self.config = replace(self.config, width=size[0], height=size[1], total_lines=None)
        elif key == "B":
            from .benchmark import run_benchmark
            result = run_benchmark(samples=8192, repeat=1)
            target = self.args.output / f"benchmark-{time.time_ns()}.json"
            write_json(target, result)
            rates = [r["host_encode_bits_per_second"] / 1e6 for r in result["rows"]]
            self.message = f"Host encoder {min(rates):.2f}..{max(rates):.2f} Mbit/s; saved {target}"
            return
        else:
            return
        self.config.validate()
        self.message = "Simulation setting changed. C generates and independently decodes a waveform."

    def screen(self):
        if self.mode == "live":
            status = self.client.command("STATUS")
            identity = self.client.identity
            lines = ["SDR8266 // BYTEBANG-TV LAB", "SOURCE LIVE_DEVICE | evidence DEVICE_TELEMETRY",
                     f"DEVICE {identity.get('chip', identity.get('device', 'UNKNOWN'))}  BACKEND {identity.get('backend', 'UNKNOWN')}",
                     "PHYSICAL WAVEFORM: NOT RUN | no receiver image available", "",
                     json.dumps(status, indent=2, sort_keys=True), "", "[C] Save telemetry  [S] Stop  [X] Exit", self.message]
            return "\n".join(lines)
        before, cpu_before = time.perf_counter(), time.process_time()
        if self.mode == "replay":
            frame = self.decoded.frame
            origin = self.replay.manifest["source"]
            heading = f"SOURCE REPLAY (original {origin}) | independently decoded waveform"
            waveform = "Waveform SHA-256 " + self.replay.manifest["waveform_sha256"][:20]
            timing = "Decoded timing: " + json.dumps(self.decoded.diagnostics, sort_keys=True)[:170]
            profile_label = self.decoded.diagnostics["profile_detected"]
            metadata = self.replay.manifest.get("metadata", {})
            scene_label = str(metadata.get("scene", "UNKNOWN"))
            encoder_label = str(metadata.get("encoder", "UNKNOWN"))
        else:
            frame = render_scene(self.scene, self.config.width, self.config.height, self.frame_index)
            heading = "SOURCE SIMULATION | animated SOURCE preview; C reconstructs packed waveform"
            waveform = signal_preview(frame, self.encoder)
            timing = (f"MODEL lines/s {1e6/self.config.line_us:.3f}  frames/s {1e6/self.config.line_us/self.config.lines:.4f}"
                      f"  bit clock {self.config.sample_rate/1e6:.3f} Mbit/s")
            profile_label, scene_label, encoder_label = self.config.profile, self.scene, self.encoder
        preview = character_preview(frame)
        elapsed = time.perf_counter() - before
        cpu = time.process_time() - cpu_before
        self.last_preview_seconds = elapsed
        self.last_host_cpu = 100 * cpu / max(elapsed, 1e-12)
        lines = ["SDR8266 // BYTEBANG-TV LAB", heading,
                 f"PROFILE {profile_label.upper()}  ENCODER {encoder_label.upper()}  SCENE {scene_label.upper()}",
                 f"RESOLUTION {frame.shape[1]} x {frame.shape[0]}  FRAME {self.frame_index}",
                 "", *preview, "", "SIGNAL PREVIEW / ID", waveform, "", timing,
                 f"HOST preview time {elapsed*1000:.3f} ms | process CPU during preview {self.last_host_cpu:.1f}%",
                 "DEVICE bitrate / CPU / heap / underruns: NOT MEASURED",
                 "DIGITAL / ANALOGUE / RF / RECEIVER: NOT RUN", "",
                 "[1] Format  [2] Encoder  [3] Scene  [4] Resolution  [B] Benchmark  [C] Capture  [X] Exit",
                 self.message]
        return "\n".join(lines)


def _key():
    if os.name == "nt":
        import msvcrt
        return msvcrt.getwch() if msvcrt.kbhit() else ""
    return sys.stdin.read(1) if select.select([sys.stdin], [], [], 0)[0] else ""


def run(args):
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not args.script
    limit = args.ticks if args.ticks else (0 if interactive else max(1, len(args.script.split(","))))
    script = [key for key in args.script.split(",") if key]
    terminal = None
    workbench = Workbench(args)
    try:
        if interactive and os.name != "nt":
            import termios
            import tty
            terminal = termios.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin.fileno())
        if interactive:
            print("\x1b[?25l", end="")
        tick = 0
        while workbench.running and (not limit or tick < limit):
            if interactive:
                print("\x1b[H\x1b[2J", end="")
            print(workbench.screen(), flush=True)
            key = script.pop(0) if script else (_key() if interactive else "")
            if key:
                try:
                    workbench.handle(key)
                except (ValueError, OSError, RuntimeError) as exc:
                    if not interactive:
                        raise
                    workbench.message = f"ERROR: {exc}"
            workbench.frame_index = (workbench.frame_index + 1) % 1_000_000
            tick += 1
            if interactive:
                time.sleep(args.interval)
        return 0
    finally:
        workbench.close()
        if terminal is not None:
            import termios
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, terminal)
        if interactive:
            print("\x1b[?25h", end="", flush=True)
