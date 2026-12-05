from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import finalize_iqest_command_accept_timing as finalizer
from tools import qualify_iqest_command_accept_timing as qualification


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}


def _safe_status(firmware: str, version: str, cpu_mhz: int, baud: int) -> dict:
    status = {
        "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
        "firmware": firmware, "version": version, "cpu_mhz": cpu_mhz,
        "serial_baud": baud, "radio": "off",
    }
    if firmware == "sdr8266-tx-fixed-2412":
        status.update({
            "tx_window_ms": 0, "shutdown_checks_passed": True,
            "tone_gate_off_readback": True, "pbus_teardown_ok": True,
            "manual_mode_off_readback": True, "wifi_off_readback": True,
            "tx_clock_disable_issued": True, "tx_clock_readback": False,
        })
    return status


class FinalizeIqestCommandAcceptTimingTests(unittest.TestCase):
    def test_sha256_matching_accepts_hex_case_but_rejects_malformed_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wire.bin"
            path.write_bytes(b"wire")
            digest = hashlib.sha256(b"wire").hexdigest()
            self.assertTrue(finalizer._sha256_matches(path, digest.lower()))
            self.assertTrue(finalizer._sha256_matches(path, digest.upper()))
            self.assertFalse(finalizer._sha256_matches(path, "z" * 64))
            self.assertFalse(finalizer._sha256_matches(path, None))

    def test_plan_hash_is_pinned_and_mutations_are_rejected(self) -> None:
        plan, digest = qualification._validate_plan()
        self.assertEqual(plan["experiment"], "IQEST-COMMAND-ACCEPT-TIMING-001")
        self.assertEqual(digest, qualification.PLAN_SHA256)
        with patch.object(qualification, "PLAN_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "do not match"):
                qualification._validate_plan()

    def test_final_state_must_be_fresh_and_after_restoration(self) -> None:
        restored = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
        now = restored + timedelta(minutes=1)
        restoration = {"completed_utc": restored.isoformat().replace("+00:00", "Z")}
        board_a = _safe_status("sdr8266-rawburst", "0.1.3", 80, 115200)
        board_a.pop("serial_baud")
        board_b = _safe_status("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200)
        board_b.pop("serial_baud")
        devices = {
            "Board A": {"port_locator": "COM21", "status_result": "PASS",
                        "host_baud": 115200, "radio_off_verified": True,
                        "firmware_status": board_a},
            "Board B": {"port_locator": "COM12", "status_result": "PASS",
                        "host_baud": 115200, "radio_off_verified": True,
                        "firmware_status": board_b},
            "Board C": {"port_locator": "COM24", "status_result": "PASS",
                        "host_baud": 460800, "radio_off_verified": True,
                        "firmware_status": _safe_status("sdr8266-rawburst", "0.1.5", 160, 460800)},
        }
        state = {
            "schema": finalizer.RESTORED_STATE_SCHEMA, "result": "PASS",
            "ports_by_board": PORTS, "serial_accessed": True,
            "completed_utc": now.isoformat().replace("+00:00", "Z"),
            "devices_by_board": devices,
        }
        self.assertEqual(finalizer._check_restored_state(state, PORTS, restoration, now), [])

        wrong_baud = json.loads(json.dumps(state))
        wrong_baud["devices_by_board"]["Board A"]["host_baud"] = 460800
        self.assertTrue(finalizer._check_restored_state(wrong_baud, PORTS, restoration, now))

        prior = dict(state, completed_utc=(restored - timedelta(seconds=1)).isoformat().replace("+00:00", "Z"))
        self.assertTrue(finalizer._check_restored_state(prior, PORTS, restoration, now))
        stale = dict(state, completed_utc=(now - timedelta(minutes=11)).isoformat().replace("+00:00", "Z"))
        self.assertTrue(finalizer._check_restored_state(stale, PORTS, restoration, now))

    def test_restore_source_off_check_is_bound_to_same_board_map_and_safe_source(self) -> None:
        board_b = _safe_status("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200)
        restore = {
            "prewrite_source_off_check": {
                "result": "PASS", "ports_by_board": PORTS,
                "board_b_gate_response": "TG 0 0 0 0",
                "devices_by_board": {
                    "Board A": _safe_status("sdr8266-rawburst", "0.1.3", 80, 115200),
                    "Board B": board_b,
                },
            }
        }
        self.assertEqual(finalizer._check_restore_source_off(restore, PORTS), [])
        wrong_map = json.loads(json.dumps(restore))
        wrong_map["prewrite_source_off_check"]["ports_by_board"]["Board B"] = "COM24"
        self.assertTrue(finalizer._check_restore_source_off(wrong_map, PORTS))
        active = json.loads(json.dumps(restore))
        active["prewrite_source_off_check"]["devices_by_board"]["Board B"]["radio"] = "on"
        self.assertTrue(finalizer._check_restore_source_off(active, PORTS))

    def test_restoration_receipt_is_bound_to_board_port_image_and_session(self) -> None:
        session = {
            "candidate_image_sha256": "C" * 64,
            "candidate_flash_receipt_sha256": "F" * 64,
            "build_receipt_sha256": "B" * 64,
        }
        flash = {"identity_preflight_sha256": "I" * 64}
        finalization = {"candidate_role_preflight_sha256": "P" * 64}
        restore = {
            "schema": finalizer.RESTORE_SCHEMA, "result": "PASS",
            "radio_off_verified": True,
            "restore_firmware": "sdr8266-rawburst 0.1.5",
            "restore_cpu_mhz": 160, "restore_serial_baud": 460800,
            "restore_flash_bytes": 4 * 1024 * 1024,
            "write_flash_result": "PASS", "readback_result": "PASS",
            "restore_image_bytes": finalizer.restore_tool.RESTORE_BYTES,
            "restore_image_sha256": finalizer.restore_tool.RESTORE_SHA256,
            "readback_sha256": finalizer.restore_tool.RESTORE_SHA256,
            "rom_identity_match": "PASS", "port": "COM24",
            "board": "Board C/right Wemos D1 mini",
            "candidate_image_sha256": "C" * 64,
            "candidate_flash_receipt_sha256": "F" * 64,
            "candidate_build_receipt_sha256": "B" * 64,
            "candidate_role_preflight_sha256": "P" * 64,
            "preflight_sha256": "I" * 64,
        }
        self.assertEqual(finalizer._check_restoration_identity(
            restore, session, PORTS, flash, finalization), [])
        wrong_port = dict(restore, port="COM21")
        self.assertTrue(finalizer._check_restoration_identity(
            wrong_port, session, PORTS, flash, finalization))
        wrong_image = dict(restore, restore_image_sha256="0" * 64)
        self.assertTrue(finalizer._check_restoration_identity(
            wrong_image, session, PORTS, flash, finalization))

    def test_finalizer_source_is_in_build_provenance(self) -> None:
        from tools import qualify_iqest_raw_register_build as build

        self.assertIn("tools/finalize_iqest_command_accept_timing.py", build.SOURCE_PATHS)


if __name__ == "__main__":
    unittest.main()
