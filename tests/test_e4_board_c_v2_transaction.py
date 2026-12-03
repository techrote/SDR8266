"""Failure-injection coverage for the synthetic-only Board C v2 transaction core."""

from __future__ import annotations

import copy
import hashlib
import sys
import unittest
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_transaction as transaction


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}


def _image(firmware: str, version: str, cpu: int, baud: int, marker: str) -> transaction.FirmwareImage:
    return transaction.FirmwareImage(
        firmware=firmware,
        version=version,
        cpu_mhz=cpu,
        serial_baud=baud,
        image=("synthetic-app-image:" + marker).encode("ascii"),
    )


def synthetic_contract() -> transaction.SyntheticTransactionContract:
    board_a = _image("sdr8266-rawburst", "0.1.3", 80, 115200, "a-original")
    board_b_original = _image("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200, "b-original")
    board_b_session = _image("sdr8266-tx-fixed-2412", "0.1.16", 80, 115200, "b-session")
    board_c_original = _image("sdr8266-rawburst", "0.1.5", 160, 460800, "c-original")
    board_c_session = _image("sdr8266-rx-iqest", "0.1.10", 80, 115200, "c-session")
    return transaction.SyntheticTransactionContract(
        plan_sha256="a" * 64,
        method_sha256="b" * 64,
        draft_status="SYNTHETIC_EXECUTABLE_FIXTURE",
        physical_execution_permitted=False,
        synthetic_fixture=True,
        boards={
            "Board A": transaction.BoardContract(
                "Board A", "idle", PORTS["Board A"], board_a, board_a, False,
            ),
            "Board B": transaction.BoardContract(
                "Board B", "source", PORTS["Board B"], board_b_original, board_b_session, True,
            ),
            "Board C": transaction.BoardContract(
                "Board C", "receiver", PORTS["Board C"], board_c_original, board_c_session, True,
            ),
        },
    )


class MemoryReceiptSink:
    synthetic_test_double = True

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.fail_once: tuple[str, str, str | None] | None = None

    def record(self, event: Mapping[str, Any]) -> None:
        key = (event.get("phase"), event.get("event"), event.get("board"))
        if self.fail_once == key:
            self.fail_once = None
            raise OSError("synthetic receipt sink failure")
        self.events.append(dict(event))


class FakeDeviceOps:
    """A small mutable radio-off board model with boundary-specific faults."""

    synthetic_test_double = True

    def __init__(self, contract: transaction.SyntheticTransactionContract) -> None:
        self.contract = contract
        self.images = {alias: contract.boards[alias].original.image for alias in transaction.BOARD_ORDER}
        self.calls: list[tuple[Any, ...]] = []
        self.write_log: list[tuple[str, str]] = []
        self.identify_counts = {alias: 0 for alias in transaction.BOARD_ORDER}
        self.read_counts = {alias: 0 for alias in transaction.BOARD_ORDER}
        self.fail_identify_calls: set[tuple[str, int]] = set()
        self.fail_read_calls: set[tuple[str, int]] = set()
        self.corrupt_read_calls: set[tuple[str, int]] = set()
        self.info_overrides: dict[tuple[str, int], dict[str, Any]] = {}
        self.write_failures: dict[tuple[str, str], str] = {}
        self.radio_overrides: dict[str, str] = {}
        self.radio_on_after_read_calls: set[tuple[str, int]] = set()

    def _phase_for_image(self, alias: str, image: bytes) -> str | None:
        board = self.contract.boards[alias]
        if image == board.original.image:
            return "original"
        if image == board.session.image:
            return "session"
        return None

    def identify(self, alias: str, port: str, baud: int) -> Mapping[str, Any]:
        self.identify_counts[alias] += 1
        call_number = self.identify_counts[alias]
        self.calls.append(("identify", alias, port, baud, call_number))
        if (alias, call_number) in self.fail_identify_calls:
            raise TimeoutError("synthetic INFO timeout")
        phase = self._phase_for_image(alias, self.images[alias])
        if phase is None:
            raise TimeoutError("synthetic board has an unknown app image")
        profile = getattr(self.contract.boards[alias], phase)
        if baud != profile.serial_baud:
            raise TimeoutError("synthetic INFO baud mismatch")
        info: dict[str, Any] = {
            "chip": profile.chip,
            "flash_bytes": profile.flash_bytes,
            "firmware": profile.firmware,
            "version": profile.version,
            "cpu_mhz": profile.cpu_mhz,
            "serial_baud": profile.serial_baud,
            "radio": self.radio_overrides.get(alias, "off"),
        }
        info.update(self.info_overrides.get((alias, call_number), {}))
        return info

    def read_application_image(self, alias: str, port: str) -> bytes:
        self.read_counts[alias] += 1
        call_number = self.read_counts[alias]
        self.calls.append(("read", alias, port, call_number))
        if (alias, call_number) in self.fail_read_calls:
            raise OSError("synthetic application read failed")
        image = self.images[alias]
        if (alias, call_number) in self.radio_on_after_read_calls:
            self.radio_overrides[alias] = "on"
        if (alias, call_number) in self.corrupt_read_calls:
            return image + b"corrupt-readback"
        return image

    def write_application_image(self, alias: str, port: str, image: bytes) -> None:
        phase = self._phase_for_image(alias, image)
        phase = phase or "unknown"
        self.calls.append(("write", alias, port, phase))
        self.write_log.append((alias, phase))
        failure = self.write_failures.get((alias, phase))
        if failure == "before":
            raise OSError("synthetic write failed before mutation")
        if failure == "partial":
            self.images[alias] = image[: max(1, len(image) // 2)]
            raise OSError("synthetic partial write")
        self.images[alias] = image
        if failure == "after":
            raise OSError("synthetic write acknowledgement lost after mutation")


class CheckedInDraftGateTests(unittest.TestCase):
    def test_draft_rejects_before_device_or_receipt_callbacks(self) -> None:
        contract = synthetic_contract()
        ops = FakeDeviceOps(contract)
        sink = MemoryReceiptSink()
        with self.assertRaisesRegex(transaction.E4BoardCV2PlanNotExecutable, "DRAFT_NOT_EXECUTABLE"):
            transaction.admit_checked_in_plan(device_ops=ops, receipt_sink=sink)
        self.assertEqual(ops.calls, [])
        self.assertEqual(sink.events, [])


class ContractValidationTests(unittest.TestCase):
    def test_physical_execution_flag_and_unmarked_operations_reject_before_callbacks(self) -> None:
        contract = synthetic_contract()
        physically_enabled = transaction.SyntheticTransactionContract(
            contract.plan_sha256, contract.method_sha256, contract.draft_status,
            True, contract.boards, True,
        )
        ops = FakeDeviceOps(contract)
        sink = MemoryReceiptSink()
        with self.assertRaisesRegex(transaction.E4BoardCV2PlanNotExecutable, "physically non-executable"):
            transaction.simulate_provision_transaction(physically_enabled, ops, sink)
        self.assertEqual(ops.calls, [])
        self.assertEqual(sink.events, [])

        ops = FakeDeviceOps(contract)
        ops.synthetic_test_double = False
        with self.assertRaisesRegex(transaction.E4BoardCV2TransactionError, "explicitly marked synthetic"):
            transaction.simulate_provision_transaction(contract, ops, MemoryReceiptSink())
        self.assertEqual(ops.calls, [])

        ops = FakeDeviceOps(contract)
        sink = MemoryReceiptSink()
        sink.synthetic_test_double = False
        with self.assertRaisesRegex(transaction.E4BoardCV2TransactionError, "explicitly marked synthetic"):
            transaction.simulate_provision_transaction(contract, ops, sink)
        self.assertEqual(ops.calls, [])
        self.assertEqual(sink.events, [])

    def test_board_a_cannot_be_granted_write_permission(self) -> None:
        contract = synthetic_contract()
        boards = dict(contract.boards)
        boards["Board A"] = transaction.BoardContract(
            "Board A", "idle", PORTS["Board A"],
            contract.boards["Board A"].original, contract.boards["Board A"].session, True,
        )
        bad = transaction.SyntheticTransactionContract(
            contract.plan_sha256, contract.method_sha256, contract.draft_status,
            contract.physical_execution_permitted, boards, True,
        )
        ops = FakeDeviceOps(contract)
        with self.assertRaisesRegex(transaction.E4BoardCV2TransactionError, "Board A is verify-only"):
            transaction.simulate_provision_transaction(bad, ops, MemoryReceiptSink())
        self.assertEqual(ops.calls, [])

    def test_duplicate_ports_and_wrong_family_reject_before_callbacks(self) -> None:
        contract = synthetic_contract()
        boards = dict(contract.boards)
        b = boards["Board B"]
        boards["Board B"] = transaction.BoardContract(
            b.alias, b.role, PORTS["Board A"], b.original, b.session, b.flash_write_allowed,
        )
        duplicate = transaction.SyntheticTransactionContract(
            contract.plan_sha256, contract.method_sha256, contract.draft_status,
            contract.physical_execution_permitted, boards, True,
        )
        ops = FakeDeviceOps(contract)
        with self.assertRaisesRegex(transaction.E4BoardCV2TransactionError, "unique explicit COM"):
            transaction.simulate_provision_transaction(duplicate, ops, MemoryReceiptSink())
        self.assertEqual(ops.calls, [])

        c = contract.boards["Board C"]
        wrong_family = transaction.FirmwareImage(
            c.original.firmware, c.original.version, c.original.cpu_mhz, c.original.serial_baud,
            c.original.image, chip="ESP32", flash_bytes=4 * 1024 * 1024,
        )
        boards = dict(contract.boards)
        boards["Board C"] = transaction.BoardContract(
            c.alias, c.role, c.port, wrong_family, c.session, c.flash_write_allowed,
        )
        bad_family = transaction.SyntheticTransactionContract(
            contract.plan_sha256, contract.method_sha256, contract.draft_status,
            contract.physical_execution_permitted, boards, True,
        )
        ops = FakeDeviceOps(contract)
        with self.assertRaisesRegex(transaction.E4BoardCV2TransactionError, "ESP8266EX"):
            transaction.simulate_provision_transaction(bad_family, ops, MemoryReceiptSink())
        self.assertEqual(ops.calls, [])


class ProvisionTransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = synthetic_contract()
        self.ops = FakeDeviceOps(self.contract)
        self.sink = MemoryReceiptSink()

    def _run(self) -> dict[str, Any]:
        return transaction.simulate_provision_transaction(self.contract, self.ops, self.sink)

    def test_success_preflights_all_boards_then_writes_only_b_and_c(self) -> None:
        result = self._run()
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["attempted_write_boards"], ["Board B", "Board C"])
        self.assertEqual(result["board_a_write_count"], 0)
        self.assertEqual(result["tx_start_commands_sent"], 0)
        self.assertEqual(self.ops.write_log, [("Board B", "session"), ("Board C", "session")])
        first_write_index = next(i for i, call in enumerate(self.ops.calls) if call[0] == "write")
        self.assertEqual(
            {call[1] for call in self.ops.calls[:first_write_index] if call[0] == "identify"},
            set(transaction.BOARD_ORDER),
        )
        attempt_rows = [row for row in self.sink.events if row["event"] == "write_attempt"]
        self.assertEqual([row["board"] for row in attempt_rows], ["Board B", "Board C"])
        self.assertTrue(all(row["claim_class"] == "SYNTHETIC_TEST_ONLY" for row in self.sink.events))

    def test_every_board_identity_radio_and_full_readback_failure_prevents_writes(self) -> None:
        for alias in transaction.BOARD_ORDER:
            for failure in ("identity", "radio", "readback"):
                with self.subTest(alias=alias, failure=failure):
                    ops = FakeDeviceOps(self.contract)
                    sink = MemoryReceiptSink()
                    if failure == "identity":
                        ops.fail_identify_calls.add((alias, 1))
                    elif failure == "radio":
                        ops.radio_overrides[alias] = "on"
                    else:
                        ops.fail_read_calls.add((alias, 1))
                    result = transaction.simulate_provision_transaction(self.contract, ops, sink)
                    self.assertEqual(result["status"], "FAILED_PRECHECK")
                    self.assertEqual(result["attempted_write_boards"], [])
                    self.assertEqual(ops.write_log, [])
                    self.assertEqual(result["board_a_write_count"], 0)

    def test_b_partial_write_rolls_back_b_and_never_starts_c(self) -> None:
        self.ops.write_failures[("Board B", "session")] = "partial"
        result = self._run()
        self.assertEqual(result["status"], "FAILED_ROLLED_BACK")
        self.assertEqual(result["attempted_write_boards"], ["Board B"])
        self.assertEqual(self.ops.write_log, [("Board B", "session"), ("Board B", "original")])
        self.assertEqual(self.ops.images["Board B"], self.contract.boards["Board B"].original.image)
        self.assertEqual(result["board_a_write_count"], 0)

    def test_c_partial_write_rolls_back_in_reverse_order(self) -> None:
        self.ops.write_failures[("Board C", "session")] = "partial"
        result = self._run()
        self.assertEqual(result["status"], "FAILED_ROLLED_BACK")
        self.assertEqual(result["attempted_write_boards"], ["Board B", "Board C"])
        self.assertEqual(self.ops.write_log, [
            ("Board B", "session"), ("Board C", "session"),
            ("Board C", "original"), ("Board B", "original"),
        ])
        self.assertEqual(self.ops.images["Board B"], self.contract.boards["Board B"].original.image)
        self.assertEqual(self.ops.images["Board C"], self.contract.boards["Board C"].original.image)

    def test_target_readback_mismatch_rolls_back_c_then_b(self) -> None:
        self.ops.corrupt_read_calls.add(("Board C", 2))
        result = self._run()
        self.assertEqual(result["status"], "FAILED_ROLLED_BACK")
        self.assertEqual(self.ops.write_log, [
            ("Board B", "session"), ("Board C", "session"),
            ("Board C", "original"), ("Board B", "original"),
        ])

    def test_final_integrated_readback_reset_prevents_false_ready(self) -> None:
        # A's first full read is preflight; the second is final integrated
        # verification. Simulate that readback resetting A into radio-on state.
        self.ops.radio_on_after_read_calls.add(("Board A", 2))
        result = self._run()
        self.assertNotEqual(result["status"], "READY")
        self.assertEqual(result["status"], "FAILED_ROLLBACK_INCOMPLETE")
        self.assertEqual(result["board_a_write_count"], 0)
        self.assertNotIn(("Board A", "original"), self.ops.write_log)
        self.assertEqual(result["final_verification"]["Board A"], "E4BoardCV2TransactionError")

    def test_rollback_failure_is_not_reported_as_restored(self) -> None:
        self.ops.write_failures[("Board B", "session")] = "partial"
        self.ops.write_failures[("Board B", "original")] = "before"
        result = self._run()
        self.assertEqual(result["status"], "FAILED_ROLLBACK_INCOMPLETE")
        self.assertEqual(result["rollback"]["Board B"], "FAIL")
        self.assertEqual(result["board_a_write_count"], 0)

    def test_failed_attempt_journal_blocks_write_callback(self) -> None:
        self.sink.fail_once = ("provision", "write_attempt", "Board B")
        result = self._run()
        self.assertEqual(result["status"], "FAILED_NO_WRITES")
        self.assertEqual(self.ops.write_log, [])


class RestoreTransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = synthetic_contract()
        self.ops = FakeDeviceOps(self.contract)
        self.sink = MemoryReceiptSink()
        self.provision = transaction.simulate_provision_transaction(self.contract, self.ops, self.sink)
        if self.provision["status"] != "READY":
            raise AssertionError("synthetic provision fixture failed")

    def _restore(self, *, ports: Mapping[str, str] | None = None) -> dict[str, Any]:
        return transaction.simulate_restore_transaction(
            self.contract, self.provision, dict(ports or PORTS), self.ops, self.sink,
        )

    def test_restores_b_and_c_and_verifies_every_original_radio_off(self) -> None:
        result = self._restore()
        self.assertEqual(result["status"], "RESTORED")
        self.assertEqual(result["attempted_write_boards"], ["Board B", "Board C"])
        self.assertEqual(self.ops.write_log[-2:], [("Board B", "original"), ("Board C", "original")])
        self.assertEqual(result["board_a_write_count"], 0)

    def test_original_boards_are_verify_only_and_partial_retry_writes_only_c(self) -> None:
        self.ops.images["Board B"] = self.contract.boards["Board B"].original.image
        result = self._restore()
        self.assertEqual(result["status"], "RESTORED")
        self.assertEqual(result["attempted_write_boards"], ["Board C"])
        self.assertEqual(self.ops.write_log[-1], ("Board C", "original"))

    def test_all_original_state_requires_no_writes(self) -> None:
        for alias in transaction.BOARD_ORDER:
            self.ops.images[alias] = self.contract.boards[alias].original.image
        result = self._restore()
        self.assertEqual(result["status"], "RESTORED")
        self.assertEqual(result["attempted_write_boards"], [])
        self.assertEqual(self.ops.write_log, [("Board B", "session"), ("Board C", "session")])

    def test_unknown_image_wrong_profile_and_board_a_target_fail_before_restore_writes(self) -> None:
        unknown_ops = FakeDeviceOps(self.contract)
        unknown_provision = transaction.simulate_provision_transaction(
            self.contract, unknown_ops, MemoryReceiptSink(),
        )
        unknown_ops.images["Board C"] = b"unknown app image"
        unknown_result = transaction.simulate_restore_transaction(
            self.contract, unknown_provision, PORTS, unknown_ops, MemoryReceiptSink(),
        )
        self.assertEqual(unknown_result["status"], "FAILED_RESTORE_PRECHECK")
        self.assertEqual(unknown_result["attempted_write_boards"], [])
        self.assertEqual(unknown_ops.write_log, [("Board B", "session"), ("Board C", "session")])

        target_a_ops = FakeDeviceOps(self.contract)
        target_a_provision = transaction.simulate_provision_transaction(
            self.contract, target_a_ops, MemoryReceiptSink(),
        )
        target_a_ops.images["Board A"] = self.contract.boards["Board C"].session.image
        target_a_result = transaction.simulate_restore_transaction(
            self.contract, target_a_provision, PORTS, target_a_ops, MemoryReceiptSink(),
        )
        self.assertEqual(target_a_result["status"], "FAILED_RESTORE_PRECHECK")
        self.assertEqual(target_a_result["attempted_write_boards"], [])
        self.assertFalse(any(alias == "Board A" for alias, _phase in target_a_ops.write_log))

    def test_changed_port_map_or_preparation_hash_rejects_before_callbacks(self) -> None:
        ops = FakeDeviceOps(self.contract)
        before = len(ops.calls)
        with self.assertRaisesRegex(transaction.E4BoardCV2TransactionError, "port map differs"):
            transaction.simulate_restore_transaction(
                self.contract, self.provision, {**PORTS, "Board C": "COM99"}, ops, MemoryReceiptSink(),
            )
        self.assertEqual(len(ops.calls), before)

        wrong_receipt = dict(self.provision)
        wrong_receipt["plan_sha256"] = "c" * 64
        with self.assertRaisesRegex(transaction.E4BoardCV2TransactionError, "READY preparation receipt"):
            transaction.simulate_restore_transaction(self.contract, wrong_receipt, PORTS, ops, MemoryReceiptSink())
        self.assertEqual(len(ops.calls), before)

    def test_wrong_c_query_baud_falls_back_to_exact_session_profile_baud(self) -> None:
        result = self._restore()
        c_queries = [call for call in self.ops.calls if call[0] == "identify" and call[1] == "Board C"]
        self.assertTrue(any(call[3] == 460800 for call in c_queries))
        self.assertTrue(any(call[3] == 115200 for call in c_queries))
        self.assertEqual(result["status"], "RESTORED")

    def test_restore_failure_continues_safe_restore_of_other_board(self) -> None:
        self.ops.write_failures[("Board B", "original")] = "before"
        result = self._restore()
        self.assertEqual(result["status"], "FAILED_RESTORE_INCOMPLETE")
        self.assertEqual(result["restore_errors"]["Board B"], "OSError")
        self.assertEqual(self.ops.images["Board C"], self.contract.boards["Board C"].original.image)
        self.assertEqual(result["board_a_write_count"], 0)


if __name__ == "__main__":
    unittest.main()
