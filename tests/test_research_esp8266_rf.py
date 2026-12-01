"""Numerical and admission tests for the renaissance ESP8266 analysis."""
from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
import struct
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("research_esp8266_rf", ROOT / "tools/research_esp8266_rf.py")
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)


def receipt_fixture():
    expected = dict(sequence=1, block=1, pair_id="B1-A-0x5AA", pair_order="on-first",
                    prefill="0x5AA", receiver_alias="A", source_mode="bounded-active")
    row = dict(expected, capture_sequence=1, receiver_usb_identity_sha256="a", receiver_port_at_preflight="test",
               source_status_before={"radio_off_verified": True},
               source_status_after={"radio_off_verified": True})
    receipt = dict(capture_sequence=1, source_rf_stimulus_commanded_by_capture_host=True,
        source_off_control=False, raw32_prefill_requested="0x5AA", raw32_prefill_echoed="0x5AA",
        capture_port_usb_identity_sha256="a", capture_port="test", result="PASS",
        radio_state_after_capture="off", device={"version": "0.1.8"},
        sample_count=2048, received_sample_count=2048, encoding="raw32-le-u32",
        capture_end_checks={"changed":2048, "guard":0, "outside":0, "radio_off":1},
        prefill_readback={"result":"PASS","words_reported":2048,"mismatches_reported":0,
                         "firmware_capture_sequence":1,
                         "crc32_host_expected":"ABC","crc32_reported":"ABC"},
        source_control={"capture_gate_check":{"tx_active_readback":True,
                        "tone_gate_register_readback":True},
                        "finish":{"shutdown_checks_passed":True}})
    return expected, row, receipt


