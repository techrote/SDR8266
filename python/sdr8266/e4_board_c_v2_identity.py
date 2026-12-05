"""Read-only current-state identity preflight for the Board C v2 role map.

Only the three explicitly supplied ESP8266 CH340 ports are opened. USB
enumeration is completed and checked for all three selected endpoints before
the first serial open. The preflight sends firmware INFO/status requests and
one read-only TX GATE? query to Board B; it never starts RF transmission.
Opening a CH340 may still reset an ESP8266 without a reset command.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

import serial
from serial.tools import list_ports

from .rawburst_capture import _parse_info as _parse_rawburst_info
from .rawburst_capture import _validate_rawburst_info
from .txcontrol import _holdout_tx_is_off


BOARD_ORDER = ("Board A", "Board B", "Board C")
CH340_VID = 0x1A86
CH340_PID = 0x7523
EXPECTED_PROFILE: dict[str, dict[str, Any]] = {
    "Board A": {
        "firmware": "sdr8266-rawburst", "version": "0.1.3",
        "cpu_mhz": 80, "baud": 115200, "transport": "rawburst",
    },
    "Board B": {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "cpu_mhz": 80, "baud": 115200, "transport": "tx",
    },
    "Board C": {
        "firmware": "sdr8266-rawburst", "version": "0.1.5",
        "cpu_mhz": 160, "baud": 460800, "transport": "rawburst",
    },
}
RECEIPT_SCHEMA = "sdr8266-e4-board-c-v2-identity-preflight-v1"
_PORT_RE = re.compile(r"COM([1-9][0-9]*)\Z", re.IGNORECASE)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_EVIDENCE_ROOT = _REPO_ROOT / "evidence" / "physical" / "receiver-inference-002"
_PUBLIC_INFO_FIELDS = frozenset({
    "type", "chip", "firmware", "version", "protocol", "cpu_mhz",
    "flash_bytes", "radio", "state", "serial_baud", "serial_format",
    "map_safe", "encoding", "max_samples", "max_decimation",
    "rx_pll_offset_units", "rx_pll_offset_readback_available",
    "capabilities", "ask", "apwr_code", "channel", "center_mhz",
    "tx_window_ms", "shutdown_checks_passed", "tone_gate_off_readback",
    "pbus_teardown_ok", "manual_mode_off_readback", "wifi_off_readback",
    "tx_clock_disable_issued", "tx_clock_readback",
})


class E4BoardCV2IdentityError(ValueError):
    """Invalid explicit port map or output path; no serial I/O was performed."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _normalize_port_map(ports_by_board: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(ports_by_board, Mapping) or set(ports_by_board) != set(BOARD_ORDER):
        raise E4BoardCV2IdentityError("explicit ports for Board A, Board B, and Board C are required")
    normalized: dict[str, str] = {}
    for board in BOARD_ORDER:
        value = ports_by_board[board]
        if not isinstance(value, str):
            raise E4BoardCV2IdentityError(f"{board} port must be an explicit COM locator")
        port = value.strip().upper()
        if _PORT_RE.fullmatch(port) is None:
            raise E4BoardCV2IdentityError(f"{board} port must be an explicit COM locator")
        normalized[board] = port
    if len({port.casefold() for port in normalized.values()}) != len(BOARD_ORDER):
        raise E4BoardCV2IdentityError("Board A, Board B, and Board C ports must be distinct")
    return normalized


