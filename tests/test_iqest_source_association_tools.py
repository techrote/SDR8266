from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from tools import flash_iqest_source_association_tx as txflash
from tools import preflight_iqest_source_association as preflight_tool
from sdr8266.iqest_source_association_capture import _gate_off, _require_fresh_preflight

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = ROOT / "evidence/physical/iqest-source-association-001"


def _identity_preflight(source_version: str = "0.1.18") -> dict:
    def row(port: str, firmware: str, version: str, cpu_mhz: int,
            *, gate: str | None = None, **extra):
        info = {
            "chip": "ESP8266EX", "firmware": firmware, "version": version,
            "cpu_mhz": cpu_mhz, "flash_bytes": 4 * 1024 * 1024, "radio": "off",
        }
        info.update(extra)
        result = {"port_locator": port, "radio_off_verified": True,
                  "firmware_status": info}
        if gate is not None:
            result["gate_response"] = gate
        return result

    return {
        "schema": "sdr8266-iqest-source-association-preflight-v1",
        "claim_class": "PHYSICAL-IDENTITY-AND-RADIO-OFF",
        "created_utc": datetime.now(timezone.utc).isoformat(), "result": "PASS",
        "s3_endpoints_opened": False,
        "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
        "serial_ports_opened": ["COM21", "COM12", "COM24"],
        "devices_by_board": {
            "Board A": row("COM21", "sdr8266-rawburst", "0.1.3", 80),
            "Board B": row(
                "COM12", "sdr8266-tx-fixed-2412", source_version, 80,
                gate=("TG 0 0 0 0" if source_version == "0.1.18"
                      else "TG 0 0 0 0 63"), tx_window_ms=0,
                shutdown_checks_passed=True, tone_gate_off_readback=True,
                pbus_teardown_ok=True, manual_mode_off_readback=True,
                wifi_off_readback=True, tx_clock_disable_issued=True,
                tx_clock_readback=False,
            ),
            "Board C": row(
                "COM24", "sdr8266-rx-iqest", "0.2.1-rawreg", 160,
                rawreg_accept_ccount_supported=True,
            ),
        },
    }


