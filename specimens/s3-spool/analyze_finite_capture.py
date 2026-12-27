#!/usr/bin/env python3
"""Receipt-check and analyze one finite source-off S3 PSRAM spool capture."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SPOOL_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SPOOL_ROOT / "host"))
sys.path.insert(0, str(SPOOL_ROOT))
import envelope as ENV  # noqa: E402
import analyze_iqs_samples as SAMPLE  # noqa: E402


IQS_HEADER = struct.Struct("<4sIQHBBHBB")
ATTEMPT_SCHEMA = "s3-spool-finite-physical-attempt/1"


class CaptureAnalysisError(RuntimeError):
    """Input evidence does not prove the declared finite capture."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CaptureAnalysisError(f"cannot read receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise CaptureAnalysisError(f"receipt is not a JSON object: {path}")
    return value


def verified_file(directory: Path, metadata: dict[str, Any], label: str) -> bytes:
    name = metadata.get("name")
    expected_size = metadata.get("bytes")
    expected_sha = metadata.get("sha256")
    if (not isinstance(name, str) or not name or Path(name).name != name
            or type(expected_size) is not int or not isinstance(expected_sha, str)):
        raise CaptureAnalysisError(f"{label} metadata is malformed")
    path = directory / name
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise CaptureAnalysisError(f"cannot read {label}: {path}: {exc}") from exc
    if len(data) != expected_size or sha256(data) != expected_sha.upper():
        raise CaptureAnalysisError(f"{label} byte count or SHA-256 does not match its receipt")
    return data


def decode_samples(frames: tuple[ENV.IQSFrame, ...], profile: ENV.SpoolProfile) -> list[complex]:
    samples: list[complex] = []
    expected_index = 0
    for expected_sequence, frame in enumerate(frames):
        if (frame.sequence != expected_sequence or frame.sample_index != expected_index
                or frame.bits != profile.bits or frame.flags != 0
                or frame.decimation != profile.decimation or frame.shift != profile.shift):
            raise CaptureAnalysisError("IQS1 frame sequence, index or selected profile is invalid")
        raw = frame.raw
        values = IQS_HEADER.unpack_from(raw)
        magic, sequence, index, count, bits, flags, decimation, _gain, shift = values
        if (magic != b"IQS1" or sequence != frame.sequence or index != frame.sample_index
                or count != frame.samples or bits != profile.bits or flags != 0
                or decimation != profile.decimation or shift != profile.shift
                or len(raw) != IQS_HEADER.size + 2 * count + 4):
            raise CaptureAnalysisError("IQS1 bytes disagree with the receipt-validated frame")
        payload = raw[IQS_HEADER.size:IQS_HEADER.size + 2 * count]
        samples.extend(complex(SAMPLE.signed_i8(payload[i]), SAMPLE.signed_i8(payload[i + 1]))
                       for i in range(0, len(payload), 2))
        expected_index += count
    if not samples:
        raise CaptureAnalysisError("capture contains no complex samples")
    return samples


