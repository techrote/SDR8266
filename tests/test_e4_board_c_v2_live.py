"""Hardware-free failure-injection tests for the Board C v2 live adapter."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_freeze as freeze  # noqa: E402
from sdr8266 import e4_board_c_v2_identity as identity  # noqa: E402
from sdr8266 import e4_board_c_v2_live as live  # noqa: E402
from sdr8266 import e4_board_c_v2_physical_replay as physical_replay  # noqa: E402
from sdr8266 import e4_board_c_v2_transaction as transaction  # noqa: E402


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
HASHES = {
    "plan_sha256": "a" * 64,
    "seed_receipt_sha256": "b" * 64,
    "schedule_sha256": "c" * 64,
    "method_sha256": "d" * 64,
    "candidate_plan_sha256": "e" * 64,
    "analysis_sha256": "f" * 64,
    "generator_sha256": "1" * 64,
    "template_sha256": "2" * 64,
}


def _firmware(firmware: str, version: str, cpu: int, baud: int, marker: str) -> transaction.FirmwareImage:
    return transaction.FirmwareImage(
        firmware=firmware,
        version=version,
        cpu_mhz=cpu,
        serial_baud=baud,
        image=("test-only-image:" + marker).encode("ascii").ljust(32, b"!"),
    )


def _synthetic_live_plan() -> live._LivePlan:
    a = _firmware("sdr8266-rawburst", "0.1.3", 80, 115200, "a-original")
    b0 = _firmware("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200, "b-original")
    b1 = _firmware("sdr8266-tx-fixed-2412", "0.1.16", 80, 115200, "b-session")
    c0 = _firmware("sdr8266-rawburst", "0.1.5", 160, 460800, "c-original")
    c1 = _firmware("sdr8266-rx-iqest", "0.1.10", 80, 115200, "c-session")
    return live._LivePlan(
        plan={"draft_status": "SYNTHETIC_TEST_ONLY"},
        plan_sha256=HASHES["plan_sha256"],
        seed_receipt_sha256=HASHES["seed_receipt_sha256"],
        schedule_sha256=HASHES["schedule_sha256"],
        accepted_seed=1,
        method_sha256=HASHES["method_sha256"],
        candidate_plan_sha256=HASHES["candidate_plan_sha256"],
        analysis_sha256=HASHES["analysis_sha256"],
        generator_sha256=HASHES["generator_sha256"],
        template_sha256=HASHES["template_sha256"],
        boards={
            "Board A": transaction.BoardContract("Board A", "idle", PORTS["Board A"], a, a, False),
            "Board B": transaction.BoardContract("Board B", "source", PORTS["Board B"], b0, b1, True),
            "Board C": transaction.BoardContract("Board C", "receiver", PORTS["Board C"], c0, c1, True),
        },
        source_identities={},
    )


class FakeJournal:
    """Immediate-durability test double with inspectable event ordering."""

    def __init__(self, root: Path, relative_dir: str = "run") -> None:
        self.transaction_dir = root / relative_dir
        self.transaction_dir.mkdir(parents=True)
        self.events: list[dict[str, Any]] = []
        self.sequence = 0
        self.last_event_sha256 = "0" * 64
        self.closed = False

    def record(self, event: Mapping[str, Any]) -> dict[str, Any]:
        item = dict(event)
        self.events.append(item)
        self.sequence += 1
        self.last_event_sha256 = hashlib.sha256(
            json.dumps(item, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return item

    append = record

    def close(self) -> None:
        self.closed = True


class FakeOps:
    """Synthetic device state; methods cannot arm or start a transmitter."""

    def __init__(self, contract: live._LivePlan, journal: FakeJournal | None = None) -> None:
        self.contract = contract
        self.journal = journal
        self.current_images = {
            alias: board.original.image for alias, board in contract.boards.items()
        }
        self.endpoint_checks = 0
        self.identities: list[tuple[str, str]] = []
        self.reads: list[tuple[str, int]] = []
        self.writes: list[tuple[str, str, str]] = []
        self.write_intents_seen: list[tuple[str, str]] = []
        self.fail_c_session_after_full_write = False
        self.fail_c_session_partial = False
        self.board_b_radio_on = False
        self.estop_calls: list[tuple[str, str]] = []
        self.rearm_board_b_on_board_c_identify = False
        self.fail_estop = False

    def verify_selected_endpoints(self) -> None:
        self.endpoint_checks += 1

    def identify(self, alias: str, port: str, profile: transaction.FirmwareImage) -> Mapping[str, Any]:
        self.identities.append((alias, profile.version))
        if alias == "Board C" and self.rearm_board_b_on_board_c_identify:
            self.board_b_radio_on = True
            self.rearm_board_b_on_board_c_identify = False
        info: dict[str, Any] = {
            "chip": profile.chip,
            "flash_bytes": profile.flash_bytes,
            "firmware": profile.firmware,
            "version": profile.version,
            "cpu_mhz": profile.cpu_mhz,
            "serial_baud": profile.serial_baud,
            "serial_format": "8N1",
            "radio": "off",
        }
        if alias == "Board B":
            if self.board_b_radio_on:
                info["radio"] = "tx"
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
        return info

    def flash_bytes(self, alias: str, port: str) -> int:
        return live._FLASH_BYTES

    def read_application_image(self, alias: str, port: str, length: int) -> bytes:
        self.reads.append((alias, length))
        return self.current_images[alias][:length]

    def write_application_image(
        self, alias: str, port: str, profile: transaction.FirmwareImage,
    ) -> None:
        if self.journal is not None:
            last = self.journal.events[-1] if self.journal.events else {}
            if (last.get("event") != "write_attempt" or last.get("board") != alias
                    or last.get("image_sha256") != profile.sha256):
                raise AssertionError("flash write reached the fake device before its journal intent")
            if alias == "Board B":
                previous = self.journal.events[-2] if len(self.journal.events) > 1 else {}
                expected_profile = "original" if profile.version == "0.1.16" else "session"
                if (previous.get("event") != "prewrite_off_verified"
                        or previous.get("board") != "Board B"
                        or previous.get("profile") != expected_profile
                        or previous.get("port_locator") != port
                        or previous.get("radio_off_verified") is not True
                        or previous.get("tx_start_commands_sent") != 0):
                    raise AssertionError("Board B flash write lacked an immediately preceding fresh off proof")
            self.write_intents_seen.append((alias, profile.sha256))
        self.writes.append((alias, profile.version, profile.sha256))
        if alias == "Board C" and profile.version == "0.1.10" and self.fail_c_session_partial:
            self.current_images[alias] = b"partial-c-session-image".ljust(len(profile.image), b"?")
            raise OSError("injected partial write")
        self.current_images[alias] = profile.image
        if alias == "Board C" and profile.version == "0.1.10" and self.fail_c_session_after_full_write:
            raise OSError("injected completion-ack failure after full image write")

    def estop_tx(self, alias: str, port: str) -> Mapping[str, Any]:
        self.estop_calls.append((alias, port))
        if alias != "Board B":
            raise AssertionError("ESTOP is permitted only for the fixed Board B source")
        if self.fail_estop:
            return {"result": "FAIL", "radio_off_verified": False}
        self.board_b_radio_on = False
        return {"result": "PASS", "radio_off_verified": True}


def _valid_plan_object() -> SimpleNamespace:
    profiles = {
        "Board A": {
            "original": ("sdr8266-rawburst", "0.1.3", 80, 115200, b"a" * 32),
            "session": ("sdr8266-rawburst", "0.1.3", 80, 115200, b"a" * 32),
        },
        "Board B": {
            "original": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200, b"b" * 32),
            "session": ("sdr8266-tx-fixed-2412", "0.1.16", 80, 115200, b"c" * 32),
        },
        "Board C": {
            "original": ("sdr8266-rawburst", "0.1.5", 160, 460800, b"d" * 32),
            "session": ("sdr8266-rx-iqest", "0.1.10", 80, 115200, b"e" * 32),
        },
    }
    role_profiles: dict[str, Any] = {}
    for alias, phases in profiles.items():
        role_profiles[alias] = {}
        for phase, (firmware, version, cpu, baud, image) in phases.items():
            role_profiles[alias][phase] = {
                "firmware": firmware,
                "version": version,
                "cpu_mhz": cpu,
                "serial_baud": baud,
                "app_image_sha256": hashlib.sha256(image).hexdigest(),
            }
    frozen_inputs = {
        "method_sha256": "d" * 64,
        "generator_sha256": "1" * 64,
        "template_sha256": "2" * 64,
        "analysis_source_manifest_sha256": "f" * 64,
    }
    plan = {
        "draft_status": "FROZEN_EXECUTABLE",
        "claim_class": "FROZEN_EXECUTABLE_PLAN",
        "draft_enforcement": {"physical_execution_permitted_from_this_artifact": True},
        "frozen_inputs": frozen_inputs,
        "role_profiles": role_profiles,
    }
    required = tuple({"path": path, "sha256": "3" * 64}
                     for path in sorted(live._REQUIRED_REVIEWED_SOURCES))
    return SimpleNamespace(
        plan=plan,
        plan_sha256="a" * 64,
        seed_receipt_sha256="b" * 64,
        schedule_sha256="c" * 64,
        seed=1,
        required_source_identities=required,
        test_fixture_only=False,
    )


def _synthetic_image_path_map(root: Path) -> dict[str, dict[str, Path]]:
    markers = {
        "Board A": {"original": b"a" * 32, "session": b"a" * 32},
        "Board B": {"original": b"b" * 32, "session": b"c" * 32},
        "Board C": {"original": b"d" * 32, "session": b"e" * 32},
    }
    result: dict[str, dict[str, Path]] = {}
    for alias, phases in markers.items():
        result[alias] = {}
        for phase, data in phases.items():
            path = root / f"{alias.replace(' ', '-')}-{phase}.bin"
            path.write_bytes(data)
            result[alias][phase] = path
    return result


class E4BoardCV2LiveTests(unittest.TestCase):
    def test_reviewed_text_source_identity_is_crlf_independent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "sample.py"
            source.write_bytes(b"alpha\r\nbeta\r\n")
            expected = freeze._source_sha256("sample.py", source.read_bytes())
            live._verify_reviewed_source_bytes({"sample.py": expected}, root)

            source.write_bytes(b"alpha\nbeta\n")
            live._verify_reviewed_source_bytes({"sample.py": expected}, root)

            source.write_bytes(b"alpha\r\nbeta\r\nchanged\r\n")
            with self.assertRaisesRegex(live.E4BoardCV2LiveError, "reviewed toolchain source changed"):
                live._verify_reviewed_source_bytes({"sample.py": expected}, root)

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "evidence-root"
        self.root.mkdir()
        self.contract = _synthetic_live_plan()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _journal(self, relative_dir: str = "run") -> FakeJournal:
        return FakeJournal(self.root, relative_dir)

    def test_prepare_journals_each_intent_before_write_and_never_writes_board_a(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)

        result = live._prepare_state_machine(self.contract, ops, journal, PORTS, self.root)

        self.assertEqual(result["result"], "READY")
        self.assertEqual([(alias, version) for alias, version, _ in ops.writes], [
            ("Board B", "0.1.16"), ("Board C", "0.1.10"),
        ])
        self.assertEqual(len(ops.write_intents_seen), 2)
        intents = [event for event in journal.events if event.get("event") == "write_attempt"]
        self.assertEqual([(event["board"], event["image_sha256"]) for event in intents],
                         ops.write_intents_seen)
        # FakeOps asserts at each physical-write callback that the immediately
        # preceding durable journal event is the matching intent.
        self.assertEqual(len(intents), len(ops.writes))
        verified_originals = [event for event in journal.events
                              if event.get("event") == "verified" and event.get("phase") == "preflight"]
        self.assertEqual([event["board"] for event in verified_originals], ["Board A", "Board B", "Board C"])
        self.assertTrue(all(event["board"] != "Board A" for event in journal.events
                            if event.get("event") == "write_attempt"))
        self.assertEqual(ops.current_images["Board A"], self.contract.boards["Board A"].original.image)
        self.assertEqual(result["tx_arm_commands_sent"], 0)
        self.assertEqual(result["tx_start_commands_sent"], 0)

    def test_prepare_rechecks_rearmed_board_b_and_estops_before_flash_write(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.rearm_board_b_on_board_c_identify = True

        result = live._prepare_state_machine(self.contract, ops, journal, PORTS, self.root)

        self.assertEqual(result["result"], "READY")
        self.assertEqual(ops.estop_calls, [("Board B", PORTS["Board B"])])
        b_write = next(index for index, event in enumerate(journal.events)
                       if event.get("event") == "write_attempt" and event.get("board") == "Board B")
        self.assertEqual(journal.events[b_write - 1]["event"], "prewrite_off_verified")
        self.assertEqual(journal.events[b_write - 2]["event"], "estop_verified")
        self.assertEqual(journal.events[b_write - 3]["event"], "estop_attempt")
        self.assertFalse(ops.board_b_radio_on)
        self.assertEqual(result["tx_start_commands_sent"], 0)

    def test_prepare_fails_closed_when_rearmed_board_b_estop_fails(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.rearm_board_b_on_board_c_identify = True
        ops.fail_estop = True

        result = live._prepare_state_machine(self.contract, ops, journal, PORTS, self.root)

        self.assertNotEqual(result["result"], "READY")
        self.assertEqual(ops.estop_calls, [("Board B", PORTS["Board B"])])
        self.assertEqual(ops.writes, [])
        self.assertTrue(ops.board_b_radio_on)
        self.assertTrue(any(event.get("event") == "estop_attempt"
                            and event.get("phase") == "prepare" for event in journal.events))
        self.assertFalse(any(event.get("event") == "prewrite_off_verified"
                             for event in journal.events))

    def test_board_a_classification_reads_only_its_original_profile(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        board_a = self.contract.boards["Board A"]

        classified = live._classify_current_profile(
            self.contract, ops, journal, board_a, phase="test_classify", allow_tx_estop=False,
        )

        self.assertEqual(classified, "original")
        self.assertEqual(ops.reads, [("Board A", len(board_a.original.image))])
        self.assertEqual(ops.writes, [])
        self.assertEqual(ops.identities, [("Board A", "0.1.3")])

    def test_restore_classifications_journal_the_verified_radio_off_state(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)

        for alias in transaction.BOARD_ORDER:
            live._classify_current_profile(
                self.contract, ops, journal, self.contract.boards[alias],
                phase="restore_classify", allow_tx_estop=(alias == "Board B"),
            )

        verified = [event for event in journal.events
                    if event.get("phase") == "restore_classify" and event.get("event") == "verified"]
        self.assertEqual([event["board"] for event in verified], list(transaction.BOARD_ORDER))
        for event in verified:
            with self.subTest(board=event["board"]):
                self.assertEqual(event["radio_state"], "off")
                self.assertIs(event["radio_off_verified"], True)
                self.assertEqual(event["tx_start_commands_sent"], 0)

    def test_restore_classification_records_fresh_off_readback_after_estop(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.board_b_radio_on = True

        classified = live._classify_current_profile(
            self.contract, ops, journal, self.contract.boards["Board B"],
            phase="restore_classify", allow_tx_estop=True,
        )

        self.assertEqual(classified, "original")
        self.assertEqual(ops.estop_calls, [("Board B", PORTS["Board B"])])
        event = journal.events[-1]
        self.assertEqual(event["event"], "verified")
        self.assertEqual(event["radio_state"], "off")
        self.assertIs(event["radio_off_verified"], True)
        self.assertEqual(event["tx_start_commands_sent"], 0)

    def test_live_restore_journal_passes_pinned_restore_replay(self) -> None:
        prepared = self.root / "prepared"
        prepared.mkdir()
        prepare_journal_bytes = b'{"fixture":"prepared"}\n'
        (prepared / "events.jsonl").write_bytes(prepare_journal_bytes)
        prepare_receipt_bytes = b'{"fixture":"ready"}\n'
        prepare_receipt = {"journal_event_count": 1}

        class ImageAwareFakeOps(FakeOps):
            def identify(self, alias: str, port: str,
                         profile: transaction.FirmwareImage) -> Mapping[str, Any]:
                board = self.contract.boards[alias]
                current = self.current_images[alias]
                actual_profile = (board.original if current == board.original.image
                                  else board.session)
                return super().identify(alias, port, actual_profile)

        ops = ImageAwareFakeOps(self.contract)
        ops.current_images["Board B"] = self.contract.boards["Board B"].session.image
        ops.current_images["Board C"] = self.contract.boards["Board C"].session.image

        with (patch.object(live, "_validate_frozen_inputs", return_value=SimpleNamespace()),
              patch.object(live, "_build_live_plan", return_value=self.contract),
              patch.object(live, "_load_prepare_receipt",
                           return_value=(prepare_receipt, prepare_receipt_bytes, {}))):
            result = live.restore_physical_session(
                inputs=SimpleNamespace(), ports_by_board=PORTS,
                prepared_dir="prepared", transaction_dir="restore",
                evidence_root=self.root, operator_confirmed_physical_restore=True,
                device_ops=ops,
            )

        self.assertEqual(result["result"], "RESTORED")
        terminal = json.loads(Path(result["terminal_receipt"]).read_text(encoding="utf-8"))
        bindings = self.contract.journal_bindings(
            preparation_journal_sha256=hashlib.sha256(prepare_journal_bytes).hexdigest(),
            preparation_receipt_sha256=hashlib.sha256(prepare_receipt_bytes).hexdigest(),
        )
        journal_replay = live.verify_journal(
            self.root, "restore", expected_bindings=bindings,
            expected_event_count=terminal["journal_event_count"],
            expected_last_event_sha256=terminal["journal_last_event_sha256"],
        )
        events = physical_replay._event_records(journal_replay)
        replay_plan = {
            "role_profiles": {
                alias: {
                    "original": {"app_image_sha256": board.original.sha256},
                    "session": {"app_image_sha256": board.session.sha256},
                }
                for alias, board in self.contract.boards.items()
            },
        }
        physical_replay._verify_restore_journal(
            events, replay_plan, PORTS, terminal,
            hashlib.sha256(prepare_receipt_bytes).hexdigest(),
            hashlib.sha256(prepare_journal_bytes).hexdigest(),
            prepare_receipt["journal_event_count"],
        )

    def test_live_restore_estop_journal_passes_pinned_restore_replay(self) -> None:
        prepared = self.root / "prepared-estop"
        prepared.mkdir()
        prepare_journal_bytes = b'{"fixture":"prepared"}\n'
        (prepared / "events.jsonl").write_bytes(prepare_journal_bytes)
        prepare_receipt_bytes = b'{"fixture":"ready"}\n'
        prepare_receipt = {"journal_event_count": 1}

        class ImageAwareFakeOps(FakeOps):
            def identify(self, alias: str, port: str,
                         profile: transaction.FirmwareImage) -> Mapping[str, Any]:
                board = self.contract.boards[alias]
                current = self.current_images[alias]
                actual_profile = (board.original if current == board.original.image
                                  else board.session)
                return super().identify(alias, port, actual_profile)

        ops = ImageAwareFakeOps(self.contract)
        ops.current_images["Board B"] = self.contract.boards["Board B"].session.image
        ops.current_images["Board C"] = self.contract.boards["Board C"].session.image
        ops.board_b_radio_on = True

        with (patch.object(live, "_validate_frozen_inputs", return_value=SimpleNamespace()),
              patch.object(live, "_build_live_plan", return_value=self.contract),
              patch.object(live, "_load_prepare_receipt",
                           return_value=(prepare_receipt, prepare_receipt_bytes, {}))):
            result = live.restore_physical_session(
                inputs=SimpleNamespace(), ports_by_board=PORTS,
                prepared_dir="prepared-estop", transaction_dir="restore-estop",
                evidence_root=self.root, operator_confirmed_physical_restore=True,
                device_ops=ops,
            )

        self.assertEqual(result["result"], "RESTORED")
        self.assertEqual(ops.estop_calls, [("Board B", PORTS["Board B"])])
        terminal = json.loads(Path(result["terminal_receipt"]).read_text(encoding="utf-8"))
        bindings = self.contract.journal_bindings(
            preparation_journal_sha256=hashlib.sha256(prepare_journal_bytes).hexdigest(),
            preparation_receipt_sha256=hashlib.sha256(prepare_receipt_bytes).hexdigest(),
        )
        journal_replay = live.verify_journal(
            self.root, "restore-estop", expected_bindings=bindings,
            expected_event_count=terminal["journal_event_count"],
            expected_last_event_sha256=terminal["journal_last_event_sha256"],
        )
        events = physical_replay._event_records(journal_replay)
        estop_verified = next(
            event for event in events
            if event.get("phase") == "restore_classify"
            and event.get("event") == "estop_verified"
        )
        b_classification = next(
            event for event in events
            if event.get("phase") == "restore_classify"
            and event.get("event") == "verified"
            and event.get("board") == "Board B"
        )
        self.assertEqual(estop_verified["radio_state"], "off")
        self.assertEqual(b_classification["radio_state"], "off")
        self.assertIs(b_classification["radio_off_verified"], True)
        self.assertEqual(b_classification["tx_start_commands_sent"], 0)

        replay_plan = {
            "role_profiles": {
                alias: {
                    "original": {"app_image_sha256": board.original.sha256},
                    "session": {"app_image_sha256": board.session.sha256},
                }
                for alias, board in self.contract.boards.items()
            },
        }
        physical_replay._verify_restore_journal(
            events, replay_plan, PORTS, terminal,
            hashlib.sha256(prepare_receipt_bytes).hexdigest(),
            hashlib.sha256(prepare_journal_bytes).hexdigest(),
            prepare_receipt["journal_event_count"],
        )

    def test_failed_board_c_write_after_complete_image_rolls_back_c_then_b(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.fail_c_session_after_full_write = True

        result = live._prepare_state_machine(self.contract, ops, journal, PORTS, self.root)

        self.assertEqual(result["result"], "ROLLED_BACK")
        self.assertEqual([(alias, version) for alias, version, _ in ops.writes], [
            ("Board B", "0.1.16"),
            ("Board C", "0.1.10"),
            ("Board C", "0.1.5"),
            ("Board B", "0.1.18"),
        ])
        self.assertEqual(ops.current_images, {
            alias: board.original.image for alias, board in self.contract.boards.items()
        })
        self.assertEqual(result["tx_start_commands_sent"], 0)

    def test_partial_board_c_image_is_unknown_and_not_blindly_overwritten(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.fail_c_session_partial = True

        result = live._prepare_state_machine(self.contract, ops, journal, PORTS, self.root)

        self.assertEqual(result["result"], "RESTORE_REQUIRED")
        self.assertEqual([(alias, version) for alias, version, _ in ops.writes], [
            ("Board B", "0.1.16"),
            ("Board C", "0.1.10"),
            ("Board B", "0.1.18"),
        ])
        self.assertNotEqual(ops.current_images["Board C"], self.contract.boards["Board C"].original.image)
        self.assertTrue(any(event.get("phase") == "rollback" and event.get("board") == "Board C"
                            for event in journal.events))

    def test_unknown_profile_classification_fails_without_any_write(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.current_images["Board C"] = b"unknown-current-image".ljust(32, b"?")

        with self.assertRaises(live._StageFailure) as caught:
            live._classify_current_profile(
                self.contract, ops, journal, self.contract.boards["Board C"],
                phase="restore_classify", allow_tx_estop=False,
            )

        self.assertEqual(caught.exception.code, "unknown_or_ambiguous_application_image")
        self.assertEqual(ops.writes, [])
        self.assertEqual(ops.identities, [])

    def test_restore_writes_only_b_and_c_and_verifies_a_original(self) -> None:
        journal = self._journal("restore")
        ops = FakeOps(self.contract, journal)
        ops.current_images["Board B"] = self.contract.boards["Board B"].session.image
        ops.current_images["Board C"] = self.contract.boards["Board C"].session.image

        result = live._restore_state_machine(
            self.contract, ops, journal, PORTS,
            {"Board A": "original", "Board B": "session", "Board C": "session"},
            self.root,
        )

        self.assertEqual(result["result"], "RESTORED")
        self.assertEqual([(alias, version) for alias, version, _ in ops.writes], [
            ("Board B", "0.1.18"), ("Board C", "0.1.5"),
        ])
        self.assertEqual(ops.current_images, {
            alias: board.original.image for alias, board in self.contract.boards.items()
        })
        self.assertEqual(ops.current_images["Board A"], self.contract.boards["Board A"].original.image)

    def test_restore_rechecks_rearmed_board_b_and_estops_before_flash_write(self) -> None:
        journal = self._journal("restore-rearmed")
        ops = FakeOps(self.contract, journal)
        ops.current_images["Board B"] = self.contract.boards["Board B"].session.image
        ops.current_images["Board C"] = self.contract.boards["Board C"].session.image
        ops.rearm_board_b_on_board_c_identify = True

        result = live._restore_state_machine(
            self.contract, ops, journal, PORTS,
            {"Board A": "original", "Board B": "session", "Board C": "session"},
            self.root,
        )

        self.assertEqual(result["result"], "RESTORED")
        self.assertEqual(ops.estop_calls, [("Board B", PORTS["Board B"])])
        b_write = next(index for index, event in enumerate(journal.events)
                       if event.get("phase") == "restore" and event.get("event") == "write_attempt"
                       and event.get("board") == "Board B")
        self.assertEqual(journal.events[b_write - 1]["event"], "prewrite_off_verified")
        self.assertEqual(journal.events[b_write - 2]["event"], "estop_verified")
        self.assertEqual(journal.events[b_write - 3]["event"], "estop_attempt")
        self.assertFalse(ops.board_b_radio_on)

    def test_restore_does_not_write_board_b_when_rearmed_source_cannot_be_stopped(self) -> None:
        journal = self._journal("restore-estop-fail")
        ops = FakeOps(self.contract, journal)
        ops.current_images["Board B"] = self.contract.boards["Board B"].session.image
        ops.current_images["Board C"] = self.contract.boards["Board C"].session.image
        ops.rearm_board_b_on_board_c_identify = True
        ops.fail_estop = True

        result = live._restore_state_machine(
            self.contract, ops, journal, PORTS,
            {"Board A": "original", "Board B": "session", "Board C": "session"},
            self.root,
        )

        self.assertNotEqual(result["result"], "RESTORED")
        self.assertTrue(ops.board_b_radio_on)
        self.assertFalse(any(alias == "Board B" for alias, _version, _sha in ops.writes))
        self.assertTrue(any(event.get("phase") == "restore" and event.get("event") == "estop_attempt"
                            for event in journal.events))
        self.assertFalse(any(event.get("phase") == "restore" and event.get("event") == "prewrite_off_verified"
                             for event in journal.events))

    def test_restore_receipt_port_mismatch_fails_before_any_device_operation(self) -> None:
        prepared = self.root / "prepared"
        prepared.mkdir()
        wrong_ports = {**PORTS, "Board C": "COM25"}
        receipt = {
            "schema": live._TERMINAL_SCHEMA,
            "phase": "prepare",
            "result": "READY",
            "claim_class": "PHYSICAL_FLASH_PREPARE_RESTORE_RECEIPT",
            "physical_execution_permitted_by_plan": True,
            "plan_sha256": self.contract.plan_sha256,
            "schedule_sha256": self.contract.schedule_sha256,
            "seed_receipt_sha256": self.contract.seed_receipt_sha256,
            "accepted_seed": self.contract.accepted_seed,
            "ports_by_board": wrong_ports,
            "profiles_by_board": {},
            "board_results": {},
            "journal_relative_dir": "prepared",
            "journal_event_count": 1,
            "journal_last_event_sha256": "0" * 64,
            "tx_arm_commands_sent": 0,
            "tx_start_commands_sent": 0,
            "radio_measurement": "NOT_RUN",
            "rf_output_calibration": "NOT_RUN",
        }
        (prepared / "prepare-terminal.json").write_text(json.dumps(receipt), encoding="utf-8")

        with self.assertRaisesRegex(live.E4BoardCV2LiveError, "exact frozen plan and port map"):
            live._load_prepare_receipt(self.contract, "prepared", PORTS, self.root)

    def test_duplicate_port_map_fails_before_endpoint_access(self) -> None:
        duplicate_ports = {"Board A": "COM21", "Board B": "COM21", "Board C": "COM24"}

        with self.assertRaises(identity.E4BoardCV2IdentityError):
            live._build_live_plan(SimpleNamespace(), duplicate_ports)

    def test_adapter_exposes_no_tx_arm_or_start_method(self) -> None:
        ops = live.Esp8266LiveOps
        for method in ("arm_tx", "start_tx", "tx_start", "start"):
            self.assertFalse(hasattr(ops, method), method)
        self.assertTrue(hasattr(ops, "estop_tx"))

    def test_terminal_receipt_paths_are_relative_to_custom_evidence_root(self) -> None:
        journal = self._journal("nested/custom-run")
        journal.record({"phase": "prepare", "event": "started", "result": "IN_PROGRESS"})

        result = live._finish_transaction(
            self.contract,
            journal,
            result="READY",
            ports=PORTS,
            phase="prepare",
            board_results={alias: "PASS" for alias in transaction.BOARD_ORDER},
            evidence_root=self.root,
        )

        terminal = json.loads(Path(result["terminal_receipt"]).read_text(encoding="utf-8"))
        self.assertEqual(terminal["journal_relative_dir"], "nested/custom-run")
        self.assertTrue(Path(result["journal"]).is_relative_to(self.root))
        self.assertTrue(journal.closed)

    def test_unexpected_active_source_is_estopped_and_prepare_aborts_before_writes(self) -> None:
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.board_b_radio_on = True

        result = live._prepare_state_machine(self.contract, ops, journal, PORTS, self.root)

        self.assertEqual(result["result"], "FAILED_PRECHECK")
        self.assertEqual(ops.estop_calls, [("Board B", PORTS["Board B"])])
        self.assertEqual(ops.writes, [])
        self.assertEqual(journal.events[-1]["event"], "incomplete")

    def test_source_is_estopped_and_verified_before_flash_read_during_restore(self) -> None:
        board = self.contract.boards["Board B"]
        journal = self._journal()
        ops = FakeOps(self.contract, journal)
        ops.board_b_radio_on = True

        profile = live._ensure_board_b_source_off_before_flash_read(
            ops, board, journal, phase="restore_classify",
        )
        ops.flash_bytes("Board B", board.port)

        self.assertEqual(profile, "original")
        self.assertEqual(ops.estop_calls, [("Board B", board.port)])
        self.assertEqual([item["event"] for item in journal.events[-3:]], [
            "estop_attempt", "estop_verified", "preflash_off",
        ])
        self.assertEqual(journal.events[-1]["radio_state"], "off")

    def test_build_live_plan_reads_validated_frozen_input_field_layout(self) -> None:
        validated = _valid_plan_object()
        with tempfile.TemporaryDirectory(prefix="_e4-v2-live-test-", dir=ROOT) as scratch:
            image_paths = _synthetic_image_path_map(Path(scratch))
            contract = live._build_live_plan(validated, PORTS, image_paths=image_paths)

        self.assertEqual(contract.plan_sha256, validated.plan_sha256)
        self.assertEqual(contract.candidate_plan_sha256, validated.plan_sha256)
        self.assertEqual(contract.seed_receipt_sha256, validated.seed_receipt_sha256)
        self.assertEqual(contract.schedule_sha256, validated.schedule_sha256)
        self.assertEqual(contract.method_sha256, validated.plan["frozen_inputs"]["method_sha256"])
        self.assertEqual(contract.analysis_sha256,
                         validated.plan["frozen_inputs"]["analysis_source_manifest_sha256"])
        self.assertEqual(contract.generator_sha256, validated.plan["frozen_inputs"]["generator_sha256"])
        self.assertEqual(contract.template_sha256, validated.plan["frozen_inputs"]["template_sha256"])
        self.assertEqual(contract.accepted_seed, validated.seed)

    def test_test_fixture_only_frozen_plan_is_rejected_before_source_validation(self) -> None:
        validated = SimpleNamespace(test_fixture_only=True)
        with patch.object(freeze, "validate_frozen_plan_bundle", return_value=validated):
            with self.assertRaisesRegex(live.E4BoardCV2LiveError, "test-fixture"):
                live._validate_frozen_inputs(live.FrozenPlanInputs(
                    plan_bytes=b"{}",
                    seed_receipt_bytes=b"{}",
                    draft_bytes=b"draft",
                    method_bytes=b"method",
                    generator_bytes=b"generator",
                    template_bytes=b"template",
                    analysis_source_bytes={},
                ))

    def test_non_frozen_or_non_enforced_plan_is_rejected_before_image_access(self) -> None:
        for change in ("draft_status", "physical_enforcement"):
            with self.subTest(change=change):
                validated = _valid_plan_object()
                if change == "draft_status":
                    validated.plan["draft_status"] = "DRAFT_NOT_EXECUTABLE"
                else:
                    validated.plan["draft_enforcement"]["physical_execution_permitted_from_this_artifact"] = False
                with self.assertRaisesRegex(live.E4BoardCV2LiveError, "frozen executable"):
                    live._build_live_plan(validated, PORTS)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
