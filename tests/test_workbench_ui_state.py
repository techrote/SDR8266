import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from workbench import SDRWorkbench


class _Widget:
    def __init__(self):
        self.state = "normal"
        self.exists = True
        self.configurations = []

    def winfo_exists(self):
        return self.exists

    def configure(self, **kwargs):
        self.configurations.append(kwargs)
        self.state = kwargs.get("state", self.state)


class _Variable:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class WorkbenchUiStateTests(unittest.TestCase):
    def test_capture_disables_and_restores_all_source_replacement_actions(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        capture_action, open_iq, synthetic, capture_button = (_Widget() for _ in range(4))
        app.capture_busy = False
        app.capture_action_button = capture_action
        app._source_action_buttons = [open_iq, synthetic]
        app._capture_button = capture_button

        app._set_capture_busy(True)

        self.assertTrue(app.capture_busy)
        self.assertEqual([button.state for button in
                          (capture_action, open_iq, synthetic, capture_button)],
                         ["disabled"] * 4)

        app._set_capture_busy(False)

        self.assertFalse(app.capture_busy)
        self.assertEqual([button.state for button in
                          (capture_action, open_iq, synthetic, capture_button)],
                         ["normal"] * 4)

    def test_programmatic_input_replacement_is_rejected_during_capture(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = True

        with patch("workbench.filedialog.askopenfilename") as choose_file:
            app.load_file()
        choose_file.assert_not_called()

        app.make_synthetic()
        self.assertTrue(app.capture_busy)
        self.assertFalse(hasattr(app, "iq"))

    def test_clear_id_cancels_pending_request_and_ignores_late_reply(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app._identity_generation = 1
        app.serial_state = "connecting"
        app.serial_info = None
        app.last_exchange = None
        app.port_var = _Variable("COM21")
        app.device_state_label = _Widget()
        app.status_var = _Variable("Replay mode")
        app._verify_id_button = _Widget()
        messages = []
        app._log = messages.append

        app.disconnect_device()
        app._connect_result(1, "COM21", {"chip": "ESP8266EX"}, {"reply": "OK"}, None)

        self.assertEqual(app._identity_generation, 2)
        self.assertEqual(app.serial_state, "offline")
        self.assertIsNone(app.serial_info)
        self.assertIsNone(app.last_exchange)
        self.assertEqual(app.device_state_label.configurations[-1],
                         {"text": "Offline · replay ready", "foreground": "#3a6b41"})
        self.assertEqual(app.status_var.value, "Replay mode · no board required")
        self.assertEqual(app._verify_id_button.state, "normal")
        self.assertEqual(len(messages), 1)

    def test_identity_reply_for_previous_port_is_discarded(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app._identity_generation = 4
        app.serial_state = "connecting"
        app.serial_info = None
        app.last_exchange = None
        app.port_var = _Variable("COM24")
        app.device_state_label = _Widget()
        app.status_var = _Variable("Checking COM21")
        app._verify_id_button = _Widget()
        messages = []
        app._log = messages.append

        app._connect_result(4, "COM21", {"chip": "ESP8266EX"}, {"reply": "OK"}, None)

        self.assertEqual(app.serial_state, "offline")
        self.assertIsNone(app.serial_info)
        self.assertIsNone(app.last_exchange)
        self.assertIn("changed", app.status_var.value)
        self.assertEqual(app._verify_id_button.state, "normal")
        self.assertEqual(len(messages), 1)


if __name__ == "__main__":
    unittest.main()
