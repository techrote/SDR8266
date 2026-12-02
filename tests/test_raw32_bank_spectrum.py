from __future__ import annotations

import hashlib
import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import rawburst_bank  # noqa: E402
from sdr8266.raw32_bank_spectrum import analyze_raw32_bank_spectrum  # noqa: E402

TOOL = ROOT / "tools" / "analyze_raw32_bank_spectrum.py"
ROWS = 32
SAMPLES = 64
FIRST_SEQ = 41
NONCE = "A1B2C3D4"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _crc(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08X}"


def _signed10(value: int) -> int:
    return value & 0x3FF


def _signed_value(value: int) -> int:
    value &= 0x3FF
    return value if value < 512 else value - 1024


def _make_bank(root: Path, *, kind: str = "tone") -> tuple[Path, Path, Path, bytes]:
    payload_path = root / "bank.raw32"
    metadata_path = root / "bank.metadata.bin"
    sidecar_path = root / "bank.bank.json"
    words: list[int] = []
    for row in range(ROWS):
        for index in range(SAMPLES):
            if kind == "tone":
                amplitude = 102
                phase = 2.0 * math.pi * 5 * index / SAMPLES + row * 0.113
                a = round(amplitude * math.cos(phase))
                b = round(-amplitude * math.sin(phase))
            elif kind == "varying-tone":
                amplitude = 30 + 3 * row
                phase = 2.0 * math.pi * 5 * index / SAMPLES + row * 0.113
                a = round(amplitude * math.cos(phase))
                b = round(-amplitude * math.sin(phase))
            elif kind == "constant":
                a, b = 80, -32
            else:
                raise ValueError(f"unknown test fixture kind: {kind}")
            # 0x5AB in the opaque upper bits guarantees that each captured word
            # differs from the 0x5AA sequence marker used by the bank validator.
            words.append((0x5AB << 20) | (_signed10(b) << 10) | _signed10(a))

    payload = struct.pack("<2048I", *words)
    metadata = bytearray()
    decoded_rows = []
    for row in range(ROWS):
        start_us = rawburst_bank.BANK_FIRST_US + row * rawburst_bank.BANK_PERIOD_US
        elapsed_cycles = 800 + row
        status = rawburst_bank.ROW_STATUS_OK
        metadata.extend(struct.pack("<IIII", start_us, elapsed_cycles, status, SAMPLES))
        decoded_rows.append({
            "row": row,
            "start_us": start_us,
            "expected_start_us": start_us,
            "lateness_us": 0,
            "elapsed_cycles": elapsed_cycles,
            "status_word": status,
            "changed": SAMPLES,
        })
    metadata_bytes = bytes(metadata)
    payload_path.write_bytes(payload)
    metadata_path.write_bytes(metadata_bytes)

    payload_crc, metadata_crc = _crc(payload), _crc(metadata_bytes)
    first_seq = FIRST_SEQ
    prefill_crc = rawburst_bank._expected_prefill_crc32("5AA", 2048, first_seq)
    receipt = {
        "schema": "sdr8266-raw32-bank-capture/1",
        "result": "PASS",
        "nonce": NONCE,
        "radio_off_verified": True,
        "bank_profile": {
            "rows": ROWS,
            "samples_per_row": SAMPLES,
            "metadata_bytes": len(metadata_bytes),
            "payload_bytes": len(payload),
            "first_us": rawburst_bank.BANK_FIRST_US,
            "period_us": rawburst_bank.BANK_PERIOD_US,
        },
        "initial_info": {"version": "BANK32-0.1.0"},
        "final_info": {"radio": "off"},
        "files": {
            "payload": payload_path.name,
            "metadata": metadata_path.name,
            "receipt": sidecar_path.name,
        },
        "data": {
            "rows": ROWS,
            "samples": SAMPLES,
            "metadata_bytes": len(metadata_bytes),
            "payload_bytes": len(payload),
            "metadata_crc32": int(metadata_crc, 16),
            "payload_crc32": int(payload_crc, 16),
            "first_seq": first_seq,
            "prefill": "5AA",
        },
        "ready": {
            "nonce": NONCE,
            "first_seq": first_seq,
            "prefill": "5AA",
            "prefill_crc32": f"{prefill_crc:08X}",
            "prefill_words": 2048,
            "prefill_mismatches": 0,
        },
        "start": {
            "nonce": NONCE,
            "first_seq": first_seq,
            "rows": ROWS,
            "samples": SAMPLES,
            "first_us": rawburst_bank.BANK_FIRST_US,
            "period_us": rawburst_bank.BANK_PERIOD_US,
        },
        "rows": decoded_rows,
        "end": {
            "rows": ROWS,
            "changed": ROWS * SAMPLES,
            "outside": 0,
            "guard": 0,
            "radio_off": 1,
            "prefill_words": 2048,
            "prefill_mismatches": 0,
            "missed_deadlines": 0,
            "lease_ok": 1,
            "max_lateness_us": 0,
            "metadata_start_lateness_us_max": 0,
            "acquisition_us": rawburst_bank.BANK_FIRST_US +
            (ROWS - 1) * rawburst_bank.BANK_PERIOD_US + 100,
            "prefill_crc32": prefill_crc,
        },
        "integrity": {key: "PASS" for key in (
            "metadata_crc32", "payload_crc32", "row_count", "row_status",
            "changed_count", "prefill_marker", "schedule_lateness",
            "firmware_end_gates",
        )},
        "payload_sha256": _sha(payload),
        "metadata_sha256": _sha(metadata_bytes),
        "payload_crc32_host": payload_crc,
        "metadata_crc32_host": metadata_crc,
    }
    sidecar_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return payload_path, sidecar_path, metadata_path, payload


