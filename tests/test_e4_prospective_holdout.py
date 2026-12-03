"""Synthetic end-to-end test for the prospective E4 reader.

The synthetic records test software paths only. They are not physical evidence.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests.e4_prospective_replay_oracle import (
    _exact_profile_order_randomization,
    _exact_source_state_randomization,
    verify_replay,
)
from tests.e4_prospective_holdout_oracle import canonical_text_sha256


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "research/receiver-inference-002/e4_prospective_holdout.mjs"
PLAN = ROOT / "research/receiver-inference-002/e4-prospective-holdout-plan.json"
TEMPLATES = ROOT / "research/receiver-inference-002/e4-prospective-templates.json"
HISTORICAL_SOURCE = Path(os.environ.get("SDR8266_SYNTHESIS_ROOT", "")) if os.environ.get("SDR8266_SYNTHESIS_ROOT") else None
if HISTORICAL_SOURCE is None or not HISTORICAL_SOURCE.exists():
    HISTORICAL_SOURCE = ROOT.parent / "SDR8266"
if not HISTORICAL_SOURCE.exists():
    HISTORICAL_SOURCE = ROOT.parent / "synthesis"
PROFILE_FRAMES = {
    0: "55d301a5f5",
    1: "55d3023c0c",
    2: "55d3039646",
}
SAMPLE_RATE = 278.84669008978864
TX_OFF = {
    "chip": "ESP8266EX",
    "firmware": "sdr8266-tx-fixed-2412",
    "version": "0.1.16",
    "radio": "off",
    "tx_window_ms": 0,
    "tone_gate_off_readback": True,
    "tx_clock_disable_issued": True,
    "tx_clock_readback": False,
    "manual_mode_off_readback": True,
    "pbus_teardown_ok": True,
    "wifi_off_readback": True,
    "shutdown_checks_passed": True,
}
TX_TARGET_SHA256 = "5ec14e3c03b3745c8fff81f26b3efcbf390b3797caa23899c06c82df83c69b34"
RX_TARGET_SHA256 = "981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359"
RESTORE_HASHES = {
    "Board A": "9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde",
    "Board B": "b09cf8ea83371d79746ee87e174fbe67f44f33d3c161a09ebb7f877424f93a2c",
    "Board C": "85c2ce0f63ef987f166d15f0ad54d064a0338f2d3078bea87aeb579a9af59cbf",
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, value: object) -> tuple[str, bytes]:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return _sha(data), data


def _bits(frame_hex: str) -> list[int]:
    return [
        (int(frame_hex[index : index + 2], 16) >> shift) & 1
        for index in range(0, len(frame_hex), 2)
        for shift in range(7, -1, -1)
    ]


def _samples(profile: int, role: str, block: int, sequence: int) -> list[int]:
    frame = PROFILE_FRAMES[profile]
    bits = _bits(frame)
    if role == "off":
        # A deterministic unrelated tail exercises the header-only control fit.
        bits = bits[:16] + [((index * 7 + block + profile) >> 1) & 1 for index in range(24)]
        if bits[16:] == _bits(frame)[16:]:
            bits[-1] ^= 1
    period = SAMPLE_RATE * 0.03
    start = 120
    output = []
    for index in range(1024):
        symbol = math.floor((index - start) / period)
        if 0 <= symbol < 40:
            base = 2_000_000 if bits[symbol] else 100_000
        else:
            base = 50_000
        noise = sequence * 100 + (index * 17 + block * 7 + profile * 13) % 11
        output.append(base + noise)
    return output


def _tx_status() -> dict:
    return {
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "device_alias": "Board B",
        "action": "status",
        "firmware": dict(TX_OFF),
        "radio_off_verified": True,
        "shutdown_checks_passed": True,
        "tx_clock_readback_available": False,
    }


def _restored_tx_status() -> dict:
    status = _tx_status()
    status["firmware"]["version"] = "0.1.18"
    return status


def _write_capture(root: Path, planned: dict, plan_hash: str) -> dict:
    capture_id = planned["capture_id"]
    raw_path = Path("captures") / (capture_id + ".e4u32")
    raw_file = root / raw_path
    samples = _samples(planned["profile"], planned["role"], planned["block"], planned["sequence"])
    raw_bytes = b"".join(struct.pack("<I", value) for value in samples)
    raw_file.parent.mkdir(parents=True, exist_ok=True)
    raw_file.write_bytes(raw_bytes)
    raw_hash = _sha(raw_bytes)
    metadata_path = raw_path.with_suffix(raw_path.suffix + ".json")
    metadata = {
        "format": "SDR8266-E4U32-v1",
        "endianness": "little",
        "register": "0x600005E4",
        "raw_file": raw_path.name,
        "raw_sha256": raw_hash,
        "sample_count": 1024,
        "iq_sample_stride": 4,
        "sample_decimation": 16,
        "estimator_window_k": 11,
        "e4_sample_rate_hz_derived": SAMPLE_RATE,
    }
    metadata_hash, _ = _write_json(root / metadata_path, metadata)
    state = _tx_status()
    command_trace = ["TX INFO?", "TX INFO?"]
    if planned["role"] == "active":
        command_trace = ["TX INFO?", "TX ARM LOW_POWER_ISM_2412", f"TX START ASK_LEVEL_FRAME PROFILE {planned['profile']}", "TX INFO?"]
    source_state_value = {
        "schema": "sdr8266-e4-holdout-row-source-state-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "device_alias": "Board B",
        "capture_id": capture_id,
        "sequence": planned["sequence"],
        "role": planned["role"],
        "phase": "post_active" if planned["role"] == "active" else "off_capture",
        "pre_info": state,
        "post_info": _tx_status(),
        "command_trace": command_trace,
        "tx_start_count": 1 if planned["role"] == "active" else 0,
        "start_command_sent": planned["role"] == "active",
        "start_verified": planned["role"] == "active",
        "frame_complete_verified": planned["role"] == "active",
        "stop_verified": True,
        "frame_profile_id": planned["profile"] if planned["role"] == "active" else None,
        "frame_hex": PROFILE_FRAMES[planned["profile"]] if planned["role"] == "active" else None,
    }
    state_path = Path("source-state") / (capture_id + ".json")
    state_hash, _ = _write_json(root / state_path, source_state_value)
    source_state = {
        "path": state_path.as_posix(),
        "sha256": state_hash,
        "device_alias": "Board B",
        "phase": "post_active" if planned["role"] == "active" else "off_capture",
    }
    if planned["role"] == "active":
        frame = PROFILE_FRAMES[planned["profile"]]
        tx_control = {
            "device_alias": "Board B",
            "configuration": {
                "frame_profile_id": planned["profile"],
                "frame_hex": frame,
                "center_frequency_hz": 2412000000,
                "apwr_code": 32,
                "frame_modulation": "ASK",
                "ask_mark": 32,
                "ask_space": 63,
                "tone_code": 0,
                "space_is_attenuated_carrier": True,
                "symbol_rate_bps": 33.333333333333336,
                "frame_duration_s": 1.2,
                "hard_gate_deadline_ms": 1400,
            },
            "start_command_sent": True,
            "start_verified": True,
            "frame_complete_verified": True,
            "stop_verified": True,
            "estop_command_sent": False,
            "firmware": dict(TX_OFF),
            "final_info": dict(TX_OFF),
        }
    else:
        tx_control = None
    sidecar = {
        "claim_class": "PHYSICAL",
        "device_alias": "Board A",
        "firmware": {
            "chip": "ESP8266EX",
            "firmware": "sdr8266-rx-iqest",
            "version": "0.1.10",
            "radio": "off",
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_capture_rf": 0,
            "rx_gain_capture_vga": 0,
            "rx_pll_offset_units": 0,
        },
        "receiver_prepared_before_capture": True,
        "receiver_prepare_pll_offset_units": 0,
        "receiver_preparation": {
            "readback_verified": True,
            "gain_profile": "sp8esa-rf0-vga0",
            "rf_gain_code": 0,
            "vga_gain_code": 0,
        },
        "channel": 1,
        "requested_samples": 4096,
        "received_samples": 4096,
        "sample_decimation": 16,
        "window_k": 11,
        "e4_series": {
            "raw_file": raw_path.name,
            "raw_sha256": raw_hash,
            "sample_count": 1024,
            "sample_stride": 4,
            "sample_rate_hz_derived": SAMPLE_RATE,
            "metadata_file": metadata_path.name,
            "metadata_sha256": metadata_hash,
        },
        "transmission_control": tx_control,
        "transmitter_state_verified_off": True,
    }
    sidecar_path = Path("sidecars") / (capture_id + ".capture.json")
    sidecar_hash, _ = _write_json(root / sidecar_path, sidecar)
    start_time = datetime(2026, 12, 3, 4, 0, tzinfo=timezone.utc) + timedelta(seconds=(planned["sequence"] - 1) * 2)
    complete_time = start_time + timedelta(seconds=1)
    binding_value = {
        "schema": "sdr8266-e4-prospective-capture-binding-v1",
        "plan_sha256": plan_hash,
        "capture_id": capture_id,
        "sequence": planned["sequence"],
        "block": planned["block"],
        "pair_index_in_block": planned["pair_index_in_block"],
        "profile": planned["profile"],
        "role": planned["role"],
        "pair_id": planned["pair_id"],
        "active_first": planned["active_first"],
        "receiver_alias": "Board A",
        "source_alias": "Board B",
        "started_utc": start_time.isoformat().replace("+00:00", "Z"),
        "completed_utc": complete_time.isoformat().replace("+00:00", "Z"),
        "raw": {"path": raw_path.as_posix(), "sha256": raw_hash},
        "sidecar": {"path": sidecar_path.as_posix(), "sha256": sidecar_hash},
        "metadata": {"path": metadata_path.as_posix(), "sha256": metadata_hash},
        "source_state": {"path": state_path.as_posix(), "sha256": state_hash},
    }
    binding_path = Path("bindings") / (capture_id + ".json")
    binding_hash, _ = _write_json(root / binding_path, binding_value)
    return {
        "capture_id": capture_id,
        "sequence": planned["sequence"],
        "block": planned["block"],
        "pair_index_in_block": planned["pair_index_in_block"],
        "profile": planned["profile"],
        "role": planned["role"],
        "pair_id": planned["pair_id"],
        "active_first": planned["active_first"],
        "raw": {"path": raw_path.as_posix(), "sha256": raw_hash},
        "sidecar": {"path": sidecar_path.as_posix(), "sha256": sidecar_hash},
        "metadata": {"path": metadata_path.as_posix(), "sha256": metadata_hash},
        "source_state": source_state,
        "binding": {"path": binding_path.as_posix(), "sha256": binding_hash},
    }


def _session(root: Path, plan_hash: str) -> dict:
    preflight = Path("session") / "preflight.json"
    postrun = Path("session") / "postrun.json"
    boards = {
        "Board A": {"device_alias": "Board A", "chip": "ESP8266EX", "flash_bytes": 4194304,
                    "firmware": "sdr8266-rawburst", "version": "0.1.3", "app_image_sha256": RESTORE_HASHES["Board A"], "radio": "off"},
        "Board B": {"device_alias": "Board B", "chip": "ESP8266EX", "flash_bytes": 4194304,
                    "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18", "app_image_sha256": RESTORE_HASHES["Board B"], "radio": "off", "tx_status": _restored_tx_status()},
        "Board C": {"device_alias": "Board C", "chip": "ESP8266EX", "flash_bytes": 4194304,
                    "firmware": "sdr8266-rawburst", "version": "0.1.5", "app_image_sha256": RESTORE_HASHES["Board C"], "radio": "off"},
    }
    state_template = {
        "schema": "sdr8266-e4-holdout-device-state-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "plan_sha256": plan_hash,
        "boards": boards,
    }
    preflight_value = {**state_template, "phase": "preflight", "created_utc": "2026-12-03T03:59:00Z"}
    postrun_value = {**state_template, "phase": "postrun", "created_utc": "2026-12-03T05:00:00Z"}
    preflight_hash, _ = _write_json(root / preflight, preflight_value)
    postrun_hash, _ = _write_json(root / postrun, postrun_value)
    rx_install = Path("session") / "receiver-install.json"
    tx_install = Path("session") / "source-install.json"
    rx_install_hash, _ = _write_json(root / rx_install, {
        "schema": "sdr8266-e4-holdout-install-v1", "claim_class": "PHYSICAL", "result": "PASS",
        "plan_sha256": plan_hash, "device_alias": "Board A", "chip": "ESP8266EX",
        "firmware": "sdr8266-rx-iqest", "version": "0.1.10", "write_result": "PASS",
        "readback_verified": True, "target_image_sha256": RX_TARGET_SHA256,
        "readback_image_sha256": RX_TARGET_SHA256, "original_app_image_sha256": RESTORE_HASHES["Board A"],
    })
    tx_install_hash, _ = _write_json(root / tx_install, {
        "schema": "sdr8266-e4-holdout-install-v1", "claim_class": "PHYSICAL", "result": "PASS",
        "plan_sha256": plan_hash, "device_alias": "Board B", "chip": "ESP8266EX",
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.16", "write_result": "PASS",
        "readback_verified": True, "target_image_sha256": TX_TARGET_SHA256,
        "readback_image_sha256": TX_TARGET_SHA256, "original_app_image_sha256": RESTORE_HASHES["Board B"],
    })
    return {
        "receiver_board": "Board A",
        "source_board": "Board B",
        "idle_board": "Board C",
        "identities_verified": True,
        "preflight_all_radios_off": True,
        "postrun_all_radios_off": True,
        "original_images_restored_and_read_back": True,
        "geometry": {
            "station_aliases": {"left": "Board A", "middle": "Board B", "right": "Board C"},
            "receiver_position": "left of middle source by one antenna-centre interval",
            "antenna_center_spacing_cm": 31,
            "pcb_edge_gap_cm": 29,
            "antenna_traces_same_direction": True,
            "boards_face": "down",
            "surface": "artexed gypsum board ceiling",
            "steel_rail_below_cm_approximately": 20,
            "nearby_power_cable": "operator reports close and parallel to the antenna line, supplying a couple of amps; clearance and parallel length not measured",
            "cable_route": "synthetic fixture; no physical setup",
        },
        "firmware": {
            "receiver": "sdr8266-rx-iqest 0.1.10",
            "source": "sdr8266-tx-fixed-2412 0.1.16",
            "idle_board_radio_off": True,
            "receiver_image_sha256": RX_TARGET_SHA256,
            "source_image_sha256": TX_TARGET_SHA256,
            "idle_image_sha256": RESTORE_HASHES["Board C"],
            "receiver_original_image_sha256": RESTORE_HASHES["Board A"],
            "source_original_image_sha256": RESTORE_HASHES["Board B"],
            "idle_original_image_sha256": RESTORE_HASHES["Board C"],
        },
        "preflight_receipt": {"path": preflight.as_posix(), "sha256": preflight_hash},
        "postrun_receipt": {"path": postrun.as_posix(), "sha256": postrun_hash},
        "receiver_install_receipt": {"path": rx_install.as_posix(), "sha256": rx_install_hash},
        "source_install_receipt": {"path": tx_install.as_posix(), "sha256": tx_install_hash},
    }


class ProspectiveHoldoutReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory(prefix="sdr8266-e4-holdout-")
        cls.root = Path(cls.temporary.name)
        cls.synthesis = cls.root / "synthetic-synthesis"
        cls.synthesis.mkdir()
        archive = json.loads((ROOT / "research/receiver-inference-002/archive.json").read_text(encoding="utf-8"))
        inputs = json.loads((ROOT / "evidence/derived/sdr-renaissance-001/dsp-inputs.json").read_text(encoding="utf-8"))
        input_by_path = {
            row["path"]: row
            for row in inputs["receivers"]
            if row.get("label") == "randomized_matrix"
        }
        for row in archive["records"]:
            if row.get("format") != "e4u32" or row.get("group") != "randomized_matrix":
                continue
            input_row = input_by_path[row["path"]]
            historical_sidecar = json.loads((HISTORICAL_SOURCE / input_row["capture"]).read_text(encoding="utf-8"))
            metadata_name = historical_sidecar["e4_series"]["metadata_file"]
            metadata_relative = (Path(row["path"]).parent / metadata_name).as_posix()
            for relative in (row["path"], metadata_relative, input_row["capture"]):
                destination = cls.synthesis / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(HISTORICAL_SOURCE / relative, destination)
        cls.plan = cls.root / "plan.json"
        cls.templates = cls.root / "templates.json"
        shutil.copyfile(PLAN, cls.plan)
        shutil.copyfile(TEMPLATES, cls.templates)
        plan_data = json.loads(cls.plan.read_text(encoding="utf-8"))
        plan_hash = canonical_text_sha256(cls.plan.read_bytes())
        records = [_write_capture(cls.synthesis, planned, plan_hash) for planned in plan_data["schedule"]]
        cls.manifest = cls.root / "manifest.json"
        manifest = {
            "schema": "sdr8266-e4-prospective-holdout-captures-v1",
            "plan_sha256": plan_hash,
            "session": _session(cls.synthesis, plan_hash),
            "records": records,
        }
        _write_json(cls.manifest, manifest)
        cls.replay = cls.root / "replay.json"
        result = subprocess.run(
            [
                "node",
                str(TOOL),
                "replay",
                str(cls.replay),
                str(cls.plan),
                str(cls.manifest),
                str(cls.templates),
                str(cls.synthesis),
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise AssertionError("synthetic replay failed:\n" + result.stdout + result.stderr)
        cls.report = json.loads(cls.replay.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temporary.cleanup()

    def test_synthetic_replay_separates_integrity_recovery_shape_and_source_gates(self) -> None:
        self.assertFalse(self.report["hardware_accessed_by_replay"])
        self.assertFalse(self.report["radio_emission_by_replay"])
        self.assertEqual(self.report["input_counts"], {"records": 36, "active": 18, "off": 18})
        self.assertEqual(self.report["integrity_gate"], "PASS")
        self.assertEqual(self.report["source_state_gate"], "PASS")
        self.assertEqual(self.report["exact_frame_recovery"]["active_exact_frame_and_crc"], 18)
        self.assertEqual(self.report["exact_frame_recovery"]["off_exact_expected_frame_and_crc"], 0)
        self.assertEqual(self.report["shape_gate"]["profile_specificity_randomization"]["assignments"], 720)
        self.assertGreater(self.report["shape_gate"]["profile_specificity_randomization"]["statistic_mean_active_profile_margin"], 0.0)
        self.assertLessEqual(self.report["shape_gate"]["profile_specificity_randomization"]["p_value_active_profile_margin_one_sided"], 0.05)
        self.assertEqual(self.report["shape_gate"]["secondary_source_state_association"]["assignments"], 8000)
        self.assertEqual(self.report["shape_gate"]["valid_matched_pairs"], 18)
        self.assertGreater(self.report["shape_gate"]["profile_specificity_randomization"]["statistic_mean_active_minus_off_profile_margin"], 0.0)
        self.assertLessEqual(self.report["shape_gate"]["profile_specificity_randomization"]["p_value_one_sided"], 0.05)
        self.assertLessEqual(self.report["shape_gate"]["secondary_source_state_association"]["p_value_one_sided"], 0.05)
        self.assertEqual(self.report["shape_gate"]["status"], "PASS")
        self.assertTrue(all("raw_scalar" in row for row in self.report["records"]))

    def test_independent_python_oracle_reproduces_synthetic_replay(self) -> None:
        verified = verify_replay(
            self.synthesis,
            ROOT,
            self.plan,
            self.manifest,
            self.templates,
            self.replay,
        )
        self.assertEqual(verified["status"], "PASS")
        self.assertEqual(verified["records"], 36)
        self.assertEqual(verified["pairs"], 18)
        self.assertEqual(verified["active_exact_frame_and_crc"], 18)
        self.assertEqual(verified["off_exact_expected_frame_and_crc"], 0)
        self.assertEqual(verified["profile_randomization_assignments"], 720)
        self.assertEqual(verified["source_state_randomization_assignments"], 8000)

    def test_mutated_tx_state_is_rejected_before_analysis(self) -> None:
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        target = manifest["records"][0]
        state_path = self.synthesis / target["source_state"]["path"]
        original_state = state_path.read_bytes()
        binding_path = self.synthesis / target["binding"]["path"]
        original_binding = binding_path.read_bytes()
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["post_info"]["firmware"]["tx_window_ms"] = 1
        state_bytes = (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8")
        state_path.write_bytes(state_bytes)
        target["source_state"]["sha256"] = _sha(state_bytes)
        binding = json.loads(binding_path.read_text(encoding="utf-8"))
        binding["source_state"]["sha256"] = _sha(state_bytes)
        binding_hash, _ = _write_json(binding_path, binding)
        target["binding"]["sha256"] = binding_hash
        mutated_manifest = self.root / "mutated-manifest.json"
        _write_json(mutated_manifest, manifest)
        output = self.root / "mutated-replay.json"
        try:
            result = subprocess.run(
                [
                    "node",
                    str(TOOL),
                    "replay",
                    str(output),
                    str(self.plan),
                    str(mutated_manifest),
                    str(self.templates),
                    str(self.synthesis),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("TX not positively verified off", result.stderr)
            self.assertFalse(output.exists())
        finally:
            state_path.write_bytes(original_state)
            binding_path.write_bytes(original_binding)

    def test_semantically_invalid_preflight_receipt_is_rejected(self) -> None:
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        reference = manifest["session"]["preflight_receipt"]
        receipt_path = self.synthesis / reference["path"]
        original_receipt = receipt_path.read_bytes()
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["boards"]["Board A"]["radio"] = "on"
        digest, _ = _write_json(receipt_path, receipt)
        reference["sha256"] = digest
        mutated_manifest = self.root / "bad-preflight-manifest.json"
        _write_json(mutated_manifest, manifest)
        output = self.root / "bad-preflight-replay.json"
        try:
            result = subprocess.run(
                ["node", str(TOOL), "replay", str(output), str(self.plan), str(mutated_manifest),
                 str(self.templates), str(self.synthesis)],
                cwd=ROOT, check=False, capture_output=True, text=True, timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not verify restored original image and radio-off state", result.stderr)
        finally:
            receipt_path.write_bytes(original_receipt)

    def test_capture_label_cannot_be_reassigned_after_schedule(self) -> None:
        manifest = json.loads(self.manifest.read_text(encoding="utf-8"))
        manifest["records"][0]["role"] = "active" if manifest["records"][0]["role"] == "off" else "off"
        mutated_manifest = self.root / "relabelled-manifest.json"
        _write_json(mutated_manifest, manifest)
        output = self.root / "relabelled-replay.json"
        result = subprocess.run(
            ["node", str(TOOL), "replay", str(output), str(self.plan), str(mutated_manifest),
             str(self.templates), str(self.synthesis)],
            cwd=ROOT, check=False, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("capture manifest row does not match frozen schedule", result.stderr)

    def test_generic_active_pattern_does_not_pass_profile_specificity_gate(self) -> None:
        plan_data = json.loads(self.plan.read_text(encoding="utf-8"))
        grouped: dict[str, list[dict]] = {}
        for row in plan_data["schedule"]:
            grouped.setdefault(row["pair_id"], []).append(row)
        pairs = []
        for pair_id, members in grouped.items():
            active_first = members[0]["active_first"]
            active = next(row for row in members if row["role"] == "active")
            off = next(row for row in members if row["role"] == "off")
            active_scores = {str(profile): 0.9 + active["block"] * 0.0001 for profile in (0, 1, 2)}
            off_scores = {str(profile): 0.1 + off["block"] * 0.0001 for profile in (0, 1, 2)}
            pairs.append({
                "pair_id": pair_id,
                "block": active["block"],
                "pair_index_in_block": active["pair_index_in_block"],
                "profile": active["profile"],
                "active_first": active_first,
                "first_score": active_scores[str(active["profile"])] if active_first else off_scores[str(active["profile"])],
                "second_score": off_scores[str(off["profile"])] if active_first else active_scores[str(active["profile"])],
                "active_score": active_scores[str(active["profile"])],
                "off_score": off_scores[str(off["profile"])],
                "active_correlations_by_profile": active_scores,
                "off_correlations_by_profile": off_scores,
            })
        source = _exact_source_state_randomization(pairs)
        profile = _exact_profile_order_randomization(pairs, plan_data)
        self.assertLessEqual(source["p_value_one_sided"], 0.05)
        self.assertEqual(profile["statistic_mean_active_profile_margin"], 0.0)
        self.assertEqual(profile["statistic_mean_active_minus_off_profile_margin"], 0.0)
        self.assertEqual(profile["assignments"], 720)
        self.assertEqual(profile["p_value_one_sided"], 1.0)

        off_inversion_pairs = []
        for pair in pairs:
            active_scores = {str(profile_id): 0.9 for profile_id in (0, 1, 2)}
            off_scores = {
                str(profile_id): (0.2 if profile_id == pair["profile"] else 0.7)
                for profile_id in (0, 1, 2)
            }
            off_inversion_pairs.append({**pair,
                                        "active_correlations_by_profile": active_scores,
                                        "off_correlations_by_profile": off_scores})
        off_inversion = _exact_profile_order_randomization(off_inversion_pairs, plan_data)
        self.assertEqual(off_inversion["statistic_mean_active_profile_margin"], 0.0)
        self.assertGreater(off_inversion["statistic_mean_active_minus_off_profile_margin"], 0.0)
        self.assertLessEqual(off_inversion["p_value_one_sided"], 0.05)
        self.assertFalse(
            off_inversion["statistic_mean_active_profile_margin"] > 0
            and off_inversion["p_value_active_profile_margin_one_sided"] <= 0.05
            and off_inversion["statistic_mean_active_minus_off_profile_margin"] > 0
            and off_inversion["p_value_one_sided"] <= 0.05
        )

        weak_active_pairs = []
        assigned_first_slot = plan_data["design"]["profile_order_by_block"][0]["profile_order"][0]
        for pair in off_inversion_pairs:
            active_scores = {
                str(profile_id): (
                    0.501 if pair["block"] == 1 and pair["pair_index_in_block"] == 1
                    and profile_id == assigned_first_slot else 0.5
                )
                for profile_id in (0, 1, 2)
            }
            weak_active_pairs.append({**pair, "active_correlations_by_profile": active_scores})
        weak_active = _exact_profile_order_randomization(weak_active_pairs, plan_data)
        self.assertAlmostEqual(weak_active["statistic_mean_active_profile_margin"], 0.001 / 18)
        self.assertAlmostEqual(weak_active["p_value_active_profile_margin_one_sided"], 1 / 3)
        self.assertGreater(weak_active["statistic_mean_active_minus_off_profile_margin"], 0)
        self.assertLessEqual(weak_active["p_value_one_sided"], 0.05)
        self.assertFalse(
            weak_active["statistic_mean_active_profile_margin"] > 0
            and weak_active["p_value_active_profile_margin_one_sided"] <= 0.05
            and weak_active["statistic_mean_active_minus_off_profile_margin"] > 0
            and weak_active["p_value_one_sided"] <= 0.05
        )

    def test_realpath_symlink_escape_is_rejected_when_supported(self) -> None:
        outside = self.root / "outside.e4u32"
        source_record = self.manifest_data["records"][0]
        original = self.synthesis / source_record["raw"]["path"]
        shutil.copyfile(original, outside)
        escaped = Path("escape") / "linked.e4u32"
        try:
            (self.synthesis / escaped).parent.mkdir(parents=True, exist_ok=True)
            (self.synthesis / escaped).symlink_to(outside)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"host cannot create a symlink: {error}")
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        target = manifest["records"][0]
        target["raw"]["path"] = escaped.as_posix()
        binding_path = self.synthesis / target["binding"]["path"]
        original_binding = binding_path.read_bytes()
        binding = json.loads(binding_path.read_text(encoding="utf-8"))
        binding["raw"]["path"] = escaped.as_posix()
        binding_hash, _ = _write_json(binding_path, binding)
        target["binding"]["sha256"] = binding_hash
        mutated_manifest = self.root / "symlink-manifest.json"
        _write_json(mutated_manifest, manifest)
        output = self.root / "symlink-replay.json"
        try:
            result = subprocess.run(
                ["node", str(TOOL), "replay", str(output), str(self.plan), str(mutated_manifest),
                 str(self.templates), str(self.synthesis)],
                cwd=ROOT, check=False, capture_output=True, text=True, timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("evidence path escapes root", result.stderr)
        finally:
            binding_path.write_bytes(original_binding)
            (self.synthesis / escaped).unlink(missing_ok=True)

    @property
    def manifest_data(self) -> dict:
        return json.loads(self.manifest.read_text(encoding="utf-8"))

    @property
    def manifest_path(self) -> Path:
        return self.manifest


if __name__ == "__main__":
    unittest.main()
