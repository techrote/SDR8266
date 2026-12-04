"""Fake-device tests for plan-bound Board C v2 state snapshots."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_live as live  # noqa: E402
from sdr8266 import e4_board_c_v2_finalizer as finalizer  # noqa: E402
from sdr8266 import e4_board_c_v2_replay_oracle as replay  # noqa: E402
from sdr8266 import e4_board_c_v2_state as state  # noqa: E402
from sdr8266 import e4_board_c_v2_transaction as transaction  # noqa: E402


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
PLAN_SHA256 = "a" * 64


def _profile(firmware: str, version: str, cpu_mhz: int, baud: int, marker: str) -> transaction.FirmwareImage:
    return transaction.FirmwareImage(
        firmware=firmware,
        version=version,
        cpu_mhz=cpu_mhz,
        serial_baud=baud,
        image=("device-state-test:" + marker).encode("ascii").ljust(64, b"!"),
    )


def _contract() -> live._LivePlan:
    a = _profile("sdr8266-rawburst", "0.1.3", 80, 115200, "a-original")
    b_original = _profile("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200, "b-original")
    b_session = _profile("sdr8266-tx-fixed-2412", "0.1.16", 80, 115200, "b-session")
    c_original = _profile("sdr8266-rawburst", "0.1.5", 160, 460800, "c-original")
    c_session = _profile("sdr8266-rx-iqest", "0.1.10", 80, 115200, "c-session")
    return live._LivePlan(
        plan={"claim_class": "FROZEN_EXECUTABLE_PLAN"},
        plan_sha256=PLAN_SHA256,
        seed_receipt_sha256="b" * 64,
        schedule_sha256="c" * 64,
        accepted_seed=7,
        method_sha256="d" * 64,
        candidate_plan_sha256="e" * 64,
        analysis_sha256="f" * 64,
        generator_sha256="1" * 64,
        template_sha256="2" * 64,
        boards={
            "Board A": transaction.BoardContract("Board A", "idle", PORTS["Board A"], a, a, False),
            "Board B": transaction.BoardContract("Board B", "source", PORTS["Board B"], b_original, b_session, True),
            "Board C": transaction.BoardContract("Board C", "receiver", PORTS["Board C"], c_original, c_session, True),
        },
        source_identities={},
    )


class FakeOps:
    """Read-only fake; any mutation/recovery method fails immediately."""

    def __init__(self, contract: live._LivePlan) -> None:
        self.contract = contract
        self.events: list[tuple[Any, ...]] = []
        self.info_counts: dict[str, int] = {alias: 0 for alias in transaction.BOARD_ORDER}
        self.capacity_by_board: dict[str, Any] = {}
        self.image_by_board: dict[str, bytes] = {}
        self.selected_profile: dict[str, transaction.FirmwareImage] = {}
        self.bad_image_boards: set[str] = set()
        self.fail_endpoint = False
        self.fail_fresh_status: set[str] = set()
        self.fail_initial_status: set[str] = set()
        self.bad_tx_field: str | None = None
        for alias, board in contract.boards.items():
            self.image_by_board[alias] = board.original.image

    def verify_selected_endpoints(self) -> None:
        self.events.append(("endpoints",))
        if self.fail_endpoint:
            raise OSError("endpoint error contains private diagnostic")

    def identify(self, alias: str, port: str, profile: transaction.FirmwareImage) -> Mapping[str, Any]:
        self.events.append(("identify", alias, port, profile.version))
        self.info_counts[alias] += 1
        self.selected_profile[alias] = profile
        fresh = self.info_counts[alias] > 1
        if (alias in self.fail_initial_status and not fresh) or (alias in self.fail_fresh_status and fresh):
            raise OSError("serial error contains private diagnostic")
        info: dict[str, Any] = {
            "chip": profile.chip,
            "flash_bytes": profile.flash_bytes,
            "firmware": profile.firmware,
            "version": profile.version,
            "cpu_mhz": profile.cpu_mhz,
            "serial_baud": profile.serial_baud,
            "serial_format": "8N1",
            "radio": "off",
            "chip_id": "UNIQUE-CHIP-ID-MUST-NOT-ESCAPE",
            "mac": "UNIQUE-MAC-MUST-NOT-ESCAPE",
            "usb_serial": "UNIQUE-USB-SERIAL-MUST-NOT-ESCAPE",
        }
        if alias == "Board B":
            info.update({
                "tx_window_ms": 0,
                "shutdown_checks_passed": True,
                "tone_gate_off_readback": True,
                "pbus_teardown_ok": True,
                "manual_mode_off_readback": True,
                "wifi_off_readback": True,
                "tx_clock_disable_issued": True,
                "tx_clock_readback": False,
            })
            if self.bad_tx_field:
                info[self.bad_tx_field] = False
        return info

    def flash_bytes(self, alias: str, port: str) -> int:
        self.events.append(("capacity", alias, port))
        return self.capacity_by_board.get(alias, transaction.EXPECTED_FLASH_BYTES)

    def read_application_image(self, alias: str, port: str, length: int) -> bytes:
        self.events.append(("read", alias, port, length))
        if alias in self.bad_image_boards:
            return b"wrong" * 13
        return self.selected_profile[alias].image[:length]

    def write_application_image(self, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("state snapshot must never flash firmware")

    def estop_tx(self, *args: Any, **kwargs: Any) -> Mapping[str, Any]:
        raise AssertionError("state snapshot must never send ESTOP")

    def arm(self, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("state snapshot must never ARM TX")

    def start(self, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("state snapshot must never START TX")


class BoardCV2DeviceStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "receipts").mkdir()
        self.contract = _contract()

    def _run(self, phase: str = "preflight", *, ops: FakeOps | None = None,
             receipt_name: str = "receipts/state.json",
             ports_by_board: Mapping[str, str] = PORTS) -> tuple[dict[str, Any], FakeOps]:
        normalized_ports = {alias: port.strip().upper() for alias, port in ports_by_board.items()}
        contract = replace(
            self.contract,
            boards={
                alias: replace(board, port=normalized_ports[alias])
                for alias, board in self.contract.boards.items()
            },
        )
        fake = ops or FakeOps(contract)
        if ops is not None:
            fake.contract = contract
        with patch.object(live, "_validate_frozen_inputs", return_value=SimpleNamespace()) as validate, \
                patch.object(live, "_build_live_plan", return_value=contract) as build:
            receipt = state.create_device_state_receipt(
                inputs=SimpleNamespace(), phase=phase, ports_by_board=ports_by_board,
                receipt_path=receipt_name, evidence_root=self.root,
                execute_read_only_snapshot=True, device_ops=fake,
                utc_now=lambda: "2026-12-03T22:00:00.000Z",
            )
        validate.assert_called_once()
        build.assert_called_once_with(
            validate.return_value,
            normalized_ports,
            image_paths=None,
        )
        return receipt, fake

    def test_phase_profile_mapping_and_exact_read_order(self) -> None:
        expected = {
            "preflight": {"Board A": "0.1.3", "Board B": "0.1.18", "Board C": "0.1.5"},
            "runtime_preflight": {"Board A": "0.1.3", "Board B": "0.1.16", "Board C": "0.1.10"},
            "postrun": {"Board A": "0.1.3", "Board B": "0.1.18", "Board C": "0.1.5"},
        }
        for index, phase in enumerate(expected):
            with self.subTest(phase=phase):
                receipt, ops = self._run(phase, receipt_name=f"receipts/{index}.json")
                self.assertEqual(receipt["schema"], "sdr8266-e4-board-c-v2-device-state-v1")
                self.assertEqual(receipt["phase"], phase)
                self.assertEqual(receipt["result"], "PASS")
                self.assertTrue(receipt["all_radios_off_verified"])
                self.assertTrue(receipt["selected_endpoints_verified"])
                self.assertEqual(receipt["ports_by_board"], PORTS)
                self.assertEqual(set(receipt["boards"]), set(transaction.BOARD_ORDER))
                self.assertEqual(
                    [event[3] for event in ops.events if event[0] == "identify"],
                    [expected[phase][alias] for alias in transaction.BOARD_ORDER for _ in range(2)],
                )
                for alias, row in receipt["boards"].items():
                    profile_name = "session" if phase == "runtime_preflight" and alias != "Board A" else "original"
                    profile = getattr(self.contract.boards[alias], profile_name)
                    self.assertEqual(row["result"], "PASS")
                    self.assertEqual(row["serial_baud"], profile.serial_baud)
                    self.assertEqual(row["app_image_sha256"], profile.sha256)
                    self.assertEqual(row["flash_bytes"], 4 * 1024 * 1024)
                    self.assertEqual(row["radio"], "off")
                    self.assertEqual(row["initial_info"]["version"], profile.version)
                    self.assertEqual(row["post_read_info"]["version"], profile.version)
                stored = json.loads((self.root / f"receipts/{index}.json").read_text(encoding="utf-8"))
                self.assertEqual(stored, receipt)
                encoded = (self.root / f"receipts/{index}.json").read_text(encoding="utf-8")
                self.assertNotIn("UNIQUE-", encoded)
                self.assertFalse(any(event[0] in {"write", "estop", "arm", "start"} for event in ops.events))

    def test_receipt_binds_the_normalized_distinct_endpoint_map(self) -> None:
        submitted = {"Board A": " com21 ", "Board B": "com12", "Board C": " COM24 "}
        receipt, ops = self._run(ports_by_board=submitted)
        self.assertEqual(receipt["ports_by_board"], PORTS)
        self.assertEqual(
            {event[1]: event[2] for event in ops.events if event[0] == "identify"},
            PORTS,
        )
        self.assertEqual(len(set(receipt["ports_by_board"].values())), 3)

    def test_board_b_tx_off_predicates_are_preserved_and_checked(self) -> None:
        ops = FakeOps(self.contract)
        ops.bad_tx_field = "pbus_teardown_ok"
        receipt, _ = self._run("preflight", ops=ops)
        self.assertEqual(receipt["result"], "FAIL")
        source = receipt["boards"]["Board B"]
        self.assertEqual(source["failure_code"], "runtime_profile_or_radio_off_mismatch")
        self.assertFalse(receipt["all_radios_off_verified"])
        self.assertFalse(source["pbus_teardown_ok"])
        self.assertEqual(receipt["boards"]["Board C"]["result"], "PASS")

    def test_produced_preflight_is_accepted_by_replay_and_finalizer_schema_checks(self) -> None:
        receipt, _ = self._run("preflight")
        profiles = {
            alias: {
                phase: {
                    "firmware": profile.firmware,
                    "version": profile.version,
                    "cpu_mhz": profile.cpu_mhz,
                    "serial_baud": profile.serial_baud,
                    "app_image_sha256": profile.sha256,
                }
                for phase, profile in (("original", board.original), ("session", board.session))
            }
            for alias, board in self.contract.boards.items()
        }
        plan = {"role_profiles": profiles}
        for alias in transaction.BOARD_ORDER:
            board = replay._state_info(
                receipt["boards"][alias], alias, profiles[alias]["original"],
                f"preflight.{alias}",
            )
            if alias == "Board B":
                replay._tx_off(board, "0.1.18", "preflight.Board B")
        finalizer._validate_device_receipt(receipt, "preflight", plan, PLAN_SHA256)

    def test_fresh_status_failure_after_image_read_is_retained(self) -> None:
        ops = FakeOps(self.contract)
        ops.fail_fresh_status.add("Board C")
        receipt, _ = self._run(ops=ops)
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["boards"]["Board C"]["failure_code"], "fresh_post_read_status_failed")
        self.assertEqual(
            receipt["boards"]["Board C"]["app_image_sha256"],
            self.contract.boards["Board C"].original.sha256,
        )
        self.assertTrue(any(event[:2] == ("read", "Board C") for event in ops.events))

    def test_capacity_and_image_mismatches_fail_without_claiming_all_off_pass(self) -> None:
        ops = FakeOps(self.contract)
        ops.capacity_by_board["Board A"] = 2 * 1024 * 1024
        ops.bad_image_boards.add("Board C")
        receipt, _ = self._run(ops=ops)
        self.assertEqual(receipt["boards"]["Board A"]["failure_code"], "flash_capacity_mismatch")
        self.assertEqual(receipt["boards"]["Board C"]["failure_code"], "application_image_mismatch")
        self.assertEqual(receipt["result"], "FAIL")
        self.assertFalse(receipt["all_radios_off_verified"])

    def test_endpoint_failure_writes_partial_not_run_receipt(self) -> None:
        ops = FakeOps(self.contract)
        ops.fail_endpoint = True
        receipt, _ = self._run(ops=ops)
        self.assertEqual(receipt["result"], "FAIL")
        self.assertFalse(receipt["selected_endpoints_verified"])
        self.assertTrue(all(row["result"] == "NOT_RUN" for row in receipt["boards"].values()))
        self.assertFalse(any(event[0] == "identify" for event in ops.events))
        self.assertNotIn("private diagnostic", json.dumps(receipt))

    def test_explicit_execution_gate_and_path_validation_precede_operations(self) -> None:
        ops = FakeOps(self.contract)
        with patch.object(live, "_validate_frozen_inputs") as validate:
            with self.assertRaises(state.E4BoardCV2DeviceStateError):
                state.create_device_state_receipt(
                    inputs=SimpleNamespace(), phase="preflight", ports_by_board=PORTS,
                    receipt_path="receipts/nope.json", evidence_root=self.root,
                    execute_read_only_snapshot=False, device_ops=ops,
                )
        validate.assert_not_called()
        self.assertEqual(ops.events, [])
        with self.assertRaises(state.E4BoardCV2DeviceStateError):
            self._run(receipt_name="../escape.json")

    def test_existing_receipt_is_never_overwritten(self) -> None:
        target = self.root / "receipts/existing.json"
        target.write_text("keep", encoding="utf-8")
        ops = FakeOps(self.contract)
        with self.assertRaises(state.E4BoardCV2DeviceStateError):
            self._run(receipt_name="receipts/existing.json", ops=ops)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")
        self.assertEqual(ops.events, [])


if __name__ == "__main__":
    unittest.main()
