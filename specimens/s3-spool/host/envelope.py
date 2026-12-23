"""Strict decoder for the S3 finite PSRAM spool export envelope (SPH1/SPF1).

The byte stream is little-endian and contains an 88-byte SPH1 header, exactly
``stream_bytes`` of concatenated IQS1 frames, and a 52-byte SPF1 footer. The
ASCII command/status lines are parsed separately and are mandatory inputs to
``decode_export`` so binary integrity alone cannot imply verified radio-off.

SPH1 offsets (all values little-endian):

    0 magic[4]                 4 version:u16          6 header_bytes:u16
    8 capture_id[16]           24 status_flags:u32    28 frame_count:u32
    32 sample_count:u64        40 stream_bytes:u32    44 overflow_count:u32
    48 drop_count:u32           52 elapsed_us:u64      60 duration_ms:u32
    64 center_mhz:u32           68 input_rate_hz:u32   72 decimation:u16
    74 bits:u8                  75 shift:u8            76 rate_code:u8
    77 mode:u8                  78 guard_flags:u16     80 stream_crc32:u32
    84 header_crc32:u32

SPF1 offsets:

    0 magic[4]                  4 version:u16           6 footer_bytes:u16
    8 capture_id[16]           24 transfer_status:u32  28 frame_count:u32
    32 sample_count:u64        40 stream_bytes:u32     44 stream_crc32:u32
    48 footer_crc32:u32

CRC fields use the IEEE CRC-32 convention used by zlib and the existing IQS1
host qualification tools. Header/footer CRCs cover all their preceding bytes.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import struct
import zlib


HEADER = struct.Struct("<4sHH16sIIQIIIQIIIHBBBBHII")
FOOTER = struct.Struct("<4sHH16sIIQIII")
HEADER_MAGIC = b"SPH1"
FOOTER_MAGIC = b"SPF1"
VERSION = 1
HEADER_BYTES = 88
FOOTER_BYTES = 52

CAPTURE_MS = 4500
INPUT_RATE_HZ = 16_000_000
DECIMATION = 128
BITS = 8
SHIFT = 7
RATE_CODE = 6
MODE = 0
MAX_FRAMES = 1200
MAX_STREAM_BYTES = 1_262_400
MAX_PAIRS_PER_FRAME = 512


@dataclass(frozen=True)
class SpoolProfile:
    """One explicit finite-capture profile accepted by the pinned spool host."""

    name: str
    capture_ms: int
    input_rate_hz: int
    decimation: int
    bits: int
    shift: int
    rate_code: int
    mode: int
    sample_tolerance: int
    elapsed_tolerance_us: int
    capability: str

    @property
    def expected_samples(self) -> int:
        return self.input_rate_hz * self.capture_ms // (1000 * self.decimation)

    @property
    def output_rate_hz(self) -> int:
        return self.input_rate_hz // self.decimation


PROFILE_125K_45S = SpoolProfile(
    name="125k-4.5s", capture_ms=4500, input_rate_hz=INPUT_RATE_HZ,
    decimation=128, bits=BITS, shift=SHIFT, rate_code=RATE_CODE, mode=MODE,
    sample_tolerance=2_000, elapsed_tolerance_us=100_000, capability="RX_IQS_SPOOL_V1",
)
PROFILE_250K_2S = SpoolProfile(
    name="250k-2s", capture_ms=2000, input_rate_hz=INPUT_RATE_HZ,
    decimation=64, bits=BITS, shift=SHIFT, rate_code=RATE_CODE, mode=MODE,
    sample_tolerance=2_000, elapsed_tolerance_us=100_000, capability="RX_IQS_SPOOL_250K2S_V1",
)
PROFILES = {profile.name: profile for profile in (PROFILE_125K_45S, PROFILE_250K_2S)}

# status_flags: complete, receiver shutdown verified, radio-off verified,
# zero byte/frame overflows, zero drops, and guards valid, respectively.
STATUS_REQUIRED = 0x3F
# guard_flags: pre-allocation, post-capture, and pre-export checks passed.
GUARDS_REQUIRED = 0x0007
TRANSFER_COMPLETE = 1

SAFEINFO_LINE = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
_ID_RE = re.compile(r"^[0-9a-fA-F]{32}$")
_START_RE = re.compile(r"^SPOOL CAPTURE_STARTED id=([0-9a-fA-F]{32})$")
_STATUS_RE = re.compile(
    r"^SPOOL READY id=([0-9a-fA-F]{32}) frames=(\d+) samples=(\d+) "
    r"bytes=(\d+) overflow=(\d+) dropped=(\d+) guards=(\d+) rx_off=(\d+)$"
)
_BEGIN_RE = re.compile(r"^SPOOL_EXPORT_BEGIN id=([0-9a-fA-F]{32}) header_bytes=88$")
_IQS_HEADER = struct.Struct("<4sIQHBBHBB")


class EnvelopeError(ValueError):
    """Export does not satisfy the frozen spool format and validity gates."""


@dataclass(frozen=True)
class Readiness:
    capture_id: bytes
    frame_count: int
    sample_count: int
    stream_bytes: int
    overflow_count: int
    drop_count: int
    guard_flags: int
    radio_off: bool


@dataclass(frozen=True)
class IQSFrame:
    sequence: int
    sample_index: int
    samples: int
    bits: int
    flags: int
    decimation: int
    gain: int
    shift: int
    raw: bytes


@dataclass(frozen=True)
class SpoolHeader:
    capture_id: bytes
    status_flags: int
    frame_count: int
    sample_count: int
    stream_bytes: int
    overflow_count: int
    drop_count: int
    elapsed_us: int
    duration_ms: int
    center_mhz: int
    input_rate_hz: int
    decimation: int
    bits: int
    shift: int
    rate_code: int
    mode: int
    guard_flags: int
    stream_crc32: int


@dataclass(frozen=True)
class SpoolFooter:
    capture_id: bytes
    transfer_status: int
    frame_count: int
    sample_count: int
    stream_bytes: int
    stream_crc32: int


@dataclass(frozen=True)
class DecodedSpool:
    header: SpoolHeader
    footer: SpoolFooter
    frames: tuple[IQSFrame, ...]
    raw_iqs_stream: bytes


def _without_line_ending(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith("\n") or line.endswith("\r"):
        return line[:-1]
    return line


def _capture_id(value: str | bytes) -> bytes:
    if isinstance(value, bytes):
        if len(value) != 16:
            raise EnvelopeError("capture ID must be exactly 16 bytes")
        return value
    if not _ID_RE.fullmatch(value):
        raise EnvelopeError("capture ID must be exactly 32 hexadecimal characters")
    return bytes.fromhex(value)


def require_safeinfo(line: str) -> None:
    """Require the exact candidate radio-off response after capture."""
    if _without_line_ending(line) != SAFEINFO_LINE:
        raise EnvelopeError("missing or invalid verified radio-off SAFEINFO response")


def parse_readiness(line: str, expected_capture_id: str | bytes) -> Readiness:
    """Parse the frozen one-line STATUS response and require all ready gates."""
    match = _STATUS_RE.fullmatch(_without_line_ending(line))
    if not match:
        raise EnvelopeError("missing or malformed SPOOL READY status")
    capture_id = bytes.fromhex(match.group(1))
    frames, samples, stream_bytes, overflows, drops, guards, rx_off = map(int, match.groups()[1:])
    if capture_id != _capture_id(expected_capture_id):
        raise EnvelopeError("SPOOL READY capture ID mismatch")
    if not frames or frames > MAX_FRAMES or not samples or stream_bytes > MAX_STREAM_BYTES:
        raise EnvelopeError("SPOOL READY counts exceed the bounded capture profile")
    if overflows or drops:
        raise EnvelopeError("SPOOL READY declares overflow or dropped frames")
    if guards != GUARDS_REQUIRED:
        raise EnvelopeError("SPOOL READY does not report all three guard checks")
    if rx_off != 1:
        raise EnvelopeError("SPOOL READY does not verify receiver/radio off")
    return Readiness(capture_id, frames, samples, stream_bytes, overflows, drops, guards, True)


def parse_start(line: str) -> bytes:
    """Read the capture ID acknowledged before the fixed-profile RX starts."""
    match = _START_RE.fullmatch(_without_line_ending(line))
    if not match:
        raise EnvelopeError("missing or malformed SPOOL CAPTURE_STARTED acknowledgment")
    return bytes.fromhex(match.group(1))


def _parse_iqs_stream(stream: bytes, profile: SpoolProfile = PROFILE_125K_45S) -> tuple[IQSFrame, ...]:
    frames: list[IQSFrame] = []
    offset = 0
    expected_sequence = 0
    expected_index = 0
    while offset < len(stream):
        if len(stream) - offset < _IQS_HEADER.size:
            raise EnvelopeError("truncated IQS1 header")
        values = _IQS_HEADER.unpack_from(stream, offset)
        magic, sequence, sample_index, count, bits, flags, decimation, gain, shift = values
        if magic != b"IQS1":
            raise EnvelopeError("invalid IQS1 magic in spool stream")
        if not count or count > MAX_PAIRS_PER_FRAME:
            raise EnvelopeError("IQS1 frame sample count is empty or exceeds the fixed frame bound")
        if (bits != profile.bits or flags != 0 or decimation != profile.decimation
                or shift != profile.shift):
            raise EnvelopeError(f"IQS1 frame settings/gap flags disagree with {profile.name}")
        if sequence != expected_sequence or sample_index != expected_index:
            raise EnvelopeError("IQS1 sequence or sample-index gap")
        frame_bytes = _IQS_HEADER.size + count * 2 + 4
        end = offset + frame_bytes
        if end > len(stream):
            raise EnvelopeError("truncated IQS1 payload or CRC")
        expected_crc = struct.unpack_from("<I", stream, end - 4)[0]
        actual_crc = zlib.crc32(stream[offset:end - 4]) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise EnvelopeError("IQS1 frame CRC mismatch")
        frames.append(IQSFrame(sequence, sample_index, count, bits, flags, decimation, gain, shift,
                               stream[offset:end]))
        expected_sequence += 1
        expected_index += count
        offset = end
    if not frames:
        raise EnvelopeError("empty IQS1 stream")
    return tuple(frames)


def decode_export(
    *,
    start_line: str,
    safeinfo_line: str,
    readiness_line: str,
    begin_line: str,
    body: bytes,
    expected_capture_id: str | bytes,
    profile: SpoolProfile = PROFILE_125K_45S,
) -> DecodedSpool:
    """Decode a complete export, requiring prior radio-off and readiness receipts.

    ``body`` begins at SPH1 and ends at SPF1; the ASCII begin line is separate.
    No partial body is accepted, even if its IQS1 prefix parses successfully.
    """
    require_safeinfo(safeinfo_line)
    acknowledged_id = parse_start(start_line)
    expected_id = _capture_id(expected_capture_id)
    if acknowledged_id != expected_id:
        raise EnvelopeError("start acknowledgment capture ID mismatch")
    readiness = parse_readiness(readiness_line, expected_id)
    begin_match = _BEGIN_RE.fullmatch(_without_line_ending(begin_line))
    if not begin_match:
        raise EnvelopeError("missing or malformed SPOOL_EXPORT_BEGIN line")
    if bytes.fromhex(begin_match.group(1)) != expected_id:
        raise EnvelopeError("export begin capture ID mismatch")
    if len(body) < HEADER_BYTES + FOOTER_BYTES:
        raise EnvelopeError("truncated spool export header/footer")

    values = HEADER.unpack_from(body)
    (magic, version, header_bytes, capture_id, status_flags, frame_count, sample_count,
     stream_bytes, overflow_count, drop_count, elapsed_us, duration_ms, center_mhz,
     input_rate_hz, decimation, bits, shift, rate_code, mode, guard_flags,
     stream_crc32, header_crc32) = values
    if magic != HEADER_MAGIC or version != VERSION or header_bytes != HEADER_BYTES:
        raise EnvelopeError("invalid SPH1 magic, version, or declared length")
    if zlib.crc32(body[:HEADER_BYTES - 4]) & 0xFFFFFFFF != header_crc32:
        raise EnvelopeError("SPH1 header CRC mismatch")
    if capture_id != expected_id:
        raise EnvelopeError("SPH1 capture ID mismatch")
    if status_flags != STATUS_REQUIRED:
        raise EnvelopeError("SPH1 status flags do not prove a complete verified-off capture")
    if guard_flags != GUARDS_REQUIRED:
        raise EnvelopeError("SPH1 guard flags do not prove all guard checks")
    if overflow_count or drop_count:
        raise EnvelopeError("SPH1 declares overflow or dropped frames")
    if not (0 < frame_count <= MAX_FRAMES and 0 < sample_count):
        raise EnvelopeError("SPH1 frame/sample count outside finite bounds")
    if not (0 < stream_bytes <= MAX_STREAM_BYTES):
        raise EnvelopeError("SPH1 stream byte count outside finite bounds")
    elapsed_expected_us = profile.capture_ms * 1000
    if not (elapsed_expected_us - profile.elapsed_tolerance_us <= elapsed_us
            <= elapsed_expected_us + profile.elapsed_tolerance_us):
        raise EnvelopeError(f"SPH1 elapsed capture time is outside {profile.name} bounds")
    if (duration_ms != profile.capture_ms or input_rate_hz != profile.input_rate_hz
            or decimation != profile.decimation or bits != profile.bits or shift != profile.shift
            or rate_code != profile.rate_code or mode != profile.mode):
        raise EnvelopeError(f"SPH1 profile fields do not match {profile.name}")
    if center_mhz not in tuple(range(2412, 2473, 5)) + (2484,):
        raise EnvelopeError("SPH1 center frequency is outside the receiver's accepted channels")
    if sample_count > frame_count * MAX_PAIRS_PER_FRAME:
        raise EnvelopeError("SPH1 sample count exceeds frame capacity")
    if stream_bytes != frame_count * (_IQS_HEADER.size + 4) + sample_count * 2:
        raise EnvelopeError("SPH1 byte count is inconsistent with IQS1 frame/sample counts")
    if (frame_count != readiness.frame_count or sample_count != readiness.sample_count
            or stream_bytes != readiness.stream_bytes or overflow_count != readiness.overflow_count
            or drop_count != readiness.drop_count or guard_flags != readiness.guard_flags):
        raise EnvelopeError("SPH1 counts or guard flags disagree with SPOOL READY")

    expected_total = HEADER_BYTES + stream_bytes + FOOTER_BYTES
    if len(body) != expected_total:
        raise EnvelopeError(f"truncated or trailing export bytes: got {len(body)}, expected {expected_total}")
    stream_start = HEADER_BYTES
    stream_end = stream_start + stream_bytes
    stream = body[stream_start:stream_end]
    if zlib.crc32(stream) & 0xFFFFFFFF != stream_crc32:
        raise EnvelopeError("whole IQS1 stream CRC mismatch")
    frames = _parse_iqs_stream(stream, profile)
    if len(frames) != frame_count or sum(frame.samples for frame in frames) != sample_count:
        raise EnvelopeError("IQS1 frame/sample totals disagree with SPH1")

    footer_bytes = body[stream_end:]
    footer_values = FOOTER.unpack(footer_bytes)
    (footer_magic, footer_version, footer_bytes_len, footer_id, transfer_status,
     footer_frames, footer_samples, footer_stream_bytes, footer_stream_crc, footer_crc) = footer_values
    if footer_magic != FOOTER_MAGIC or footer_version != VERSION or footer_bytes_len != FOOTER_BYTES:
        raise EnvelopeError("invalid SPF1 magic, version, or declared length")
    if zlib.crc32(footer_bytes[:-4]) & 0xFFFFFFFF != footer_crc:
        raise EnvelopeError("SPF1 footer CRC mismatch")
    if transfer_status != TRANSFER_COMPLETE:
        raise EnvelopeError("SPF1 marks the export transfer incomplete")
    if (footer_id != expected_id or footer_frames != frame_count or footer_samples != sample_count
            or footer_stream_bytes != stream_bytes or footer_stream_crc != stream_crc32):
        raise EnvelopeError("SPF1 identity/count/CRC does not match SPH1")

    header = SpoolHeader(capture_id, status_flags, frame_count, sample_count, stream_bytes,
                         overflow_count, drop_count, elapsed_us, duration_ms, center_mhz,
                         input_rate_hz, decimation, bits, shift, rate_code, mode, guard_flags,
                         stream_crc32)
    footer = SpoolFooter(footer_id, transfer_status, footer_frames, footer_samples,
                         footer_stream_bytes, footer_stream_crc)
    return DecodedSpool(header, footer, frames, stream)


def encode_fixture(
    frames: list[bytes], *, capture_id: str = "0123456789abcdef0123456789abcdef",
    center_mhz: int = 2412, status_flags: int = STATUS_REQUIRED,
    guard_flags: int = GUARDS_REQUIRED, overflow_count: int = 0, drop_count: int = 0,
    transfer_status: int = TRANSFER_COMPLETE,
    profile: SpoolProfile = PROFILE_125K_45S,
    elapsed_us: int | None = None,
) -> tuple[str, str, str, str, bytes]:
    """Build deterministic valid or deliberately faulty protocol fixtures for host tests."""
    capture = _capture_id(capture_id)
    stream = b"".join(frames)
    parsed = _parse_iqs_stream(stream, profile)
    sample_count = sum(frame.samples for frame in parsed)
    frame_count = len(parsed)
    stream_crc = zlib.crc32(stream) & 0xFFFFFFFF
    header_prefix = HEADER.pack(
        HEADER_MAGIC, VERSION, HEADER_BYTES, capture, status_flags, frame_count, sample_count,
        len(stream), overflow_count, drop_count,
        profile.capture_ms * 1000 if elapsed_us is None else elapsed_us,
        profile.capture_ms, center_mhz, profile.input_rate_hz, profile.decimation,
        profile.bits, profile.shift, profile.rate_code, profile.mode, guard_flags, stream_crc, 0,
    )[:-4]
    header_crc = zlib.crc32(header_prefix) & 0xFFFFFFFF
    header = header_prefix + struct.pack("<I", header_crc)
    footer_prefix = FOOTER.pack(
        FOOTER_MAGIC, VERSION, FOOTER_BYTES, capture, transfer_status, frame_count,
        sample_count, len(stream), stream_crc, 0,
    )[:-4]
    footer_crc = zlib.crc32(footer_prefix) & 0xFFFFFFFF
    footer = footer_prefix + struct.pack("<I", footer_crc)
    id_hex = capture.hex()
    ready = (f"SPOOL READY id={id_hex} frames={frame_count} samples={sample_count} "
             f"bytes={len(stream)} overflow={overflow_count} dropped={drop_count} "
             f"guards={guard_flags} rx_off=1")
    begin = f"SPOOL_EXPORT_BEGIN id={id_hex} header_bytes={HEADER_BYTES}"
    start = f"SPOOL CAPTURE_STARTED id={id_hex}"
    return start, SAFEINFO_LINE, ready, begin, header + stream + footer
