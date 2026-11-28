"""Original deterministic synthetic audio/IQ fixtures; no RF or recordings."""

from __future__ import annotations

import numpy as np

from . import dsp


def procedural_audio(sample_rate_hz: float, duration_s: float,
                     tone_hz: float = 1000.0) -> np.ndarray:
    if sample_rate_hz <= 0 or duration_s <= 0 or tone_hz >= sample_rate_hz / 2:
        raise ValueError("invalid rate, duration or tone")
    n = max(1, int(round(sample_rate_hz * duration_s)))
    t = np.arange(n, dtype=np.float64) / sample_rate_hz
    # Original two-tone envelope supports gain, noise and filter checks.
    audio = 0.7 * np.sin(2 * np.pi * tone_hz * t)
    if tone_hz * 1.5 < sample_rate_hz / 2:
        audio += 0.18 * np.sin(2 * np.pi * tone_hz * 1.5 * t + 0.2)
    return audio


def make_fixture(kind: str, sample_rate_hz: float = 24000.0,
                 duration_s: float = 1.0, tone_hz: float = 1000.0,
                 seed: int = 8266) -> tuple[np.ndarray, dict[str, object]]:
    audio = procedural_audio(sample_rate_hz, duration_s, tone_hz)
    if kind == "am":
        iq = dsp.am_modulate(audio, modulation_index=0.7)
        params: dict[str, object] = {"modulation": "AM", "modulation_index": 0.7}
    elif kind == "nfm":
        deviation_hz = min(1500.0, sample_rate_hz * 0.1)
        iq = dsp.nfm_modulate(audio, sample_rate_hz, deviation_hz)
        params = {"modulation": "NFM", "deviation_hz": deviation_hz}
    elif kind in {"usb", "lsb"}:
        iq = dsp.ssb_modulate(audio, sideband=kind)
        params = {"modulation": "SSB", "sideband": kind.upper()}
    elif kind == "cw":
        # Distinct keyed bursts are deterministic and easy to see in replay.
        n = audio.size
        gate = np.zeros(n, dtype=np.float64)
        symbols = (1, 0, 1, 1, 0, 1)
        unit = max(1, n // (len(symbols) * 2))
        for index, on in enumerate(symbols):
            if on:
                start = index * 2 * unit
                gate[start:min(n, start + unit)] = 1.0
        iq = dsp.cw_modulate(gate, sample_rate_hz, tone_hz=min(700.0, sample_rate_hz * 0.2))
        params = {"modulation": "CW", "keying": "original deterministic 101101 envelope"}
    else:
        raise ValueError("kind must be am, nfm, usb, lsb or cw")
    metadata: dict[str, object] = {
        "fixture": "procedural-original",
        "fixture_seed": int(seed),
        "audio_tone_hz": float(tone_hz),
        "input_audio_peak": float(np.max(np.abs(audio))),
        "sample_rate_hz": float(sample_rate_hz),
        "duration_s": float(iq.size / sample_rate_hz),
        **params,
    }
    return iq, metadata
