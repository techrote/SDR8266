import sys
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.serialbench import _connect, _redacted_info_line


class SerialbenchTests(unittest.TestCase):
    def test_connect_deasserts_control_lines_before_open(self):
        events = []

        class FakeSerial:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self._dtr = True
                self._rts = True
                self._port = None

            @property
            def dtr(self):
                return self._dtr

            @dtr.setter
            def dtr(self, value):
                self._dtr = value
                events.append(("dtr", value))

            @property
            def rts(self):
                return self._rts

            @rts.setter
            def rts(self, value):
                self._rts = value
                events.append(("rts", value))

            @property
            def port(self):
                return self._port

            @port.setter
            def port(self, value):
                self._port = value
                events.append(("port", value))

            def open(self):
                events.append(("open", self._dtr, self._rts, self._port))

            def close(self):
                events.append(("close",))

        fake = FakeSerial()
        with patch("sdr8266.serialbench.validate_candidate") as validate, \
             patch("sdr8266.serialbench.serial.Serial", return_value=fake) as serial_open:
            result = _connect("COM21", 115200, timeout=0.25)

        self.assertIs(result, fake)
        validate.assert_called_once_with("COM21")
        serial_open.assert_called_once_with(
            port=None, baudrate=115200, timeout=0.25, write_timeout=0.25,
            stopbits=1, rtscts=False, dsrdtr=False)
        self.assertEqual(events, [
            ("dtr", False),
            ("rts", False),
            ("port", "COM21"),
            ("open", False, False, "COM21"),
        ])

    def test_connect_does_not_construct_serial_for_unrecognized_port(self):
        with patch("sdr8266.serialbench.validate_candidate",
                   side_effect=RuntimeError("not a CH340 candidate")), \
             patch("sdr8266.serialbench.serial.Serial") as serial_open:
            with self.assertRaisesRegex(RuntimeError, "not a CH340 candidate"):
                _connect("COM16", 115200)
        serial_open.assert_not_called()

    def test_connect_keeps_an_explicit_write_timeout(self):
        with patch("sdr8266.serialbench.validate_candidate"), \
             patch("sdr8266.serialbench.serial.Serial") as serial_open:
            _connect("COM24", 115200, timeout=0.05, write_timeout=1.0)
        self.assertEqual(serial_open.call_args.kwargs["timeout"], 0.05)
        self.assertEqual(serial_open.call_args.kwargs["write_timeout"], 1.0)

    def test_info_exchange_redacts_unique_chip_and_flash_ids(self):
        raw = (b'{"type":"info","chip_id":"private-chip",'
               b'"flash_chip_id":"private-flash","radio":"off"}\r\n')
        cleaned = _redacted_info_line(raw)
        self.assertIn('"chip_id":"<redacted>"', cleaned)
        self.assertIn('"flash_chip_id":"<redacted>"', cleaned)
        self.assertNotIn("private-chip", cleaned)
        self.assertNotIn("private-flash", cleaned)
        self.assertIn('"radio":"off"', cleaned)


if __name__ == "__main__":
    unittest.main()
