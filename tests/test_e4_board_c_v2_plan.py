"""Offline guards for the explicitly non-executable Board C replication draft."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.e4_board_c_v2_plan import (
    DEFAULT_PLAN,
    DEFAULT_TEMPLATES,
    E4BoardCPlanError,
    e4_board_c_v2_dry_run,
    load_board_c_v2_draft_plan,
)


def _load_plan() -> dict:
    return json.loads(DEFAULT_PLAN.read_text(encoding="utf-8"))


def _write_plan(path: Path, plan: dict, *, refresh_schedule_hash: bool = True) -> None:
    value = copy.deepcopy(plan)
    if refresh_schedule_hash:
        compact = json.dumps(value["schedule"], separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        value["schedule_sha256"] = hashlib.sha256(compact).hexdigest()
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class E4BoardCV2PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.plan = _load_plan()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _mutated_plan_path(self, mutate, *, refresh_schedule_hash: bool = True) -> Path:
        value = copy.deepcopy(self.plan)
        mutate(value)
        path = self.root / "mutated-plan.json"
        _write_plan(path, value, refresh_schedule_hash=refresh_schedule_hash)
        return path

    def test_checked_in_draft_and_template_binding_validate(self) -> None:
        plan, digest = load_board_c_v2_draft_plan(DEFAULT_PLAN, DEFAULT_TEMPLATES)
        self.assertEqual(len(plan["schedule"]), 36)
        self.assertEqual(digest, hashlib.sha256(
            DEFAULT_PLAN.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest())
        geometry = plan["fixed_protocol"]["geometry"]
        self.assertEqual(geometry["antenna_center_spacing_cm"], 31)
        self.assertEqual(geometry["pcb_edge_gap_cm"], 29)
        aligned = plan["secondary_reporting"]["aligned_e4_cf32_energy_coupling"]
        self.assertEqual(aligned["status"],
                         "secondary outcome; Board A discovery is EXPLORATORY_POSTHOC")
        self.assertIn("CF32[4n]", aligned["observable_pairing"])
        lag = plan["secondary_reporting"]["fixed_lag_specificity"]
        self.assertEqual(lag["iq_output_offsets"], [0, 1, 2, 3, 4, 16, 64, 256])
        self.assertIn("compute no p-values", lag["summary"])
        seed_policy = plan["randomization"]["seed_provenance"]
        self.assertEqual(
            seed_policy["seed_domain"],
            "uniform nonzero uint32 in 1..2^32-1; xorshift32 seed zero is invalid",
        )
        self.assertIn("exactly four bytes", seed_policy["physical_execution_requirement"])
        self.assertIn("unsigned big-endian uint32", seed_policy["physical_execution_requirement"])
        self.assertIn("reject and record each zero draw", seed_policy["physical_execution_requirement"])
        self.assertIn("do not use modulo reduction", seed_policy["physical_execution_requirement"])

    def test_rehashed_but_rescheduled_draft_cannot_change_registered_order(self) -> None:
        def swap_profile_zero_order(value: dict) -> None:
            schedule = value["schedule"]
            first_start = next(
                index for index, row in enumerate(schedule)
                if row["block"] == 1 and row["profile"] == 0
            )
            second_start = next(
                index for index, row in enumerate(schedule)
                if row["block"] == 2 and row["profile"] == 0
            )
            first_pair = schedule[first_start:first_start + 2]
            second_pair = schedule[second_start:second_start + 2]
            first_by_role = {row["role"]: row for row in first_pair}
            second_by_role = {row["role"]: row for row in second_pair}
            schedule[first_start:first_start + 2] = [
                first_by_role["active"], first_by_role["off"],
            ]
            schedule[second_start:second_start + 2] = [
                second_by_role["off"], second_by_role["active"],
            ]
            for row in schedule[first_start:first_start + 2]:
                row["active_first"] = True
            for row in schedule[second_start:second_start + 2]:
                row["active_first"] = False
            for sequence, row in enumerate(schedule, start=1):
                row["sequence"] = sequence

        path = self._mutated_plan_path(swap_profile_zero_order)
        with self.assertRaisesRegex(E4BoardCPlanError, "frozen preregistration identity"):
            load_board_c_v2_draft_plan(path, DEFAULT_TEMPLATES)
        oracle = subprocess.run(
            [sys.executable, str(ROOT / "tests" / "e4_board_c_v2_plan_oracle.py"), str(path)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(oracle.returncode, 2)
        self.assertIn("frozen preregistration identity", oracle.stderr)

    def test_dry_run_is_role_aware_non_writing_and_reports_baud_transitions(self) -> None:
        output = self.root / "not-created" / "capture"
        result = e4_board_c_v2_dry_run(
            synthesis_root=self.root,
            output_dir="not-created/capture",
            ports_by_board={"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
        )
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["roles_by_board"], {
            "Board A": "idle", "Board B": "source", "Board C": "receiver",
        })
        self.assertEqual(result["planned_flash_write_boards"], ["Board B", "Board C"])
        self.assertTrue(result["board_a_flash_write_prohibited"])
        self.assertEqual(result["row_count"], 36)
        self.assertEqual(result["serial_baud_by_phase"]["original_preflight"]["Board C"], 460800)
        self.assertEqual(result["serial_baud_by_phase"]["session_capture"]["Board C"], 115200)
        self.assertEqual(result["serial_baud_by_phase"]["restored_postrun"]["Board C"], 460800)
        self.assertFalse(result["physical_execution_permitted"])
        self.assertFalse(result["serial_accessed"])
        self.assertFalse(result["hardware_accessed"])
        self.assertFalse(result["radio_emission"])
        self.assertFalse(output.exists())

    def test_role_profile_geometry_protocol_and_template_mutations_reject(self) -> None:
        mutations = [
            lambda p: p["roles"].update(receiver_board="Board A"),
            lambda p: p["role_profiles"]["Board C"]["session"].update(app_image_sha256="0" * 64),
            lambda p: p["role_profiles"]["Board C"]["original"].update(serial_baud=115200),
            lambda p: p["fixed_protocol"]["geometry"].update(antenna_center_spacing_cm=30),
            lambda p: p["fixed_protocol"]["geometry"].update(antenna_center_spacing_cm=31.0),
            lambda p: p["fixed_protocol"].update(source="unregistered TX settings"),
            lambda p: p["randomization"]["seed_provenance"].update(
                status="RANDOM_DRAW_VERIFIED"
            ),
            lambda p: p["draft_enforcement"].update(physical_execution_permitted_from_this_artifact=True),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                with self.assertRaises(E4BoardCPlanError):
                    load_board_c_v2_draft_plan(self._mutated_plan_path(mutate), DEFAULT_TEMPLATES)

    def test_schedule_hash_and_type_mutations_reject(self) -> None:
        mutations = [
            (lambda p: p["schedule"][0].update(sequence=True), True),
            (lambda p: p["schedule"][0].update(pair_index_in_block=99), True),
            (lambda p: p["schedule"][1].update(pair_index_in_block=2), True),
            (lambda p: p["schedule"][0].update(profile=0.0), True),
            (lambda p: p["schedule"][0].update(block=1.0), True),
            (lambda p: p["design"]["profile_order_by_block"][0].update(profile_order=[0.0, 1.0, 2.0]), True),
            (lambda p: p["design"]["profile_order_by_block"][1].update(block=1), True),
            (lambda p: p["design"]["profile_order_by_block"].pop(), True),
            (lambda p: p["schedule"][6].update(block=1), True),
            (lambda p: p["schedule"][1].update(active_first=True), True),
            (lambda p: p["schedule"][0].update(expected_frame_hex="55d301a5f5"), True),
            (lambda p: p["schedule"][0].update(profile=1), False),
        ]
        for mutate, refresh_hash in mutations:
            with self.subTest(mutate=mutate):
                path = self._mutated_plan_path(mutate, refresh_schedule_hash=refresh_hash)
                with self.assertRaises(E4BoardCPlanError):
                    load_board_c_v2_draft_plan(path, DEFAULT_TEMPLATES)

    def test_duplicate_keys_and_nonfinite_numbers_reject(self) -> None:
        duplicate = self.root / "duplicate.json"
        duplicate.write_text('{"schema":"bad","schema":"bad"}\n', encoding="utf-8")
        with self.assertRaises(E4BoardCPlanError):
            load_board_c_v2_draft_plan(duplicate, DEFAULT_TEMPLATES)

        nonfinite = self.root / "nonfinite.json"
        payload = DEFAULT_PLAN.read_text(encoding="utf-8").replace('"seed": 20261204', '"seed": NaN', 1)
        nonfinite.write_text(payload, encoding="utf-8")
        with self.assertRaises(E4BoardCPlanError):
            load_board_c_v2_draft_plan(nonfinite, DEFAULT_TEMPLATES)

    def test_invalid_ports_and_paths_fail_closed(self) -> None:
        valid = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
        invalid_maps = [
            {"Board A": "COM21", "Board B": "COM12"},
            {**valid, "Board D": "COM30"},
            {"Board A": "COM21", "Board B": "com21", "Board C": "COM24"},
            {"Board A": "COM21", "Board B": None, "Board C": "COM24"},
            {"Board A": "COM21", "Board B": 12, "Board C": "COM24"},
            {"Board A": "COM21", "Board B": "   ", "Board C": "COM24"},
        ]
        for ports in invalid_maps:
            with self.subTest(ports=ports):
                with self.assertRaises(E4BoardCPlanError):
                    e4_board_c_v2_dry_run(
                        synthesis_root=self.root,
                        output_dir="safe/output",
                        ports_by_board=ports,
                    )

        outside = self.root.parent / (self.root.name + "-outside")
        for output in ("../escape", outside, ".", "   "):
            with self.subTest(output=output):
                with self.assertRaises(E4BoardCPlanError):
                    e4_board_c_v2_dry_run(
                        synthesis_root=self.root,
                        output_dir=output,
                        ports_by_board=valid,
                    )

        root_file = self.root / "not-a-directory"
        root_file.write_text("x", encoding="utf-8")
        with self.assertRaises(E4BoardCPlanError):
            e4_board_c_v2_dry_run(
                synthesis_root=root_file,
                output_dir="safe/output",
                ports_by_board=valid,
            )

    def test_symlink_output_escape_is_rejected_when_supported(self) -> None:
        valid = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
        with tempfile.TemporaryDirectory(prefix="board-c-v2-outside-") as outside_root:
            link = self.root / "linked-output"
            try:
                link.symlink_to(Path(outside_root), target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"host cannot create a symlink: {exc}")
            with self.assertRaises(E4BoardCPlanError):
                e4_board_c_v2_dry_run(
                    synthesis_root=self.root,
                    output_dir="linked-output/capture",
                    ports_by_board=valid,
                )

    def test_existing_output_is_reported_without_modification(self) -> None:
        output = self.root / "existing"
        output.mkdir()
        sentinel = output / "keep.txt"
        sentinel.write_text("keep", encoding="utf-8")
        result = e4_board_c_v2_dry_run(
            synthesis_root=self.root,
            output_dir="existing",
            ports_by_board={"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
        )
        self.assertEqual(result["result"], "OUTPUT_COLLISION")
        self.assertEqual(result["output_collisions"], ["existing/keep.txt"])
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

        empty = self.root / "empty"
        empty.mkdir()
        result = e4_board_c_v2_dry_run(
            synthesis_root=self.root,
            output_dir="empty",
            ports_by_board={"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
        )
        self.assertEqual(result["result"], "OUTPUT_COLLISION")
        self.assertEqual(result["output_collisions"], ["empty"])

    def test_cli_dry_run_and_invalid_mapping(self) -> None:
        root = self.root / "synthesis"
        root.mkdir()
        base = [
            sys.executable, str(ROOT / "tools" / "sdr8266.py"),
            "tx-e4-board-c-v2-dry-run",
            "--synthesis-root", str(root),
            "--output-dir", "planned/capture",
            "--board-a-port", "COM21",
            "--board-b-port", "COM12",
            "--board-c-port", "COM24",
        ]
        good = subprocess.run(base, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(good.returncode, 0, good.stderr + good.stdout)
        receipt = json.loads(good.stdout)
        self.assertFalse(receipt["physical_execution_permitted"])
        self.assertFalse(receipt["serial_accessed"])
        self.assertFalse((root / "planned" / "capture").exists())

        bad = subprocess.run(base[:-1] + ["COM12"], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(bad.returncode, 2)
        failure = json.loads(bad.stdout)
        self.assertEqual(failure["result"], "FAIL")
        self.assertFalse(failure["serial_accessed"])


if __name__ == "__main__":
    unittest.main()
