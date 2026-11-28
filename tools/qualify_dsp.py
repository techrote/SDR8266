#!/usr/bin/env python3
"""Generate deterministic DSP fixtures, WAV examples and quality measurements."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import dsp, fixtures
from sdr8266.formats import write_cf32, write_wav


def _portable_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return f"fixtures/{path.name}"


def _aligned_metrics(reference: np.ndarray, recovered: np.ndarray,
                     sample_rate_hz: float) -> dict[str, float | int]:
    best: tuple[float, int, np.ndarray, np.ndarray] | None = None
    for lag in range(-3, 4):
        if lag < 0:
            ref, out = reference[-lag:], recovered[:reference.size + lag]
        elif lag > 0:
            ref, out = reference[:-lag], recovered[lag:]
        else:
            ref, out = reference, recovered
        count = min(ref.size, out.size)
        ref, out = ref[:count], out[:count]
        if count > 1024:
            ref, out = ref[512:-512], out[512:-512]
        correlation = abs(float(np.dot(ref, out))) / max(float(np.linalg.norm(ref) * np.linalg.norm(out)), 1e-15)
        if best is None or correlation > best[0]:
            best = (correlation, lag, ref, out)
    assert best is not None
    _correlation, lag, ref, out = best
    gain = float(np.dot(ref, out) / max(np.dot(ref, ref), 1e-15))
    error = out - gain * ref
    signal_power = float(np.mean((gain * ref) ** 2))
    error_power = float(np.mean(error ** 2))
    snr_db = 10.0 * np.log10(max(signal_power, 1e-30) / max(error_power, 1e-30))
    return {
        "alignment_lag_samples": lag,
        "best_fit_gain": gain,
        "correlation": float(best[0]),
        "rmse_after_gain_fit": float(np.sqrt(error_power)),
        "snr_db_after_gain_fit": float(snr_db),
        "evaluated_audio_samples": int(ref.size),
        "evaluated_duration_s": float(ref.size / sample_rate_hz),
    }


def _cw_gate(sample_count: int) -> np.ndarray:
    gate = np.zeros(sample_count, dtype=np.float64)
    symbols = (1, 0, 1, 1, 0, 1)
    unit = max(1, sample_count // (len(symbols) * 2))
    for index, on in enumerate(symbols):
        if on:
            start = index * 2 * unit
            gate[start:min(sample_count, start + unit)] = 1.0
    return gate


def _opposite_sideband_dbc(iq: np.ndarray, sample_rate_hz: float,
                          desired_sideband: str) -> float:
    spectrum = np.fft.fftshift(np.fft.fft(iq))
    frequency = np.fft.fftshift(np.fft.fftfreq(iq.size, 1.0 / sample_rate_hz))
    band = np.abs(frequency) >= 100.0
    desired = band & (frequency > 0 if desired_sideband == "USB" else frequency < 0)
    opposite = band & (frequency < 0 if desired_sideband == "USB" else frequency > 0)
    desired_power = float(np.sum(np.abs(spectrum[desired]) ** 2))
    opposite_power = float(np.sum(np.abs(spectrum[opposite]) ** 2))
    return float(10.0 * np.log10(max(opposite_power, 1e-300) / max(desired_power, 1e-300)))


def run(output_dir: Path, receipt_path: Path, sample_rate_hz: float,
        duration_s: float, tone_hz: float) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    audio = fixtures.procedural_audio(sample_rate_hz, duration_s, tone_hz)
    modes = ("am", "nfm", "usb", "lsb", "cw")
    results: dict[str, object] = {}
    artifacts: dict[str, object] = {}

    for mode in modes:
        started = time.perf_counter()
        iq, metadata = fixtures.make_fixture(mode, sample_rate_hz, duration_s, tone_hz, seed=8266)
        source_class = "synthetic-original"
        cf32_path, sidecar_path = write_cf32(output_dir / f"{mode}.cf32", iq, sample_rate_hz,
                                             {**metadata, "claim_class": "DERIVED/SIMULATED",
                                              "sample_representation": "interleaved little-endian float32 I,Q"})
        deviation = float(metadata.get("deviation_hz", min(1500.0, sample_rate_hz * 0.1)))
        beat = float(metadata.get("tone_hz", min(700.0, sample_rate_hz * 0.2)))
        recovered, delay = dsp.demodulate(iq, sample_rate_hz, mode.upper(),
                                           cutoff_hz=min(3000.0, sample_rate_hz * 0.2),
                                           deviation_hz=deviation, beat_hz=beat, taps=129)
        if mode == "cw":
            cw_reference = _cw_gate(audio.size)
            reference = cw_reference[:recovered.size] - float(np.mean(cw_reference))
        else:
            # demodulate() trims the causal FIR transient and presents the
            # compensated signal from the first source sample onward.
            reference = audio[:recovered.size]
        metrics = _aligned_metrics(reference, recovered, sample_rate_hz)
        metrics.update({
            "processing_elapsed_ms": (time.perf_counter() - started) * 1000.0,
            "filter_delay_samples_trimmed": delay,
        })
        if mode in {"usb", "lsb"}:
            metrics["opposite_sideband_to_desired_dBc"] = _opposite_sideband_dbc(
                iq, sample_rate_hz, "USB" if mode == "usb" else "LSB")
        wav_path = None
        if mode == "nfm":
            wav_path = write_wav(output_dir / "nfm-reconstructed.wav", recovered,
                                 sample_rate_hz, peak=0.5)
            reference_path = write_wav(output_dir / "nfm-reference.wav", audio,
                                       sample_rate_hz, peak=0.5)
            artifacts["nfm_reference_wav"] = {
                "path": _portable_path(reference_path),
                "sha256": hashlib.sha256(reference_path.read_bytes()).hexdigest(),
                "format": "mono PCM16 WAV",
                "peak_ceiling_dBFS": -6.0206,
            }
            artifacts["nfm_reconstructed_wav"] = {
                "path": _portable_path(wav_path),
                "sha256": hashlib.sha256(wav_path.read_bytes()).hexdigest(),
                "format": "mono PCM16 WAV",
                "peak_ceiling_dBFS": -6.0206,
            }
        results[mode.upper()] = {
            "claim_class": "NATIVE-EXECUTED",
            "quality": metrics,
            "fixture_parameters": metadata,
        }
        artifacts[f"{mode}_cf32"] = {
            "path": _portable_path(cf32_path),
            "metadata_path": _portable_path(sidecar_path),
            "sha256": hashlib.sha256(cf32_path.read_bytes()).hexdigest(),
            "bytes": cf32_path.stat().st_size,
            "sample_count": int(iq.size),
            "sample_rate_hz": sample_rate_hz,
            "source_class": source_class,
        }

    # Validate the two generated WAV files through an independent PCM decoder.
    wav_roundtrip = {}
    for name in ("nfm-reference.wav", "nfm-reconstructed.wav"):
        import wave
        path = output_dir / name
        with wave.open(str(path), "rb") as wav:
            wav_roundtrip[name] = {
                "channels": wav.getnchannels(),
                "sample_width_bytes": wav.getsampwidth(),
                "sample_rate_hz": wav.getframerate(),
                "frames": wav.getnframes(),
                "duration_s": wav.getnframes() / wav.getframerate(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }

    quality_gates = {
        mode: {
            "correlation_ge_0_98": float(result["quality"]["correlation"]) >= 0.98,
            "snr_ge_20_dB": float(result["quality"]["snr_db_after_gain_fit"]) >= 20.0,
        }
        for mode, result in results.items()
    }
    all_pass = all(item["correlation_ge_0_98"] and item["snr_ge_20_dB"]
                   for item in quality_gates.values())
    report: dict[str, object] = {
        "mission": "SDR8266-DSP-001",
        "result": "PASS" if all_pass else "FAIL",
        "quality_gates": quality_gates,
        "claim_class": "NATIVE-EXECUTED",
        "fixture_source": "procedurally generated original audio, no radio or recording",
        "sample_rate_hz": sample_rate_hz,
        "requested_duration_s": duration_s,
        "tone_hz": tone_hz,
        "audio_source": {"kind": "two-tone procedural", "component_hz": [tone_hz, tone_hz * 1.5]},
        "modes": results,
        "artifacts": artifacts,
        "wav_independent_parse": wav_roundtrip,
        "measurement_method": "FIR-delay compensated output; best ±3-sample alignment and least-squares gain fit; first/last 512 samples discarded; SNR/RMSE relative to generated reference; not an RF measurement.",
    }
    receipt_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "research" / "fixtures")
    parser.add_argument("--receipt", type=Path, default=ROOT / "evidence" / "dsp" / "offline-qualification.json")
    parser.add_argument("--sample-rate", type=float, default=24000.0)
    parser.add_argument("--duration", type=float, default=1.0)
    parser.add_argument("--tone", type=float, default=1000.0)
    args = parser.parse_args()
    report = run(args.output_dir, args.receipt, args.sample_rate, args.duration, args.tone)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
