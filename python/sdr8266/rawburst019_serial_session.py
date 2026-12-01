"""Borrowed receiver serial-session capture for RAWBURST 0.1.9 experiments.

This opt-in helper leaves the caller-owned receiver port open and never flushes
its input buffer. Its implementation is separately hash-pinned by its experiment
plan; the frozen historical fresh-open API remains in rawburst019.py.
"""

from __future__ import annotations

import json
import re
import secrets
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import rawburst_capture as rawburst
from .rawburst018 import _canonical_prefill, _expected_prefill_crc32
from .rawburst019 import (
    MAX_HOST_READY_TO_GO_MS,
    _Rawburst019SerialAdapter,
    _allow_019_profile,
)
from .serialbench import validate_candidate_fingerprint

@dataclass(frozen=True)
class _Raw32CaptureRequest:
    port: str
    output_path: Path
    requested_prefill: str
    channel: int
    sample_count: int
    sample_rate_hz: float
    source_label: str
    baud: int
    timeout_s: float
    receiver_usb_identity_sha256: str
    source_port: str
    source_usb_identity_sha256: str
    source_pll_offset_units: int
    receiver_pll_offset_units: int
    nonce: str
    source_active: bool


class _BorrowedSerialView:
    """Expose I/O on a borrowed receiver without buffer reset or lifetime methods."""

    def __init__(self, serial: Any) -> None:
        self._serial = serial

    def __getattr__(self, name: str) -> Any:
        if name in {"close", "reset_input_buffer", "__enter__", "__exit__"}:
            raise AttributeError(name)
        return getattr(self._serial, name)


def _make_raw32_capture_request(
        port: str, output_path: str | Path, *, prefill: int, channel: int,
        sample_count: int, sample_rate_hz: float, source_label: str,
        baud: int = 115200, timeout_s: float = 10.0,
        receiver_usb_identity_sha256: str,
        source_port: str,
        source_usb_identity_sha256: str,
        source_pll_offset_units: int = 0,
        receiver_pll_offset_units: int = 0,
        nonce: str | None = None,
        source_active: bool = True) -> _Raw32CaptureRequest:
    requested = _canonical_prefill(prefill)
    if channel != 1:
        raise ValueError("rawburst 0.1.9 PREPARE/GO is paired with the fixed source on channel 1 only")
    if not isinstance(source_active, bool):
        raise ValueError("source_active must be a boolean")
    if not source_active and source_pll_offset_units != 0:
        raise ValueError("source-off control cannot request a transmitter PLL offset")
    if not receiver_usb_identity_sha256 or not source_usb_identity_sha256:
        raise ValueError("receiver and source USB identity fingerprints are required")
    if source_port.casefold() == port.casefold():
        raise ValueError("receiver and source must use different serial ports")
    nonce = nonce or secrets.token_hex(4).upper()
    if not re.fullmatch(r"[0-9A-F]{8}", nonce):
        raise ValueError("nonce must be eight uppercase hexadecimal digits")

    rawburst._validate_serial_baud(baud)
    validate_candidate_fingerprint(port, receiver_usb_identity_sha256)
    validate_candidate_fingerprint(source_port, source_usb_identity_sha256)
    return _Raw32CaptureRequest(
        port=port,
        output_path=Path(output_path),
        requested_prefill=requested,
        channel=channel,
        sample_count=sample_count,
        sample_rate_hz=sample_rate_hz,
        source_label=source_label,
        baud=baud,
        timeout_s=timeout_s,
        receiver_usb_identity_sha256=receiver_usb_identity_sha256,
        source_port=source_port,
        source_usb_identity_sha256=source_usb_identity_sha256,
        source_pll_offset_units=source_pll_offset_units,
        receiver_pll_offset_units=receiver_pll_offset_units,
        nonce=nonce,
        source_active=source_active,
    )


