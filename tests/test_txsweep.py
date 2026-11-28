import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txsweep import analyze_tx_channel_sweep


FIRST_PASS = [1, 13, 2, 12, 3, 11, 4, 10, 5, 9, 6, 8, 7]
PATTERN = "four 10 ms gated bursts separated by 10 ms gaps"


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_capture(root: Path, name: str, channel: int) -> Path:
    directory = root / "evidence" / "physical" / "tx"
    directory.mkdir(parents=True, exist_ok=True)
    cf32_name = f"{name}.cf32"
    metadata_name = f"{cf32_name}.json"
    wire_name = f"{name}.s26wire"
    e4_name = f"{name}.e4u32"
    e4_metadata_name = f"{e4_name}.json"
    cf32_path = directory / cf32_name
    cf32_path.write_bytes(struct.pack("<ff", 0.125, -0.25) * 2560)
    wire_path = directory / wire_name
    wire_path.write_bytes(f"synthetic wire fixture {name}".encode())
    e4_path = directory / e4_name
    e4_path.write_bytes(struct.pack("<I", 1234) * 640)
    e4_metadata_path = directory / e4_metadata_name
    _write_json(e4_metadata_path, {"sample_count": 640, "format": "u32-le"})
    e4_series = {
        "raw_file": e4_name,
        "raw_sha256": _sha256(e4_path),
        "metadata_file": e4_metadata_name,
        "metadata_sha256": _sha256(e4_metadata_path),
        "sample_count": 640,
        "sample_stride": 4,
    }
    metadata = {
        "format": "complex-f32-le-interleaved-iq",
        "iq_order": "I,Q",
        "sample_count": 2560,
        "sample_rate_hz": 33458.8,
        "estimator_channel": channel,
        "estimator_channel": channel,
        "gap_count": 0,
        "dropped_samples": 0,
        "crc_errors": 0,
        "sequence_gaps": 0,
        "wire_file": wire_name,
        "wire_sha256": _sha256(wire_path),
    }
    _write_json(directory / metadata_name, metadata)
    receipt = {
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "device_alias": "Board A",
        "channel": channel,
        "window_k": 10,
        "requested_samples": 2560,
        "received_samples": 2560,
        "frame_stats": {
            "crc_errors": 0,
            "sequence_gaps": 0,
            "dropped_samples_estimate": 0,
            "dropped_e4_samples_estimate": 0,
            "valid": 80,
            "expected": 80,
        },
        "metadata_file": metadata_name,
        "complex_file": cf32_name,
        "raw_wire_file": wire_name,
        "raw_wire_sha256": _sha256(wire_path),
        "e4_series": e4_series,
    }
    capture_path = directory / f"{name}.capture.json"
    _write_json(capture_path, receipt)
    return capture_path


def _write_comparison(root: Path, order_index: int, channel: int) -> Path:
    directory = root / "evidence" / "physical" / "tx"
    name = f"comparison-{order_index:02d}-ch{channel:02d}"
    baseline_name = f"{name}-baseline"
    active_name = f"{name}-active"
    baseline_path = _write_capture(root, baseline_name, channel)
    active_path = _write_capture(root, active_name, channel)
    baseline = 0.01
    pair_ratio = 10.0 if channel == 1 else 3.0 if channel == 5 else 1.1
    ratio_disposition = "PASS" if pair_ratio >= 2.0 else "INCONCLUSIVE"
    config = {
        "band_scope": "2.4 GHz ISM only",
        "channel": 1,
        "center_frequency_hz": 2_412_000_000,
        "receiver_channel": channel,
        "receiver_sample_count": 2560,
        "receiver_window_k": 10,
        "pattern": PATTERN,
        "tone_code": 0,
        "ask_code": 63,
        "apwr_input_code": 0,
    }
    comparison = {
        "claim_class": "PHYSICAL",
        "device_alias": "Board A",
        "source_device_alias": "Board B",
        "source_channel": 1,
        "receiver_channel": channel,
        "receiver_sample_count": 2560,
        "receiver_window_k": 10,
        "receiver_capture_integrity": "PASS",
        "source_stops_verified": True,
        "baseline_rms_relative": [baseline],
        "active_rms_relative": [baseline * pair_ratio],
        "minimum_active_to_max_baseline_ratio": pair_ratio,
        "relative_estimator_rms_contrast": ratio_disposition,
        "result": ratio_disposition,
        "baseline_captures": [baseline_path.relative_to(root).as_posix()],
        "active_captures": [active_path.relative_to(root).as_posix()],
        "created_utc": f"20261128T1300{order_index:02d}Z",
        "source_controls": [{
            "arm_command_sent": True,
            "arm_response": "TX_ARMED channel=1",
            "start_command_sent": True,
            "start_response": "TX_STARTING pattern=4x10ms-on/10ms-off",
            "start_verified": True,
            "stop_command_sent": True,
            "stop_response": "TX_STOPPED radio=off",
            "stop_verified": True,
            "final_info": {"radio": "off", "shutdown_checks_passed": True},
            "configuration": config,
        }],
    }
    path = directory / f"{name}.comparison.json"
    _write_json(path, comparison)
    return path


