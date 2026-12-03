from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import preregister_tx022_matched_receivers as prereg  # noqa: E402
import run_tx022_matched_receivers as runner  # noqa: E402


PREFLIGHT = ROOT / "evidence/physical/tx021-source-state-20261201/preflight-20261201T1119Z"
IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}


class FakeOperations:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.capture_count = 0

    def ops(self):
        from run_tx021_source_attribution import CampaignOperations
        return CampaignOperations(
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

    def enumerate_candidates(self):
        self.calls.append(("enumerate",))
        return [
            {"port": "COM31", "identity_sha256": IDENTITIES["A"]},
            {"port": "COM34", "identity_sha256": IDENTITIES["B"]},
            {"port": "COM32", "identity_sha256": IDENTITIES["C"]},
            {"port": "COM99", "identity_sha256": "D" * 64, "description": "unmatched"},
        ]

    def fingerprint(self, _plan, alias):
        self.calls.append(("fingerprint", alias))

    def initial_status(self, _plan, alias):
        self.calls.append(("initial", alias))
        return {"result": "PASS", "radio_off_verified": True}

    def install_target(self, _plan, alias):
        self.calls.append(("install", alias))
        return {"result": "PASS", "readback_sha256": "D" * 64}

    def verify_target(self, _plan, alias):
        self.calls.append(("target-status", alias))
        return {"result": "PASS", "radio_off_verified": True}

    def capture(self, _plan, row, output):
        self.capture_count += 1
        self.calls.append(("capture", row["sequence"], row["receiver_alias"], row["condition"]))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(bytes(8192))
        Path(f"{output}.capture.json").write_text(
            json.dumps({"result": "PASS"}), encoding="utf-8")
        return {"result": "PASS", "overall_condition_result": "PASS"}

    def safe_off(self, _plan, alias):
        self.calls.append(("safe-off", alias))
        return {"result": "PASS", "radio_off_verified": True}

    def restore(self, plan, alias):
        self.calls.append(("restore", alias))
        artifact = plan["artifacts"][f"restore_{alias}"]
        return {
            "result": "PASS", "radio_off_verified": True,
            "flash_readback": {
                "readback_sha256": artifact["image_sha256"],
                "readback_bytes": artifact["bytes"],
            },
        }

    def verify_restored(self, _plan, alias):
        self.calls.append(("final-status", alias))
        return {"result": "PASS", "radio_off_verified": True,
                "usb_identity_sha256": IDENTITIES[alias]}


def _mock_plan(temp_root: Path) -> Path:
    campaign = temp_root / "campaign"
    campaign.mkdir()
    output = lambda name: (campaign / name).relative_to(ROOT).as_posix()
    conditions = prereg.tx021.CONDITIONS
    rows = []
    sequence = 0
    for block in range(1, 5):
        for alias in ("A", "C"):
            order = conditions
            for position, condition in enumerate(order, start=1):
                sequence += 1
                rows.append({
                    "sequence": sequence,
                    "block": block,
                    "permutation": list(order),
                    "position_in_block": position,
                    "condition_position_in_receiver_block": position,
                    "receiver_order_position": 1 if alias == "A" else 2,
                    "receiver_alias": alias,
                    "receiver_identity_sha256": IDENTITIES[alias],
                    "source_identity_sha256": IDENTITIES["B"],
                    "condition": condition,
                    "prefill": "5AA",
                    "nonce": f"{sequence:08X}",
                    "payload": f"captures/capture-{sequence:02d}-{alias}-{condition}.raw32",
                    "channel": 1,
                    "sample_count": 2048,
                    "sample_rate_hz_user_supplied": 40_000_000,
                    "source_alias": "B",
                })
    artifacts = {
        f"{kind}_{alias}": {"image_file": f"{kind}-{alias}.bin",
                             "image_sha256": alias * 64, "bytes": 4}
        for kind in ("target", "restore") for alias in "ABC"
    }
    plan = {
        "schema": prereg.SCHEMA,
        "result": "NOT-RUN",
        "mission": "SDR8266-RX-002",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preflight_collection": {"created_utc": datetime.now(timezone.utc).isoformat()},
        "device_scope": {
            "selected_ports": {"A": "COM21", "B": "COM24", "C": "COM12"},
            "usb_identity_sha256_by_alias": IDENTITIES,
        },
        "installation_order": ["A", "C", "B"],
        "restoration": {
            "restore_aliases": ["A", "B", "C"],
            "install_target_aliases": ["A", "C", "B"],
        },
        "outputs": {
            "root": campaign.relative_to(ROOT).as_posix(),
            "preregistration": output("preregistration.json"),
            "installation": output("installation.json"),
            "run_order": output("run-order.json"),
            "analysis": output("analysis.json"),
            "verification": output("independent-verification.json"),
            "restoration": output("restoration.json"),
        },
        "artifacts": artifacts,
        "schedule": rows,
    }
    path = campaign / "preregistration.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


class TX022MatchedReceiverTests(unittest.TestCase):
    def test_seeded_schedule_is_balanced_by_receiver_condition_position_and_active_order(self) -> None:
        rows = prereg.expected_schedule("1234ABCDEF567890", IDENTITIES)
        prereg.validate_schedule(rows)
        self.assertEqual(len(rows), 24)
        self.assertEqual(len({row["nonce"] for row in rows}), 24)
        self.assertEqual(len({row["payload"] for row in rows}), 24)
        self.assertEqual([rows[index * 6]["receiver_alias"] for index in range(4)].count("A"), 2)
        self.assertEqual([rows[index * 6]["receiver_alias"] for index in range(4)].count("C"), 2)
        for alias in "AC":
            members = [row for row in rows if row["receiver_alias"] == alias]
            self.assertEqual(len(members), 12)
            self.assertEqual({row["receiver_identity_sha256"] for row in members},
                             {IDENTITIES[alias]})
            for condition in prereg.tx021.CONDITIONS:
                self.assertEqual(sum(row["condition"] == condition for row in members), 4)
                self.assertEqual(
                    {row["condition_position_in_receiver_block"] for row in members
                     if row["condition"] == condition}, {1, 2, 3})
            for control in ("source-off", "arm-only"):
                before = after = 0
                for block in range(1, 5):
                    block_rows = sorted(
                        (row for row in members if row["block"] == block),
                        key=lambda row: row["condition_position_in_receiver_block"])
                    positions = {row["condition"]: row["condition_position_in_receiver_block"]
                                 for row in block_rows}
                    if positions["bounded-active"] < positions[control]:
                        before += 1
                    else:
                        after += 1
                self.assertEqual((before, after), (2, 2))

    def test_geometry_identity_override_allows_only_documented_b_c_exchange(self) -> None:
        archived = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        self.assertEqual(
            prereg._geometry_identity_reassignment_policy(
                {"A": archived["A"], "B": archived["C"], "C": archived["B"]}, archived),
            "operator-position-replug-b-c-endpoint-exchange")
        with self.assertRaisesRegex(ValueError, "only allows the documented B/C endpoint exchange"):
            prereg._geometry_identity_reassignment_policy(
                {"A": archived["B"], "B": archived["A"], "C": archived["C"]}, archived)

    def test_plan_pins_all_six_images_and_full_source_closure(self) -> None:
        plan = prereg.build_plan(
            PREFLIGHT, seed_hex="1234ABCDEF567890",
            now_utc=datetime(2026, 12, 1, 11, 25, tzinfo=timezone.utc))
        self.assertEqual(plan["design"]["fixed_threshold"], 0.16)
        self.assertEqual(plan["design"]["rows"], 24)
        self.assertEqual(plan["design"]["active_windows"], 8)
        self.assertEqual(plan["design"]["maximum_commanded_active_duration_ms_total"], 240)
        self.assertEqual(set(plan["artifacts"]), {
            "target_A", "target_B", "target_C", "restore_A", "restore_B", "restore_C"})
        self.assertEqual(plan["artifacts"]["target_A"]["image_sha256"],
                         plan["artifacts"]["target_C"]["image_sha256"])
        self.assertEqual(plan["artifacts"]["restore_A"]["image_sha256"],
                         "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE")
        self.assertEqual(plan["installation_order"], ["A", "C", "B"])
        self.assertEqual(plan["restoration"]["restore_aliases"], list("ABC"))
        for relative in prereg.SOURCE_FILES:
            self.assertIn(relative, plan["implementation_file_sha256"])
        self.assertIn("not a verified RF-off", " ".join(plan["interpretation_limits"]))

    def test_geometry_transfer_plan_binds_confirmed_layout_and_setup_hash(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            setup_path = Path(temp) / "setup-observation.json"
            preflight_copy = Path(temp) / "preflight-replugged"
            shutil.copytree(PREFLIGHT, preflight_copy)
            collection_path = preflight_copy / "collection.json"
            collection = json.loads(collection_path.read_text(encoding="utf-8"))
            identities = collection["usb_identity_sha256_by_alias"]
            identities["B"], identities["C"] = identities["C"], identities["B"]
            for alias in "ABC":
                receipt_path = preflight_copy / collection["receipts"][alias]
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                receipt["usb_identity_sha256"] = identities[alias]
                receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            collection_path.write_text(json.dumps(collection), encoding="utf-8")
            layout = {
                "position_map": {"left": "A", "middle": "B", "right": "C"},
                "antenna_center_spacing_cm": 31,
                "pcb_edge_gap_cm": 29,
                "antenna_traces_same_direction": True,
                "boards_face_down": True,
                "ceiling": "artexed gypsum board",
                "curtain_rail": {
                    "material": "steel tube",
                    "distance_cm": 20,
                    "distance_reference": "below board row",
                },
            }
            setup = {
                "schema": prereg.GEOMETRY_SETUP_SCHEMA,
                "status": "CONFIRMED_LAYOUT_WITH_UNKNOWN_CABLE_DETAILS",
                "layout": layout,
                "identity_assignment": {
                    "method": "operator unplugged and reconnected the boards left-to-right, then assigned A/B/C by position",
                    "aliases_by_position": {"left": "A", "middle": "B", "right": "C"},
                    "usb_endpoint_hash_scope": "host USB endpoint path, not a unique bridge or ESP8266 board",
                },
                "cable_handling": {
                    "high_current_cable": "user-reported close and parallel; exact path unknown",
                    "usb_cables": "long leads; exact paths unknown",
                    "hold_as_found": True,
                    "stop_if_route_or_load_changes": True,
                },
            }
            setup_path.write_text(json.dumps(setup), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "fingerprints do not match"):
                prereg.tx021.build_plan(
                    preflight_copy, seed_hex="1234ABCDEF567891",
                    now_utc=datetime(2026, 12, 1, 11, 25, tzinfo=timezone.utc))
            plan = prereg.build_plan(
                preflight_copy, seed_hex="1234ABCDEF567891",
                now_utc=datetime(2026, 12, 1, 11, 25, tzinfo=timezone.utc),
                station_observation_path=setup_path)
            self.assertEqual(plan["geometry_transfer"]["layout"], layout)
            self.assertEqual(plan["geometry_transfer"]["station_observation_sha256"],
                             prereg.tx021._sha256(setup_path))
            self.assertIn("tx022-geometry-transfer-20261203", plan["outputs"]["root"])
            self.assertEqual(plan["design"]["fixed_threshold"], 0.16)
            self.assertEqual(plan["design"]["rows"], 24)
            self.assertEqual(plan["design"]["active_windows"], 8)
            self.assertEqual(plan["identity_baseline"]["reassignment_override"],
                             "operator-position-replug-b-c-endpoint-exchange")
            self.assertEqual(plan["geometry_transfer"]["current_preflight_usb_endpoint_hashes"],
                             identities)
            plan_path = ROOT / plan["outputs"]["preregistration"]
            output_root = ROOT / plan["outputs"]["root"]
            try:
                prereg.write_plan(plan)
                prereg.validate_plan(plan_path, plan)
                setup["cable_handling"]["high_current_cable"] = "changed after freeze"
                setup_path.write_text(json.dumps(setup), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "pinned preflight, artifacts, schedule or source closure"):
                    prereg.validate_plan(plan_path, plan)
            finally:
                if output_root.exists():
                    shutil.rmtree(output_root)

    def test_plan_freeze_rejects_preflight_older_than_thirty_minutes(self) -> None:
        with self.assertRaisesRegex(ValueError, "older than 30 minutes"):
            prereg.build_plan(
                PREFLIGHT, seed_hex="1234ABCDEF567890",
                now_utc=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc))

    def test_frozen_plan_rebuilds_and_schedule_tampering_is_rejected(self) -> None:
        plan = prereg.build_plan(
            PREFLIGHT, seed_hex="F00DBAAD12345678",
            now_utc=datetime(2026, 12, 1, 11, 25, tzinfo=timezone.utc))
        path = ROOT / plan["outputs"]["preregistration"]
        root = ROOT / plan["outputs"]["root"]
        try:
            prereg.write_plan(plan)
            prereg.validate_plan(path, plan)
            altered = json.loads(path.read_text(encoding="utf-8"))
            altered["schedule"][0]["condition"] = "bounded-active"
            path.write_text(json.dumps(altered), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "differs from its pinned"):
                prereg.validate_plan(path, altered)
        finally:
            if root.exists():
                shutil.rmtree(root)

    def test_execution_claim_is_bound_to_exact_plan_and_run_receipt(self) -> None:
        import analyze_tx022_matched_receivers as analyzer

        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            plan_path = _mock_plan(Path(temp))
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            plan_sha = prereg.tx021._sha256(plan_path)
            claim_path = plan_path.parent / ".execution-claim.json"
            claim = {
                "schema": "sdr8266-physical-campaign-exclusive-claim/1",
                "mission": plan["mission"],
                "preregistration_file": plan["outputs"]["preregistration"],
                "preregistration_sha256": plan_sha,
            }
            claim_path.write_text(json.dumps(claim), encoding="utf-8")
            run = {
                "execution_claim_file": claim_path.relative_to(ROOT).as_posix(),
                "execution_claim_sha256": prereg.tx021._sha256(claim_path),
            }
            self.assertEqual(analyzer._validate_execution_claim(run, plan, plan_sha)["result"],
                             "PASS")
            claim["preregistration_sha256"] = "0" * 64
            claim_path.write_text(json.dumps(claim), encoding="utf-8")
            run["execution_claim_sha256"] = prereg.tx021._sha256(claim_path)
            with self.assertRaisesRegex(ValueError, "exact frozen plan"):
                analyzer._validate_execution_claim(run, plan, plan_sha)

    def test_12_row_receiver_disposition_uses_tx022_completion_count(self) -> None:
        import analyze_tx022_matched_receivers as analyzer

        base = {
            "integrity_invalid_rows": [],
            "integrity_not_run_rows": [],
            "source_state_failed_rows": [],
            "source_state_not_run_rows": [],
            "integrity_valid_row_count": 12,
            "analysis_eligible_row_count": 12,
            "complete_block_count": 4,
            "analysis_eligible_metrics": [
                {"condition": condition}
                for condition in prereg.tx021.CONDITIONS for _ in range(4)],
            "primary_detector": {"counterexamples": [], "classification_counts": {}},
        }
        self.assertEqual(analyzer._receiver_disposition(dict(base), alias="A")["result"], "PASS")
        failed = dict(base)
        failed["primary_detector"] = {"counterexamples": [{"sequence": 1}],
                                       "classification_counts": {}}
        self.assertEqual(analyzer._receiver_disposition(failed, alias="A")["result"], "FAIL")
        missing = dict(base)
        missing["integrity_valid_row_count"] = 11
        self.assertEqual(analyzer._receiver_disposition(missing, alias="C")["result"],
                         "INCONCLUSIVE")

    def test_paired_comparison_is_supplemental_and_detects_threshold_class_mismatch(self) -> None:
        import analyze_tx022_matched_receivers as analyzer

        receivers = {}
        for alias in "AC":
            metrics = []
            for block in range(1, 5):
                for condition, q in (("source-off", .01), ("arm-only", .02),
                                     ("bounded-active", .6)):
                    metrics.append({"block": block, "condition": condition, "q_rms": q})
            receivers[alias] = {"analysis_eligible_metrics": metrics}
        self.assertEqual(analyzer._paired_comparison(receivers)["result"], "PASS")
        receivers["C"]["analysis_eligible_metrics"][1]["q_rms"] = .2
        mismatch = analyzer._paired_comparison(receivers)
        self.assertEqual(mismatch["result"], "FAIL")
        self.assertEqual(len(mismatch["classification_mismatches"]), 1)

    def test_paired_comparison_does_not_change_combined_receiver_disposition(self) -> None:
        import analyze_tx022_matched_receivers as analyzer

        receivers = {"A": {"result": "PASS"}, "C": {"result": "PASS"}}
        self.assertEqual(analyzer._sample_domain_disposition(receivers), "PASS")
        receivers["A"]["result"] = "FAIL"
        self.assertEqual(analyzer._sample_domain_disposition(receivers), "FAIL")
        receivers["A"]["result"] = "INCONCLUSIVE"
        self.assertEqual(analyzer._sample_domain_disposition(receivers), "INCONCLUSIVE")

    def test_independent_raw32_reference_sign_extends_both_ten_bit_fields(self) -> None:
        import struct
        from sdr8266.tx021_reference import analyze_raw32_bytes

        # A=-512 and B=+511 exercise both sides of the signed ten-bit range.
        word = 0x200 | (0x1FF << 10)
        payload = struct.pack("<I", word) * 2048
        metrics = analyze_raw32_bytes(payload)
        expected = ((512 ** 2 + 511 ** 2) / 512 ** 2) ** 0.5
        self.assertEqual(metrics["sample_count"], 2048)
        self.assertAlmostEqual(metrics["q_rms"], expected, places=15)
        self.assertEqual(metrics["payload_bytes"], 8192)

    def test_independent_verifier_recomputes_and_checks_both_gate_labels(self) -> None:
        import verify_tx022_matched_receivers as verifier

        expected = {1, 2}
        valid = [{"sequence": 1}, {"sequence": 2}]
        self.assertEqual(verifier._integrity_result(expected, valid, []), "PASS")
        self.assertEqual(verifier._integrity_result(expected, valid[:1], []), "INCONCLUSIVE")
        self.assertEqual(verifier._integrity_result(
            expected, valid[:1], [{"sequence": 2, "error": "payload mismatch"}]), "FAIL")
        self.assertEqual(verifier._source_result(expected, {1: "PASS", 2: "PASS"}), "PASS")
        self.assertEqual(verifier._source_result(expected, {1: "PASS", 2: "NOT-RUN"}),
                         "INCONCLUSIVE")

        report = {
            "acquisition_integrity_by_receiver": {"A": "PASS"},
            "source_state_validation_by_receiver": {"A": "PASS"},
            "receivers": {"A": {"acquisition_integrity": "PASS",
                                  "source_state_validation": "PASS"}},
        }
        self.assertTrue(verifier._report_gate_labels_match(report, "A", "PASS", "PASS"))
        report["receivers"]["A"]["acquisition_integrity"] = "FAIL"
        self.assertFalse(verifier._report_gate_labels_match(report, "A", "PASS", "PASS"))
        report["receivers"]["A"]["acquisition_integrity"] = "PASS"
        report["source_state_validation_by_receiver"]["A"] = "INCONCLUSIVE"
        self.assertFalse(verifier._report_gate_labels_match(report, "A", "PASS", "PASS"))

    def test_runner_requires_explicit_opt_in_before_reading_a_plan_or_opening_hardware(self) -> None:
        operations = FakeOperations()
        with self.assertRaisesRegex(PermissionError, "--allow-bounded-active"):
            runner.run_campaign(Path("missing-plan.json"), operations=operations.ops())
        self.assertEqual(operations.calls, [])

    def test_mocked_run_installs_and_restores_all_exact_roles_with_new_schema(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            path = _mock_plan(Path(temp))
            operations = FakeOperations()
            with patch.object(runner, "validate_plan"), patch.object(
                    runner.engine, "_age_check"):
                result = runner.run_campaign(
                    path, allow_bounded_active=True, operations=operations.ops())
            self.assertEqual(result["schema"], prereg.RUN_SCHEMA)
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(result["completed_sequence_count"], 24)
            self.assertEqual(operations.capture_count, 24)
            self.assertEqual([call[1] for call in operations.calls if call[0] == "install"],
                             ["A", "C", "B"])
            self.assertEqual([call[1] for call in operations.calls if call[0] == "restore"],
                             ["A", "B", "C"])
            run = json.loads(Path(ROOT / result["restoration_file"]).parent.joinpath(
                "run-order.json").read_text(encoding="utf-8"))
            self.assertEqual(run["fresh_enumeration"]["unopened_unmatched_candidates"], [{
                "port": "COM99", "opened": False,
                "status": "unmatched; left unopened"}])
            claim_path = ROOT / run["execution_claim_file"]
            self.assertTrue(claim_path.is_file())
            self.assertEqual(run["execution_claim_sha256"],
                             prereg.tx021._sha256(claim_path))
            self.assertTrue(run["all_devices_radio_off_verified"])


if __name__ == "__main__":
    unittest.main()
