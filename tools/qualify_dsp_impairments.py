#!/usr/bin/env python3
"""Qualify offline demodulation with independent analytic signal oracles."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import dsp
from sdr8266.formats import write_cf32, write_wav

MODES = ("AM", "NFM", "USB", "LSB", "CW")
SCENARIOS = (
    "ideal",
    "awgn_30db",
    "cfo_37hz_corrected",
    "dc_offset_corrected_mild_iq_imbalance",
    "quantized_8bit",
    "component_clip_0_65",
    "phase_jump_3rad",
    "zero_filled_gap_64",
)


def _portable_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _reference_audio(sample_rate_hz: float, duration_s: float) -> tuple[np.ndarray, np.ndarray]:
    count = int(round(sample_rate_hz * duration_s))
    t = np.arange(count, dtype=np.float64) / sample_rate_hz
    audio = 0.55 * np.sin(2.0 * np.pi * 600.0 * t)
    audio += 0.25 * np.cos(2.0 * np.pi * 1400.0 * t + 0.3)
    return t, audio


def _independent_iq(mode: str, sample_rate_hz: float,
                    duration_s: float) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Build closed-form sources without calling the project's fixture/modulator code."""
    t, audio = _reference_audio(sample_rate_hz, duration_s)
    params: dict[str, Any] = {
        "oracle": "independent closed-form construction; no fixtures.make_fixture or *_modulate call",
        "tone_frequencies_hz": [600.0, 1400.0],
        "audio_peak": float(np.max(np.abs(audio))),
    }
    if mode == "AM":
        iq = (1.0 + 0.7 * audio).astype(np.complex128)
        params.update({"carrier_amplitude": 1.0, "modulation_index": 0.7})
        reference = audio
    elif mode == "NFM":
        deviation = 1200.0
        phase = 2.0 * np.pi * deviation / sample_rate_hz * np.cumsum(audio)
        iq = np.exp(1j * phase)
        params.update({"peak_deviation_hz": deviation,
                       "instantaneous_frequency_equation": "deviation_hz * audio(t)"})
        reference = audio
    elif mode in {"USB", "LSB"}:
        upper = (0.55 * np.exp(1j * (2.0 * np.pi * 600.0 * t - np.pi / 2.0))
                 + 0.25 * np.exp(1j * (2.0 * np.pi * 1400.0 * t + 0.3)))
        iq = upper if mode == "USB" else np.conjugate(upper)
        params.update({"sideband": mode, "complex_tones_hz": [600.0, 1400.0]})
        reference = audio
    elif mode == "CW":
        gate = np.zeros(t.size, dtype=np.float64)
        unit = int(round(sample_rate_hz * 0.1))
        keyed = (1, 1, 0, 1, 0, 0, 1, 0, 1, 1)
        for index, on in enumerate(keyed):
            if on:
                gate[index * unit:min(t.size, (index + 1) * unit)] = 1.0
        beat_hz = 700.0
        iq = gate * np.exp(1j * 2.0 * np.pi * beat_hz * t)
        params.update({"keyed_symbols": list(keyed), "keying_unit_s": 0.1,
                       "beat_hz": beat_hz})
        reference = gate - float(np.mean(gate))
    else:
        raise ValueError(f"unsupported DSP mode: {mode}")
    return np.asarray(iq, dtype=np.complex128), np.asarray(reference, dtype=np.float64), params


def _seeded_awgn(iq: np.ndarray, snr_db: float, seed: int) -> np.ndarray:
    power = float(np.mean(np.abs(iq) ** 2))
    if not math.isfinite(power) or power <= 0:
        raise ValueError("AWGN oracle requires positive finite signal power")
    noise_power = power / (10.0 ** (snr_db / 10.0))
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(iq.size) + 1j * rng.standard_normal(iq.size)
    return iq + noise * math.sqrt(noise_power / 2.0)


