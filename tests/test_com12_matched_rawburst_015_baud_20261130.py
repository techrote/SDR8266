from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.analyze_com12_matched_rawburst_015_baud_20261130 import (  # noqa: E402
    ROOT as ANALYZER_ROOT,
    analyze,
)


SOURCE_LABEL = "source-off transport check; no RF stimulus commanded"
SOURCE_SCOPE = (
    "no host-controlled source command was issued; ambient RF presence was not characterized"
)


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def _make_group(directory: Path, *, baud: int, version: str = "0.1.5",
                source_off: bool = True) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    durations = (100.0, 110.0, 120.0) if baud == 115200 else (40.0, 45.0, 50.0)
    for index, duration in enumerate(durations, start=1):
        name = f"capture-{index:02d}.cap20"
        # Opaque deterministic bytes: the analyzer must not unpack CAP20 words.
        payload = bytes([index + (0 if baud == 115200 else 8)]) * 5120
        payload_path = directory / name
        payload_path.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest().upper()
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        receipt = {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL-FINITE-RAWBURST",
            "result": "PASS",
            "capture_port": "COM12",
            "device": {
                "firmware": "sdr8266-rawburst",
                "version": version,
                "chip": "ESP8266EX",
                "cpu_mhz": 160,
                "flash_bytes": 4_194_304,
                "capture_map_safe": True,
            },
            "serial_baud": baud,
            "serial_format": "8N1",
            "serial_baud_validation": "firmware-reported",
            "channel": 1,
            "sample_count": 2048,
            "received_sample_count": 2048,
            "sample_rate_hz_user_supplied": 40_000_000.0,
            "sample_rate_is_physical_measurement": False,
            "payload_file": payload_path.as_posix(),
            "payload_bytes": 5120,
            "payload_sha256": digest,
            "payload_crc32_expected": f"{crc:08X}",
            "payload_crc32_actual": f"{crc:08X}",
            "capture_end_checks": {
                "changed": 2048,
                "outside": 0,
                "guard": 0,
                "radio_off": 1,
            },
            "radio_state_after_capture": "off",
            "source_label": SOURCE_LABEL,
            "source_state_scope": SOURCE_SCOPE,
            "source_rf_stimulus_commanded_by_capture_host": not source_off,
            "source_pll_offset_units_requested": 0,
            "receiver_pll_offset_units_requested": 0,
            "transport_timing": {
                "start_event": "host wrote CAP20 request line",
                "payload_complete_ms": duration,
                "request_to_payload_effective_kbps": 5120 * 8 / duration,
                "scope": "includes capture and host scheduling; not pure UART baud goodput",
            },
        }
        if not source_off:
            receipt["source_control"] = {"start": "synthetic historical source-on fixture"}
        _write_json(directory / f"{name}.capture.json", receipt)


def _write_run_order(path: Path, low: Path, high: Path) -> None:
    schedule = (
        (1, 1, 115200, "115200", "capture-01.cap20"),
        (2, 1, 460800, "460800", "capture-01.cap20"),
        (3, 2, 460800, "460800", "capture-02.cap20"),
        (4, 2, 115200, "115200", "capture-02.cap20"),
        (5, 3, 115200, "115200", "capture-03.cap20"),
        (6, 3, 460800, "460800", "capture-03.cap20"),
    )
    group_dirs = {"115200": low, "460800": high}
    entries = []
    for sequence_index, pair_index, baud, group, capture_file in schedule:
        receipt_path = group_dirs[group] / f"{capture_file}.capture.json"
        entries.append({
            "sequence_index": sequence_index,
            "pair_index": pair_index,
            "baud": baud,
            "group": group,
            "capture_file": capture_file,
            "capture_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest().upper(),
        })
    _write_json(path, {
        "schema": "sdr8266-com12-matched-rawburst-015-source-off-run-order/1",
        "result": "PASS",
        "port": "COM12",
        "firmware_version": "0.1.5",
        "cpu_mhz": 160,
        "channel": 1,
        "sample_count": 2048,
        "source_mode": "source-off",
        "entries": entries,
    })


