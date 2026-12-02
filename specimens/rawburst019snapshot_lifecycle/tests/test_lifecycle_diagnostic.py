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
        "saved_crc_after_off": PREFIX_CRC,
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
            "tail": (MAX_SAMPLES - COUNT,
                     crc_words([marker ^ i for i in range(COUNT, MAX_SAMPLES)])),
            "guard": (GUARD_WORDS,
                      crc_words([0xCAFE0000 ^ SEQUENCE ^ i
                                 for i in range(GUARD_WORDS)])),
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
    base = {
        "source_pre_words": COUNT,
        "source_pre_mismatches": 0,
        "source_pre_first": 0xFFFFFFFF,
        "source_pre_crc32": PREFIX_CRC,
        "source_post_words": COUNT,
        "source_post_mismatches": 0,
        "source_post_first": 0xFFFFFFFF,
        "source_post_crc32": PREFIX_CRC,
        "saved_crc_before_off": PREFIX_CRC,
        "saved_crc_stable": 1,
        "tail_post_words": MAX_SAMPLES - COUNT,
        "tail_post_mismatches": 0,
        "tail_post_first": 0xFFFFFFFF,
        "tail_post_crc32": fields["life10_tail_crc32"],
        "guard_post_words": GUARD_WORDS,
        "guard_post_mismatches": 0,
        "guard_post_first": 0xFFFFFFFF,
        "guard_post_crc32": fields["life10_guard_crc32"],
    }
    complete = {**base, **fields}
    encoded: list[str] = []
    for key in sorted(complete):
        value = complete[key]
        if (key in {"nonce", "prefill", "saved_crc_before_off", "saved_crc_after_off"} or
                key.endswith("_crc32") or key.endswith("_first")):
            text = f"{value:08X}" if key != "prefill" else f"{value:03X}"
        else:
            text = str(value)
        encoded.append(f"{key}={text}")
    return ("RAW32END " + " ".join(encoded) + "\n").encode("ascii")


def capture_function(source: str) -> str:
    signature = "bool capture(uint16_t count,"
    start = source.index(signature)
    end = source.index("\nuint32_t crc32Byte", start)
    return source[start:end].rstrip()


class LifecycleDiagnosticTests(unittest.TestCase):
    def test_host_gate_passes_independent_10ms_and_100ms_points(self) -> None:
        fields = expected_fields()
        parsed = parse_lifecycle_trailer(trailer_line(fields))
        gate = evaluate_lifecycle_gate(
            parsed, count=COUNT, sequence=SEQUENCE, prefill=PREFILL,
            saved_crc_after_off=PREFIX_CRC,
        )
        self.assertEqual(gate.result, "PASS")
        self.assertEqual(gate.failures, ())
        self.assertIn("does not establish RAW32 sample semantics", gate.scope)

    def test_prefix_tail_and_guard_mismatches_fail_the_delayed_gate(self) -> None:
        mutations = (
            ("life10_prefix_mismatches", 1),
            ("life10_tail_mismatches", 1),
            ("life100_guard_mismatches", 1),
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

    def test_gate_checks_sequence_prefill_saved_crc_and_radio_off_binding(self) -> None:
        for key, value in (("seq", SEQUENCE + 1), ("prefill", 0xA55),
                           ("saved_crc_after_off", PREFIX_CRC ^ 1),
                           ("radio_off", 0)):
            with self.subTest(key=key):
                fields = expected_fields()
                fields[key] = value
                result = evaluate_lifecycle_gate(
                    fields, count=COUNT, sequence=SEQUENCE, prefill=PREFILL,
                    saved_crc_after_off=PREFIX_CRC,
                )
                self.assertEqual(result.result, "FAIL")

    def test_host_gate_rejects_firmware_gate_disagreement_and_wrong_shapes(self) -> None:
        for key, value in (("life100_gate", 0), ("lifecycle_gate", 0),
                           ("life10_tail_words", MAX_SAMPLES - COUNT - 1)):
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

    def test_source_keeps_snapshot1_checks_and_return_gate_unchanged(self) -> None:
        base = (ROOT / "specimens" / "rawburst019snapshot" / "src" / "main.cpp").read_text()
        successor = (SPECIMEN / "src" / "main.cpp").read_text()
        old_snapshot_checks = (
            "lastCapture.sourcePreOff = compareSourcePrefix(count);",
            "lastCapture.savedCrcBeforeOff = savedWordsCrc32(count);",
            "lastCapture.savedCrcAfterOff = savedWordsCrc32(count);",
            "lastCapture.savedCrcStable =",
            "lastCapture.sourcePostOff = compareSourcePrefix(count);",
            "lastCapture.tailPostOff = compareSourceTail(count, marker);",
            "lastCapture.guardPostOff = compareCaptureGuard(sequence);",
            "return lastCapture.error == CaptureError::None && lastCapture.radioOff == 1u;",
        )
        for fragment in old_snapshot_checks:
            with self.subTest(fragment=fragment):
                self.assertEqual(base.count(fragment), successor.count(fragment))
        self.assertIn("captureLifecyclePoint(lastCapture.lifecycle.at10ms", successor)
        self.assertIn("captureLifecyclePoint(lastCapture.lifecycle.at100ms", successor)
        self.assertIn("point.gatePass = onTime && prefixPass && tailPass && guardPass && timingsPass",
                      successor)
        self.assertNotIn("CaptureError::Lifecycle", successor)
        sample_arrays = re.findall(
            r"\b(?:volatile\s+)?uint32_t\s+\w+\s*\[\s*kMaxSamples\s*\]",
            successor,
        )
        self.assertEqual(len(sample_arrays), 2)

        base_capture = capture_function(base)
        successor_capture = capture_function(successor)
        successor_capture = re.sub(
            r"\n  lastCapture\.lifecycle\.at(?:10|100)ms\.(?:sourcePrefix|sourceTail|guard)\.scan\.firstMismatch = UINT32_MAX;",
            "", successor_capture,
        )
        successor_capture = successor_capture.replace(
            "    lastCapture.lifecycle.radioOffReturnMicros = micros();\n", ""
        )
        successor_capture = re.sub(
            r"    captureLifecyclePoint\(lastCapture\.lifecycle\.at10ms,[\s\S]*?"
            r"lastCapture\.lifecycle\.gatePass =[\s\S]*?;\n",
            "", successor_capture,
        )
        self.assertEqual(successor_capture, base_capture)


if __name__ == "__main__":
    unittest.main()
