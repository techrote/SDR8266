from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "rawburst019snapshot"
SOURCE_PATH = SPECIMEN / "src" / "main.cpp"
MAP_PATH = SPECIMEN / "qualification-map.json"
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")


def function_body(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1:index]
    raise AssertionError(f"unterminated C++ function: {signature}")


def source_region(source: str, start_signature: str, end_signature: str) -> str:
    start = source.index(start_signature)
    end = source.index(end_signature, start)
    return source[start:end]


class SnapshotMemoryDiagnosticTests(unittest.TestCase):
    def test_source_scans_bracket_radio_off_after_interrupt_restore(self) -> None:
        body = source_region(SOURCE, "bool capture(uint16_t count,",
                             "uint32_t crc32Byte(uint32_t crc, uint8_t byte)")
        copy_done = body.index("sdr8266_raw_saved_words[i] =")
        interrupts_restored = body.index('"wsr.ps %0')
        source_pre = body.index("lastCapture.sourcePreOff = compareSourcePrefix(count)")
        saved_crc_before = body.index("lastCapture.savedCrcBeforeOff = savedWordsCrc32(count)")
        radio_off = body.rindex("lastCapture.radioOff = radioOff() ? 1u : 0u;")
        verified_gate = body.index("if (lastCapture.radioOff == 1u)", radio_off)
        saved_crc_after = body.index("lastCapture.savedCrcAfterOff = savedWordsCrc32(count)",
                                     verified_gate)
        source_post = body.index("lastCapture.sourcePostOff = compareSourcePrefix(count)",
                                 verified_gate)
        tail_post = body.index("lastCapture.tailPostOff = compareSourceTail(count, marker)",
                               verified_gate)
        guard_post = body.index("lastCapture.guardPostOff = compareCaptureGuard(sequence)",
                                verified_gate)

        self.assertLess(copy_done, interrupts_restored)
        self.assertLess(interrupts_restored, source_pre)
        self.assertLess(source_pre, saved_crc_before)
        self.assertLess(saved_crc_before, radio_off)
        self.assertLess(radio_off, verified_gate)
        self.assertLess(verified_gate, saved_crc_after)
        self.assertLess(saved_crc_after, source_post)
        self.assertLess(source_post, tail_post)
        self.assertLess(tail_post, guard_post)
        prefix_scan = source_region(
            SOURCE, "MemoryScan compareSourcePrefix(uint16_t count) {",
            "MemoryScan compareSourceTail(uint16_t count, uint32_t marker) {")
        self.assertIn("readReg(kCaptureBase + i * sizeof(uint32_t))", prefix_scan)
        self.assertIn("return lastCapture.error == CaptureError::None && lastCapture.radioOff == 1u;",
                      body)

    def test_source_mismatch_remains_descriptive_and_does_not_block_payload(self) -> None:
        capture = source_region(SOURCE, "bool capture(uint16_t count,",
                                "uint32_t crc32Byte(uint32_t crc, uint8_t byte)")
        return_expression = capture[capture.rindex("return lastCapture.error"):]
        self.assertNotIn("sourcePreOff", return_expression)
        self.assertNotIn("sourcePostOff", return_expression)
        self.assertNotIn("savedCrcStable", return_expression)

        prepare_go = function_body(SOURCE, "void handleRaw32PrepareGo(char *arguments)")
        capture_call = prepare_go.index("if (!capture(selected.count")
        payload_call = prepare_go.index("if (!sendRaw32(selected.count))")
        trailer = prepare_go.index('"RAW32END seq=')
        self.assertLess(capture_call, payload_call)
        self.assertLess(payload_call, trailer)

    def test_raw32_end_serializes_each_diagnostic_after_payload(self) -> None:
        printer = function_body(SOURCE, "void printSnapshotDiagnostics()")
        fields = (
            "source_pre_words=", "source_pre_mismatches=", "source_pre_first=",
            "source_pre_crc32=", "source_post_words=", "source_post_mismatches=",
            "source_post_first=", "source_post_crc32=", "saved_crc_before_off=",
            "saved_crc_after_off=", "saved_crc_stable=", "tail_post_words=",
            "tail_post_mismatches=", "tail_post_first=", "tail_post_crc32=",
            "guard_post_words=", "guard_post_mismatches=", "guard_post_first=",
            "guard_post_crc32=",
        )
        for field in fields:
            with self.subTest(field=field):
                self.assertIn(field, printer)
        format_text = "".join(re.findall(r'"([^"]*)"', printer.split(",\n      ", 1)[0]))
        format_count = len(re.findall(r"%0?\d*l[udX]", format_text))
        argument_count = printer.count("static_cast<unsigned long>(lastCapture.")
        self.assertEqual(format_count, len(fields))
        self.assertEqual(argument_count, len(fields))

        prepare_go = function_body(SOURCE, "void handleRaw32PrepareGo(char *arguments)")
        self.assertLess(prepare_go.index("sendRaw32(selected.count)"),
                        prepare_go.index('"RAW32END seq='))
        self.assertLess(prepare_go.index('"RAW32END seq='),
                        prepare_go.index("printSnapshotDiagnostics();"))
        self.assertLess(prepare_go.index("printSnapshotDiagnostics();"),
                        prepare_go.index("Serial.println();", prepare_go.index('"RAW32END seq=')))

        command_handler = function_body(SOURCE, "void handleCommand(char *line)")
        self.assertLess(command_handler.index("sendRaw32(static_cast<uint16_t>(count))"),
                        command_handler.index('"RAW32END seq='))
        self.assertEqual(2, SOURCE.count("printSnapshotDiagnostics();"))

    def test_no_additional_sample_sized_array_is_declared(self) -> None:
        arrays = re.findall(
            r"\b(?:volatile\s+)?uint32_t\s+(\w+)\s*\[\s*kMaxSamples\s*\]",
            SOURCE,
        )
        self.assertCountEqual(arrays, ["samples", "sdr8266_raw_saved_words"])
        self.assertIn("uint8_t block[64]", SOURCE)

    def test_source_map_gate_and_qualified_map_keep_arrays_disjoint(self) -> None:
        memory_map = function_body(SOURCE, "bool memoryMapSafe()")
        for check in (
            "bssStart >= kCaptureBase + kStorageBytes",
            "savedStart >= bssStart",
            "savedEnd <= bssEnd",
        ):
            with self.subTest(check=check):
                self.assertIn(check, memory_map)

        self.assertTrue(MAP_PATH.is_file(), "run the linked map qualifier before this test")
        receipt = json.loads(MAP_PATH.read_text(encoding="utf-8"))
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["capture_base"], "0x3FFE8000")
        self.assertEqual(receipt["capture_bytes"], 8192)
        self.assertTrue(receipt["checks"]["saved_copy_within_bss"])
        self.assertTrue(receipt["checks"]["bss_starts_after_capture_and_guard"])
        symbols = receipt["symbols"]
        saved_start = int(symbols["sdr8266_raw_saved_words"], 16)
        saved_end = int(symbols["saved_end_exclusive"], 16)
        bss_start = int(symbols["_bss_start"], 16)
        bss_end = int(symbols["_bss_end"], 16)
        self.assertGreaterEqual(saved_start, bss_start)
        self.assertLessEqual(saved_end, bss_end)
        self.assertGreaterEqual(saved_start, 0x3FFE8000 + 8192 + 64)


if __name__ == "__main__":
    unittest.main()
