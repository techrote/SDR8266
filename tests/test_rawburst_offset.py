from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_offset import (
    _load_capture,
    analyze_offset_receipts,
    analyze_fixed_tx_receiver_lo_scan,
    analyze_receiver_lo_offset_scan,
    estimate_phase_slope,
)
from tools.run_rawburst_fixedtx_rxlo_scan import RECEIVER_OFFSET_SEQUENCE


def _pack_cap20(iq: np.ndarray) -> bytes:
    packed = 0
    for index, value in enumerate(iq):
        a = int(np.clip(np.rint(value.real * 512), -512, 511)) & 0x3FF
        b = int(np.clip(np.rint(-value.imag * 512), -512, 511)) & 0x3FF
        packed |= ((b << 10) | a) << (20 * index)
    return packed.to_bytes((20 * len(iq) + 7) // 8, "little")


def _capture_receipt(root: Path, name: str, offset: int, iq: np.ndarray,
                     receiver_offset: int = 0, version: str = "0.1.1") -> Path:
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
                "radio": "off",
                "tx_pll_offset_units": 0,
                "tx_pll_offset_center_restore_issued": offset != 0,
            },
        },
    }
    receipt = {
        "result": "PASS",
        "claim_class": "PHYSICAL-FINITE-RAWBURST",
        "device": {"firmware": "sdr8266-rawburst", "version": version, "chip": "ESP8266EX"},
        "source_pll_offset_units_requested": offset,
        "source_rf_stimulus_commanded_by_capture_host": True,
        "source_off_control": False,
        "receiver_pll_offset_units_requested": receiver_offset,
        "receiver_pll_offset_hardware_readback": False,
        "radio_state_after_capture": "off",
        "receiver_pll_offset_init_ack": (
            f"INIT ok rx_pll_offset_units={receiver_offset} pll_offset_readback=false"),
        "receiver_pll_center_restore_issued": receiver_offset != 0,
        "source_control": source,
        "sample_count": len(iq),
        "payload_file": str(payload_path),
        "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
    }
    receipt_path = root / f"{name}.capture.json"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    return receipt_path