def _validate_borrowed_receiver(serial: Any, request: _Raw32CaptureRequest) -> None:
    if getattr(serial, "is_open", None) is not True:
        raise ValueError("caller-owned receiver serial object must already be open")
    serial_port = getattr(serial, "port", None)
    if (not isinstance(serial_port, str) or
            serial_port.casefold() != request.port.casefold()):
        raise ValueError("caller-owned receiver serial object is not bound to the identified receiver port")
    serial_baud = getattr(serial, "baudrate", None)
    if (not isinstance(serial_baud, int) or isinstance(serial_baud, bool) or
            serial_baud != request.baud):
        raise ValueError("caller-owned receiver serial object baud differs from the selected profile")


def _capture_raw32_019_on_serial(
        receiver: Any, request: _Raw32CaptureRequest) -> dict[str, Any]:
    port = request.port
    output_path = request.output_path
    requested = request.requested_prefill
    channel = request.channel
    sample_count = request.sample_count
    sample_rate_hz = request.sample_rate_hz
    source_label = request.source_label
    baud = request.baud
    timeout_s = request.timeout_s
    receiver_usb_identity_sha256 = request.receiver_usb_identity_sha256
    source_port = request.source_port
    source_usb_identity_sha256 = request.source_usb_identity_sha256
    source_pll_offset_units = request.source_pll_offset_units
    receiver_pll_offset_units = request.receiver_pll_offset_units
    nonce = request.nonce
    source_active = request.source_active
    adapter: _Rawburst019SerialAdapter
    with ExitStack() as stack:
        adapter = _Rawburst019SerialAdapter(receiver, requested, nonce, baud)
        source = stack.enter_context(rawburst._connect(source_port, 115200, timeout=0.25))
        peer = rawburst.FixedToneburstPeer(source, source_pll_offset_units)
        initial_source_status = peer.preflight()

        def prepare_receiver() -> dict[str, Any]:
            ready = adapter.prepare(sample_count)
            if source_active:
                return ready
            source_status = peer.preflight()
            if source_status.get("radio") != "off":
                raise RuntimeError("source-off control did not remain radio-off after receiver PREPARE")
            return {**ready, "source_off_status_after_ready": source_status}

        def verify_source_off_after_capture() -> dict[str, Any]:
            try:
                source_status = peer.preflight()
                if source_status.get("radio") != "off":
                    raise RuntimeError("source-off control reported a non-off radio after capture")
                return {"result": "PASS", "firmware": source_status,
                        "radio_off_verified": True}
            except Exception as exc:
                failure = {"result": "FAIL",
                           "error": f"{type(exc).__name__}: {exc}",
                           "radio_off_verified": False}
                try:
                    failure["recovery"] = peer.abort()
                except Exception as recovery_exc:
                    failure["recovery"] = {
                        "radio_off_verified": False,
                        "error": f"{type(recovery_exc).__name__}: {recovery_exc}",
                    }
                return failure

        with _allow_019_profile():
            common = {
                "channel": channel, "sample_count": sample_count,
                "sample_rate_hz": sample_rate_hz, "source_label": source_label,
                "baud": baud, "capture_port": port, "timeout_s": timeout_s,
                "receiver_pll_offset_units": receiver_pll_offset_units,
                "source_pll_offset_units": source_pll_offset_units,
                "capture_encoding": "raw32",
                "max_command_recognition_to_capture_start_cycles": 79_999,
                "capture_port_usb_identity_sha256": receiver_usb_identity_sha256,
                "source_port_usb_identity_sha256": source_usb_identity_sha256,
                "receiver_prepare": prepare_receiver,
            }
            if source_active:
                receipt = rawburst.capture_on_serial(
                    adapter, output_path, source_start=peer.start,
                    source_finish=peer.finish, source_abort=peer.abort,
                    source_capture_guard=peer.verify_capture_gate, **common)
            else:
                receipt = rawburst.capture_on_serial(
                    adapter, output_path, source_off_control=True,
                    source_abort=peer.abort,
                    source_post_capture_check=verify_source_off_after_capture,
                    **common)
                final_source_status = receipt.get("source_post_capture_status", {})
                source_off_passed = final_source_status.get("result") == "PASS"
                receipt["source_off_status"] = {
                    "before_receiver_init": initial_source_status,
                    "after_receiver_prepare": receipt["receiver_preparation"][
                        "source_off_status_after_ready"],
                    "after_capture": final_source_status,
                    "radio_off_verified": final_source_status.get("radio_off_verified") is True,
                    "scope": "independent same-board firmware INFO queries; ambient RF presence was not characterized",
                }
                receipt["source_state_gate"] = {
                    "result": "PASS" if source_off_passed else "FAIL",
                    "scope": "requires radio-off firmware status before receiver init, after PREPARE, and after capture",
                }
                receipt["acquisition_result"] = receipt.get("result")
                if not source_off_passed:
                    receipt["result"] = "FAIL"

    if adapter.ready_fields is None or adapter.end_fields is None or not adapter.go_write_complete:
        raise RuntimeError("rawburst 0.1.9 capture lacks complete PREPARE/GO readiness and trailer evidence")
    receipt["raw32_prepare_go"] = {
        "protocol": ("receiver PREPARE/readback, bounded source start/gate, one-shot token GO"
                     if source_active else
                     "receiver PREPARE/readback, independent source-off checks, one-shot token GO"),
        "ready": receipt.get("receiver_preparation"),
        "ready_wire_fields": adapter.ready_fields,
        "end_wire_fields": adapter.end_fields,
        "go_attempted": adapter.go_attempted,
        "go_write_complete": adapter.go_write_complete,
        "ready_to_go_host_ms": adapter.ready_to_go_ms,
        "maximum_host_ready_to_go_ms": MAX_HOST_READY_TO_GO_MS,
        "trailer_sequence": int(adapter.end_fields["seq"]),
        "trailer_nonce": adapter.end_fields["nonce"],
        "source_association_scope": (
            "commanded source gate readback, GO admission, and bounded CCOUNT start; no shared RF/sample clock or calibrated RF interpretation"
            if source_active else
            "source radio-off confirmed by firmware INFO before and after capture; ambient RF presence was not characterized"),
    }
    receipt_path = output_path.with_suffix(output_path.suffix + ".capture.json")
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    receipt["receipt_file"] = receipt_path.as_posix()
    if (not source_active and
            receipt.get("source_state_gate", {}).get("result") != "PASS"):
        raise RuntimeError(
            "rawburst 0.1.9 capture integrity completed, but the source-off control gate failed; "
            f"preserved payload and receipt at {output_path}"
        )
    return receipt