def _apply_scenario(iq: np.ndarray, mode: str, sample_rate_hz: float, name: str,
                    seed: int) -> tuple[np.ndarray, dict[str, Any], float, list[tuple[int, int]]]:
    x = iq.copy()
    params: dict[str, Any] = {"scenario": name, "gap_count": 0, "dropped_samples": 0}
    offset_hz = 0.0
    excluded: list[tuple[int, int]] = []
    if name == "ideal":
        pass
    elif name == "awgn_30db":
        x = _seeded_awgn(x, 30.0, seed)
        params.update({"snr_db": 30.0, "seed": seed})
    elif name == "cfo_37hz_corrected":
        offset_hz = 37.0
        indices = np.arange(x.size, dtype=np.float64)
        x *= np.exp(1j * 2.0 * np.pi * offset_hz * indices / sample_rate_hz)
        params["injected_cfo_hz"] = offset_hz
        params["host_tune_correction_hz"] = offset_hz
    elif name == "dc_offset_corrected_mild_iq_imbalance":
        gain_error = 0.025
        phase_error_rad = math.radians(2.0)
        i = (1.0 + gain_error) * x.real
        q = (1.0 - gain_error) * (x.imag * math.cos(phase_error_rad)
                                  + x.real * math.sin(phase_error_rad))
        x = i + 1j * q + (0.08 + 0.05j)
        pre_correction_mean = complex(np.mean(x))
        x = dsp.dc_correct(x)
        params.update({"injected_dc_offset": [0.08, 0.05],
                       "dc_mean_before_correction": [pre_correction_mean.real,
                                                      pre_correction_mean.imag],
                       "iq_gain_error": gain_error,
                       "iq_phase_error_degrees": 2.0,
                       "correction": "subtract complex block mean",
                       "dc_offset_corrected": True,
                       "iq_imbalance_corrected": False})
        if mode in {"AM", "NFM"}:
            params["measurement_only_reason"] = (
                "The zero-IF AM carrier and the NFM coherent carrier component overlap DC. "
                "Subtracting the whole-record complex mean also removes valid signal energy, "
                "so this generic estimator is not a valid recovery gate for these modes."
            )
    elif name == "quantized_8bit":
        full_scale = max(1.0, float(np.max(np.abs(x))) * 1.05)
        peak_code = (1 << 7) - 1
        step = full_scale / peak_code
        i = np.clip(np.rint(x.real / step), -peak_code, peak_code) * step
        q = np.clip(np.rint(x.imag / step), -peak_code, peak_code) * step
        x = i + 1j * q
        params.update({"component_bits": 8, "full_scale": full_scale,
                       "quantizer": "independent symmetric round-to-nearest and saturation"})
    elif name == "component_clip_0_65":
        limit = 0.65
        unclipped = np.count_nonzero((np.abs(x.real) > limit) | (np.abs(x.imag) > limit))
        x = np.clip(x.real, -limit, limit) + 1j * np.clip(x.imag, -limit, limit)
        params.update({"component_limit": limit,
                       "clipped_complex_sample_count": int(unclipped)})
    elif name == "phase_jump_3rad":
        split = x.size // 2
        x[split:] *= np.exp(1j * 3.0)
        params.update({"phase_jump_rad": 3.0, "split_sample": split})
    elif name == "zero_filled_gap_64":
        split = x.size // 2
        gap_samples = 64
        x[split:split + gap_samples] = 0.0
        params.update({"gap_count": 1, "dropped_samples": gap_samples,
                       "gap_start_sample": split,
                       "gap_policy": "zero-filled interval retained in timing; no interpolation"})
        excluded.append((split, split + gap_samples))
    else:
        raise ValueError(f"unknown impairment scenario: {name}")
    return x, params, offset_hz, excluded


def _aligned_metrics(reference: np.ndarray, recovered: np.ndarray,
                     sample_rate_hz: float, delay_samples: int,
                     excluded_input_ranges: list[tuple[int, int]]) -> dict[str, Any]:
    best: tuple[float, int, np.ndarray, np.ndarray] | None = None
    maximum_lag = 3
    for lag in range(-maximum_lag, maximum_lag + 1):
        if lag < 0:
            ref, out = reference[-lag:], recovered[:reference.size + lag]
            out_start = 0
        elif lag > 0:
            ref, out = reference[:-lag], recovered[lag:]
            out_start = lag
        else:
            ref, out = reference, recovered
            out_start = 0
        count = min(ref.size, out.size)
        ref, out = ref[:count], out[:count]
        ref_start = max(512, delay_samples + 8)
        ref_stop = max(ref_start + 1, count - 512)
        if ref_stop <= ref_start:
            continue
        local_ref = ref[ref_start:ref_stop].copy()
        local_out = out[ref_start:ref_stop].copy()
        local_indices = np.arange(ref_start, ref_stop) + out_start
        valid = np.ones(local_ref.size, dtype=bool)
        for gap_start, gap_stop in excluded_input_ranges:
            # Skip the zero-filled interval and the adjacent causal-filter transient.
            center_start = max(0, gap_start - delay_samples - 2 * delay_samples)
            center_stop = gap_stop - delay_samples + 2 * delay_samples
            valid &= ~((local_indices >= center_start) & (local_indices < center_stop))
        local_ref, local_out = local_ref[valid], local_out[valid]
        if local_ref.size < 1024:
            raise ValueError("too few audio samples remain after edge and gap exclusions")
        denominator = float(np.linalg.norm(local_ref) * np.linalg.norm(local_out))
        correlation = (float(np.dot(local_ref, local_out) / denominator)
                       if denominator > 0 else 0.0)
        if best is None or correlation > best[0]:
            best = (correlation, lag, local_ref, local_out)
    if best is None:
        raise ValueError("audio alignment produced no valid samples")
    correlation, lag, ref, out = best
    gain = float(np.dot(ref, out) / max(float(np.dot(ref, ref)), 1e-15))
    error = out - gain * ref
    signal_power = float(np.mean((gain * ref) ** 2))
    error_power = float(np.mean(error ** 2))
    snr_db = 10.0 * math.log10(max(signal_power, 1e-30) / max(error_power, 1e-30))
    return {
        "alignment_lag_samples": lag,
        "correlation": correlation,
        "best_fit_gain": gain,
        "rmse_after_gain_fit": float(np.sqrt(error_power)),
        "snr_db_after_gain_fit": snr_db,
        "evaluated_audio_samples": int(ref.size),
        "evaluated_duration_s": float(ref.size / sample_rate_hz),
        "excluded_gap_regions": len(excluded_input_ranges),
    }


