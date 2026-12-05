from __future__ import annotations

import hashlib
import sys
import unittest
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_source_association_002_gate import (
    GATE_QUERY_COMMAND,
    _query_id,
    attach_gate_query_evidence,
    query_gate,
    validate_gate_query_evidence,
)
from tools import record_iqest_source_association_002_gate as receipt_tool


class FakeSerial:
    def __init__(self, response: bytes, write_result: int | None = None) -> None:
        self.response = response
        self.written: list[bytes] = []
        self.write_result = write_result

    def reset_input_buffer(self) -> None:
        pass

    def write(self, payload: bytes) -> int:
        self.written.append(payload)
        return len(payload) if self.write_result is None else self.write_result

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.response


def _evidence(context: str, phase: str, *, version: str = "0.1.19") -> dict:
    response = b"TG 0 0 0 0 63\r\n" if version == "0.1.19" else b"TG 0 0 0 0\r\n"
    proof = {
        "schema": "sdr8266-iqest-source-association-002-gate-query-v1",
        "result": "PASS", "command": "TX GATE?",
        "command_bytes_hex": GATE_QUERY_COMMAND.hex().upper(),
        "command_bytes_written": len(GATE_QUERY_COMMAND),
        "port_locator": "COM2", "firmware_version": version,
        "response_line": response.decode("ascii").strip(),
        "response_bytes_hex": response.hex().upper(),
        "response_bytes_sha256": hashlib.sha256(response).hexdigest().upper(),
        "query_started_monotonic_ns": 100, "response_received_monotonic_ns": 200,
        "clock_domain": "host perf_counter_ns around serial API calls",
        "timestamps_are_wire_times": False, "gate_off_verified": True,
        "receipt_context": context, "phase": phase,
        "query_id": None,
    }
    proof["query_id"] = _query_id(proof)
    return proof


class IQestSourceAssociation002GateTests(unittest.TestCase):
    def test_query_hook_records_actual_written_command_and_response(self) -> None:
        ser = FakeSerial(b"TG 0 0 0 0 63\r\n")
        proof = query_gate(
            ser, port="COM2", firmware_version="0.1.19",
            receipt_context="run-001:runtime", phase="runtime",
        )
        self.assertEqual(ser.written, [b"TX GATE?\n"])
        self.assertEqual(proof["command_bytes_written"], 9)
        self.assertEqual(proof["response_line"], "TG 0 0 0 0 63")
        self.assertFalse(proof["timestamps_are_wire_times"])

    def test_short_write_does_not_qualify(self) -> None:
        ser = FakeSerial(b"TG 0 0 0 0 63\r\n", write_result=4)
        with self.assertRaisesRegex(RuntimeError, "did not prove safe-off"):
            query_gate(
                ser, port="COM2", firmware_version="0.1.19",
                receipt_context="run-001:runtime", phase="runtime",
            )

    def test_missing_or_replayed_evidence_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "evidence is missing"):
            validate_gate_query_evidence(None, port="COM2", firmware_version="0.1.19")
        proof = _evidence("run-old:runtime", "runtime")
        with self.assertRaisesRegex(ValueError, "does not bind the exact command"):
            validate_gate_query_evidence(
                proof, port="COM2", firmware_version="0.1.19",
                receipt_context="run-new:runtime", phase="runtime",
            )

    def test_attach_hook_binds_evidence_to_session_and_role(self) -> None:
        receipt = {
            "ports_by_board": {"Board A": "COM1", "Board B": "COM2", "Board C": "COM3"},
            "devices_by_board": {"Board B": {
                "firmware_status": {"version": "0.1.19"},
                "gate_response": "TG 0 0 0 0 63",
            }},
        }
        proof = _evidence("run-002:runtime", "runtime")
        attached = attach_gate_query_evidence(
            receipt, proof, session_id="run-002", phase="runtime",
        )
        self.assertEqual(attached["gate_query_session_id"], "run-002")
        self.assertEqual(attached["devices_by_board"]["Board B"]["gate_query_evidence"], proof)

    def test_versioned_receipt_tool_requeries_and_writes_bound_runtime_receipt(self) -> None:
        physical = ROOT / "evidence" / "physical" / "iqest-source-association-002"
        physical.mkdir(parents=True, exist_ok=True)
        serial = FakeSerial(b"TG 0 0 0 0 63\r\n")
        source = {
            "schema": "sdr8266-iqest-source-association-preflight-v1",
            "result": "PASS", "s3_endpoints_opened": False,
            "ports_by_board": {"Board A": "COM1", "Board B": "COM2", "Board C": "COM3"},
            "serial_ports_opened": ["COM1", "COM2", "COM3"],
            "devices_by_board": {
                "Board A": {"firmware_status": {"version": "0.1.3"}},
                "Board B": {"firmware_status": {"version": "0.1.19"},
                            "gate_response": "TG 0 0 0 0 63"},
                "Board C": {"firmware_status": {"version": "0.2.2-rawreg"}},
            },
        }
        with tempfile.TemporaryDirectory(dir=physical) as temp:
            preflight = Path(temp) / "preflight.json"
            output = Path(temp) / "runtime-with-gate.json"
            import json
            preflight.write_text(json.dumps(source), encoding="utf-8")
            with patch.object(receipt_tool, "_connect", return_value=nullcontext(serial)), \
                    patch.object(receipt_tool, "_read_tx_info", return_value={
                        "chip": "ESP8266EX", "version": "0.1.19", "radio": "off",
                        "tx_window_ms": 0, "shutdown_checks_passed": True,
                    }), \
                    patch.object(receipt_tool, "_safe_shutdown", return_value=True):
                result = receipt_tool.record_gate_receipt(
                    preflight, output, session_id="session-test", phase="runtime",
                )
            self.assertTrue(output.is_file())
            self.assertEqual(serial.written, [b"TX GATE?\n"])
            self.assertEqual(result["gate_query_session_id"], "session-test")
            self.assertEqual(result["devices_by_board"]["Board B"]["gate_query_evidence"][
                "receipt_context"], "session-test:runtime")


if __name__ == "__main__":
    unittest.main()
