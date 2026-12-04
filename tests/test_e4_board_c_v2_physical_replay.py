"""Offline tests for hash-anchored Board C v2 prepare/restore replay."""

from __future__ import annotations

import hashlib
import json
import copy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_finalizer as finalizer
from sdr8266 import e4_board_c_v2_freeze as freezer
from sdr8266.e4_board_c_v2_journal import E4BoardCV2Journal
from sdr8266.e4_board_c_v2_physical_replay import (
    PREPARE_ADMISSION_SCHEMA,
    REPLAY_SCHEMA,
    admit_e4_board_c_v2_prepare_receipt,
    replay_e4_board_c_v2_physical_receipts,
)
from sdr8266.e4_board_c_v2_plan import DEFAULT_PLAN, _compact_json_sha256


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=False, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def _freeze_json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _fixture_plan() -> tuple[dict[str, Any], bytes, bytes, dict[str, str]]:
    plan = json.loads(Path(DEFAULT_PLAN).read_bytes().decode("utf-8"))
    plan["schema"] = finalizer.PLAN_SCHEMA
    plan["claim_class"] = "FROZEN_EXECUTABLE_PLAN"
    plan["draft_status"] = "FROZEN_EXECUTABLE"
    plan["draft_enforcement"]["physical_execution_permitted_from_this_artifact"] = True
    plan["draft_enforcement"]["state"] = "FROZEN_EXECUTABLE"
    schedule_hash = _compact_json_sha256(plan["schedule"])
    plan["schedule_sha256"] = schedule_hash
    required_source_map = freezer._current_required_source_identity_map()
    required_rows = [
        {"path": path, "sha256": required_source_map[path]}
        for path in freezer.REQUIRED_REVIEW_SOURCE_PATHS
    ]
    required_source_digest = freezer._compact_json_sha256(required_rows)
    analysis_rows = [
        {"path": path, "sha256": required_source_map[path]}
        for path in sorted(freezer.ANALYSIS_SOURCE_PATHS)
    ]
    analysis_digest = freezer._compact_json_sha256(analysis_rows)
    qualification = {
        "schema": freezer.TOOLCHAIN_REVIEW_SCHEMA,
        "status": "PASS", "toolchain_qualified": True, "session_ready": True,
        "review_id": "synthetic-structural-review", "reviewer": "offline fixture",
        "reviewed_at_utc": "2026-12-03T18:00:00Z",
        "required_source_identities": required_rows,
    }
    qualification_digest = _sha(freezer._stable_json_bytes(qualification))
    seed = plan["seed"]
    draws = [int(seed).to_bytes(4, "big").hex()]
    draw_context = {
        "draw_tool": "synthetic receipt fixture",
        "timestamp_utc": "2026-12-03T18:01:00Z",
        "host_runtime": {"os": "offline fixture", "python": "unittest"},
    }
    frozen_inputs = {
        "draft_sha256": required_source_map[freezer.DRAFT_PATH],
        "method_sha256": required_source_map[freezer.METHOD_PATH],
        "generator_sha256": required_source_map[freezer.GENERATOR_PATH],
        "template_sha256": required_source_map[freezer.TEMPLATE_PATH],
        "analysis_source_manifest_sha256": analysis_digest,
        "required_source_identities_sha256": required_source_digest,
        "qualification_receipt_sha256": qualification_digest,
        "schedule_sha256": schedule_hash,
    }
    provenance = {
        "status": "HOST_CSPRNG_SEED_RECORDED",
        "seed_encoding": freezer.SEED_ENCODING,
        "seed_domain": freezer.SEED_DOMAIN,
        "accepted_seed": seed,
        "raw_seed_draws_hex": draws,
        "rejected_zero_draw_indexes": [], "accepted_draw_index": 0,
        **draw_context, "draw_api": "os.urandom(4)", "test_fixture_only": False,
        "qualification_receipt_sha256": qualification_digest,
        "required_source_identities_sha256": required_source_digest,
        "analysis_source_manifest_sha256": analysis_digest,
        "schedule_sha256": schedule_hash,
    }
    plan["execution_seed_provenance"] = provenance
    plan["frozen_inputs"] = frozen_inputs
    plan_bytes = _freeze_json_bytes(plan)
    plan_hash = _sha(plan_bytes)
    seed_receipt = {
        "schema": freezer.SEED_RECEIPT_SCHEMA,
        "claim_class": "PRE_CAPTURE_BOARD_C_V2_SEED_DRAW",
        "status": "HOST_CSPRNG_SEED_RECORDED",
        "draw_origin": "HOST_OS_CSPRNG",
        "draw_api": "os.urandom(4)", "test_fixture_only": False,
        "physical_operations": "NOT_RUN",
        "hardware_accessed": False,
        "radio_emission": False,
        "toolchain_qualified": True,
        "session_ready": True,
        "seed_encoding": freezer.SEED_ENCODING, "seed_domain": freezer.SEED_DOMAIN,
        "raw_seed_draws_hex": draws, "raw_draw_count": 1,
        "rejected_zero_draw_indexes": [], "accepted_draw_index": 0,
        "accepted_seed": seed, "seed": seed, **draw_context,
        "qualification_receipt": qualification,
        "qualification_receipt_sha256": qualification_digest,
        "required_source_identities": required_rows,
        "required_source_identities_sha256": required_source_digest,
        "input_source_identities": [
            {"path": path, "sha256": required_source_map[path]}
            for path in freezer.BYTE_VALIDATED_SOURCE_PATHS
        ],
        "analysis_source_identities": analysis_rows,
        "analysis_source_manifest_sha256": analysis_digest,
        "frozen_inputs": frozen_inputs,
        "schedule": {"rows": plan["schedule"], "sha256": schedule_hash},
        "candidate_plan": {
            "path": freezer.DEFAULT_PLAN_OUTPUT_PATH,
            "schema": freezer.FROZEN_PLAN_SCHEMA,
            "sha256": plan_hash,
            "byte_length": len(plan_bytes),
        },
        "candidate_plan_sha256": plan_hash,
        "plan_relative_path": freezer.DEFAULT_PLAN_OUTPUT_PATH,
        "seed_receipt_relative_path": freezer.DEFAULT_SEED_RECEIPT_OUTPUT_PATH,
    }
    seed_bytes = _freeze_json_bytes(seed_receipt)
    frozen = plan["frozen_inputs"]
    bindings = {
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
        "method_sha256": frozen["method_sha256"],
        "candidate_plan_sha256": plan_hash,
        "seed_receipt_sha256": _sha(seed_bytes),
        "analysis_sha256": frozen["analysis_source_manifest_sha256"],
        "generator_sha256": frozen["generator_sha256"],
        "template_sha256": frozen["template_sha256"],
    }
    return plan, plan_bytes, seed_bytes, bindings


