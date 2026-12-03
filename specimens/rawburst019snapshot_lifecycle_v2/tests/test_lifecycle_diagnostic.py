from __future__ import annotations

from pathlib import Path
import re
import sys
import unittest
import zlib

SPECIMEN = Path(__file__).resolve().parents[1]
ROOT = SPECIMEN.parents[1]
sys.path.insert(0, str(SPECIMEN))

from lifecycle_gate import (  # noqa: E402
    GUARD_WORDS,
    LifecycleProtocolError,
    MAX_SAMPLES,
    POINTS,
    SCAN_DURATION_MAX_US,
    START_LATENESS_MAX_US,
    POINT_DURATION_MAX_US,
    evaluate_lifecycle_gate,
    parse_lifecycle_trailer,
)


COUNT = 1024
SEQUENCE = 17
PREFILL = 0x5AA
PREFIX_CRC = 0x13579BDF


def crc_words(words: list[int]) -> int:
    crc = 0
    for word in words:
        crc = zlib.crc32((word & 0xFFFFFFFF).to_bytes(4, "little"), crc)
    return crc & 0xFFFFFFFF


def expected_fields() -> dict[str, int]:
    marker = ((PREFILL & 0x0FFF) << 20) | (
        0x00050000 ^ ((SEQUENCE & 0x0FFF) << 4)
    )
    tail_crc = crc_words([marker ^ i for i in range(COUNT, MAX_SAMPLES)])
    guard_crc = crc_words([0xCAFE0000 ^ SEQUENCE ^ i for i in range(GUARD_WORDS)])
    expected = {
        "seq": SEQUENCE,
        "nonce": 0xA1B2C3D4,
        "changed": COUNT,
        "outside": 0,
        "guard": 0,
        "radio_off": 1,
        "prefill": PREFILL,
        "prefill_words": MAX_SAMPLES,
        "prefill_mismatches": 0,
        "prefill_crc32": crc_words([marker ^ i for i in range(MAX_SAMPLES)]),
        "source_pre_words": COUNT,
        "source_pre_mismatches": 0,
        "source_pre_first": 0xFFFFFFFF,
        "source_pre_crc32": PREFIX_CRC,
        "source_post_words": COUNT,
        "source_post_mismatches": 0,
        "source_post_first": 0xFFFFFFFF,
        "source_post_crc32": PREFIX_CRC,
        "saved_crc_before_off": PREFIX_CRC,
        "saved_crc_after_off": PREFIX_CRC,
        "saved_crc_stable": 1,
        "tail_post_words": MAX_SAMPLES - COUNT,
        "tail_post_mismatches": 0,
        "tail_post_first": 0xFFFFFFFF,
        "tail_post_crc32": tail_crc,
        "guard_post_words": GUARD_WORDS,
        "guard_post_mismatches": 0,
        "guard_post_first": 0xFFFFFFFF,
        "guard_post_crc32": guard_crc,
        "lifecycle_off_return_uptime_us": 0x23456789,
        "lifecycle_gate": 1,
    }
    for point, target in POINTS.items():
        start = target + 100
        expected[f"{point}_target_us"] = target
        expected[f"{point}_start_us"] = start
        expected[f"{point}_end_us"] = start + 160
        expected[f"{point}_gate"] = 1
        scans = {
            "prefix": (COUNT, PREFIX_CRC),
            "tail": (MAX_SAMPLES - COUNT, tail_crc),
            "guard": (GUARD_WORDS, guard_crc),
        }
        scan_start = start + 10
        for kind, (words, checksum) in scans.items():
            prefix = f"{point}_{kind}_"
            expected[prefix + "start_us"] = scan_start
            expected[prefix + "end_us"] = scan_start + 40
            expected[prefix + "words"] = words
            expected[prefix + "mismatches"] = 0
            expected[prefix + "first"] = 0xFFFFFFFF
            expected[prefix + "crc32"] = checksum
            scan_start += 50
    return expected


def trailer_line(fields: dict[str, int]) -> bytes:
    encoded: list[str] = []
    for key in sorted(fields):
        value = fields[key]
        if (key in {"nonce", "prefill", "saved_crc_before_off", "saved_crc_after_off"} or
                key.endswith("_crc32") or key.endswith("_first")):
            text = f"{value:08X}" if key != "prefill" else f"{value:03X}"
        else:
            text = str(value)
        encoded.append(f"{key}={text}")
    return ("RAW32END " + " ".join(encoded) + "\n").encode("ascii")


def function_body(source: str, signature: str, next_signature: str) -> str:
    start = source.index(signature)
    end = source.index(next_signature, start)
    return source[start:end]


