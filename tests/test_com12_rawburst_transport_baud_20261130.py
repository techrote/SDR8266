from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.analyze_com12_rawburst_transport_baud_20261130 import (  # noqa: E402
    HIGH_GROUP,
    LOW_GROUP,
    analyze,
)


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _device(version: str) -> dict:
    return {
        "firmware": "sdr8266-rawburst",
        "version": version,
        "chip": "ESP8266EX",
        "cpu_mhz": 160,
        "flash_bytes": 4_194_304,
        "capture_map_safe": True,
        "rx_pll_offset_readback_available": False,
    }


def _status(version: str, baud: int, *, host: bool = True) -> dict:
    result = {
        "result": "PASS",
        "port": "COM12",
        "firmware": {
            "firmware": "sdr8266-rawburst",
            "version": version,
            "chip": "ESP8266EX",
            "flash_bytes": 4_194_304,
            "map_safe": True,
            "radio": "off",
        },
        "rf_stimulus_used": False,
    }
    if host:
        result["host_serial"] = {"baud": baud, "format": "8N1"}
    return result


def _controlled_tx_control(*, shutdown: bool = True) -> dict:
    return {
        "start": {
            "initial_firmware": {
                "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18",
            },
            "start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30",
            "arm_ack": "TX_ARMED channel=1 arm_ms=5000",
        },
        "capture_gate_check": {
            "tx_active_readback": True,
            "tone_gate_register_readback": True,
        },
        "finish": {
            "shutdown_checks_passed": shutdown,
            "pll_offset_center_restore_verified": shutdown,
            "final_firmware": {
                "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18",
                "radio": "off" if shutdown else "on",
                "shutdown_checks_passed": shutdown,
                "tone_gate_off_readback": shutdown,
                "pbus_teardown_ok": shutdown,
                "manual_mode_off_readback": shutdown,
                "wifi_off_readback": shutdown,
                "tx_clock_disable_issued": shutdown,
                "tx_window_ms": 0 if shutdown else 30,
                "tx_pll_offset_units": 0,
            },
            "stop_ack": (
                "TX_STOPPED reason=rawburst-window-complete radio=off "
                "shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 "
                "manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1"
                if shutdown else "TX_STOP_FAILED radio=on shutdown_checks_passed=0"
            ),
        },
    }


def _make_group(root: Path, relative: Path, *, version: str, baud: int,
                source_controlled: bool) -> dict:
    group = root / relative
    group.mkdir(parents=True, exist_ok=True)
    records = []
    payloads = []
    for index, duration in enumerate((10.0, 11.0, 12.0), start=1):
        name = f"capture-{index:02d}.cap20"
        # Deterministic opaque bytes: the analyzer must hash/size only.
        payload = bytes([index]) * 5120
        digest = hashlib.sha256(payload).hexdigest().upper()
        (group / name).write_bytes(payload)
        receipt = {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "result": "PASS",
            "device": _device(version),
            "channel": 1,
            "sample_count": 2048,
            "sample_rate_is_physical_measurement": False,
            "payload_file": (relative / name).as_posix(),
            "payload_bytes": 5120,
            "payload_sha256": digest,
            "radio_state_after_capture": "off",
            "transport_timing": {
                "start_event": "host wrote CAP20 request line",
                "payload_complete_ms": duration,
                "request_to_payload_effective_kbps": 5120 * 8 / duration,
                "scope": "includes target capture; not pure UART timing",
            },
            "source_label": (
                "COM24 owner-controlled 30 ms channel-1 source; COM12 transport measurement only"
                if source_controlled else
                "source-off transport check; no RF stimulus commanded"
            ),
        }
        if source_controlled:
            receipt.update({
                "serial_baud": baud,
                "serial_format": "8N1",
                "serial_baud_validation": "firmware-reported",
                "source_rf_stimulus_commanded_by_capture_host": True,
                "source_state_scope": "capture host invoked a controlled source callback; see source_control",
                "source_control": _controlled_tx_control(),
            })
        receipt_path = group / f"{name}.capture.json"
        _write_json(receipt_path, receipt)
        records.append({
            "capture_index": index,
            "payload_file": name,
            "payload_sha256": digest,
            "payload_bytes": 5120,
            "sample_count": 2048,
            "payload_complete_ms": duration,
            "result": "PASS",
        })
        payloads.append(payload)

    if source_controlled:
        for name in ("postflash-info.json", "postflight-info.json"):
            _write_json(group / name, _status("0.1.5", baud))
        txstatus = {
            "result": "PASS",
            "radio_off_verified": True,
            "shutdown_checks_passed": True,
            "firmware": {
                "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18",
                "radio": "off",
                "shutdown_checks_passed": True,
            },
        }
        _write_json(group / "com24-source-preflight.json", txstatus)
        _write_json(group / "com24-source-postflight.json", txstatus)
    else:
        pre_path = group / "preflight.json"
        post_path = group / "postflight.json"
        _write_json(pre_path, _status("0.1.4", baud, host=False))
        _write_json(post_path, _status("0.1.4", baud, host=False))
        summary = {
            "schema": "sdr8266-com12-source-off-transport-check-v1",
            "result": "PASS",
            "port": "COM12",
            "configuration": {
                "baud": baud,
                "channel": 1,
                "sample_count_each": 2048,
                "rf_stimulus_commanded": False,
                "source_port_opened": False,
                "sample_rate_physical_measurement": False,
                "source_label": "source-off transport check; no RF stimulus commanded",
            },
            "validation": {"capture_count": 3, "passed_capture_count": 3},
            "preflight_receipt": {
                "file": pre_path.name,
                "sha256": hashlib.sha256(pre_path.read_bytes()).hexdigest().upper(),
            },
            "postflight_receipt": {
                "file": post_path.name,
                "sha256": hashlib.sha256(post_path.read_bytes()).hexdigest().upper(),
            },
            "captures": records,
        }
        _write_json(group / "run-summary.json", summary)
        _write_json(group / "preflash-final-info.json", {
            **_status("0.1.4", baud, host=True),
            "host_serial": {"baud": baud, "format": "8N1"},
        })
    return {"records": records, "payloads": payloads}


