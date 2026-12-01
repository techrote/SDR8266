from __future__ import annotations

import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.raw32_spectrum import analyze_raw32_spectrum  # noqa: E402
from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
    _raw32_prefill_crc32,
)

TOOL = Path(__file__).resolve().parents[1] / "tools" / "analyze_raw32_spectrum.py"


def _signed10(value: int) -> int:
    return value & 0x3FF


class Raw32SpectrumTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "tone.raw32"
        count = 128
        sample = np.arange(count)
        tone = 0.2 * np.exp(2j * np.pi * 7 * sample / count)
        # The RAW32 B component is negated by the reviewed A-jB decoder.
        a = np.rint(tone.real * 512).astype(int)
        b = np.rint(-tone.imag * 512).astype(int)
        words = [((0x5AA << 20) | (_signed10(int(bv)) << 10) |
                  _signed10(int(av))) for av, bv in zip(a, b)]
        payload = b"".join(struct.pack("<I", word) for word in words)
        self.path.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest().upper()
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        self.receipt_path = Path(f"{self.path}.capture.json")
        self.receipt = {
            "result": "PASS",
            "encoding": RAW32_ENCODING,
            "complex_convention": CAP20_CONVENTION,
            "normalization": RAW32_NORMALIZATION,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "sample_count": count,
            "payload_bytes": len(payload),
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
            "payload_crc32_algorithm": "CRC-32/ISO-HDLC over all four little-endian bytes per sample word",
            "payload_sha256": digest,
            "radio_state_after_capture": "off",
            "continuity_status": "finite snapshot; sample clock unmeasured",
            "capture_sequence": 3,
            "received_sample_count": count,
            "capture_end_checks": {
                "changed": count, "outside": 0, "guard": 0, "radio_off": 1,
            },
            "device": {
                "firmware": "sdr8266-rawburst", "version": "0.1.7",
                "chip": "ESP8266EX", "cpu_mhz": 80,
                "flash_bytes": 4_194_304, "capture_map_safe": True,
                "raw32_capable": True, "raw32_encoding": RAW32_ENCODING,
            },
            "claim_class": "PHYSICAL-FINITE-RAWBURST",
        }
        self._write_receipt()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_receipt(self) -> None:
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")

    def test_reports_hann_complex_tone_in_cycles_per_sample_without_using_receipt_rate(self) -> None:
        report = analyze_raw32_spectrum(self.path)
        transform = report["transform"]
        bins = transform["bins"]
        peak = max(bins, key=lambda row: row["magnitude_normalized_code"])

        self.assertEqual(report["scientific_disposition"], "DESCRIPTIVE_ONLY")
        self.assertEqual(report["input"]["sample_rate_hz_from_receipt_ignored"], 40_000_000.0)
        self.assertIsNone(transform["explicit_sample_rate_hz"])
        self.assertTrue(all(row["frequency_hz"] is None for row in bins))
        self.assertAlmostEqual(peak["cycles_per_sample"], 7 / 128)
        self.assertAlmostEqual(peak["magnitude_normalized_code"], 0.2, delta=0.003)
        self.assertAlmostEqual(peak["relative_db_to_display_peak"], 0.0)
        self.assertEqual(report["display_summary"]["displayed_spectrum_status"], "NONZERO")
        self.assertIsNotNone(report["display_summary"]["largest_displayed_bin"])
        self.assertIn("no detector", " ".join(report["interpretation_limits"]))
        self.assertIn("source attribution", " ".join(report["interpretation_limits"]))

    def test_constant_capture_reports_zero_windowed_ac_without_an_arbitrary_bin(self) -> None:
        first_word = self.path.read_bytes()[:4]
        payload = first_word * self.receipt["sample_count"]
        self.path.write_bytes(payload)
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        self.receipt.update({
            "payload_bytes": len(payload),
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
        })
        self._write_receipt()

        report = analyze_raw32_spectrum(self.path)
        summary = report["display_summary"]
        self.assertEqual(summary["displayed_spectrum_status"], "ZERO")
        self.assertEqual(summary["displayed_spectrum_bin_count"], self.receipt["sample_count"])
        self.assertEqual(summary["stored_spectrum_bin_count"], 0)
        self.assertEqual(summary["displayed_spectrum_nonzero_bin_count"], 0)
        self.assertIsNone(summary["largest_displayed_bin"])
        self.assertEqual(summary["windowed_ac_content"]["status"], "ZERO")
        self.assertEqual(summary["windowed_ac_content"]["weighted_rms_normalized_code"], 0.0)
        self.assertGreater(report["transform"]["dc_mean_normalized_code"]["magnitude"], 0.0)
        self.assertEqual(report["transform"]["bin_count"], self.receipt["sample_count"])
        self.assertTrue(report["transform"]["bins_omitted_because_all_zero"])
        self.assertEqual(report["transform"]["bins"], [])
        self.assertIn("does not establish absence of RF",
                      " ".join(report["interpretation_limits"]))

        output = self.root / "constant-spectrum.json"
        completed = subprocess.run(
            [sys.executable, str(TOOL), str(self.path), "--output", str(output)],
            check=True, capture_output=True, text=True,
            cwd=TOOL.parents[1])
        cli_summary = json.loads(completed.stdout)
        self.assertEqual(cli_summary["displayed_spectrum_status"], "ZERO")
        self.assertIsNone(cli_summary["largest_displayed_bin"])
        self.assertEqual(cli_summary["windowed_ac_content"]["status"], "ZERO")

    def test_hz_axis_requires_an_explicit_uncalibrated_scale(self) -> None:
        report = analyze_raw32_spectrum(self.path, sample_rate_hz=1_000_000.0)
        transform = report["transform"]
        peak = max(transform["bins"], key=lambda row: row["magnitude_normalized_code"])

        self.assertAlmostEqual(peak["frequency_hz"], 7_000_000 / 128)
        self.assertIn("not independently calibrated", transform["frequency_hz_scale_basis"])

    def test_retaining_dc_keeps_the_record_mean_in_the_spectrum(self) -> None:
        # Add a representable complex constant and rebuild checksums.
        payload = bytearray(self.path.read_bytes())
        words = np.frombuffer(payload, dtype="<u4").copy()
        for index in range(words.size):
            i = int(words[index] & 0x3FF)
            q = int((words[index] >> 10) & 0x3FF)
            signed_i = i if i < 512 else i - 1024
            signed_q = q if q < 512 else q - 1024
            words[index] = ((int(words[index]) & 0xFFF00000) |
                            (_signed10(signed_q - 64) << 10) |
                            _signed10(signed_i + 128))
        payload = words.astype("<u4").tobytes()
        self.path.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest().upper()
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        self.receipt.update({
            "payload_sha256": digest,
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
        })
        self._write_receipt()

        centered = analyze_raw32_spectrum(self.path)
        retained = analyze_raw32_spectrum(self.path, remove_mean=False)
        dc_index = next(index for index, row in enumerate(retained["transform"]["bins"])
                         if row["cycles_per_sample"] == 0.0)
        self.assertEqual(centered["transform"]["dc_handling"], "arithmetic mean removed")
        self.assertEqual(retained["transform"]["dc_handling"], "retained")
        self.assertGreater(retained["transform"]["bins"][dc_index][
            "magnitude_normalized_code"],
            centered["transform"]["bins"][dc_index]["magnitude_normalized_code"])
        self.assertGreater(retained["transform"]["dc_mean_normalized_code"]["magnitude"], 0.2)

    def test_strict_capture_integrity_failure_stops_spectrum_analysis(self) -> None:
        corrupted = bytearray(self.path.read_bytes())
        corrupted[0] ^= 1
        self.path.write_bytes(corrupted)
        with self.assertRaisesRegex(ValueError, "CRC-32"):
            analyze_raw32_spectrum(self.path)

    def test_019_ready_go_receipt_is_accepted_only_with_bound_token_and_shutdown_gates(self) -> None:
        crc = f"{_raw32_prefill_crc32('5AA', 3):08X}"
        count = self.receipt["sample_count"]
        self.receipt["device"].update({
            "version": "0.1.9", "raw32_prepare_go": True,
            "raw32_ready_lease_ms": 1500,
        })
        self.receipt.update({
            "source_off_control": True,
            "source_rf_stimulus_commanded_by_capture_host": False,
            "source_state_gate": {"result": "PASS"},
            "source_off_status": {
                "before_receiver_init": {"radio": "off"},
                "after_receiver_prepare": {"radio": "off"},
                "after_capture": {"result": "PASS", "radio_off_verified": True,
                                   "firmware": {"radio": "off"}},
                "radio_off_verified": True,
            },
            "raw32_prepare_go": {
                "go_attempted": True,
                "go_write_complete": True,
                "ready": {
                    "result": "READY", "sequence": 3,
                    "nonce": "1234ABCD", "prefill": "5AA",
                    "prefill_crc32": crc,
                    "prefill_crc32_host_expected": crc,
                },
                "ready_wire_fields": {
                    "seq": "3", "nonce": "1234ABCD", "count": str(count),
                    "prefill": "5AA", "crc32": crc, "lease_ms": "1500",
                    "prefill_words": "2048", "prefill_mismatches": "0",
                },
                "end_wire_fields": {
                    "seq": "3", "nonce": "1234ABCD", "changed": str(count),
                    "outside": "0", "guard": "0", "radio_off": "1",
                    "prefill": "5AA", "prefill_words": "2048",
                    "prefill_mismatches": "0", "prefill_crc32": crc,
                },
                "trailer_sequence": 3,
                "trailer_nonce": "1234ABCD",
                "source_association_scope": "source-off status checked around capture",
            },
        })
        self._write_receipt()

        report = analyze_raw32_spectrum(self.path)
        self.assertEqual(report["input"]["firmware_version"], "0.1.9")
        self.assertEqual(report["input"]["source_state_context"],
                         "source-off firmware control")

        self.receipt["raw32_prepare_go"]["end_wire_fields"]["nonce"] = "DEADBEEF"
        self._write_receipt()
        with self.assertRaisesRegex(ValueError, "one-shot READY/GO token and trailer"):
            analyze_raw32_spectrum(self.path)

    def test_invalid_explicit_rate_is_rejected(self) -> None:
        for rate in (0.0, float("inf"), True):
            with self.subTest(rate=rate):
                with self.assertRaisesRegex(ValueError, "finite and positive"):
                    analyze_raw32_spectrum(self.path, sample_rate_hz=rate)

    def test_too_short_validated_capture_is_rejected(self) -> None:
        payload = self.path.read_bytes()[:12]
        self.path.write_bytes(payload)
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        self.receipt.update({
            "sample_count": 3,
            "payload_bytes": len(payload),
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "payload_crc32_expected": crc,
            "payload_crc32_actual": crc,
            "received_sample_count": 3,
            "capture_end_checks": {
                "changed": 3, "outside": 0, "guard": 0, "radio_off": 1,
            },
        })
        self._write_receipt()
        with self.assertRaisesRegex(ValueError, "at least four validated samples"):
            analyze_raw32_spectrum(self.path)


if __name__ == "__main__":
    unittest.main()
