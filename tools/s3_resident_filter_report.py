#!/usr/bin/env python3
"""Source-bound filter-selection figures from production C coefficients.

This is an offline coefficient-response laboratory. It does not execute an S3,
model intermediate fixed-point rounding, or qualify RF acquisition. Optional
plot dependencies are pinned in specimens/s3-resident-instrument/filter-report-requirements.txt.
"""
from __future__ import annotations

import argparse
import cmath
import csv
import hashlib
import html
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "specimens/s3-resident-instrument"
COMMON = SPEC / "common"
EXPORTER = SPEC / "tests/export_filter_coefficients.c"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*arguments: str) -> str:
    return subprocess.check_output(["git", *arguments], cwd=ROOT, text=True).strip()


def export_coefficients(output: Path, require_clean: bool) -> tuple[dict, dict]:
    head, tree = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")
    if not re.fullmatch(r"[0-9a-f]{40}", head) or not re.fullmatch(r"[0-9a-f]{40}", tree):
        raise ValueError("Invalid source identity")
    dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
    if require_clean and dirty:
        raise ValueError("Source has local changes; commit or preserve their ownership before requiring a clean receipt")
    win = platform.system() == "Windows"
    compiler = shutil.which("cl" if win else os.environ.get("CC", "cc"))
    if not compiler:
        raise ValueError("A C11 compiler is required (MSVC Developer Command Prompt on Windows)")
    compiler_info = subprocess.run([compiler, "/Bv" if win else "--version"],
                                   text=True, capture_output=True)
    compiler_version = (compiler_info.stdout + compiler_info.stderr).strip().splitlines()[:12]
    output.mkdir(parents=True, exist_ok=True)
    identity = output / "source_identity.h"
    identity.write_text(f'#define SRI_SOURCE_COMMIT "{head}"\n#define SRI_SOURCE_DIRTY {int(dirty)}\n', encoding="utf-8")
    executable = output / ("filter_coefficients.exe" if win else "filter_coefficients")
    units = [COMMON / "sri_dsp.c", COMMON / "sri_multistage.c", EXPORTER]
    if win:
        command = [compiler, "/nologo", "/std:c11", "/O2", "/MT", "/W4", "/WX",
                   "/I" + str(COMMON), "/FI" + str(identity), "/Fe:" + str(executable), *map(str, units)]
    else:
        command = [compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion",
                   "-Wshadow", "-pedantic", "-I", str(COMMON), "-include", str(identity),
                   *map(str, units), "-lm", "-o", str(executable)]
    result = subprocess.run(command, cwd=output, text=True, capture_output=True)
    (output / "compile.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise ValueError("Coefficient exporter compilation failed; inspect compile.log")
    raw = subprocess.check_output([str(executable)], cwd=ROOT)
    (output / "coefficients.json").write_bytes(raw)
    data = json.loads(raw)
    if data["source_commit"] != head or data["source_dirty"] != dirty or data["target_execution"] is not False:
        raise ValueError("Exporter provenance does not match its build")
    sources = units + [COMMON / name for name in ("sri_dsp.h", "sri_multistage.h", "sri_fir_kernels.h",
                                                "sri_power_thresholds.h", "sri_types.h")]
    sources += [Path(__file__), SPEC / "filter-report-requirements.txt"]
    receipt = {
        "source_commit": head, "source_tree": tree, "source_dirty": dirty,
        "classification": "NATIVE_PRODUCTION_COEFFICIENTS_WITH_INDEPENDENT_LINEAR_RESPONSE",
        "platform": platform.platform(), "compiler_version": compiler_version, "compile_command": command,
        "coefficient_exporter_sha256": digest(executable), "coefficients_sha256": digest(output / "coefficients.json"),
        "sources": {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in sources},
        "target_execution": False, "rf_calibration": False,
    }
    return data, receipt


def analyze(data: dict, nfft: int) -> tuple[list[dict], dict, object, dict]:
    import numpy as np

    if nfft < 16384 or nfft > 1048576 or nfft & (nfft - 1):
        raise ValueError("Response FFT grid must be a power of two from 16384 through 1048576")
    bins = np.arange(nfft // 2 + 1, dtype=np.int64)
    frequency = bins.astype(np.float64) / nfft
    rows, curves = [], {}
    gates = {"coefficient_prototype_comparisons": 0, "quantized_coefficient_comparisons": 0,
             "direct_polynomial_points": 0, "composite_grid_points": 0,
             "maximum_float_coefficient_error": 0.0, "maximum_direct_polynomial_error": 0.0,
             "maximum_composite_response_error": 0.0, "maximum_passband_phase_error_radians": 0.0}
    for profile in data["profiles"]:
        response = np.ones(len(bins), dtype=np.complex128)
        impulse = np.array([1.0], dtype=np.float64)
        prefix, delay, actual = 1, 0, []
        for stage in profile["stages"]:
            taps, factor = stage["taps"], stage["decimation"]
            if not (3 <= taps <= 129 and taps % 2 and 1 <= factor <= 64):
                raise ValueError("Invalid exported FIR geometry")
            # Nine decimal digits round-trip binary32 exactly before conversion
            # to the independent double response calculation.
            floating = np.asarray(stage["float_coefficients"], dtype=np.float32).astype(np.float64)
            if len(floating) != taps or not np.all(np.isfinite(floating)):
                raise ValueError("Invalid exported coefficients")
            fc = float(np.float32(stage["cutoff_cycles_per_stage_input"]))
            prototype = []
            for k in range(taps):
                m = k - taps // 2
                sinc = math.sin(2 * math.pi * fc * m) / (math.pi * m) if m else 2 * fc
                prototype.append(sinc * (0.54 - 0.46 * math.cos(2 * math.pi * k / (taps - 1))))
            prototype = np.asarray(prototype) / math.fsum(prototype)
            error = float(np.max(np.abs(floating - prototype)))
            gates["maximum_float_coefficient_error"] = max(gates["maximum_float_coefficient_error"], error)
            gates["coefficient_prototype_comparisons"] += taps
            if error > 2e-7:
                raise ValueError("Production coefficients disagree with the independent double prototype")
            if profile["backend"] == "q15":
                integer = np.asarray(stage["q15_coefficients"], dtype=np.int64)
                scaled = floating * 32768
                quantized = np.where(scaled >= 0, np.floor(scaled + 0.5), np.ceil(scaled - 0.5)).astype(np.int64)
                quantized[taps // 2] += 32768 - int(np.sum(quantized))
                if len(integer) != taps or not np.array_equal(integer, quantized):
                    raise ValueError("Q15 coefficients disagree with independent half-away rounding and DC correction")
                gates["quantized_coefficient_comparisons"] += taps
                coefficients = integer.astype(np.float64) / 32768
            else:
                coefficients = floating
            actual.append((prefix, coefficients))
            # A stage sees frequency multiplied by all preceding decimations.
            # Integer modular indexing explicitly preserves every folded image.
            response *= np.fft.fft(coefficients, nfft)[(bins * prefix) % nfft]
            upsampled = np.zeros((taps - 1) * prefix + 1)
            upsampled[::prefix] = coefficients
            impulse = np.convolve(impulse, upsampled)
            delay += prefix * (taps // 2)
            prefix *= factor
        if prefix != profile["total_decimation"] or delay != profile["group_delay_input_samples"]:
            raise ValueError("Production group delay/stride differs from independent geometry")
        composite = np.fft.rfft(impulse, nfft)
        error = float(np.max(np.abs(response - composite)))
        gates["maximum_composite_response_error"] = max(gates["maximum_composite_response_error"], error)
        gates["composite_grid_points"] += len(bins)
        if error > 1e-11:
            raise ValueError("Folded-stage product disagrees with the upsampled composite impulse response")
        selected = set(range(0, nfft // 2 + 1, nfft // 128))
        generator = random.Random(8266002 + prefix)
        selected.update(generator.randrange(nfft // 2 + 1) for _ in range(128))
        for edge in (0.2, 0.4, 0.5, 1.0, 1.5):
            center = round(edge * nfft / prefix)
            selected.update(k for k in (center - 1, center, center + 1) if 0 <= k <= nfft // 2)
        for k in sorted(selected):
            direct = 1.0 + 0j
            for prior, coefficients in actual:
                folded = ((float(k) * prior / nfft + 0.5) % 1.0) - 0.5
                direct *= sum(float(c) * cmath.exp(-2j * math.pi * folded * j) for j, c in enumerate(coefficients))
            error = abs(direct - complex(response[k]))
            gates["maximum_direct_polynomial_error"] = max(gates["maximum_direct_polynomial_error"], error)
            gates["direct_polynomial_points"] += 1
            if error > 1e-11:
                raise ValueError("Dense FFT response disagrees with independent direct polynomial evaluation")
        db = 20 * np.log10(np.maximum(np.abs(response), 1e-15))
        pass_mask, stop_mask = frequency <= 0.2 / prefix, frequency >= 0.5 / prefix
        phase = np.angle(response[pass_mask] * np.exp(2j * np.pi * frequency[pass_mask] * delay))
        phase_error = float(np.max(np.abs(phase)))
        gates["maximum_passband_phase_error_radians"] = max(gates["maximum_passband_phase_error_radians"], phase_error)
        if phase_error > 2e-6:
            raise ValueError("Coefficient phase is inconsistent with the declared group delay")
        stop_indices = np.flatnonzero(stop_mask)
        worst = int(stop_indices[int(np.argmax(db[stop_mask]))])
        name = profile["name"] + "-" + profile["backend"]
        curves[name] = db
        rows.append({
            "id": name, "name": profile["name"], "backend": profile["backend"],
            "retained_weak_alternative": profile["retained_weak_alternative"],
            "total_decimation": prefix, "stage_taps": [s["taps"] for s in profile["stages"]],
            "sample_rate_hz": profile["sample_rate_hz"], "output_rate_hz": profile["sample_rate_hz"] / prefix,
            "passband_evaluation_edge_hz": 0.2 * profile["sample_rate_hz"] / prefix,
            "stopband_evaluation_start_hz": 0.5 * profile["sample_rate_hz"] / prefix,
            "group_delay_input_samples": delay, "group_delay_ms": delay * 1000 / profile["sample_rate_hz"],
            "workspace_bytes": profile["workspace_bytes"], "native_state_bytes": profile["native_state_bytes"],
            "complex_fir_macs_per_input": profile["complex_fir_macs_per_input"],
            "dc_gain": float(abs(response[0])), "passband_min_db": float(np.min(db[pass_mask])),
            "passband_max_db": float(np.max(db[pass_mask])), "passband_ripple_db": float(np.ptp(db[pass_mask])),
            "maximum_passband_phase_error_radians": phase_error,
            "worst_sampled_stopband_db": float(db[worst]),
            "worst_sampled_stopband_input_hz": float(frequency[worst] * profile["sample_rate_hz"]),
        })
    return rows, gates, frequency, curves


def figures(output: Path, receipt: dict, rows: list[dict], frequency, curves: dict) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "svg.hashsalt": "sri002-filter-response-v1"})
    groups = ((8, ("single-8",)), (16, ("single-16", "cascade-4x4")),
              (32, ("single-32", "cascade-4x8")), (64, ("cascade-4x4x4",)))
    palette = {"single-8": "#2563eb", "single-16": "#c2410c", "single-32": "#c2410c",
               "cascade-4x4": "#2563eb", "cascade-4x8": "#2563eb", "cascade-4x4x4": "#2563eb"}
    result = []
    for near, filename in ((True, "filter-near-channel"), (False, "filter-full-input-band")):
        fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.3), sharey=True)
        for axis, (factor, names) in zip(axes.flat, groups):
            keep = frequency * factor <= 1.5 if near else np.arange(len(frequency)) % max(1, (len(frequency)-1)//4096) == 0
            x = frequency[keep] * factor if near else frequency[keep] * 125000 / 1000
            for name in names:
                for backend in ("float", "q15"):
                    axis.plot(x, np.maximum(curves[name + "-" + backend][keep], -140),
                              color=palette[name], linestyle="-" if backend == "float" else "--",
                              linewidth=1.5 if backend == "float" else 1.05, alpha=0.95,
                              label=name + " / " + ("float coefficients" if backend == "float" else "Q15 coefficients"))
            edge = 0.5 if near else 125000 / factor / 2 / 1000
            axis.axvline(edge, color="#6b7280", linestyle=":", linewidth=1)
            if near:
                axis.axvspan(0, 0.2, color="#dbeafe", alpha=0.5)
                axis.set_xlim(0, 1.5)
                axis.set_xlabel("Input offset / final output sample rate")
            else:
                axis.set_xlim(0, 62.5)
                axis.set_xlabel("Input offset before decimation (kHz)")
            axis.set_ylim(-140, 3)
            axis.set_title(f"D={factor}; output rate {125000/factor:g} complex samples/s")
            axis.set_ylabel("Coefficient magnitude response (dB)")
            axis.grid(alpha=0.22)
            axis.legend(fontsize=8, loc="lower left")
        title = "Channel transition and nearest alias regions" if near else "Full input band: multistage images included"
        fig.suptitle(title, fontsize=15, y=0.985)
        fig.text(0.5, 0.948, "Production C coefficients; independent double response. Dashed curves omit runtime Q15 rounding.",
                 ha="center", fontsize=10)
        fig.text(0.5, 0.015, f"Source {receipt['source_commit'][:12]}{' (local changes)' if receipt['source_dirty'] else ''} | nominal Fs=125000 | no RF calibration or S3 timing",
                 ha="center", fontsize=9)
        fig.tight_layout(rect=(0, 0.035, 1, 0.93))
        for extension in ("svg", "png"):
            path = output / f"{filename}.{extension}"
            metadata = {"Date": None, "Creator": "SDR8266 production-coefficient laboratory"} if extension == "svg" else {"Software": "SDR8266 production-coefficient laboratory"}
            fig.savefig(path, dpi=150, metadata=metadata)
            result.append(path.name)
        plt.close(fig)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/sri-filter-report")
    parser.add_argument("--grid-fft-size", type=int, default=131072)
    parser.add_argument("--require-clean", action="store_true")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    data, receipt = export_coefficients(output, args.require_clean)
    rows, gates, frequency, curves = analyze(data, args.grid_fft_size)
    import numpy as np
    receipt["numpy_version"] = np.__version__
    if not args.no_plots:
        import matplotlib
        receipt["matplotlib_version"] = matplotlib.__version__
    receipt.update({"schema": "sri-filter-report/1", "status": "PASS", "grid_fft_size": args.grid_fft_size,
                    "positive_frequency_grid_points": len(frequency), "independent_gates": gates, "profiles": rows,
                    "response_scope": "Linear coefficient response; excludes NCO, staged rounding/saturation, acquisition, and RF behavior",
                    "stopband_scope": "Maximum on the stated finite dense grid from final-output Nyquist through original-input Nyquist; not a continuous supremum proof"})
    files = ["coefficients.json", "compile.log", "source_identity.h"]
    with (output / "response-sampled.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream);writer.writerow(["input_cycles_per_sample", "input_offset_hz", *curves])
        step = max(1, (len(frequency) - 1) // 1024)
        for k in range(0, len(frequency), step):
            writer.writerow([f"{frequency[k]:.12g}", f"{frequency[k]*125000:.12g}", *[f"{v[k]:.9g}" for v in curves.values()]])
    files.append("response-sampled.csv")
    with (output / "candidate-metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    files.append("candidate-metrics.csv")
    if not args.no_plots:
        files += figures(output, receipt, rows, frequency, curves)
    headings = ("Candidate", "Backend", "D", "Taps", "Delay (ms)", "Workspace (B)", "Pass ripple (dB)", "Sampled worst stop (dB)")
    table = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in (
        row["name"], row["backend"], row["total_decimation"], row["stage_taps"],
        f"{row['group_delay_ms']:.3f}", row["workspace_bytes"], f"{row['passband_ripple_db']:.5f}",
        f"{row['worst_sampled_stopband_db']:.3f}")) + "</tr>" for row in rows)
    images = "" if args.no_plots else '<img src="filter-near-channel.svg" alt="Near-channel response comparison"><img src="filter-full-input-band.svg" alt="Full input band and folded multistage images">'
    page = '<!doctype html><meta charset="utf-8"><title>Resident filter selection</title><style>body{font:15px/1.5 system-ui;margin:2rem;max-width:1300px;color:#172033}table{border-collapse:collapse}td,th{padding:.4rem .7rem;border-bottom:1px solid #ccd2dc;text-align:left}img{max-width:100%}code{word-break:break-all}</style>'
    page += '<h1>Resident filter selection from production coefficients</h1><p><strong>Native numerical evidence. No target execution or RF qualification.</strong></p>'
    page += '<p>Source <code>' + receipt["source_commit"] + '</code>; dirty=' + str(receipt["source_dirty"]).lower() + '. Grid=' + str(args.grid_fft_size) + ' points over the full periodic frequency domain.</p>'
    page += '<p>Each stage is evaluated at its correctly folded input frequency. Independent direct-polynomial and composite-impulse checks agree. Pass metrics use |f|≤0.2/D; stop metrics sample 0.5/D≤|f|≤0.5, with f in cycles per original input sample. Q15 curves describe coefficient quantization only; streamed rounding and saturation remain separate experiments.</p>'
    page += '<table><thead><tr>' + ''.join('<th>'+h+'</th>' for h in headings) + '</tr></thead><tbody>' + table + '</tbody></table>' + images
    page += '<p>Workspace excludes state, queues, task stacks and library allocations. MAC counts exclude NCO and housekeeping and are not target-cycle forecasts. Dense response is summarized in report.json; response-sampled.csv is a smaller presentation sample.</p>'
    (output / "report.html").write_text(page, encoding="utf-8");files.append("report.html")
    receipt["files"] = {name: {"bytes": (output/name).stat().st_size, "sha256": digest(output/name)} for name in files}
    (output / "report.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "source_commit": receipt["source_commit"], "source_dirty": receipt["source_dirty"],
                      "profiles": len(rows), "independent_gates": gates, "output": str(output), "target_execution": False}))


if __name__ == "__main__":
    main()
