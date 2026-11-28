"""Finite, offline one-bit television payload experiments. No radio/device I/O.

This model starts at known packet boundaries: acquisition, clock recovery and RF
are NOT simulated. CRC acceptance, conditional payload BER and erasures are
reported separately. A clean model decode is not a WiDAC reproduction.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
import random
import struct
import zlib
from typing import Iterable, Sequence

MAGIC = b"BBTV"
VERSION = 1
# magic, version, flags, width, height, frame_id, row, osr, reserved, payload_bytes
_HEADER = struct.Struct(">4sBBHHIHBBH")
_U32 = struct.Struct(">I")
MAX_WIDTH = 320
MAX_HEIGHT = 240
MAX_OSR = 64
MAX_FRAME_BYTES = 8 * 1024 * 1024
MAX_FRAME_PACKETS = 4096


@dataclass(frozen=True)
class LinePacket:
    width: int
    height: int
    frame_id: int
    row: int
    osr: int
    payload: bytes
    payload_crc_ok: bool


@dataclass(frozen=True)
class ReconstructedFrame:
    rows: tuple[tuple[int, ...] | None, ...]
    accepted_lines: int
    missing_lines: tuple[int, ...]
    rejected_headers: int
    rejected_payloads: int
    foreign_lines: int
    duplicate_lines: int


def _positive_int(value: int, maximum: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be an integer in 1..{maximum}")
    return value


def _frame_id(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFFFFFF:
        raise ValueError("frame_id must be uint32")
    return value


def _checked_frame(frame: Sequence[Sequence[int]]) -> tuple[int, int]:
    height = _positive_int(len(frame), MAX_HEIGHT, "height")
    width = _positive_int(len(frame[0]), MAX_WIDTH, "width")
    for row in frame:
        if len(row) != width:
            raise ValueError("ragged frame")
        if any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 255 for v in row):
            raise ValueError("frame values must be integer luminance codes 0..255")
    return width, height


def _payload(row: Sequence[int], osr: int) -> bytes:
    """Integer pulse density, with error retained across pixels within each row."""
    packed = bytearray((len(row) * osr + 7) // 8)
    error = 0
    n = 0
    for value in row:
        for _ in range(osr):
            error += value
            if error >= 255:
                error -= 255
                packed[n >> 3] |= 1 << (7 - (n & 7))
            n += 1
    return bytes(packed)


def encode_frame(frame: Sequence[Sequence[int]], *, osr: int = 8,
                 frame_id: int = 0, row_stride: int = 1) -> list[bytes]:
    """Encode finite rows; row_stride>1 deliberately models sparse updates."""
    width, height = _checked_frame(frame)
    _positive_int(osr, MAX_OSR, "osr")
    _positive_int(row_stride, MAX_HEIGHT, "row_stride")
    _frame_id(frame_id)
    output: list[bytes] = []
    for row_index in range(0, height, row_stride):
        payload = _payload(frame[row_index], osr)
        header = _HEADER.pack(MAGIC, VERSION, 0, width, height, frame_id,
                              row_index, osr, 0, len(payload))
        output.append(header + _U32.pack(zlib.crc32(header)) + payload
                      + _U32.pack(zlib.crc32(payload)))
    return output


def parse_line(raw: bytes) -> LinePacket:
    """Independently validate lengths and header CRC before trusting metadata."""
    if not isinstance(raw, bytes):
        raise ValueError("packet must be bytes")
    if len(raw) < _HEADER.size + 8:
        raise ValueError("truncated packet")
    header = raw[:_HEADER.size]
    if _U32.unpack_from(raw, _HEADER.size)[0] != zlib.crc32(header):
        raise ValueError("header CRC mismatch")
    magic, version, flags, width, height, fid, row, osr, reserved, size = _HEADER.unpack(header)
    if (magic, version, flags, reserved) != (MAGIC, VERSION, 0, 0):
        raise ValueError("unsupported packet format")
    _positive_int(width, MAX_WIDTH, "width")
    _positive_int(height, MAX_HEIGHT, "height")
    _positive_int(osr, MAX_OSR, "osr")
    if row >= height or size != (width * osr + 7) // 8:
        raise ValueError("invalid row or payload length")
    if len(raw) != _HEADER.size + 8 + size:
        raise ValueError("packet length mismatch")
    payload = raw[_HEADER.size + 4:-4]
    unused = (-width * osr) & 7
    if unused and payload[-1] & ((1 << unused) - 1):
        raise ValueError("nonzero padding bits")
    return LinePacket(width, height, fid, row, osr, payload,
                      _U32.unpack_from(raw, len(raw) - 4)[0] == zlib.crc32(payload))


def decode_luminance(packet: LinePacket) -> tuple[int, ...]:
    """Independent per-pixel boxcar. No source values or fitted alignment used."""
    values = []
    for pixel in range(packet.width):
        ones = 0
        for bit in range(pixel * packet.osr, (pixel + 1) * packet.osr):
            ones += (packet.payload[bit // 8] >> (7 - bit % 8)) & 1
        values.append((ones * 255 + packet.osr // 2) // packet.osr)
    return tuple(values)


def reconstruct(packets: Iterable[bytes], *, width: int, height: int,
                frame_id: int = 0, osr: int = 8) -> ReconstructedFrame:
    """Use only CRC-valid, matching rows; missing rows remain explicit erasures."""
    _positive_int(width, MAX_WIDTH, "width")
    _positive_int(height, MAX_HEIGHT, "height")
    _positive_int(osr, MAX_OSR, "osr")
    _frame_id(frame_id)
    rows: list[tuple[int, ...] | None] = [None] * height
    headers = payloads = foreign = duplicates = total = packet_count = 0
    for raw in packets:
        packet_count += 1
        if packet_count > MAX_FRAME_PACKETS:
            raise ValueError("finite packet count exceeded")
        total += len(raw)
        if total > MAX_FRAME_BYTES:
            raise ValueError("finite packet budget exceeded")
        try:
            packet = parse_line(raw)
        except (ValueError, struct.error):
            headers += 1
            continue
        if (packet.width, packet.height, packet.frame_id, packet.osr) != (width, height, frame_id, osr):
            foreign += 1
        elif not packet.payload_crc_ok:
            payloads += 1
        elif rows[packet.row] is not None:
            duplicates += 1
        else:
            rows[packet.row] = decode_luminance(packet)
    missing = tuple(i for i, row in enumerate(rows) if row is None)
    return ReconstructedFrame(tuple(rows), height - len(missing), missing,
                              headers, payloads, foreign, duplicates)


def impair_packets(packets: Sequence[bytes], *, bit_error_probability: float = 0.0,
                   drop_probability: float = 0.0, seed: int = 1) -> list[bytes]:
    """IID toy channel including headers; never a calibrated channel model."""
    for name, value in (("bit_error_probability", bit_error_probability),
                        ("drop_probability", drop_probability)):
        if not isinstance(value, (float, int)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be finite and in 0..1")
    if len(packets) > MAX_FRAME_PACKETS or sum(map(len, packets)) > MAX_FRAME_BYTES:
        raise ValueError("finite packet budget exceeded")
    rng = random.Random(seed)
    result = []
    for packet in packets:
        if rng.random() < drop_probability:
            continue
        changed = bytearray(packet)
        if bit_error_probability:
            for n in range(len(changed) * 8):
                if rng.random() < bit_error_probability:
                    changed[n // 8] ^= 1 << (n % 8)
        result.append(bytes(changed))
    return result


def rational_write_schedule(rate_hz: int, *, cpu_hz: int = 240_000_000,
                            writes: int = 1024) -> tuple[int, ...]:
    """MODELLED ideal deadlines in CPU ticks; no SDK or physical pacing claim."""
    _positive_int(cpu_hz, 1_000_000_000, "cpu_hz")
    _positive_int(rate_hz, cpu_hz, "rate_hz")
    _positive_int(writes, 1_000_000, "writes")
    return tuple((n * cpu_hz) // rate_hz for n in range(writes))


def aperture_budget(*, requested_symbol_hz: int, nominal_rx_sample_hz: int,
                    native_words: int = 16380, bits_per_word: int = 1) -> dict[str, object]:
    """Finite-aperture arithmetic, separate from acquisition and throughput."""
    _positive_int(requested_symbol_hz, 240_000_000, "requested_symbol_hz")
    _positive_int(nominal_rx_sample_hz, 1_000_000_000, "nominal_rx_sample_hz")
    _positive_int(native_words, 1_000_000, "native_words")
    _positive_int(bits_per_word, 32, "bits_per_word")
    duration = Fraction(native_words, nominal_rx_sample_hz)
    symbols = duration * requested_symbol_hz
    return {"evidence_class": "MODELLED", "nominal_aperture_seconds": float(duration),
            "ideal_symbols_in_aperture": float(symbols),
            "ideal_payload_bit_upper_bound": int(symbols) * bits_per_word,
            "acquisition_modelled": False, "clock_calibrated": False,
            "continuous_throughput": None}


def run_experiment(frame: Sequence[Sequence[int]], *, osr: int = 8, frame_id: int = 0,
                   row_stride: int = 1, bit_error_probability: float = 0.0,
                   drop_probability: float = 0.0, seed: int = 1,
                   requested_symbol_hz: int = 1_000_000) -> tuple[dict[str, object], ReconstructedFrame]:
    """Finite source -> independent boundary-known CRC decoder + honest metrics."""
    width, height = _checked_frame(frame)
    _positive_int(requested_symbol_hz, 240_000_000, "requested_symbol_hz")
    source = encode_frame(frame, osr=osr, frame_id=frame_id, row_stride=row_stride)
    received = impair_packets(source, bit_error_probability=bit_error_probability,
                              drop_probability=drop_probability, seed=seed)
    restored = reconstruct(received, width=width, height=height, frame_id=frame_id, osr=osr)
    expected = {parse_line(p).row: parse_line(p).payload for p in source}
    bit_errors = compared = header_valid = 0
    seen: set[int] = set()
    for raw in received:
        try:
            p = parse_line(raw)
        except ValueError:
            continue
        header_valid += 1
        if ((p.width, p.height, p.frame_id, p.osr) != (width, height, frame_id, osr)
                or p.row in seen or p.row not in expected):
            continue
        seen.add(p.row)
        # This denominator includes corrupt payloads behind valid headers;
        # rendering independently refuses them via payload CRC.
        bit_errors += sum((a ^ b).bit_count() for a, b in zip(p.payload, expected[p.row]))
        compared += width * osr
    error = [value - frame[y][x] for y, row in enumerate(restored.rows)
             if row is not None for x, value in enumerate(row)]
    source_bits = sum(map(len, source)) * 8
    metrics: dict[str, object] = {
        "schema": "bytebang-radio-model/1", "evidence_class": "MODELLED",
        "source": "SIMULATION", "packet_boundaries_known": True,
        "acquisition_modelled": False, "rf_executed": False,
        "width": width, "height": height, "osr": osr, "frame_id": frame_id,
        "row_stride": row_stride, "seed": seed,
        "bit_error_probability": bit_error_probability, "drop_probability": drop_probability,
        "transmitted_lines": len(source), "received_packets": len(received),
        "header_valid_packets": header_valid,
        "crc_accepted_lines": restored.accepted_lines,
        "missing_lines": list(restored.missing_lines),
        "rejected_headers": restored.rejected_headers,
        "rejected_payloads": restored.rejected_payloads,
        "conditional_payload_bit_errors": bit_errors,
        "conditional_payload_bits_compared": compared,
        "conditional_payload_ber": bit_errors / compared if compared else None,
        "decoded_luminance_rmse_codes": math.sqrt(sum(e * e for e in error) / len(error)) if error else None,
        "decoded_luminance_compared_pixels": len(error),
        "wire_bits": source_bits, "requested_symbol_hz": requested_symbol_hz,
        "ideal_serialization_seconds": source_bits / requested_symbol_hz,
        "measured_payload_goodput_bps": None,
        "continuous_application_throughput": None,
    }
    return metrics, restored


def am_envelope_model(luminance: Sequence[float], *, carrier_hz: float,
                      sample_hz: float, depth: float = 0.5) -> tuple[float, ...]:
    """Offline real AM carrier; normalised codes, no power or RF-band inference."""
    if (not all(math.isfinite(v) for v in (carrier_hz, sample_hz, depth))
            or not 0 < carrier_hz < sample_hz / 2 or not 0 <= depth <= 1):
        raise ValueError("invalid Nyquist/rate/modulation-depth configuration")
    if len(luminance) > 1_000_000 or any(not math.isfinite(v) or not 0 <= v <= 1 for v in luminance):
        raise ValueError("luminance must contain <=1M normalised finite samples")
    return tuple((1 - depth + depth * value) * math.cos(2 * math.pi * carrier_hz * n / sample_hz)
                 for n, value in enumerate(luminance))