def _base_receipt(ports_by_board: dict[str, str]) -> dict[str, Any]:
    return {
        "schema": RECEIPT_SCHEMA,
        "claim_class": "PHYSICAL_READ_ONLY_IDENTITY_AND_STATUS",
        "result": "IN_PROGRESS",
        "created_utc": _utc_now(),
        "completed_utc": None,
        "interrupted": False,
        "scope": (
            "PySerial/OS enumeration of available endpoint descriptors, with application-level "
            "selection of the three explicit endpoints; only selected, verified CH340 endpoints "
            "are opened for read-only INFO/INFO? identity and status requests. No unselected "
            "endpoint was opened or queried by this application. No flash read/write, capture, "
            "TX ARM/START/STOP/ESTOP, seed draw, or RF measurement. Board B receives a "
            "read-only TX GATE? query."
        ),
        "ports_by_board": ports_by_board,
        "enumeration": {
            "method": "serial.tools.list_ports.comports",
            "backend_scope": (
                "PySerial/OS enumerates available endpoint descriptors. Backend inspection of OS "
                "device-instance or serial metadata is implementation-dependent and may include "
                "unselected endpoints."
            ),
            "application_access": (
                "Application code reads device locators to match the three explicit selections, "
                "then reads VID/PID only from matching selected descriptors. It does not access "
                "USB serial-number or full hardware-ID fields."
            ),
            "selected_endpoints": {},
            "unselected_port_locators_read_for_selection": True,
            "application_read_unselected_vid_pid_fields": False,
            "application_read_usb_serial_number_fields": False,
            "application_read_full_hardware_id_fields": False,
            "unique_values_persisted": False,
        },
        "devices_by_board": {
            board: {
                "port_locator": ports_by_board[board],
                "host_baud": EXPECTED_PROFILE[board]["baud"],
                "transport": EXPECTED_PROFILE[board]["transport"],
                "enumeration_result": "NOT_RUN",
                "serial_open_attempted": False,
                "serial_opened": False,
                "info_query_attempted": False,
                "commands_attempted": [],
                "status_result": "NOT_RUN",
                "firmware_status": None,
            }
            for board in BOARD_ORDER
        },
        "serial_open_attempted": False,
        "serial_open_attempt_count": 0,
        "serial_accessed": False,
        "serial_open_note": (
            "Opening a selected CH340 can automatically reset an ESP8266. No reset command was sent; "
            "any open-induced reset was not independently observed."
        ),
        "physical_operations": {
            "info_status_only": True,
            "reset_command": False,
            "flash_read": False,
            "flash_write": False,
            "capture": False,
            "tx_arm": False,
            "tx_start": False,
            "tx_stop": False,
            "seed_draw": False,
            "rf_measurement": False,
        },
        "failure": None,
    }


def _write_receipt(stream: Any, receipt: dict[str, Any]) -> None:
    stream.seek(0)
    stream.truncate()
    json.dump(receipt, stream, indent=2, sort_keys=True, ensure_ascii=False)
    stream.write("\n")
    stream.flush()
    os.fsync(stream.fileno())


