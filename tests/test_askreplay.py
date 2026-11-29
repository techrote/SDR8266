import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.ask import FIXED_FRAME, frame_bits
from sdr8266.askreplay import replay_ask_capture
from sdr8266.formats import write_cf32


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AskReplayTests(unittest.TestCase):
    def _capture(self, root: Path) -> tuple[Path, Path]:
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
        for index, bit in enumerate(frame_bits()):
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
        }, indent=2) + "\n", encoding="utf-8")
        return receipt_path, e4_path

    def test_replay_decodes_crc_valid_e4_frame_and_never_accesses_hardware(self):
        with tempfile.TemporaryDirectory() as temp:
            capture_path, _ = self._capture(Path(temp))
            replay = replay_ask_capture(capture_path)

        self.assertEqual(FIXED_FRAME.hex(), "55d301a5f5")
        self.assertEqual(replay["result"], "PASS")
        self.assertEqual(replay["capture_integrity"], "PASS")
        self.assertEqual(replay["fixed_frame_decoding"], "PASS")
        self.assertEqual(replay["selected_metric"], "e4_raw_register")
        self.assertEqual(replay["selected_decode"]["decoded_bytes"], "d301a5f5")
        self.assertTrue(replay["selected_decode"]["crc_valid"])
        self.assertFalse(replay["hardware_accessed"])

    def test_replay_rejects_modified_e4_sample_file(self):
        with tempfile.TemporaryDirectory() as temp:
            capture_path, e4_path = self._capture(Path(temp))
            raw = bytearray(e4_path.read_bytes())
            raw[-1] ^= 1
            e4_path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "E4 input SHA-256"):
                replay_ask_capture(capture_path)


if __name__ == "__main__":
    unittest.main()