def relative_evidence_path(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise CaptureAnalysisError(f"physical attempt lacks {label} path")
    path = (ROOT / value).resolve()
    if ROOT.resolve() not in path.parents:
        raise CaptureAnalysisError(f"{label} path escapes the repository")
    return path


def is_app_offset(value: Any) -> bool:
    """Accept the flash helper's serialized hex form and older integer receipts."""
    return value in (65536, "0x10000", "0X10000")


def candidate_image_path(candidate: dict[str, Any]) -> Path:
    specimen = candidate.get("specimen", "s3-spool")
    artifact = candidate.get("artifact")
    if (not isinstance(specimen, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", specimen)
            or not isinstance(artifact, str) or not artifact or "/" in artifact or "\\" in artifact):
        raise CaptureAnalysisError("candidate build receipt has an invalid specimen or artifact path")
    specimen_path = ROOT / "specimens" / specimen / "artifacts" / artifact
    if not specimen_path.is_file() and re.fullmatch(r"s3-spool-gdma-rx-[0-9]+(?:\.[0-9]+)*", specimen):
        # Versioned GDMA build receipts live beside their images under the shared specimen directory.
        specimen_path = ROOT / "specimens" / "s3-spool-gdma-rx" / "artifacts" / artifact
    return relative_evidence_path(specimen_path.relative_to(ROOT).as_posix(), "candidate image")


def validate_gdma_capture_receipt(candidate: dict[str, Any], capture: dict[str, Any]) -> None:
    capability = "RX_IQS_SPOOL_GDMA_V1"
    candidate_is_gdma = candidate.get("path_capability") == capability
    if not candidate_is_gdma:
        if capture.get("spool_path") == "gdma":
            raise CaptureAnalysisError("capture claims GDMA without a matching candidate build capability")
        return
    if capture.get("spool_path") != "gdma":
        raise CaptureAnalysisError("GDMA candidate was not captured through the GDMA spool path")
    caps_line = capture.get("caps_reply")
    if not isinstance(caps_line, str) or capability not in caps_line.split():
        raise CaptureAnalysisError("capture firmware did not advertise the GDMA spool capability")
    path_line = capture.get("spool_path_line")
    if not isinstance(path_line, str) or not path_line.startswith("SPOOL PATH "):
        raise CaptureAnalysisError("GDMA capture lacks its path metrics receipt")
    fields = dict(token.split("=", 1) for token in path_line.split()[2:] if "=" in token)
    if fields.get("mode") != "gdma":
        raise CaptureAnalysisError("capture path metrics do not confirm GDMA mode")
    queue_slots = candidate.get("gdma_queue_slots", 3)
    if not isinstance(queue_slots, int) or not 1 <= queue_slots <= 3:
        raise CaptureAnalysisError("candidate build receipt has an invalid GDMA queue size")
    try:
        metrics = {key: int(fields[key]) for key in (
            "batches", "live_batches", "dma_max_cycles", "live_max_cycles", "dma_failures",
            "queue_hwm", "cpu_tail_bytes")}
    except (KeyError, ValueError) as exc:
        raise CaptureAnalysisError("GDMA path metrics are missing or malformed") from exc
    if (metrics["batches"] <= 0 or metrics["live_batches"] <= 0
            or metrics["live_batches"] > metrics["batches"]
            or not 0 <= metrics["dma_max_cycles"] <= 160_000
            or not 0 <= metrics["live_max_cycles"] <= 160_000
            or metrics["dma_failures"] != 0 or not 1 <= metrics["queue_hwm"] <= queue_slots
            or not 0 <= metrics["cpu_tail_bytes"] < 8_416):
        raise CaptureAnalysisError("GDMA path metrics are outside the admitted bounds")


def analyze(attempt_dir: Path, fft_size: int = 2048) -> dict[str, Any]:
    attempt_dir = attempt_dir.resolve()
    attempt = load_json(attempt_dir / "physical-receipt.json")
    if (attempt.get("schema") != ATTEMPT_SCHEMA or attempt.get("result") != "PASS"
            or attempt.get("capture_profile") != ENV.PROFILE_250K_2S.name
            or attempt.get("source_transmitter") != "NOT-RUN"
            or attempt.get("radio_transmission") != "NOT-RUN; no TX commands issued"):
        raise CaptureAnalysisError("physical attempt does not prove a passing source-off 250k/2s run")
    board_id = attempt.get("board_id")
    if board_id not in ("S3-A", "S3-B"):
        raise CaptureAnalysisError("physical attempt board identity is not enrolled")
    files = attempt.get("evidence_files")
    if not isinstance(files, dict):
        raise CaptureAnalysisError("physical attempt lacks its evidence-file map")

    candidate_copy = attempt_dir / files.get("candidate_build", "")
    candidate_bytes = candidate_copy.read_bytes()
    if sha256(candidate_bytes) != attempt.get("candidate_build_receipt_sha256"):
        raise CaptureAnalysisError("copied candidate build receipt hash mismatch")
    candidate = load_json(candidate_copy)
    candidate_image = candidate_image_path(candidate)
    image_data = candidate_image.read_bytes()
    candidate_sha = sha256(image_data)
    if (candidate.get("schema") != "s3-psram-spool-build/1"
            or candidate.get("capture_profile") != ENV.PROFILE_250K_2S.name
            or candidate.get("sha256") != candidate_sha
            or candidate_sha != attempt.get("candidate_image_sha256")):
        raise CaptureAnalysisError("candidate image/build identity does not match the attempt receipt")

    preflight = load_json(attempt_dir / files.get("preflight", ""))
    install = load_json(attempt_dir / files.get("candidate_install", ""))
    restore = load_json(attempt_dir / files.get("restore", ""))
    final = load_json(attempt_dir / files.get("final_preflight", ""))
    baseline_sha = attempt.get("baseline_image_sha256")
    if (preflight.get("result") != "PASS_PREFLIGHT" or preflight.get("board_id") != board_id
            or preflight.get("pre_flash_capability_mode") != "baseline"
            or preflight.get("pre_flash_status_verified") is not True):
        raise CaptureAnalysisError("radio-off baseline preflight did not pass before the flash")
    if (install.get("result") != "PASS" or install.get("board_id") != board_id
            or install.get("image_sha256") != candidate_sha or not is_app_offset(install.get("app_offset"))
            or install.get("app_write_verified") is not True
            or install.get("post_flash_status_verified") is not True
            or install.get("bootloader_partition_nvs_otp_writes") is not False):
        raise CaptureAnalysisError("candidate installation receipt is not a verified app-only write")
    if (restore.get("result") != "PASS" or restore.get("board_id") != board_id
            or restore.get("image_sha256") != baseline_sha or not is_app_offset(restore.get("app_offset"))
            or restore.get("app_write_verified") is not True):
        raise CaptureAnalysisError("qualified baseline restoration did not pass")
    if (final.get("result") != "PASS_PREFLIGHT" or final.get("board_id") != board_id
            or final.get("pre_flash_status_verified") is not True
            or final.get("pre_flash_capability_mode") != "baseline"):
        raise CaptureAnalysisError("final baseline radio-off preflight did not pass")

    capture_dir = attempt_dir / "capture"
    capture = load_json(capture_dir / "receipt.json")
    if (capture.get("schema") != "s3-psram-spool-capture/1" or capture.get("result") != "PASS"
            or capture.get("board_id") != board_id or capture.get("capture_profile") != ENV.PROFILE_250K_2S.name
            or capture.get("candidate_sha256") != candidate_sha
            or capture.get("candidate_build_receipt_sha256") != sha256(candidate_bytes)
            or capture.get("radio_state") != "verified off after capture and discard"
            or capture.get("after_capture_safeinfo") != ENV.SAFEINFO_LINE
            or capture.get("final_safeinfo") != ENV.SAFEINFO_LINE):
        raise CaptureAnalysisError("capture receipt does not bind to this candidate, board and safe state")
    validate_gdma_capture_receipt(candidate, capture)
    if any(line.startswith("TX ") for line in capture.get("serial_transcript", [])):
        raise CaptureAnalysisError("transcript contains a TX command")
    start_line = next((line for line in capture.get("capture_lines", [])
                       if line.startswith("SPOOL CAPTURE_STARTED ")), None)
    begin_line = next((line for line in capture.get("serial_transcript", [])
                       if line.startswith("SPOOL_EXPORT_BEGIN ")), None)
    ready_line = capture.get("readiness_line")
    if not start_line or not begin_line or not ready_line:
        raise CaptureAnalysisError("capture receipt is missing its export handshake")
    spool = verified_file(capture_dir, capture.get("spool_file", {}), "SPH1 spool export")
    iqs = verified_file(capture_dir, capture.get("iqs_file", {}), "IQS1 sample stream")
    decoded = ENV.decode_export(
        start_line=start_line, safeinfo_line=capture["after_capture_safeinfo"],
        readiness_line=ready_line, begin_line=begin_line, body=spool,
        expected_capture_id=capture.get("capture_id", ""), profile=ENV.PROFILE_250K_2S,
    )
    if decoded.raw_iqs_stream != iqs:
        raise CaptureAnalysisError("standalone IQS1 sample file differs from the validated spool")
    capture_metrics = capture.get("capture", {})
    if (decoded.header.sample_count != capture_metrics.get("complex_samples")
            or decoded.header.frame_count != capture_metrics.get("frames")
            or decoded.header.elapsed_us != capture_metrics.get("duration_us")
            or capture_metrics.get("nominal_output_rate_hz") != ENV.PROFILE_250K_2S.output_rate_hz
            or abs(decoded.header.sample_count - ENV.PROFILE_250K_2S.expected_samples)
            > ENV.PROFILE_250K_2S.sample_tolerance):
        raise CaptureAnalysisError("capture receipt counts/profile disagree with the validated IQS1 data")
    samples = decode_samples(decoded.frames, ENV.PROFILE_250K_2S)
    metrics = SAMPLE.summarize_samples(samples, ENV.PROFILE_250K_2S.output_rate_hz, fft_size)

    return {
        "schema": "s3-spool-single-capture-analysis/1",
        "disposition": "PASS — receipt-checked offline analysis of one finite 250k/2s source-off capture",
        "attempt_receipt_sha256": sha256((attempt_dir / "physical-receipt.json").read_bytes()),
        "board_id": board_id,
        "capture_id": capture.get("capture_id"),
        "capture_profile": ENV.PROFILE_250K_2S.name,
        "candidate_firmware_sha256": candidate_sha,
        "baseline_firmware_sha256": baseline_sha,
        "configured_input_rate_hz": ENV.PROFILE_250K_2S.input_rate_hz,
        "decimation": ENV.PROFILE_250K_2S.decimation,
        "configured_complex_sample_rate_hz": ENV.PROFILE_250K_2S.output_rate_hz,
        "sample_representation": "signed 8-bit interleaved I then Q; two's-complement LSBs",
        "capture": {
            "complex_samples": decoded.header.sample_count,
            "frames": decoded.header.frame_count,
            "duration_us": decoded.header.elapsed_us,
            "center_mhz": decoded.header.center_mhz,
            "iqs_sha256": sha256(iqs),
            "spool_sha256": sha256(spool),
            "stream_bytes": len(iqs),
            "drops": decoded.header.drop_count,
            "overflows": decoded.header.overflow_count,
            "guard_flags": decoded.header.guard_flags,
        },
        "metrics": metrics,
        "scope": [
            "finite physical source-off capture with hash-checked IQS1 and SPH1/SPF1 receipts",
            "250,000 complex pairs/s is configured 16 MHz input divided by 64, not an independently calibrated clock",
            "ambient digital code statistics do not identify an RF signal or estimate calibrated RF amplitude, sensitivity, ENOB or mismatch",
            "radio-off was verified after capture, after discard, after baseline restoration and at final preflight",
            "this one capture is not continuous streaming, matched-source comparison or a reliability qualification",
        ],
    }


def write_outputs(result: dict[str, Any], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "single-capture-analysis.json"
    markdown_path = output_dir / "single-capture-analysis.md"
    csv_path = output_dir / "spectrum.csv"
    for path in (json_path, markdown_path, csv_path):
        if path.exists():
            raise CaptureAnalysisError(f"refusing to overwrite analysis output: {path}")
    json_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    capture = result["capture"]
    comp = result["metrics"]["components"]
    lines = [
        "# Single finite S3 IQS1 capture analysis", "",
        f"- Disposition: **{result['disposition']}**",
        f"- Board: `{result['board_id']}`; capture ID `{result['capture_id']}`",
        f"- Profile: `{result['capture_profile']}`; configured rate {result['configured_complex_sample_rate_hz']:,} complex pairs/s",
        f"- Samples: {capture['complex_samples']:,} in {capture['duration_us'] / 1_000_000:.6f} s; frames: {capture['frames']:,}",
        f"- Firmware SHA-256: `{result['candidate_firmware_sha256']}`",
        f"- IQS1 SHA-256: `{capture['iqs_sha256']}`",
        "", "## Digital sample statistics", "",
        "| I mean | Q mean | I AC RMS | Q AC RMS | Complex AC RMS | Rail pairs | Occupied I/Q codes |",
        "|---:|---:|---:|---:|---:|---:|---:|",
        f"| {comp['i_mean_lsb']:.4f} | {comp['q_mean_lsb']:.4f} | {comp['i_rms_ac_lsb']:.4f} | "
        f"{comp['q_rms_ac_lsb']:.4f} | {comp['complex_rms_ac_lsb']:.4f} | "
        f"{comp['rail_pair_count']:,} ({100*comp['rail_pair_fraction']:.6f}%) | "
        f"{comp['i_occupied_codes']}/{comp['q_occupied_codes']} |",
        "", "## Strongest non-DC bins", "",
        "| Offset (Hz) | dBFS/bin | Power (LSB²/bin) |", "|---:|---:|---:|",
    ]
    for peak in result["metrics"]["spectrum"]["top_peaks"]:
        lines.append(f"| {peak['frequency_hz']:.3f} | {peak['power_dbfs_per_bin']:.3f} | {peak['power_lsb2_per_bin']:.6g} |")
    lines.extend(["", "## Scope", "", *[f"- {claim}" for claim in result["scope"]],
                  "", "Values describe these recorded signed-byte codes. dBFS/bin is a digital normalization, not dBm."])
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("frequency_hz", "power_lsb2_per_bin", "power_dbfs_per_bin"))
        writer.writeheader()
        for row in result["metrics"]["spectrum"]["bins_frequency_ordered"]:
            writer.writerow({key: f"{row[key]:.12g}" for key in writer.fieldnames})
    return [json_path, markdown_path, csv_path]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt-dir", type=Path, required=True,
                        help="physical attempt directory containing physical-receipt.json")
    parser.add_argument("--output-dir", type=Path,
                        help="new output directory (default: ATTEMPT_DIR/sample-analysis)")
    parser.add_argument("--fft-size", type=int, default=2048)
    args = parser.parse_args(argv)
    try:
        result = analyze(args.attempt_dir, args.fft_size)
        output = args.output_dir or args.attempt_dir / "sample-analysis"
        for path in write_outputs(result, output.resolve()):
            print(path)
    except (CaptureAnalysisError, OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