def _independent_row_from_payload(payload: bytes, row: int) -> list[complex]:
    """Decode one row without using the production RAW32 decoder."""
    samples: list[complex] = []
    base = row * SAMPLES * 4
    for index in range(SAMPLES):
        (word,) = struct.unpack_from("<I", payload, base + index * 4)
        a = _signed_value(word)
        b = _signed_value(word >> 10)
        samples.append(complex(a / 512.0, -b / 512.0))
    return samples


def _direct_hann_dft(samples: list[complex]) -> list[complex]:
    """Small direct DFT reference independent of numpy.fft."""
    window = [0.5 - 0.5 * math.cos(2.0 * math.pi * index / (SAMPLES - 1))
              for index in range(SAMPLES)]
    mean = sum(samples) / SAMPLES
    denominator = sum(window)
    result: list[complex] = []
    for signed_bin in range(-SAMPLES // 2, SAMPLES // 2):
        total = 0j
        for index, value in enumerate(samples):
            angle = -2.0 * math.pi * signed_bin * index / SAMPLES
            total += ((value - mean) * window[index] *
                      complex(math.cos(angle), math.sin(angle)))
        result.append(total / denominator)
    return result


class Raw32BankSpectrumTests(unittest.TestCase):
    def test_each_row_spectrum_and_average_power_match_independent_direct_dft(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            payload_path, sidecar_path, metadata_path, payload = _make_bank(root)
            report = analyze_raw32_bank_spectrum(
                payload_path, sidecar_path, metadata_path)

            self.assertEqual(report["result"], "PASS")
            self.assertEqual(report["scientific_disposition"], "DESCRIPTIVE_ONLY")
            self.assertEqual(report["bank"]["rows"], ROWS)
            self.assertEqual(report["bank"]["samples_per_row"], SAMPLES)
            self.assertFalse(report["bank"]["rows_concatenated"])
            self.assertEqual(len(report["row_spectra"]), ROWS)
            self.assertEqual(len(report["transform"]["average_row_power_spectrum"]), SAMPLES)
            self.assertEqual(report["transform"]["bin_spacing_cycles_per_sample"], 1 / SAMPLES)
            self.assertIsNone(report["transform"]["detector_or_significance_threshold"])

            ref_spectra = [_direct_hann_dft(
                _independent_row_from_payload(payload, row)) for row in range(ROWS)]
            row0 = report["row_spectra"][0]["bins"]
            for index, expected in enumerate(ref_spectra[0]):
                self.assertAlmostEqual(
                    row0[index]["amplitude_real_normalized_code"], expected.real, places=12)
                self.assertAlmostEqual(
                    row0[index]["amplitude_imag_normalized_code"], expected.imag, places=12)
            average = report["transform"]["average_row_power_spectrum"]
            for index in range(SAMPLES):
                expected_power = sum(abs(spectrum[index]) ** 2 for spectrum in ref_spectra) / ROWS
                self.assertAlmostEqual(
                    average[index]["mean_row_power_normalized_code_squared"],
                    expected_power, places=12)

            peaks = [item["largest_bin"] for item in report["row_spectra"]]
            self.assertTrue(all(item is not None for item in peaks))
            self.assertTrue(all(item["fft_bin"] == 5 for item in peaks))
            self.assertAlmostEqual(peaks[0]["magnitude_normalized_code"],
                                   102 / 512.0, delta=0.003)
            self.assertEqual(report["variation_across_rows"][
                "rows_with_zero_mean_removed_spectrum"], 0)

    def test_dc_is_reported_per_row_and_mean_removed_spectrum_is_zero_for_constant_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, _ = _make_bank(
                Path(temporary), kind="constant")
            report = analyze_raw32_bank_spectrum(
                payload_path, sidecar_path, metadata_path)
            first = report["row_spectra"][0]
            self.assertAlmostEqual(first["dc_mean_normalized_code"]["real"], 80 / 512)
            self.assertAlmostEqual(first["dc_mean_normalized_code"]["imag"], 32 / 512)
            self.assertEqual(first["displayed_spectrum_status"], "ZERO")
            self.assertTrue(all(bin_row["power_normalized_code_squared"] == 0.0
                                for bin_row in first["bins"]))
            self.assertEqual(report["variation_across_rows"][
                "rows_with_zero_mean_removed_spectrum"], ROWS)

    def test_row_to_row_amplitude_variation_is_reported_without_pooling_samples(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, _ = _make_bank(
                Path(temporary), kind="varying-tone")
            report = analyze_raw32_bank_spectrum(
                payload_path, sidecar_path, metadata_path)
            variation = report["variation_across_rows"][
                "hann_weighted_ac_rms_normalized_code"]
            self.assertGreater(variation["maximum"], variation["minimum"] * 2.0)
            self.assertGreater(variation["population_standard_deviation"], 0.0)
            self.assertFalse(report["bank"]["rows_concatenated"])

    def test_integrity_failure_prevents_spectrum_analysis(self):
        with tempfile.TemporaryDirectory() as temporary:
            payload_path, sidecar_path, metadata_path, _ = _make_bank(Path(temporary))
            damaged = bytearray(payload_path.read_bytes())
            damaged[0] ^= 1
            payload_path.write_bytes(damaged)
            with self.assertRaisesRegex(ValueError, "payload SHA-256"):
                analyze_raw32_bank_spectrum(payload_path, sidecar_path, metadata_path)

    def test_cli_writes_report_and_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            payload_path, sidecar_path, metadata_path, _ = _make_bank(root)
            output = root / "spectrum.json"
            command = [
                sys.executable, str(TOOL), "--payload", str(payload_path),
                "--sidecar", str(sidecar_path), "--metadata", str(metadata_path),
                "--output", str(output),
            ]
            completed = subprocess.run(command, check=True, capture_output=True,
                                       text=True, cwd=ROOT)
            summary = json.loads(completed.stdout)
            self.assertEqual(summary["result"], "PASS")
            self.assertFalse(summary["rows_concatenated"])
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["schema"], "sdr8266-raw32-bank-row-spectrum/1")
            self.assertRegex(saved["analysis_provenance"]["repository_head"], r"^[0-9a-f]{40}$")
            self.assertEqual(
                set(saved["analysis_provenance"]["source_sha256"]),
                {"tool", "analysis_module", "independent_direct_dft_test"})
            self.assertEqual(saved["analysis_provenance"]["source_hash_semantics"],
                             "SHA-256 of UTF-8 text after CRLF and CR newlines are normalized to LF")
            original = output.read_bytes()
            replacement = subprocess.run(command, capture_output=True, text=True, cwd=ROOT)
            self.assertNotEqual(replacement.returncode, 0)
            self.assertEqual(output.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
