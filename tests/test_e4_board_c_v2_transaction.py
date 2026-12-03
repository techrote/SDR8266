"""Failure-injection coverage for the synthetic-only Board C v2 transaction core."""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
import sys
import unittest
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_executable_plan as candidate_builder
from sdr8266 import e4_board_c_v2_transaction as transaction
from sdr8266.e4_board_c_v2_plan import DEFAULT_PLAN, DEFAULT_TEMPLATES, _compact_json_sha256


PORTS = {"Board A": "COM91", "Board B": "COM92", "Board C": "COM93"}
PLAN_IMAGES = {
    "Board A": {
        "original": "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "session": "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
    },
    "Board B": {
        "original": "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "session": "dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin",
    },
    "Board C": {
        "original": "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
        "session": "dist/rx-0.1.10/sdr8266-rx-iqest-0.1.10.bin",
    },
}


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


def _json_bytes(value: Mapping[str, Any]) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _frozen_plan_bytes(
    candidate_plan: Mapping[str, Any], candidate_receipt: Mapping[str, Any], candidate_receipt_bytes: bytes,
    *, method_sha256: str, generator_sha256: str, template_sha256: str, analysis_sha256: str,
) -> bytes:
    frozen = json.loads(DEFAULT_PLAN.read_text(encoding="utf-8"))
    schedule_sha256 = candidate_plan["schedule_sha256"]
    candidate_hash = candidate_receipt["plan"]["sha256"]
    receipt_hash = hashlib.sha256(candidate_receipt_bytes).hexdigest()
    frozen.update({
        "schema": transaction.EXECUTABLE_PLAN_SCHEMA,
        "claim_class": "FROZEN_EXECUTABLE_PLAN",
        "draft_status": "FROZEN_EXECUTABLE",
        "seed": candidate_plan["seed"],
        "schedule": candidate_plan["schedule"],
        "schedule_sha256": schedule_sha256,
        "candidate_plan_sha256": candidate_hash,
        "candidate_receipt_sha256": receipt_hash,
        "analysis_sha256": analysis_sha256,
        "frozen_inputs": {
            "method_sha256": method_sha256,
            "generator_sha256": generator_sha256,
            "template_sha256": template_sha256,
            "schedule_sha256": schedule_sha256,
            "analysis_sha256": analysis_sha256,
        },
        "execution_seed_provenance": {
            "status": "RECORDED_CLAIM_ONLY_ORIGIN_UNPROVEN",
            "candidate_plan_sha256": candidate_hash,
            "candidate_receipt_sha256": receipt_hash,
            "accepted_seed": candidate_plan["seed"],
            "raw_seed_draws_hex": candidate_receipt["raw_seed_draws_hex"],
            "draw_origin": "CALLER_SUPPLIED_BYTES; OS CSPRNG ORIGIN NOT PROVEN",
            "schedule_sha256": schedule_sha256,
        },
    })
    frozen["draft_enforcement"]["state"] = "FROZEN_EXECUTABLE"
    frozen["draft_enforcement"]["physical_execution_permitted_from_this_artifact"] = True
    frozen["design"]["profile_order_by_block"] = candidate_plan["design"]["profile_order_by_block"]
    return _json_bytes(frozen)


