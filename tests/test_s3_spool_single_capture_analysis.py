from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "specimens" / "s3-spool" / "analyze_finite_capture.py"
SPEC = importlib.util.spec_from_file_location("s3_spool_finite_capture_analysis", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
ANALYSIS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ANALYSIS)

ENV = ANALYSIS.ENV
PROFILE = ENV.PROFILE_250K_2S
CAPTURE_ID = "0123456789abcdef0123456789abcdef"
IQS_HEADER = struct.Struct("<4sIQHBBHBB")
BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def make_stream(sample_count: int = 500_000) -> tuple[bytes, int]:
    stream = bytearray()
    sample_index = 0
    sequence = 0
    while sample_index < sample_count:
        count = min(512, sample_count - sample_index)
        payload = bytes(((sample_index + i * 13) & 0xFF) for i in range(count * 2))
        frame = IQS_HEADER.pack(b"IQS1", sequence, sample_index, count, 8, 0, 64, 73, 7) + payload
        stream.extend(frame)
        stream.extend(struct.pack("<I", zlib.crc32(frame) & 0xFFFFFFFF))
        sample_index += count
        sequence += 1
    return bytes(stream), sequence


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


class SingleFiniteCaptureAnalysisTests(unittest.TestCase):
    def test_candidate_image_path_supports_specimen_artifacts_and_legacy_receipts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old_root = ANALYSIS.ROOT
            ANALYSIS.ROOT = root
            self.addCleanup(setattr, ANALYSIS, "ROOT", old_root)
            for specimen in ("s3-spool", "s3-spool-gdma-rx"):
                image = root / "specimens" / specimen / "artifacts" / "candidate.bin"
                image.parent.mkdir(parents=True)
                image.write_bytes(b"candidate")
                candidate = {"artifact": image.name}
                if specimen != "s3-spool":
                    candidate["specimen"] = specimen
                self.assertEqual(ANALYSIS.candidate_image_path(candidate), image.resolve())
            versioned_image = root / "specimens" / "s3-spool-gdma-rx" / "artifacts" / "candidate-v0.1.3.bin"
            versioned_image.write_bytes(b"candidate-v0.1.3")
            self.assertEqual(
                ANALYSIS.candidate_image_path({
                    "specimen": "s3-spool-gdma-rx-0.1.3",
                    "artifact": versioned_image.name,
                }),
                versioned_image.resolve(),
            )
            with self.assertRaises(ANALYSIS.CaptureAnalysisError):
                ANALYSIS.candidate_image_path({"specimen": "../outside", "artifact": "candidate.bin"})

    def test_gdma_receipt_requires_capability_path_and_bounded_live_metrics(self):
        candidate = {"path_capability": "RX_IQS_SPOOL_GDMA_V1"}
        capture = {
            "spool_path": "gdma",
            "caps_reply": "CAPS SAFEINFO RX_IQS_SPOOL_GDMA_V1",
            "spool_path_line": (
                "SPOOL PATH mode=gdma batches=122 live_batches=120 dma_max_cycles=135555 "
                "live_max_cycles=135552 dma_failures=0 queue_hwm=3 cpu_tail_bytes=2104"
            ),
        }
        ANALYSIS.validate_gdma_capture_receipt(candidate, capture)
        for invalid in (
            {**capture, "spool_path": "cpu"},
            {**capture, "caps_reply": "CAPS SAFEINFO RX_IQS_SPOOL_V1"},
            {**capture, "spool_path_line": capture["spool_path_line"].replace("live_batches=120", "live_batches=0")},
            {**capture, "spool_path_line": capture["spool_path_line"].replace("dma_failures=0", "dma_failures=1")},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ANALYSIS.CaptureAnalysisError):
                ANALYSIS.validate_gdma_capture_receipt(candidate, invalid)
        two_slot_candidate = {**candidate, "gdma_queue_slots": 2}
        with self.assertRaises(ANALYSIS.CaptureAnalysisError):
            ANALYSIS.validate_gdma_capture_receipt(two_slot_candidate, capture)

    def test_profile_250k2s_is_explicit_and_decodes_signed_iq(self):
        payload = bytes((0x80, 0x7F, 0xFF, 0x00, 0x01, 0xFE, 0x55, 0xAA))
        frame_bytes = IQS_HEADER.pack(b"IQS1", 0, 0, 4, 8, 0, 64, 73, 7) + payload
        raw = frame_bytes + struct.pack("<I", zlib.crc32(frame_bytes) & 0xFFFFFFFF)
        frame = ENV.IQSFrame(0, 0, 4, 8, 0, 64, 73, 7, raw)
        samples = ANALYSIS.decode_samples((frame,), PROFILE)
        self.assertEqual(samples, [complex(-128, 127), complex(-1, 0), complex(1, -2), complex(85, -86)])

    def test_synthetic_attempt_receipt_revalidates_full_250k2s_capture_chain(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old_root = ANALYSIS.ROOT
            ANALYSIS.ROOT = root
            self.addCleanup(setattr, ANALYSIS, "ROOT", old_root)

            image_rel = Path("specimens/s3-spool/artifacts/candidate.bin")
            image = root / image_rel
            image.parent.mkdir(parents=True)
            image.write_bytes(b"synthetic-candidate-app-image")
            image_sha = sha256(image.read_bytes())
            candidate = {
                "schema": "s3-psram-spool-build/1",
                "capture_profile": PROFILE.name,
                "artifact": image.name,
                "sha256": image_sha,
            }
            attempt_dir = root / "evidence/attempt01"
            capture_dir = attempt_dir / "capture"
            capture_dir.mkdir(parents=True)
            candidate_copy = attempt_dir / "candidate-build.json"
            write_json(candidate_copy, candidate)
            candidate_hash = sha256(candidate_copy.read_bytes())

            stream, frame_count = make_stream()
            # Build a protocol envelope from the exact generated IQS1 stream.
            expected_id = bytes.fromhex(CAPTURE_ID)
            parsed_frames = ENV._parse_iqs_stream(stream, PROFILE)
            self.assertEqual(len(parsed_frames), frame_count)
            stream_crc = zlib.crc32(stream) & 0xFFFFFFFF
            header_values = [
                ENV.HEADER_MAGIC, ENV.VERSION, ENV.HEADER_BYTES, expected_id,
                ENV.STATUS_REQUIRED, frame_count, PROFILE.expected_samples, len(stream),
                0, 0, 2_000_000, PROFILE.capture_ms, 2412, PROFILE.input_rate_hz,
                PROFILE.decimation, PROFILE.bits, PROFILE.shift, PROFILE.rate_code,
                PROFILE.mode, ENV.GUARDS_REQUIRED, stream_crc, 0,
            ]
            header_prefix = ENV.HEADER.pack(*header_values)[:-4]
            header_values[-1] = zlib.crc32(header_prefix) & 0xFFFFFFFF
            header = ENV.HEADER.pack(*header_values)
            footer_values = [
                ENV.FOOTER_MAGIC, ENV.VERSION, ENV.FOOTER_BYTES, expected_id,
                ENV.TRANSFER_COMPLETE, frame_count, PROFILE.expected_samples,
                len(stream), stream_crc, 0,
            ]
            footer_prefix = ENV.FOOTER.pack(*footer_values)[:-4]
            footer_values[-1] = zlib.crc32(footer_prefix) & 0xFFFFFFFF
            footer = ENV.FOOTER.pack(*footer_values)
            start = f"SPOOL CAPTURE_STARTED id={CAPTURE_ID}"
            begin = f"SPOOL_EXPORT_BEGIN id={CAPTURE_ID} header_bytes={ENV.HEADER_BYTES}"
            ready = (f"SPOOL READY id={CAPTURE_ID} frames={frame_count} samples={PROFILE.expected_samples} "
                     f"bytes={len(stream)} overflow=0 dropped=0 guards={ENV.GUARDS_REQUIRED} rx_off=1")
            body = header + stream + footer
            spool_path = capture_dir / "capture.sph1"
            iqs_path = capture_dir / "capture.iqs"
            spool_path.write_bytes(body)
            iqs_path.write_bytes(stream)

            capture = {
                "schema": "s3-psram-spool-capture/1",
                "result": "PASS",
                "board_id": "S3-B",
                "capture_profile": PROFILE.name,
                "candidate_sha256": image_sha,
                "candidate_build_receipt_sha256": candidate_hash,
                "radio_state": "verified off after capture and discard",
                "after_capture_safeinfo": ENV.SAFEINFO_LINE,
                "final_safeinfo": ENV.SAFEINFO_LINE,
                "capture_id": CAPTURE_ID,
                "capture_lines": [start, "SPOOL CAPTURE_COMPLETE id=" + CAPTURE_ID],
                "serial_transcript": [begin],
                "readiness_line": ready,
                "spool_file": {"name": spool_path.name, "bytes": len(body), "sha256": sha256(body)},
                "iqs_file": {"name": iqs_path.name, "bytes": len(stream), "sha256": sha256(stream)},
                "capture": {
                    "complex_samples": PROFILE.expected_samples,
                    "frames": frame_count,
                    "duration_us": 2_000_000,
                    "center_mhz": 2412,
                    "input_rate_hz": PROFILE.input_rate_hz,
                    "decimation": PROFILE.decimation,
                    "nominal_output_rate_hz": PROFILE.output_rate_hz,
                    "component_bits": PROFILE.bits,
                    "shift": PROFILE.shift,
                    "drop_count": 0,
                    "overflow_count": 0,
                    "guard_flags": ENV.GUARDS_REQUIRED,
                },
            }
            write_json(capture_dir / "receipt.json", capture)

            child = {
                "preflight": {
                    "schema": "s3-app-only-flash/1", "result": "PASS_PREFLIGHT",
                    "board_id": "S3-B", "pre_flash_capability_mode": "baseline",
                    "pre_flash_status_verified": True,
                },
                "candidate_install": {
                    "schema": "s3-app-only-flash/1", "result": "PASS",
                    "board_id": "S3-B", "image_sha256": image_sha,
                    "app_offset": "0x10000", "app_write_verified": True,
                    "post_flash_status_verified": True,
                    "bootloader_partition_nvs_otp_writes": False,
                },
                "restore": {
                    "schema": "s3-app-only-flash/1", "result": "PASS",
                    "board_id": "S3-B", "image_sha256": BASELINE_SHA,
                    "app_offset": "0x10000", "app_write_verified": True,
                },
                "final_preflight": {
                    "schema": "s3-app-only-flash/1", "result": "PASS_PREFLIGHT",
                    "board_id": "S3-B", "pre_flash_status_verified": True,
                    "pre_flash_capability_mode": "baseline",
                },
            }
            for key, value in child.items():
                write_json(attempt_dir / f"{key}.json", value)
            physical = {
                "schema": ANALYSIS.ATTEMPT_SCHEMA,
                "result": "PASS",
                "board_id": "S3-B",
                "capture_profile": PROFILE.name,
                "source_transmitter": "NOT-RUN",
                "radio_transmission": "NOT-RUN; no TX commands issued",
                "baseline_image_sha256": BASELINE_SHA,
                "candidate_image_sha256": image_sha,
                "candidate_build_receipt_sha256": candidate_hash,
                "evidence_files": {
                    "candidate_build": "candidate-build.json",
                    "preflight": "preflight.json",
                    "candidate_install": "candidate_install.json",
                    "capture": "capture/receipt.json",
                    "restore": "restore.json",
                    "final_preflight": "final_preflight.json",
                },
            }
            write_json(attempt_dir / "physical-receipt.json", physical)
            result = ANALYSIS.analyze(attempt_dir)
            self.assertEqual(result["capture"]["complex_samples"], 500_000)
            self.assertEqual(result["configured_complex_sample_rate_hz"], 250_000)
            self.assertEqual(result["capture"]["frames"], 977)


if __name__ == "__main__":
    unittest.main()
