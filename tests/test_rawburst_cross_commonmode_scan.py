from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "python"))
sys.path.insert(0, str(REPO))

from sdr8266.rawburst_offset import analyze_cross_common_mode_plus6_scan
from tools.qualify_rawburst_cross_commonmode_scan import qualify
from tests.test_rawburst_offset import _capture_receipt
from tools.run_rawburst_cross_commonmode_scan import (
    CONDITIONS,
    CONDITION_BY_ID,
    balanced_condition_sequence,
    make_preregistration,
    run_scan,
    validate_preregistration,
    write_preregistration,
)


_HIGH_SPREAD = (
    -0.00030, -0.00025, -0.00019, -0.00014, -0.00009, -0.00004,
    0.00004, 0.00009, 0.00014, 0.00019, 0.00025, 0.00030,
)
_LOW_SPREAD = (
    -0.000012, -0.000009, -0.000006, -0.000003, -0.000001, 0.000001,
    0.000003, 0.000006, 0.000009, 0.000012, 0.000004, -0.000004,
)
_SAMPLES = np.arange(2048, dtype=np.float64)


def _prepared_capture(root: Path, name: str, tx: int, rx: int,
                      iq: np.ndarray) -> Path:
    receipt_path = _capture_receipt(root, name, tx, iq, rx)
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    control = receipt["source_control"]
    control["start"]["source_pll_offset_units_requested"] = tx
    control["start"]["initial_firmware"] = {"version": "0.1.18"}
    control["start"]["start_ack"] = (
        f"TX_STARTING mode=rawburst-window pulse_ms=30 pll_offset_units={tx}"
    )
    control["capture_gate_check"] = {
        "tx_active_readback": True,
        "tone_gate_register_readback": True,
        "remaining_us_lower_bound_at_host_reply": 22_000,
        "pulse_duration_ms": 30,
    }
    control["capture_timing"] = {
        "gate_readback_reply_to_cap20_write_ms": 0.02,
    }
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    return receipt_path


def _analyze_fixture(root: Path, *, unstable: tuple[str, ...]) -> dict[str, Any]:
    sample_rate = 40_000_000.0
    unit = 976.5625 / sample_rate
    plan = make_preregistration("2026-11-29T19:55:00Z")
    receipt_paths: list[Path] = []
    group_index = {condition["condition_id"]: 0 for condition in CONDITIONS}
    for schedule in plan["sequence"]:
        condition_id = schedule["condition_id"]
        condition = CONDITION_BY_ID[condition_id]
        repeat = group_index[condition_id]
        group_index[condition_id] += 1
        offset = condition["relative_tx_to_rx_pll_offset_units_requested"]
        if condition_id in unstable:
            jitter = _HIGH_SPREAD[repeat]
        elif condition_id.startswith(("plus6", "minus6")):
            jitter = 0.0
        else:
            jitter = _LOW_SPREAD[repeat]
        slope = 0.003 + offset * unit + jitter
        iq = 0.55 * np.exp(2j * np.pi * slope * _SAMPLES) + (0.2 + 0.12j)
        receipt_paths.append(_prepared_capture(
            root,
            f"{condition_id}-{repeat:02d}",
            condition["source_pll_offset_units_requested"],
            condition["receiver_pll_offset_units_requested"],
            iq,
        ))
    return analyze_cross_common_mode_plus6_scan(
        receipt_paths,
        sample_rate,
        conditions=plan["conditions"],
        sequence=plan["sequence"],
    )


