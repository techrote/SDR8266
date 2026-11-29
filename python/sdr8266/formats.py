"""Portable complex-file and WAV helpers used by the CLI and workbench."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any

import numpy as np


def write_cf32(path: str | Path, iq: np.ndarray, sample_rate_hz: float,
               metadata: dict[str, Any] | None = None) -> tuple[Path, Path]:
    """Write interleaved little-endian float32 I,Q and a JSON sidecar."""
    out = Path(path)
    if out.suffix.lower() not in {".cf32", ".cfile", ".iq"}:
        raise ValueError("complex float32 output must use .cf32, .cfile or .iq")
    samples = np.asarray(iq, dtype=np.complex128).reshape(-1)
    if samples.size == 0 or not np.all(np.isfinite(samples)) or sample_rate_hz <= 0:
        raise ValueError("finite samples and a positive sample rate are required")
    out.parent.mkdir(parents=True, exist_ok=True)
    interleaved = np.empty(samples.size * 2, dtype="<f4")
    interleaved[0::2] = samples.real
    interleaved[1::2] = samples.imag
    interleaved.tofile(out)
    sidecar = out.with_suffix(out.suffix + ".json")
    info: dict[str, Any] = {
        "format": "complex-f32-le-interleaved-iq",
        "sample_rate_hz": float(sample_rate_hz),
        "sample_count": int(samples.size),
        "duration_s": float(samples.size / sample_rate_hz),
        "iq_order": "I,Q",
        "scale": "dimensionless linear; not calibrated RF amplitude",
        "capture_mode": "replay",
        "gap_count": 0,
        "dropped_samples": 0,
    }
    if metadata:
        info.update(metadata)
    sidecar.write_text(json.dumps(info, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8", newline="\n")
    return out, sidecar


def read_cf32(path: str | Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Read interleaved little-endian float32 I,Q with a required sidecar."""
    src = Path(path)
    raw = np.fromfile(src, dtype="<f4")
    if raw.size == 0 or raw.size % 2:
        raise ValueError("complex file must contain a nonzero even number of float32 values")
    sidecar = src.with_suffix(src.suffix + ".json")
    if not sidecar.is_file():
        raise ValueError(f"metadata sidecar is required: {sidecar.name}")
    info = json.loads(sidecar.read_text(encoding="utf-8"))
    if info.get("format") != "complex-f32-le-interleaved-iq":
        raise ValueError("unsupported complex sample format in metadata")
    if info.get("iq_order") != "I,Q":
        raise ValueError("this reader requires I,Q sample order")
    sample_rate_hz = float(info["sample_rate_hz"])
    if sample_rate_hz <= 0 or not np.all(np.isfinite(raw)):
        raise ValueError("sample rate and samples must be finite and positive")
    iq = raw[0::2].astype(np.float64) + 1j * raw[1::2].astype(np.float64)
    if info.get("sample_count") not in (None, int(iq.size)):
        raise ValueError("metadata sample count does not match the file")
    info["sample_count"] = int(iq.size)
    return iq, info


def write_wav(path: str | Path, audio: np.ndarray, sample_rate_hz: float,
              peak: float = 0.5) -> Path:
    """Write conservative mono PCM16 audio; peak defaults to -6.02 dBFS."""
    out = Path(path)
    x = np.asarray(audio, dtype=np.float64).reshape(-1)
    if x.size == 0 or sample_rate_hz <= 0 or not 0 < peak <= 1:
        raise ValueError("nonempty audio, positive rate and peak in (0,1] required")
    if not np.all(np.isfinite(x)):
        raise ValueError("audio contains NaN or infinity")
    maximum = float(np.max(np.abs(x)))
    if maximum > peak:
        x = x * (peak / maximum)
    pcm = np.rint(np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(round(sample_rate_hz)))
        wav.writeframes(pcm.tobytes())
    return out


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    src = Path(path)
    with wave.open(str(src), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != "NONE":
            raise ValueError("only uncompressed mono PCM16 WAV is supported")
        rate = wav.getframerate()
        data = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float64)
    return data / 32768.0, rate