def _dataset(root: Path) -> list[Path]:
    schedule = FIRST_PASS + list(reversed(FIRST_PASS))
    return [_write_comparison(root, index, channel)
            for index, channel in enumerate(schedule)]


def _write_post_statuses(root: Path) -> tuple[Path, Path]:
    rx = root / "evidence" / "physical" / "rx" / "board-a-radio-off.json"
    tx = root / "evidence" / "physical" / "tx" / "board-b-radio-off.json"
    rx.parent.mkdir(parents=True, exist_ok=True)
    tx.parent.mkdir(parents=True, exist_ok=True)
    _write_json(rx, {
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "device_alias": "Board A",
        "physical_capture_started": False,
        "rf_stimulus_used": False,
        "firmware": {
            "chip": "ESP8266EX",
            "firmware": "sdr8266-rx-iqest",
            "version": "0.1.4",
            "radio": "off",
            "sdk_mode_off_readback": True,
        },
    })
    _write_json(tx, {
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "device_alias": "Board B",
        "radio_off_verified": True,
        "shutdown_checks_passed": True,
        "firmware": {
            "chip": "ESP8266EX",
            "firmware": "sdr8266-tx-toneburst",
            "version": "0.1.1",
            "radio": "off",
            "tone_gate_off_readback": True,
            "pbus_teardown_ok": True,
            "manual_mode_off_readback": True,
            "wifi_off_readback": True,
        },
    })
    return rx, tx


class TxChannelSweepTests(unittest.TestCase):
    def test_two_reverse_passes_validate_and_aggregate_by_channel(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = _dataset(root)
            rx_status, tx_status = _write_post_statuses(root)

            receipt = analyze_tx_channel_sweep(paths, rx_status, tx_status,
                                               repository_root=root)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["comparison_count"], 26)
        self.assertEqual(receipt["capture_count"], 52)
        self.assertEqual(receipt["source_stop_count"], 26)
        self.assertEqual(len(receipt["post_run_radio_off_status"]), 2)
        self.assertEqual(receipt["channel_schedule"], FIRST_PASS + list(reversed(FIRST_PASS)))
        self.assertEqual(receipt["selectivity_disposition"], "INCONCLUSIVE")
        self.assertEqual(receipt["off_channels_with_any_pair_above_2x"], [5])
        self.assertAlmostEqual(receipt["source_to_maximum_off_channel_ratio"], 10.0 / 3.0)

    def test_modified_wire_bytes_fail_hash_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = _dataset(root)
            rx_status, tx_status = _write_post_statuses(root)
            first_comparison = json.loads(paths[0].read_text(encoding="utf-8"))
            capture_path = root / first_comparison["baseline_captures"][0]
            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            wire_path = capture_path.parent / capture["raw_wire_file"]
            wire_path.write_bytes(b"tampered")

            with self.assertRaisesRegex(ValueError, "wire SHA-256"):
                analyze_tx_channel_sweep(paths, rx_status, tx_status,
                                         repository_root=root)

    def test_second_pass_must_reverse_first_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = _dataset(root)
            rx_status, tx_status = _write_post_statuses(root)
            first_reverse = json.loads(paths[13].read_text(encoding="utf-8"))
            last_reverse = json.loads(paths[-1].read_text(encoding="utf-8"))
            first_reverse["created_utc"] = "20261128T130026Z"
            last_reverse["created_utc"] = "20261128T130027Z"
            _write_json(paths[13], first_reverse)
            _write_json(paths[-1], last_reverse)

            with self.assertRaisesRegex(ValueError, "reverse of the first-pass"):
                analyze_tx_channel_sweep(paths, rx_status, tx_status,
                                         repository_root=root)


if __name__ == "__main__":
    unittest.main()
