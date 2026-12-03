"""Plan-bound, read-only ESP8266 device-state snapshots for Board C v2.

The receipt format is consumed by the independent replay/finalizer path. Each
snapshot verifies the selected three-board map, pinned runtime profiles,
4 MiB flash capacity, exact application bytes, and a fresh radio-off INFO after
the flash read. This module contains no flash-write, ESTOP, ARM, or START call.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Callable, Mapping

from . import e4_board_c_v2_identity as identity
from . import e4_board_c_v2_live as live
from . import e4_board_c_v2_transaction as transaction


_REPO_ROOT = Path(__file__).resolve().parents[2]
_EVIDENCE_ROOT = _REPO_ROOT / "evidence" / "physical" / "receiver-inference-002"
_SCHEMA = "sdr8266-e4-board-c-v2-device-state-v1"
_BOARD_ORDER = transaction.BOARD_ORDER
_PHASE_PROFILE = {
    "preflight": {alias: "original" for alias in _BOARD_ORDER},
    "runtime_preflight": {
        "Board A": "original", "Board B": "session", "Board C": "session",
    },
    "postrun": {alias: "original" for alias in _BOARD_ORDER},
}
_TX_OFF = {
    "tx_window_ms": 0,
    "shutdown_checks_passed": True,
    "tone_gate_off_readback": True,
    "pbus_teardown_ok": True,
    "manual_mode_off_readback": True,
    "wifi_off_readback": True,
    "tx_clock_disable_issued": True,
    "tx_clock_readback": False,
}


class E4BoardCV2DeviceStateError(RuntimeError):
    """Invalid request, unsafe path, or inability to write a durable receipt."""


class _SnapshotFailure(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _resolve_receipt_path(evidence_root: str | Path, receipt_path: str | Path) -> Path:
    try:
        root = Path(evidence_root).resolve(strict=True)
    except OSError as exc:
        raise E4BoardCV2DeviceStateError("evidence root must already exist") from exc
    if not root.is_dir():
        raise E4BoardCV2DeviceStateError("evidence root must be an existing directory")

    raw = str(receipt_path)
    win = PureWindowsPath(raw)
    posix = PurePosixPath(raw)
    if (not raw or "\\" in raw or posix.is_absolute() or win.is_absolute() or win.drive
            or any(part in {"", ".", ".."} for part in posix.parts)):
        raise E4BoardCV2DeviceStateError("receipt path must be a safe relative POSIX child of evidence root")
    parent = root.joinpath(*posix.parts[:-1]) if len(posix.parts) > 1 else root
    try:
        resolved_parent = parent.resolve(strict=True)
        resolved_parent.relative_to(root)
    except (OSError, ValueError) as exc:
        raise E4BoardCV2DeviceStateError("receipt parent is unavailable or escapes evidence root") from exc
    if not resolved_parent.is_dir():
        raise E4BoardCV2DeviceStateError("receipt parent must already be a directory")
    destination = resolved_parent / posix.parts[-1]
    if destination.exists():
        raise E4BoardCV2DeviceStateError("receipt already exists; refusing overwrite")
    return destination


def _durable_write_exclusive(path: Path, value: Mapping[str, Any]) -> bytes:
    try:
        payload = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                              allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise E4BoardCV2DeviceStateError("receipt contains non-JSON-safe values") from exc
    try:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise E4BoardCV2DeviceStateError("receipt already exists; refusing overwrite") from exc
    except OSError as exc:
        raise E4BoardCV2DeviceStateError("receipt could not be written and synced") from exc
    return payload


def _strict_tx_off(info: Mapping[str, Any], profile: transaction.FirmwareImage) -> None:
    expected = {
        "chip": transaction.EXPECTED_CHIP,
        "firmware": "sdr8266-tx-fixed-2412",
        "version": profile.version,
        "radio": "off",
        **_TX_OFF,
    }
    for field, wanted in expected.items():
        actual = info.get(field)
        if type(actual) is not type(wanted) or actual != wanted:
            raise _SnapshotFailure("board_b_tx_off_predicate_failed")


def _check_runtime(info: Mapping[str, Any], alias: str,
                   profile: transaction.FirmwareImage) -> None:
    try:
        transaction._check_runtime(info, alias, profile)
    except transaction.E4BoardCV2TransactionError as exc:
        raise _SnapshotFailure("runtime_profile_or_radio_off_mismatch") from exc
    if alias == "Board B":
        _strict_tx_off(info, profile)


def _safe_public_info(info: Mapping[str, Any]) -> dict[str, Any]:
    """Use the existing allowlist and discard anything not JSON-safe/scalar."""
    public = identity._public_info(info)
    safe: dict[str, Any] = {}
    for key, value in public.items():
        if value is None or type(value) in {str, int, bool}:
            safe[key] = value
        elif type(value) is float and math.isfinite(value):
            safe[key] = value
    return safe


def _board_snapshot(
    ops: live.PhysicalDeviceOps,
    board: transaction.BoardContract,
    profile: transaction.FirmwareImage,
) -> dict[str, Any]:
    initial_info: Mapping[str, Any] | None = None
    initial_public: dict[str, Any] | None = None
    fresh_public: dict[str, Any] | None = None
    result: dict[str, Any] = {"device_alias": board.alias, "result": "FAIL"}
    try:
        try:
            initial_info = ops.identify(board.alias, board.port, profile)
        except Exception as exc:
            raise _SnapshotFailure("initial_info_failed") from exc
        initial_public = _safe_public_info(initial_info)
        _check_runtime(initial_info, board.alias, profile)

        try:
            capacity = ops.flash_bytes(board.alias, board.port)
        except Exception as exc:
            raise _SnapshotFailure("flash_capacity_query_failed") from exc
        if type(capacity) is not int or capacity != transaction.EXPECTED_FLASH_BYTES:
            raise _SnapshotFailure("flash_capacity_mismatch")

        image_ok = False
        image_hash: str | None = None
        read_error = False
        try:
            actual = ops.read_application_image(board.alias, board.port, len(profile.image))
            if type(actual) is bytes:
                image_hash = _sha256(actual)
                image_ok = actual == profile.image and image_hash == profile.sha256
                if image_ok:
                    result["app_image_sha256"] = profile.sha256
                else:
                    result["observed_app_image_sha256"] = image_hash
        except Exception:
            read_error = True

        # Reading flash can reset the MCU, including when the read reports an
        # error. Always make a fresh status attempt before recording success.
        try:
            fresh_info = ops.identify(board.alias, board.port, profile)
            fresh_public = _safe_public_info(fresh_info)
            _check_runtime(fresh_info, board.alias, profile)
        except Exception as exc:
            if read_error:
                raise _SnapshotFailure("application_readback_failed_and_fresh_status_failed") from exc
            raise _SnapshotFailure("fresh_post_read_status_failed") from exc
        if read_error:
            raise _SnapshotFailure("application_readback_failed")
        if not image_ok:
            raise _SnapshotFailure("application_image_mismatch")

        result.update({
            "result": "PASS",
            "chip": profile.chip,
            "flash_bytes": transaction.EXPECTED_FLASH_BYTES,
            "firmware": profile.firmware,
            "version": profile.version,
            "cpu_mhz": profile.cpu_mhz,
            # This is the selected host/query baud supplied to identify().
            # INFO implementations that report it are separately checked.
            "serial_baud": profile.serial_baud,
            "radio": "off",
            "app_image_sha256": profile.sha256,
            "initial_info": initial_public,
            "post_read_info": fresh_public,
        })
        if board.alias == "Board B":
            result.update({field: fresh_public[field] for field in _TX_OFF})
        return result
    except _SnapshotFailure as exc:
        result["failure_code"] = exc.code
        if initial_public is not None:
            result["initial_info"] = initial_public
        if fresh_public is not None:
            result["post_read_info"] = fresh_public
        tx_status = fresh_public or initial_public
        if board.alias == "Board B" and tx_status is not None:
            for field in _TX_OFF:
                if field in tx_status:
                    result[field] = tx_status[field]
        return result


def create_device_state_receipt(
    *,
    inputs: live.FrozenPlanInputs,
    phase: str,
    ports_by_board: Mapping[str, str],
    receipt_path: str | Path,
    evidence_root: str | Path = _EVIDENCE_ROOT,
    execute_read_only_snapshot: bool = False,
    device_ops: live.PhysicalDeviceOps,
    image_paths: Mapping[str, Mapping[str, Path]] | None = None,
    utc_now: Callable[[], str] = _utc_now,
) -> dict[str, Any]:
    """Read and exclusively save one explicit original/session state snapshot.

    The explicit execution flag is mandatory for physical use. Tests inject
    fake operations; construction or import of this module opens no hardware.
    A failed endpoint/board verification is saved as a sanitized FAIL receipt
    so partial evidence survives. Bundle/path admission failures happen before
    device operations and do not create a receipt.
    """
    if execute_read_only_snapshot is not True:
        raise E4BoardCV2DeviceStateError(
            "read-only physical snapshot requires --execute-read-only-snapshot"
        )
    if not isinstance(phase, str) or phase not in _PHASE_PROFILE:
        raise E4BoardCV2DeviceStateError("phase must be preflight, runtime_preflight, or postrun")
    if device_ops is None:
        raise E4BoardCV2DeviceStateError("an injected physical operations boundary is required")
    try:
        ports = identity._normalize_port_map(ports_by_board)
        destination = _resolve_receipt_path(evidence_root, receipt_path)
    except (ValueError, OSError) as exc:
        raise E4BoardCV2DeviceStateError(str(exc)) from exc

    validated = live._validate_frozen_inputs(inputs)
    contract = live._build_live_plan(validated, ports, image_paths=image_paths)
    board_results: dict[str, Any] = {}
    endpoint_verified = False
    try:
        device_ops.verify_selected_endpoints()
        endpoint_verified = True
    except Exception:
        board_results = {
            alias: {"device_alias": alias, "result": "NOT_RUN", "failure_code": "endpoint_verification_failed"}
            for alias in _BOARD_ORDER
        }

    if endpoint_verified:
        for alias in _BOARD_ORDER:
            profile_name = _PHASE_PROFILE[phase][alias]
            board = contract.boards[alias]
            profile = board.original if profile_name == "original" else board.session
            board_results[alias] = _board_snapshot(device_ops, board, profile)

    all_pass = endpoint_verified and all(
        board_results.get(alias, {}).get("result") == "PASS" for alias in _BOARD_ORDER
    )
    receipt: dict[str, Any] = {
        "schema": _SCHEMA,
        "claim_class": "PHYSICAL",
        "result": "PASS" if all_pass else "FAIL",
        "phase": phase,
        "plan_sha256": contract.plan_sha256,
        "ports_by_board": dict(ports),
        "all_radios_off_verified": bool(all_pass),
        "created_utc": utc_now(),
        "selected_endpoints_verified": endpoint_verified,
        "boards": board_results,
    }
    _durable_write_exclusive(destination, receipt)
    return receipt


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only plan-bound Board C v2 ESP8266 state snapshot")
    parser.add_argument("--bundle-dir", required=True, type=Path,
                        help="frozen executable-plan bundle directory")
    parser.add_argument("--phase", choices=tuple(_PHASE_PROFILE), required=True)
    parser.add_argument("--evidence-root", type=Path, default=_EVIDENCE_ROOT)
    parser.add_argument("--receipt-path", required=True,
                        help="new relative POSIX path beneath --evidence-root")
    parser.add_argument("--board-a-port", required=True)
    parser.add_argument("--board-b-port", required=True)
    parser.add_argument("--board-c-port", required=True)
    parser.add_argument("--execute-read-only-snapshot", action="store_true",
                        help="explicitly execute read-only INFO/capacity/image checks")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.execute_read_only_snapshot:
        print(json.dumps({"result": "BLOCKED", "physical_io_started": False,
                          "reason": "explicit read-only execution flag is required"}, sort_keys=True))
        return 2
    ports = {
        "Board A": args.board_a_port,
        "Board B": args.board_b_port,
        "Board C": args.board_c_port,
    }
    try:
        inputs = live._load_frozen_inputs_from_directory(args.bundle_dir)
        ops = live.Esp8266LiveOps(ports, args.evidence_root)
        receipt = create_device_state_receipt(
            inputs=inputs, phase=args.phase, ports_by_board=ports,
            receipt_path=args.receipt_path, evidence_root=args.evidence_root,
            execute_read_only_snapshot=True, device_ops=ops,
        )
    except Exception as exc:
        print(json.dumps({"result": "BLOCKED", "failure_type": type(exc).__name__,
                          "physical_io_started": None}, sort_keys=True))
        return 2
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":  # pragma: no cover - exercised through CLI smoke tests
    raise SystemExit(main())