def _write_qualifier_fixture(root: Path) -> tuple[Path, Path]:
    plan = make_preregistration("2026-11-29T19:55:00Z")
    plan_path = root / "preregistration.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    sample_rate = 40_000_000.0
    unit = 976.5625 / sample_rate
    group_index = {condition["condition_id"]: 0 for condition in CONDITIONS}
    rows: list[dict[str, Any]] = []
    for schedule in plan["sequence"]:
        condition_id = schedule["condition_id"]
        condition = CONDITION_BY_ID[condition_id]
        repeat = group_index[condition_id]
        group_index[condition_id] += 1
        offset = condition["relative_tx_to_rx_pll_offset_units_requested"]
        jitter = 0.0 if condition_id.startswith(("plus6", "minus6")) else _LOW_SPREAD[repeat]
        slope = 0.003 + offset * unit + jitter
        iq = 0.55 * np.exp(2j * np.pi * slope * _SAMPLES) + (0.2 + 0.12j)
        receipt_path = _prepared_capture(
            root, f"qualifier-{schedule['capture_index']:02d}",
            condition["source_pll_offset_units_requested"],
            condition["receiver_pll_offset_units_requested"], iq,
        )
        rows.append({
            **schedule,
            "capture_result": "PASS",
            "capture_receipt_file": receipt_path.as_posix(),
        })
    run = {
        "claim_class": "PHYSICAL",
        "experiment": plan["experiment"],
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS",
        "preregistration_file": plan_path.as_posix(),
        "sequence": rows,
        "condition_definitions": plan["conditions"],
        "capture_count": 60,
        "condition_counts": {condition["condition_id"]: 12 for condition in CONDITIONS},
        "sample_count": plan["sample_count"],
        "sample_rate_hz_user_supplied": sample_rate,
        "sample_rate_is_physical_measurement": False,
    }
    run_path = root / "scan-run.json"
    run_path.write_text(json.dumps(run), encoding="utf-8")
    return run_path, root / "analysis.json"


