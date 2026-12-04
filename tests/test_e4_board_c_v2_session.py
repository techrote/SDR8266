"""Focused failure-injection tests for the Board C v2 session builder."""

from __future__ import annotations

import copy
import contextlib
import hashlib
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_session as session_builder
from sdr8266 import e4_board_c_v2_physical_replay as physical_replay
from sdr8266.e4_board_c_v2_plan import DEFAULT_PLAN

try:
    _finalizer_tests = importlib.import_module("test_e4_board_c_v2_finalizer")
except ModuleNotFoundError:
    _finalizer_tests = importlib.import_module("tests.test_e4_board_c_v2_finalizer")


class BoardCV2SessionBuilderTests(unittest.TestCase):
    def _inputs(self):
        return _finalizer_tests._make_inputs()

    def _source_map(self, data):
        seed_receipt = json.loads(data["physical_evidence_bundle"]["seed_receipt_bytes"])
        return {
            row["path"]: row["sha256"]
            for row in seed_receipt["required_source_identities"]
        }

    def _build(self, data, current_source_map=None):
        templates = (ROOT / "research/receiver-inference-002/e4-prospective-templates.json").read_bytes()
        source_map = self._source_map(data) if current_source_map is None else current_source_map
        with patch.object(session_builder.freeze, "_current_required_source_identity_map", return_value=source_map):
            return session_builder.build_e4_board_c_v2_session(
                plan_bytes=data["plan_bytes"],
                capture_manifest_bytes=data["capture_manifest_bytes"],
                evidence_files=data["evidence_files"],
                templates_bytes=templates,
                physical_evidence_bundle=data["physical_evidence_bundle"],
            )

    def _write_cli_fixture(self, root, data, templates):
        physical = data["physical_evidence_bundle"]
        file_bytes = {
            "plan.json": data["plan_bytes"],
            "capture.json": data["capture_manifest_bytes"],
            "templates.json": templates,
            "seed.json": physical["seed_receipt_bytes"],
            physical["prepare_terminal_path"]: physical["transaction_evidence_files"][physical["prepare_terminal_path"]],
            physical["restore_terminal_path"]: physical["transaction_evidence_files"][physical["restore_terminal_path"]],
            "preflight.json": physical["preflight_receipt_bytes"],
            "runtime-preflight.json": physical["runtime_preflight_receipt_bytes"],
            "postrun.json": physical["postrun_receipt_bytes"],
            **physical["transaction_evidence_files"],
            **data["evidence_files"],
        }
        for relative, payload in file_bytes.items():
            target = root / Path(relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        descriptor = {
            "schema": session_builder.INPUT_DESCRIPTOR_SCHEMA,
            "plan": "plan.json",
            "capture_manifest": "capture.json",
            "templates": "templates.json",
            "seed_receipt": "seed.json",
            "prepare_terminal": physical["prepare_terminal_path"],
            "restore_terminal": physical["restore_terminal_path"],
            "preflight": "preflight.json",
            "runtime_preflight": "runtime-preflight.json",
            "postrun": "postrun.json",
            "ports_by_board": physical["ports_by_board"],
        }
        descriptor_path = root / "session-input.json"
        descriptor_bytes = _finalizer_tests._json_bytes(descriptor)
        descriptor_path.write_bytes(descriptor_bytes)
        return descriptor_path, descriptor_bytes, file_bytes

    def test_complete_synthetic_session_passes_both_offline_validators(self) -> None:
        data = self._inputs()
        result = self._build(data)
        self.assertEqual(result.build_receipt["result"], "PASS")
        self.assertEqual(result.finalizer_report["result"], "PASS")
        self.assertTrue(result.finalizer_report["replay_ready"])
        self.assertEqual(result.replay_report["result"], "PASS")
        self.assertEqual(result.replay_report["shape_gate"]["status"], "BLOCKED")
        self.assertFalse(result.build_receipt["hardware_accessed"])
        self.assertFalse(result.build_receipt["radio_emission"])
        self.assertEqual(result.build_receipt["physical_operations"], "NONE")
        self.assertFalse(result.build_receipt["production_seed_drawn"])
        session = json.loads(result.session_bytes)
        self.assertEqual(session["receiver_board"], "Board C")
        self.assertEqual(session["source_board"], "Board B")
        self.assertEqual(session["idle_board"], "Board A")
        self.assertEqual(
            json.loads(data["capture_manifest_bytes"])["result"],
            "CAPTURE_COMPLETE_RESTORATION_PENDING",
        )

    def test_checked_in_draft_is_rejected_for_lacking_frozen_bindings(self) -> None:
        data = self._inputs()
        with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                          return_value=self._source_map(data)):
            with self.assertRaisesRegex(
                session_builder.E4BoardCV2SessionBuildError,
                "plan and seed receipt do not bind the same frozen source inventory",
            ):
                session_builder.build_e4_board_c_v2_session(
                    plan_bytes=Path(DEFAULT_PLAN).read_bytes(),
                    capture_manifest_bytes=data["capture_manifest_bytes"],
                    evidence_files=data["evidence_files"],
                    templates_bytes=(ROOT / "research/receiver-inference-002/e4-prospective-templates.json").read_bytes(),
                    physical_evidence_bundle=data["physical_evidence_bundle"],
                )

    def test_current_source_or_toolchain_drift_from_frozen_inventory_fails_closed(self) -> None:
        data = self._inputs()
        changed = self._source_map(data)
        changed[session_builder.freeze.FINALIZER_PATH] = "0" * 64
        with self.assertRaisesRegex(
            session_builder.E4BoardCV2SessionBuildError,
            "current validation source/toolchain bytes differ",
        ):
            self._build(data, current_source_map=changed)

    def test_frozen_and_analysis_source_links_are_checked_before_finalization(self) -> None:
        data = self._inputs()
        source_map = self._source_map(data)
        seed_receipt = json.loads(data["physical_evidence_bundle"]["seed_receipt_bytes"])
        frozen_paths = {
            "draft_sha256": session_builder.freeze.DRAFT_PATH,
            "method_sha256": session_builder.freeze.METHOD_PATH,
            "generator_sha256": session_builder.freeze.GENERATOR_PATH,
            "template_sha256": session_builder.freeze.TEMPLATE_PATH,
        }
        for field, path in frozen_paths.items():
            with self.subTest(field=field), patch.object(
                session_builder.freeze, "_current_required_source_identity_map", return_value=source_map,
            ):
                plan = json.loads(data["plan_bytes"])
                plan["frozen_inputs"][field] = "0" * 64
                seed = copy.deepcopy(seed_receipt)
                seed["frozen_inputs"][field] = "0" * 64
                with self.assertRaisesRegex(
                    session_builder.E4BoardCV2SessionBuildError,
                    f"frozen_inputs.{field} does not match required source identity {path}",
                ):
                    session_builder._verify_source_inventory(plan, _finalizer_tests._json_bytes(seed))

        with patch.object(
            session_builder.freeze, "_current_required_source_identity_map", return_value=source_map,
        ):
            plan = json.loads(data["plan_bytes"])
            seed = copy.deepcopy(seed_receipt)
            seed["analysis_source_identities"][1] = copy.deepcopy(seed["analysis_source_identities"][0])
            with self.assertRaisesRegex(
                session_builder.E4BoardCV2SessionBuildError,
                "analysis source identity inventory is malformed",
            ):
                session_builder._verify_source_inventory(plan, _finalizer_tests._json_bytes(seed))

        for index, row in enumerate(seed_receipt["analysis_source_identities"]):
            with self.subTest(analysis_path=row["path"]), patch.object(
                session_builder.freeze, "_current_required_source_identity_map", return_value=source_map,
            ):
                plan = json.loads(data["plan_bytes"])
                seed = copy.deepcopy(seed_receipt)
                seed["analysis_source_identities"][index]["sha256"] = "0" * 64
                analysis_rows = sorted(seed["analysis_source_identities"], key=lambda item: item["path"])
                analysis_digest = session_builder.freeze._compact_json_sha256(analysis_rows)
                seed["analysis_source_manifest_sha256"] = analysis_digest
                seed["frozen_inputs"]["analysis_source_manifest_sha256"] = analysis_digest
                plan["frozen_inputs"]["analysis_source_manifest_sha256"] = analysis_digest
                plan["execution_seed_provenance"]["analysis_source_manifest_sha256"] = analysis_digest
                with self.assertRaisesRegex(
                    session_builder.E4BoardCV2SessionBuildError,
                    "analysis source identities differ from the registered required source inventory",
                ):
                    session_builder._verify_source_inventory(plan, _finalizer_tests._json_bytes(seed))

    def test_source_inventory_is_rechecked_after_both_validators(self) -> None:
        data = self._inputs()
        initial = self._source_map(data)
        changed = dict(initial)
        changed[session_builder.freeze.CAPTURE_REPLAY_ORACLE_PATH] = "0" * 64
        with patch.object(
            session_builder.freeze, "_current_required_source_identity_map",
            side_effect=[initial, changed],
        ) as source_check:
            with self.assertRaisesRegex(
                session_builder.E4BoardCV2SessionBuildError,
                "current validation source/toolchain bytes differ",
            ):
                session_builder.build_e4_board_c_v2_session(
                    plan_bytes=data["plan_bytes"],
                    capture_manifest_bytes=data["capture_manifest_bytes"],
                    evidence_files=data["evidence_files"],
                    templates_bytes=(ROOT / "research/receiver-inference-002/e4-prospective-templates.json").read_bytes(),
                    physical_evidence_bundle=data["physical_evidence_bundle"],
                )
        self.assertEqual(source_check.call_count, 2)

    def test_archive_publication_rechecks_source_identity(self) -> None:
        data = self._inputs()
        result = self._build(data)
        changed = self._source_map(data)
        changed[session_builder.freeze.FINALIZER_PATH] = "0" * 64
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "must-not-publish.zip"
            with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                              return_value=changed):
                with self.assertRaisesRegex(
                    session_builder.E4BoardCV2SessionBuildError,
                    "current validation source/toolchain bytes differ",
                ):
                    session_builder.write_session_bundle_archive(target, result)
            self.assertFalse(target.exists())

    def test_archive_publication_rejects_mutated_or_forged_built_values(self) -> None:
        data = self._inputs()
        result = self._build(data)
        source_map = self._source_map(data)
        forged_receipt = copy.deepcopy(result.build_receipt)
        forged_receipt["input_sha256"]["plan_sha256"] = "0" * 64
        forged = replace(result, build_receipt=forged_receipt)
        forged_output_receipt = copy.deepcopy(result.build_receipt)
        forged_output_receipt["output_sha256"]["session.json"] = "0" * 64
        forged_output = replace(result, build_receipt=forged_output_receipt)
        changed_inputs = list(result.input_files)
        path, raw = changed_inputs[0]
        changed_inputs[0] = (path, raw + b"tampered")
        changed = replace(result, input_files=tuple(changed_inputs))
        changed_session = replace(result, session_bytes=b"{}")

        with tempfile.TemporaryDirectory() as directory:
            for label, value in (
                ("input receipt hash", forged), ("output receipt hash", forged_output),
                ("input bytes", changed), ("output bytes", changed_session),
            ):
                target = Path(directory) / f"{label}.zip"
                with self.subTest(case=label), patch.object(
                    session_builder.freeze, "_current_required_source_identity_map", return_value=source_map,
                ):
                    with self.assertRaises(session_builder.E4BoardCV2SessionBuildError):
                        session_builder.write_session_bundle_archive(target, value)
                self.assertFalse(target.exists())

    def test_same_snapshotted_bytes_reach_finalizer_and_independent_oracle(self) -> None:
        data = self._inputs()
        seen = []
        real_finalizer = session_builder.finalizer.finalize_e4_board_c_v2
        real_oracle = session_builder.replay_oracle.replay_e4_board_c_v2
        real_physical_replay = physical_replay.replay_e4_board_c_v2_physical_receipts

        def finalizer_spy(*args, **kwargs):
            seen.append(("finalizer", args, kwargs))
            return real_finalizer(*args, **kwargs)

        def oracle_spy(*args, **kwargs):
            seen.append(("oracle", args, kwargs))
            return real_oracle(*args, **kwargs)

        with patch.object(session_builder.finalizer, "finalize_e4_board_c_v2", side_effect=finalizer_spy), \
                patch.object(session_builder.replay_oracle, "replay_e4_board_c_v2", side_effect=oracle_spy), \
                patch.object(physical_replay, "replay_e4_board_c_v2_physical_receipts",
                             wraps=real_physical_replay) as physical_spy:
            self._build(data)

        self.assertEqual([name for name, _args, _kwargs in seen], ["finalizer", "oracle"])
        first_args, first_kwargs = seen[0][1], seen[0][2]
        second_args, _second_kwargs = seen[1][1], seen[1][2]
        for index in range(4):
            self.assertIs(first_args[index], second_args[index])
        self.assertIs(first_args[3], second_args[3])
        self.assertIs(first_kwargs["physical_evidence_bundle"]["seed_receipt_bytes"],
                      data["physical_evidence_bundle"]["seed_receipt_bytes"])
        self.assertEqual(physical_spy.call_count, 1)

    def test_cross_run_plan_and_capture_mismatches_fail_closed(self) -> None:
        data = self._inputs()
        manifest = json.loads(data["capture_manifest_bytes"])
        manifest["plan_sha256"] = "0" * 64
        data["capture_manifest_bytes"] = _finalizer_tests._json_bytes(manifest)
        with self.assertRaisesRegex(session_builder.E4BoardCV2SessionBuildError, "capture manifest"):
            self._build(data)

    def test_missing_swapped_or_tampered_transaction_artifacts_are_rejected(self) -> None:
        source = self._inputs()
        cases = []

        missing = copy.deepcopy(source)
        del missing["physical_evidence_bundle"]["transaction_evidence_files"]["prep/events.jsonl"]
        cases.append(("missing journal", missing))

        swapped = copy.deepcopy(source)
        transaction_files = swapped["physical_evidence_bundle"]["transaction_evidence_files"]
        transaction_files["prep/prepare-terminal.json"], transaction_files["restore/restore-terminal.json"] = (
            transaction_files["restore/restore-terminal.json"],
            transaction_files["prep/prepare-terminal.json"],
        )
        cases.append(("swapped terminals", swapped))

        tampered = copy.deepcopy(source)
        journal = tampered["physical_evidence_bundle"]["transaction_evidence_files"]["restore/events.jsonl"]
        tampered["physical_evidence_bundle"]["transaction_evidence_files"]["restore/events.jsonl"] = journal[:-1] + b"X\n"
        cases.append(("tampered journal", tampered))

        for label, data in cases:
            with self.subTest(case=label), self.assertRaises(session_builder.E4BoardCV2SessionBuildError):
                self._build(data)

    def test_wrong_ports_state_identity_roles_and_row_order_fail_closed(self) -> None:
        cases = []

        ports = self._inputs()
        ports["physical_evidence_bundle"]["ports_by_board"]["Board C"] = "COM12"
        cases.append(("duplicate port", ports))

        state = self._inputs()
        postrun = json.loads(state["physical_evidence_bundle"]["postrun_receipt_bytes"])
        postrun["boards"]["Board C"]["app_image_sha256"] = "0" * 64
        state["physical_evidence_bundle"]["postrun_receipt_bytes"] = _finalizer_tests._json_bytes(postrun)
        cases.append(("wrong restored image", state))

        roles = self._inputs()
        manifest = json.loads(roles["capture_manifest_bytes"])
        manifest["roles"]["receiver_board"] = "Board A"
        roles["capture_manifest_bytes"] = _finalizer_tests._json_bytes(manifest)
        cases.append(("wrong role map", roles))

        order = self._inputs()
        manifest = json.loads(order["capture_manifest_bytes"])
        manifest["records"].reverse()
        order["capture_manifest_bytes"] = _finalizer_tests._json_bytes(manifest)
        cases.append(("swapped rows", order))

        for label, data in cases:
            with self.subTest(case=label), self.assertRaises(session_builder.E4BoardCV2SessionBuildError):
                self._build(data)

    def test_tampered_capture_row_bytes_cannot_produce_pass(self) -> None:
        data = self._inputs()
        first = data["manifest"]["records"][0]["raw"]["path"]
        raw = data["evidence_files"][first]
        data["evidence_files"][first] = raw[:-1] + bytes([raw[-1] ^ 1])
        with self.assertRaisesRegex(session_builder.E4BoardCV2SessionBuildError, "finalizer rejected"):
            self._build(data)

    def test_archive_publish_is_atomic_and_refuses_existing_destination(self) -> None:
        data = self._inputs()
        result = self._build(data)
        source_map = self._source_map(data)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "session.zip"
            with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                              return_value=source_map):
                published = session_builder.write_session_bundle_archive(target, result)
            # Windows may spell the same temp directory through a long user
            # profile path or its 8.3 alias. The publisher resolves the parent;
            # assert that both names identify the published file.
            self.assertTrue(os.path.samefile(published, target))
            with zipfile.ZipFile(target) as archive:
                expected_names = {
                    "build-receipt.json", "archive-replay.json", "capture-finalizer.json",
                    "independent-replay.json", "session.json", "input/session-input.json",
                } | {f"input/evidence-root/{path}" for path, _raw in result.input_files}
                self.assertEqual(set(archive.namelist()), expected_names)
                self.assertEqual(json.loads(archive.read("session.json")), json.loads(result.session_bytes))
                self.assertEqual(archive.read("capture-finalizer.json"), result.finalizer_report_bytes)
                self.assertEqual(archive.read("independent-replay.json"), result.replay_report_bytes)
                self.assertEqual(archive.read("archive-replay.json"), result.archive_replay_bytes)
                self.assertEqual(archive.read("input/session-input.json"), result.input_descriptor_bytes)
                for relative, raw in result.input_files:
                    self.assertEqual(archive.read(f"input/evidence-root/{relative}"), raw)
                receipt = json.loads(archive.read("build-receipt.json"))
                replay_metadata = json.loads(archive.read("archive-replay.json"))
                self.assertEqual(
                    replay_metadata["replay_mode"],
                    "SEPARATELY_OBTAINED_MATCHING_CHECKOUT_REQUIRED",
                )
                self.assertFalse(replay_metadata["validator_source_included"])
                self.assertIn("separately obtained matching SDR8266 checkout", replay_metadata["replay_requirement"])
                self.assertEqual(
                    replay_metadata["source_manifest"]["member"],
                    "input/evidence-root/" + json.loads(result.input_descriptor_bytes)["seed_receipt"],
                )
                self.assertEqual(
                    replay_metadata["source_manifest"]["required_source_identities_sha256"],
                    receipt["required_source_identities_sha256"],
                )
                self.assertIn("sdr8266.e4_board_c_v2_session", replay_metadata["replay_command"]["posix_shell"])
                self.assertIn("sdr8266.e4_board_c_v2_session", replay_metadata["replay_command"]["windows_powershell"])
                self.assertIn("\\input\\session-input.json", replay_metadata["replay_command"]["windows_powershell"])
                self.assertEqual(receipt["input_sha256"]["descriptor_sha256"],
                                 hashlib.sha256(result.input_descriptor_bytes).hexdigest())
                self.assertEqual(receipt["output_sha256"]["session.json"],
                                 hashlib.sha256(result.session_bytes).hexdigest())
                self.assertEqual(receipt["output_sha256"]["capture-finalizer.json"],
                                 hashlib.sha256(result.finalizer_report_bytes).hexdigest())
                self.assertEqual(receipt["output_sha256"]["independent-replay.json"],
                                 hashlib.sha256(result.replay_report_bytes).hexdigest())
                self.assertEqual(receipt["output_sha256"]["archive-replay.json"],
                                 hashlib.sha256(result.archive_replay_bytes).hexdigest())

            original = target.read_bytes()
            with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                              return_value=source_map):
                with self.assertRaisesRegex(session_builder.E4BoardCV2SessionBuildError, "already exists"):
                    session_builder.write_session_bundle_archive(target, result)
            self.assertEqual(target.read_bytes(), original)
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_cli_descriptor_loads_each_unique_input_path_once(self) -> None:
        data = self._inputs()
        templates = (ROOT / "research/receiver-inference-002/e4-prospective-templates.json").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            descriptor_path, descriptor_bytes, file_bytes = self._write_cli_fixture(root, data, templates)

            read_paths = []
            original_read_bytes = Path.read_bytes

            def read_spy(path):
                read_paths.append(path.resolve())
                return original_read_bytes(path)

            with patch.object(Path, "read_bytes", read_spy):
                snapshot = session_builder._load_cli_snapshot(descriptor_path, root)
            self.assertEqual(len(read_paths), len(set(read_paths)))
            self.assertEqual(snapshot["input_read_count"], len(file_bytes))
            self.assertEqual(snapshot["evidence_files"], data["evidence_files"])
            self.assertEqual(snapshot["input_descriptor_bytes"], descriptor_bytes)
            with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                              return_value=self._source_map(data)):
                built = session_builder.build_e4_board_c_v2_session(
                    plan_bytes=snapshot["plan_bytes"],
                    capture_manifest_bytes=snapshot["capture_manifest_bytes"],
                    evidence_files=snapshot["evidence_files"],
                    templates_bytes=snapshot["templates_bytes"],
                    physical_evidence_bundle=snapshot["physical_evidence_bundle"],
                    input_descriptor_bytes=snapshot["input_descriptor_bytes"],
                )
            self.assertEqual(built.build_receipt["result"], "PASS")

            target = root / "final-session.zip"
            stdout = io.StringIO()
            with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                              return_value=self._source_map(data)), contextlib.redirect_stdout(stdout):
                result = session_builder.main([
                    "--input", str(descriptor_path), "--evidence-root", str(root), "--output", str(target),
                ])
            self.assertEqual(result, 0)
            cli_receipt = json.loads(stdout.getvalue())
            self.assertEqual(cli_receipt["archive_sha256"], hashlib.sha256(target.read_bytes()).hexdigest())
            self.assertEqual(cli_receipt["descriptor_sha256"], hashlib.sha256(descriptor_bytes).hexdigest())
            with zipfile.ZipFile(target) as archive:
                self.assertEqual(archive.read("input/session-input.json"), descriptor_bytes)
                replay_metadata = json.loads(archive.read("archive-replay.json"))
                self.assertEqual(
                    replay_metadata["source_manifest"]["member"],
                    "input/evidence-root/seed.json",
                )
                for relative, payload in file_bytes.items():
                    self.assertEqual(archive.read(f"input/evidence-root/{relative}"), payload)

    def test_extracted_archive_replays_with_its_documented_argv(self) -> None:
        data = self._inputs()
        source_map = self._source_map(data)
        result = self._build(data)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive_path = root / "session.zip"
            with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                              return_value=source_map):
                session_builder.write_session_bundle_archive(archive_path, result)
            extracted = root / "extracted"
            extracted.mkdir()
            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(extracted)
            metadata = json.loads((extracted / "archive-replay.json").read_bytes())
            command = [
                sys.executable if argument == "python" else argument
                for argument in metadata["replay_command"]["argv"]
            ]
            command = [
                argument.replace("<EXTRACT_ROOT>", str(extracted)).replace(
                    "<REPLAYED_SESSION>.zip", str(root / "replayed.zip"),
                )
                for argument in command
            ]
            environment = dict(os.environ)
            environment["PYTHONPATH"] = str(ROOT / "python")
            replay = subprocess.run(
                command, cwd=ROOT, env=environment, capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(replay.returncode, 0, replay.stderr)
            replayed_path = root / "replayed.zip"
            self.assertTrue(replayed_path.is_file())
            with zipfile.ZipFile(archive_path) as original, zipfile.ZipFile(replayed_path) as replayed:
                self.assertEqual(set(original.namelist()), set(replayed.namelist()))
                for member in original.namelist():
                    self.assertEqual(original.read(member), replayed.read(member), member)

    def test_cli_path_errors_and_failed_builds_are_structured_and_publish_nothing(self) -> None:
        data = self._inputs()
        templates = (ROOT / "research/receiver-inference-002/e4-prospective-templates.json").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            descriptor_path, descriptor_bytes, file_bytes = self._write_cli_fixture(root, data, templates)
            descriptor = json.loads(descriptor_bytes)
            outside = root.parent / "outside-plan.json"
            outside.write_bytes(data["plan_bytes"])
            (root / "not-a-file").mkdir()
            bad_paths = [
                ("escape", "../outside-plan.json", False),
                ("non-file", "not-a-file", False),
                ("symlink", "plan-link.json", True),
            ]
            for label, plan_path, simulate_symlink in bad_paths:
                descriptor["plan"] = plan_path
                descriptor_path.write_bytes(_finalizer_tests._json_bytes(descriptor))
                target = root / f"{label}.zip"
                stderr = io.StringIO()
                if simulate_symlink:
                    original_is_symlink = Path.is_symlink

                    def is_symlink(path):
                        return path.name == "plan-link.json" or original_is_symlink(path)

                    symlink_patch = patch.object(Path, "is_symlink", new=is_symlink)
                else:
                    symlink_patch = contextlib.nullcontext()
                with symlink_patch, contextlib.redirect_stderr(stderr):
                    exit_code = session_builder.main([
                        "--input", str(descriptor_path), "--evidence-root", str(root), "--output", str(target),
                    ])
                self.assertEqual(exit_code, 2)
                failure = json.loads(stderr.getvalue())
                self.assertEqual(failure["result"], "FAIL")
                self.assertEqual(failure["physical_operations"], "NONE")
                self.assertFalse(failure["hardware_accessed"])
                self.assertFalse(failure["radio_emission"])
                self.assertNotIn("Traceback", stderr.getvalue())
                self.assertFalse(target.exists())
                self.assertEqual(list(root.glob(f".{target.name}.*.tmp")), [])

            # A syntactically valid run that fails finalization also leaves no
            # archive or staged temporary artifact behind.
            descriptor["plan"] = "plan.json"
            descriptor_path.write_bytes(_finalizer_tests._json_bytes(descriptor))
            first_raw = data["manifest"]["records"][0]["raw"]["path"]
            raw_path = root / Path(first_raw)
            original_raw = raw_path.read_bytes()
            raw_path.write_bytes(original_raw[:-1] + bytes([original_raw[-1] ^ 1]))
            target = root / "failed-build.zip"
            stderr = io.StringIO()
            with patch.object(session_builder.freeze, "_current_required_source_identity_map",
                              return_value=self._source_map(data)), contextlib.redirect_stderr(stderr):
                exit_code = session_builder.main([
                    "--input", str(descriptor_path), "--evidence-root", str(root), "--output", str(target),
                ])
            self.assertEqual(exit_code, 2)
            self.assertEqual(json.loads(stderr.getvalue())["result"], "FAIL")
            self.assertFalse(target.exists())
            self.assertEqual(list(root.glob(f".{target.name}.*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
