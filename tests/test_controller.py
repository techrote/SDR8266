import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.controller import MockOutput, OfflineExperimentController, State


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.output = MockOutput()
        self.controller = OfflineExperimentController(self.output, self.clock)

    def test_startup_is_off_and_ack_is_required(self):
        self.assertEqual(self.controller.state, State.DISARMED)
        self.assertFalse(self.output.enabled)
        with self.assertRaises(PermissionError):
            self.controller.arm("yes", 1)
        self.assertFalse(self.output.enabled)

    def test_expiry_disconnect_reset_and_emergency_stop(self):
        self.controller.arm(self.controller.ACK, 1.0)
        self.assertTrue(self.output.enabled)
        self.clock.advance(0.3)
        self.assertTrue(self.controller.heartbeat())
        self.clock.advance(0.51)
        self.assertEqual(self.controller.poll(), State.DISARMED)
        self.assertFalse(self.output.enabled)
        self.controller.arm(self.controller.ACK, 1.0)
        self.controller.disconnect()
        self.assertEqual(self.controller.reason, "disconnect")
        self.controller.arm(self.controller.ACK, 1.0)
        self.controller.reset()
        self.assertFalse(self.output.enabled)

    def test_duration_is_bounded_and_timeout_disarms(self):
        with self.assertRaises(ValueError):
            self.controller.arm(self.controller.ACK, 2.1)
        self.controller.arm(self.controller.ACK, 1.0)
        self.clock.advance(1.01)
        self.assertEqual(self.controller.poll(), State.DISARMED)
        self.assertEqual(self.controller.reason, "session timeout")


if __name__ == "__main__":
    unittest.main()
