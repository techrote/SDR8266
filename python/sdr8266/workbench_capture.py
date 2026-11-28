"""Finite receive capture from a separately started, owner-controlled source."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .artifacts import append_suffix
from .rxwire import RxCaptureAttemptError, capture_rx
from .serialbench import validate_candidate


def _portable_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def capture_with_operator_source(repo_root: str | Path, receiver_board: str,
                                 receiver_port: str, source_board: str,
                                 source_port: str, source_started_confirmed: bool,
                                 sample_count: int = 1024, window_k: int = 12,
                                 timeout_s: float = 8.0) -> dict[str, Any]:
    """Capture RX from a source already started and confirmed by the operator.

    The workbench validates that both ports are enumerated CH340 candidates but
    opens only the receiver port. It does not start, stop, or query the source.
    This keeps RF control outside the receive-only GUI.
    """
    receiver_board = receiver_board.strip().upper()
    source_board = source_board.strip().upper()
    if receiver_board not in {"A", "B"} or source_board not in {"A", "B"}:
        raise ValueError("board aliases must be A or B")
    if receiver_board == source_board:
        raise ValueError("receiver and source must be different boards")
    if not receiver_port.strip() or not source_port.strip():
        raise ValueError("receiver and source COM ports are required")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("receiver and source must use different COM ports")
    if not 64 <= int(sample_count) <= 4096:
        raise ValueError("sample count must be in 64..4096")
    if not 8 <= int(window_k) <= 12:
        raise ValueError("IQ_EST window k must be in 8..12")
    if not 0 < float(timeout_s) <= 8.0:
        raise ValueError("capture timeout must be in (0, 8] seconds")

    root = Path(repo_root)
    created = datetime.now(timezone.utc)
    stamp = created.strftime("%Y%m%dT%H%M%S%fZ")
    prefix = root / "evidence" / "physical" / "rx" / (
        f"workbench-board-{receiver_board.lower()}-owned-ap-from-"
        f"{source_board.lower()}-ch13-k{window_k}-{stamp}"
    )
    capture_path = append_suffix(prefix, ".capture.json")
    receipt: dict[str, Any]
    failure: dict[str, Any] | None = None

    source_control = {
        "device_alias": f"Board {source_board}",
        "port": source_port,
        "control_mode": "external-operator-cli",
        "operator_confirmed_AP_STARTED": bool(source_started_confirmed),
        "operator_confirmed_source_uart_held_open": bool(source_started_confirmed),
        "source_status_read_by_workbench": False,
        "start_command_sent": False,
        "stop_command_sent": False,
        "firmware_auto_stop_ms": 30_000,
        "fixture": {
            "type": "standard-802.11-softap-beacon",
            "channel": 13,
            "center_frequency_hz": 2_472_000_000,
            "configured_output_power_limit_dbm": 0,
            "eirp_or_spectrum_measured": False,
            "client_slots": 0,
            "user_payload": False,
        },
    }

    if not source_started_confirmed:
        receipt = {
            "mission": "SDR8266-WORKBENCH-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {receiver_board}",
            "source_device_alias": f"Board {source_board}",
            "channel": 13,
            "window_k": int(window_k),
            "requested_samples": int(sample_count),
            "received_samples": 0,
            "result": "BLOCKED",
            "physical_capture_started": False,
            "source_control": source_control,
            "failure": {
                "type": "OperatorSourceNotConfirmed",
                "message": "Start the bounded external AP fixture session and confirm its AP_STARTED acknowledgment before capture.",
            },
            "scope": "No receiver serial command was sent because the operator did not confirm the source start acknowledgment.",
        }
        failure = receipt["failure"]
    else:
        try:
            validate_candidate(source_port)
            label = (
                f"{source_control['device_alias']} bounded standard 802.11 SoftAP beacon fixture, "
                "channel 13 / 2472 MHz; AP_STARTED operator-confirmed; "
                "SDK output-power setting 0 dBm"
            )
            receipt = capture_rx(
                receiver_port, f"Board {receiver_board}", channel=13,
                sample_count=int(sample_count), window_k=int(window_k),
                owned_source_label=label, output_prefix=prefix,
                timeout_s=float(timeout_s),
            )
            receipt["source_control"] = source_control
        except Exception as exc:
            failure = {
                "type": type(exc).__name__,
                "message": str(exc),
            }
            receipt = {
                "mission": "SDR8266-WORKBENCH-001",
                "claim_class": "PHYSICAL",
                "device_alias": f"Board {receiver_board}",
                "source_device_alias": f"Board {source_board}",
                "channel": 13,
                "window_k": int(window_k),
                "requested_samples": int(sample_count),
                "received_samples": getattr(exc, "partial_sample_count", 0),
                "result": "FAIL",
                "physical_capture_started": (
                    exc.capture_started if isinstance(exc, RxCaptureAttemptError) else False
                ),
                "capture_stage": (
                    exc.stage if isinstance(exc, RxCaptureAttemptError) else "receiver-validation"
                ),
                "partial_artifacts": getattr(exc, "partial_artifacts", None),
                "source_control": source_control,
                "failure": failure,
                "scope": "Finite receiver attempt failed; source start and stop remain outside the workbench.",
            }

    receipt.setdefault("mission", "SDR8266-WORKBENCH-001")
    receipt.setdefault("claim_class", "PHYSICAL")
    receipt["created_utc"] = created.isoformat()
    receipt["software_version"] = __version__
    receipt["receipt_file"] = _portable_path(capture_path, root)
    if failure is not None:
        receipt["failure"] = failure

    complex_name = receipt.get("complex_file")
    if isinstance(complex_name, str):
        complex_path = capture_path.parent / complex_name
        if complex_path.is_file():
            raw = complex_path.read_bytes()
            receipt["complex_file_sha256"] = hashlib.sha256(raw).hexdigest()
            receipt["complex_file_bytes"] = len(raw)
    sidecar_name = receipt.get("metadata_file")
    if isinstance(sidecar_name, str):
        sidecar_path = capture_path.parent / sidecar_name
        if sidecar_path.is_file():
            raw = sidecar_path.read_bytes()
            receipt["metadata_file_sha256"] = hashlib.sha256(raw).hexdigest()
            receipt["metadata_file_bytes"] = len(raw)

    capture_path.parent.mkdir(parents=True, exist_ok=True)
    capture_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    return receipt
