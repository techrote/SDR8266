from __future__ import annotations

import copy
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

from verify_rawburst019_ready_go import (  # noqa: E402
    _verify_probe, independent_sample_metric,
)


def _enc10(value: int) -> int:
    return value & 0x3FF


class Rawburst019IndependentVerifierTests(unittest.TestCase):
    def test_recomputes_signed_lane_means_and_mean_removed_norm(self) -> None:
        words = []
        values = []
        for index in range(2048):
            a = -512 if index % 2 == 0 else 510
            b = -2 if index % 4 < 2 else 2
            words.append(_enc10(a) | (_enc10(b) << 10) | (0xABC << 20))
            values.append((a, b))
        result = independent_sample_metric(struct.pack("<2048I", *words))
        self.assertEqual(result["sample_count"], 2048)
        self.assertEqual(result["component_a_mean_code"], -1.0)
        self.assertEqual(result["component_b_mean_code"], 0.0)
        centered_power = sum((a + 1) ** 2 + b ** 2 for a, b in values) / 2048
        self.assertAlmostEqual(
            result["mean_removed_lower20_code_norm_rms_normalized"],
            centered_power ** 0.5 / 512,
        )

    def test_rejects_wrong_payload_size(self) -> None:
        with self.assertRaisesRegex(ValueError, "2048 RAW32 words"):
            independent_sample_metric(b"\0" * 4)

    def test_probe_verifier_requires_actual_wrong_and_expired_tokens(self) -> None:
        identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        response = "ERR RAW32 GO token-or-lease radio_off=1"
        rejection = {
            "type": "wrong-nonce-and-expired-ready-rejection", "result": "PASS",
            "valid_go_sent": False, "source_status_before": {}, "source_status_after": {},
            "receiver_status_before": {}, "receiver_status_after": {},
            "probe": {
                "valid_go_sent": False, "source_port_opened": False,
                "radio_off_verified": True, "usb_identity_sha256": identities["A"],
                "wrong_nonce_rejection": {
                    "result": "PASS", "sequence": 2, "sequence_sent": 2,
                    "nonce_prepared": "11223344", "nonce_sent": "01223344",
                    "response": response, "off_ack": "OFF radio=off",
                    "radio_off_verified": True,
                },
                "expired_ready_rejection": {
                    "result": "PASS", "sequence": 3, "sequence_sent": 3,
                    "nonce": "AABBCCDD", "nonce_sent": "AABBCCDD",
                    "lease_ms": 1500, "wait_ms_after_ready": 1600,
                    "response": response, "off_ack": "OFF radio=off",
                    "radio_off_verified": True,
                },
            },
        }
        duplicate = {
            "type": "consumed-token-duplicate-go-rejection", "result": "PASS",
            "valid_go_sent": False, "source_status_before": {}, "source_status_after": {},
            "receiver_status_after": {},
            "probe": {"result": "PASS", "sequence": 7, "nonce": "1234ABCD",
                      "response": response, "radio_off_verified": True,
                      "valid_go_sent": False},
        }
        first_receipt = {"raw32_prepare_go": {"trailer_sequence": 7,
                                               "trailer_nonce": "1234ABCD"}}
        with patch("verify_rawburst019_ready_go._receiver_status", return_value=True), \
                patch("verify_rawburst019_ready_go._source_status", return_value=True):
            _verify_probe([rejection, duplicate], identities=identities,
                          first_receipt=first_receipt)
            bad_wrong = copy.deepcopy(rejection)
            bad_wrong["probe"]["wrong_nonce_rejection"]["nonce_sent"] = "11223344"
            with self.assertRaisesRegex(ValueError, "different nonce"):
                _verify_probe([bad_wrong, duplicate], identities=identities,
                              first_receipt=first_receipt)
            bad_expiry = copy.deepcopy(rejection)
            bad_expiry["probe"]["expired_ready_rejection"]["wait_ms_after_ready"] = 1500
            with self.assertRaisesRegex(ValueError, "after its lease"):
                _verify_probe([bad_expiry, duplicate], identities=identities,
                              first_receipt=first_receipt)


if __name__ == "__main__":
    unittest.main()