class MatchedCom12Rawburst015BaudTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.low = self.root / "115200-source-off"
        self.high = self.root / "460800-source-off"
        _make_group(self.low, baud=115200)
        _make_group(self.high, baud=460800)
        self.run_order = self.root / "matched-run-order.json"
        _write_run_order(self.run_order, self.low, self.high)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_matched_groups_validate_and_report_separate_statistics(self) -> None:
        result = analyze(self.low, self.high, self.run_order)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual([group["serial"]["baud"] for group in result["groups"]],
                         [115200, 460800])
        self.assertEqual([group["capture_count"] for group in result["groups"]], [3, 3])
        self.assertEqual(result["groups"][0]["payload_complete_from_CAP20_write_ms"], {
            "minimum": 100.0, "median": 110.0, "maximum": 120.0,
        })
        self.assertAlmostEqual(
            result["groups"][1]["request_to_payload_effective_kbps"]["median"],
            5120 * 8 / 45.0,
        )
        self.assertIn("not a pure UART", result[
            "descriptive_median_effective_payload_rate_ratio_460800_over_115200"][
                "interpretation"])
        self.assertIn("historical 0.1.4", result["limitations"][-1])
        order = result["validated_run_order"]
        self.assertEqual([entry["baud"] for entry in order["entries"]],
                         [115200, 460800, 460800, 115200, 115200, 460800])
        self.assertEqual([entry["pair_index"] for entry in order["entries"]],
                         [1, 1, 2, 2, 3, 3])
        self.assertEqual(len(order["receipt_sha256"]), 64)

    def test_run_order_requires_exact_ab_ba_ab_slots_and_receipt_hashes(self) -> None:
        order = json.loads(self.run_order.read_text(encoding="utf-8"))
        order["entries"][0], order["entries"][1] = order["entries"][1], order["entries"][0]
        _write_json(self.run_order, order)
        with self.assertRaisesRegex(ValueError, "preregistered AB/BA/AB order"):
            analyze(self.low, self.high, self.run_order)

        _write_run_order(self.run_order, self.low, self.high)
        order = json.loads(self.run_order.read_text(encoding="utf-8"))
        order["entries"][5]["capture_file"] = "capture-02.cap20"
        _write_json(self.run_order, order)
        with self.assertRaisesRegex(ValueError, "capture slot is duplicated"):
            analyze(self.low, self.high, self.run_order)

        _write_run_order(self.run_order, self.low, self.high)
        order = json.loads(self.run_order.read_text(encoding="utf-8"))
        order["entries"][5]["capture_receipt_sha256"] = "0" * 64
        _write_json(self.run_order, order)
        with self.assertRaisesRegex(ValueError, "capture receipt SHA-256 mismatch"):
            analyze(self.low, self.high, self.run_order)

    def test_repo_relative_payload_paths_work_outside_repo_cwd(self) -> None:
        with tempfile.TemporaryDirectory(dir=ANALYZER_ROOT) as repo_temp:
            run_root = Path(repo_temp)
            low = run_root / "115200-source-off"
            high = run_root / "460800-source-off"
            _make_group(low, baud=115200)
            _make_group(high, baud=460800)
            for group in (low, high):
                for receipt_path in group.glob("capture-*.cap20.capture.json"):
                    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                    receipt["payload_file"] = Path(receipt["payload_file"]).resolve().relative_to(
                        ANALYZER_ROOT.resolve()).as_posix()
                    _write_json(receipt_path, receipt)

            previous_cwd = Path.cwd()
            with tempfile.TemporaryDirectory() as outside_repo:
                try:
                    os.chdir(outside_repo)
                    run_order = run_root / "matched-run-order.json"
                    _write_run_order(run_order, low, high)
                    result = analyze(low, high, run_order)
                finally:
                    os.chdir(previous_cwd)
        self.assertEqual(result["result"], "PASS")
        self.assertFalse(Path(result["validated_run_order"]["receipt_file"]).is_absolute())

    def test_each_baud_group_requires_exactly_three_capture_pairs(self) -> None:
        (self.low / "capture-03.cap20").unlink()
        with self.assertRaisesRegex(ValueError, "exactly three"):
            analyze(self.low, self.high, self.run_order)

    def test_payload_hash_is_recomputed_from_opaque_bytes(self) -> None:
        payload_path = self.low / "capture-01.cap20"
        payload = bytearray(payload_path.read_bytes())
        payload[0] ^= 0x01
        payload_path.write_bytes(payload)
        receipt_path = self.low / "capture-01.cap20.capture.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        receipt["payload_crc32_expected"] = f"{crc:08X}"
        receipt["payload_crc32_actual"] = f"{crc:08X}"
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            analyze(self.low, self.high, self.run_order)

    def test_wire_crc_receipt_must_match_payload_crc(self) -> None:
        receipt_path = self.high / "capture-02.cap20.capture.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["payload_crc32_expected"] = "00000000"
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "CRC-32 mismatch"):
            analyze(self.low, self.high, self.run_order)

    def test_host_port_and_reported_baud_must_match_group(self) -> None:
        receipt_path = self.low / "capture-01.cap20.capture.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["capture_port"] = "COM21"
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "capture port is not COM12"):
            analyze(self.low, self.high, self.run_order)

        _make_group(self.low, baud=115200)
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["serial_baud"] = 460800
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "UART profile mismatch"):
            analyze(self.low, self.high, self.run_order)

    def test_channel_cpu_count_and_radio_off_gates_are_mandatory(self) -> None:
        receipt_path = self.high / "capture-02.cap20.capture.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["device"]["cpu_mhz"] = 80
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "identity/profile mismatch"):
            analyze(self.low, self.high, self.run_order)

        _make_group(self.high, baud=460800)
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["capture_end_checks"]["radio_off"] = 0
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "radio-off status failed"):
            analyze(self.low, self.high, self.run_order)

        _make_group(self.high, baud=460800)
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["sample_count"] = 2047
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "channel/count/size"):
            analyze(self.low, self.high, self.run_order)

        _make_group(self.high, baud=460800)
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["channel"] = 6
        _write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "channel/count/size"):
            analyze(self.low, self.high, self.run_order)

    def test_historical_firmware_and_source_on_groups_are_rejected(self) -> None:
        _make_group(self.low, baud=115200, version="0.1.4")
        with self.assertRaisesRegex(ValueError, "identity/profile mismatch"):
            analyze(self.low, self.high, self.run_order)

        _make_group(self.low, baud=115200)
        _make_group(self.high, baud=460800, source_off=False)
        with self.assertRaisesRegex(ValueError, "not an explicitly source-off"):
            analyze(self.low, self.high, self.run_order)


if __name__ == "__main__":
    unittest.main()
