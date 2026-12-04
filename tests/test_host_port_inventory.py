from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.host_port_inventory import (  # noqa: E402
    HostPortInventoryError,
    build_receipt,
    create_inventory_receipt,
    parse_pnp_json,
    query_present_ports,
    validate_output_path,
)


def device(name: str, vid_pid: str, suffix: str, status: str = "OK") -> dict[str, str]:
    return {
        "FriendlyName": name,
        "Status": status,
        "InstanceId": f"USB\\VID_{vid_pid[:4]}&PID_{vid_pid[5:]}\\{suffix}",
    }


RECORDED_PORTS = [
    device("USB-SERIAL CH340 (COM12)", "1A86:7523", "PRIVATE-USB-SUFFIX-12"),
    device("USB Serial Device (COM16)", "303A:1001", "PRIVATE-S3-SUFFIX-16"),
    device("USB-SERIAL CH340 (COM21)", "1A86:7523", "PRIVATE-USB-SUFFIX-21"),
    device("USB-SERIAL CH340 (COM24)", "1A86:7523", "PRIVATE-USB-SUFFIX-24"),
    device("USB Serial Device (COM27)", "303A:1001", "PRIVATE-S3-SUFFIX-27"),
    device("USB-SERIAL CH340 (COM28)", "1A86:7523", "PRIVATE-USB-SUFFIX-28"),
]


def powershell_payload(rows: object = RECORDED_PORTS) -> str:
    return json.dumps(rows)


class HostPortInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo_root = Path(self.temp.name)
        self.evidence_root = self.repo_root / "evidence" / "physical" / "receiver-inference-002"
        self.evidence_root.mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_recorded_ports_are_candidates_or_excluded_without_board_assignment(self) -> None:
        rows = parse_pnp_json(powershell_payload())
        receipt = build_receipt(
            rows,
            observed_at_utc=datetime(2026, 12, 4, 11, 4, 11, tzinfo=timezone.utc),
        )

        self.assertEqual([row["port"] for row in rows],
                         ["COM12", "COM16", "COM21", "COM24", "COM27", "COM28"])
        candidates = [row["port"] for row in rows
                      if row["classification"] == "CH340_CANDIDATE_PENDING_INFO"]
        self.assertEqual(candidates, ["COM12", "COM21", "COM24", "COM28"])
        excluded = [row["port"] for row in rows
                    if row["classification"] == "EXCLUDED_ESP32_S3_CLASS"]
        self.assertEqual(excluded, ["COM16", "COM27"])
        self.assertEqual(receipt["ch340_candidate_ports"], candidates)
        self.assertEqual(receipt["excluded_s3_ports"], excluded)
        self.assertEqual(receipt["observed_at_utc"], "2026-12-04T11:04:11.000Z")
        self.assertTrue(all(row["serial_endpoint_opened"] is False for row in rows))
        self.assertFalse(receipt["serial_endpoints_opened"])
        self.assertFalse(receipt["radio_state_observed"])
        self.assertFalse(receipt["rf_command_sent"])
        self.assertNotIn("board", receipt)
        self.assertFalse(any("board" in row or "historical_alias" in row for row in rows))

    def test_unique_instance_suffixes_and_custom_friendly_names_are_not_persisted(self) -> None:
        private_name = "MY PRIVATE DEVICE LABEL USB-SERIAL (COM12)"
        rows = parse_pnp_json(powershell_payload([
            device(private_name, "1A86:7523", "PRIVATE-USB-SUFFIX-12"),
        ]))
        receipt = build_receipt(rows)
        serialized = json.dumps(receipt)

        self.assertNotIn("InstanceId", serialized)
        self.assertNotIn("PRIVATE-USB-SUFFIX", serialized)
        self.assertNotIn("PRIVATE-S3-SUFFIX", serialized)
        self.assertNotIn(private_name, serialized)
        self.assertNotIn("friendlyname", serialized.casefold())
        self.assertIn('"vid_pid": "1A86:7523"', json.dumps(receipt["ports"][0]))

    def test_unknown_vid_pid_is_retained_without_guessing_device_family(self) -> None:
        rows = parse_pnp_json(powershell_payload([
            device("Unknown serial bridge (COM33)", "ABCD:1234", "PRIVATE-UNKNOWN-ID"),
            {
                "FriendlyName": "Ports-class device without COM locator",
                "Status": "OK",
                "InstanceId": "ROOT\\PORTSCLASS\\PRIVATE-SUFFIX",
            },
        ]))

        self.assertEqual(rows[0]["port"], "COM33")
        self.assertEqual(rows[0]["vid_pid"], "ABCD:1234")
        self.assertEqual(rows[0]["classification"], "UNKNOWN")
        self.assertIsNone(rows[1]["port"])
        self.assertIsNone(rows[1]["vid_pid"])
        self.assertEqual(rows[1]["classification"], "UNKNOWN")

    def test_query_uses_only_present_ports_pnp_and_never_calls_a_serial_api(self) -> None:
        calls: list[tuple[list[str], dict[str, object]]] = []

        def fake_run(command: list[str], **kwargs: object) -> SimpleNamespace:
            calls.append((command, kwargs))
            return SimpleNamespace(returncode=0, stdout=powershell_payload())

        rows = query_present_ports(run=fake_run)
        command, kwargs = calls[0]
        query = command[-1]

        self.assertEqual(len(calls), 1)
        self.assertEqual(command[:4], ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"])
        self.assertIn("Get-PnpDevice -Class Ports -PresentOnly", query)
        self.assertNotIn("Win32_SerialPort", query)
        self.assertNotIn("Get-CimInstance", query)
        self.assertNotIn("SerialPort", query)
        self.assertFalse(kwargs["shell"])
        self.assertTrue(kwargs["capture_output"])
        self.assertEqual(len(rows), 6)
        self.assertNotIn(".Open", query)
        self.assertNotIn(".Write", query)
        self.assertNotIn("serial.Serial", query)

    def test_invalid_json_and_duplicate_com_locators_fail_closed(self) -> None:
        with self.assertRaisesRegex(HostPortInventoryError, "invalid JSON"):
            parse_pnp_json("not-json")
        with self.assertRaisesRegex(HostPortInventoryError, "duplicate COM"):
            parse_pnp_json(powershell_payload([
                device("CH340 A (COM12)", "1A86:7523", "ONE"),
                device("CH340 B (COM12)", "1A86:7523", "TWO"),
            ]))

    def test_pnp_query_failure_creates_no_receipt_and_does_not_leak_stderr(self) -> None:
        output = "evidence/physical/receiver-inference-002/host-port-inventory-test.json"
        run = Mock(return_value=SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="private unique USB instance value",
        ))

        with self.assertRaisesRegex(HostPortInventoryError, "query failed") as context:
            create_inventory_receipt(
                output,
                evidence_root=self.evidence_root,
                repo_root=self.repo_root,
                run=run,
            )

        self.assertNotIn("private unique", str(context.exception))
        self.assertFalse((self.evidence_root / "host-port-inventory-test.json").exists())
        run.assert_called_once()

    def test_invalid_pnp_json_creates_no_receipt(self) -> None:
        output = "evidence/physical/receiver-inference-002/invalid-pnp.json"
        run = Mock(return_value=SimpleNamespace(
            returncode=0,
            stdout="not-json",
            stderr="",
        ))

        with self.assertRaisesRegex(HostPortInventoryError, "invalid JSON"):
            create_inventory_receipt(
                output,
                evidence_root=self.evidence_root,
                repo_root=self.repo_root,
                run=run,
            )

        self.assertFalse((self.evidence_root / "invalid-pnp.json").exists())

    def test_output_path_must_be_new_and_inside_evidence_root(self) -> None:
        existing = self.evidence_root / "existing.json"
        existing.write_text("leave unchanged", encoding="utf-8")
        with self.assertRaisesRegex(HostPortInventoryError, "overwrite"):
            validate_output_path(
                existing,
                evidence_root=self.evidence_root,
                repo_root=self.repo_root,
            )
        with self.assertRaisesRegex(HostPortInventoryError, "inside evidence"):
            validate_output_path(
                self.repo_root / "outside.json",
                evidence_root=self.evidence_root,
                repo_root=self.repo_root,
            )
        self.assertEqual(existing.read_text(encoding="utf-8"), "leave unchanged")

    def test_path_failure_does_not_run_pnp_query(self) -> None:
        run = Mock(side_effect=AssertionError("query must not run for invalid output"))
        with self.assertRaises(HostPortInventoryError):
            create_inventory_receipt(
                self.repo_root / "outside.json",
                evidence_root=self.evidence_root,
                repo_root=self.repo_root,
                run=run,
            )
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
