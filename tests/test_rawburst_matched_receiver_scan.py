from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from analyze_rawburst_matched_receiver_scan import analyze_run
from run_rawburst_matched_receiver_scan import (
    EXPECTED_TX_OFFSETS,
    EXPECTED_IMPLEMENTATION_FILES,
    EXPECTED_SOURCE_SNAPSHOT_FILES,
    build_schedule,
    run_scan,
)


SAMPLES = 2048
RATE = 40_000_000.0
PROFILE = {"firmware": "sdr8266-rawburst", "version": "0.1.5",
           "chip": "ESP8266EX", "cpu_mhz": 160, "flash_bytes": 4_194_304,
           "serial_baud": 460800, "serial_format": "8N1"}


def _json(path: Path, value: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _payload(iq: np.ndarray) -> bytes:
    packed = 0
    for index, sample in enumerate(iq):
        i = int(np.clip(np.rint(sample.real * 512), -512, 511)) & 0x3FF
        q = int(np.clip(np.rint(-sample.imag * 512), -512, 511)) & 0x3FF
        packed |= ((q << 10) | i) << (20 * index)
    return packed.to_bytes((20 * len(iq) + 7) // 8, "little")


def _capture(root: Path, stem: str, *, source_offset: int,
             source_off: bool, phase_slope: float) -> tuple[Path, Path]:
    samples = np.arange(SAMPLES, dtype=np.float64)
    iq = 0.55 * np.exp(2j * np.pi * phase_slope * samples) + (0.12 + 0.07j)
    payload = _payload(iq)
    payload_path = root / f"{stem}.cap20"
    payload_path.write_bytes(payload)
    receipt_path = root / f"{stem}.cap20.capture.json"
    receiver_offset = 12
    receipt = {
        "result": "PASS", "claim_class": "PHYSICAL-FINITE-RAWBURST",
        "device": {**PROFILE, "capture_map_safe": True},
        "channel": 1, "sample_count": SAMPLES,
        "received_sample_count": SAMPLES, "serial_baud": 460800,
        "serial_format": "8N1", "sample_rate_hz_user_supplied": RATE,
        "payload_crc32_expected": f"{zlib.crc32(payload) & 0xffffffff:08X}",
        "payload_crc32_actual": f"{zlib.crc32(payload) & 0xffffffff:08X}",
        "capture_end_checks": {"changed": SAMPLES, "outside": 0,
                               "guard": 0, "radio_off": 1},
        "capture_integrity_gates": {
            "firmware_success_path": True, "crc32_match": True,
            "exact_sample_count": True, "outside_buffer_zero": True,
            "guard_zero": True,
            "target_unwritten_and_overrun_error_gates_passed": True,
            "radio_off": True,
        },
        "payload_file": str(payload_path.resolve()),
        "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
        "source_pll_offset_units_requested": 0 if source_off else source_offset,
        "source_rf_stimulus_commanded_by_capture_host": not source_off,
        "source_off_control": source_off,
        "receiver_pll_offset_units_requested": receiver_offset,
        "receiver_pll_offset_hardware_readback": False,
        "receiver_pll_offset_init_ack":
            "INIT ok rx_pll_offset_units=12 pll_offset_readback=false",
        "receiver_pll_center_restore_issued": True,
        "capture_end_checks": {"changed": SAMPLES, "outside": 0,
                               "guard": 0, "radio_off": 1},
        "radio_state_after_capture": "off",
    }
    if not source_off:
        receipt["source_control"] = {
            "start": {
                "source_pll_offset_units_requested": source_offset,
                "start_ack": f"TX_STARTING pll_offset_units={source_offset}",
            },
            "finish": {
                "shutdown_checks_passed": True,
                "stop_ack": ("TX_STOPPED previous_pll_offset_units="
                             f"{source_offset} pll_offset_center_restore_issued=1"),
                "pll_offset_center_restore_verified": True,
                "final_firmware": {"radio": "off", "tx_pll_offset_units": 0},
            },
        }
    _json(receipt_path, receipt)
    return payload_path, receipt_path


def _source_status() -> dict:
    firmware = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
        "radio": "off", "center_mhz": 0, "channel": 0,
        "tx_pll_offset_units": 0, "tone_gate_off_readback": True,
        "pbus_teardown_ok": True, "manual_mode_off_readback": True,
        "wifi_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }
    return {"result": "PASS", "action": "status", "firmware": firmware,
            "radio_off_verified": True, "shutdown_checks_passed": True}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _git_source_sha256(commit: str, relative: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{commit}:{relative}"],
        check=True, capture_output=True,
    )
    return hashlib.sha256(result.stdout).hexdigest().upper()


def _registered_inputs() -> dict:
    repo = ROOT
    implementation_paths = EXPECTED_IMPLEMENTATION_FILES
    source_commits = {
        "matched_receiver": "c07e4baca1cb194b1f5dcec84aaed6b9f6b8a307",
        "source": "950ade37d992d943d8e8b8e66c29164a57739e96",
        "board_a_restore": "b4ee35a02623f8df353af1c91264a20be7aec798",
    }
    artifact_paths = {
        "matched_receiver": (
            "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
            "evidence/build/rx-rawburst-460800-0.1.5.json",
            "evidence/build/rawburst-memory-map-460800baud-20261130.json",
        ),
        "source": (
            "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
            "evidence/build/tx-fixed-2412-0.1.18.json", None,
        ),
        "board_a_restore": (
            "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
            "evidence/build/rx-rawburst-0.1.3.json",
            "evidence/build/rawburst-memory-map-0.1.3.json",
        ),
    }
    artifacts = {}
    for name, (image_rel, build_rel, map_rel) in artifact_paths.items():
        image_path, build_path = repo / image_rel, repo / build_rel
        entry = {
            "image_file": image_rel, "image_sha256": _sha256(image_path),
            "build_receipt_file": build_rel,
            "build_receipt_sha256": _sha256(build_path),
        }
        if map_rel:
            map_path = repo / map_rel
            entry["map_receipt_file"] = map_rel
            entry["map_receipt_sha256"] = _sha256(map_path)
        artifacts[name] = entry
    return {
        "implementation_sources": {
            path: _sha256(repo / path) for path in implementation_paths},
        "firmware_source_snapshots": {
            name: {
                "source_commit": source_commits[name],
                "files_sha256": {
                    path: _git_source_sha256(source_commits[name], path)
                    for path in EXPECTED_SOURCE_SNAPSHOT_FILES[name]},
            }
            for name in EXPECTED_SOURCE_SNAPSHOT_FILES
        },
        "artifacts": artifacts,
    }


def _preregistration(path: Path) -> Path:
    offset_orders = [
        [-9, 0, -12, -3, -6, 6, 3], [3, 0, 6, -6, -9, -12, -3],
    ]
    method = {
        "receiver_pll_offset_units_requested": 12,
        "source_offsets_units": list(EXPECTED_TX_OFFSETS),
        "sample_count_per_capture": SAMPLES,
        "sample_rate_hz_replay_assumption": RATE,
        "repetitions_per_tx_offset": 2,
        "replicate_offset_order_units": offset_orders,
    }
    _json(path, {
        "schema": "sdr8266-matched-rawburst-receiver-source-attribution-preregistration/1",
        "result": "FROZEN; NOT EXECUTED",
        **_registered_inputs(),
        "method": method,
        "schedule": build_schedule(offset_orders),
    })
    return path


def _make_fixture(root: Path, *, sham_tracks_source: bool = False) -> tuple[Path, Path]:
    offsets_orders = [[-9, 0, -12, -3, -6, 6, 3], [3, 0, 6, -6, -9, -12, -3]]
    prereg = root / "preregistration.json"
    _json(prereg, {
        "schema": "sdr8266-matched-rawburst-receiver-source-attribution-preregistration/1",
        "result": "FROZEN; NOT EXECUTED",
        **_registered_inputs(),
        "method": {
            "receiver_pll_offset_units_requested": 12,
            "source_offsets_units": list(EXPECTED_TX_OFFSETS),
            "sample_count_per_capture": SAMPLES,
            "sample_rate_hz_replay_assumption": RATE,
            "repetitions_per_tx_offset": 2,
            "replicate_offset_order_units": offsets_orders,
        },
        "schedule": build_schedule(offsets_orders),
    })
    schedule = build_schedule(offsets_orders)
    identity_path = root / "identity-preflight.json"
    pre_receivers = {
        key: {"alias": alias, **PROFILE, "radio": "off"}
        for key, alias in (("A", "Board A"), ("C", "Board C"))
    }
    _json(identity_path, {"receivers": pre_receivers, "source": _source_status()})
    post_path = root / "postflight.json"
    _json(post_path, {"receivers": pre_receivers, "source": _source_status()})

    entries = []
    pairs = {}
    for planned in schedule:
        key = (planned["receiver"], planned["replicate"], planned["tx_offset_label_units"])
        label_offset = planned["tx_offset_label_units"]
        source_off = planned["condition"] == "source_off"
        slope = 0.0008 + (0.00002 * label_offset if (not source_off or sham_tracks_source) else 0)
        stem = f"capture-{planned['sequence_index']:02d}"
        payload_path, receipt_path = _capture(
            root, stem, source_offset=planned["source_pll_offset_units_requested"],
            source_off=source_off, phase_slope=slope)
        pre_path = root / f"{stem}-source-pre.json"
        post_status_path = root / f"{stem}-source-post.json"
        pre_hash = _json(pre_path, _source_status())
        post_hash = _json(post_status_path, _source_status())
        pair = pairs.setdefault(key, {})
        pair[source_off] = receipt_path
        entries.append({
            **planned, "result": "PASS", "receiver_alias": f"Board {planned['receiver']}",
            "payload_file": str(payload_path.resolve()),
            "payload_sha256": hashlib.sha256(payload_path.read_bytes()).hexdigest().upper(),
            "capture_receipt_file": str(receipt_path.resolve()),
            "capture_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest().upper(),
            "source_status_preflight": str(pre_path.resolve()),
            "source_status_preflight_sha256": pre_hash,
            "source_status_postflight": str(post_status_path.resolve()),
            "source_status_postflight_sha256": post_hash,
        })
    run_order_path = root / "run-order.json"
    run_order = {
        "schema": "sdr8266-matched-rawburst-receiver-run-order/1",
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS",
        "preregistration": str(prereg.resolve()),
        "preregistration_sha256": hashlib.sha256(prereg.read_bytes()).hexdigest().upper(),
        "identity_preflight": str(identity_path.resolve()),
        "identity_preflight_sha256": hashlib.sha256(identity_path.read_bytes()).hexdigest().upper(),
        "postflight": str(post_path.resolve()),
        "postflight_sha256": hashlib.sha256(post_path.read_bytes()).hexdigest().upper(),
        "receiver_profile": {
            "firmware": "sdr8266-rawburst", "version": "0.1.5",
            "cpu_mhz": 160, "serial_baud": 460800, "serial_format": "8N1",
            "receiver_pll_offset_units_requested": 12,
            "sample_count": 2048, "sample_rate_hz_user_assumption": RATE,
            "sample_rate_is_physical_measurement": False,
        },
        "scheduled_captures": schedule,
        "captures": entries,
    }
    _json(run_order_path, run_order)
    return run_order_path, root / "analysis.json"


class MatchedReceiverScanTests(unittest.TestCase):
    def test_schedule_is_balanced_by_device_condition_and_replicate(self) -> None:
        orders = [[-9, 0, -12, -3, -6, 6, 3], [3, 0, 6, -6, -9, -12, -3]]
        schedule = build_schedule(orders)
        self.assertEqual(len(schedule), 56)
        self.assertEqual(sum(row["condition"] == "source_on" for row in schedule), 28)
        for receiver in ("A", "C"):
            for offset in EXPECTED_TX_OFFSETS:
                for replicate in (1, 2):
                    pair = [row for row in schedule if row["receiver"] == receiver and
                            row["tx_offset_label_units"] == offset and
                            row["replicate"] == replicate]
                    self.assertEqual({row["condition"] for row in pair},
                                     {"source_on", "source_off"})
                replicate_orders = [
                    [row["condition"] for row in schedule
                     if row["receiver"] == receiver and
                     row["tx_offset_label_units"] == offset and
                     row["replicate"] == replicate]
                    for replicate in (1, 2)
                ]
                self.assertEqual(replicate_orders,
                                 [["source_off", "source_on"], ["source_on", "source_off"]]
                                 if receiver == "A" else
                                 [["source_on", "source_off"], ["source_off", "source_on"]])
                on_first = [row["condition"] for row in schedule
                            if row["receiver"] == receiver and
                            row["tx_offset_label_units"] == offset]
                self.assertEqual(on_first.count("source_on"), 2)
                self.assertEqual(on_first.count("source_off"), 2)

    def test_runner_executes_complete_schedule_and_checks_safe_off(self) -> None:
        info = {**PROFILE, "radio": "off", "map_safe": True, "channel": 0,
                "rx_pll_offset_units": 0,
                "rx_pll_offset_readback_available": False}
        source_status_calls = []
        capture_calls = []

        def status_fn(port: str, alias: str, action: str) -> dict:
            source_status_calls.append((port, alias, action))
            return _source_status()

        def capture_fn(port: str, output: Path, **kwargs: dict) -> dict:
            capture_calls.append(kwargs.copy())
            output.write_bytes(b"sample payload")
            receipt = {
                "result": "PASS",
                "source_off_control": kwargs.get("source_off_control", False),
                "source_rf_stimulus_commanded_by_capture_host": kwargs.get("source_port") is not None,
            }
            output.with_suffix(output.suffix + ".capture.json").write_text(
                json.dumps(receipt), encoding="utf-8")
            return {"result": "PASS"}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            summary = run_scan(
                "COM21", "COM12", "COM24", _preregistration(root / "plan.json"),
                root / "run", identify_fn=lambda port, baud: info,
                capture_fn=capture_fn, source_status_fn=status_fn)

        self.assertEqual(summary["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
        self.assertEqual(summary["capture_count_completed"], 56)
        self.assertEqual(summary["rf_events_completed"], 28)
        self.assertTrue(summary["final_safe_off_verified"])
        self.assertEqual(len(capture_calls), 56)
        self.assertEqual(len(source_status_calls), 114)
        self.assertEqual(sum(bool(call.get("source_off_control")) for call in capture_calls), 28)

    def test_runner_rejects_schedule_drift_before_hardware_access(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            prereg = _preregistration(root / "plan.json")
            frozen = json.loads(prereg.read_text(encoding="utf-8"))
            frozen["schedule"][0]["condition"] = "source_on"
            prereg.write_text(json.dumps(frozen), encoding="utf-8")
            output = root / "run"
            with self.assertRaisesRegex(ValueError, "explicit capture order"):
                run_scan(
                    "COM21", "COM12", "COM24", prereg, output,
                    identify_fn=lambda *_args, **_kwargs: self.fail("hardware identity was queried"),
                    capture_fn=lambda *_args, **_kwargs: self.fail("capture was attempted"),
                    source_status_fn=lambda *_args, **_kwargs: self.fail("TX status was queried"),
                )
            self.assertFalse(output.exists())

    def test_runner_stops_after_first_capture_failure_and_verifies_final_state(self) -> None:
        info = {**PROFILE, "radio": "off", "map_safe": True, "channel": 0,
                "rx_pll_offset_units": 0,
                "rx_pll_offset_readback_available": False}
        calls = []

        def capture_fn(port: str, output: Path, **kwargs: dict) -> dict:
            calls.append(kwargs.copy())
            if kwargs.get("source_port") is not None:
                raise RuntimeError("synthetic active capture failure")
            output.write_bytes(b"source-off sample")
            output.with_suffix(output.suffix + ".capture.json").write_text(json.dumps({
                "result": "PASS", "source_off_control": True,
                "source_rf_stimulus_commanded_by_capture_host": False,
            }), encoding="utf-8")
            return {"result": "PASS"}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            summary = run_scan(
                "COM21", "COM12", "COM24", _preregistration(root / "plan.json"),
                root / "run", identify_fn=lambda port, baud: info,
                capture_fn=capture_fn,
                source_status_fn=lambda port, alias, action: _source_status())

        self.assertEqual(summary["result"], "INCOMPLETE_SAFE_OFF")
        self.assertTrue(summary["final_safe_off_verified"])
        self.assertEqual(summary["capture_count_completed"], 1)
        self.assertEqual(len(calls), 2)

    def test_source_attribution_passes_only_when_active_delta_reproduces(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            run_order, analysis = _make_fixture(Path(temporary))
            report = analyze_run(run_order, analysis)
        self.assertEqual(report["result"], "PASS")
        for receiver in ("A", "C"):
            row = report["receivers"][receiver]
            self.assertEqual(row["active_response_result"], "PASS")
            self.assertEqual(row["source_attribution_result"], "PASS")
            self.assertFalse(row["source_off_sham_control"]["same_response_gate_passed"])
            self.assertTrue(row["paired_active_minus_off_control"][
                "same_monotonic_fit_gate_passed"])

    def test_sham_offset_response_makes_attribution_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            run_order, analysis = _make_fixture(Path(temporary), sham_tracks_source=True)
            report = analyze_run(run_order, analysis)
        self.assertEqual(report["result"], "INCONCLUSIVE")
        for receiver in ("A", "C"):
            row = report["receivers"][receiver]
            self.assertEqual(row["active_response_result"], "PASS")
            self.assertTrue(row["source_off_sham_control"]["same_response_gate_passed"])
            self.assertEqual(row["source_attribution_result"], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