class IqestSourceAssociationToolTests(unittest.TestCase):
    def setUp(self) -> None:
        EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)

    def test_chip_id_normalization_and_rom_probe_redact_unique_value(self) -> None:
        self.assertEqual(txflash._normalize_chip_id("0x000ABCDEF"), "abcdef")
        fake = type("Completed", (), {
            "returncode": 0,
            "stdout": b"Chip is ESP8266EX\nMAC: aa:bb:cc:dd:ee:ff\nChip ID: 0x00ABCDEF\n",
            "stderr": b"",
        })()
        with patch.object(txflash.subprocess, "run", return_value=fake):
            identity, receipt = txflash._probe_chip_identity("COM12")
        self.assertEqual(identity, hashlib.sha256(b"abcdef").hexdigest().upper())
        self.assertEqual(receipt["chip_family"], "ESP8266EX")
        self.assertNotIn("aa:bb:cc", json.dumps(receipt))

    def test_tx_flash_preflight_requires_fresh_complete_role_bound_map(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            path = Path(temp) / "preflight.json"
            raw = json.dumps(_identity_preflight(), sort_keys=True).encode()
            path.write_bytes(raw)
            _receipt, digest, port = txflash._load_preflight(path, "install")
            self.assertEqual(digest, hashlib.sha256(raw).hexdigest().upper())
            self.assertEqual(port, "COM12")

            bad = _identity_preflight()
            bad["ports_by_board"]["Board A"] = "COM24"
            bad["devices_by_board"]["Board A"]["port_locator"] = "COM24"
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "three distinct"):
                txflash._load_preflight(path, "install")

    def test_source_gate_off_parser_matches_pinned_firmware_protocol_versions(self) -> None:
        self.assertTrue(_gate_off("TG 0 0 0 0", expected_version="0.1.18"))
        self.assertFalse(_gate_off("TG 0 0 0 0 63", expected_version="0.1.18"))
        self.assertTrue(_gate_off("TG 0 0 0 0 63", expected_version="0.1.19"))
        self.assertFalse(_gate_off("TG 0 0 0 0", expected_version="0.1.19"))
        self.assertFalse(_gate_off("TG 1 0 0 0", expected_version="0.1.18"))

    def test_candidate_role_preflight_accepts_only_known_raw_register_profiles(self) -> None:
        base = {
            "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
            "version": "0.2.0-rawreg", "cpu_mhz": 160,
            "flash_bytes": 4 * 1024 * 1024, "radio": "off",
            "raw_register_capture_supported": True,
            "raw_register_output_limit": 64, "raw_register_record_bytes": 12,
        }
        self.assertTrue(preflight_tool._raw_register_receiver_profile(base))
        timing = {**base, "version": "0.2.1-rawreg",
                  "rawreg_accept_ccount_supported": True}
        self.assertTrue(preflight_tool._raw_register_receiver_profile(timing))
        early_accept = {**timing, "version": "0.2.2-rawreg",
                        "rawreg_accept_ack_supported": True}
        self.assertTrue(preflight_tool._raw_register_receiver_profile(early_accept))
        diagnostic = {
            **early_accept,
            "version": "0.2.3-rawreg",
            "serial_baud": 460800,
            "rawreg_latency_diagnostics_supported": True,
        }
        self.assertTrue(preflight_tool._raw_register_receiver_profile(
            diagnostic, receiver_baud=460800,
        ))
        self.assertFalse(preflight_tool._raw_register_receiver_profile(
            diagnostic, receiver_baud=115200,
        ))
        self.assertFalse(preflight_tool._raw_register_receiver_profile(
            {**diagnostic, "rawreg_latency_diagnostics_supported": False},
            receiver_baud=460800,
        ))
        self.assertFalse(preflight_tool._raw_register_receiver_profile(
            {**diagnostic, "rawreg_accept_ack_supported": False},
            receiver_baud=460800,
        ))
        self.assertFalse(preflight_tool._raw_register_receiver_profile(
            {**early_accept, "rawreg_accept_ack_supported": False}
        ))
        self.assertFalse(preflight_tool._raw_register_receiver_profile(
            {**timing, "rawreg_accept_ack_supported": True}
        ))
        self.assertFalse(preflight_tool._raw_register_receiver_profile(
            {**base, "version": "0.2.1-rawreg"}
        ))
        self.assertFalse(preflight_tool._raw_register_receiver_profile(
            {**base, "version": "0.2.0-rawreg", "rawreg_accept_ccount_supported": True}
        ))

    def test_candidate_preflight_opens_rx023_at_its_explicit_460800_baud(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            output = Path(temp) / "candidate-role-preflight.json"
            tx_info = {
                "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18", "cpu_mhz": 80,
                "flash_bytes": 4 * 1024 * 1024, "radio": "off", "tx_window_ms": 0,
                "shutdown_checks_passed": True, "tone_gate_off_readback": True,
                "pbus_teardown_ok": True, "manual_mode_off_readback": True,
                "wifi_off_readback": True, "tx_clock_disable_issued": True,
                "tx_clock_readback": False,
            }
            board_a = {
                "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
                "version": "0.1.3", "cpu_mhz": 80,
                "flash_bytes": 4 * 1024 * 1024, "radio": "off",
            }
            board_c = {
                "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
                "version": "0.2.3-rawreg", "cpu_mhz": 160,
                "flash_bytes": 4 * 1024 * 1024, "radio": "off",
                "serial_baud": 460800, "raw_register_capture_supported": True,
                "raw_register_output_limit": 64, "raw_register_record_bytes": 12,
                "rawreg_accept_ccount_supported": True,
                "rawreg_accept_ack_supported": True,
                "rawreg_latency_diagnostics_supported": True,
            }
            ports = [{"port": port, "description": "USB-SERIAL CH340"}
                     for port in ("COM21", "COM12", "COM24")]
            with (patch.object(preflight_tool, "candidates", return_value=ports),
                  patch.object(preflight_tool, "validate_candidate"),
                  patch.object(preflight_tool, "_connect"),
                  patch.object(preflight_tool, "_read_tx_info", return_value=tx_info),
                  patch.object(preflight_tool, "_read_gate", return_value="TG 0 0 0 0"),
                  patch.object(preflight_tool, "_holdout_rawburst_info", return_value=board_a),
                  patch.object(preflight_tool, "identify_rx", return_value=board_c) as identify):
                receipt = preflight_tool.run_preflight(
                    "COM21", "COM12", "COM24", output, receiver_baud=460800,
                )
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["receiver_baud"], 460800)
            self.assertFalse(receipt["s3_endpoints_opened"])
            self.assertEqual(receipt["devices_by_board"]["Board B"]["gate_response"],
                             "TG 0 0 0 0")
            identify.assert_called_once_with("COM24", baud=460800)

    def test_incomplete_flash_receipt_binds_rom_recovery_to_original_preflight(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            preflight_path = directory / "preflight.json"
            preflight_bytes = json.dumps(_identity_preflight(), sort_keys=True).encode()
            preflight_path.write_bytes(preflight_bytes)
            source = {
                "schema": "sdr8266-iqest-source-association-tx-flash-v1",
                "action": "install", "board": "Board B/middle Wemos D1 mini",
                "result": "IN_PROGRESS", "write_readback_result": "IN_PROGRESS",
                "port": "COM12", "image_sha256": txflash._TARGETS["install"]["sha256"],
                "firmware_version": "0.1.19", "device_identity_sha256": "A" * 64,
                "preflight_file": preflight_path.name,
                "preflight_sha256": hashlib.sha256(preflight_bytes).hexdigest().upper(),
                "preflash_info": {"version": "0.1.18"},
            }
            source_path = directory / "install-in-progress.json"
            source_path.write_text(json.dumps(source), encoding="utf-8")
            loaded, _preflight, port = txflash._load_recovery_source(source_path)
            self.assertEqual(loaded["device_identity_sha256"], "A" * 64)
            self.assertEqual(port, "COM12")

            source["device_identity_sha256"] = None
            source_path.write_text(json.dumps(source), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ROM identity"):
                txflash._load_recovery_source(source_path)

    def test_verified_tx_019_install_receipt_supports_later_rom_recovery(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            preflight_path = directory / "preflight.json"
            preflight_bytes = json.dumps(_identity_preflight(), sort_keys=True).encode()
            preflight_path.write_bytes(preflight_bytes)
            target = txflash._TARGETS["install"]
            source = {
                "schema": "sdr8266-iqest-source-association-tx-flash-v1",
                "action": "install", "board": "Board B/middle Wemos D1 mini",
                "result": "PASS", "write_readback_result": "PASS",
                "port": "COM12", "image_sha256": target["sha256"],
                "firmware_version": target["version"],
                "readback_sha256": target["sha256"],
                "device_identity_sha256": "A" * 64,
                "preflight_file": preflight_path.name,
                "preflight_sha256": hashlib.sha256(preflight_bytes).hexdigest().upper(),
                "preflash_info": {"version": "0.1.18"},
                "postflash_info": {
                    "chip": "ESP8266EX", "version": "0.1.19", "radio": "off",
                    "tx_window_ms": 0, "shutdown_checks_passed": True,
                },
                "postflash_gate_response": "TG 0 0 0 0 63",
                "failure": None,
            }
            source_path = directory / "verified-install.json"
            source_path.write_text(json.dumps(source), encoding="utf-8")
            loaded, _preflight, port = txflash._load_recovery_source(source_path)
            self.assertEqual(loaded["readback_sha256"], target["sha256"])
            self.assertEqual(port, "COM12")

            source["result"] = "FAIL"
            source["postflash_info"]["radio"] = "on"
            source["failure"] = {"type": "RuntimeError", "message": "postflash status did not pass"}
            source_path.write_text(json.dumps(source), encoding="utf-8")
            loaded, _preflight, port = txflash._load_recovery_source(source_path)
            self.assertEqual(loaded["write_readback_result"], "PASS")
            self.assertEqual(port, "COM12")

            source["result"] = "PASS"
            source["postflash_info"]["radio"] = "off"
            source["failure"] = None
            source["readback_sha256"] = "0" * 64
            source_path.write_text(json.dumps(source), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "fully readback-verified"):
                txflash._load_recovery_source(source_path)

    def test_rom_identity_mismatch_leaves_a_blocked_recovery_receipt(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            preflight_path = directory / "preflight.json"
            preflight_bytes = json.dumps(_identity_preflight(), sort_keys=True).encode()
            preflight_path.write_bytes(preflight_bytes)
            source = {
                "schema": "sdr8266-iqest-source-association-tx-flash-v1",
                "action": "install", "board": "Board B/middle Wemos D1 mini",
                "result": "IN_PROGRESS", "write_readback_result": "IN_PROGRESS",
                "port": "COM12", "image_sha256": txflash._TARGETS["install"]["sha256"],
                "firmware_version": "0.1.19", "device_identity_sha256": "A" * 64,
                "preflight_file": preflight_path.name,
                "preflight_sha256": hashlib.sha256(preflight_bytes).hexdigest().upper(),
                "preflash_info": {"version": "0.1.18"},
            }
            source_path = directory / "install-in-progress.json"
            source_path.write_text(json.dumps(source), encoding="utf-8")
            output_path = directory / "rom-mismatch-recovery.json"

            with (patch.object(txflash, "validate_candidate") as validate,
                  patch.object(txflash, "_probe_chip_identity", return_value=(
                      "B" * 64, {"chip_family": "ESP8266EX", "returncode": 0}
                  )),
                  patch.object(txflash, "_run") as run_command):
                receipt = txflash.run_recovery(source_path, output_path)

            saved = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertEqual(receipt["rom_identity_probe_result"], "FAIL")
            self.assertEqual(receipt["write_readback_result"], "NOT-RUN")
            self.assertEqual(saved["result"], "BLOCKED")
            self.assertEqual(saved["recovery_source_receipt_sha256"],
                             hashlib.sha256(source_path.read_bytes()).hexdigest().upper())
            validate.assert_called_once_with("COM12")
            run_command.assert_not_called()

    def test_future_dated_recovery_source_blocks_before_port_validation(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            directory = Path(temp)
            preflight_path = directory / "preflight.json"
            preflight_bytes = json.dumps(_identity_preflight(), sort_keys=True).encode()
            preflight_path.write_bytes(preflight_bytes)
            future = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
            source = {
                "schema": "sdr8266-iqest-source-association-tx-flash-v1",
                "action": "install", "board": "Board B/middle Wemos D1 mini",
                "result": "IN_PROGRESS", "write_readback_result": "IN_PROGRESS",
                "created_utc": future,
                "port": "COM12", "image_sha256": txflash._TARGETS["install"]["sha256"],
                "firmware_version": "0.1.19", "device_identity_sha256": "A" * 64,
                "preflight_file": preflight_path.name,
                "preflight_sha256": hashlib.sha256(preflight_bytes).hexdigest().upper(),
                "preflash_info": {"version": "0.1.18"},
            }
            source_path = directory / "future-install.json"
            source_path.write_text(json.dumps(source), encoding="utf-8")
            output_path = directory / "future-source-recovery.json"

            with patch.object(txflash, "validate_candidate") as validate:
                receipt = txflash.run_recovery(source_path, output_path)

            saved = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertIn("created_utc is future-dated", receipt["failure"]["message"])
            self.assertEqual(saved["port_validation_result"], "NOT-RUN")
            validate.assert_not_called()

    def test_preflight_rejects_bad_output_path_before_enumerating_ports(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            existing = Path(temp) / "already-there.json"
            existing.write_text("{}", encoding="utf-8")
            with patch.object(preflight_tool, "candidates") as candidates:
                with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
                    preflight_tool.run_preflight("COM21", "COM12", "COM24", existing)
                candidates.assert_not_called()

    def test_capture_preflight_must_be_fresh_at_run_time(self) -> None:
        fresh = {"created_utc": datetime.now(timezone.utc).isoformat()}
        _require_fresh_preflight(fresh)
        stale = {"created_utc": (datetime.now(timezone.utc)
                                  - timedelta(minutes=15, seconds=1)).isoformat()}
        with self.assertRaisesRegex(ValueError, "15 minutes old"):
            _require_fresh_preflight(stale)
        future = {"created_utc": (datetime.now(timezone.utc)
                                  + timedelta(seconds=10)).isoformat()}
        with self.assertRaisesRegex(ValueError, "15 minutes old"):
            _require_fresh_preflight(future)


if __name__ == "__main__":
    unittest.main()