class LifecycleDiagnosticTests(unittest.TestCase):
    def test_host_gate_accepts_fixed_10ms_and_100ms_points(self) -> None:
        parsed = parse_lifecycle_trailer(trailer_line(expected_fields()))
        gate = evaluate_lifecycle_gate(
            parsed, count=COUNT, sequence=SEQUENCE, prefill=PREFILL,
            saved_crc_after_off=PREFIX_CRC,
        )
        self.assertEqual(gate.result, "PASS")
        self.assertEqual(gate.failures, ())
        self.assertIn("does not establish RAW32 sample semantics", gate.scope)

    def test_stability_binding_is_required_when_10ms_precedes_post_off_scans(self) -> None:
        for key, value in (("saved_crc_stable", 0),
                           ("saved_crc_before_off", PREFIX_CRC ^ 1)):
            with self.subTest(key=key):
                fields = expected_fields()
                fields[key] = value
                result = evaluate_lifecycle_gate(
                    fields, count=COUNT, sequence=SEQUENCE, prefill=PREFILL,
                    saved_crc_after_off=PREFIX_CRC,
                )
                self.assertEqual(result.result, "FAIL")
                self.assertIn("saved_crc_stability_failed", result.failures)

    def test_prefix_tail_and_guard_mismatches_fail_the_delayed_gate(self) -> None:
        for key, value in (("life10_prefix_mismatches", 1),
                           ("life10_tail_mismatches", 1),
                           ("life100_guard_mismatches", 1)):
            with self.subTest(key=key):
                fields = expected_fields()
                fields[key] = value
                result = evaluate_lifecycle_gate(
                    fields, count=COUNT, sequence=SEQUENCE, prefill=PREFILL,
                    saved_crc_after_off=PREFIX_CRC,
                )
                self.assertEqual(result.result, "FAIL")
                self.assertIn("scan_failed", " ".join(result.failures))

    def test_early_late_or_overlong_points_fail_fixed_timing_gate(self) -> None:
        mutations = (
            ("life10_start_us", 9_999),
            ("life100_start_us", 102_501),
            ("life10_end_us", 20_101),
            ("life100_prefix_end_us", 107_000),
        )
        for key, value in mutations:
            with self.subTest(key=key):
                fields = expected_fields()
                fields[key] = value
                result = evaluate_lifecycle_gate(
                    fields, count=COUNT, sequence=SEQUENCE, prefill=PREFILL,
                    saved_crc_after_off=PREFIX_CRC,
                )
                self.assertEqual(result.result, "FAIL")

    def test_binding_and_firmware_gate_disagreements_fail(self) -> None:
        mutations = (
            ("seq", SEQUENCE + 1),
            ("prefill", 0xA55),
            ("saved_crc_after_off", PREFIX_CRC ^ 1),
            ("radio_off", 0),
            ("life100_gate", 0),
            ("lifecycle_gate", 0),
            ("life10_tail_words", MAX_SAMPLES - COUNT - 1),
        )
        for key, value in mutations:
            with self.subTest(key=key):
                fields = expected_fields()
                fields[key] = value
                result = evaluate_lifecycle_gate(
                    fields, count=COUNT, sequence=SEQUENCE, prefill=PREFILL,
                    saved_crc_after_off=PREFIX_CRC,
                )
                self.assertEqual(result.result, "FAIL")

    def test_trailer_parser_rejects_duplicate_unknown_and_missing_fields(self) -> None:
        valid = trailer_line(expected_fields()).decode("ascii").rstrip("\n")
        with self.assertRaisesRegex(LifecycleProtocolError, "duplicate"):
            parse_lifecycle_trailer(valid + " lifecycle_gate=1")
        with self.assertRaisesRegex(LifecycleProtocolError, "unexpected"):
            parse_lifecycle_trailer(valid + " payload_iq=1")
        with self.assertRaisesRegex(LifecycleProtocolError, "missing lifecycle"):
            parse_lifecycle_trailer("RAW32END seq=17")

    def test_fixed_timing_limits_remain_unchanged_in_firmware_and_host_gate(self) -> None:
        source = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        self.assertEqual(START_LATENESS_MAX_US, 2_500)
        self.assertEqual(POINT_DURATION_MAX_US, 10_000)
        self.assertEqual(SCAN_DURATION_MAX_US, 5_000)
        self.assertIn("kLifecycleStartLatenessMaxUs = 2500u", source)
        self.assertIn("kLifecyclePointDurationMaxUs = 10000u", source)
        self.assertIn("kLifecycleScanDurationMaxUs = 5000u", source)

    def test_10ms_checkpoint_precedes_baseline_scans_and_100ms_follows(self) -> None:
        source = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        start = source.index("lastCapture.lifecycle.radioOffReturnMicros = micros();")
        end = source.index("lastCapture.lifecycle.gatePass =", start)
        block = source[start:end]
        positions = (
            block.index("captureLifecyclePoint(lastCapture.lifecycle.at10ms"),
            block.index("lastCapture.savedCrcAfterOff = savedWordsCrc32(count);"),
            block.index("lastCapture.sourcePostOff = compareSourcePrefix(count);"),
            block.index("lastCapture.tailPostOff = compareSourceTail(count, marker);"),
            block.index("lastCapture.guardPostOff = compareCaptureGuard(sequence);"),
            block.index("captureLifecyclePoint(lastCapture.lifecycle.at100ms"),
        )
        self.assertEqual(positions, tuple(sorted(positions)))
        self.assertIn("lastCapture.savedCrcBeforeOff);", block)
        self.assertIn("lastCapture.savedCrcAfterOff);", block)

    def test_scan_paths_keep_full_comparisons_crc_and_guard_coverage(self) -> None:
        source = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        prefix = function_body(source, "MemoryScan compareSourcePrefix(uint16_t count) {",
                               "MemoryScan compareSourceTail(")
        tail = function_body(source, "MemoryScan compareSourceTail(uint16_t count, uint32_t marker) {",
                             "MemoryScan compareCaptureGuard(")
        guard = function_body(source, "MemoryScan compareCaptureGuard(uint32_t sequence) {",
                              "uint32_t expectedSourceTailCrc(")
        for body in (prefix, tail, guard):
            self.assertIn("fenceCaptureScan();", body)
            self.assertIn("readCaptureWord(", body)
            self.assertIn("crc32WordForScan(crc, observed)", body)
            self.assertNotIn("readReg(", body)
        self.assertIn("observed != sdr8266_raw_saved_words[i]", prefix)
        self.assertIn("for (uint32_t i = count; i < kMaxSamples; ++i)", tail)
        self.assertIn("observed != (marker ^ i)", tail)
        self.assertIn("readCaptureWord(kMaxSamples + i)", guard)
        self.assertIn("observed != expected", guard)
        self.assertEqual(source.count("const uint32_t observed = readCaptureWord("), 3)

    def test_nibble_crc_update_matches_standard_reflected_crc32(self) -> None:
        source = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        table_match = re.search(
            r"kCrc32NibbleTable\[16\]\s*=\s*\{([\s\S]*?)\};", source
        )
        self.assertIsNotNone(table_match)
        table = [int(value, 16) for value in re.findall(
            r"0x([0-9a-fA-F]{8})u", table_match.group(1)
        )]
        self.assertEqual(len(table), 16)

        words = [0, 1, 0xFFFFFFFF, 0x12345678, 0xA5C35A7E]
        expected = zlib.crc32(b"".join(word.to_bytes(4, "little") for word in words))
        crc = 0xFFFFFFFF
        for word in words:
            crc ^= word
            for _ in range(8):
                crc = (crc >> 4) ^ table[crc & 0x0F]
        self.assertEqual(crc ^ 0xFFFFFFFF, expected)

    def test_snapshot1_integrity_and_public_capture_result_contract_remain(self) -> None:
        baseline = (ROOT / "specimens" / "rawburst019snapshot" / "src" /
                    "main.cpp").read_text(encoding="utf-8")
        successor = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        unchanged_contracts = (
            "lastCapture.sourcePreOff = compareSourcePrefix(count);",
            "lastCapture.savedCrcBeforeOff = savedWordsCrc32(count);",
            "lastCapture.savedCrcAfterOff = savedWordsCrc32(count);",
            "lastCapture.savedCrcStable =",
            "lastCapture.sourcePostOff = compareSourcePrefix(count);",
            "lastCapture.tailPostOff = compareSourceTail(count, marker);",
            "lastCapture.guardPostOff = compareCaptureGuard(sequence);",
            "return lastCapture.error == CaptureError::None && lastCapture.radioOff == 1u;",
        )
        for fragment in unchanged_contracts:
            with self.subTest(fragment=fragment):
                if fragment == "lastCapture.savedCrcStable =":
                    pattern = r"lastCapture\.savedCrcStable\s*=(?!=)"
                    self.assertEqual(len(re.findall(pattern, baseline)),
                                     len(re.findall(pattern, successor)))
                else:
                    self.assertEqual(baseline.count(fragment), successor.count(fragment))
        self.assertNotIn("CaptureError::Lifecycle", successor)
        self.assertIn("point.gatePass = onTime && prefixPass && tailPass && guardPass && timingsPass",
                      successor)
        self.assertEqual(len(re.findall(
            r"\b(?:volatile\s+)?uint32_t\s+\w+\s*\[\s*kMaxSamples\s*\]",
            successor,
        )), 2)


if __name__ == "__main__":
    unittest.main()
