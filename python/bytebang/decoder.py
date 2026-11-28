"""Independent pulse-edge television decoder, with explicit custom-format hints.

This module does not import the television generator, its configuration, or
its raster mapping. It derives line period and vertical marker structure from
the sampled stream and checks the expected sync lattice before reconstruction.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .encoders import reconstruct


@dataclass
class DecodedTV:
    frame: np.ndarray
    diagnostics: dict


def _runs(mask):
    edges = np.diff(np.concatenate(([False], mask, [False])).astype(np.int8))
    return np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)


def decode_tv(packed, sample_rate, bit_count=None, width=160, height=120,
              profile="auto", active_start_line=16, active_lines=None,
              active_start_us=10.5, active_end_us=62.5,
              reconstruction_window=None, strict=True) -> DecodedTV:
    """Decode one complete model frame without trusting a producer manifest.

    Custom TAL rasters require active line count/start and horizontal aperture
    hints: those choices cannot be discovered unambiguously from a black frame.
    `strict=False` reports missing normal syncs but does not turn them into PASS.
    """
    if isinstance(sample_rate, bool) or not isinstance(sample_rate, (int, np.integer)) or not 2_000_000 <= sample_rate <= 160_000_000:
        raise ValueError("invalid digital sample rate")
    if not all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in (width, height, active_start_line)):
        raise ValueError("integer dimensions required")
    if not 1 <= width <= 320 or not 1 <= height <= 240 or not 0 <= active_start_line <= 2048:
        raise ValueError("invalid decoder raster bounds")
    if profile not in ("auto", "pal625", "pal-progressive", "tal"):
        raise ValueError("unknown decoder profile")
    if not math.isfinite(active_start_us) or not math.isfinite(active_end_us) or not 0 < active_start_us < active_end_us <= 256:
        raise ValueError("invalid active aperture")
    window = max(8, int(round(sample_rate*0.4e-6))) if reconstruction_window is None else reconstruction_window
    analog = reconstruct(packed, bit_count, window=window)
    starts, ends = _runs(analog < 0.12)
    lengths = ends-starts
    # Reject pulse-density holes: sync pulses must last at least 0.8us.
    keep = lengths >= max(2, int(sample_rate*0.8e-6))
    starts, ends, lengths = starts[keep], ends[keep], lengths[keep]
    if len(starts) < 16:
        raise ValueError("insufficient synchronizing pulses")
    intervals = np.diff(starts)
    eligible = intervals[(intervals >= sample_rate*16e-6) & (intervals <= sample_rate*256e-6)]
    if eligible.size < 8:
        raise ValueError("no plausible horizontal clock")
    # Group near-neighbour edge positions (quantization may shift an edge by a
    # bit). The mode is the observed line cadence, not a configured line period.
    bucket = max(1, int(round(sample_rate*0.1e-6)))
    bins, count = np.unique(np.rint(eligible/bucket).astype(np.int64), return_counts=True)
    mode = bins[int(np.argmax(count))]*bucket
    cluster = eligible[np.abs(eligible-mode) <= bucket*2]
    # Sigma-delta's carried residual can make the median *single* edge
    # interval one bit high even though positive/negative offsets telescope
    # over a whole frame. Average the dense cadence cluster, then verify the
    # resulting global lattice independently below.
    line = int(round(float(np.mean(cluster))))
    if line <= 0 or not 16 <= line/sample_rate*1e6 <= 256:
        raise ValueError("invalid recovered line clock")
    normal = (lengths > line*0.045) & (lengths < line*0.25)
    ns = starts[normal]
    if len(ns) < 12:
        raise ValueError("too few horizontal sync pulses")
    # The local interval cluster is only a coarse estimate: a modal interval
    # near one edge of the jitter distribution can exclude the compensating
    # intervals and bias its mean by one bit. Infer integer line separations
    # (including missing-sync/vertical gaps), then fit all observed normal
    # edges over the full aperture. No producer line length is used. The
    # unchanged maximum-residue check below still rejects non-lattice edges.
    steps = np.rint(np.diff(ns)/line).astype(np.int64)
    if np.any(steps < 1):
        raise ValueError("horizontal sync edges are closer than one line")
    ordinals = np.concatenate(([0], np.cumsum(steps))).astype(np.float64)
    centered = ordinals-np.mean(ordinals)
    line = int(round(float(np.dot(centered, ns-np.mean(ns))/np.dot(centered, centered))))
    if line <= 0 or not 16 <= line/sample_rate*1e6 <= 256:
        raise ValueError("invalid recovered line clock")
    broad = np.flatnonzero(lengths > line*0.3)
    if broad.size == 0:
        raise ValueError("vertical synchronization not found")
    groups = np.split(broad, np.flatnonzero(np.diff(starts[broad]) > line*1.6)+1)
    broad_ratio = float(np.median(lengths[broad])/line)
    detected = "tal" if broad_ratio > 0.7 else ("pal625" if len(groups) >= 2 else "pal-progressive")
    if profile != "auto" and profile != detected:
        raise ValueError(f"signal marker indicates {detected}, not requested {profile}")
    # The median residue estimates the small filter delay. Every full-line
    # HSYNC in both PAL fields has one uninterrupted common horizontal phase.
    residues = np.mod(ns, line).astype(np.float64)
    residues[residues > line/2] -= line
    phase = float(np.median(residues))
    jitter = float(np.max(np.abs(residues-phase)))
    tolerance = max(3, sample_rate*0.3e-6)
    if jitter > tolerance:
        raise ValueError("horizontal sync does not follow a stable line lattice")
    first_broad = int(starts[groups[0][0]])
    origin = int(round(first_broad-phase-(2.5*line if detected != "tal" else 0)))
    # The first sync at capture boundary has no leading filter samples; permit
    # that edge-clipping offset only within the declared reconstruction window.
    if abs(origin) <= window:
        origin = 0
    if origin < 0:
        raise ValueError("capture begins after frame synchronization")
    if detected != "tal":
        expected_groups = 2 if detected == "pal625" else 1
        if len(groups) != expected_groups or any(len(g) != 5 for g in groups):
            raise ValueError("PAL vertical sync requires five broad half-line pulses per field")
        for g in groups:
            if np.max(np.abs(np.diff(starts[g])-line/2)) > tolerance:
                raise ValueError("PAL broad pulse cadence is not half-line")
        if detected == "pal625":
            spacing = starts[groups[1][0]]-starts[groups[0][0]]
            if abs(spacing-312.5*line) > tolerance:
                raise ValueError("PAL fields are not separated by 312.5 lines")
        total_lines = 625 if detected == "pal625" else 312
    else:
        if len(groups) != 1 or len(groups[0]) != 3:
            raise ValueError("TAL marker requires three broad full-line pulses")
        if np.max(np.abs(np.diff(starts[groups[0]])-line)) > tolerance:
            raise ValueError("TAL broad pulse cadence is not one line")
        total_lines = int(round((analog.size-origin)/line))
    frame_end = origin+total_lines*line
    if abs(frame_end-analog.size) > max(2, window):
        raise ValueError("capture is truncated, contains extra samples, or is not one whole frame")
    observed_lines = set(np.rint((ns-phase-origin)/line).astype(int).tolist())
    excluded = set()
    if detected == "pal625":
        excluded.update(range(0, 8))
        excluded.update(range(313, 320))
    elif detected == "pal-progressive":
        excluded.update(range(0, 8))
    else:
        excluded.update(range(0, 3))
    missing = sorted(set(range(total_lines))-excluded-observed_lines)
    if strict and missing:
        raise ValueError(f"missing horizontal synchronization on {len(missing)} line(s)")
    # Decode sample apertures with an area average in each output pixel. This
    # integrates the one-bit reconstruction and avoids one-point aliasing.
    a = int(round(active_start_us*sample_rate/1e6))
    b = int(round(active_end_us*sample_rate/1e6))
    if not 0 < a < b < line or b-a < width:
        raise ValueError("active aperture does not fit recovered line")
    raster = []
    if detected == "pal625":
        for r in range(288):
            raster.append((22+r, 2*r))
            raster.append((335+r, 2*r+1))
        raster_height = 576
    elif detected == "pal-progressive":
        raster = [(22+r, r) for r in range(288)]
        raster_height = 288
    else:
        active_lines = height if active_lines is None else active_lines
        if isinstance(active_lines, bool) or not isinstance(active_lines, int) or not 1 <= active_lines <= 2048:
            raise ValueError("invalid TAL active line hint")
        if active_start_line+active_lines > total_lines:
            raise ValueError("TAL active line hint exceeds captured frame")
        raster = [(active_start_line+r, r) for r in range(active_lines)]
        raster_height = active_lines
    accum = np.zeros((height, width), dtype=np.float64)
    counts = np.zeros(height, dtype=np.int64)
    edges = np.floor(np.arange(width+1)*(b-a)/width).astype(int)
    # For wide source pixels, omit the known rectangular filter's boundary
    # transient rather than biasing each first/last pixel towards blanking or
    # its neighbour. Narrow pixels retain their whole aperture; their spatial
    # bandwidth limitation remains visible in reconstruction error metrics.
    trim = window//2 if int(np.min(np.diff(edges))) >= 2*window else 0
    lo_edges,hi_edges = edges[:-1]+trim,edges[1:]-trim
    for physical, r in raster:
        at = origin+physical*line
        signal = analog[at+a:at+b]
        if signal.size != b-a:
            raise ValueError("incomplete active line")
        integral = np.concatenate(([0.0], np.cumsum(signal, dtype=np.float64)))
        pixels = (integral[hi_edges]-integral[lo_edges])/(hi_edges-lo_edges)
        row = r*height//raster_height
        accum[row] += pixels
        counts[row] += 1
    if np.any(counts == 0):
        raise ValueError("requested vertical resolution exceeds recovered raster")
    frame = np.clip(np.rint((accum/counts[:, None]-0.3)*(255/0.7)), 0, 255).astype(np.uint8)
    diagnostic = {
        "evidence_class":"MODELLED", "status":"PASS" if not missing else "FAIL",
        "profile_detected":detected,"line_samples":line,"line_microseconds":line/sample_rate*1e6,
        "line_rate_hz":sample_rate/line,"total_lines":total_lines,
        "frame_rate_hz":sample_rate/(total_lines*line),
        "field_count":2 if detected=="pal625" else 1,
        "field_spacing_lines":312.5 if detected=="pal625" else None,
        "broad_pulses_per_field":[len(g) for g in groups],
        "normal_sync_count":int(len(ns)),"sync_jitter_samples":jitter,
        "missing_normal_sync_lines":missing,"reconstruction_window_bits":int(window),
        "pixel_boundary_trim_bits":int(trim),
        "reconstruction":"centered rectangular average + pixel area average",
        "decoder_hints":{"width":width,"height":height,"active_start_us":active_start_us,
                         "active_end_us":active_end_us,"tal_active_start_line":active_start_line if detected=="tal" else None,
                         "tal_active_lines":active_lines if detected=="tal" else None},
        "analogue_receiver_qualification":"NOT RUN",
    }
    return DecodedTV(frame, diagnostic)