def _sideband_rejection_db(iq: np.ndarray, sample_rate_hz: float, sideband: str) -> float:
    bins = np.fft.fft(iq)
    frequencies = np.fft.fftfreq(iq.size, 1.0 / sample_rate_hz)
    desired = (frequencies > 0) if sideband == "USB" else (frequencies < 0)
    opposite = (frequencies < 0) if sideband == "USB" else (frequencies > 0)
    desired_power = float(np.sum(np.abs(bins[desired]) ** 2))
    opposite_power = float(np.sum(np.abs(bins[opposite]) ** 2))
    return float(10.0 * np.log10(max(opposite_power, 1e-300)
                                  / max(desired_power, 1e-300)))


def run(output_dir: Path, receipt_path: Path, sample_rate_hz: float = 24000.0,
        duration_s: float = 1.0, seed: int = 8266) -> dict[str, Any]:
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample rate must be positive and finite")
    if not math.isfinite(duration_s) or duration_s < 0.25:
        raise ValueError("duration must be finite and at least 0.25 seconds")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)

    mode_reports: dict[str, Any] = {}
    quality_gates: dict[str, dict[str, bool]] = {}
    artifacts: dict[str, Any] = {}
    for mode_index, mode in enumerate(MODES):
        source_iq, reference_audio, source_params = _independent_iq(
            mode, sample_rate_hz, duration_s
        )
        ideal_cf32, ideal_sidecar = write_cf32(
            output_dir / f"{mode.lower()}-independent-ideal.cf32",
            source_iq,
            sample_rate_hz,
            {"claim_class": "DERIVED/SIMULATED",
             "fixture": "analytic-oracle-not-project-modulator",
             "mode": mode,
             "source_parameters": source_params,
             "rf_or_hardware_used": False},
        )
        source_wav = write_wav(output_dir / f"{mode.lower()}-oracle.wav",
                               reference_audio, sample_rate_hz, peak=0.5)
        mode_results: list[dict[str, Any]] = []
        for scenario_index, scenario in enumerate(SCENARIOS):
            received, impairment, offset_hz, excluded = _apply_scenario(
                source_iq, mode, sample_rate_hz, scenario,
                seed + mode_index * 101 + scenario_index
            )
            cutoff = 1200.0 if mode == "CW" else 2200.0
            deviation = 1200.0
            beat = 700.0
            started_sample = len(received)
            recovered, delay = dsp.demodulate(
                received, sample_rate_hz, mode,
                offset_hz=offset_hz,
                cutoff_hz=cutoff,
                deviation_hz=deviation,
                beat_hz=beat,
                taps=129,
            )
            metrics = _aligned_metrics(reference_audio, recovered, sample_rate_hz,
                                       delay, excluded)
            dc_mean_gate_applies = (
                scenario == "dc_offset_corrected_mild_iq_imbalance"
                and mode not in {"AM", "NFM"}
            )
            must_recover = (
                scenario in {"ideal", "awgn_30db", "cfo_37hz_corrected",
                             "quantized_8bit"}
                or dc_mean_gate_applies
            )
            gate = ({"correlation_ge_0_98": metrics["correlation"] >= 0.98,
                     "snr_ge_20_db": metrics["snr_db_after_gain_fit"] >= 20.0}
                    if must_recover else None)
            gate_pass = bool(gate is not None and all(gate.values()))
            quality_gates[f"{mode}/{scenario}"] = (
                gate if gate is not None else {"measurement_only": True}
            )
            scenario_report = {
                "scenario": scenario,
                "oracle_class": "INDEPENDENT_ANALYTIC",
                "expected_disposition": "RECOVER" if must_recover else "MEASURE_ONLY",
                "gate": gate,
                "gate_pass": gate_pass if must_recover else None,
                "input_sample_count": started_sample,
                "filter_delay_samples_trimmed": delay,
                "demodulator": {"mode": mode, "cutoff_hz": cutoff,
                                "deviation_hz": deviation, "beat_hz": beat,
                                "host_tune_offset_hz": offset_hz, "fir_taps": 129},
                "impairment": impairment,
                "metrics": metrics,
            }
            if "measurement_only_reason" in impairment:
                scenario_report["disposition_reason"] = impairment["measurement_only_reason"]
            mode_results.append(scenario_report)
            if scenario == "ideal":
                ideal_wav = write_wav(
                    output_dir / f"{mode.lower()}-ideal-recovered.wav",
                    recovered,
                    sample_rate_hz,
                    peak=0.5,
                )
                for key, path in (("iq", ideal_cf32), ("iq_metadata", ideal_sidecar),
                                  ("oracle_wav", source_wav),
                                  ("recovered_wav", ideal_wav)):
                    artifacts[f"{mode.lower()}_{key}"] = {
                        "path": _portable_path(path),
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "bytes": path.stat().st_size,
                    }
                scenario_report["artifacts"] = {
                    "iq": artifacts[f"{mode.lower()}_iq"]["path"],
                    "oracle_wav": artifacts[f"{mode.lower()}_oracle_wav"]["path"],
                    "recovered_wav": artifacts[f"{mode.lower()}_recovered_wav"]["path"],
                }

        mode_report: dict[str, Any] = {
            "oracle": source_params,
            "scenarios": mode_results,
        }
        if mode in {"USB", "LSB"}:
            mode_report["ideal_opposite_sideband_to_desired_dBc"] = _sideband_rejection_db(
                source_iq, sample_rate_hz, mode
            )
        mode_reports[mode] = mode_report

    recovery_gates = [gate for gate in quality_gates.values() if "measurement_only" not in gate]
    all_pass = all(all(gate.values()) for gate in recovery_gates)
    report: dict[str, Any] = {
        "schema": "sdr8266-dsp-impairment-qualification-v1",
        "mission": "SDR8266-DSP-001",
        "result": "PASS" if all_pass else "FAIL",
        "claim_class": "NATIVE-EXECUTED / DERIVED-SIMULATED",
        "configuration": {"sample_rate_hz": sample_rate_hz,
                          "duration_s": duration_s, "seed": seed,
                          "modes": list(MODES), "scenario_count_per_mode": len(SCENARIOS)},
        "quality_gates": quality_gates,
        "modes": mode_reports,
        "artifacts": artifacts,
        "scope": (
            "AM, NFM, USB, LSB and keyed CW are generated from direct equations or exact complex tones, "
            "not the project fixture/modulator functions. Each mode is measured with ideal input, "
            "seeded 30 dB AWGN, a known corrected 37 Hz offset, a mild DC offset plus residual I/Q imbalance, "
            "independent 8-bit quantization, component clipping, a 3 rad phase jump and a zero-filled "
            "64-sample gap. Recovery gates apply to ideal/noise/CFO-corrected/quantized inputs and to "
            "mean-DC-corrected USB/LSB/CW. Zero-IF AM/NFM mean correction is measurement-only because "
            "the correction removes coherent carrier energy along with injected DC offset. Clipping, "
            "phase-jump and gap effects are also measurement-only. Results are synthetic and "
            "do not qualify physical RF, blind carrier estimation or embedded ESP8266 demodulation."
        ),
        "rf_or_hardware_used": False,
    }
    report["receipt_file"] = _portable_path(receipt_path)
    receipt_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "research" / "fixtures" / "dsp-independent")
    parser.add_argument("--receipt", type=Path,
                        default=ROOT / "evidence" / "dsp" / "impairment-qualification.json")
    parser.add_argument("--sample-rate", type=float, default=24000.0)
    parser.add_argument("--duration", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=8266)
    args = parser.parse_args()
    report = run(args.output_dir, args.receipt, args.sample_rate, args.duration, args.seed)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
