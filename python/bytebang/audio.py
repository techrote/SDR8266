"""Finite host audio synthesis, one-bit encoding, multiplexing and WAV export."""
from __future__ import annotations

from dataclasses import dataclass
import math
import wave
import numpy as np

from .encoders import MAX_SAMPLES, encode_levels, unpack_bits

AUDIO_KINDS = ("sine", "triangle", "saw", "square", "bytebeat", "fm")


def generate_audio(kind="sine", duration=0.25, sample_rate=48000, frequency=440.0, amplitude=0.8,
                   modulation_hz=110.0, modulation_index=2.0) -> np.ndarray:
    if kind not in AUDIO_KINDS:
        raise ValueError("unknown audio oscillator")
    if isinstance(sample_rate,bool) or not isinstance(sample_rate,int) or not 8000 <= sample_rate <= 192000:
        raise ValueError("audio sample rate must be an integer in 8..192 kHz")
    if not all(math.isfinite(v) for v in (duration,frequency,amplitude,modulation_hz,modulation_index)):
        raise ValueError("non-finite oscillator parameter")
    if not 0 < duration <= 4 or not 0 < frequency < sample_rate/2 or not 0 <= amplitude <= 1:
        raise ValueError("invalid duration, frequency or amplitude")
    if not 0 < modulation_hz < sample_rate/2 or not 0 <= modulation_index <= 16:
        raise ValueError("invalid FM modulation")
    count = int(round(duration*sample_rate))
    if count < 8:
        raise ValueError("audio must contain at least eight samples")
    t = np.arange(count,dtype=np.float64)/sample_rate
    phase = np.mod(t*frequency,1)
    if kind == "sine":
        output = np.sin(2*np.pi*phase)
    elif kind == "triangle":
        output = 1-4*np.abs(phase-0.5)
    elif kind == "saw":
        output = 2*phase-1
    elif kind == "square":
        output = np.where(phase<0.5,1.0,-1.0)
    elif kind == "fm":
        output = np.sin(2*np.pi*frequency*t+modulation_index*np.sin(2*np.pi*modulation_hz*t))
    else:
        # Original integer expression, evaluated on an explicitly 8 kHz clock.
        tick = np.floor(t*8000).astype(np.uint32)
        code = (tick*(3+((tick>>10)&3)) ^ (tick>>3) ^ (tick>>7)) & 255
        output = code.astype(np.float64)/127.5-1
    return amplitude*output


@dataclass
class AudioWaveform:
    packed: np.ndarray
    bit_count: int
    sample_rate: int
    reference: np.ndarray
    reference_rate: int
    oversample: int
    metadata: dict


def encode_audio(signal, sample_rate=48000, oversample=32, encoder="sigma-delta", word_bits=8) -> AudioWaveform:
    a = np.asarray(signal,dtype=np.float64)
    if a.ndim != 1 or not 8 <= a.size <= 768000 or not np.isfinite(a).all() or np.any(np.abs(a)>1):
        raise ValueError("audio must be a finite normalized vector in [-1,1]")
    if isinstance(sample_rate,bool) or not isinstance(sample_rate,int) or not 8000 <= sample_rate <= 192000:
        raise ValueError("invalid audio rate")
    if isinstance(oversample,bool) or not isinstance(oversample,int) or not 1 <= oversample <= 256 or a.size*oversample > MAX_SAMPLES:
        raise ValueError("oversampling exceeds finite model bound")
    levels = np.repeat((a+1)/2,oversample)
    packed = encode_levels(levels,encoder,word_bits)
    metadata = {"schema":"bytebang.audio/1","evidence_class":"MODELLED","encoder":encoder,
                "sample_rate":sample_rate,"bit_rate":sample_rate*oversample,"oversample":oversample,
                "source_samples":int(a.size),"bit_count":int(levels.size),"physical_audio":"NOT RUN",
                "reconstruction":"integrate-and-dump over each oversampling interval",
                "television_sound_carrier":False}
    return AudioWaveform(packed,int(levels.size),sample_rate*oversample,a.copy(),sample_rate,oversample,metadata)


def reconstruct_audio(waveform: AudioWaveform) -> np.ndarray:
    if not isinstance(waveform,AudioWaveform) or waveform.oversample < 1:
        raise ValueError("AudioWaveform required")
    bits = unpack_bits(waveform.packed,waveform.bit_count)
    if bits.size%waveform.oversample:
        raise ValueError("truncated audio interval")
    return bits.reshape(-1,waveform.oversample).mean(axis=1)*2-1


def multiplex_audio(channels) -> np.ndarray:
    arrays = [np.asarray(c,dtype=np.float64) for c in channels]
    if not 1 <= len(arrays) <= 4 or any(a.ndim != 1 or a.shape != arrays[0].shape or not np.isfinite(a).all() or np.any(np.abs(a)>1) for a in arrays):
        raise ValueError("one to four equal finite audio channels required")
    if not 8 <= arrays[0].size or arrays[0].size*len(arrays)>768000:
        raise ValueError("multiplexed audio exceeds model bounds")
    return np.column_stack(arrays).reshape(-1)


def demultiplex_audio(signal,channels):
    a = np.asarray(signal,dtype=np.float64)
    if isinstance(channels,bool) or not isinstance(channels,int) or not 1 <= channels <= 4 or a.ndim != 1 or a.size%channels or not np.isfinite(a).all():
        raise ValueError("invalid multiplexed vector or channel count")
    return tuple(a.reshape(-1,channels)[:,c].copy() for c in range(channels))


def write_wav(path, signal, sample_rate=48000):
    a = np.asarray(signal,dtype=np.float64)
    if a.ndim not in (1,2) or not 0 < a.size <= 4*192000*4 or not np.isfinite(a).all() or np.any(np.abs(a)>1):
        raise ValueError("invalid normalized WAV samples")
    channels = 1 if a.ndim == 1 else a.shape[1]
    if not 1 <= channels <= 4 or not isinstance(sample_rate,int) or not 8000 <= sample_rate <= 192000:
        raise ValueError("invalid WAV channel count or rate")
    pcm = np.rint(a*32767).astype("<i2")
    with wave.open(str(path),"wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        out.writeframes(pcm.tobytes())
