from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.e4_board_c_v2_identity import (  # noqa: E402
    E4BoardCV2IdentityError,
    run_current_state_preflight,
)
from sdr8266 import e4_board_c_v2_identity as identity_module  # noqa: E402


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}


def rawburst_info(version: str, cpu_mhz: int, baud: int | None = None) -> dict[str, Any]:
    info: dict[str, Any] = {
        # rawburst uses an `INFO ` line prefix; its JSON payload has no `type`
        # field. This matches the actual firmware wire response.
        "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
        "version": version, "protocol": 1, "cpu_mhz": cpu_mhz,
        "flash_bytes": 4 * 1024 * 1024, "radio": "off", "map_safe": True,
        "encoding": "CAP20-LSB20-S10", "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
        "chip_id": "private-chip-id", "flash_chip_id": "private-flash-id",
        "mac": "02:11:22:33:44:55",
    }
    if baud is not None:
        info.update(serial_baud=baud, serial_format="8N1")
    return info


def tx_info(*, radio: str = "off") -> dict[str, Any]:
    is_off = radio == "off"
    return {
        "type": "info", "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.18", "protocol": 1, "cpu_mhz": 80,
        "flash_bytes": 4 * 1024 * 1024, "radio": radio,
        "tx_window_ms": 0 if is_off else 1200,
        "capabilities": "fixed-toneburst,rawburst-window,fixed-ook-frame,fixed-ask-frame,fixed-ask-frame-profiles-0-1-2",
        "ask": 63, "apwr_code": 32,
        "shutdown_checks_passed": is_off,
        "tone_gate_off_readback": is_off,
        "pbus_teardown_ok": is_off,
        "manual_mode_off_readback": is_off,
        "wifi_off_readback": is_off,
        "tx_clock_disable_issued": is_off,
        "tx_clock_readback": False,
        "chip_id": "private-chip-id", "flash_chip_id": "private-flash-id",
        "mac": "02:11:22:33:44:55",
    }


class PortInfo:
    def __init__(self, device: str, vid: int, pid: int):
        self.device = device
        self._vid = vid
        self._pid = pid
        self.unique_metadata_reads = 0

    @property
    def vid(self) -> int:
        return self._vid

    @property
    def pid(self) -> int:
        return self._pid

    @property
    def serial_number(self) -> str:
        self.unique_metadata_reads += 1
        raise AssertionError("USB serial number must never be read")

    @property
    def hwid(self) -> str:
        self.unique_metadata_reads += 1
        raise AssertionError("full USB hardware ID must never be read")


class UnselectedPortInfo:
    def __init__(self, device: str):
        self.device = device
        self.metadata_reads = 0

    @property
    def vid(self) -> int:
        self.metadata_reads += 1
        raise AssertionError("unselected VID must not be inspected")

    @property
    def pid(self) -> int:
        self.metadata_reads += 1
        raise AssertionError("unselected PID must not be inspected")


class FakeSerial:
    def __init__(self, factory: "FakeSerialFactory", **kwargs: Any):
        self.factory = factory
        self.kwargs = kwargs
        self.port: str | None = None
        self.baudrate = kwargs["baudrate"]
        self.dtr = True
        self.rts = True
        self.is_open = False
        self.pending: list[bytes] = []

    def open(self) -> None:
        assert self.port is not None
        self.factory.open_calls.append(self.port)
        if self.port in self.factory.fail_open:
            raise OSError("private open failure details")
        self.is_open = True
        self.factory.opened.append((self.port, self.baudrate, self.dtr, self.rts))

    def close(self) -> None:
        self.is_open = False
        self.factory.closed.append(self.port)

    def reset_input_buffer(self) -> None:
        self.pending.clear()

    def write(self, command: bytes) -> int:
        assert self.port is not None
        self.factory.writes.append((self.port, command))
        if self.port in self.factory.fail_writes:
            raise OSError("private transport exception details")
        info = self.factory.infos[self.port]
        if command == b"INFO?\n" and info["firmware"] == "sdr8266-rawburst":
            self.pending.append(b"INFO " + json.dumps(info).encode("utf-8") + b"\r\n")
        elif command == b"INFO\n" and info["firmware"] == "sdr8266-tx-fixed-2412":
            self.pending.append(json.dumps(info).encode("utf-8") + b"\r\n")
        elif command == b"TX GATE?\n" and info["firmware"] == "sdr8266-tx-fixed-2412":
            response = self.factory.gates.get(self.port)
            if response is not None:
                self.pending.append(response)
        return len(command)

    def flush(self) -> None:
        return None

    def readline(self) -> bytes:
        return self.pending.pop(0) if self.pending else b""