def _relink_candidate_plan(plan: dict[str, Any], seed_receipt: dict[str, Any]) -> tuple[bytes, bytes]:
    plan_bytes = _freeze_json_bytes(plan)
    plan_sha256 = _sha(plan_bytes)
    seed_receipt["candidate_plan"] = {
        "path": freezer.DEFAULT_PLAN_OUTPUT_PATH,
        "schema": freezer.FROZEN_PLAN_SCHEMA,
        "sha256": plan_sha256,
        "byte_length": len(plan_bytes),
    }
    seed_receipt["candidate_plan_sha256"] = plan_sha256
    return plan_bytes, _freeze_json_bytes(seed_receipt)


def _profiles(plan: dict[str, Any]) -> dict[str, dict[str, str]]:
    return {
        alias: {
            "role": plan["role_profiles"][alias]["role"],
            "original_sha256": plan["role_profiles"][alias]["original"]["app_image_sha256"],
            "session_sha256": plan["role_profiles"][alias]["session"]["app_image_sha256"],
        }
        for alias in ("Board A", "Board B", "Board C")
    }


def _record_board(journal: E4BoardCV2Journal, plan: dict[str, Any], alias: str,
                  profile: str, ports: dict[str, str], phase: str, event: str,
                  *, write: bool = False) -> None:
    data = {
        "phase": phase,
        "event": event,
        "board": alias,
        "profile": profile,
        "image_sha256": plan["role_profiles"][alias][profile]["app_image_sha256"],
        "port_locator": ports[alias],
        "tx_start_commands_sent": 0,
    }
    if write:
        data["flash_write_attempted"] = True
    else:
        data["radio_state"] = "off"
        data["radio_off_verified"] = True
    journal.record(data)


def _terminal(plan: dict[str, Any], bindings: dict[str, str], ports: dict[str, str],
              journal: E4BoardCV2Journal, phase: str, result: str,
              journal_dir: str) -> bytes:
    value = {
        "schema": "sdr8266-e4-board-c-v2-transaction-terminal-v1",
        "phase": phase,
        "result": result,
        "claim_class": "PHYSICAL_FLASH_PREPARE_RESTORE_RECEIPT",
        "physical_execution_permitted_by_plan": True,
        "plan_sha256": bindings["plan_sha256"],
        "schedule_sha256": bindings["schedule_sha256"],
        "seed_receipt_sha256": bindings["seed_receipt_sha256"],
        "accepted_seed": plan["seed"],
        "ports_by_board": ports,
        "profiles_by_board": _profiles(plan),
        "board_results": {alias: "PASS" for alias in PORTS},
        "journal_relative_dir": journal_dir,
        "journal_event_count": journal.sequence,
        "journal_last_event_sha256": journal.last_event_sha256,
        "tx_arm_commands_sent": 0,
        "tx_start_commands_sent": 0,
        "radio_measurement": "NOT_RUN",
        "rf_output_calibration": "NOT_RUN",
    }
    return _json_bytes(value)


class PhysicalReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "evidence"
        self.root.mkdir()
        self.plan, self.plan_bytes, self.seed_bytes, self.bindings = _fixture_plan()
        self.ports = dict(PORTS)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _build_bundle(self, *,
                      prepare_event_mutator: Callable[[list[dict[str, Any]]], None] | None = None,
                      restore_event_mutator: Callable[[list[dict[str, Any]]], None] | None = None,
                      prepare_terminal_mutator: Callable[[dict[str, Any]], None] | None = None,
                      restore_terminal_mutator: Callable[[dict[str, Any]], None] | None = None,
                      restore_bindings_mutator: Callable[[dict[str, str]], None] | None = None) -> tuple[str, str]:
        prep_dir = "prep"
        prep = E4BoardCV2Journal.create(self.root, prep_dir, bindings=self.bindings)
        prep_events: list[dict[str, Any]] = []
        prep_events.append({"phase": "prepare", "event": "started", "result": "IN_PROGRESS",
                            "tx_start_commands_sent": 0})
        for alias in PORTS:
            prep_events.append({
                "phase": "preflight", "event": "verified", "board": alias,
                "profile": "original",
                "image_sha256": self.plan["role_profiles"][alias]["original"]["app_image_sha256"],
                "port_locator": self.ports[alias], "radio_state": "off", "radio_off_verified": True,
            })
        prep_events.append({
            "phase": "prepare", "event": "prewrite_off_verified", "board": "Board B",
            "profile": "original",
            "image_sha256": self.plan["role_profiles"]["Board B"]["original"]["app_image_sha256"],
            "port_locator": self.ports["Board B"], "radio_state": "off",
            "radio_off_verified": True, "tx_start_commands_sent": 0,
        })
        for alias in ("Board B", "Board C"):
            prep_events.append({
                "phase": "prepare", "event": "write_attempt", "board": alias,
                "profile": "session",
                "image_sha256": self.plan["role_profiles"][alias]["session"]["app_image_sha256"],
                "port_locator": self.ports[alias], "flash_write_attempted": True,
                "tx_start_commands_sent": 0,
            })
            prep_events.append({
                "phase": "prepare", "event": "verified", "board": alias,
                "profile": "session",
                "image_sha256": self.plan["role_profiles"][alias]["session"]["app_image_sha256"],
                "port_locator": self.ports[alias], "radio_state": "off", "radio_off_verified": True,
                "tx_start_commands_sent": 0,
            })
        for alias in PORTS:
            profile = "original" if alias == "Board A" else "session"
            prep_events.append({
                "phase": "final_prepare", "event": "verified", "board": alias,
                "profile": profile,
                "image_sha256": self.plan["role_profiles"][alias][profile]["app_image_sha256"],
                "port_locator": self.ports[alias], "radio_state": "off", "radio_off_verified": True,
                "tx_start_commands_sent": 0,
            })
        if prepare_event_mutator:
            prepare_event_mutator(prep_events)
        for event in prep_events:
            prep.record(event)
        prep.record({"phase": "prepare", "event": "complete", "result": "READY",
                     "tx_start_commands_sent": 0,
                     "final_verification": {alias: "PASS" for alias in PORTS}})
        prep_receipt_bytes = _terminal(self.plan, self.bindings, self.ports, prep, "prepare", "READY", prep_dir)
        prep.close()
        prep_path = self.root / prep_dir / "prepare-terminal.json"
        prep_path.write_bytes(prep_receipt_bytes)
        prep_journal_hash = _sha((self.root / prep_dir / "events.jsonl").read_bytes())
        restore_bindings = {
            **self.bindings,
            "preparation_journal_sha256": prep_journal_hash,
            "preparation_receipt_sha256": _sha(prep_receipt_bytes),
        }
        if restore_bindings_mutator:
            restore_bindings_mutator(restore_bindings)

        restore_dir = "restore"
        restore = E4BoardCV2Journal.create(self.root, restore_dir, bindings=restore_bindings)
        restore_events: list[dict[str, Any]] = [
            {"phase": "restore", "event": "preparation_linked",
             "preparation_journal_sha256": prep_journal_hash,
             "preparation_receipt_sha256": _sha(prep_receipt_bytes),
             "preparation_event_count": json.loads(prep_receipt_bytes)["journal_event_count"],
             "tx_start_commands_sent": 0},
        ]
        for alias in PORTS:
            profile = "original" if alias == "Board A" else "session"
            if alias == "Board B":
                restore_events.append({
                    "phase": "restore_classify", "event": "preflash_off", "board": alias,
                    "profile": profile, "port_locator": self.ports[alias],
                    "radio_state": "off", "radio_off_verified": True,
                    "tx_start_commands_sent": 0,
                })
            restore_events.append({
                "phase": "restore_classify", "event": "verified", "board": alias,
                "profile": profile,
                "image_sha256": self.plan["role_profiles"][alias][profile]["app_image_sha256"],
                "port_locator": self.ports[alias], "radio_state": "off", "radio_off_verified": True,
                "tx_start_commands_sent": 0,
            })
        restore_events.append({"phase": "restore", "event": "started", "result": "IN_PROGRESS",
                               "tx_start_commands_sent": 0})
        for alias in PORTS:
            profile = "original" if alias == "Board A" else "session"
            restore_events.append({
                "phase": "restore_preflight", "event": "verified", "board": alias,
                "profile": profile,
                "image_sha256": self.plan["role_profiles"][alias][profile]["app_image_sha256"],
                "port_locator": self.ports[alias], "radio_state": "off", "radio_off_verified": True,
                "tx_start_commands_sent": 0,
            })
        for alias in ("Board B", "Board C"):
            if alias == "Board B":
                restore_events.append({
                    "phase": "restore", "event": "prewrite_off_verified", "board": "Board B",
                    "profile": "session",
                    "image_sha256": self.plan["role_profiles"]["Board B"]["session"]["app_image_sha256"],
                    "port_locator": self.ports["Board B"], "radio_state": "off",
                    "radio_off_verified": True, "tx_start_commands_sent": 0,
                })
            restore_events.append({
                "phase": "restore", "event": "write_attempt", "board": alias,
                "profile": "original",
                "image_sha256": self.plan["role_profiles"][alias]["original"]["app_image_sha256"],
                "port_locator": self.ports[alias], "flash_write_attempted": True,
                "tx_start_commands_sent": 0,
            })
            restore_events.append({
                "phase": "restore", "event": "verified", "board": alias,
                "profile": "original",
                "image_sha256": self.plan["role_profiles"][alias]["original"]["app_image_sha256"],
                "port_locator": self.ports[alias], "radio_state": "off", "radio_off_verified": True,
                "tx_start_commands_sent": 0,
            })
        for alias in PORTS:
            restore_events.append({
                "phase": "final_restore", "event": "verified", "board": alias,
                "profile": "original",
                "image_sha256": self.plan["role_profiles"][alias]["original"]["app_image_sha256"],
                "port_locator": self.ports[alias], "radio_state": "off", "radio_off_verified": True,
                "tx_start_commands_sent": 0,
            })
        if restore_event_mutator:
            restore_event_mutator(restore_events)
        for event in restore_events:
            restore.record(event)
        restore.record({"phase": "restore", "event": "complete", "result": "RESTORED",
                        "tx_start_commands_sent": 0,
                        "final_verification": {alias: "PASS" for alias in PORTS}})
        restore_receipt_bytes = _terminal(self.plan, self.bindings, self.ports, restore,
                                          "restore", "RESTORED", restore_dir)
        restore.close()
        if prepare_terminal_mutator:
            value = json.loads(prep_receipt_bytes)
            prepare_terminal_mutator(value)
            prep_receipt_bytes = _json_bytes(value)
            prep_path.write_bytes(prep_receipt_bytes)
        restore_path = self.root / restore_dir / "restore-terminal.json"
        if restore_terminal_mutator:
            value = json.loads(restore_receipt_bytes)
            restore_terminal_mutator(value)
            restore_receipt_bytes = _json_bytes(value)
        restore_path.write_bytes(restore_receipt_bytes)
        return "prep/prepare-terminal.json", "restore/restore-terminal.json"

    def _replay(self, *, ports: dict[str, str] | None = None) -> dict[str, Any]:
        prepare_path, restore_path = self._build_bundle()
        return replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes,
            seed_receipt_bytes=self.seed_bytes,
            ports_by_board=ports or self.ports,
            evidence_root=self.root,
            prepare_terminal_path=prepare_path,
            restore_terminal_path=restore_path,
        )

    def _admit_prepare(self, prepare_path: str, *,
                       seed_receipt_bytes: bytes | None = None,
                       plan_bytes: bytes | None = None,
                       ports: dict[str, str] | None = None) -> dict[str, Any]:
        return admit_e4_board_c_v2_prepare_receipt(
            plan_bytes=self.plan_bytes if plan_bytes is None else plan_bytes,
            seed_receipt_bytes=seed_receipt_bytes or self.seed_bytes,
            ports_by_board=ports or self.ports,
            evidence_root=self.root,
            prepare_terminal_path=prepare_path,
        )

    def test_prepare_only_admission_passes_without_restore_artifacts(self) -> None:
        prepare_path, _restore_path = self._build_bundle()
        shutil.rmtree(self.root / "restore")
        report = self._admit_prepare(prepare_path)
        self.assertEqual(report["schema"], PREPARE_ADMISSION_SCHEMA)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["board_results"], {alias: "PASS" for alias in PORTS})
        self.assertFalse(report["hardware_accessed"])
        self.assertFalse(report["radio_emission"])
        self.assertIs(report["seed_origin_proof_available"], False)
        self.assertIn("cannot prove OS CSPRNG origin", report["interpretation_limit"])

    def test_prepare_only_admission_requires_complete_production_freeze_receipt(self) -> None:
        paths = self._build_bundle()
        valid = json.loads(self.seed_bytes)

        def mutate(mutator: Callable[[dict[str, Any]], None]) -> bytes:
            value = copy.deepcopy(valid)
            mutator(value)
            return _freeze_json_bytes(value)

        bad_receipts = {
            "minimal": _freeze_json_bytes({"schema": freezer.SEED_RECEIPT_SCHEMA}),
            "test_fixture": mutate(lambda value: value.update(test_fixture_only=True)),
            "qualification_missing": mutate(lambda value: value.pop("qualification_receipt")),
            "qualification_not_pass": mutate(
                lambda value: value["qualification_receipt"].update(status="FAIL")
            ),
            "qualification_hash": mutate(
                lambda value: value.update(qualification_receipt_sha256="0" * 64)
            ),
            "wrong_draw_api": mutate(lambda value: value.update(draw_api="python.random")),
            "wrong_encoding": mutate(lambda value: value.update(seed_encoding="little-endian")),
            "non_utc_context": mutate(lambda value: value.update(timestamp_utc="2026-12-03T18:01:00+00:00")),
            "runtime_missing": mutate(lambda value: value.update(host_runtime={})),
            "source_inventory": mutate(lambda value: value["required_source_identities"].pop()),
            "source_inventory_digest": mutate(
                lambda value: value.update(required_source_identities_sha256="f" * 64)
            ),
            "input_source_digest": mutate(
                lambda value: value["input_source_identities"][0].update(sha256="e" * 64)
            ),
            "analysis_manifest": mutate(
                lambda value: value["analysis_source_identities"].pop()
            ),
            "raw_draw_chain": mutate(
                lambda value: value.update(
                    raw_seed_draws_hex=["00000000", "01020304"],
                    raw_draw_count=2, rejected_zero_draw_indexes=[False],
                    accepted_draw_index=1,
                )
            ),
            "schedule": mutate(lambda value: value["schedule"]["rows"].pop()),
            "candidate_plan_length": mutate(
                lambda value: value["candidate_plan"].update(byte_length=value["candidate_plan"]["byte_length"] + 1)
            ),
            "frozen_input_provenance": mutate(
                lambda value: value["frozen_inputs"].update(method_sha256="d" * 64)
            ),
        }
        for label, receipt_bytes in bad_receipts.items():
            with self.subTest(receipt=label):
                report = self._admit_prepare(paths[0], seed_receipt_bytes=receipt_bytes)
                self.assertEqual(report["result"], "FAIL")
                self.assertEqual(report["failure"]["code"], "seed_receipt_mismatch")
                self.assertIs(report["seed_origin_proof_available"], False)

    def test_frozen_source_hashes_must_link_to_required_source_inventory(self) -> None:
        paths = self._build_bundle()
        source_fields = {
            "draft_sha256": freezer.DRAFT_PATH,
            "method_sha256": freezer.METHOD_PATH,
            "generator_sha256": freezer.GENERATOR_PATH,
            "template_sha256": freezer.TEMPLATE_PATH,
        }
        for field, source_path in source_fields.items():
            with self.subTest(field=field):
                plan = copy.deepcopy(self.plan)
                receipt = json.loads(self.seed_bytes)
                plan["frozen_inputs"][field] = "0" * 64
                receipt["frozen_inputs"][field] = "0" * 64
                plan_bytes, receipt_bytes = _relink_candidate_plan(plan, receipt)
                report = self._admit_prepare(
                    paths[0], plan_bytes=plan_bytes, seed_receipt_bytes=receipt_bytes,
                )
                self.assertEqual(report["failure"]["code"], "seed_receipt_mismatch")
                self.assertIn(
                    f"frozen_inputs.{field} does not match required source identity {source_path}",
                    report["failure"]["message"],
                )

    def test_each_analysis_source_identity_must_link_to_required_inventory(self) -> None:
        paths = self._build_bundle()
        for index, row in enumerate(json.loads(self.seed_bytes)["analysis_source_identities"]):
            with self.subTest(path=row["path"]):
                plan = copy.deepcopy(self.plan)
                receipt = json.loads(self.seed_bytes)
                receipt["analysis_source_identities"][index]["sha256"] = "0" * 64
                analysis_rows = sorted(receipt["analysis_source_identities"], key=lambda item: item["path"])
                digest = freezer._compact_json_sha256(analysis_rows)
                receipt["analysis_source_manifest_sha256"] = digest
                receipt["frozen_inputs"]["analysis_source_manifest_sha256"] = digest
                plan["frozen_inputs"]["analysis_source_manifest_sha256"] = digest
                plan["execution_seed_provenance"]["analysis_source_manifest_sha256"] = digest
                plan_bytes, receipt_bytes = _relink_candidate_plan(plan, receipt)
                report = self._admit_prepare(
                    paths[0], plan_bytes=plan_bytes, seed_receipt_bytes=receipt_bytes,
                )
                self.assertEqual(report["failure"]["code"], "seed_receipt_mismatch")
                self.assertIn(
                    "analysis source identities differ from the registered required source inventory",
                    report["failure"]["message"],
                )

    def test_prepare_only_admission_rejects_non_ready_terminal_with_stable_code(self) -> None:
        paths = self._build_bundle(prepare_terminal_mutator=lambda value: value.update(result="ROLLED_BACK"))
        report = self._admit_prepare(paths[0])
        self.assertEqual(report["result"], "FAIL")
        self.assertEqual(report["failure"]["code"], "prepare_rolled_back")
        self.assertFalse(report["hardware_accessed"])

    def test_prepare_only_admission_checks_journal_terminal_anchor(self) -> None:
        paths = self._build_bundle()
        events_path = self.root / "prep" / "events.jsonl"
        events_path.write_bytes(b"\n".join(events_path.read_bytes().splitlines()[:-1]) + b"\n")
        report = self._admit_prepare(paths[0])
        self.assertEqual(report["result"], "FAIL")
        self.assertEqual(report["failure"]["code"], "journal_anchor_mismatch")

    def test_prepare_only_admission_rejects_fake_seed_and_port_mismatch(self) -> None:
        paths = self._build_bundle()
        seed_receipt = json.loads(self.seed_bytes)
        seed_receipt["test_fixture_only"] = True
        bad_seed = _json_bytes(seed_receipt)
        seed_report = self._admit_prepare(paths[0], seed_receipt_bytes=bad_seed)
        self.assertEqual(seed_report["failure"]["code"], "seed_receipt_mismatch")
        port_report = self._admit_prepare(paths[0], ports={**self.ports, "Board A": "COM99"})
        self.assertEqual(port_report["failure"]["code"], "port_binding_mismatch")

    def test_prepare_only_admission_recomputes_schedule_from_the_accepted_seed(self) -> None:
        paths = self._build_bundle()
        plan = copy.deepcopy(self.plan)
        other_schedule, other_order = freezer.schedule_generator._make_schedule(plan["seed"] + 1, plan)
        other_schedule_hash = _compact_json_sha256(other_schedule)
        plan["schedule"] = other_schedule
        plan["schedule_sha256"] = other_schedule_hash
        plan["design"]["profile_order_by_block"] = other_order
        plan["frozen_inputs"]["schedule_sha256"] = other_schedule_hash
        plan["execution_seed_provenance"]["schedule_sha256"] = other_schedule_hash
        plan_bytes = _freeze_json_bytes(plan)
        plan_hash = _sha(plan_bytes)
        receipt = json.loads(self.seed_bytes)
        receipt["schedule"] = {"rows": other_schedule, "sha256": other_schedule_hash}
        receipt["frozen_inputs"]["schedule_sha256"] = other_schedule_hash
        receipt["candidate_plan"] = {
            "path": freezer.DEFAULT_PLAN_OUTPUT_PATH,
            "schema": freezer.FROZEN_PLAN_SCHEMA,
            "sha256": plan_hash,
            "byte_length": len(plan_bytes),
        }
        receipt["candidate_plan_sha256"] = plan_hash
        report = admit_e4_board_c_v2_prepare_receipt(
            plan_bytes=plan_bytes,
            seed_receipt_bytes=_freeze_json_bytes(receipt),
            ports_by_board=self.ports,
            evidence_root=self.root,
            prepare_terminal_path=paths[0],
        )
        self.assertEqual(report["result"], "FAIL")
        self.assertEqual(report["failure"]["code"], "seed_receipt_mismatch")

    def test_complete_ready_and_restored_receipts_replay_pass(self) -> None:
        report = self._replay()
        self.assertEqual(report["schema"], REPLAY_SCHEMA)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["final_board_results"], {alias: "PASS" for alias in PORTS})
        self.assertFalse(report["hardware_accessed"])
        self.assertFalse(report["radio_emission"])
        self.assertIs(report["seed_origin_proof_available"], False)

    def test_replay_is_inert_and_rejects_malformed_port_maps(self) -> None:
        report = self._replay(ports={**self.ports, "Board C": "COM12"})
        self.assertEqual(report["result"], "FAIL")
        self.assertEqual(report["failure"]["code"], "duplicate_port")
        self.assertFalse(report["hardware_accessed"])

    def test_prepare_rejects_board_a_flash_write(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            events.insert(4, {
                "phase": "prepare", "event": "write_attempt", "board": "Board A",
                "profile": "session", "image_sha256": self.plan["role_profiles"]["Board A"]["session"]["app_image_sha256"],
                "port_locator": self.ports["Board A"], "flash_write_attempted": True,
                "tx_start_commands_sent": 0,
            })
        paths = self._build_bundle(prepare_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "board_a_write_prohibited")

    def test_prepare_rejects_write_intent_before_original_preflight_finishes(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            index = next(i for i, event in enumerate(events)
                         if event.get("event") == "write_attempt"
                         and event.get("board") == "Board B")
            write = events.pop(index)
            events.insert(2, write)
        paths = self._build_bundle(prepare_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "prepare_write_intent_order_invalid")

    def test_prepare_requires_fresh_board_b_prewrite_off_event(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            events[:] = [event for event in events if event.get("event") != "prewrite_off_verified"]
        paths = self._build_bundle(prepare_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["result"], "FAIL")

    def test_prepare_requires_paired_estop_before_prewrite_off_proof(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            index = next(i for i, event in enumerate(events)
                         if event.get("event") == "prewrite_off_verified")
            recovery = [
                {"phase": "prepare", "event": "estop_attempt", "board": "Board B",
                 "profile": "original", "port_locator": self.ports["Board B"],
                 "radio_state": "on", "tx_start_commands_sent": 0},
                {"phase": "prepare", "event": "estop_verified", "board": "Board B",
                 "profile": "original", "port_locator": self.ports["Board B"],
                 "radio_state": "off", "radio_off_verified": True, "tx_start_commands_sent": 0},
            ]
            events[index:index] = recovery
        paths = self._build_bundle(prepare_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["result"], "PASS")

    def test_prepare_rejects_estop_between_prewrite_proof_and_write_intent(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            index = next(i for i, event in enumerate(events)
                         if event.get("event") == "write_attempt"
                         and event.get("board") == "Board B")
            events[index:index] = [
                {"phase": "prepare", "event": "estop_attempt", "board": "Board B",
                 "profile": "original", "port_locator": self.ports["Board B"],
                 "radio_state": "on", "tx_start_commands_sent": 0},
                {"phase": "prepare", "event": "estop_verified", "board": "Board B",
                 "profile": "original", "port_locator": self.ports["Board B"],
                 "radio_state": "off", "radio_off_verified": True, "tx_start_commands_sent": 0},
            ]
        paths = self._build_bundle(prepare_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "prepare_prewrite_off_not_adjacent")

    def test_prepare_rollback_is_never_misreported_as_ready(self) -> None:
        paths = self._build_bundle(prepare_terminal_mutator=lambda value: value.update(result="ROLLED_BACK"))
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "prepare_rolled_back")

    def test_restore_rejects_partial_profile_classification(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            # The journal's event schema only admits `original`/`session`; an
            # unknown flash image is represented by a failed/missing class.
            events.pop(1)
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "restore_classification_incomplete")

    def test_restore_requires_board_b_off_receipt_before_flash_classification(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            events[:] = [event for event in events if event.get("event") != "preflash_off"]
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["result"], "FAIL")
        self.assertEqual(report["failure"]["code"], "restore_source_off_missing")

    def test_restore_requires_fresh_board_b_prewrite_off_event(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            events[:] = [event for event in events if not (
                event.get("phase") == "restore" and event.get("event") == "prewrite_off_verified"
            )]
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["result"], "FAIL")

    def test_restore_requires_paired_estop_before_prewrite_off_proof(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            index = next(i for i, event in enumerate(events)
                         if event.get("phase") == "restore"
                         and event.get("event") == "prewrite_off_verified")
            recovery = [
                {"phase": "restore", "event": "estop_attempt", "board": "Board B",
                 "profile": "session", "port_locator": self.ports["Board B"],
                 "radio_state": "on", "tx_start_commands_sent": 0},
                {"phase": "restore", "event": "estop_verified", "board": "Board B",
                 "profile": "session", "port_locator": self.ports["Board B"],
                 "radio_state": "off", "radio_off_verified": True, "tx_start_commands_sent": 0},
            ]
            events[index:index] = recovery
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["result"], "PASS")

    def test_restore_rejects_event_between_prewrite_proof_and_write_intent(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            index = next(i for i, event in enumerate(events)
                         if event.get("phase") == "restore"
                         and event.get("event") == "write_attempt"
                         and event.get("board") == "Board B")
            events[index:index] = [
                {"phase": "restore", "event": "estop_attempt", "board": "Board B",
                 "profile": "session", "port_locator": self.ports["Board B"],
                 "radio_state": "on", "tx_start_commands_sent": 0},
                {"phase": "restore", "event": "estop_verified", "board": "Board B",
                 "profile": "session", "port_locator": self.ports["Board B"],
                 "radio_state": "off", "radio_off_verified": True, "tx_start_commands_sent": 0},
            ]
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "restore_prewrite_off_not_adjacent")

    def test_restore_accepts_only_verified_board_b_estop_before_classification(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            index = next(i for i, event in enumerate(events)
                         if event.get("board") == "Board B" and event.get("event") == "preflash_off")
            profile = events[index]["profile"]
            recovery = [
                {"phase": "restore_classify", "event": "estop_attempt", "board": "Board B",
                 "profile": profile, "port_locator": self.ports["Board B"],
                 "radio_state": "on", "tx_start_commands_sent": 0},
                {"phase": "restore_classify", "event": "estop_verified", "board": "Board B",
                 "profile": profile, "port_locator": self.ports["Board B"],
                 "radio_state": "off", "radio_off_verified": True, "tx_start_commands_sent": 0},
            ]
            events[index:index] = recovery
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["result"], "PASS")

    def test_restore_accepts_paired_board_b_estop_during_final_off_verification(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            index = next(i for i, event in enumerate(events)
                         if event.get("phase") == "final_restore"
                         and event.get("board") == "Board B")
            recovery = [
                {"phase": "final_restore", "event": "estop_attempt", "board": "Board B",
                 "profile": "original", "port_locator": self.ports["Board B"],
                 "radio_state": "on", "tx_start_commands_sent": 0},
                {"phase": "final_restore", "event": "estop_verified", "board": "Board B",
                 "profile": "original", "port_locator": self.ports["Board B"],
                 "radio_state": "off", "radio_off_verified": True, "tx_start_commands_sent": 0},
            ]
            events[index:index] = recovery
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["result"], "PASS")

    def test_restore_rejects_board_a_session_classification(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            events[1]["profile"] = "session"
            events[1]["image_sha256"] = self.plan["role_profiles"]["Board A"]["session"]["app_image_sha256"]
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "board_a_profile_mismatch")

    def test_restore_rejects_wrong_restoration_image_intent(self) -> None:
        def mutate(events: list[dict[str, Any]]) -> None:
            write = next(event for event in events if event.get("event") == "write_attempt")
            write["profile"] = "session"
            write["image_sha256"] = self.plan["role_profiles"]["Board B"]["session"]["app_image_sha256"]
        paths = self._build_bundle(restore_event_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "journal_profile_mismatch")

    def test_restore_requires_terminal_prep_hash_links(self) -> None:
        def mutate(bindings: dict[str, str]) -> None:
            bindings["preparation_receipt_sha256"] = "f" * 64
        paths = self._build_bundle(restore_bindings_mutator=mutate)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "journal_anchor_mismatch")

    def test_journal_truncation_is_detected_by_terminal_anchor(self) -> None:
        paths = self._build_bundle()
        events_path = self.root / "prep" / "events.jsonl"
        events_path.write_bytes(b"\n".join(events_path.read_bytes().splitlines()[:-1]) + b"\n")
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "journal_anchor_mismatch")

    def test_terminal_port_binding_must_match_external_selected_locators(self) -> None:
        paths = self._build_bundle()
        wrong = {**self.ports, "Board A": "COM99"}
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=self.seed_bytes,
            ports_by_board=wrong, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "port_binding_mismatch")

    def test_seed_receipt_fixture_or_plan_mismatch_is_rejected(self) -> None:
        paths = self._build_bundle()
        seed_receipt = json.loads(self.seed_bytes)
        seed_receipt["test_fixture_only"] = True
        bad_seed = _json_bytes(seed_receipt)
        report = replay_e4_board_c_v2_physical_receipts(
            plan_bytes=self.plan_bytes, seed_receipt_bytes=bad_seed,
            ports_by_board=self.ports, evidence_root=self.root,
            prepare_terminal_path=paths[0], restore_terminal_path=paths[1],
        )
        self.assertEqual(report["failure"]["code"], "seed_receipt_mismatch")


if __name__ == "__main__":
    unittest.main()
