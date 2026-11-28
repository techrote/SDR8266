"""End-to-end public interfaces, including capture replay and real TUI actions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))


class CLITests(unittest.TestCase):
    def call(self, *args, success=True):
        proc = subprocess.run([sys.executable, str(ROOT / "tools/bytebang.py"), *map(str, args)],
                              cwd=ROOT, capture_output=True, text=True, timeout=90)
        self.assertEqual(proc.returncode == 0, success, proc.stderr + proc.stdout[-2000:])
        return proc

    def test_render_verify_replay_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "render"
            self.call("render", "--profile", "pal625", "--width", 64, "--height", 48,
                      "--output", target)
            capture = target / "frame-000000"
            verified = json.loads(self.call("verify", "--input", capture).stdout)
            self.assertEqual(verified["integrity"], "PASS")
            self.call("replay", "--input", capture, "--width", 64, "--height", 48,
                      "--output", Path(tmp) / "decoded.png")
            raw = capture / "waveform.bits"
            bits = bytearray(raw.read_bytes())
            bits[len(bits)//2] ^= 1
            raw.write_bytes(bits)
            self.call("verify", "--input", capture, success=False)

    def test_tui_keys_change_config_benchmark_and_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.call("tui", "--profile", "tal", "--width", 64, "--height", 48,
                             "--ticks", 6, "--script", "3,2,1,B,C,X", "--output", tmp)
            self.assertIn("SOURCE SIMULATION", proc.stdout)
            self.assertIn("SCENE GATE", proc.stdout)
            self.assertTrue(list(Path(tmp).glob("benchmark-*.json")))
            capture = Path(tmp) / "capture-0000"
            manifest = json.loads((capture / "manifest.json").read_text())
            self.assertEqual(manifest["metadata"]["encoder"], "pwm")
            self.assertEqual(manifest["metadata"]["scene"], "gate")
            self.assertTrue((capture / "decoded.png").is_file())

    def test_custom_tal_receiver_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "tal.json"
            config.write_text(json.dumps({"profile": "tal", "width": 64, "height": 48,
                              "line_us": 80, "active_start_us": 12, "active_end_us": 76,
                              "active_start_line": 20, "line_repeat": 2, "reverse_x": True}))
            self.call("render", "--config", config, "--output", Path(tmp) / "custom")
            self.call("decode", "--config", config, "--input", Path(tmp) / "custom/frame-000000",
                      "--output", Path(tmp) / "custom-decoded.png")
            self.call("tui", "--mode", "replay", "--config", config,
                      "--input", Path(tmp) / "custom/frame-000000", "--ticks", 2,
                      "--script", "C,X", "--output", Path(tmp) / "tui-replay")
            replay = json.loads((Path(tmp) / "tui-replay/capture-0000/replay.json").read_text())
            hints = replay["diagnostics"]["decoder_hints"]
            self.assertEqual(hints["tal_active_lines"], 96)
            self.assertEqual(hints["tal_active_start_line"], 20)
            self.assertEqual(hints["active_start_us"], 12)

    def test_serial_run_admission_and_output_reservation_precede_port_open(self):
        from bytebang.cli import main
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("bytebang.device.open_serial") as opened:
                self.assertEqual(main(["device", "run", "--port", "COM-not-authorized", "--output", str(Path(tmp)/"receipt.json")]), 2)
                opened.assert_not_called()
                blocker = Path(tmp) / "file-not-directory"
                blocker.write_text("preserve")
                self.assertEqual(main(["device", "run", "--port", "COM-never-open", "--allow-digital-stream",
                    "--expect-chip", "ESP8266", "--expect-backend", "I2S-SLC-INTERNAL",
                    "--output", str(blocker / "receipt.json")]), 2)
                opened.assert_not_called()

    def test_radio_erasure_output_and_invalid_args(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "radio"
            self.call("radio-model", "--drop", 1, "--output", out)
            report = json.loads((out / "radio-model.json").read_text())
            self.assertEqual(report["crc_accepted_lines"], 0)
            self.assertIsNone(report["conditional_payload_ber"])
            self.call("render", "--width", 10000, "--output", Path(tmp) / "bad", success=False)
            self.call("tui", "--ticks", -1, success=False)

    def test_custom_geometry_is_not_silently_discarded_by_device_configure(self):
        from bytebang.cli import main
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "custom.json"
            config.write_text(json.dumps({"profile": "tal", "width": 64, "height": 48,
                                           "line_repeat": 2, "reverse_x": True}))
            with mock.patch("bytebang.device.open_serial") as opened:
                result = main(["device", "configure", "--port", "COM-never-open", "--config", str(config),
                               "--expect-chip", "ESP32-S3", "--expect-backend", "I2S-DMA"])
                self.assertEqual(result, 2)
                opened.assert_not_called()

    def test_explicit_run_configuration_is_applied_on_the_same_connection(self):
        from bytebang.cli import main
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("bytebang.device.open_serial"), mock.patch("bytebang.device.DeviceClient") as client:
                client.return_value.run.return_value = {"result": "TEST_FIXTURE"}
                result = main(["device", "run", "--port", "COM-fixture", "--allow-digital-stream",
                    "--expect-chip", "ESP32-S3", "--expect-backend", "I2S-DMA", "--profile", "tal",
                    "--scene", "gate", "--encoder", "pdm", "--width", "64", "--height", "48",
                    "--sample-rate", "4000000", "--output", str(Path(tmp) / "receipt.json")])
                self.assertEqual(result, 0)
                config = client.return_value.run.call_args.kwargs["config"]
                self.assertEqual(config, {"profile": "tal", "scene": "gate", "encoder": "pdm",
                                          "width": 64, "height": 48, "bitrate": 4000000})


if __name__ == "__main__":
    unittest.main()
