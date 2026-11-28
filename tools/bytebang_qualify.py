#!/usr/bin/env python3
"""Finite native/model qualification, firmware cross-decoding and usable previews."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import numpy as np
from PIL import Image, ImageDraw
from bytebang.artifacts import save_capture, save_image, source_identity, write_json
from bytebang.benchmark import run_benchmark
from bytebang.decoder import decode_tv
from bytebang.metrics import image_metrics
from bytebang.scenes import SCENES
from bytebang.television import TvConfig, generate_tv

SIZES = ((64, 48), (96, 72), (128, 96), (160, 120), (256, 192), (320, 240))


def compile_cpp(output):
    compiler = os.environ.get("CXX") or shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        raise RuntimeError("C++ compiler required for independent firmware qualification")
    subprocess.run([compiler, "-std=c++11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "specimens/bytebang-tv-001/common"),
                    str(ROOT / "specimens/bytebang-tv-001/common/native_render.cpp"), "-o", str(output)], check=True)
    return subprocess.check_output([compiler, "--version"], text=True).splitlines()[0]


def cpp_frame(binary, directory, profile, scene, encoder, *, rate=20_000_000, width=64, height=48, frame=0):
    path = directory / f"{profile}-{scene}-{encoder}-{rate}-{width}-{height}-{frame}.bits"
    proc = subprocess.run([str(binary), str(path), profile, scene, encoder, str(rate), str(width),
                           str(height), str(frame), "1"], check=True, capture_output=True, text=True, timeout=30)
    receipt = json.loads(proc.stdout)
    data = path.read_bytes()
    if len(data) != receipt["bytes"]:
        raise RuntimeError("native renderer byte count mismatch")
    decoded = decode_tv(data, rate, width=width, height=height, profile="auto")
    expected = {"PAL625": "pal625", "PAL312": "pal-progressive", "TAL": "tal"}[profile]
    if decoded.diagnostics["profile_detected"] != expected or decoded.diagnostics["line_microseconds"] != 64.0:
        raise RuntimeError("native waveform independently decoded incorrectly")
    receipt.update(sha256=hashlib.sha256(data).hexdigest(), decoder=decoded.diagnostics)
    return receipt, decoded.frame


def qualify(target):
    target.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    report = {"schema": "bytebang.qualification/1", "source": source_identity(),
              "evidence_class": "NATIVE_PASS", "host": platform.platform(),
              "python": platform.python_version(), "numpy": np.__version__,
              "physical": {x: "NOT_RUN" for x in ("device", "digital_output", "analogue", "rf", "receiver")},
              "host_models": [], "cpp_independent_decode": [], "cpp_animation": []}
    for profile in ("pal625", "pal-progressive", "tal"):
        for width, height in SIZES:
            config = TvConfig(profile=profile, width=width, height=height)
            wave = generate_tv(config, "plasma", frame_index=7)
            decoded = decode_tv(wave.packed, wave.sample_rate, wave.bit_count, width=width, height=height)
            report["host_models"].append({"profile": profile, "width": width, "height": height,
                "packed_bytes": int(wave.packed.nbytes), "sha256": hashlib.sha256(wave.packed.tobytes()).hexdigest(),
                "decoder": decoded.diagnostics, "image_metrics": image_metrics(wave.source, decoded.frame)})
    previews = target / "previews"
    previews.mkdir()
    with tempfile.TemporaryDirectory(prefix="bytebang-qualify-") as tmp:
        directory = Path(tmp)
        binary = directory / ("native-render.exe" if os.name == "nt" else "native-render")
        report["compiler"] = compile_cpp(binary)
        for profile in ("PAL625", "PAL312", "TAL"):
            for scene in ("PLASMA", "GATE", "KALEIDO", "TESTCARD"):
                for encoder in ("PWM", "PDM", "SIGMA_DELTA"):
                    receipt, _ = cpp_frame(binary, directory, profile, scene, encoder)
                    report["cpp_independent_decode"].append(receipt)
        for scene in ("PLASMA", "GATE", "KALEIDO"):
            frames, hashes = [], []
            for index in range(12):
                receipt, pixels = cpp_frame(binary, directory, "PAL625", scene, "SIGMA_DELTA",
                                           width=160, height=120, frame=index)
                hashes.append(receipt["sha256"])
                frames.append(Image.fromarray(pixels).resize((320, 240), Image.Resampling.NEAREST))
            if len(set(hashes)) != len(hashes):
                raise RuntimeError(f"animated firmware scene {scene} produced duplicate frames")
            frames[0].save(previews / f"firmware-{scene.lower()}-decoded.gif", save_all=True,
                           append_images=frames[1:], duration=40, loop=0, optimize=False)
            report["cpp_animation"].append({"scene": scene, "frames": len(frames), "distinct_hashes": len(set(hashes)),
                "sha256": hashes, "preview": f"previews/firmware-{scene.lower()}-decoded.gif",
                "scope": "Portable firmware algorithm on host, independent decode; no physical signal"})
    example = generate_tv(TvConfig(), "phosphor", frame_index=48)
    save_capture(target / "example-capture", example)
    decoded = decode_tv(example.packed, example.sample_rate, example.bit_count)
    save_image(target / "example-capture/decoded.png", decoded.frame)
    gallery = Image.new("RGB", (960, 792), (12, 16, 21))
    draw = ImageDraw.Draw(gallery)
    for i, scene in enumerate(SCENES):
        wave = generate_tv(TvConfig(profile="pal-progressive"), scene, frame_index=48)
        decoded = decode_tv(wave.packed, wave.sample_rate, wave.bit_count)
        tile = Image.fromarray(decoded.frame).convert("RGB").resize((320, 240), Image.Resampling.NEAREST)
        x, y = (i % 3) * 320, (i // 3) * 264
        gallery.paste(tile, (x, y + 24))
        draw.text((x + 8, y + 6), f"{scene.upper()} / SOFTWARE RECONSTRUCTION", fill=(180, 220, 230))
    gallery.save(previews / "host-scenes-reconstructed.png")
    write_json(target / "encoder-benchmark.json", run_benchmark(samples=65536, repeat=3))
    subprocess.run([sys.executable, str(ROOT / "research/bytebang/dsp/qualify.py"),
                    str(target / "dsp-qualification.json")], check=True)
    subprocess.run([sys.executable, str(ROOT / "research/bytebang/radio/run_models.py"),
                    "--output", str(target / "radio-models.json")], check=True)
    report["elapsed_seconds_host"] = time.perf_counter() - started
    report["required_cases"] = len(report["host_models"]) + len(report["cpp_independent_decode"]) + sum(x["frames"] for x in report["cpp_animation"])
    report["result"] = "PASS"
    write_json(target / "qualification.json", report)
    manifest = [{"path": str(p.relative_to(target)).replace("\\", "/"), "bytes": p.stat().st_size,
                 "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in sorted(target.rglob("*")) if p.is_file()]
    write_json(target / "artifact-manifest.json", {"source": source_identity(), "files": manifest})
    print(json.dumps({"result": "PASS", "required_cases": report["required_cases"], "output": str(target),
                      "elapsed_seconds_host": report["elapsed_seconds_host"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    qualify(parser.parse_args().output)
