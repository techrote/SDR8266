from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_offset import analyze_offset_receipts, estimate_phase_slope


def _pack_cap20(iq: np.ndarray) -> bytes:
    packed = 0
    for index, value in enumerate(iq):
        a = int(np.clip(np.rint(value.real * 512), -512, 511)) & 0x3FF
        b = int(np.clip(np.rint(-value.imag * 512), -512, 511)) & 0x3FF
        packed |= ((b << 10) | a) << (20 * index)
    return packed.to_bytes((20 * len(iq) + 7) // 8, "little")


def _capture_receipt(root: Path, name: str, offset: int, iq: np.ndarray) -> Path:
    payload_path = root / f"{name}.cap20"
    payload = _pack_cap20(iq)
    payload_path.write_bytes(payload)
    source = {
        "start": {
            "source_pll_offset_units_requested": offset,
            "start_ack": f"TX_STARTING pll_offset_units={offset}",
        },
        "finish": {
            "shutdown_checks_passed": True,
            "stop_ack": ("TX_STOPPED previous_pll_offset_units="
                         f"{offset} pll_offset_center_restore_issued={int(offset != 0)}"),
            "pll_offset_center_restore_verified": True,
            "final_firmware": {
                "tx_pll_offset_units": 0,
                "tx_pll_offset_center_restore_issued": offset != 0,
            },
        },
    }
    receipt = {
        "result": "PASS",
        "claim_class": "PHYSICAL-FINITE-RAWBURST",
        "device": {"firmware": "sdr8266-rawburst", "version": "0.1.0", "chip": "ESP8266EX"},
        "source_pll_offset_units_requested": offset,
        "source_control": source,
        "sample_count": len(iq),
        "payload_file": str(payload_path),
        "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
    }
    receipt_path = root / f"{name}.capture.json"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    return receipt_path


class RawBurstOffsetTests(unittest.TestCase):
    def test_lag_one_estimator_recovers_small_offset_with_unknown_dc(self) -> None:
        samples = np.arange(2048)
        expected = 12 * 976.5625 / 40_000_000
        iq = 0.55 * np.exp(2j * np.pi * expected * samples) + (0.2 + 0.12j)
        estimate = estimate_phase_slope(iq)
        self.assertAlmostEqual(estimate["phase_slope_cycles_per_sample"], expected, delta=1e-7)
        self.assertGreater(estimate["lag1_coherence"], 0.99)

    def test_repeated_opposite_offsets_produce_a_relative_pass(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        base = 3.0e-5
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in (12, -12, -12, 12):
                cycles = base + offset * 976.5625 / sample_rate
                iq = 0.55 * np.exp(2j * np.pi * cycles * samples) + (0.2 + 0.12j)
                receipts.append(_capture_receipt(root, f"offset-{offset}-{len(receipts)}", offset, iq))
            report = analyze_offset_receipts(receipts, sample_rate, minimum_repeats=2)
            self.assertEqual(report["result"], "PASS")
            self.assertTrue(report["source_correlated_phase_slope"])
            self.assertAlmostEqual(report["plus_minus_delta_cycles_per_sample"],
                                   24 * 976.5625 / sample_rate, delta=5e-7)

    def test_center_only_content_is_inconclusive_for_offset_tracking(self) -> None:
        iq = np.full(2048, 0.2 + 0.1j, dtype=np.complex64)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = [
                _capture_receipt(root, f"flat-{offset}-{index}", offset, iq)
                for offset in (12, -12) for index in range(2)
            ]
            report = analyze_offset_receipts(receipts, 40_000_000.0)
            self.assertEqual(report["result"], "INCONCLUSIVE")
            self.assertFalse(report["source_correlated_phase_slope"])

    def test_multilevel_scan_fits_relative_offset_slope_without_calibrating_hz(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        base = 2.1e-4
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in (-12, -9, -6, -3, 0, 3, 6, 9, 12):
                cycles = base + offset * 976.5625 / sample_rate
                for repeat in range(2):
                    iq = 0.55 * np.exp(2j * np.pi * cycles * samples) + (0.2 + 0.12j)
                    receipts.append(_capture_receipt(
                        root, f"fit-{offset}-{repeat}", offset, iq))
            report = analyze_offset_receipts(receipts, sample_rate)
            fit = report["relative_offset_fit"]
            self.assertIsNotNone(fit)
            self.assertTrue(fit["monotonic_increasing"])
            self.assertGreater(fit["r_squared"], 0.99)
            self.assertEqual(report["multilevel_scan_result"], "PASS")
            self.assertFalse(fit["frequency_interpretation_is_calibrated"])
            self.assertAlmostEqual(fit["slope_hz_per_unit_at_user_rate"],
                                   976.5625, delta=1.0)

    def test_multilevel_gate_fails_nonmonotonic_group_median(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        base = 2.1e-4
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in (-12, -9, -6, -3, 0, 3, 6, 9, 12):
                cycles = base + offset * 976.5625 / sample_rate
                if offset == -9:
                    cycles += 2.0e-4
                for repeat in range(2):
                    iq = 0.55 * np.exp(2j * np.pi * cycles * samples) + (0.2 + 0.12j)
                    receipts.append(_capture_receipt(
                        root, f"nonmonotonic-{offset}-{repeat}", offset, iq))
            report = analyze_offset_receipts(receipts, sample_rate)
            self.assertEqual(report["result"], "PASS")
            self.assertEqual(report["multilevel_scan_result"], "FAIL")
            self.assertFalse(report["relative_offset_fit"]["monotonic_increasing"])
            self.assertGreater(report["groups"]["-9"]["minimum_lag1_coherence"], 0.99)

    def test_capture_hash_mismatch_is_rejected(self) -> None:
        iq = 0.4 * np.exp(2j * np.pi * 0.001 * np.arange(2048))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipt = _capture_receipt(root, "hash-case", 12, iq)
            payload = root / "hash-case.cap20"
            data = bytearray(payload.read_bytes())
            data[-1] ^= 1
            payload.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "payload hash mismatch"):
                analyze_offset_receipts([receipt], 40_000_000.0)


if __name__ == "__main__":
    unittest.main()
