import copy
import hashlib
import math
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from verify_rawburst_rxlo_controlled_scan import (  # noqa: E402
    compare_metric_row,
    recompute_lag1_metrics,
    unpack_cap20,
    validate_roles_and_schedule,
    verify_payload_chain,
)


def _pack_cap20(iq_codes):
    packed = 0
    for index, (i_value, q_value) in enumerate(iq_codes):
        raw_i = i_value & 0x3FF
        raw_b = (-q_value) & 0x3FF
        packed |= (raw_i | (raw_b << 10)) << (20 * index)
    byte_count = (len(iq_codes) * 20 + 7) // 8
    return packed.to_bytes(byte_count, "little")


def _frozen_roles_and_schedule():
    schedule = []
    for index in range(1, 25):
        offset = (6, -6, 12)[(index - 1) % 3]
        schedule.append({
            "sequence_index": index,
            "block": (index - 1) // 6 + 1,
            "pair_id": f"b{(index - 1) // 6 + 1:02d}-r{offset:+03d}",
            "pair_position": 1 if index % 2 else 2,
            "condition": "source_on" if index % 2 else "source_off",
            "source_pll_offset_units_requested": 0,
            "receiver_pll_offset_units_requested": offset,
            "relative_tx_to_rx_pll_offset_units_requested": -offset,
        })
    plan = {
        "devices": {
            "receiver": {"alias": "Board A", "firmware": "sdr8266-rawburst", "version": "0.1.3"},
            "source": {"alias": "Board B", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18"},
        },
        "method": {
            "receiver_offset_settings_units": [6, -6, 12],
            "sample_count_per_capture": 2048,
            "schedule": schedule,
        },
    }
    run_order = {
        "receiver": {"alias": "Board A", "firmware": "sdr8266-rawburst", "version": "0.1.3"},
        "source": {"alias": "Board B", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18"},
        "schedule": copy.deepcopy(schedule),
        "captures": copy.deepcopy(schedule),
    }
    return plan, run_order


class IndependentRawburstRxloVerifierTests(unittest.TestCase):
    def test_cap20_unpack_and_lag_one_tone_are_correct(self):
        sample_count = 2048
        frequency = 0.034
        amplitude = 0.45
        codes = []
        for index in range(sample_count):
            phase = 2.0 * math.pi * frequency * index
            codes.append((round(512 * amplitude * math.cos(phase)),
                          round(512 * amplitude * math.sin(phase))))
        payload = _pack_cap20(codes)
        samples = unpack_cap20(payload, sample_count)
        metrics = recompute_lag1_metrics(samples)
        self.assertAlmostEqual(metrics["phase_slope_cycles_per_sample"], frequency, delta=1e-5)
        self.assertGreater(metrics["lag1_coherence"], 0.999)
        self.assertAlmostEqual(metrics["centered_rms_relative"], amplitude, delta=0.002)

    def test_changed_payload_breaks_independent_hash_crc_chain(self):
        payload = _pack_cap20([(120, -43), (-205, 71), (13, 210)])
        digest = hashlib.sha256(payload).hexdigest().upper()
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        entry = {"payload_sha256": digest}
        receipt = {
            "payload_sha256": digest,
            "payload_crc32_actual": crc,
            "payload_crc32_expected": crc,
            "payload_bytes": len(payload),
            "sample_count": 3,
            "received_sample_count": 3,
        }
        valid = verify_payload_chain(payload, receipt, entry=entry, sample_count=3)
        self.assertEqual(valid["payload_sha256"], digest)
        tampered = bytes((payload[0] ^ 1,)) + payload[1:]
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            verify_payload_chain(tampered, receipt, entry=entry, sample_count=3)

    def test_changed_analysis_metric_is_rejected(self):
        expected = {
            "sequence_index": 1,
            "block": 1,
            "pair_id": "b01-rx+06",
            "condition": "source_on",
            "receiver_pll_offset_units_requested": 6,
            "relative_tx_to_rx_pll_offset_units_requested": -6,
            "sample_count": 2048,
            "payload_file": "capture.cap20",
            "payload_sha256": "A" * 64,
            "capture_receipt_file": "capture.cap20.capture.json",
            "capture_receipt_sha256": "B" * 64,
            "source_status_receipt_sha256": {
                "source_status_preflight": "C" * 64,
                "source_status_postflight": "D" * 64,
            },
            "source_capture_timing": None,
            "phase_slope_cycles_per_sample": 0.002,
            "lag1_coherence": 0.99,
            "centered_rms_relative": 0.25,
        }
        recorded = dict(expected)
        compare_metric_row(expected, recorded, "capture 1")
        recorded["lag1_coherence"] = 0.98
        with self.assertRaisesRegex(ValueError, "lag1_coherence"):
            compare_metric_row(expected, recorded, "capture 1")

    def test_source_role_swap_is_rejected(self):
        plan, run_order = _frozen_roles_and_schedule()
        run_order["source"]["alias"] = "Board A"
        with self.assertRaisesRegex(ValueError, "source role"):
            validate_roles_and_schedule(plan, run_order)

    def test_capture_schedule_drift_is_rejected(self):
        plan, run_order = _frozen_roles_and_schedule()
        run_order["captures"][8]["receiver_pll_offset_units_requested"] = -6
        with self.assertRaisesRegex(ValueError, "schedule drift"):
            validate_roles_and_schedule(plan, run_order)


if __name__ == "__main__":
    unittest.main()
