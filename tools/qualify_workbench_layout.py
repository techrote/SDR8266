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
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from workbench import SDRWorkbench  # noqa: E402


SIZES = (("standard", "1180x760", 1000, 500),
         ("minimum", "900x580", 850, 350))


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
            "rows": rows,
        }
    finally:
        root.destroy()


def run(output: Path) -> dict[str, object]:
    results = [inspect_size(name, geometry, (min_width, min_height))
               for name, geometry, min_width, min_height in SIZES]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                check=True, capture_output=True,
                                text=True).stdout.strip())
    source = ROOT / "tools" / "workbench.py"
    runner = Path(__file__).resolve()
    passed = all(item["control_rows_fit"] and item["plot_area_pass"] and
                 item["window_size_pass"] for item in results)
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
        "data_origin": "SYNTHETIC",
        "sample_count": results[0]["sample_count"] if results else 0,
        "sample_rate_hz": results[0]["sample_rate_hz"] if results else None,
        "serial_ports_opened": False,
        "audio_played": False,
        "screenshot_captured": False,
        "scope": "Tk geometry/space check only; this does not replace visual inspection.",
        "sizes": results,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing receipt: {output}")
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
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