def capture_raw32_019_serial(
        receiver_serial: Any, port: str, output_path: str | Path, *,
        prefill: int, channel: int, sample_count: int,
        sample_rate_hz: float, source_label: str,
        baud: int = 115200, timeout_s: float = 10.0,
        receiver_usb_identity_sha256: str,
        source_port: str,
        source_usb_identity_sha256: str,
        source_pll_offset_units: int = 0,
        receiver_pll_offset_units: int = 0,
        nonce: str | None = None,
        source_active: bool = True) -> dict[str, Any]:
    """Capture using a caller-owned open receiver serial object.

    The receiver object is neither closed nor reset, and its input buffer is not
    flushed. The caller must keep it open at the selected baud, drain any prior
    command replies, and ensure its port is the device matching
    ``receiver_usb_identity_sha256``. The identified source port is still opened
    and closed for this capture.
    """
    request = _make_raw32_capture_request(
        port, output_path, prefill=prefill, channel=channel,
        sample_count=sample_count, sample_rate_hz=sample_rate_hz,
        source_label=source_label, baud=baud, timeout_s=timeout_s,
        receiver_usb_identity_sha256=receiver_usb_identity_sha256,
        source_port=source_port,
        source_usb_identity_sha256=source_usb_identity_sha256,
        source_pll_offset_units=source_pll_offset_units,
        receiver_pll_offset_units=receiver_pll_offset_units,
        nonce=nonce, source_active=source_active,
    )
    _validate_borrowed_receiver(receiver_serial, request)
    return _capture_raw32_019_on_serial(
        _BorrowedSerialView(receiver_serial), request)
