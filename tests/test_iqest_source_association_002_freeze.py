from __future__ import annotations

import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import freeze_iqest_source_association_002 as freeze


ROOT = Path(__file__).resolve().parents[1]


class IQestSourceAssociation002FreezeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.parent_bytes = (ROOT / freeze.PARENT_PLAN_PATH).read_bytes()
        cls.parent = json.loads(cls.parent_bytes)
        cls.child = json.loads((ROOT / freeze.PLAN_PATH).read_text(encoding="utf-8"))

    def test_exact_parent_and_follow_on_plan_validate(self) -> None:
        freeze.validate_plan(self.parent, self.child, self.parent_bytes)
        self.assertEqual(freeze._sha256(self.parent_bytes), freeze.PARENT_PLAN_SHA256)
        self.assertEqual(self.child["r5_parent"]["implementation_base_commit"], freeze.BASE_COMMIT)

    def test_freeze_input_hash_normalizes_attributed_text_and_preserves_binary_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
            (repo / ".gitattributes").write_text("*.py text eol=lf\n*.bin -text\n", encoding="ascii")
            text_path = repo / "source.py"
            binary_path = repo / "capture.bin"
            text_path.write_bytes(b"alpha\r\nbeta\r\n")
            binary_path.write_bytes(b"\x00alpha\r\nbeta")
            subprocess.run(["git", "add", ".gitattributes", "source.py", "capture.bin"],
                           cwd=repo, check=True)

            text_crlf_digest = freeze._workspace_input_sha256(repo, Path("source.py"))
            text_path.write_bytes(b"alpha\nbeta\n")
            text_lf_digest = freeze._workspace_input_sha256(repo, Path("source.py"))
            self.assertEqual(text_crlf_digest, text_lf_digest)

            binary_crlf_digest = freeze._workspace_input_sha256(repo, Path("capture.bin"))
            binary_path.write_bytes(b"\x00alpha\nbeta")
            binary_lf_digest = freeze._workspace_input_sha256(repo, Path("capture.bin"))
            self.assertNotEqual(binary_crlf_digest, binary_lf_digest)

    def test_freeze_metadata_hashes_use_git_text_normalization(self) -> None:
        saved = freeze.read_json(ROOT / freeze.FREEZE_PATH)
        entries = [
            saved["validator"], saved["tests"], saved["plan"], saved["method"],
            saved["git_attributes"],
        ]
        smoke = saved["reader_smoke"]
        entries.extend(smoke[key] for key in ("method", "plan", "runner", "finalizer", "tests"))
        finalizer = saved["offline_finalizer"]
        entries.extend(finalizer[key] for key in ("finalizer", "wrapper", "tests"))
        entries.extend(finalizer["dependencies"])
        baseline = smoke["preflash_baseline_identity"]
        entries.extend(baseline[key] for key in ("wrapper", "implementation", "tests"))
        entries.extend(baseline["helper_sources"])
        entries.extend(baseline["helper_tests"])
        for item in entries:
            with self.subTest(path=item["path"]):
                self.assertEqual(
                    item["sha256"],
                    freeze._workspace_input_sha256(ROOT, Path(item["path"])),
                )

    def test_frozen_source_status_is_not_recomputed_from_live_head(self) -> None:
        live_status = {"status": "NOT-INTEGRATED"}
        with patch.object(freeze, "host_execution_source_status", return_value=live_status):
            freeze.validate_plan(self.parent, self.child, self.parent_bytes)
            smoke = freeze.validate_reader_smoke_artifacts(ROOT)
        self.assertEqual(
            self.child["candidate_build"]["host_execution_source_status_at_plan_generation"],
            "INTEGRATED",
        )
        self.assertEqual(smoke["physical_result"], "NOT-RUN")
        changed = copy.deepcopy(self.child)
        changed["candidate_build"]["host_execution_source_status_at_plan_generation"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "invalid frozen host-execution status snapshot"):
            freeze.validate_plan(self.parent, changed, self.parent_bytes)

    def test_question_source_schedule_metric_threshold_and_controls_are_unchanged(self) -> None:
        for field in ("question", "source_profile", "schedule", "schedule_seed", "metric"):
            with self.subTest(field=field):
                self.assertEqual(self.child[field], self.parent[field])
        for field in ("scientific",):
            self.assertEqual(self.child["gates"][field], self.parent["gates"][field])
        for field in ("active_block", "active_blocks", "active_frames", "block_order",
                      "off_gate", "sham_block", "sham_blocks", "total_captures"):
            with self.subTest(capture_protocol_field=field):
                self.assertEqual(self.child["capture_protocol"][field],
                                 self.parent["capture_protocol"][field])
        self.assertEqual(sum(len(block["captures"]) for block in self.child["schedule"]), 72)
        self.assertEqual(len(self.child["schedule"]), 24)

    def test_scientific_and_control_mutations_fail_closed(self) -> None:
        mutations = (
            ("metric", lambda plan: plan["metric"].__setitem__("pass", "threshold changed")),
            ("source", lambda plan: plan["source_profile"].__setitem__("frame_hex", "0000000000")),
            ("schedule", lambda plan: plan["schedule"][0]["captures"][0].__setitem__("slot", "on")),
            ("scientific gate", lambda plan: plan["gates"].__setitem__("scientific", "changed")),
            ("sham control", lambda plan: plan["capture_protocol"].__setitem__("sham_blocks", 0)),
            ("receiver version", lambda plan: plan["receiver_profile"].__setitem__(
                "candidate_firmware_version", "0.2.1-rawreg")),
        )
        for name, mutate in mutations:
            with self.subTest(name=name):
                changed = copy.deepcopy(self.child)
                mutate(changed)
                with self.assertRaises(ValueError):
                    freeze.validate_plan(self.parent, changed, self.parent_bytes)

    def test_each_r5_and_new_accept_endpoint_and_limit_is_frozen(self) -> None:
        contract = self.child["timing_contract"]
        self.assertEqual(contract["host_limits_ns"]["capture_write_start_to_accept_line_complete_max"],
                         200_000_000)
        self.assertEqual(contract["host_limits_ns"]["capture_write_complete_to_begin_header_complete_max"],
                         200_000_000)
        self.assertEqual(contract["host_limits_ns"]["tx_start_ack_to_capture_return_max"],
                         2_000_000_000)
        self.assertIn("BINDING GATE",
                      contract["r5_endpoint_comparison"]["original_r5_gate_status_in_002"])
        self.assertIn("BINDING GATE",
                      contract["r5_capture_return_comparison"]["original_r5_gate_status_in_002"])

        mutations = (
            ("new accept endpoint", lambda plan: plan["timing_contract"][
                "r5_endpoint_comparison"].__setitem__("additional_002_endpoint", "RX_BEGIN substituted")),
            ("new accept limit", lambda plan: plan["timing_contract"][
                "r5_endpoint_comparison"].__setitem__("additional_002_limit_ns", 10_000_000_000)),
            ("original R5 header endpoint", lambda plan: plan["timing_contract"][
                "r5_endpoint_comparison"].__setitem__("original_r5_endpoint", "early RX_ACCEPT")),
            ("original R5 header limit", lambda plan: plan["timing_contract"][
                "r5_endpoint_comparison"].__setitem__("original_r5_limit_ns", 10_000_000_000)),
            ("R5 header host limit", lambda plan: plan["timing_contract"][
                "host_limits_ns"].__setitem__("capture_write_complete_to_begin_header_complete_max",
                                               10_000_000_000)),
            ("original R5 return endpoint", lambda plan: plan["timing_contract"][
                "r5_capture_return_comparison"].__setitem__("original_r5_endpoint", "RX_ACCEPT to header")),
            ("original R5 return limit", lambda plan: plan["timing_contract"][
                "r5_capture_return_comparison"].__setitem__("original_r5_limit_ns", 5_000_000_000)),
            (".002 return limit", lambda plan: plan["timing_contract"][
                "r5_capture_return_comparison"].__setitem__("new_002_limit_ns", 5_000_000_000)),
            ("R5 return host limit", lambda plan: plan["timing_contract"][
                "host_limits_ns"].__setitem__("tx_start_ack_to_capture_return_max", 5_000_000_000)),
        )
        for name, mutate in mutations:
            with self.subTest(name=name):
                changed = copy.deepcopy(self.child)
                mutate(changed)
                with self.assertRaises(ValueError):
                    freeze.validate_plan(self.parent, changed, self.parent_bytes)

    def test_r5_header_gate_is_not_renamed_as_the_early_ack_gate(self) -> None:
        contract = self.child["timing_contract"]
        r5 = contract["r5_endpoint_comparison"]
        self.assertEqual(r5["original_r5_endpoint"],
                         "CAPTURE write completion to complete RX_BEGIN_RAWREG receipt after acquisition")
        self.assertEqual(r5["original_r5_limit_ns"], 200_000_000)
        self.assertEqual(r5["additional_002_endpoint"],
                         "CAPTURE write start to complete RX_ACCEPT_RAWREG line receipt before acquisition")
        self.assertEqual(r5["additional_002_limit_ns"], 200_000_000)
        self.assertFalse(r5["equivalence_claim_for_accept_endpoint"])
        self.assertIn("BINDING GATE", r5["original_r5_gate_status_in_002"])
        self.assertEqual(contract["host_limits_ns"]["capture_write_start_to_accept_line_complete_max"],
                         200_000_000)
        self.assertEqual(contract["host_limits_ns"]["capture_write_complete_to_begin_header_complete_max"],
                         200_000_000)
        self.assertEqual(contract["host_endpoints"]["rx_begin_first_byte_host_ns"],
                         "host first observes buffered bytes for RX_BEGIN_RAWREG")
        self.assertTrue(contract["interpretation"]["combined_claim"].startswith("Keep host"))
        transfer = contract["r5_capture_return_comparison"]
        self.assertEqual(transfer["original_r5_limit_ns"], 2_000_000_000)
        self.assertEqual(transfer["new_002_limit_ns"], 2_000_000_000)
        self.assertIn("BINDING GATE", transfer["original_r5_gate_status_in_002"])
        self.assertEqual(transfer["observed_accept_line_complete_to_header_complete_ns"],
                         3_196_989_100)
        self.assertEqual(transfer["observed_accept_line_complete_to_header_first_byte_ns"],
                         10_043_900)
        self.assertEqual(transfer["payload_wire_floor_ns"], 1_116_666_667)
        self.assertEqual(transfer["source_off_qualification_result"],
                         "PASS; 12/12 captures plus restoration; no controlled TX commanded")
        self.assertEqual(transfer["source_off_qualification_session_sha256"],
                         "285EA572DA0007D8C939AC730FC979661C8699C1E2864238CC4B4C47CFAA4D27")
        self.assertEqual(transfer["source_off_first_session_result"],
                         "INCONCLUSIVE; row 1 lacked a complete RX_ACCEPT_RAWREG line; post-hoc replay does not upgrade the session")
        self.assertEqual(transfer["source_off_first_session_sha256"],
                         "73D3203CDB94788124D10E50D4663751CFC22F36966D8140E610D32E23C40A68")
        self.assertEqual((transfer["source_off_write_to_accept_line_min_ns"],
                          transfer["source_off_write_to_accept_line_median_ns"],
                          transfer["source_off_write_to_accept_line_max_ns"]),
                         (169_497_100, 169_832_200, 170_545_800))

        coverage = self.child["capture_protocol"]["coverage_gate"]
        self.assertIn("write-complete-to-RX_BEGIN-complete limit <=200 ms", coverage)
        self.assertIn("START-ack-to-capture-return <=2 s", coverage)
        source_gate = self.child["gates"]["source_state"]
        self.assertIn("unchanged R5 <=200 ms RX-write-complete-to-complete", source_gate)
        self.assertIn("capture return <=2 s after TX START", source_gate)

    def test_firmware_source_confirms_ack_and_header_order(self) -> None:
        digest = freeze.validate_timing_source(ROOT)
        self.assertEqual(len(digest), 64)
        self.assertEqual(self.child["timing_contract"]["source_basis"][0]["path"],
                         "specimens/rx/src/rawreg_main.cpp")

    def test_candidate_build_receipt_is_source_bound_and_reports_integration_status(self) -> None:
        actual = freeze.validate_candidate_build(ROOT)
        self.assertEqual(actual["source_commit_at_build"], freeze.BUILD_SOURCE_COMMIT)
        self.assertEqual(actual["source_tree_at_build"],
                         freeze._git_text(ROOT, "rev-parse", f"{freeze.BUILD_SOURCE_COMMIT}^{{tree}}"))
        self.assertEqual(actual["image_sha256"], freeze.IMAGE_SHA256)
        self.assertEqual(actual["target_execution"], "NOT_RUN")
        status = freeze.host_execution_source_status(ROOT)
        self.assertIn(status["status"], ("INTEGRATED", "NOT-INTEGRATED"))
        self.assertEqual(actual["source_commit_is_execution_head_ancestor"],
                         status["source_commit_is_ancestor"])
        self.assertEqual(status["required_source_commit"], freeze.BUILD_SOURCE_COMMIT)
        if status["status"] == "INTEGRATED":
            self.assertEqual(status["source_sha256_at_head"], freeze.HOST_READER_SOURCE_SHA256)
            self.assertEqual(status["test_sha256_at_head"], freeze.HOST_READER_TEST_SHA256)
        else:
            self.assertTrue(
                not status["source_commit_is_ancestor"]
                or not status["test_commit_is_ancestor"]
                or status["source_sha256_at_head"] != freeze.HOST_READER_SOURCE_SHA256
                or status["test_sha256_at_head"] != freeze.HOST_READER_TEST_SHA256
            )

    def test_postbuild_flash_restore_source_pins_are_offline_only_and_clean(self) -> None:
        receipt = freeze.make_freeze(ROOT)["receiver_flash_restore_sources"]
        self.assertEqual(receipt["status"], "NOT-READY")
        self.assertFalse(receipt["physical_execution_authorized_by_this_freeze"])
        paths = [item for section in ("sources", "dependencies", "tests")
                 for item in receipt[section]]
        for item in paths:
            path = item["path"]
            self.assertEqual(
                freeze._sha256(freeze._git_blob(ROOT, receipt["source_commit"], path)),
                item["sha256"], path,
            )
        self.assertIn("tools/preflight_iqest_source_association.py",
                      [item["path"] for item in receipt["sources"]])
        self.assertIn("tests/test_iqest_source_association_tools.py",
                      [item["path"] for item in receipt["tests"]])

        head = freeze._git_text(ROOT, "rev-parse", "HEAD")
        def different_git_hash(_repo: Path, *args: str) -> str:
            if args[0] == "hash-object":
                return "0" * 40
            if args[0] == "rev-parse" and args[1] == "HEAD":
                return head
            if args[0] == "rev-parse":
                return "1" * 40
            self.fail(f"unexpected Git query: {args}")

        with patch.object(freeze, "_git_text", side_effect=different_git_hash):
            with self.assertRaisesRegex(ValueError, "dirty against"):
                freeze.validate_postbuild_operational_sources(
                    ROOT, freeze.POSTBUILD_OPERATIONAL_SOURCE_COMMIT
                )
        self.assertEqual(freeze.POSTBUILD_OPERATIONAL_SOURCE_COMMIT,
                         "2d54015fc6ccc850e33901b13e6462931e4efece")
        self.assertIn("tools/preflight_iqest_source_association.py",
                      freeze.BUILD_ALLOWED_SOURCE_DELTAS)
        self.assertNotIn("tools/preflight_iqest_source_association.py",
                         freeze.FIRMWARE_BUILD_INPUTS)

    def test_incomplete_or_mismatched_build_provenance_is_rejected(self) -> None:
        receipt = freeze.read_json(ROOT / freeze.BUILD_RECEIPT_PATH)
        mutations = (
            ("source commit", lambda value: value.__setitem__("source_commit_at_build", freeze.BASE_COMMIT)),
            ("image hash", lambda value: value["image"].__setitem__("sha256", "0" * 64)),
            ("source inventory", lambda value: value["source_sha256"].pop("specimens/rx/src/rawreg_main.cpp")),
            ("target execution claim", lambda value: value.__setitem__("target_execution", "PASS")),
        )
        head = freeze._git_text(ROOT, "rev-parse", "HEAD")
        for name, mutate in mutations:
            with self.subTest(name=name):
                changed = copy.deepcopy(receipt)
                mutate(changed)
                with self.assertRaises(ValueError):
                    freeze._validate_build_receipt(ROOT, changed, head)

    def test_declared_host_reader_delta_is_allowed_but_firmware_drift_is_rejected(self) -> None:
        original = freeze.read_json(ROOT / freeze.ORIGINAL_BUILD_RECEIPT_PATH)
        receipt = freeze.read_json(ROOT / freeze.BUILD_RECEIPT_PATH)
        head = freeze._git_text(ROOT, "rev-parse", "HEAD")
        changed_paths = freeze._validate_source_hash_refresh_delta(original, receipt)
        self.assertEqual(changed_paths, [freeze.HOST_READER_SOURCE_PATH_POSIX])

        firmware_path = "specimens/rx/platformio.ini"
        changed_receipt = copy.deepcopy(receipt)
        changed_receipt["source_sha256"][firmware_path] = "0" * 64
        with self.assertRaisesRegex(ValueError, "must change only the declared host-reader"):
            freeze._validate_source_hash_refresh_delta(original, changed_receipt)

        original_blob = freeze._git_blob
        def firmware_delta(repo: Path, revision: str, path: str) -> bytes:
            value = original_blob(repo, revision, path)
            if path == firmware_path and revision == freeze.BASE_COMMIT:
                return value + b"\\n# forbidden firmware-input drift\\n"
            return value
        with patch.object(freeze, "_git_blob", side_effect=firmware_delta):
            with self.assertRaisesRegex(ValueError, "firmware source differs across"):
                freeze._validate_build_receipt(ROOT, receipt, head)

    def test_freeze_binds_plan_reader_and_build_without_marking_execution_ready(self) -> None:
        record = freeze.make_freeze(ROOT)
        self.assertEqual(record["result"], "PASS")
        self.assertEqual(record["freeze_class"], "PROTOCOL-AND-SCIENTIFIC-INVARIANT-FREEZE")
        self.assertEqual(record["receiver_candidate"]["source_bound_build_receipt"]["image_sha256"],
                         freeze.IMAGE_SHA256)
        self.assertEqual(record["physical_execution"], "NOT-READY; see plan.execution_readiness")
        self.assertEqual(record["reader_smoke"]["physical_result"], "NOT-RUN")
        self.assertEqual(record["reader_smoke"]["active_tx_start_to_capture_return"],
                         "NOT-TESTED; no TX START is issued")
        self.assertNotIn("execution_head", record["host_execution_source_status_at_freeze"])
        readiness = self.child["execution_readiness"]
        self.assertEqual(readiness["status"], "NOT-READY")
        self.assertTrue(any("02:58Z source-off command-accept qualification passed 12/12" in reason
                            for reason in readiness["reasons"]))
        self.assertTrue(any("START-ack-to-capture-return <=2 s" in reason
                            for reason in readiness["reasons"]))

    def test_buffered_reader_is_bound_by_the_protocol_freeze(self) -> None:
        digest = freeze.validate_host_line_reader(ROOT)
        self.assertEqual(digest, freeze.HOST_READER_SOURCE_SHA256)
        record = freeze.make_freeze(ROOT)
        self.assertEqual(record["buffered_line_reader"]["sha256"], digest)
        self.assertEqual(record["buffered_line_reader"]["test_path"], "tests/test_rxwire.py")
        self.assertEqual(record["buffered_line_reader"]["test_sha256"],
                         freeze.HOST_READER_TEST_SHA256)
        self.assertEqual(record["buffered_line_reader"]["test_source_commit"],
                         freeze.HOST_READER_TEST_COMMIT)
        self.assertEqual(record["host_execution_source_status_at_freeze"],
                         freeze.frozen_host_execution_source_status(ROOT))

    def test_reader_interruption_tests_are_bound_to_pinned_reader_source(self) -> None:
        original_blob = freeze._git_blob

        def changed_reader_in_test_commit(repo: Path, revision: str, path: str) -> bytes:
            value = original_blob(repo, revision, path)
            if (revision == freeze.HOST_READER_TEST_COMMIT
                    and path == freeze.HOST_READER_SOURCE_PATH_POSIX):
                return value + b"\\n# changed reader source under the test commit\\n"
            return value

        with patch.object(freeze, "_git_blob", side_effect=changed_reader_in_test_commit):
            with self.assertRaisesRegex(ValueError, "tests were not committed against"):
                freeze.validate_host_line_reader(ROOT)

    def test_saved_protocol_freeze_matches_current_inputs(self) -> None:
        self.assertTrue((ROOT / freeze.FREEZE_PATH).is_file())
        record = freeze.verify_freeze(ROOT)
        self.assertEqual(record["plan"]["sha256"], freeze._sha256((ROOT / freeze.PLAN_PATH).read_bytes()))

    def test_reader_smoke_is_separately_frozen_and_not_execution_ready(self) -> None:
        record = freeze.validate_reader_smoke_artifacts(ROOT)
        self.assertEqual(record["physical_result"], "NOT-RUN")
        self.assertEqual(record["plan"]["path"],
                         "research/iqest-source-association-002/reader-smoke-001/plan.json")
        self.assertEqual(record["runner"]["path"], "tools/qualify_iqest_reader_smoke_002.py")
        self.assertEqual(record["finalizer"]["path"], "tools/finalize_iqest_reader_smoke_002.py")
        identity = record["preflash_baseline_identity"]
        self.assertEqual([item["path"] for item in identity["helper_sources"]], [
            "python/sdr8266/rawburst_capture.py", "python/sdr8266/txcontrol.py",
        ])
        self.assertEqual([item["sha256"] for item in identity["helper_sources"]], [
            freeze._sha256((ROOT / path).read_bytes()) for path in (
                "python/sdr8266/rawburst_capture.py", "python/sdr8266/txcontrol.py",
            )
        ])
        self.assertEqual([item["path"] for item in identity["helper_tests"]], [
            "tests/test_rawburst_capture.py", "tests/test_txcontrol.py",
        ])


if __name__ == "__main__":
    unittest.main()