class RawBurstCrossCommonModeScanTests(unittest.TestCase):
    def test_preregistration_has_five_matched_conditions_and_balanced_order(self) -> None:
        plan = make_preregistration("2026-11-29T19:55:00Z")
        validate_preregistration(plan)
        self.assertEqual(len(plan["sequence"]), 60)
        self.assertEqual(len(balanced_condition_sequence()), 60)
        for index in range(12):
            block = plan["sequence"][index * 5:(index + 1) * 5]
            self.assertEqual({row["condition_id"] for row in block},
                             {condition["condition_id"] for condition in CONDITIONS})
        positions = {
            condition_id: [
                row["position_in_block"] for row in plan["sequence"]
                if row["condition_id"] == condition_id
            ]
            for condition_id in (condition["condition_id"] for condition in CONDITIONS)
        }
        self.assertTrue(all(max(v.count(p) for p in set(v)) - min(v.count(p) for p in set(v)) <= 1
                            for v in positions.values()))
        for condition in CONDITIONS:
            self.assertEqual(
                condition["relative_tx_to_rx_pll_offset_units_requested"],
                condition["source_pll_offset_units_requested"] -
                condition["receiver_pll_offset_units_requested"],
            )

    def test_preregistration_writer_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "preregistration.json"
            write_preregistration(path)
            with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
                write_preregistration(path)

    def test_runner_uses_each_registered_setting_and_retains_run_summary(self) -> None:
        calls: list[dict[str, Any]] = []

        def capture(port: str, output_path: Path, **kwargs: Any) -> dict[str, Any]:
            calls.append({"port": port, **kwargs})
            output_path.write_bytes(b"synthetic capture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS", "payload_sha256": f"sha-{len(calls)}"}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan_path = root / "prereg.json"
            write_preregistration(plan_path)
            output = root / "scan"
            run = run_scan("COM24", "COM21", plan_path, output, capture_fn=capture)
            stored = json.loads((output / "scan-run.json").read_text())
        self.assertEqual(run["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
        self.assertEqual(len(calls), 60)
        self.assertEqual(stored["condition_counts"], {
            condition["condition_id"]: 12 for condition in CONDITIONS
        })
        self.assertTrue(all(call["port"] == "COM24" for call in calls))
        self.assertTrue(all(call["source_port"] == "COM21" for call in calls))
        self.assertEqual(
            [(call["source_pll_offset_units"], call["receiver_pll_offset_units"])
             for call in calls],
            [(CONDITION_BY_ID[row["condition_id"]]["source_pll_offset_units_requested"],
              CONDITION_BY_ID[row["condition_id"]]["receiver_pll_offset_units_requested"])
             for row in stored["sequence"]],
        )

    def test_runner_keeps_attempting_and_records_recovery_after_failure(self) -> None:
        calls = 0

        def capture(_port: str, output_path: Path, **_kwargs: Any) -> dict[str, Any]:
            nonlocal calls
            calls += 1
            if calls == 4:
                error = RuntimeError("capture gate admission failed")
                error.capture_recovery = {
                    "receiver": {"radio_off_verified": True, "pll_center_verified": True},
                    "source": {"radio_off_verified": True,
                               "pll_offset_center_restore_verified": True},
                }
                raise error
            output_path.write_bytes(b"synthetic capture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS"}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan_path = root / "prereg.json"
            write_preregistration(plan_path)
            run = run_scan("COM24", "COM21", plan_path, root / "scan", capture_fn=capture)
        self.assertEqual(calls, 60)
        self.assertEqual(run["result"], "INCOMPLETE")
        self.assertEqual(run["sequence"][3]["capture_result"], "FAIL")
        self.assertTrue(run["sequence"][3]["software_shutdown_and_restore_checks_passed"])

    def test_runner_rejects_same_port_and_modified_preregistration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan_path = root / "prereg.json"
            plan = write_preregistration(plan_path)
            with self.assertRaisesRegex(ValueError, "different boards"):
                run_scan("COM21", "com21", plan_path, root / "same-port")
            plan["sequence"][0]["condition_id"] = "far18_tx6_rxminus12"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "balanced five-condition rotation"):
                run_scan("COM24", "COM21", plan_path, root / "bad-plan")
            self.assertFalse((root / "bad-plan").exists())

    def test_analyzer_detects_positive_relative_spread_across_common_modes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            report = _analyze_fixture(
                Path(temporary),
                unstable=("plus6_tx6_rx0", "plus6_tx12_rx6"),
            )
        self.assertEqual(report["relative_plus6_result"], "SUPPORTS_ACROSS_COMMON_MODES")
        self.assertEqual(report["near_dc_symmetry_result"], "SUPPORTS_POSITIVE_RELATIVE_ASYMMETRY")
        self.assertEqual(report["capture_integrity_result"], "PASS")
        self.assertEqual(report["groups"]["plus6_tx6_rx0"]["capture_count"], 12)
        self.assertGreater(
            report["groups"]["plus6_tx6_rx0"]["median_centered_rms_relative"], 0.5
        )
        self.assertFalse(report["sample_rate_is_physical_measurement"])

    def test_analyzer_identifies_rx_zero_specific_instability(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            report = _analyze_fixture(Path(temporary), unstable=("plus6_tx6_rx0",))
        self.assertEqual(report["relative_plus6_result"], "RX_ZERO_CONDITION_SPECIFIC")
        self.assertEqual(report["near_dc_symmetry_result"], "INCONCLUSIVE")

    def test_analyzer_reports_not_observed_when_near_groups_are_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            report = _analyze_fixture(Path(temporary), unstable=())
        self.assertEqual(report["relative_plus6_result"], "NOT_OBSERVED_IN_THIS_TEST")
        self.assertEqual(report["near_dc_symmetry_result"], "NOT_OBSERVED_IN_THIS_TEST")

    def test_qualifier_accepts_run_metadata_and_external_fixture_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run_path, output_path = _write_qualifier_fixture(root)
            report = qualify(run_path, output_path)
            self.assertEqual(report["capture_integrity_result"], "PASS")
            self.assertTrue(Path(report["receipt_file"]).is_absolute())

    def test_analyzer_rejects_wrong_pulse_or_source_firmware(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan = make_preregistration("2026-11-29T19:55:00Z")
            sample_rate = 40_000_000.0
            unit = 976.5625 / sample_rate
            receipt_paths = []
            for schedule in plan["sequence"][:10]:
                condition_id = schedule["condition_id"]
                condition = CONDITION_BY_ID[condition_id]
                relative = condition["relative_tx_to_rx_pll_offset_units_requested"]
                slope = 0.003 + relative * unit
                iq = 0.55 * np.exp(2j * np.pi * slope * _SAMPLES) + (0.2 + 0.12j)
                receipt_paths.append(_prepared_capture(
                    root, f"invalid-source-{schedule['capture_index']:02d}",
                    condition["source_pll_offset_units_requested"],
                    condition["receiver_pll_offset_units_requested"], iq,
                ))
            receipt_path = receipt_paths[0]
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            receipt["source_control"]["capture_gate_check"]["pulse_duration_ms"] = 15
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "capture-gate admission"):
                analyze_cross_common_mode_plus6_scan(
                    receipt_paths, sample_rate,
                    conditions=plan["conditions"], sequence=plan["sequence"][:10],
                    minimum_repeats=2,
                )


if __name__ == "__main__":
    unittest.main()
