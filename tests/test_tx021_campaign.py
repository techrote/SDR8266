from __future__ import annotations

import json
import hashlib
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_tx021_source_attribution as runner  # noqa: E402
import analyze_tx021_source_attribution as analyzer  # noqa: E402


def _plan(root: Path, *, sequence_count: int = 18) -> tuple[Path, dict]:
    campaign = root / "campaign"
    campaign.mkdir()
    schedule = []
    conditions = ("source-off", "arm-only", "bounded-active")
    for sequence in range(1, sequence_count + 1):
        condition = conditions[(sequence - 1) % 3]
        schedule.append({
            "sequence": sequence,
            "block": (sequence - 1) // 3 + 1,
            "position_in_block": (sequence - 1) % 3 + 1,
            "condition": condition,
            "prefill": "5AA" if ((sequence - 1) // 3) % 2 == 0 else "A55",
            "nonce": f"{sequence:08X}",
            "payload": f"captures/capture-{sequence:02d}-{condition}.raw32",
            "sample_rate_hz_user_supplied": 40_000_000,
        })
    plan = {
        "schema": "sdr8266-tx021-source-state-preregistration/1",
        "mission": "SDR8266-RX-001",
        "device_scope": {
            "selected_ports": {"A": "COM21", "B": "COM24", "C": "COM12"},
            "usb_identity_sha256_by_alias": {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64},
        },
        "outputs": {
            "root": campaign.relative_to(ROOT).as_posix(),
            "preregistration": (campaign / "preregistration.json").relative_to(ROOT).as_posix(),
            "installation": (campaign / "installation.json").relative_to(ROOT).as_posix(),
            "run_order": (campaign / "run-order.json").relative_to(ROOT).as_posix(),
            "analysis": (campaign / "analysis.json").relative_to(ROOT).as_posix(),
            "restoration": (campaign / "restoration.json").relative_to(ROOT).as_posix(),
        },
        "artifacts": {
            "target_B": {}, "target_C": {},
            "restore_B": {"image_sha256": "E" * 64, "bytes": 4},
            "restore_C": {"image_sha256": "F" * 64, "bytes": 4},
        },
        "schedule": schedule,
    }
    path = campaign / "preregistration.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path, plan


class FakeOperations:
    def __init__(self, *, fail_sequence: int | None = None,
                 interrupt_sequence: int | None = None,
                 fingerprint_failure: str | None = None,
                 restore_failure: str | None = None,
                 safe_off_failure: str | None = None,
                 remap_ports: bool = False) -> None:
        self.fail_sequence = fail_sequence
        self.interrupt_sequence = interrupt_sequence
        self.fingerprint_failure = fingerprint_failure
        self.restore_failure = restore_failure
        self.safe_off_failure = safe_off_failure
        self.remap_ports = remap_ports
        self.calls: list[tuple] = []
        self.capture_count = 0
        self.pre_capture_checkpoint_results: list[str] = []

    def ops(self) -> runner.CampaignOperations:
        return runner.CampaignOperations(
            fingerprint=self.fingerprint,
            initial_status=self.initial_status,
            install_target=self.install_target,
            verify_target=self.verify_target,
            capture=self.capture,
            safe_off=self.safe_off,
            restore=self.restore,
            verify_restored=self.verify_restored,
            enumerate_candidates=self.enumerate_candidates,
        )

    def enumerate_candidates(self) -> list[dict]:
        self.calls.append(("enumerate",))
        if self.remap_ports:
            return [
                {"port": "COM31", "identity_sha256": "A" * 64, "description": "Board A"},
                {"port": "COM34", "identity_sha256": "B" * 64, "description": "Board B"},
                {"port": "COM32", "identity_sha256": "C" * 64, "description": "Board C"},
                {"port": "COM99", "identity_sha256": "D" * 64, "description": "unmatched"},
            ]
        return [
            {"port": "COM21", "identity_sha256": "A" * 64},
            {"port": "COM24", "identity_sha256": "B" * 64},
            {"port": "COM12", "identity_sha256": "C" * 64},
            {"port": "COM28", "identity_sha256": "D" * 64},
        ]

    def fingerprint(self, _plan: dict, alias: str) -> None:
        self.calls.append(("fingerprint", alias))
        if alias == self.fingerprint_failure:
            raise RuntimeError(f"fingerprint mismatch for {alias}")

    def initial_status(self, _plan: dict, alias: str) -> dict:
        self.calls.append(("initial", alias))
        return {"result": "PASS", "radio_off_verified": True}

    def install_target(self, _plan: dict, alias: str) -> dict:
        self.calls.append(("install", alias))
        return {"readback_sha256": "D" * 64}

    def verify_target(self, _plan: dict, alias: str) -> dict:
        self.calls.append(("target-status", alias))
        return {"result": "PASS", "radio_off_verified": True}

    def capture(self, _plan: dict, row: dict, output: Path) -> dict:
        self.capture_count += 1
        self.calls.append(("capture", row["sequence"]))
        run_order = json.loads((output.parent.parent / "run-order.json").read_text())
        self.pre_capture_checkpoint_results.append(
            run_order["captures"][-1]["result"])
        if row["sequence"] == self.interrupt_sequence:
            raise KeyboardInterrupt("mock interrupted row")
        if row["sequence"] == self.fail_sequence:
            raise RuntimeError("mock row failure")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(bytes(8192))
        Path(f"{output}.capture.json").write_text(
            json.dumps({"result": "PASS"}), encoding="utf-8")
        return {"result": "PASS", "overall_condition_result": "PASS"}

    def safe_off(self, _plan: dict, alias: str) -> dict:
        self.calls.append(("safe-off", alias))
        if alias == self.safe_off_failure:
            raise RuntimeError(f"safe-off failed for {alias}")
        return {"result": "PASS", "radio_off_verified": True}

    def restore(self, _plan: dict, alias: str) -> dict:
        self.calls.append(("restore", alias))
        if alias == self.restore_failure:
            raise RuntimeError(f"restore failed for {alias}")
        return {"result": "PASS", "radio_off_verified": True,
                "flash_readback": {
                    "readback_sha256": ("E" if alias == "B" else "F") * 64,
                    "readback_bytes": 4}}

    def verify_restored(self, _plan: dict, alias: str) -> dict:
        self.calls.append(("final-status", alias))
        return {"result": "PASS", "radio_off_verified": True,
                "usb_identity_sha256": alias * 64}


class TX021CampaignRunnerTests(unittest.TestCase):
    def _run(self, operations: FakeOperations) -> tuple[dict, Path]:
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        path, _plan_value = _plan(Path(temp.name))
        with patch.object(runner, "validate_plan"), patch.object(runner, "_age_check"):
            result = runner.run_campaign(
                path, allow_bounded_active=True, operations=operations.ops())
        return result, path.parent

    def test_missing_explicit_opt_in_prevents_every_operation(self) -> None:
        operations = FakeOperations()
        with self.assertRaisesRegex(PermissionError, "--allow-bounded-active"):
            runner.run_campaign(Path("missing-plan.json"), operations=operations.ops())
        self.assertEqual(operations.calls, [])

    def test_atomic_claim_blocks_a_second_concurrent_runner_before_device_io(self) -> None:
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        plan_path, _plan_value = _plan(Path(temp.name))
        first = FakeOperations()
        second = FakeOperations()
        entered_enumeration = threading.Event()
        release_first = threading.Event()
        original_enumeration = first.enumerate_candidates

        def hold_first_after_claim() -> list[dict]:
            entered_enumeration.set()
            if not release_first.wait(timeout=10):
                raise TimeoutError("test did not release first campaign runner")
            return original_enumeration()

        first_ops = first.ops()
        first_ops.enumerate_candidates = hold_first_after_claim
        outcome: dict[str, object] = {}

        def run_first() -> None:
            try:
                outcome["result"] = runner.run_campaign(
                    plan_path, allow_bounded_active=True, operations=first_ops)
            except BaseException as exc:
                outcome["error"] = exc

        with (patch.object(runner, "validate_plan"),
              patch.object(runner, "_age_check")):
            thread = threading.Thread(target=run_first, daemon=True)
            thread.start()
            self.assertTrue(entered_enumeration.wait(timeout=5))
            try:
                with self.assertRaisesRegex(FileExistsError, "persistent execution claim"):
                    runner.run_campaign(
                        plan_path, allow_bounded_active=True, operations=second.ops())
                self.assertEqual(second.calls, [])
            finally:
                release_first.set()
            thread.join(timeout=15)

        self.assertFalse(thread.is_alive())
        self.assertNotIn("error", outcome, outcome.get("error"))
        self.assertEqual(outcome["result"]["result"], "PASS")
        campaign = plan_path.parent
        claim_path = campaign / ".execution-claim.json"
        self.assertTrue(claim_path.is_file())
        claim = json.loads(claim_path.read_text(encoding="utf-8"))
        self.assertEqual(claim["preregistration_sha256"], hashlib.sha256(
            plan_path.read_bytes()).hexdigest().upper())
        run = json.loads((campaign / "run-order.json").read_text(encoding="utf-8"))
        self.assertEqual(run["execution_claim_sha256"], hashlib.sha256(
            claim_path.read_bytes()).hexdigest().upper())

    def test_exclusive_claim_creation_has_one_winner_when_callers_race(self) -> None:
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        plan_path, plan = _plan(Path(temp.name))
        plan_sha = hashlib.sha256(plan_path.read_bytes()).hexdigest().upper()
        barrier = threading.Barrier(12)
        lock = threading.Lock()
        outcomes: list[str] = []

        def compete() -> None:
            barrier.wait(timeout=5)
            try:
                runner._claim_campaign(plan_path.parent, plan_path, plan, plan_sha)
                result = "claimed"
            except FileExistsError:
                result = "rejected"
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=compete, daemon=True) for _ in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(outcomes.count("claimed"), 1)
        self.assertEqual(outcomes.count("rejected"), 11)
        claim = json.loads((plan_path.parent / ".execution-claim.json").read_text())
        self.assertEqual(claim["preregistration_sha256"], plan_sha)

    def test_failure_stops_at_first_row_and_restores_b_and_c(self) -> None:
        operations = FakeOperations(fail_sequence=2, restore_failure="B",
                                    safe_off_failure="B")
        result, campaign = self._run(operations)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["first_failed_sequence"], 2)
        self.assertEqual(result["capture_retry_count"], 0)
        self.assertEqual(operations.capture_count, 2)
        self.assertEqual(operations.pre_capture_checkpoint_results, ["RUNNING", "RUNNING"])
        self.assertEqual([call for call in operations.calls if call[0] == "capture"],
                         [("capture", 1), ("capture", 2)])
        self.assertEqual([call[1] for call in operations.calls if call[0] == "restore"],
                         ["B", "C"])
        self.assertEqual([call[1] for call in operations.calls if call[0] == "safe-off"],
                         ["A", "B", "C"])
        self.assertEqual([call[1] for call in operations.calls if call[0] == "final-status"],
                         ["A", "B", "C"])
        self.assertTrue((campaign / "run-order.json").is_file())
        self.assertTrue((campaign / "installation.json").is_file())
        self.assertTrue((campaign / "restoration.json").is_file())
        restoration_path = campaign / "restoration.json"
        restoration = json.loads(restoration_path.read_text())
        self.assertEqual(restoration["restored_profiles"]["B"]["result"], "FAIL")
        self.assertEqual(restoration["restored_profiles"]["C"]["result"], "PASS")
        failure_path = campaign / "captures/capture-02-arm-only.raw32.failure.json"
        self.assertTrue(failure_path.is_file())
        self.assertEqual(json.loads(failure_path.read_text())["result"], "FAIL")
        run = json.loads((campaign / "run-order.json").read_text())
        enumeration = run["fresh_enumeration"]
        self.assertEqual(enumeration["unopened_unmatched_candidates"], [{
            "port": "COM28", "opened": False, "status": "unmatched; left unopened"}])
        self.assertNotIn("identity_sha256", enumeration["unopened_unmatched_candidates"][0])
        self.assertTrue(all("description" not in item for item in enumeration["candidates"]))

    def test_changed_com_locators_are_resolved_by_fingerprint(self) -> None:
        operations = FakeOperations(remap_ports=True)
        result, campaign = self._run(operations)
        self.assertEqual(result["result"], "PASS")
        run = json.loads((campaign / "run-order.json").read_text())
        self.assertEqual(run["ports"], {"A": "COM31", "B": "COM34", "C": "COM32"})
        self.assertEqual(run["usb_identity_sha256_by_alias"], {
            "A": "A" * 64, "B": "B" * 64, "C": "C" * 64})
        self.assertEqual(run["fresh_enumeration"]["unopened_unmatched_candidates"], [{
            "port": "COM99", "opened": False, "status": "unmatched; left unopened"}])
        restoration_path = campaign / "restoration.json"
        restoration = json.loads(restoration_path.read_text())
        self.assertEqual(restoration["restored_profiles"]["B"]["result"], "PASS")
        self.assertEqual(restoration["restored_profiles"]["C"]["result"], "PASS")
        plan_path = campaign / "preregistration.json"
        plan = json.loads(plan_path.read_text())
        self.assertEqual(analyzer._validate_restoration_receipt(
            run, plan, hashlib.sha256(plan_path.read_bytes()).hexdigest().upper())["result"],
            "PASS")
        restoration["final_status"]["A"]["usb_identity_sha256"] = "Z" * 64
        restoration_path.write_text(json.dumps(restoration), encoding="utf-8")
        run["restoration_receipt_sha256"] = hashlib.sha256(
            restoration_path.read_bytes()).hexdigest().upper()
        with self.assertRaisesRegex(ValueError, "identity-bound"):
            analyzer._validate_restoration_receipt(
                run, plan, hashlib.sha256(plan_path.read_bytes()).hexdigest().upper())

    def test_terminal_restoration_checkpoint_failure_cannot_report_pass(self) -> None:
        operations = FakeOperations()
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        plan_path, _plan_value = _plan(Path(temp.name))
        original_checkpoint = runner._checkpoint
        failed_once = {"value": False}

        def fail_terminal_pass_once(path: Path, value: dict) -> None:
            if (path.name == "restoration.json" and value.get("result") == "PASS" and
                    not failed_once["value"]):
                failed_once["value"] = True
                raise OSError("mock terminal restoration checkpoint failure")
            original_checkpoint(path, value)

        with (patch.object(runner, "validate_plan"),
              patch.object(runner, "_age_check"),
              patch.object(runner, "_checkpoint", side_effect=fail_terminal_pass_once)):
            run = runner.run_campaign(
                plan_path, allow_bounded_active=True, operations=operations.ops())
        campaign = plan_path.parent
        restoration = json.loads((campaign / "restoration.json").read_text())
        self.assertEqual(run["result"], "FAIL")
        self.assertEqual(run["restoration_result"], "FAIL")
        self.assertTrue(run["restoration_receipt_written"])
        self.assertEqual(restoration["result"], "FAIL")
        self.assertEqual(restoration["checkpoint_errors"][-1]["phase"],
                         "terminal-restoration")
        self.assertEqual(run["restoration_receipt_sha256"],
                         hashlib.sha256((campaign / "restoration.json").read_bytes())
                         .hexdigest().upper())
        plan = json.loads(plan_path.read_text())
        validation = analyzer._validate_restoration_receipt(
            run, plan, hashlib.sha256(plan_path.read_bytes()).hexdigest().upper())
        self.assertEqual(validation["result"], "FAIL")

    def test_keyboard_interrupt_stops_schedule_but_runs_all_cleanup(self) -> None:
        operations = FakeOperations(interrupt_sequence=1)
        result, campaign = self._run(operations)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["first_failed_sequence"], 1)
        self.assertEqual(operations.capture_count, 1)
        self.assertEqual([call[1] for call in operations.calls if call[0] == "restore"],
                         ["B", "C"])
        self.assertEqual([call[1] for call in operations.calls if call[0] == "final-status"],
                         ["A", "B", "C"])
        restoration = json.loads((campaign / "restoration.json").read_text())
        self.assertTrue(restoration["all_devices_radio_off_verified"])

    def test_identity_failure_leaves_durable_receipt_and_opens_no_device(self) -> None:
        operations = FakeOperations(fingerprint_failure="B")
        result, campaign = self._run(operations)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(operations.capture_count, 0)
        self.assertFalse(any(call[0] in {"initial", "install", "capture", "safe-off", "restore"}
                             for call in operations.calls))
        self.assertTrue((campaign / "run-order.json").is_file())
        self.assertTrue((campaign / "restoration.json").is_file())
        receipt = json.loads((campaign / "run-order.json").read_text())
        self.assertIn("fingerprint mismatch", receipt["failure"]["message"])
        self.assertEqual(receipt["all_devices_radio_off_verified"], False)
        self.assertTrue((campaign / ".execution-claim.json").is_file())


class TX021CampaignDispositionTests(unittest.TestCase):
    def test_execution_failure_cannot_aggregate_sample_pass(self) -> None:
        self.assertEqual(
            analyzer._aggregate_campaign_result("PASS", "FAIL", "PASS"), "FAIL")
        self.assertEqual(
            analyzer._aggregate_campaign_result("INCONCLUSIVE", "FAIL", "PASS"),
            "FAIL")

    def test_incomplete_sample_domain_remains_inconclusive_after_clean_run(self) -> None:
        self.assertEqual(
            analyzer._aggregate_campaign_result("INCONCLUSIVE", "PASS", "PASS"),
            "INCONCLUSIVE")
        self.assertEqual(
            analyzer._aggregate_campaign_result("PASS", "PASS", "NOT-RUN"),
            "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
