from __future__ import annotations

import dataclasses
import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "tools" / "analyze_cross_family_iqs_v4.py"
SPEC = importlib.util.spec_from_file_location("cross_family_iqs_v4_analysis", TOOL_PATH)
v4 = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules[SPEC.name] = v4
SPEC.loader.exec_module(v4)

PILOT_PATH = ROOT / "specimens" / "s3-rabbit-hole" / "tools" / "cross_family_iqs_v4_pilot.py"
PILOT_SPEC = importlib.util.spec_from_file_location("cross_family_iqs_v4_pilot_for_analysis_tests", PILOT_PATH)
pilot = importlib.util.module_from_spec(PILOT_SPEC)
assert PILOT_SPEC is not None and PILOT_SPEC.loader is not None
sys.modules[PILOT_SPEC.name] = pilot
PILOT_SPEC.loader.exec_module(pilot)

V3 = v4._load_v3_analysis(ROOT)
PREREGISTRATION = json.loads(
    (ROOT / "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json")
    .read_text(encoding="utf-8")
)
DRAFT_PREREGISTRATION_PATH = ROOT / "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json"


def make_event(condition: str, start_ns: int) -> dict:
    if condition == "OFF":
        return {
            "condition": "OFF",
            "window_start_ns": start_ns,
            "window_end_ns": start_ns + 30_000_000,
            "window_ms": 30.0,
        }
    return {
        "condition": "ON",
        "pulse_ms": 30,
        "start": {
            "ack_ns": start_ns,
            "ack": {"pulse_ms": "30"},
        },
    }


def make_synthetic_run() -> tuple[list, list[dict], int]:
    f0_ns = 10_000_000_000
    true_delay_ns = 12_288_000
    true_origin_ns = f0_ns - true_delay_ns
    orders = [
        ("OFF", "ON"),
        ("ON", "OFF"),
        ("OFF", "ON"),
        ("ON", "OFF"),
        ("OFF", "ON"),
    ]
    pairs = []
    event_intervals = []
    for index, order in enumerate(orders):
        first_start = true_origin_ns + 100_000_000 + index * 300_000_000
        events = [make_event(order[0], first_start), make_event(order[1], first_start + 80_000_000)]
        pairs.append({"pair": index + 1, "order": list(order), "events": events})
        event_intervals.extend((event["condition"], event["window_start_ns"], event["window_end_ns"])
                               if event["condition"] == "OFF" else
                               (event["condition"], event["start"]["ack_ns"], event["start"]["ack_ns"] + 30_000_000)
                               for event in events)

    frames = []
    for index in range(1000):
        sample_index = index * 512
        start_ns = true_origin_ns + sample_index * 8_000
        end_ns = start_ns + 512 * 8_000
        power = 100.0
        for condition, event_start, event_end in event_intervals:
            if start_ns >= event_start and end_ns <= event_end:
                power = 200.0 if condition == "ON" else 100.0
                break
        frames.append(V3.FrameMetric(
            sequence=index,
            sample_index=sample_index,
            count=512,
            host_complete_ns=f0_ns + index * 100_000,
            duration_ns=4_096_000,
            mean_i_code=0.0,
            mean_q_code=0.0,
            mean_power_code2=power,
        ))
    return frames, pairs, f0_ns


def make_randomization_receipt(seed: bytes = bytes(range(32))) -> dict:
    seed_hex = seed.hex()
    index, counter = v4.derive_assignment_index(seed_hex, v4.sha256_file(
        ROOT / "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json"
    ))
    assignments = v4.canonical_assignments()
    selected = assignments[index]
    compact = lambda value: v4.sha256_bytes(v4.canonical_json(value))
    return {
        "algorithm": v4.RANDOMIZATION_ALGORITHM,
        "seed_hex": seed_hex,
        "seed_sha256": v4.sha256_bytes(seed),
        "counter": counter,
        "assignments": assignments,
        "assignments_sha256": compact(assignments),
        "selected_index": index,
        "selected_order": selected,
        "selected_order_sha256": compact(selected),
        "preregistration_sha256": v4.sha256_file(
            ROOT / "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json"
        ),
        "mock_rehearsal_receipt_sha256": "A" * 64,
        "draw_complete_perf_counter_ns": 100,
        "source_port_open_perf_counter_ns": 200,
    }


