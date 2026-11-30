import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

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


class _Root:
    def __init__(self):
        self.callbacks = []

    def after(self, _delay_ms, callback):
        self.callbacks.append(callback)


class _DeferredThread:
    instances = []

    def __init__(self, target, daemon=False):
        self.target = target
        self.daemon = daemon
        self.instances.append(self)

    def start(self):
        pass


class _Fixtures:
    def __init__(self, iq, metadata):
        self.iq = iq
        self.metadata = metadata

    def make_fixture(self, *_args):
        return self.iq, self.metadata


class WorkbenchUiStateTests(unittest.TestCase):
    def test_capture_disables_capture_actions_but_keeps_replay_selection_available(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        capture_action, open_iq, synthetic, capture_button, verify_id = (
            _Widget() for _ in range(5)
        )
        app.capture_busy = False
        app.capture_action_button = capture_action
        app._capture_button = capture_button
        app._verify_id_button = verify_id

        app._set_capture_busy(True)

        self.assertTrue(app.capture_busy)
        self.assertEqual([button.state for button in
                          (capture_action, open_iq, synthetic, capture_button, verify_id)],
                         ["disabled", "normal", "normal", "disabled", "disabled"])

        app._set_capture_busy(False)

        self.assertFalse(app.capture_busy)
        self.assertEqual([button.state for button in
                          (capture_action, open_iq, synthetic, capture_button, verify_id)],
                         ["normal"] * 5)

    def test_capture_waits_until_verify_id_closes_receiver_port(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = False
        app.serial_state = "connecting"
        app._capture_status_var = _Variable("ready")
        app._diag_text = None
        app.logs = []
        app._log = app.logs.append

        with patch("workbench.threading.Thread") as thread:
            app._start_owned_capture(None, None, None, None, None, None, None, None)

        thread.assert_not_called()
        self.assertFalse(app.capture_busy)
        self.assertEqual(app._capture_status_var.get(),
                         "Wait for Verify ID to finish before capturing.")
        self.assertEqual(app.logs, ["Wait for Verify ID to finish before capturing."])

    def test_new_synthetic_samples_survive_older_capture_completion(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = False
        app._sample_generation = 0
        app._capture_previous_status = None
        app.capture_action_button = _Widget()
        app._capture_button = _Widget()
        app._verify_id_button = _Widget()
        app._capture_status_var = _Variable("ready")
        app._diag_text = None
        app.logs = []
        app.root = _Root()
        app.repo_root = ROOT
        app.capture_with_operator_source = Mock(return_value={
            "result": "PASS",
            "complex_file": "older-capture.cf32",
            "receipt_file": "evidence/physical/rx/older-capture.capture.json",
        })
        app.read_cf32 = Mock(side_effect=AssertionError("stale I/Q must not be loaded"))
        app.serial_info = {"firmware": "diagnostic"}
        app.serial_state = "identified-diagnostic"
        app.last_exchange = {"operation": "prior INFO"}
        app.iq = [99 + 0j]
        app.metadata = {"sample_rate_hz": 1000}
        app.rate = 1000.0
        app.source_name = "older replay"
        app.data_origin = "REPLAY"
        app.capture_receipt = None
        app.status_var = _Variable("REPLAY · older replay active")
        app.mode_var = _Variable("AM")
        app.deviation_var = _Variable("1500")
        app.cutoff_var = _Variable("3000")
        app.offset_var = _Variable("0")
        synthetic_iq = [1 + 2j, 3 + 4j]
        synthetic_metadata = {"sample_rate_hz": 24000.0}
        app.fixtures = _Fixtures(synthetic_iq, synthetic_metadata)
        app.apply = lambda: app.status_var.set("SYNTHETIC · new replay active")
        dialog = _Widget()

        _DeferredThread.instances = []
        with patch("workbench.threading.Thread", _DeferredThread):
            app._start_owned_capture(
                dialog, _Variable("A"), _Variable("COM21"),
                _Variable("B"), _Variable("COM24"),
                _Variable("1024"), _Variable("12"), _Variable(True),
            )
            self.assertTrue(app.capture_busy)
            self.assertEqual(app.capture_action_button.state, "disabled")
            self.assertEqual(app._capture_button.state, "disabled")

            # A newer replay set can be selected while the serial worker waits.
            app.make_synthetic()
            _DeferredThread.instances[-1].target()

        self.assertEqual(len(app.root.callbacks), 1)
        app.root.callbacks.pop(0)()

        self.assertIs(app.iq, synthetic_iq)
        self.assertIs(app.metadata, synthetic_metadata)
        self.assertEqual(app.data_origin, "SYNTHETIC")
        self.assertTrue(app.source_name.startswith("Original synthetic"))
        self.assertEqual(app.status_var.get(), "SYNTHETIC · new replay active")
        self.assertEqual(app._capture_status_var.get(),
                         "PASS · current synthetic sample set retained; capture result is in diagnostics")
        self.assertIsNone(app.capture_receipt)
        self.assertEqual(app.last_exchange["capture_receipt"]["result"], "PASS")
        self.assertIsNone(app.serial_info)
        self.assertEqual(app.serial_state, "offline")
        self.assertFalse(app.capture_busy)
        self.assertEqual(app.capture_action_button.state, "normal")
        self.assertEqual(app._capture_button.state, "normal")
        app.read_cf32.assert_not_called()

    def test_failed_older_capture_does_not_replace_new_replay_receipt_or_status(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = True
        app._sample_generation = 5
        app.capture_action_button = _Widget()
        app._capture_button = _Widget()
        app._verify_id_button = _Widget()
        app._capture_status_var = _Variable("capturing")
        app._diag_text = None
        app.logs = []
        app._log = app.logs.append
        app.serial_info = {"chip": "ESP8266EX"}
        app.serial_state = "identified-diagnostic"
        app.last_exchange = None
        app.iq = np.asarray([1 + 1j])
        app.metadata = {"sample_rate_hz": 12000.0}
        app.rate = 12000.0
        app.source_name = "new-replay.cf32"
        app.data_origin = "REPLAY"
        replay_receipt = {"result": "PASS", "origin": "new replay"}
        app.capture_receipt = replay_receipt
        app.status_var = _Variable("REPLAY · new-replay.cf32 active")
        app._capture_previous_status = "SYNTHETIC · prior input active"
        dialog = _Widget()
        old_capture = {
            "result": "FAIL",
            "failure": {"message": "old receiver timeout"},
        }

        with patch("workbench.messagebox.showerror") as show_error:
            app._finish_owned_capture(dialog, old_capture, "A", 1024, 12, 4)

        self.assertIs(app.capture_receipt, replay_receipt)
        self.assertEqual(app.status_var.get(), "REPLAY · new-replay.cf32 active")
        self.assertEqual(app._capture_status_var.get(),
                         "FAIL · current replay sample set retained; capture result is in diagnostics · old receiver timeout")
        self.assertEqual(app.last_exchange["capture_receipt"], old_capture)
        self.assertEqual(app.serial_state, "offline")
        self.assertFalse(app.capture_busy)
        self.assertIsNone(app._capture_previous_status)
        show_error.assert_not_called()

    def test_open_iq_advances_sample_generation_during_capture(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = True
        app._sample_generation = 7
        app.read_cf32 = Mock(return_value=(
            np.asarray([5 + 6j], dtype=np.complex128), {"sample_rate_hz": 12000.0},
        ))
        app.iq = [1 + 0j]
        app.metadata = {"sample_rate_hz": 24000.0}
        app.rate = 24000.0
        app.source_name = "old synthetic"
        app.data_origin = "SYNTHETIC"
        app.capture_receipt = None
        app.logs = []
        app._diag_text = None
        app._log = lambda message: app.logs.append(message)
        app.apply = Mock()

        with patch("workbench.filedialog.askopenfilename",
                   return_value="new-capture.cf32") as choose_file, \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()

        choose_file.assert_called_once()
        show_error.assert_not_called()
        app.read_cf32.assert_called_once_with("new-capture.cf32")
        self.assertEqual(app._sample_generation, 8)
        self.assertTrue(np.array_equal(app.iq, np.asarray([5 + 6j])))
        self.assertEqual(app.data_origin, "REPLAY")
        self.assertEqual(app.source_name, "new-capture.cf32")
        app.apply.assert_called_once()

    def test_open_cap20_uses_validated_decoder_and_retains_capture_receipt(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = False
        app._sample_generation = 2
        iq = np.asarray([1 + 2j, 3 + 4j], dtype=np.complex64)
        capture_receipt = {"result": "PASS", "payload_sha256": "abc"}
        metadata = {
            "sample_rate_hz": 40_000_000.0,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "continuity_status": "finite snapshot; clock unmeasured",
            "source_capture_receipt": capture_receipt,
        }
        app.read_cap20 = Mock(return_value=(iq, metadata))
        app.read_cf32 = Mock(side_effect=AssertionError("CAP20 must not use CF32 reader"))
        app.iq = np.asarray([9 + 9j])
        app.metadata = {"sample_rate_hz": 24000.0}
        app.rate = 24000.0
        app.source_name = "old.cf32"
        app.data_origin = "SYNTHETIC"
        app.capture_receipt = None
        app.logs = []
        app._diag_text = None
        app._log = app.logs.append
        app.apply = Mock()

        with patch("workbench.filedialog.askopenfilename",
                   return_value="capture.cap20") as choose_file, \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()

        choose_file.assert_called_once()
        self.assertIn("*.cap20", str(choose_file.call_args.kwargs["filetypes"]))
        app.read_cap20.assert_called_once_with("capture.cap20")
        app.read_cf32.assert_not_called()
        show_error.assert_not_called()
        self.assertEqual(app._sample_generation, 3)
        np.testing.assert_array_equal(app.iq, iq)
        self.assertEqual(app.data_origin, "CAPTURE REPLAY")
        self.assertEqual(app.source_name, "capture.cap20")
        self.assertIs(app.capture_receipt, capture_receipt)
        self.assertIn("40 MS/s (assumed)", app.logs[-1])
        app.apply.assert_called_once()

    def test_open_raw32_uses_validated_decoder_and_retains_capture_receipt(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.capture_busy = False
        app._sample_generation = 2
        app._frequency_view_limits = None
        iq = np.asarray([1 + 2j, 3 + 4j], dtype=np.complex64)
        capture_receipt = {"result": "PASS", "payload_sha256": "abc"}
        metadata = {
            "sample_rate_hz": 40_000_000.0,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "continuity_status": "finite snapshot; clock unmeasured",
            "source_capture_receipt": capture_receipt,
        }
        app.read_raw32 = Mock(return_value=(iq, metadata))
        app.read_cap20 = Mock(side_effect=AssertionError("RAW32 must not use CAP20 reader"))
        app.read_cf32 = Mock(side_effect=AssertionError("RAW32 must not use CF32 reader"))
        app.iq = np.asarray([9 + 9j])
        app.metadata = {"sample_rate_hz": 24000.0}
        app.rate = 24000.0
        app.source_name = "old.cf32"
        app.data_origin = "SYNTHETIC"
        app.capture_receipt = None
        app.logs = []
        app._diag_text = None
        app._log = app.logs.append
        app.apply = Mock()

        with patch("workbench.filedialog.askopenfilename",
                   return_value="capture.raw32") as choose_file, \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()

        choose_file.assert_called_once()
        self.assertIn("*.raw32", str(choose_file.call_args.kwargs["filetypes"]))
        app.read_raw32.assert_called_once_with("capture.raw32")
        app.read_cap20.assert_not_called()
        app.read_cf32.assert_not_called()
        show_error.assert_not_called()
        self.assertEqual(app._sample_generation, 3)
        np.testing.assert_array_equal(app.iq, iq)
        self.assertEqual(app.data_origin, "RAW32 CAPTURE REPLAY")
        self.assertEqual(app.source_name, "capture.raw32")
        self.assertIs(app.capture_receipt, capture_receipt)
        self.assertIn("40 MS/s (assumed)", app.logs[-1])
        app.apply.assert_called_once()

    def test_failed_cap20_open_preserves_current_samples(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app._sample_generation = 5
        previous_iq = np.asarray([5 + 6j])
        previous_metadata = {"sample_rate_hz": 12000.0}
        previous_receipt = {"result": "PASS", "origin": "current"}
        app.iq = previous_iq
        app.metadata = previous_metadata
        app.rate = 12000.0
        app.source_name = "current.cf32"
        app.data_origin = "REPLAY"
        app.capture_receipt = previous_receipt
        app.read_cap20 = Mock(side_effect=ValueError("payload SHA-256 mismatch"))
        app.read_cf32 = Mock()
        app.logs = []
        app._diag_text = None
        app._log = app.logs.append

        with patch("workbench.filedialog.askopenfilename", return_value="bad.cap20"), \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()

        self.assertIs(app.iq, previous_iq)
        self.assertIs(app.metadata, previous_metadata)
        self.assertEqual(app.rate, 12000.0)
        self.assertEqual(app._sample_generation, 5)
        self.assertEqual(app.source_name, "current.cf32")
        self.assertEqual(app.data_origin, "REPLAY")
        self.assertIs(app.capture_receipt, previous_receipt)
        self.assertIn("payload SHA-256 mismatch", app.logs[-1])
        show_error.assert_called_once()

    def test_failed_raw32_open_preserves_current_samples(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app._sample_generation = 5
        previous_iq = np.asarray([5 + 6j])
        previous_metadata = {"sample_rate_hz": 12000.0}
        previous_receipt = {"result": "PASS", "origin": "current"}
        app.iq = previous_iq
        app.metadata = previous_metadata
        app.rate = 12000.0
        app.source_name = "current.cf32"
        app.data_origin = "REPLAY"
        app.capture_receipt = previous_receipt
        app.read_raw32 = Mock(side_effect=ValueError("RAW32 payload SHA-256 mismatch"))
        app.read_cap20 = Mock()
        app.read_cf32 = Mock()
        app.logs = []
        app._diag_text = None
        app._log = app.logs.append
        app.apply = Mock()

        with patch("workbench.filedialog.askopenfilename", return_value="bad.raw32"), \
             patch("workbench.messagebox.showerror") as show_error:
            app.load_file()

        self.assertIs(app.iq, previous_iq)
        self.assertIs(app.metadata, previous_metadata)
        self.assertEqual(app.rate, 12000.0)
        self.assertEqual(app._sample_generation, 5)
        self.assertEqual(app.source_name, "current.cf32")
        self.assertEqual(app.data_origin, "REPLAY")
        self.assertIs(app.capture_receipt, previous_receipt)
        self.assertIn("RAW32 payload SHA-256 mismatch", app.logs[-1])
        app.read_raw32.assert_called_once_with("bad.raw32")
        app.read_cap20.assert_not_called()
        app.read_cf32.assert_not_called()
        app.apply.assert_not_called()
        show_error.assert_called_once()

    def test_assumed_rate_basis_is_explicit_in_workbench(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app.rate = 40_000_000.0
        app.metadata = {
            "sample_rate_hz_user_supplied": app.rate,
            "sample_rate_is_physical_measurement": False,
            "gap_count": None,
            "dropped_samples": None,
        }
        app.data_origin = "CAPTURE REPLAY"

        self.assertEqual(app._sample_rate_display(), "40 MS/s")
        self.assertEqual(app._sample_rate_basis_label(), "assumed")

    def test_clear_id_ignores_deferred_verify_id_worker_result(self):
        app = SDRWorkbench.__new__(SDRWorkbench)
        app._identity_generation = 0
        app.serial_state = "offline"
        app.serial_info = None
        app.last_exchange = None
        app.port_var = _Variable("COM21")
        app.device_state_label = _Widget()
        app.status_var = _Variable("Replay mode")
        app._verify_id_button = _Widget()
        app.root = _Root()
        app._diag_text = None
        app.logs = []
        app.identify_exchange = lambda port, baud: (
            {"chip": "ESP8266EX", "cpu_mhz": 80},
            {"request": "INFO", "response": "OK"},
        )
        _DeferredThread.instances = []
        with patch("workbench.threading.Thread", _DeferredThread):
            app.connect_device()
            self.assertEqual(app.serial_state, "connecting")
            _DeferredThread.instances[-1].target()
            self.assertEqual(len(app.root.callbacks), 1)
            app.disconnect_device()

        self.assertEqual(len(app.root.callbacks), 1)
        app.root.callbacks.pop(0)()

        self.assertEqual(app._identity_generation, 2)
        self.assertEqual(app.serial_state, "offline")
        self.assertIsNone(app.serial_info)
        self.assertIsNone(app.last_exchange)
        self.assertEqual(app.device_state_label.configurations[-1],
                         {"text": "Offline · replay ready", "foreground": "#3a6b41"})
        self.assertEqual(app.status_var.value, "Replay mode · no board required")
        self.assertEqual(app._verify_id_button.state, "normal")
        self.assertIn("Cleared the displayed identity", app.logs[-1])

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