def plan_bound_fixture(seed: int = 0x13579BDF) -> dict[str, Any]:
    """Synthetic candidate/receipt/freeze tuple; no OS random draw or device call."""
    candidate = candidate_builder.build_executable_plan_candidate(
        seed=seed,
        raw_seed_draws=[seed.to_bytes(4, "big")],
        receipt_context={
            "draw_tool": "fixed test bytes; not a CSPRNG draw",
            "timestamp_utc": "2026-12-03T00:00:00Z",
            "host_runtime": {"fixture": "unittest"},
        },
    )
    receipt = candidate.receipt
    method_bytes = Path(candidate_builder.DEFAULT_METHOD).read_bytes()
    generator_bytes = Path(candidate_builder.__file__).read_bytes()
    template_bytes = DEFAULT_TEMPLATES.read_bytes()
    analysis_source_bytes = {
        source["path"]: (candidate_builder.REPO_ROOT / source["path"]).read_bytes()
        for source in receipt["analysis_sources"]
    }
    frozen_plan_bytes = _frozen_plan_bytes(
        candidate.plan, receipt, candidate.receipt_bytes,
        method_sha256=receipt["method"]["sha256"],
        generator_sha256=receipt["generator"]["sha256"],
        template_sha256=receipt["template"]["sha256"],
        analysis_sha256=receipt["analysis_sha256"],
    )
    images_by_board = {
        alias: {
            phase: (ROOT / PLAN_IMAGES[alias][phase]).read_bytes()
            for phase in ("original", "session")
        }
        for alias in transaction.BOARD_ORDER
    }
    return {
        "candidate_plan_bytes": candidate.plan_bytes,
        "candidate_receipt_bytes": candidate.receipt_bytes,
        "frozen_plan_bytes": frozen_plan_bytes,
        "method_bytes": method_bytes,
        "generator_bytes": generator_bytes,
        "template_bytes": template_bytes,
        "analysis_source_bytes": analysis_source_bytes,
        "images_by_board": images_by_board,
        "ports_by_board": dict(PORTS),
    }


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
        self.omit_info_fields: dict[tuple[str, int], set[str]] = {}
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
            "serial_format": "8N1",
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
        info.update(self.info_overrides.get((alias, call_number), {}))
        for field in self.omit_info_fields.get((alias, call_number), set()):
            info.pop(field, None)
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

    def test_seeded_candidate_is_not_itself_a_frozen_executable_plan(self) -> None:
        data = plan_bound_fixture()
        data["frozen_plan_bytes"] = data["candidate_plan_bytes"]
        with self.assertRaisesRegex(transaction.E4BoardCV2PlanNotExecutable, "separate frozen plan"):
            transaction.admit_executable_transaction_contract(**data)


class PlanBoundAdmissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = plan_bound_fixture()

    def test_frozen_plan_binds_candidate_sources_images_and_seed_claim_limit(self) -> None:
        contract = transaction.admit_executable_transaction_contract(**self.data)
        self.assertTrue(contract.synthetic_fixture)
        self.assertFalse(contract.physical_execution_permitted)
        self.assertFalse(contract.seed_origin_proof_available)
        self.assertEqual(contract.candidate_plan_sha256,
                         json.loads(self.data["candidate_receipt_bytes"])["plan"]["sha256"])
        self.assertEqual(contract.analysis_sha256,
                         json.loads(self.data["candidate_receipt_bytes"])["analysis_sha256"])
        self.assertEqual(set(contract.pinned_image_hashes or {}), set(transaction.BOARD_ORDER))

        ops = FakeDeviceOps(contract)
        result = transaction.simulate_provision_transaction(contract, ops, MemoryReceiptSink())
        self.assertEqual(result["status"], "READY")
        self.assertEqual(ops.write_log, [("Board B", "session"), ("Board C", "session")])
        self.assertEqual(result["board_a_write_count"], 0)
        self.assertEqual(result["tx_start_commands_sent"], 0)
        self.assertFalse(result["seed_origin_proof_available"])
        self.assertEqual(result["analysis_sha256"], contract.analysis_sha256)

    def test_20261204_is_not_rejected_by_value_when_separately_frozen(self) -> None:
        contract = transaction.admit_executable_transaction_contract(**plan_bound_fixture(seed=20261204))
        self.assertEqual(contract.accepted_seed, 20261204)

    def test_rehashed_balanced_schedule_for_another_seed_is_rejected(self) -> None:
        data = dict(self.data)
        candidate = json.loads(data["candidate_plan_bytes"].decode("utf-8"))
        receipt = json.loads(data["candidate_receipt_bytes"].decode("utf-8"))
        draft = json.loads(DEFAULT_PLAN.read_text(encoding="utf-8"))
        rows, order = candidate_builder._make_schedule(0x2468ACE1, draft)
        schedule_hash = _compact_json_sha256(rows)
        candidate["schedule"] = rows
        candidate["schedule_sha256"] = schedule_hash
        candidate["design"]["profile_order_by_block"] = order
        candidate["randomization"]["seed_provenance"]["schedule_sha256"] = schedule_hash
        data["candidate_plan_bytes"] = _json_bytes(candidate)
        receipt["schedule_sha256"] = schedule_hash
        receipt["plan"]["sha256"] = hashlib.sha256(data["candidate_plan_bytes"]).hexdigest()
        data["candidate_receipt_bytes"] = _json_bytes(receipt)
        data["frozen_plan_bytes"] = _frozen_plan_bytes(
            candidate, receipt, data["candidate_receipt_bytes"],
            method_sha256=receipt["method"]["sha256"],
            generator_sha256=receipt["generator"]["sha256"],
            template_sha256=receipt["template"]["sha256"],
            analysis_sha256=receipt["analysis_sha256"],
        )
        with self.assertRaisesRegex(transaction.E4BoardCV2PlanNotExecutable, "differ from seed regeneration"):
            transaction.admit_executable_transaction_contract(**data)

    def test_bad_candidate_time_and_plan_image_mutation_are_rejected(self) -> None:
        receipt = json.loads(self.data["candidate_receipt_bytes"].decode("utf-8"))
        receipt["timestamp_utc"] = "yesterday"
        bad_time = dict(self.data)
        bad_time["candidate_receipt_bytes"] = _json_bytes(receipt)
        with self.assertRaisesRegex(transaction.E4BoardCV2PlanNotExecutable, "valid explicit UTC ISO-8601"):
            transaction.admit_executable_transaction_contract(**bad_time)

        bad_image = dict(self.data)
        images = {alias: dict(phases) for alias, phases in self.data["images_by_board"].items()}
        images["Board B"]["session"] = images["Board B"]["session"][:-1] + b"x"
        bad_image["images_by_board"] = images
        with self.assertRaisesRegex(transaction.E4BoardCV2PlanNotExecutable, "plan-pinned SHA-256"):
            transaction.admit_executable_transaction_contract(**bad_image)

    def test_json_parser_rejects_overflowing_float(self) -> None:
        with self.assertRaisesRegex(transaction.E4BoardCV2PlanNotExecutable, "strict UTF-8 JSON"):
            transaction._parse_json(b'{"unused_extension":1e999}', "candidate receipt")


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

    def test_board_b_requires_zero_tx_window_and_every_shutdown_readback(self) -> None:
        required_off = (
            "tx_window_ms", "shutdown_checks_passed", "tone_gate_off_readback",
            "pbus_teardown_ok", "manual_mode_off_readback", "wifi_off_readback",
            "tx_clock_disable_issued", "tx_clock_readback",
        )
        for field in required_off:
            with self.subTest(missing=field):
                ops = FakeDeviceOps(self.contract)
                ops.omit_info_fields[("Board B", 1)] = {field}
                result = transaction.simulate_provision_transaction(self.contract, ops, MemoryReceiptSink())
                self.assertEqual(result["status"], "FAILED_PRECHECK")
                self.assertEqual(ops.write_log, [])
        ops = FakeDeviceOps(self.contract)
        ops.info_overrides[("Board B", 1)] = {"tx_window_ms": 1}
        result = transaction.simulate_provision_transaction(self.contract, ops, MemoryReceiptSink())
        self.assertEqual(result["status"], "FAILED_PRECHECK")
        self.assertEqual(ops.write_log, [])

    def test_serial_format_is_8n1_when_reported_and_required(self) -> None:
        for mutate in ("missing", "wrong"):
            with self.subTest(mutate=mutate):
                ops = FakeDeviceOps(self.contract)
                if mutate == "missing":
                    ops.omit_info_fields[("Board C", 1)] = {"serial_format"}
                else:
                    ops.info_overrides[("Board C", 1)] = {"serial_format": "8N2"}
                result = transaction.simulate_provision_transaction(self.contract, ops, MemoryReceiptSink())
                self.assertEqual(result["status"], "FAILED_PRECHECK")
                self.assertEqual(ops.write_log, [])

    def test_reported_baud_is_cross_checked_and_c_original_requires_explicit_profile(self) -> None:
        ops = FakeDeviceOps(self.contract)
        ops.omit_info_fields[("Board C", 1)] = {"serial_baud"}
        result = transaction.simulate_provision_transaction(self.contract, ops, MemoryReceiptSink())
        self.assertEqual(result["status"], "FAILED_PRECHECK")
        self.assertEqual(ops.write_log, [])

        ops = FakeDeviceOps(self.contract)
        ops.info_overrides[("Board C", 1)] = {"serial_baud": 115200}
        result = transaction.simulate_provision_transaction(self.contract, ops, MemoryReceiptSink())
        self.assertEqual(result["status"], "FAILED_PRECHECK")
        self.assertEqual(ops.write_log, [])

    def test_board_a_and_b_may_omit_optional_serial_info_fields(self) -> None:
        ops = FakeDeviceOps(self.contract)
        ops.omit_info_fields[("Board A", 1)] = {"serial_baud", "serial_format"}
        ops.omit_info_fields[("Board B", 1)] = {"serial_baud", "serial_format"}
        result = transaction.simulate_provision_transaction(self.contract, ops, MemoryReceiptSink())
        self.assertEqual(result["status"], "READY")
        self.assertEqual(ops.write_log, [
            ("Board B", "session"),
            ("Board C", "session"),
        ])

    def test_b_partial_write_rolls_back_b_and_never_starts_c(self) -> None:
        self.ops.write_failures[("Board B", "session")] = "partial"
        result = self._run()
        self.assertEqual(result["status"], "FAILED_ROLLBACK_INCOMPLETE")
        self.assertEqual(result["attempted_write_boards"], ["Board B"])
        self.assertEqual(self.ops.write_log, [("Board B", "session")])
        self.assertNotEqual(self.ops.images["Board B"], self.contract.boards["Board B"].original.image)
        self.assertEqual(result["rollback"]["Board B"], "FAIL")
        self.assertEqual(result["board_a_write_count"], 0)

    def test_c_ack_loss_rolls_back_in_reverse_order(self) -> None:
        self.ops.write_failures[("Board C", "session")] = "after"
        result = self._run()
        self.assertEqual(result["status"], "FAILED_ROLLED_BACK")
        self.assertEqual(self.ops.write_log, [
            ("Board B", "session"), ("Board C", "session"),
            ("Board C", "original"), ("Board B", "original"),
        ])
        self.assertEqual(self.ops.images["Board B"], self.contract.boards["Board B"].original.image)
        self.assertEqual(self.ops.images["Board C"], self.contract.boards["Board C"].original.image)

    def test_c_partial_unknown_image_fails_closed_while_rolling_back_known_b(self) -> None:
        self.ops.write_failures[("Board C", "session")] = "partial"
        result = self._run()
        self.assertEqual(result["status"], "FAILED_ROLLBACK_INCOMPLETE")
        self.assertEqual(result["attempted_write_boards"], ["Board B", "Board C"])
        self.assertEqual(self.ops.write_log, [
            ("Board B", "session"), ("Board C", "session"), ("Board B", "original"),
        ])
        self.assertEqual(self.ops.images["Board B"], self.contract.boards["Board B"].original.image)
        self.assertNotEqual(self.ops.images["Board C"], self.contract.boards["Board C"].original.image)
        self.assertEqual(result["rollback"]["Board C"], "FAIL")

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
        self.ops.write_failures[("Board B", "session")] = "after"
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

    def test_failed_restore_can_retry_only_the_remaining_session_board(self) -> None:
        self.ops.write_failures[("Board B", "original")] = "before"
        first = self._restore()
        self.assertEqual(first["status"], "FAILED_RESTORE_INCOMPLETE")
        self.assertEqual(self.ops.images["Board B"], self.contract.boards["Board B"].session.image)
        self.assertEqual(self.ops.images["Board C"], self.contract.boards["Board C"].original.image)

        self.ops.write_failures.clear()
        second = self._restore()
        self.assertEqual(second["status"], "RESTORED")
        self.assertEqual(second["attempted_write_boards"], ["Board B"])
        self.assertEqual(self.ops.write_log[-1], ("Board B", "original"))
        self.assertFalse(any(alias == "Board A" for alias, _phase in self.ops.write_log))

    def test_restore_write_journal_failure_blocks_that_write(self) -> None:
        self.sink.fail_once = ("restore", "write_attempt", "Board B")
        result = self._restore()
        self.assertEqual(result["status"], "FAILED_RESTORE_INCOMPLETE")
        self.assertNotIn(("Board B", "original"), self.ops.write_log)
        self.assertIn(("Board C", "original"), self.ops.write_log)
        self.assertEqual(result["board_a_write_count"], 0)


if __name__ == "__main__":
    unittest.main()
