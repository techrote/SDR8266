"""PAL-timed monochrome and deliberately nonstandard TAL waveform models.

PAL625's origin is the first pre-equalizing pulse. It is not a declaration of
absolute ITU colour-field numbering. Every duration is quantized explicitly to
the configured digital bit clock; the output is not an analogue voltage.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import math
import numpy as np

from .encoders import MAX_SAMPLES, encode_levels
from .scenes import render_scene

PROFILES = ("pal625", "pal-progressive", "tal")


@dataclass(frozen=True)
class TvConfig:
    profile: str = "pal625"
    width: int = 160
    height: int = 120
    sample_rate: int = 20_000_000
    total_lines: int | None = None
    line_us: float = 64.0
    sync_us: float = 4.7
    active_start_us: float = 10.5
    active_end_us: float = 62.5
    active_start_line: int = 16
    line_repeat: int = 1
    reverse_x: bool = False
    reverse_y: bool = False
    word_bits: int = 8

    def validate(self):
        if self.profile not in PROFILES:
            raise ValueError(f"unknown television profile {self.profile!r}")
        integers = (self.width, self.height, self.sample_rate, self.active_start_line, self.line_repeat)
        if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in integers):
            raise ValueError("dimensions, bit clock and line counts must be integers")
        if not 1 <= self.width <= 320 or not 1 <= self.height <= 240:
            raise ValueError("render dimensions exceed 320x240 bounded specimen")
        if not 2_000_000 <= self.sample_rate <= 160_000_000:
            raise ValueError("model bit clock must be 2..160 Mbit/s")
        if self.word_bits not in (8, 16, 32):
            raise ValueError("packed pattern size must be 8, 16 or 32 bits")
        times = (self.line_us, self.sync_us, self.active_start_us, self.active_end_us)
        if any(isinstance(v,bool) or not isinstance(v,(int,float,np.integer,np.floating)) for v in times) or not all(math.isfinite(v) for v in times):
            raise ValueError("non-finite timing")
        if type(self.reverse_x) is not bool or type(self.reverse_y) is not bool:
            raise ValueError("scan reversal flags must be boolean")
        if not (16 <= self.line_us <= 256 and 0.5 <= self.sync_us < self.active_start_us < self.active_end_us < self.line_us):
            raise ValueError("invalid scanline timing/porches")
        if self.line_samples % 2 or abs(self.line_samples - self.sample_rate*self.line_us/1e6) > 1e-7:
            raise ValueError("line duration must be an even integer number of bit periods")
        if self.active_samples < self.width:
            raise ValueError("fewer active waveform samples than pixels")
        if not 1 <= self.line_repeat <= 16 or not 8 <= self.active_start_line <= 128:
            raise ValueError("invalid TAL active start or repetition")
        if self.total_lines is not None and (isinstance(self.total_lines, bool) or not isinstance(self.total_lines, int)):
            raise ValueError("total_lines must be an integer")
        if self.profile != "tal":
            if times != (64.0, 4.7, 10.5, 62.5) or self.line_repeat != 1:
                raise ValueError("PAL profile timing is fixed; use TAL for custom timing")
            expected = 625 if self.profile == "pal625" else 312
            if self.total_lines not in (None, expected):
                raise ValueError("PAL profile has a fixed line count")
        if not 16 <= self.lines <= 2048 or self.samples > MAX_SAMPLES:
            raise ValueError(f"frame exceeds bounded {MAX_SAMPLES}-sample model")
        if self.profile == "tal" and self.active_start_line + self.height*self.line_repeat > self.lines:
            raise ValueError("active TAL raster exceeds total lines")
        return self

    @property
    def line_samples(self):
        return int(round(self.sample_rate * self.line_us / 1e6))

    @property
    def active_samples(self):
        return int(round(self.sample_rate*self.active_end_us/1e6))-int(round(self.sample_rate*self.active_start_us/1e6))

    @property
    def lines(self):
        if self.total_lines is not None:
            return self.total_lines
        if self.profile == "pal625":
            return 625
        if self.profile == "pal-progressive":
            return 312
        return ((self.active_start_line + self.height*self.line_repeat + 16 + 15)//16)*16

    @property
    def samples(self):
        return self.lines*self.line_samples

    def as_dict(self):
        return asdict(self)


@dataclass
class TvWaveform:
    packed: np.ndarray
    bit_count: int
    sample_rate: int
    source: np.ndarray
    metadata: dict


def active_raster(config: TvConfig):
    """Return (physical line, source row) pairs, outside the DSP decoder."""
    config.validate()
    pairs = []
    if config.profile == "pal625":
        for row in range(288):
            pairs.append((22+row, (2*row)*config.height//576))
            pairs.append((335+row, (2*row+1)*config.height//576))
    elif config.profile == "pal-progressive":
        pairs = [(22+r, r*config.height//288) for r in range(288)]
    else:
        pairs = [(config.active_start_line+r, r//config.line_repeat)
                 for r in range(config.height*config.line_repeat)]
    return sorted(pairs)


def tv_levels(config: TvConfig, source: np.ndarray) -> np.ndarray:
    """Create ideal normalized sync0/blank0.3/white1 waveform, independent of encoder."""
    config.validate()
    source = np.asarray(source)
    if source.dtype != np.uint8 or source.shape != (config.height, config.width):
        raise ValueError("source must be uint8 with the configured height and width")
    if config.reverse_x:
        source = source[:, ::-1]
    if config.reverse_y:
        source = source[::-1]
    n = config.line_samples
    wave = np.full(config.samples, 0.3, dtype=np.float64)
    hsync = int(round(config.sample_rate*config.sync_us/1e6))
    a = int(round(config.sample_rate*config.active_start_us/1e6))
    b = int(round(config.sample_rate*config.active_end_us/1e6))
    matrix = wave.reshape(config.lines, n)
    matrix[:, :hsync] = 0.0
    columns = np.arange(b-a)*config.width//(b-a)
    for line, row in active_raster(config):
        matrix[line, a:b] = 0.3 + 0.7*(source[row, columns]/255.0)
    if config.profile == "tal":
        for line in range(3):
            matrix[line] = 0.3
            matrix[line, :n-hsync] = 0.0
    else:
        half = n//2
        eq = int(round(config.sample_rate*2.35e-6))
        broad = half-hsync
        starts = (0, config.samples//2) if config.profile == "pal625" else (0,)
        for field_start in starts:
            wave[field_start:field_start+15*half] = 0.3
            for h in range(15):
                at = field_start+h*half
                width = broad if 5 <= h < 10 else eq
                wave[at:at+width] = 0.0
    return wave


def generate_tv(config: TvConfig | None = None, scene="plasma", frame_index=0,
                encoder="sigma-delta", source=None) -> TvWaveform:
    config = (config if config is not None else TvConfig()).validate()
    if isinstance(frame_index,bool) or not isinstance(frame_index,(int,np.integer)) or not 0 <= frame_index <= 1_000_000:
        raise ValueError("frame index must be an integer in0..1000000")
    image = render_scene(scene, config.width, config.height, frame_index) if source is None else np.asarray(source)
    levels = tv_levels(config, image)
    packed = encode_levels(levels, encoder, config.word_bits)
    rate = config.sample_rate
    pulse_samples = {
        "horizontal": int(round(rate*config.sync_us/1e6)),
        "equalizing": int(round(rate*2.35e-6)),
        "broad_half_line": config.line_samples//2-int(round(rate*config.sync_us/1e6)),
    }
    metadata = {
        "schema": "bytebang.tv/1", "evidence_class": "MODELLED",
        "configuration": config.as_dict(), "encoder": encoder,
        "scene": str(scene), "frame_index": int(frame_index),
        "bit_order": "msb-first", "bit_count": config.samples,
        "sample_rate": rate, "packed_bytes": int(packed.size),
        "sha256": hashlib.sha256(packed.tobytes()).hexdigest(),
        "source_sha256": hashlib.sha256(image.tobytes()).hexdigest(),
        "total_lines": config.lines, "line_samples": config.line_samples,
        "frame_seconds": config.samples/rate,
        "lines_per_second": rate/config.line_samples,
        "frames_per_second": rate/config.samples,
        "fields_per_frame": 2 if config.profile == "pal625" else 1,
        "pulse_samples": pulse_samples,
        "pulse_microseconds": {k:v/rate*1e6 for k,v in pulse_samples.items()},
        "levels": {"sync":0.0,"blanking":0.3,"white":1.0},
        "origin": "first pre-equalizing pulse" if config.profile != "tal" else "first full-line broad pulse",
        "physical_output": "NOT RUN", "analogue_output": "NOT RUN",
        "receiver_decode": "NOT RUN",
    }
    return TvWaveform(packed, config.samples, rate, image.copy(), metadata)
