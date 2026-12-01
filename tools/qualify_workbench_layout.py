#!/usr/bin/env python3
"""Measure the real Tk workbench layout at its normal and minimum sizes.

This is a geometry check, not screenshot-level visual QA. It creates a hidden
zero-opacity window, loads the default synthetic fixture, and never opens a
serial port or plays audio.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import tkinter as tk
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from workbench import SDRWorkbench  # noqa: E402


MINIMUM_SIZE = ("minimum", "900x580", 850, 350)


def available_screen() -> tuple[int, int]:
    """Return the desktop size available to Tk, including hosted Windows CI."""
    probe = tk.Tk()
    try:
        probe.withdraw()
        probe.update_idletasks()
        return probe.winfo_screenwidth(), probe.winfo_screenheight()
    finally:
        probe.destroy()


def sizes_for_screen(screen_width: int, screen_height: int) -> tuple[tuple[str, str, int, int], ...]:
    """Use a useful standard window that fits the available desktop."""
    if screen_width < 964 or screen_height < 648:
        raise RuntimeError(
            f"screen {screen_width}x{screen_height} is too small to qualify the 900x580 minimum window"
        )
    if screen_width >= 1244 and screen_height >= 828:
        standard_geometry = "1180x760"
        standard_plot = (1000, 500)
    else:
        width = min(1180, screen_width - 64)
        height = min(760, screen_height - 68)
        standard_geometry = f"{width}x{height}"
        standard_plot = (max(850, width - 80), max(350, height - 260))
    return (("standard", standard_geometry, *standard_plot), MINIMUM_SIZE)


def inspect_size(name: str, geometry: str, minimum_plot: tuple[int, int]) -> dict[str, object]:
    app = SDRWorkbench(ROOT, geometry)
    root = app.root
    try:
        root.attributes("-alpha", 0.0)
        root.deiconify()
        root.update_idletasks()
        root.update()

        expected_width, expected_height = (int(item) for item in geometry.split("x", 1))
        actual_width, actual_height = root.winfo_width(), root.winfo_height()
        children = sorted(root.winfo_children(),
                          key=lambda widget: int(widget.grid_info().get("row", 0)))
        rows = []
        for row, widget in enumerate(children):
            rows.append({
                "row": row,
                "class": widget.winfo_class(),
                "width_px": widget.winfo_width(),
                "height_px": widget.winfo_height(),
                "requested_width_px": widget.winfo_reqwidth(),
                "requested_height_px": widget.winfo_reqheight(),
            })

        canvas = app.canvas.get_tk_widget()
        plot_width, plot_height = canvas.winfo_width(), canvas.winfo_height()
        non_plot_rows = [item for index, item in enumerate(rows) if index != 3]
        controls_fit = all(item["requested_width_px"] <= item["width_px"]
                           for item in non_plot_rows)
        window_matches = (actual_width == expected_width and
                          actual_height == expected_height)
        plot_fits = (plot_width >= minimum_plot[0] and
                     plot_height >= minimum_plot[1])

        capture_path = ROOT / "evidence" / "physical" / "rx" / "rawburst-board-a-active-01.cap20"
        with patch("workbench.filedialog.askopenfilename", return_value=str(capture_path)):
            app.load_file()
        root.update_idletasks()
        root.update()
        cap20_replay = {
            "data_origin": app.data_origin,
            "sample_count": int(app.iq.size),
            "sample_rate_hz": float(app.rate),
            "sample_rate_display": app._sample_rate_display(),
            "sample_rate_basis": app._sample_rate_basis_label(),
            "spectrum_title": app.ax_spectrum.get_title(loc="left"),
            "frequency_axis_label": app.ax_waterfall.get_xlabel(),
            "time_axis_label": app.ax_waterfall.get_ylabel(),
            "time_tick_labels": [
                label.get_text() for label in app.ax_waterfall.get_yticklabels()
            ],
            "status": app.status_var.get(),
            "measurement_gaps": app.last_report.get("gaps"),
            "measurement_dropped_samples": app.last_report.get("dropped_samples"),
            "capture_receipt_loaded": app.capture_receipt is not None,
            "serial_state": app.serial_state,
            "audio_played": False,
        }
        cap20_replay["pass"] = (
            cap20_replay["data_origin"] == "CAPTURE REPLAY"
            and cap20_replay["sample_count"] == 2048
            and cap20_replay["sample_rate_basis"] == "assumed"
            and "40 MS/s assumed" in str(cap20_replay["status"])
            and "40 MS/s (assumed)" in str(cap20_replay["spectrum_title"])
            and "assumed rate" in str(cap20_replay["frequency_axis_label"])
            and "Capture time" in str(cap20_replay["time_axis_label"])
            and "µs" in str(cap20_replay["time_axis_label"])
            and "assumed Fs" in str(cap20_replay["time_axis_label"])
            and len(cap20_replay["time_tick_labels"]) >= 2
            and "gaps unknown" in str(cap20_replay["status"])
            and "drops unknown" in str(cap20_replay["status"])
            and cap20_replay["measurement_gaps"] is None
            and cap20_replay["measurement_dropped_samples"] is None
            and cap20_replay["capture_receipt_loaded"]
            and cap20_replay["serial_state"] == "offline"
        )

        return {
            "name": name,
            "requested_geometry": geometry,
            "actual_geometry": root.winfo_geometry(),
            "tk_version": str(root.tk.call("info", "patchlevel")),
            "window_px": {"width": actual_width, "height": actual_height},
            "screen_px": {"width": root.winfo_screenwidth(),
                          "height": root.winfo_screenheight()},
            "sample_count": int(app.iq.size),
            "sample_rate_hz": float(app.rate),
            "plot_px": {"width": plot_width, "height": plot_height},
            "minimum_plot_px": {"width": minimum_plot[0], "height": minimum_plot[1]},
            "control_rows_fit": controls_fit,
            "plot_area_pass": plot_fits,
            "window_size_pass": window_matches,
            "cap20_replay": cap20_replay,
            "rows": rows,
        }
    finally:
        root.destroy()


def run(output: Path) -> dict[str, object]:
    screen_width, screen_height = available_screen()
    sizes = sizes_for_screen(screen_width, screen_height)
    results = [inspect_size(name, geometry, (min_width, min_height))
               for name, geometry, min_width, min_height in sizes]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                check=True, capture_output=True,
                                text=True).stdout.strip())
    source = ROOT / "tools" / "workbench.py"
    runner = Path(__file__).resolve()
    passed = all(item["control_rows_fit"] and item["plot_area_pass"] and
                 item["window_size_pass"] and item["cap20_replay"]["pass"]
                 for item in results)
    receipt = {
        "mission": "SDR8266-WORKBENCH-LAYOUT-001",
        "claim_class": "NATIVE-EXECUTED",
        "result": "PASS" if passed else "FAIL",
        "source": "tools/workbench.py",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "runner_sha256": hashlib.sha256(runner.read_bytes()).hexdigest(),
        "git_head": head,
        "working_tree_dirty": dirty,
        "runtime": {
            "python": sys.version.split()[0],
            "os": platform.platform(),
            "tk": results[0]["tk_version"] if results else None,
        },
        "desktop_px": {"width": screen_width, "height": screen_height},
        "layout_policy": "standard window scales to available desktop; minimum window remains 900x580",
        "data_origin": "CAPTURE REPLAY",
        "initial_data_origin": "SYNTHETIC",
        "sample_count": results[0]["sample_count"] if results else 0,
        "sample_rate_hz": results[0]["sample_rate_hz"] if results else None,
        "serial_ports_opened": False,
        "audio_played": False,
        "screenshot_captured": False,
        "scope": "Tk geometry and validated CAP20 replay state; this does not replace visual inspection.",
        "sizes": results,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing receipt: {output}")
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = (Path(sys.argv[1]) if len(sys.argv) > 1
              else ROOT / "evidence" / "ui" / f"workbench-layout-{timestamp}.json")
    receipt = run(output)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