class CrossFamilyV4AnalysisTests(unittest.TestCase):
    def test_plan_is_fixed_to_the_registered_21_point_origin_grid(self) -> None:
        plan = v4.validate_v4_plan(PREREGISTRATION)
        self.assertEqual(plan["grid_ns"][0], 4_096_000)
        self.assertEqual(plan["grid_ns"][-1], 24_576_000)
        self.assertEqual(len(plan["grid_ns"]), 21)
        self.assertEqual(plan["sample_period_ns"], 8_000)
        self.assertEqual(plan["minimum_frames"], 3)

    def test_plan_requires_both_non_null_hash_pinned_admission_receipts(self) -> None:
        self.assertTrue(PREREGISTRATION["source_off_admission_receipt"]["sha256"])
        self.assertTrue(PREREGISTRATION["installation_source_receipt"]["sha256"])
        malformed = copy.deepcopy(PREREGISTRATION)
        malformed["installation_source_receipt"] = None
        with self.assertRaisesRegex(v4.V4AnalysisError, "must pin installation_source_receipt"):
            v4.validate_v4_plan(malformed)

    def test_plan_requires_explicit_hmac_domain_counter_and_rejection_contract(self) -> None:
        malformed = copy.deepcopy(PREREGISTRATION)
        malformed["experimental_schedule"]["randomization"]["draw"] = "HMAC-SHA256, modulo ten."
        with self.assertRaisesRegex(v4.V4AnalysisError, "domain/counter/rejection-sampling"):
            v4.validate_v4_plan(malformed)

    def test_analysis_requires_explicit_frozen_status(self) -> None:
        frozen = copy.deepcopy(PREREGISTRATION)
        v4.validate_frozen_status(frozen)
        frozen["status"] = "FROZEN"
        v4.validate_frozen_status(frozen)
        nonfrozen = copy.deepcopy(frozen)
        nonfrozen["status"] = "APPROVED"
        with self.assertRaisesRegex(v4.V4AnalysisError, "status must be FROZEN"):
            v4.validate_frozen_status(nonfrozen)

    def test_pinned_installation_and_source_off_provenance_validate(self) -> None:
        fixed = v4.validate_v4_plan(PREREGISTRATION)
        installation = v4.validate_installation_source_receipt(PREREGISTRATION, fixed)
        self.assertEqual(installation["result"], "PASS")
        source_off = v4.validate_source_off_receipt(PREREGISTRATION, fixed, V3)
        self.assertEqual(source_off["result"], "PASS")
        self.assertEqual(source_off["frame_count"], 1099)
        self.assertEqual(source_off["sample_count"], 562594)
        self.assertEqual(source_off["elapsed_us"], 4500762)

    def test_seed_derived_order_and_open_ordering_are_recomputed(self) -> None:
        prereg_hash = v4.sha256_file(
            ROOT / "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json"
        )
        receipt = make_randomization_receipt()
        verified = v4.validate_randomization_receipt(
            receipt, preregistration_sha256=prereg_hash, source_open_call_ns=201
        )
        self.assertEqual(verified["selected_order"], receipt["selected_order"])
        wrong = copy.deepcopy(receipt)
        wrong["selected_index"] = (wrong["selected_index"] + 1) % 10
        wrong["selected_order"] = wrong["assignments"][wrong["selected_index"]]
        wrong["selected_order_sha256"] = v4.sha256_bytes(v4.canonical_json(wrong["selected_order"]))
        with self.assertRaisesRegex(v4.V4AnalysisError, "not reproducible from the recorded seed"):
            v4.validate_randomization_receipt(wrong, preregistration_sha256=prereg_hash, source_open_call_ns=201)
        with self.assertRaisesRegex(v4.V4AnalysisError, "must follow the same-clock randomization boundary"):
            v4.validate_randomization_receipt(receipt, preregistration_sha256=prereg_hash, source_open_call_ns=199)

    def test_condition_windows_are_exactly_thirty_ms(self) -> None:
        off = {
            "condition": "OFF", "window_start_ns": 100, "window_end_ns": 30_000_100,
            "window_ms": 30.0,
            "pre_gate": {"reply": "TG 0 0 0 0"}, "post_gate": {"reply": "TG 0 0 0 0"},
        }
        v4.validate_condition_window_event(off)
        bad_off = copy.deepcopy(off)
        bad_off["window_end_ns"] += 1
        with self.assertRaisesRegex(v4.V4AnalysisError, "OFF window is not exactly 30 ms"):
            v4.validate_condition_window_event(bad_off)
        on = {"condition": "ON", "pulse_ms": 30, "start": {"ack_ns": 200, "ack": {"pulse_ms": "30"}}}
        v4.validate_condition_window_event(on)
        bad_on = copy.deepcopy(on)
        bad_on["pulse_ms"] = 29
        with self.assertRaisesRegex(v4.V4AnalysisError, "ON window is not exactly 30 ms"):
            v4.validate_condition_window_event(bad_on)

    def test_duration_sample_extent_and_error_tolerances_are_enforced(self) -> None:
        valid = {
            "device_report": {"elapsed_us": 4_510_000, "status": 0, "drops": 0, "abandoned": 0, "stopped_by_host": 0},
            "sample_count": 562_500 + 5_625,
        }
        v4.validate_iqs_duration_and_extent(valid)
        bad_time = copy.deepcopy(valid)
        bad_time["device_report"]["elapsed_us"] += 1
        with self.assertRaisesRegex(v4.V4AnalysisError, "4.5 s ±10 ms"):
            v4.validate_iqs_duration_and_extent(bad_time)
        bad_samples = copy.deepcopy(valid)
        bad_samples["sample_count"] += 1
        with self.assertRaisesRegex(v4.V4AnalysisError, "562500 ±1 percent"):
            v4.validate_iqs_duration_and_extent(bad_samples)

    def test_effect_thresholds_apply_to_every_maximizing_origin(self) -> None:
        thresholds = {"positive_pair_deltas": 4, "minimum_median_pair_delta_db": 3.0}
        effects, positive_pass, median_pass = v4.maximizing_effect_gate(
            [10.24, 11.264],
            [
                {"lag_ms": 10.24, "pair_deltas_db": [4.0, 4.0, 4.0, 4.0, 4.0]},
                {"lag_ms": 11.264, "pair_deltas_db": [-10.0, 1.0, 2.0, 2.5, 4.0]},
            ],
            thresholds,
        )
        self.assertTrue(positive_pass)
        self.assertFalse(median_pass)
        self.assertEqual(len(effects), 2)

    def test_tied_maximizers_must_all_pass_effect_thresholds_in_analysis(self) -> None:
        frames, pairs, f0_ns = make_synthetic_run()

        class ForcedTieSearch:
            @staticmethod
            def event_interval(event):
                return V3.event_interval(event)

            @staticmethod
            def balanced_orders(pair_count, on_off_count):
                return V3.balanced_orders(pair_count, on_off_count)

            @staticmethod
            def exact_randomization_search(windows_by_delay, grid_ns, observed_order, **_kwargs):
                maximizing = {10_240_000: [4.0] * 5, 11_264_000: [-10.0, 1.0, 2.0, 2.5, 4.0]}
                rows = []
                for delay_ns in grid_ns:
                    deltas = maximizing.get(delay_ns, [0.0] * 5)
                    rows.append({
                        "lag_ms": delay_ns / v4.NS_PER_MS,
                        "mean_delta_db": sum(deltas) / len(deltas),
                        "pair_deltas_db": deltas,
                    })
                return {
                    "selected_lag_ms": 10.24,
                    "selected_pair_deltas_db": [4.0] * 5,
                    "selected_mean_delta_db": 4.0,
                    "observed_best_lags_ms": [10.24, 11.264],
                    "observed_mean_by_lag": rows,
                    "lag_adjusted_exact_p": 0.1,
                    "lag_grid_complete": True,
                    "eligible_lag_count": 21,
                    "permutation_maxima": [{"assignment": index, "maximum_mean_delta_db": 4.0} for index in range(10)],
                }

        with patch.object(v4, "_load_v3_analysis", return_value=ForcedTieSearch):
            result = v4.analyze_sample_index_windows(
                frames=frames, pairs=pairs, f0_ns=f0_ns, preregistration=PREREGISTRATION
            )
        self.assertEqual(result["disposition"], "INCONCLUSIVE")
        self.assertTrue(result["decision_checks"]["minimum_positive_pairs_met_at_every_maximizing_origin"])
        self.assertFalse(result["decision_checks"]["minimum_median_pair_delta_met_at_every_maximizing_origin"])
        self.assertEqual(len(result["maximizing_origin_effect_checks"]), 2)

    def test_execution_lock_and_mock_hash_chain_is_required(self) -> None:
        fixed = v4.validate_v4_plan(PREREGISTRATION)
        prereg_path = ROOT / "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4.json"
        prereg_hash = v4.sha256_file(prereg_path)
        source_off = v4.validate_source_off_receipt(PREREGISTRATION, fixed, V3)
        installation = v4.validate_installation_source_receipt(PREREGISTRATION, fixed)
        with tempfile.TemporaryDirectory() as temp:
            temp_root = Path(temp)
            mock_path = temp_root / "mock-rehearsal.json"
            mock = pilot.build_mock_rehearsal(preregistration_sha256=prereg_hash)
            pilot.write_json_new(mock_path, mock)
            mock_hash = pilot.sha256_file(mock_path)
            randomization = pilot.make_randomization_receipt(
                preregistration_sha256=prereg_hash,
                mock_rehearsal_receipt_sha256=mock_hash,
                seed=bytes(range(32)),
                now_ns=lambda: 100,
            )
            pilot.mark_source_open(randomization, source_port_open_perf_counter_ns=200)
            source_off_path = ROOT / PREREGISTRATION["source_off_admission_receipt"]["path"]
            installation_path = ROOT / PREREGISTRATION["installation_source_receipt"]["path"]
            hashes = {
                "runner_sha256": v4.sha256_file(PILOT_PATH),
                "shared_v3_protocol_sha256": v4.sha256_file(ROOT / v4.V3_PROTOCOL_RELATIVE),
                "analyzer_sha256": v4.sha256_file(TOOL_PATH),
                "mock_source_sha256": v4.sha256_file(PILOT_PATH),
                "focused_test_source_sha256": v4.sha256_file(ROOT / v4.FOCUSED_TESTS_RELATIVE),
                "focused_analysis_test_source_sha256": v4.sha256_file(ROOT / v4.FOCUSED_ANALYSIS_TESTS_RELATIVE),
            }
            lock = {
                "schema": v4.LOCK_SCHEMA,
                "preregistration_sha256": prereg_hash,
                "mock_rehearsal_receipt_sha256": mock_hash,
                **hashes,
                "receiver_artifact_sha256": fixed["receiver_artifact_sha256"],
                "source_artifact_sha256": fixed["source_artifact_sha256"],
                "source_off_admission_receipt": source_off_path.resolve().as_posix(),
                "source_off_admission_receipt_sha256": PREREGISTRATION["source_off_admission_receipt"]["sha256"],
                "source_off_raw_iqs_sha256": source_off["raw_iqs_sha256"],
                "installation_source_receipt": installation_path.resolve().as_posix(),
                "installation_source_receipt_sha256": PREREGISTRATION["installation_source_receipt"]["sha256"],
                "randomization": randomization,
                "randomization_binding": {
                    "seed_sha256": randomization["seed_sha256"],
                    "assignments_sha256": randomization["assignments_sha256"],
                    "selected_order_sha256": randomization["selected_order_sha256"],
                },
                "source_port_open_timestamp_semantics": "monotonic timestamp captured at the pre-open boundary immediately before lock serialization; COM24 open follows lock write",
            }
            run_dir = temp_root / "run"
            run_dir.mkdir()
            lock_path = run_dir / "execution-lock.json"
            pilot.write_json_new(lock_path, lock)
            lock_hash = pilot.sha256_file(lock_path)
            run = {
                "execution_lock": lock_path.name,
                "execution_lock_sha256": lock_hash,
                "preregistration_sha256": prereg_hash,
                "frozen_preregistration_sha256": prereg_hash,
                "mock_rehearsal_receipt_sha256": mock_hash,
                "randomization": randomization,
                "source_port_opened": True,
                "source_port_open_call_perf_counter_ns": 201,
                "source_off_admission_receipt": source_off_path.resolve().as_posix(),
                "source_off_admission_receipt_sha256": PREREGISTRATION["source_off_admission_receipt"]["sha256"],
                "installation_source_receipt": installation_path.resolve().as_posix(),
                "installation_source_receipt_sha256": PREREGISTRATION["installation_source_receipt"]["sha256"],
                "pairs": [{"order": randomization["selected_order"][i]} for i in range(5)],
                "inputs": {
                    "execution_lock": lock_path.name,
                    "execution_lock_sha256": lock_hash,
                    "preregistration_sha256": prereg_hash,
                    "mock_rehearsal_receipt": mock_path.resolve().as_posix(),
                    "mock_rehearsal_receipt_sha256": mock_hash,
                    "analyzer_sha256": hashes["analyzer_sha256"],
                    "controller_sha256": hashes["runner_sha256"],
                    "focused_test_source_sha256": hashes["focused_test_source_sha256"],
                    "focused_analysis_test_source_sha256": hashes["focused_analysis_test_source_sha256"],
                    "source_off_admission_receipt": source_off_path.resolve().as_posix(),
                    "source_off_admission_receipt_sha256": PREREGISTRATION["source_off_admission_receipt"]["sha256"],
                    "installation_source_receipt": installation_path.resolve().as_posix(),
                    "installation_source_receipt_sha256": PREREGISTRATION["installation_source_receipt"]["sha256"],
                },
            }
            verified = v4.validate_execution_lock_and_mock(
                run=run,
                preregistration=PREREGISTRATION,
                preregistration_path=prereg_path,
                run_receipt_path=run_dir / "run-receipt.json",
                fixed=fixed,
                source_off_gate=source_off,
                installation_gate=installation,
            )
            self.assertEqual(verified["randomization"]["selected_order"], randomization["selected_order"])
            tampered = copy.deepcopy(run)
            tampered["source_port_open_call_perf_counter_ns"] = 199
            with self.assertRaisesRegex(v4.V4AnalysisError, "actual COM24 open call"):
                v4.validate_execution_lock_and_mock(
                    run=tampered,
                    preregistration=PREREGISTRATION,
                    preregistration_path=prereg_path,
                    run_receipt_path=run_dir / "run-receipt.json",
                    fixed=fixed,
                    source_off_gate=source_off,
                    installation_gate=installation,
                )

    def test_plan_requires_explicit_seconds_sign_and_f0_anchor_units(self) -> None:
        malformed = copy.deepcopy(PREREGISTRATION)
        malformed["timing_model"]["origin_parameter"]["definition"] = (
            "For every sample index n, estimated sample time is F0 - D + n / 125000."
        )
        with self.assertRaisesRegex(v4.V4AnalysisError, "origin units"):
            v4.validate_v4_plan(malformed)

        malformed = copy.deepcopy(PREREGISTRATION)
        malformed["timing_model"]["anchor"] = "A timestamp is recorded."
        with self.assertRaisesRegex(v4.V4AnalysisError, "F0 anchor"):
            v4.validate_v4_plan(malformed)

    def test_bursty_host_receipts_do_not_change_sample_index_windows(self) -> None:
        frames, pairs, f0_ns = make_synthetic_run()
        timing = V3.host_receipt_timing_audit(frames)
        self.assertEqual(timing["shorter_than_next_nominal_frame_count"], 999)
        first = v4.sample_interval_ns(frames[0], f0_ns, 12_288_000, 8_000)
        second = v4.sample_interval_ns(frames[1], f0_ns, 12_288_000, 8_000)
        self.assertEqual(first[1], second[0])

        original = v4.analyze_sample_index_windows(
            frames=frames, pairs=pairs, f0_ns=f0_ns, preregistration=PREREGISTRATION
        )
        changed_receipts = [
            dataclasses.replace(frame, host_complete_ns=f0_ns if index == 0 else 30_000_000_000 + index)
            for index, frame in enumerate(frames)
        ]
        changed = v4.analyze_sample_index_windows(
            frames=changed_receipts, pairs=pairs, f0_ns=f0_ns, preregistration=PREREGISTRATION
        )

        self.assertTrue(original["coverage"]["full_grid_pass"])
        self.assertEqual(original["coverage"], changed["coverage"])
        self.assertEqual(original["origin_search"], changed["origin_search"])
        self.assertEqual(original["paired_results_at_selected_origin"], changed["paired_results_at_selected_origin"])
        self.assertFalse(original["timing_model"]["later_host_complete_ns_used_for_membership"])
        self.assertEqual(len(original["exact_randomization"]["permutation_maxima"]), 10)

    def test_coverage_failure_is_inconclusive(self) -> None:
        frames, pairs, f0_ns = make_synthetic_run()
        result = v4.analyze_sample_index_windows(
            frames=frames[:20], pairs=pairs, f0_ns=f0_ns, preregistration=PREREGISTRATION
        )
        self.assertEqual(result["disposition"], "INCONCLUSIVE")
        self.assertFalse(result["coverage"]["full_grid_pass"])
        self.assertFalse(result["decision_checks"]["full_grid_coverage_pass"])

    def test_integrity_failure_is_inconclusive(self) -> None:
        frames, pairs, f0_ns = make_synthetic_run()
        result = v4.analyze_sample_index_windows(
            frames=frames,
            pairs=pairs,
            f0_ns=f0_ns,
            preregistration=PREREGISTRATION,
            capture_integrity_ok=False,
            integrity_errors=["synthetic CRC failure"],
        )
        self.assertEqual(result["disposition"], "INCONCLUSIVE")
        self.assertEqual(result["integrity_errors"], ["synthetic CRC failure"])

    def test_discontinuous_sample_indices_are_inconclusive(self) -> None:
        frames, pairs, f0_ns = make_synthetic_run()
        frames[10] = dataclasses.replace(frames[10], sample_index=frames[10].sample_index + 1)
        result = v4.analyze_sample_index_windows(
            frames=frames, pairs=pairs, f0_ns=f0_ns, preregistration=PREREGISTRATION
        )
        self.assertEqual(result["disposition"], "INCONCLUSIVE")
        self.assertIn("gap or overlap", result["reason"])

    def test_draft_cannot_be_used_to_promote_the_v3_receipt_as_v4(self) -> None:
        aux = ROOT / "evidence/physical/auxiliary"
        cross = aux / "cross-family-iqs-com16-com24-20261130"
        run = cross / "runs/authorized-pilot-v3-20261130T061238Z/run-receipt.json"
        preflight = cross / "source-off-4500ms/source-on-v3-preflight.json"
        post_source = run.parent / "post-source-on-source-status.json"
        final_hardware = run.parent / "final-hardware-status.json"
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "draft-rejection.json"
            result = v4.analyze_capture(
                run_receipt_path=run,
                preregistration_path=DRAFT_PREREGISTRATION_PATH,
                preflight_path=preflight,
                post_source_status_path=post_source,
                final_hardware_status_path=final_hardware,
                output_json=output,
            )
            self.assertEqual(result["disposition"], "INCONCLUSIVE")
            self.assertIn("not frozen", result["reason"])
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