class RawBurstOffsetTests(unittest.TestCase):
    def test_rawburst_013_capture_is_supported_by_phase_loader(self) -> None:
        samples = np.arange(2048)
        iq = 0.55 * np.exp(2j * np.pi * 0.0001 * samples) + (0.2 + 0.12j)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = _capture_receipt(root, "rawburst-013", 0, iq,
                                    receiver_offset=6, version="0.1.3")

            loaded, identity = _load_capture(path)

        self.assertEqual(loaded["receipt"]["device"]["version"], "0.1.3")
        self.assertEqual(loaded["receiver_offset"], 6)
        self.assertEqual(identity["sample_count"], 2048)

    def test_source_off_control_requires_explicit_opt_in_in_phase_loader(self) -> None:
        samples = np.arange(2048)
        iq = 0.5 * np.exp(2j * np.pi * 0.001 * samples) + (0.1 + 0.05j)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = _capture_receipt(root, "source-off", 0, iq, receiver_offset=12,
                                    version="0.1.5")
            receipt = json.loads(path.read_text(encoding="utf-8"))
            receipt.pop("source_control")
            receipt["source_off_control"] = True
            receipt["source_rf_stimulus_commanded_by_capture_host"] = False
            path.write_text(json.dumps(receipt), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "not valid input to an active TX-offset scan"):
                _load_capture(path)
            loaded, _ = _load_capture(path, allow_source_off_control=True)

        self.assertTrue(loaded["source_off_control"])
        self.assertEqual(loaded["receiver_offset"], 12)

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

    def test_nonzero_receiver_lo_keeps_multilevel_scan_away_from_dc(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        rx_offset = 12
        offsets = (-12, -9, -6, -3, 0, 3, 6)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in offsets:
                relative = offset - rx_offset
                cycles = 0.0016 + relative * 976.5625 / sample_rate
                for repeat in range(2):
                    iq = 0.55 * np.exp(2j * np.pi * cycles * samples) + (0.2 + 0.12j)
                    receipts.append(_capture_receipt(
                        root, f"rxlo-{offset}-{repeat}", offset, iq, rx_offset))
            report = analyze_receiver_lo_offset_scan(
                receipts, sample_rate,
                expected_receiver_offset_units=rx_offset,
                expected_source_offsets_units=offsets,
                minimum_repeats=2,
                minimum_absolute_relative_offset_units=6)
            self.assertEqual(report["result"], "PASS")
            self.assertTrue(report["offset_fit"]["monotonic_increasing"])
            self.assertGreater(report["offset_fit"]["r_squared"], 0.99)
            self.assertAlmostEqual(
                report["minimum_expected_phase_cycles_across_capture_at_user_rate"],
                0.3, delta=1e-6)
            self.assertFalse(report["captures"][0]["relative_offset_hz_is_calibrated"])

    def test_nonzero_receiver_lo_scan_accepts_reversed_iq_phase_orientation(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        rx_offset = 12
        offsets = (-12, -9, -6, -3, 0, 3, 6)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in offsets:
                relative = offset - rx_offset
                cycles = 0.0020 - relative * 976.5625 / sample_rate
                for repeat in range(2):
                    iq = 0.55 * np.exp(2j * np.pi * cycles * samples) + (0.2 + 0.12j)
                    receipts.append(_capture_receipt(
                        root, f"reverse-{offset}-{repeat}", offset, iq, rx_offset))
            report = analyze_receiver_lo_offset_scan(
                receipts, sample_rate,
                expected_receiver_offset_units=rx_offset,
                expected_source_offsets_units=offsets)
            self.assertEqual(report["result"], "PASS")
            self.assertTrue(report["offset_fit"]["monotonic_decreasing"])

    def test_nonzero_receiver_lo_scan_accepts_rawburst_015_receipts(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        rx_offset = 12
        offsets = (-12, -9, -6, -3, 0, 3, 6)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in offsets:
                cycles = 0.0016 + (offset - rx_offset) * 976.5625 / sample_rate
                for repeat in range(2):
                    iq = 0.55 * np.exp(2j * np.pi * cycles * samples) + (0.2 + 0.12j)
                    receipts.append(_capture_receipt(
                        root, f"rawburst-015-{offset}-{repeat}", offset, iq,
                        rx_offset, version="0.1.5"))
            report = analyze_receiver_lo_offset_scan(
                receipts, sample_rate,
                expected_receiver_offset_units=rx_offset,
                expected_source_offsets_units=offsets)
        self.assertEqual(report["result"], "PASS")
        self.assertTrue(report["offset_fit"]["monotonic_increasing"])
        self.assertFalse(report["captures"][0]["relative_offset_hz_is_calibrated"])

    def test_nonzero_receiver_lo_scan_rejects_near_dc_and_mixed_rx_offset(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        offsets = (-12, 0, 9)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in offsets:
                cycles = 0.001 + (offset - 12) * 976.5625 / sample_rate
                iq = 0.55 * np.exp(2j * np.pi * cycles * samples)
                receipts.append(_capture_receipt(root, f"near-{offset}", offset, iq, 12))
            with self.assertRaisesRegex(ValueError, "approach DC"):
                analyze_receiver_lo_offset_scan(
                    receipts, sample_rate,
                    expected_receiver_offset_units=12,
                    expected_source_offsets_units=offsets)

            with self.assertRaisesRegex(ValueError, "unexpected receiver PLL setting"):
                analyze_receiver_lo_offset_scan(
                    receipts, sample_rate,
                    expected_receiver_offset_units=-6,
                    expected_source_offsets_units=offsets)

    def test_nonzero_receiver_lo_scan_rejects_duplicate_receipts(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        offsets = (-12, -9, -6)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            for offset in offsets:
                cycles = 0.001 + (offset - 12) * 976.5625 / sample_rate
                iq = 0.55 * np.exp(2j * np.pi * cycles * samples)
                receipts.append(_capture_receipt(
                    root, f"unique-{offset}", offset, iq, 12))
            with self.assertRaisesRegex(ValueError, "duplicate capture receipt"):
                analyze_receiver_lo_offset_scan(
                    [*receipts, receipts[0]], sample_rate,
                    expected_receiver_offset_units=12,
                    expected_source_offsets_units=offsets,
                    minimum_repeats=1)

    def test_fixed_tx_rxlo_scan_detects_repeated_near_dc_spread(self) -> None:
        sample_rate = 40_000_000.0
        samples = np.arange(2048)
        unit = 976.5625 / sample_rate
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = []
            repeats_by_rx = {12: 0, 0: 0, -12: 0}
            for index, receiver_offset in enumerate(RECEIVER_OFFSET_SEQUENCE):
                repeat = repeats_by_rx[receiver_offset]
                repeats_by_rx[receiver_offset] += 1
                relative = 6 - receiver_offset
                jitter = (
                    (0.00020 if repeat % 2 == 0 else -0.00020)
                    if abs(relative) == 6 else
                    (0.000005 if repeat % 2 == 0 else -0.000005)
                )
                cycles = relative * unit + jitter
                iq = 0.55 * np.exp(2j * np.pi * cycles * samples) + (0.2 + 0.12j)
                receipts.append(_capture_receipt(
                    root, f"fixedtx-{index:02d}", 6, iq, receiver_offset))
            report = analyze_fixed_tx_receiver_lo_scan(
                receipts, sample_rate,
                expected_source_offset_units=6,
                expected_receiver_offsets_units=(12, 0, -12),
                receiver_offset_sequence=RECEIVER_OFFSET_SEQUENCE,
                minimum_repeats=12)
        self.assertEqual(report["result"], "INCONCLUSIVE")
        self.assertEqual(report["hypothesis_result"], "SUPPORTED")
        self.assertEqual(report["balanced_block_count"], 12)
        self.assertEqual(report["near_dc_spread_comparison"]["far_control_receiver_offset_units_requested"], -12)
        self.assertTrue(all(
            row["mad_to_far_control_ratio"] >= 3.0
            for row in report["near_dc_spread_comparison"]["comparisons"].values()
        ))

    def test_fixed_tx_rxlo_scan_rejects_unbalanced_blocks(self) -> None:
        sequence = list(RECEIVER_OFFSET_SEQUENCE)
        sequence[1] = 12
        with self.assertRaisesRegex(ValueError, "interleaved block"):
            analyze_fixed_tx_receiver_lo_scan(
                [Path("not-read")] * len(sequence), 40_000_000.0,
                expected_source_offset_units=6,
                expected_receiver_offsets_units=(12, 0, -12),
                receiver_offset_sequence=sequence,
                minimum_repeats=12)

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
