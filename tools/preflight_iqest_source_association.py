#!/usr/bin/env python3
"""Identify only the three explicitly selected ESP8266 roles and prove radio-off."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxwire import identify_rx  # noqa: E402
from sdr8266.serialbench import _connect, candidates, validate_candidate  # noqa: E402
from sdr8266.txcontrol import (_holdout_rawburst_info, _read_tx_info, _safe_shutdown,
                               _public_info)  # noqa: E402


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_gate(ser) -> str:
    ser.reset_input_buffer()
    ser.write(b"TX GATE?\n")
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        line = ser.readline().decode("ascii", errors="replace").strip()
        if line.startswith("TG ") or line.startswith("ERR "):
            return line
    raise TimeoutError("Board B did not return TX GATE? telemetry")


def _gate_off(line: str, expected_version: str | None = None) -> bool:
    fields = line.split()
    if expected_version == "0.1.18":
        return fields == ["TG", "0", "0", "0", "0"]
    if expected_version == "0.1.19":
        return (len(fields) == 6 and fields[:3] == ["TG", "0", "0"]
                and all(value.isdecimal() for value in fields[3:]))
    return (fields == ["TG", "0", "0", "0", "0"]
            or (len(fields) == 6 and fields[:3] == ["TG", "0", "0"]
                and all(value.isdecimal() for value in fields[3:])))


def _raw_register_receiver_profile(info: dict | None,
                                   receiver_baud: int = 115200) -> bool:
    if (not isinstance(info, dict)
            or info.get("chip") != "ESP8266EX"
            or info.get("firmware") != "sdr8266-rx-iqest"
            or info.get("version") not in {
                "0.2.0-rawreg", "0.2.1-rawreg", "0.2.2-rawreg", "0.2.3-rawreg"
            }
            or info.get("cpu_mhz") != 160
            or info.get("flash_bytes") != 4 * 1024 * 1024
            or info.get("radio") != "off"
            or info.get("raw_register_capture_supported") is not True
            or info.get("raw_register_output_limit") != 64
            or info.get("raw_register_record_bytes") != 12
            or ("serial_baud" in info and info.get("serial_baud") != receiver_baud)):
        return False
    version = info.get("version")
    if version in {"0.2.1-rawreg", "0.2.2-rawreg", "0.2.3-rawreg"}:
        if info.get("rawreg_accept_ccount_supported") is not True:
            return False
    elif (info.get("rawreg_accept_ccount_supported") is not None
          and info.get("rawreg_accept_ccount_supported") is not False):
        return False
    if version in {"0.2.2-rawreg", "0.2.3-rawreg"}:
        if info.get("rawreg_accept_ack_supported") is not True:
            return False
    else:
        ack_supported = info.get("rawreg_accept_ack_supported")
        if ack_supported is not None and ack_supported is not False:
            return False
    if version == "0.2.3-rawreg":
        return (receiver_baud == 460800
                and info.get("serial_baud") == 460800
                and info.get("rawreg_latency_diagnostics_supported") is True)
    if receiver_baud != 115200:
        return False
    latency_supported = info.get("rawreg_latency_diagnostics_supported")
    if latency_supported is not None and latency_supported is not False:
        return False
    return True


def _validate_output_path(path: Path) -> Path:
    path = path.resolve()
    if not path.is_relative_to(ROOT / "evidence" / "physical"):
        raise ValueError("preflight receipt must be stored under evidence/physical")
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing preflight receipt {path}")
    return path


def _write_receipt(path: Path, receipt: dict) -> None:
    path = _validate_output_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def _update_receipt(path: Path, receipt: dict) -> None:
    path = path.resolve()
    if not path.is_relative_to(ROOT / "evidence" / "physical") or not path.is_file():
        raise ValueError("preflight receipt update target is invalid")
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def run_preflight(port_a: str, port_b: str, port_c: str, output: Path,
                  receiver_baud: int = 115200) -> dict:
    if receiver_baud not in {115200, 460800}:
        raise ValueError("receiver baud must be 115200 or 460800")
    selected = {"Board A": port_a.upper(), "Board B": port_b.upper(),
                "Board C": port_c.upper()}
    if len(set(selected.values())) != 3:
        raise ValueError("Board A, Board B and Board C must use three distinct ports")
    output = _validate_output_path(output)
    available = {row["port"].upper(): row for row in candidates()}
    for board, port in selected.items():
        if port not in available:
            raise ValueError(f"{board} locator {port} is not an enumerated CH340; no serial open was attempted")
        validate_candidate(port)

    enumerated = [
        {"port": row["port"], "description": row.get("description")}
        for row in available.values()
    ]
    receipt: dict = {
        "schema": "sdr8266-iqest-source-association-preflight-v1",
        "claim_class": "PHYSICAL-IDENTITY-AND-RADIO-OFF",
        "created_utc": _timestamp(), "result": "IN_PROGRESS",
        "serial_ports_opened": [port_a.upper(), port_b.upper(), port_c.upper()],
        "ports_by_board": selected,
        "receiver_baud": receiver_baud,
        "enumerated_ch340_candidates": enumerated,
        "not_opened_ch340_candidates": sorted(set(available) - set(selected.values())),
        "s3_endpoints_opened": False,
        "devices_by_board": {}, "failures": [],
        "scope": "Selected ESP8266 INFO/status only; no flash, receiver capture, arm or RF transmission.",
    }
    _write_receipt(output, receipt)
    tx_info = tx_gate = rawburst_a = rx_info = None
    query_errors: list[str] = []
    try:
        try:
            with _connect(port_b, 115200, timeout=0.25) as ser:
                tx_info = _read_tx_info(ser)
                tx_gate = _read_gate(ser)
        except Exception as exc:
            query_errors.append(f"Board B TX identity/status failed on {port_b}: {type(exc).__name__}: {exc}")

        try:
            with _connect(port_a, 115200, timeout=0.25) as ser:
                rawburst_a = _holdout_rawburst_info(ser, timeout_s=2.0)
        except Exception as exc:
            query_errors.append(f"Board A rawburst identity/status failed on {port_a}: {type(exc).__name__}: {exc}")

        try:
            rx_info = identify_rx(port_c, baud=receiver_baud)
        except Exception as exc:
            query_errors.append(f"Board C RX identity/status failed on {port_c}: {type(exc).__name__}: {exc}")
    except KeyboardInterrupt:
        receipt["result"] = "INTERRUPTED"
        receipt["failures"] = ["operator interrupted the selected identity/off preflight"]
        receipt["completed_utc"] = _timestamp()
        _update_receipt(output, receipt)
        raise

    failures = list(query_errors)
    if not isinstance(rawburst_a, dict):
        failures.append("Board A must return a valid rawburst INFO response")
    elif (rawburst_a.get("chip") != "ESP8266EX"
            or rawburst_a.get("firmware") != "sdr8266-rawburst"
            or rawburst_a.get("version") != "0.1.3"
            or rawburst_a.get("cpu_mhz") != 80
            or rawburst_a.get("flash_bytes") != 4 * 1024 * 1024
            or rawburst_a.get("radio") != "off"):
        failures.append("Board A must be rawburst 0.1.3 / 80 MHz / 4 MiB / radio off")
    if (not isinstance(tx_info, dict)
            or tx_info.get("chip") != "ESP8266EX"
            or tx_info.get("firmware") != "sdr8266-tx-fixed-2412"
            or tx_info.get("version") not in {"0.1.18", "0.1.19"}
            or tx_info.get("cpu_mhz") != 80
            or tx_info.get("flash_bytes") != 4 * 1024 * 1024
            or tx_info.get("radio") != "off"
            or tx_info.get("tx_window_ms") != 0
            or not _safe_shutdown(tx_info)
            or not _gate_off(tx_gate or "", str(tx_info.get("version")))):
        failures.append("Board B must be TX fixed 0.1.18/0.1.19 / 80 MHz / safe radio off and gate off")
    if not _raw_register_receiver_profile(rx_info, receiver_baud):
        failures.append("Board C must be a pinned rxrawreg 0.2.x profile / 160 MHz / 4 MiB / radio off with matching timing capabilities")

    receipt.update({
        "result": "INCONCLUSIVE" if query_errors else "PASS" if not failures else "FAIL",
        "completed_utc": _timestamp(),
        "devices_by_board": {
            "Board A": {
                "port_locator": port_a.upper(), "device_alias": "Board A/left Wemos D1 mini",
                "firmware_status": rawburst_a,
                "radio_off_verified": isinstance(rawburst_a, dict) and rawburst_a.get("radio") == "off",
            },
            "Board B": {
                "port_locator": port_b.upper(), "device_alias": "Board B/middle Wemos D1 mini",
                "firmware_status": _public_info(tx_info) if isinstance(tx_info, dict) else None,
                "gate_response": tx_gate,
                "radio_off_verified": (
                    isinstance(tx_info, dict)
                    and tx_info.get("radio") == "off"
                    and _gate_off(tx_gate or "", str(tx_info.get("version")))
                ),
            },
            "Board C": {
                "port_locator": port_c.upper(), "device_alias": "Board C/right Wemos D1 mini",
                "firmware_status": _public_info(rx_info) if isinstance(rx_info, dict) else None,
                "radio_off_verified": isinstance(rx_info, dict) and rx_info.get("radio") == "off",
            },
        },
        "failures": failures,
    })
    _update_receipt(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port-a", required=True, help="freshly mapped Board A CH340 locator")
    parser.add_argument("--port-b", required=True, help="freshly mapped Board B CH340 locator")
    parser.add_argument("--port-c", required=True, help="freshly mapped Board C CH340 locator")
    parser.add_argument("--receiver-baud", type=int, choices=(115200, 460800),
                        default=115200,
                        help="explicit Board C baud (use 460800 for RX 0.2.3)")
    parser.add_argument("--output", type=Path, required=True,
                        help="new receipt path under evidence/physical")
    args = parser.parse_args()
    try:
        receipt = run_preflight(args.port_a, args.port_b, args.port_c, args.output,
                                receiver_baud=args.receiver_baud)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