class ResearchEsp8266Tests(unittest.TestCase):
    def test_signed10_endpoints_and_opaque_upper_bits(self):
        words = [(0x003 << 20) | (511 << 10) | 512,
                 (0xA55 << 20) | (512 << 10) | 511]
        z, upper = rf.decode_raw32(struct.pack("<II", *words), 2)
        np.testing.assert_array_equal(z, [-1 - 1j * 511/512, 511/512 + 1j])
        self.assertEqual(upper, {"3": 1, "2645": 1})

    def test_raw32_rejects_truncation_and_boolean_count(self):
        with self.assertRaises(ValueError):
            rf.decode_raw32(b"\0" * 7, 2)
        with self.assertRaises(ValueError):
            rf.decode_raw32(b"\0" * 4, True)

    def test_dc_and_ac_energy_are_distinct(self):
        z = np.asarray([3+4j, 3+4j])
        self.assertEqual(rf.rms(z), 5)
        self.assertEqual(rf.centered_metrics(z)["centered_rms"], 0)
        self.assertIsNone(rf.centered_metrics(z)["lag1_coherence"])
        self.assertIsNone(rf.centered_metrics(z)["slope_cycles_per_sample"])
        self.assertEqual(rf.centered_metrics(z)["phase_status"], "UNDEFINED")

    def test_coherent_average_null_without_loss_of_energy(self):
        n = np.arange(16)
        z = np.exp(2j*np.pi*n/16)
        self.assertLess(abs(np.mean(z)), 1e-14)
        self.assertAlmostEqual(rf.rms(z), 1)
        self.assertLess(rf.coherent_average_response(1113, 1113*16, 16), 1e-14)
        self.assertAlmostEqual(rf.coherent_average_response(0, 17808, 16), 1)

    def test_phase_direction_and_scaling(self):
        z = np.exp(2j*np.pi*7*np.arange(128)/128)
        m = rf.centered_metrics(z)
        self.assertAlmostEqual(m["slope_cycles_per_sample"], 7/128, places=12)
        self.assertAlmostEqual(m["lag1_coherence"], 1, places=12)
        self.assertAlmostEqual(rf.rms(5*z), 5)

    def test_nyquist_wrap(self):
        self.assertAlmostEqual(rf.circular_delta(0.34, -0.49), 0.17)
        self.assertAlmostEqual(rf.circular_delta(-0.49, 0.34), -0.17)

    def test_threshold_learns_only_training_records(self):
        train = [{"state":"source-off","rms":0.01}, {"state":"bounded-active","rms":1.0}]
        test = [{"state":"source-off","rms":0.9}, {"state":"bounded-active","rms":0.05}]
        score = rf.classifier_score(train, test)
        self.assertAlmostEqual(score["threshold"], 0.1)
        self.assertEqual(score["correct"], 0)
        self.assertEqual(score["test_count"], 2)

    def test_overlapping_or_absent_classes_are_rejected(self):
        for train in ([], [{"state":"source-off","rms":1}],
                      [{"state":"source-off","rms":2}, {"state":"bounded-active","rms":1}],
                      [{"state":"source-off","rms":0}, {"state":"bounded-active","rms":1}]):
            with self.assertRaises(ValueError):
                rf.geometric_threshold(train)

    def test_frozen_condition_binding_passes(self):
        rf.validate_binding(*receipt_fixture())

    def test_real_schema_global_and_firmware_sequences_are_distinct(self):
        # Retained 0.1.8 schedule rows 1..32 each have firmware sequence 1.
        expected, row, rec = receipt_fixture()
        expected["sequence"] = row["sequence"] = 8
        rf.validate_binding(expected, row, rec)
        rec["prefill_readback"]["firmware_capture_sequence"] = 2
        with self.assertRaises(ValueError):
            rf.validate_binding(expected, row, rec)

    def test_relabeling_active_as_off_is_rejected(self):
        expected, row, rec = receipt_fixture()
        row["source_mode"] = "source-off"
        with self.assertRaises(ValueError):
            rf.validate_binding(expected, row, rec)
        row["source_mode"] = expected["source_mode"]
        rec["source_rf_stimulus_commanded_by_capture_host"] = False
        with self.assertRaises(ValueError):
            rf.validate_binding(expected, row, rec)

    def test_sequence_identity_prefill_and_guard_tampering_rejected(self):
        for field, value in (("capture_sequence",2), ("capture_port_usb_identity_sha256","b"),
                             ("raw32_prefill_echoed","0xA55"), ("received_sample_count",2047),
                             ("capture_end_checks",{"changed":2048,"guard":1,"outside":0,"radio_off":1})):
            expected, row, rec = receipt_fixture()
            rec[field] = value
            with self.assertRaises(ValueError, msg=field):
                rf.validate_binding(expected, row, rec)


    def test_retained_channel_receipt_has_exact_crlf_digest_reconstruction(self):
        # Actual retained file: introduced as this LF Git object in 191fb905.
        path = ("evidence/physical/tx/board-a-rx014-board-b-toneburst-"
                "channel-sweep-20261128T1330Z-A-ch01.comparison.json")
        raw = (ROOT / path).read_bytes()
        actual = "5fd212e8bb1565599be7c83abc1d6962a94f772c1721fad412b8634a977bfae7"
        recorded = "22ad7938f60c632796a85fd4d9a667ee97d0450ed18bf830f96fcc49afbde0a8"
        self.assertEqual(rf.sha256(raw), actual)
        audit = rf.verify_channel_comparison_bytes(path, raw, recorded)
        self.assertEqual(audit["status"], "RECORDED_SHA_MATCHES_CRLF_RECONSTRUCTION")
        self.assertEqual(audit["retained_sha256"], actual)
        self.assertEqual(audit["reconstructed_sha256"], recorded)
        self.assertEqual((audit["retained_bytes"], audit["reconstructed_bytes"]), (4844, 4962))
        self.assertEqual((audit["lf_count"], audit["cr_count"]), (118, 0))
        self.assertEqual(rf.verify_channel_comparison_bytes(path, raw, actual)["status"], "EXACT_BYTES")

    def test_channel_newline_audit_rejects_changed_content_and_mixed_endings(self):
        path = "evidence/physical/tx/board-a-rx014-board-b-toneburst-test.comparison.json"
        raw = b'{\n  "receiver_channel": 1\n}\n'
        expected = rf.sha256(raw.replace(b"\n", b"\r\n"))
        for changed in (raw.replace(b": 1", b": 2"), raw.rstrip(b"\n"),
                        raw.replace(b"\n", b"\r\n", 1), raw + b" "):
            with self.assertRaises(ValueError):
                rf.verify_channel_comparison_bytes(path, changed, expected)
        with self.assertRaises(ValueError):
            rf.verify_channel_comparison_bytes("evidence/physical/raw.cf32", raw, expected)

    def test_binary_source_hashes_remain_exact(self):
        raw = b"\x00\n\x01\n"
        source = rf.Source(".", rf.BASE_REF)
        with mock.patch.object(rf.subprocess, "check_output", return_value=raw):
            with self.assertRaises(ValueError):
                source.read("evidence/physical/capture.cf32",
                            rf.sha256(raw.replace(b"\n", b"\r\n")))
            self.assertEqual(source.read("evidence/physical/capture.cf32", rf.sha256(raw)), raw)

    def test_unsafe_source_paths_rejected(self):
        for p in ("../raw", "/raw", "C:/raw", "a\\b", "a/../raw"):
            with self.assertRaises(ValueError):
                rf.safe_path(p)
        self.assertEqual(rf.safe_path("evidence/physical/run.raw32"), "evidence/physical/run.raw32")


if __name__ == "__main__":
    unittest.main()