def _enumerate_selected(
    ports_by_board: dict[str, str],
    enumerator: Callable[[], Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Match by selected locators, then inspect VID/PID only on selected descriptors.

    The PySerial/OS enumeration backend may inspect other endpoint metadata
    internally. This application does not access or persist those values.
    """
    try:
        enumerated = list(enumerator())
    except Exception as exc:
        raise _StageFailure(None, "enumeration", "pyserial_enumeration_failed") from exc

    selected_names = {port.casefold() for port in ports_by_board.values()}
    matches: dict[str, list[Any]] = {name: [] for name in selected_names}
    for candidate in enumerated:
        # list_ports returns all endpoint descriptors. The application reads
        # each device locator only to find the explicit selections; it does
        # not access other fields on unselected descriptors. Backend-level OS
        # metadata inspection is implementation-dependent (recorded above).
        device = getattr(candidate, "device", None)
        if isinstance(device, str) and device.casefold() in matches:
            matches[device.casefold()].append(candidate)

    descriptors: dict[str, dict[str, Any]] = {}
    status: dict[str, dict[str, Any]] = {}
    for board in BOARD_ORDER:
        port = ports_by_board[board]
        found = matches[port.casefold()]
        if not found:
            status[board] = {"enumeration_result": "FAIL", "reason": "selected_endpoint_missing"}
            continue
        if len(found) != 1:
            status[board] = {"enumeration_result": "FAIL", "reason": "selected_endpoint_ambiguous"}
            continue
        endpoint = found[0]
        vid = getattr(endpoint, "vid", None)
        pid = getattr(endpoint, "pid", None)
        if vid != CH340_VID or pid != CH340_PID:
            status[board] = {
                "enumeration_result": "FAIL",
                "reason": "selected_endpoint_not_ch340",
                "usb_vid_pid": _format_vid_pid(vid, pid),
            }
            continue
        descriptors[board] = {"port": port, "vid": vid, "pid": pid}
        status[board] = {
            "enumeration_result": "PASS",
            "usb_vid_pid": "1A86:7523",
            "ch340_verified": True,
        }
    return descriptors, status


def _format_vid_pid(vid: Any, pid: Any) -> str | None:
    if (isinstance(vid, int) and not isinstance(vid, bool)
            and isinstance(pid, int) and not isinstance(pid, bool)):
        return f"{vid:04X}:{pid:04X}"
    return None


class _StageFailure(RuntimeError):
    def __init__(self, board: str | None, stage: str, code: str):
        super().__init__(code)
        self.board = board
        self.stage = stage
        self.code = code


def _read_one_status(
    ser: Any,
    board: str,
    command_record: dict[str, Any],
    *,
    timeout_s: float = 1.5,
    monotonic: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    profile = EXPECTED_PROFILE[board]
    is_rawburst = profile["transport"] == "rawburst"
    command = b"INFO?\n" if is_rawburst else b"INFO\n"
    prefix = b"INFO " if is_rawburst else None
    try:
        ser.reset_input_buffer()
    except Exception as exc:
        raise _StageFailure(board, "status", "input_buffer_reset_failed") from exc

    for _attempt in range(3):
        try:
            command_record["commands_attempted"].append(command.decode("ascii").strip())
            ser.write(command)
            ser.flush()
        except Exception as exc:
            raise _StageFailure(board, "status", "info_command_io_failed") from exc
        deadline = monotonic() + timeout_s
        while monotonic() < deadline:
            try:
                line = ser.readline()
            except Exception as exc:
                raise _StageFailure(board, "status", "info_response_io_failed") from exc
            if not line:
                continue
            if prefix is not None:
                if not line.startswith(prefix):
                    continue
                try:
                    return _parse_rawburst_info(line.rstrip(b"\r\n"))
                except (ValueError, TypeError) as exc:
                    raise _StageFailure(board, "status", "invalid_rawburst_info") from exc
            try:
                value = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(value, dict) and value.get("type") in {"hello", "info"}:
                return value
    raise _StageFailure(board, "status", "info_status_timeout")


def _read_tx_gate(
    ser: Any,
    board: str,
    command_record: dict[str, Any],
    *,
    timeout_s: float = 2.0,
    monotonic: Callable[[], float] = time.monotonic,
) -> str:
    """Read Board B's exact gate state without arming or starting transmission."""
    try:
        ser.reset_input_buffer()
    except Exception as exc:
        raise _StageFailure(board, "status", "tx_gate_input_reset_failed") from exc
    try:
        command_record["commands_attempted"].append("TX GATE?")
        ser.write(b"TX GATE?\n")
        ser.flush()
    except Exception as exc:
        raise _StageFailure(board, "status", "tx_gate_query_io_failed") from exc

    deadline = monotonic() + timeout_s
    while monotonic() < deadline:
        try:
            line = ser.readline()
        except Exception as exc:
            raise _StageFailure(board, "status", "tx_gate_response_io_failed") from exc
        if not line:
            continue
        text = line.decode("ascii", errors="replace").strip()
        if text.startswith(("TG ", "ERR ")):
            return text
    raise _StageFailure(board, "status", "tx_gate_response_timeout")


def _public_info(info: Mapping[str, Any]) -> dict[str, Any]:
    # An allowlist prevents chip IDs, MAC addresses, USB serials, and future
    # unique identifiers from entering a durable receipt.
    return {key: info[key] for key in sorted(_PUBLIC_INFO_FIELDS) if key in info}


def _validate_status(board: str, info: dict[str, Any]) -> None:
    expected = EXPECTED_PROFILE[board]
    # The rawburst wire protocol prefixes its JSON with ``INFO `` but its
    # payload has no ``type`` field. TX firmware returns bare JSON and does
    # carry ``type: info``. Validate the transport-specific contract instead
    # of requiring one schema field from both protocols.
    if expected["transport"] == "rawburst":
        if "type" in info and info["type"] != "info":
            raise _StageFailure(board, "identity", "unexpected_info_message_type")
    elif info.get("type") not in {"hello", "info"}:
        raise _StageFailure(board, "identity", "unexpected_info_message_type")
    if info.get("chip") != "ESP8266EX":
        raise _StageFailure(board, "identity", "wrong_chip_family")
    if (info.get("firmware") != expected["firmware"]
            or info.get("version") != expected["version"]
            or info.get("cpu_mhz") != expected["cpu_mhz"]):
        raise _StageFailure(board, "identity", "firmware_profile_mismatch")
    if info.get("flash_bytes") != 4 * 1024 * 1024:
        raise _StageFailure(board, "identity", "flash_profile_mismatch")
    if info.get("radio") != "off":
        raise _StageFailure(board, "identity", "radio_not_off")

    if expected["transport"] == "rawburst":
        try:
            _validate_rawburst_info(info, selected_baud=expected["baud"])
        except (RuntimeError, ValueError, TypeError) as exc:
            raise _StageFailure(board, "identity", "rawburst_status_profile_invalid") from exc
    else:
        capabilities = set(str(info.get("capabilities", "")).split(","))
        if not {"fixed-ask-frame", "fixed-ask-frame-profiles-0-1-2"}.issubset(capabilities):
            raise _StageFailure(board, "identity", "tx_profile_capabilities_missing")
        if (info.get("tx_window_ms") != 0
                or not _holdout_tx_is_off(info, original=True)):
            raise _StageFailure(board, "identity", "tx_shutdown_state_not_verified")


def run_current_state_preflight(
    ports_by_board: Mapping[str, str],
    output_path: str | Path,
    *,
    port_enumerator: Callable[[], Any] | None = None,
    serial_factory: Callable[..., Any] | None = None,
    status_timeout_s: float = 1.5,
) -> dict[str, Any]:
    """Enumerate, probe and record only the explicit A/B/C current-state map.

    The output file is exclusively created before endpoint enumeration or
    serial I/O. If a selected endpoint passes USB qualification but firmware
    INFO fails or mismatches, a sanitized FAIL receipt is still written.
    """
    normalized = _normalize_port_map(ports_by_board)
    destination = Path(output_path)
    resolved_destination = destination.resolve(strict=False)
    try:
        resolved_destination.relative_to(_EVIDENCE_ROOT.resolve())
    except ValueError as exc:
        raise E4BoardCV2IdentityError(
            "identity receipt must remain inside evidence/physical/receiver-inference-002"
        ) from exc
    if resolved_destination == _EVIDENCE_ROOT.resolve():
        raise E4BoardCV2IdentityError("identity receipt path must name a file inside the evidence directory")
    if not resolved_destination.parent.is_dir():
        raise E4BoardCV2IdentityError("receipt parent directory must already exist")
    try:
        stream = resolved_destination.open("x", encoding="utf-8", newline="\n")
    except FileExistsError as exc:
        raise E4BoardCV2IdentityError("refusing to overwrite an existing identity receipt") from exc
    except OSError as exc:
        raise E4BoardCV2IdentityError("identity receipt could not be created exclusively") from exc

    receipt = _base_receipt(normalized)
    selected_status: dict[str, dict[str, Any]] = {}
    states = receipt["devices_by_board"]
    active_board: str | None = None
    active_stage = "initial_receipt"
    try:
        # The first durable write is part of the protected lifecycle too. If
        # probing is interrupted, the finally block still writes a terminal
        # sanitized receipt and closes this stream.
        _write_receipt(stream, receipt)
        active_stage = "enumeration"
        descriptors, selected_status = _enumerate_selected(
            normalized, port_enumerator or list_ports.comports,
        )
        receipt["enumeration"]["selected_endpoints"] = {
            board: {
                "port_locator": normalized[board],
                **selected_status[board],
            }
            for board in BOARD_ORDER
        }
        for board in BOARD_ORDER:
            states[board]["enumeration_result"] = selected_status[board]["enumeration_result"]
        if any(value["enumeration_result"] != "PASS" for value in selected_status.values()):
            failed_board = next(
                board for board in BOARD_ORDER
                if selected_status[board]["enumeration_result"] != "PASS"
            )
            receipt["failure"] = {
                "board": failed_board,
                "stage": "enumeration",
                "code": selected_status[failed_board]["reason"],
            }
            receipt["result"] = "FAIL"
        else:
            factory = serial_factory or serial.Serial
            for board in BOARD_ORDER:
                active_board = board
                state = states[board]
                endpoint = descriptors[board]
                baud = int(EXPECTED_PROFILE[board]["baud"])
                ser: Any = None
                info: dict[str, Any] | None = None
                active_stage = "open"
                try:
                    try:
                        ser = factory(
                            port=None, baudrate=baud, bytesize=serial.EIGHTBITS,
                            parity=serial.PARITY_NONE, stopbits=serial.STOPBITS_ONE,
                            timeout=0.25, write_timeout=1.0,
                            rtscts=False, dsrdtr=False,
                        )
                        # Set line state while closed, then open the already
                        # selected and CH340-qualified endpoint.
                        ser.dtr = False
                        ser.rts = False
                        ser.port = endpoint["port"]
                        state["serial_open_attempted"] = True
                        receipt["serial_open_attempted"] = True
                        receipt["serial_open_attempt_count"] += 1
                        ser.open()
                        state["serial_opened"] = True
                        receipt["serial_accessed"] = True
                    except Exception as exc:
                        raise _StageFailure(board, "open", "selected_serial_open_failed") from exc
                    state["info_query_attempted"] = True
                    active_stage = "status"
                    try:
                        info = _read_one_status(
                            ser, board, state, timeout_s=status_timeout_s,
                        )
                    except _StageFailure:
                        raise
                    except Exception as exc:
                        raise _StageFailure(board, "status", "info_status_failed") from exc
                    state["firmware_status"] = _public_info(info)
                    state["radio_off_verified"] = info.get("radio") == "off"
                    _validate_status(board, info)
                    if board == "Board B":
                        gate_response = _read_tx_gate(ser, board, state)
                        if gate_response != "TG 0 0 0 0":
                            raise _StageFailure(board, "status", "tx_gate_off_not_verified")
                        state["gate_response"] = gate_response
                    state["status_result"] = "PASS"
                    state["radio_off_verified"] = True
                except _StageFailure as exc:
                    state["status_result"] = "FAIL"
                    if isinstance(info, dict):
                        state["firmware_status"] = _public_info(info)
                        state["radio_off_verified"] = info.get("radio") == "off"
                    receipt["failure"] = {
                        "board": exc.board,
                        "stage": exc.stage,
                        "code": exc.code,
                    }
                    receipt["result"] = "FAIL"
                finally:
                    if ser is not None:
                        try:
                            if getattr(ser, "is_open", False):
                                ser.close()
                        except Exception:
                            # Close errors are not allowed to expose driver text or
                            # trigger any recovery command; report the state as FAIL.
                            if receipt["failure"] is None:
                                state["status_result"] = "FAIL"
                                receipt["failure"] = {
                                    "board": board,
                                    "stage": "close",
                                    "code": "selected_serial_close_failed",
                                }
                                receipt["result"] = "FAIL"
                if receipt["result"] == "FAIL":
                    break

        if receipt["result"] != "FAIL":
            receipt["result"] = "PASS"
    except _StageFailure as exc:
        receipt["failure"] = {"board": exc.board, "stage": exc.stage, "code": exc.code}
        receipt["result"] = "FAIL"
    except (KeyboardInterrupt, SystemExit):
        receipt["interrupted"] = True
        receipt["failure"] = {
            "board": active_board,
            "stage": "interrupted",
            "code": "execution_interrupted",
        }
        receipt["result"] = "FAIL"
        raise
    except Exception:
        receipt["failure"] = {
            "board": active_board, "stage": active_stage, "code": "unexpected_preflight_failure",
        }
        receipt["result"] = "FAIL"
    finally:
        if receipt["result"] == "IN_PROGRESS":
            receipt["result"] = "FAIL"
            if receipt["failure"] is None:
                receipt["failure"] = {
                    "board": active_board,
                    "stage": active_stage,
                    "code": "preflight_incomplete",
                }
        receipt["completed_utc"] = _utc_now()
        try:
            try:
                _write_receipt(stream, receipt)
            except (KeyboardInterrupt, SystemExit):
                # An interrupt during final persistence also gets a best-effort
                # terminal FAIL write before the original interrupt propagates.
                receipt["interrupted"] = True
                receipt["result"] = "FAIL"
                receipt["failure"] = {
                    "board": active_board,
                    "stage": "interrupted",
                    "code": "receipt_finalization_interrupted",
                }
                receipt["completed_utc"] = _utc_now()
                try:
                    _write_receipt(stream, receipt)
                except BaseException:
                    # Preserve the original interrupt if storage fails during
                    # the best-effort retry; the nested finally still closes.
                    pass
                raise
        finally:
            stream.close()
    return receipt


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only current-state identity preflight for Board C v2; no capture or TX."
    )
    parser.add_argument("--board-a-port", required=True)
    parser.add_argument("--board-b-port", required=True)
    parser.add_argument("--board-c-port", required=True)
    parser.add_argument("--output", required=True, help="new JSON receipt path; existing files are refused")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        receipt = run_current_state_preflight(
            {
                "Board A": args.board_a_port,
                "Board B": args.board_b_port,
                "Board C": args.board_c_port,
            },
            args.output,
        )
    except E4BoardCV2IdentityError as exc:
        print(json.dumps({"result": "FAIL", "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
