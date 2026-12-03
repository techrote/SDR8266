from __future__ import annotations

import unittest

from tools.qualify_audio_replay import run


class AudioReplayQualificationTests(unittest.TestCase):
    def test_receipt_checks_one_millisecond_boundary_before_output_rounding(self):
        receipt = run()
        self.assertEqual(receipt["schema"], "SDR8266-AUDIO-REPLAY-QUALIFICATION-2")
        self.assertEqual(receipt["status"], "PASS")
        self.assertFalse(receipt["hardware_used"])

        boundary = receipt["cases"]["one_millisecond_boundary"]
        below = boundary["just_below_1ms"]
        at = boundary["at_1ms"]
        self.assertEqual(below["observed_disposition"], "TOO-SHORT")
        self.assertEqual(below["output_duration_s"], 0.001)
        self.assertEqual(at["observed_disposition"], "READY")
        self.assertEqual(at["source_duration_s"], 0.001)


if __name__ == "__main__":
    unittest.main()