class FakeSerialFactory:
    def __init__(self, infos: dict[str, dict[str, Any]]):
        self.infos = infos
        self.constructed: list[FakeSerial] = []
        self.open_calls: list[str] = []
        self.opened: list[tuple[str, int, bool, bool]] = []
        self.closed: list[str | None] = []
        self.writes: list[tuple[str, bytes]] = []
        self.gates: dict[str, bytes | None] = {"COM12": b"TG 0 0 0 0\r\n"}
        self.fail_open: set[str] = set()
        self.fail_writes: set[str] = set()

    def __call__(self, **kwargs: Any) -> FakeSerial:
        item = FakeSerial(self, **kwargs)
        self.constructed.append(item)
        return item


class BoardCV2IdentityPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evidence_root = ROOT / "evidence" / "physical" / "receiver-inference-002"
        self.temp = tempfile.TemporaryDirectory(dir=self.evidence_root)
        self.root = Path(self.temp.name)
        self.ports = [
            PortInfo("COM21", 0x1A86, 0x7523),
            PortInfo("COM12", 0x1A86, 0x7523),
            PortInfo("COM24", 0x1A86, 0x7523),
            UnselectedPortInfo("COM16"),
            UnselectedPortInfo("COM27"),
            UnselectedPortInfo("COM28"),
        ]
        self.infos = {
            "COM21": rawburst_info("0.1.3", 80),
            "COM12": tx_info(),
            "COM24": rawburst_info("0.1.5", 160, 460800),
        }
        self.factory = FakeSerialFactory(self.infos)
        self.enumerations = 0

    def tearDown(self) -> None:
        self.temp.cleanup()

    def enumerate_ports(self) -> list[Any]:
        self.enumerations += 1
        return self.ports

    def run_preflight(
        self,
        name: str = "identity.json",
        ports: dict[str, str] | None = None,
        *,
        status_timeout_s: float = 1.5,
    ) -> dict[str, Any]:
        return run_current_state_preflight(
            ports or PORTS,
            self.root / name,
            port_enumerator=self.enumerate_ports,
            serial_factory=self.factory,
            status_timeout_s=status_timeout_s,
        )

    def test_exact_read_only_identity_preflight_uses_only_selected_ch340s(self) -> None:
        self.assertNotIn("state", tx_info())
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["schema"], "sdr8266-e4-board-c-v2-identity-preflight-v1")
        self.assertEqual(self.factory.opened, [
            ("COM21", 115200, False, False),
            ("COM12", 115200, False, False),
            ("COM24", 460800, False, False),
        ])
        self.assertEqual(self.factory.open_calls, ["COM21", "COM12", "COM24"])
        self.assertEqual(self.factory.closed, ["COM21", "COM12", "COM24"])
        self.assertEqual(self.factory.writes, [
            ("COM21", b"INFO?\n"),
            ("COM12", b"INFO\n"),
            ("COM12", b"TX GATE?\n"),
            ("COM24", b"INFO?\n"),
        ])
        self.assertEqual(self.enumerations, 1)
        self.assertTrue(all(port.unique_metadata_reads == 0 for port in self.ports[:3]))
        self.assertTrue(all(port.metadata_reads == 0 for port in self.ports[3:]))
        self.assertTrue(receipt["enumeration"]["unselected_port_locators_read_for_selection"])
        self.assertIn("implementation-dependent", receipt["enumeration"]["backend_scope"])
        self.assertFalse(receipt["enumeration"]["application_read_unselected_vid_pid_fields"])
        self.assertFalse(receipt["enumeration"]["application_read_usb_serial_number_fields"])
        self.assertFalse(receipt["enumeration"]["application_read_full_hardware_id_fields"])
        self.assertFalse(receipt["enumeration"]["unique_values_persisted"])
        self.assertEqual(receipt["devices_by_board"]["Board C"]["host_baud"], 460800)
        self.assertEqual(receipt["devices_by_board"]["Board B"]["gate_response"], "TG 0 0 0 0")
        self.assertEqual(receipt["devices_by_board"]["Board B"]["commands_attempted"], ["INFO", "TX GATE?"])
        self.assertNotIn("type", receipt["devices_by_board"]["Board A"]["firmware_status"])
        self.assertNotIn("state", receipt["devices_by_board"]["Board B"]["firmware_status"])
        self.assertEqual(receipt["devices_by_board"]["Board C"]["firmware_status"]["version"], "0.1.5")
        self.assertNotIn("chip_id", json.dumps(receipt))
        self.assertNotIn("flash_chip_id", json.dumps(receipt))
        self.assertNotIn("02:11:22:33:44:55", json.dumps(receipt))
        self.assertTrue(receipt["physical_operations"]["info_status_only"])
        for field in (
            "reset_command", "flash_read", "flash_write", "capture", "tx_arm",
            "tx_start", "tx_stop", "seed_draw", "rf_measurement",
        ):
            self.assertFalse(receipt["physical_operations"][field])

    def test_nonzero_board_b_gate_response_fails_before_later_board_access(self) -> None:
        self.factory.gates["COM12"] = b"TG 0 0 0 0 0\r\n"
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"], {
            "board": "Board B", "stage": "status", "code": "tx_gate_off_not_verified",
        })
        self.assertFalse(receipt["devices_by_board"]["Board C"]["serial_opened"])
        self.assertNotIn("gate_response", receipt["devices_by_board"]["Board B"])
        self.assertNotIn("TG 0 0 0 0 0", json.dumps(receipt))

    def test_duplicate_ports_fail_before_enumeration_or_serial_open(self) -> None:
        with self.assertRaisesRegex(E4BoardCV2IdentityError, "distinct"):
            self.run_preflight(ports={"Board A": "COM21", "Board B": "com21", "Board C": "COM24"})
        self.assertEqual(self.enumerations, 0)
        self.assertEqual(self.factory.opened, [])

    def test_missing_selected_endpoint_fails_before_any_serial_open(self) -> None:
        self.ports = [port for port in self.ports if getattr(port, "device") != "COM24"]
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"], {
            "board": "Board C", "stage": "enumeration", "code": "selected_endpoint_missing",
        })
        self.assertEqual(self.factory.opened, [])
        self.assertTrue(all(
            receipt["devices_by_board"][board]["serial_opened"] is False
            for board in ("Board A", "Board B", "Board C")
        ))
        saved = json.loads((self.root / "identity.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "FAIL")
        self.assertEqual(saved["failure"], receipt["failure"])

    def test_selected_s3_vid_pid_is_rejected_without_opening_any_endpoint(self) -> None:
        self.ports[1] = PortInfo("COM12", 0x303A, 0x1001)
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"]["code"], "selected_endpoint_not_ch340")
        self.assertEqual(receipt["enumeration"]["selected_endpoints"]["Board B"]["usb_vid_pid"], "303A:1001")
        self.assertEqual(self.factory.opened, [])
        self.assertTrue(all(port.metadata_reads == 0 for port in self.ports[3:]))

    def test_swapped_board_ports_fail_on_firmware_identity_and_stop(self) -> None:
        swapped = {"Board A": "COM12", "Board B": "COM21", "Board C": "COM24"}
        receipt = self.run_preflight(ports=swapped, status_timeout_s=0.002)
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"]["board"], "Board A")
        self.assertEqual(receipt["devices_by_board"]["Board A"]["serial_opened"], True)
        self.assertEqual(receipt["devices_by_board"]["Board A"]["info_query_attempted"], True)
        self.assertFalse(receipt["devices_by_board"]["Board B"]["serial_opened"])
        self.assertFalse(receipt["devices_by_board"]["Board C"]["serial_opened"])
        self.assertEqual(len(self.factory.opened), 1)

    def test_wrong_firmware_profile_is_recorded_as_sanitized_failure(self) -> None:
        self.infos["COM21"] = rawburst_info("0.1.5", 160, 460800)
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"]["code"], "firmware_profile_mismatch")
        self.assertEqual(receipt["devices_by_board"]["Board A"]["status_result"], "FAIL")
        self.assertNotIn("private-chip-id", json.dumps(receipt))
        self.assertFalse(receipt["devices_by_board"]["Board B"]["serial_opened"])

    def test_rawburst_info_rejects_an_explicit_non_info_type(self) -> None:
        self.infos["COM21"]["type"] = "error"
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"]["code"], "unexpected_info_message_type")
        self.assertFalse(receipt["devices_by_board"]["Board B"]["serial_opened"])

    def test_radio_not_off_is_recorded_and_later_aliases_remain_unattempted(self) -> None:
        self.infos["COM12"] = tx_info(radio="tx")
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"]["code"], "radio_not_off")
        self.assertTrue(receipt["devices_by_board"]["Board B"]["serial_opened"])
        self.assertTrue(receipt["devices_by_board"]["Board B"]["info_query_attempted"])
        self.assertFalse(receipt["devices_by_board"]["Board B"]["radio_off_verified"])
        self.assertFalse(receipt["devices_by_board"]["Board C"]["serial_opened"])

    def test_status_io_failure_does_not_copy_previous_boards_info_into_failure(self) -> None:
        self.factory.fail_writes.add("COM12")
        receipt = self.run_preflight()
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"]["board"], "Board B")
        self.assertEqual(receipt["failure"]["stage"], "status")
        self.assertEqual(receipt["failure"]["code"], "info_command_io_failed")
        self.assertIsNone(receipt["devices_by_board"]["Board B"]["firmware_status"])
        self.assertEqual(receipt["devices_by_board"]["Board A"]["firmware_status"]["version"], "0.1.3")
        self.assertNotIn("private transport exception details", json.dumps(receipt))
        self.assertFalse(receipt["devices_by_board"]["Board C"]["serial_opened"])

    def test_failed_serial_open_is_recorded_without_claiming_info_or_access(self) -> None:
        self.factory.fail_open.add("COM21")
        receipt = self.run_preflight()
        board_a = receipt["devices_by_board"]["Board A"]
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"], {
            "board": "Board A", "stage": "open", "code": "selected_serial_open_failed",
        })
        self.assertTrue(receipt["serial_open_attempted"])
        self.assertEqual(receipt["serial_open_attempt_count"], 1)
        self.assertTrue(board_a["serial_open_attempted"])
        self.assertFalse(board_a["serial_opened"])
        self.assertFalse(receipt["serial_accessed"])
        self.assertFalse(board_a["info_query_attempted"])
        self.assertEqual(board_a["commands_attempted"], [])
        self.assertEqual(self.factory.open_calls, ["COM21"])
        self.assertEqual(self.factory.writes, [])
        self.assertFalse(receipt["devices_by_board"]["Board B"]["serial_open_attempted"])

    def test_keyboardinterrupt_and_systemexit_write_terminal_sanitized_receipts(self) -> None:
        for index, interruption_type in enumerate((KeyboardInterrupt, SystemExit)):
            with self.subTest(interruption=interruption_type.__name__):
                output = self.root / f"interrupted-{index}.json"

                def interrupt_enumeration(error_type: type[BaseException] = interruption_type) -> list[Any]:
                    raise error_type("private interruption detail")

                with self.assertRaises(interruption_type):
                    run_current_state_preflight(
                        PORTS,
                        output,
                        port_enumerator=interrupt_enumeration,
                        serial_factory=self.factory,
                    )

                saved = json.loads(output.read_text(encoding="utf-8"))
                self.assertEqual(saved["result"], "FAIL")
                self.assertTrue(saved["interrupted"])
                self.assertEqual(saved["failure"], {
                    "board": None, "stage": "interrupted", "code": "execution_interrupted",
                })
                self.assertIsNotNone(saved["completed_utc"])
                self.assertFalse(saved["serial_accessed"])
                self.assertNotIn("private interruption detail", json.dumps(saved))

    def test_interrupt_during_initial_receipt_write_is_finalized_and_reraised(self) -> None:
        output = self.root / "initial-write-interrupted.json"
        original_write = identity_module._write_receipt
        calls = 0

        def interrupt_first_write(stream: Any, receipt: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise KeyboardInterrupt("private initial-write interruption")
            original_write(stream, receipt)

        with patch.object(identity_module, "_write_receipt", side_effect=interrupt_first_write):
            with self.assertRaises(KeyboardInterrupt):
                run_current_state_preflight(
                    PORTS,
                    output,
                    port_enumerator=self.enumerate_ports,
                    serial_factory=self.factory,
                )

        saved = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(calls, 2)
        self.assertEqual(saved["result"], "FAIL")
        self.assertTrue(saved["interrupted"])
        self.assertEqual(saved["failure"]["stage"], "interrupted")
        self.assertEqual(self.enumerations, 0)
        self.assertEqual(self.factory.opened, [])
        self.assertNotIn("private initial-write interruption", json.dumps(saved))

    def test_interrupt_during_final_receipt_write_cannot_leave_pass_or_in_progress(self) -> None:
        output = self.root / "final-write-interrupted.json"
        original_write = identity_module._write_receipt
        calls = 0

        def interrupt_final_write(stream: Any, receipt: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise KeyboardInterrupt("private final-write interruption")
            original_write(stream, receipt)

        with patch.object(identity_module, "_write_receipt", side_effect=interrupt_final_write):
            with self.assertRaises(KeyboardInterrupt):
                run_current_state_preflight(
                    PORTS,
                    output,
                    port_enumerator=self.enumerate_ports,
                    serial_factory=self.factory,
                )

        saved = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(calls, 3)
        self.assertEqual(saved["result"], "FAIL")
        self.assertTrue(saved["interrupted"])
        self.assertEqual(saved["failure"]["code"], "receipt_finalization_interrupted")
        self.assertIsNotNone(saved["completed_utc"])
        self.assertNotIn("private final-write interruption", json.dumps(saved))

    def test_existing_receipt_path_fails_before_enumeration_or_serial_open(self) -> None:
        output = self.root / "identity.json"
        output.write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(E4BoardCV2IdentityError, "overwrite"):
            self.run_preflight()
        self.assertEqual(output.read_text(encoding="utf-8"), "keep")
        self.assertEqual(self.enumerations, 0)
        self.assertEqual(self.factory.opened, [])

    def test_receipt_path_outside_durable_evidence_tree_is_rejected_before_enumeration(self) -> None:
        outside = self.evidence_root.parent / "outside-identity.json"
        with self.assertRaisesRegex(E4BoardCV2IdentityError, "inside evidence"):
            run_current_state_preflight(
                PORTS, outside,
                port_enumerator=self.enumerate_ports,
                serial_factory=self.factory,
            )
        self.assertEqual(self.enumerations, 0)
        self.assertEqual(self.factory.opened, [])


if __name__ == "__main__":
    unittest.main()