class Com12RawburstTransportBaudTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        _make_group(self.root, LOW_GROUP, version="0.1.4", baud=115200,
                    source_controlled=False)
        _make_group(self.root, HIGH_GROUP, version="0.1.5", baud=460800,
                    source_controlled=True)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_valid_groups_remain_separate_and_ratio_is_descriptive(self) -> None:
        result = analyze(self.root)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual([group["firmware_version"] for group in result["groups"]],
                         ["0.1.4", "0.1.5"])
        self.assertEqual([group["runtime_serial"]["baud"] for group in result["groups"]],
                         [115200, 460800])
        self.assertIsNone(result["groups"][0]["controlled_source_shutdown_passed"])
        self.assertTrue(result["groups"][1]["controlled_source_shutdown_passed"])
        self.assertIn("Descriptive only", result[
            "descriptive_median_goodput_ratio_460800_over_115200"]["interpretation"])
        self.assertAlmostEqual(result["groups"][0]["payload_complete_from_CAP20_write_ms"]["median"], 11.0)
        self.assertAlmostEqual(result["groups"][1]["request_to_payload_effective_kbps"]["median"],
                               5120 * 8 / 11.0)

    def test_payload_hash_mismatch_fails(self) -> None:
        path = self.root / LOW_GROUP / "capture-01.cap20"
        payload = bytearray(path.read_bytes())
        payload[0] ^= 0x01
        path.write_bytes(payload)
        with self.assertRaisesRegex(ValueError, "raw payload SHA-256 mismatch"):
            analyze(self.root)

    def test_reported_baud_mismatch_fails(self) -> None:
        path = self.root / HIGH_GROUP / "capture-01.cap20.capture.json"
        receipt = json.loads(path.read_text(encoding="utf-8"))
        receipt["serial_baud"] = 115200
        _write_json(path, receipt)
        with self.assertRaisesRegex(ValueError, "firmware-reported UART profile mismatch"):
            analyze(self.root)

    def test_missing_tx_shutdown_check_fails(self) -> None:
        path = self.root / HIGH_GROUP / "capture-01.cap20.capture.json"
        receipt = json.loads(path.read_text(encoding="utf-8"))
        receipt["source_control"]["finish"]["final_firmware"]["radio"] = "on"
        _write_json(path, receipt)
        with self.assertRaisesRegex(ValueError, "COM24 final TX-off readbacks failed"):
            analyze(self.root)


if __name__ == "__main__":
    unittest.main()
