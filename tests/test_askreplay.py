import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.ask import ASK_FRAME_PROFILES, FIXED_FRAME, frame_bits
from sdr8266.askreplay import replay_ask_capture
from sdr8266.formats import write_cf32
from sdr8266.rxwire import IQ_MOMENT_RECORD_DTYPE


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AskReplayTests(unittest.TestCase):
    def _capture(self, root: Path, profile_id: int = 0) -> tuple[Path, Path]:
        frame = ASK_FRAME_PROFILES[profile_id]
        prefix = root / "active-01"
        iq_path = prefix.with_suffix(".cf32")
        write_cf32(iq_path, np.zeros(4096, dtype=np.complex64), 1116.0, {
            "capture_mode": "physical-rx-finite-iq-estimator",
            "claim_class": "PHYSICAL",
        })

        e4_rate = 279.0
        period = e4_rate * 0.030
        e4 = np.full(1024, 25_000, dtype="<u4")
        first = 170
        for index, bit in enumerate(frame_bits(frame)):
            start = first + round(index * period)
            stop = first + round((index + 1) * period)
            e4[start:stop] = 12_000_000 if bit else 25_000
        e4_path = Path(str(prefix) + ".e4u32")
        e4.tofile(e4_path)
        e4_meta_path = Path(str(e4_path) + ".json")
        e4_meta_path.write_text(json.dumps({
            "format": "SDR8266-E4U32-v1",
            "sample_count": int(e4.size),
            "raw_sha256": _sha(e4_path),
        }) + "\n", encoding="utf-8")

        moment_path = Path(str(prefix) + ".rxmom4u32")
        moments = np.zeros(512, dtype=IQ_MOMENT_RECORD_DTYPE)
        for word_index, field in enumerate(IQ_MOMENT_RECORD_DTYPE.names or ()):
            moments[field] = np.arange(512, dtype=np.uint32) + word_index * 1000
        moments.tofile(moment_path)
        moment_meta_path = Path(str(moment_path) + ".json")
        moment_addresses = [
            "0x60000580", "0x60000584", "0x60000588", "0x6000058C",
        ]
        moment_meta_path.write_text(json.dumps({
            "format": "SDR8266-RX-IQ-RAW-U32X4-v1",
            "sample_count": int(moments.size),
            "iq_sample_stride": 8,
            "register_addresses": moment_addresses,
            "field_semantics_verified": False,
            "paired_iq_file": iq_path.name,
            "raw_sha256": _sha(moment_path),
        }) + "\n", encoding="utf-8")

        receipt_path = Path(str(prefix) + ".capture.json")
        receipt_path.write_text(json.dumps({
            "claim_class": "PHYSICAL",
            "result": "PASS",
            "device_alias": "Board A",
            "firmware": {"firmware": "sdr8266-rx-iqest", "version": "0.1.10"},
            "sample_count": 4096,
            "estimator_window_k": 11,
            "complex_file": iq_path.name,
            "complex_sha256": _sha(iq_path),
            "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
            "gap_count": 0,
            "dropped_samples": 0,
            "e4_series": {
                "raw_file": e4_path.name,
                "raw_sha256": _sha(e4_path),
                "metadata_file": e4_meta_path.name,
                "metadata_sha256": _sha(e4_meta_path),
                "sample_count": int(e4.size),
                "sample_rate_hz_derived": e4_rate,
            },
            "rx_iq_moment_register_series": {
                "raw_file": moment_path.name,
                "raw_sha256": _sha(moment_path),
                "metadata_file": moment_meta_path.name,
                "metadata_sha256": _sha(moment_meta_path),
                "sample_count": int(moments.size),
                "sample_stride": 8,
                "register_addresses": moment_addresses,
                "field_semantics_verified": False,
            },
            "transmission_control": {
                "configuration": {
                    "frame_profile_id": profile_id,
                    "frame_hex": frame.hex(),
                },
            },
        }, indent=2) + "\n", encoding="utf-8")
        return receipt_path, e4_path

    def test_replay_decodes_each_allowlisted_crc_valid_profile_offline(self):
        self.assertEqual(FIXED_FRAME.hex(), "55d301a5f5")
        for profile_id, frame in ASK_FRAME_PROFILES.items():
            with self.subTest(profile_id=profile_id), tempfile.TemporaryDirectory() as temp:
                capture_path, _ = self._capture(Path(temp), profile_id)
                replay = replay_ask_capture(capture_path)

            self.assertEqual(replay["result"], "PASS")
            self.assertEqual(replay["capture_integrity"], "PASS")
            self.assertEqual(replay["fixed_frame_decoding"], "PASS")
            self.assertEqual(replay["selected_metric"], "e4_raw_register")
            self.assertEqual(replay["selected_decode"]["decoded_bytes"], frame[1:].hex())
            self.assertTrue(replay["selected_decode"]["crc_valid"])
            self.assertEqual(replay["frame_profile_id"], profile_id)
            self.assertEqual(replay["expected_frame_hex"], frame.hex())
            self.assertFalse(replay["hardware_accessed"])
            self.assertEqual(replay["raw_rx_iq_moment_snapshots"]["sample_count"], 512)
            self.assertFalse(replay["raw_rx_iq_moment_snapshots"]["field_semantics_verified"])

    def test_replay_rejects_profile_id_frame_disagreement(self):
        with tempfile.TemporaryDirectory() as temp:
            capture_path, _ = self._capture(Path(temp), 1)
            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            capture["transmission_control"]["configuration"]["frame_hex"] = FIXED_FRAME.hex()
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "profile ID and frame bytes"):
                replay_ask_capture(capture_path)

    def test_baseline_replay_accepts_explicit_profile_and_records_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            capture_path, _ = self._capture(Path(temp), 1)
            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            capture.pop("transmission_control")
            capture_path.write_text(json.dumps(capture), encoding="utf-8")
            replay = replay_ask_capture(capture_path, expected_profile_id=1)

        self.assertEqual(replay["result"], "PASS")
        self.assertEqual(replay["frame_profile_id"], 1)
        self.assertEqual(replay["profile_selection"], "explicit-operator-override")
        self.assertEqual(replay["selected_decode"]["decoded_bytes"], ASK_FRAME_PROFILES[1][1:].hex())

    def test_replay_rejects_override_conflicting_with_active_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            capture_path, _ = self._capture(Path(temp), 1)
            with self.assertRaisesRegex(ValueError, "does not match capture transmission metadata"):
                replay_ask_capture(capture_path, expected_profile_id=0)

    def test_replay_rejects_modified_e4_sample_file(self):
        with tempfile.TemporaryDirectory() as temp:
            capture_path, e4_path = self._capture(Path(temp))
            raw = bytearray(e4_path.read_bytes())
            raw[-1] ^= 1
            e4_path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "E4 input SHA-256"):
                replay_ask_capture(capture_path)

    def test_replay_rejects_modified_rx_iq_moment_sample_file(self):
        with tempfile.TemporaryDirectory() as temp:
            capture_path, _ = self._capture(Path(temp))
            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            moment_path = capture_path.parent / capture[
                "rx_iq_moment_register_series"]["raw_file"]
            raw = bytearray(moment_path.read_bytes())
            raw[-1] ^= 1
            moment_path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "RX_IQ moment input SHA-256"):
                replay_ask_capture(capture_path)


if __name__ == "__main__":
    unittest.main()
