#!/usr/bin/env python3
"""CLI for deterministic SDR8266 fixtures, analysis, DSP and serial diagnostics."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import __version__, digital, dsp, fixtures
from sdr8266.artifacts import append_suffix, validate_distinct_paths
from sdr8266.apfixture import (ChannelResponseExperimentError,
                               OwnedFixtureCaptureError,
                               capture_channel_response,
                               capture_with_owned_fixture,
                               operate_ap_fixture)
from sdr8266.compute_bench import run_compute_benchmark, write_receipt as write_compute_receipt
from sdr8266.formats import read_cf32, write_cf32, write_wav
from sdr8266.interoperability import import_s3_indexed_i8
from sdr8266.longcode import capture_long_code_pilot
from sdr8266.linkreplay import replay_link_capture
from sdr8266.rxwire import (RX_GAIN_PROFILES, RxCaptureAttemptError, capture_rx,
                            identify_rx)
from sdr8266.receipt_redaction import redact_device_error
from sdr8266.serialbench import TransportSetupError, benchmark, candidates, identify
from sdr8266.e4_holdout_provision import (
    E4HoldoutProvisioningError, prepare_e4_holdout, restore_e4_holdout,
)
from sdr8266.e4_board_c_v2_plan import e4_board_c_v2_dry_run
from sdr8266.e4_board_c_v2_provision import (
    e4_board_c_v2_provision_dry_run, e4_board_c_v2_restore_decision,
)
from sdr8266.txcontrol import (CustomTxCaptureError, E4HoldoutCaptureError,
                               build_e4_holdout_final_manifest,
                               capture_custom_ask_frame, capture_custom_envelope_pilot,
                               capture_custom_toneburst_comparison,
                               capture_e4_holdout_schedule, e4_holdout_dry_run,
                               operate_tx_fixture, test_active_estop)


def _json(value: object) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def _portable_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def _window_geometry(value: str) -> str:
    match = re.fullmatch(r"(\d{3,4})x(\d{3,4})", value)
    if not match:
        raise argparse.ArgumentTypeError("geometry must be WIDTHxHEIGHT")
    width, height = map(int, match.groups())
    if width < 900 or height < 580:
        raise argparse.ArgumentTypeError("workbench minimum size is 900x580")
    return value


def _rx_sample_count(value: str) -> int:
    try:
        count = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("sample count must be an integer") from exc
    if not 64 <= count <= 4096:
        raise argparse.ArgumentTypeError("sample count must be in 64..4096")
    return count


def _bounded_integer(label: str, minimum: int, maximum: int):
    """Build an argparse integer type with a concise help representation."""
    def parse(value: str) -> int:
        try:
            parsed = int(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"{label} must be an integer") from exc
        if not minimum <= parsed <= maximum:
            raise argparse.ArgumentTypeError(
                f"{label} must be in {minimum}..{maximum}"
            )
        return parsed

    return parse


def _rx_channel_list(value: str) -> tuple[int, ...]:
    try:
        channels = tuple(int(part.strip()) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("channels must be comma-separated integers") from exc
    if (len(channels) < 2 or len(channels) > 8 or len(set(channels)) != len(channels)
            or 13 not in channels or any(not 1 <= channel <= 13 for channel in channels)):
        raise argparse.ArgumentTypeError(
            "channels must contain channel 13 and at least one distinct channel in 1..13"
        )
    return channels


def command_ports(_args: argparse.Namespace) -> int:
    ports = candidates()
    _json({"authorized_bridge_class": "CH340 VID_1A86:PID_7523", "ports": ports,
           "warning": "Bridge identity alone does not identify a chip. INFO verifies the SDR8266 diagnostic firmware."})
    return 0


def command_info(args: argparse.Namespace) -> int:
    info = identify(args.port, args.baud)
    _json({key: value for key, value in info.items()
           if key not in {"chip_id", "flash_chip_id"}})
    return 0


def command_rx_info(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).isoformat()
    try:
        info = identify_rx(args.port)
        receipt = {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL",
            "created_utc": now,
            "device_alias": f"Board {args.board}",
            "result": "PASS",
            "firmware": {key: value for key, value in info.items()
                         if key not in {"chip_id", "flash_chip_id"}},
            "physical_capture_started": False,
            "rf_stimulus_used": False,
            "scope": "One-shot firmware identity and startup radio=off report only; no RX capture or RF stimulus.",
        }
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL",
            "created_utc": now,
            "device_alias": f"Board {args.board}",
            "result": "FAIL",
            "physical_capture_started": False,
            "rf_stimulus_used": False,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "scope": "Identity/startup probe failed; no RX capture or RF stimulus.",
        }
    _json(receipt)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0 if receipt["result"] == "PASS" else 2


def command_bench(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "transport" / f"board-{args.board.lower()}-{args.baud}-{now}"
    try:
        receipt = benchmark(args.port, f"Board {args.board}", args.bytes, args.seed,
                            args.baud, prefix, args.timeout)
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-FOUND-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "bridge": "CH340 USB-to-UART",
            "baud": args.baud,
            "data_bits": 8,
            "stop_bits": 2 if args.baud >= 921600 else 1,
            "requested_payload_bytes": args.bytes,
            "received_payload_bytes": 0,
            "frames_valid": 0,
            "result": "FAIL",
            "physical_payload_test_started": False if isinstance(exc, TransportSetupError) else None,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "created_utc": now,
            "software_version": __version__,
            "notes": "Failed or incomplete attempt retained; do not interpret as a throughput measurement.",
        }
        prefix.parent.mkdir(parents=True, exist_ok=True)
        append_suffix(prefix, ".json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        _json(receipt)
        return 2
    receipt["created_utc"] = now
    receipt["software_version"] = __version__
    if receipt.get("receipt_file"):
        append_suffix(prefix, ".json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return 0 if receipt["result"] == "PASS" else 2


def command_compute_bench(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = (Path(args.output) if args.output else ROOT / "evidence" / "physical" / "compute" /
              f"board-{args.board.lower()}-fir-{now}.json")
    try:
        receipt = run_compute_benchmark(args.port, args.board, args.trials, args.timeout)
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-FOUND-001",
            "claim_class": "PHYSICAL",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "device_alias": f"Board {args.board}",
            "serial_port": args.port,
            "result": "FAIL",
            "physical_benchmark_started": None,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "scope": "DSP benchmark attempt did not produce a validated physical result.",
        }
        result_code = 2
    else:
        result_code = 0 if receipt["result"] == "PASS" else 2
    receipt["receipt_file"] = _portable_path(output)
    write_compute_receipt(output, receipt)
    _json(receipt)
    return result_code


def command_rx_capture(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "rx" / f"board-{args.board.lower()}-ch{args.channel}-k{args.k}-{now}"
    try:
        receipt = capture_rx(args.port, f"Board {args.board}", args.channel,
                             args.samples, args.k, args.source_label, prefix,
                             timeout_s=args.timeout, prepare_receiver=True,
                             decimation=args.decimation,
                             gain_profile=args.gain_profile,
                             pll_offset_units=args.pll_offset_units,
                             capture_moments=args.capture_moments,
                             low_if_hz=args.low_if_hz,
                             low_if_decimation=args.low_if_decimation)
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "channel": args.channel,
            "window_k": args.k,
            "requested_samples": args.samples,
            "sample_decimation": args.decimation,
            "requested_pll_offset_units": args.pll_offset_units,
            "receiver_gain_profile_requested": args.gain_profile,
            "received_samples": getattr(exc, "partial_sample_count", 0),
            "result": "FAIL",
            "physical_capture_started": exc.capture_started if isinstance(exc, RxCaptureAttemptError) else None,
            "capture_stage": exc.stage if isinstance(exc, RxCaptureAttemptError) else "unknown",
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "partial_artifacts": getattr(exc, "partial_artifacts", None),
            "created_utc": now,
            "scope": "Failed receive attempt; acquisition state is reported at the last verified protocol stage. Not a calibrated RF measurement.",
        }
        prefix.parent.mkdir(parents=True, exist_ok=True)
        append_suffix(prefix, ".capture.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        _json(receipt)
        return 2
    receipt["created_utc"] = now
    append_suffix(prefix, ".capture.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return 0 if receipt["result"] == "PASS" else 2


def command_ap_fixture(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "rx-source" / f"board-{args.board.lower()}-ap-fixture-{args.action}-{now}.json"
    try:
        def report_session_start(response: str) -> None:
            print(response, flush=True)

        receipt = operate_ap_fixture(
            args.port, f"Board {args.board}", args.action,
            session_ms=args.session_ms, on_started=report_session_start,
        )
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
        result_code = 0
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "action": args.action,
            "result": "FAIL",
            "created_utc": now,
            "software_version": __version__,
            "failure": {
                "type": type(exc).__name__,
                "message": str(exc),
                "capture_cause": ({
                    "type": type(exc.capture_error).__name__,
                    "message": str(exc.capture_error),
                    "partial_artifacts": getattr(exc.capture_error, "partial_artifacts", None),
                } if isinstance(exc, OwnedFixtureCaptureError) and exc.capture_error else None),
            },
            "scope": "Fixture command failed; no successful source state was verified.",
        }
        result_code = 2
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return result_code


def command_rx_fixture_capture(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.board == args.source_board:
        raise ValueError("receiver and owned AP source must be different identified boards")
    prefix = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "rx" / f"board-{args.board.lower()}-owned-ap-from-{args.source_board.lower()}-ch13-k{args.k}-{now}"
    try:
        receipt = capture_with_owned_fixture(
            source_port=args.source_port,
            receiver_port=args.port,
            source_alias=f"Board {args.source_board}",
            receiver_alias=f"Board {args.board}",
            output_prefix=prefix,
            sample_count=args.samples,
            window_k=args.k,
            timeout_s=args.timeout,
        )
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "source_device_alias": f"Board {args.source_board}",
            "channel": 13,
            "window_k": args.k,
            "requested_samples": args.samples,
            "received_samples": (
                getattr(exc.capture_error, "partial_sample_count", 0)
                if isinstance(exc, OwnedFixtureCaptureError) and exc.capture_error else 0
            ),
            "result": "FAIL",
            "physical_capture_started": exc.capture_started if isinstance(exc, OwnedFixtureCaptureError) else None,
            "source_control": exc.source_control if isinstance(exc, OwnedFixtureCaptureError) else None,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "created_utc": now,
            "software_version": __version__,
            "scope": "Owned-source finite receiver attempt; values are relative and are not calibrated RF measurements.",
        }
    output = append_suffix(prefix, ".capture.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return 0 if receipt.get("result") == "PASS" else 2


def command_rx_channel_response(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.output) if args.output else (
        ROOT / "evidence" / "physical" / "rx"
        / f"board-a-ap-channel-response-{now}"
    )
    try:
        report = capture_channel_response(
            source_port=args.source_port,
            receiver_port=args.port,
            source_alias=f"Board {args.source_board}",
            receiver_alias=f"Board {args.board}",
            output_prefix=prefix,
            channels=args.channels,
            repeats=args.repeats,
            sample_count=args.samples,
            window_k=args.k,
            timeout_s=args.timeout,
        )
    except ChannelResponseExperimentError as exc:
        _json({"result": "FAIL", "report_file": _portable_path(exc.report_path),
               "report": exc.report})
        return 2
    except Exception as exc:
        _json({"result": "FAIL", "failure": {"type": type(exc).__name__,
                                                 "message": str(exc)}})
        return 2
    _json({**report, "report_file": _portable_path(append_suffix(prefix, ".response.json"))})
    return 0 if report["result"] == "PASS" else 2


def command_tx_fixture(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "tx" / f"board-{args.board.lower()}-tx-toneburst-{args.action}-{now}.json"
    try:
        receipt = operate_tx_fixture(args.port, f"Board {args.board}", args.action)
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
        result_code = 0
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-TX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "action": args.action,
            "result": "FAIL",
            "created_utc": now,
            "software_version": __version__,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "scope": "Status/ESTOP operation failed; no host start operation was attempted.",
        }
        result_code = 2
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return result_code


def command_tx_active_estop(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = (Path(args.output) if args.output else ROOT / "evidence" / "physical" / "tx" /
              f"board-{args.board.lower()}-active-estop-{now}.json")
    try:
        receipt = test_active_estop(
            args.port, f"Board {args.board}", pll_offset_units=args.pll_offset_units,
        )
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
        result_code = 0 if receipt["result"] == "PASS" else 2
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-TX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "action": "one-fixed-tone-active-estop",
            "result": "FAIL",
            "created_utc": now,
            "software_version": __version__,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "scope": "Active-stop test controller failed; final firmware state must be checked separately.",
        }
        result_code = 2
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return result_code


def command_tx_toneburst_test(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "tx" / (
        f"board-{args.board.lower()}-rx-board-{args.source_board.lower()}-toneburst-ch1-{now}"
    )
    try:
        receipt = capture_custom_toneburst_comparison(
            source_port=args.source_port,
            receiver_port=args.port,
            source_alias=f"Board {args.source_board}",
            receiver_alias=f"Board {args.board}",
            output_prefix=prefix,
            repeats=args.repeats,
            sample_count=args.samples,
            receiver_channel=args.channel,
            receiver_window_k=args.window_k,
            receiver_pll_offset_units=args.rx_pll_offset_units,
            source_pll_offset_units=args.tx_pll_offset_units,
            receiver_low_if_hz=args.low_if_hz,
            receiver_low_if_decimation=args.low_if_decimation,
        )
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
        output = append_suffix(prefix, ".comparison.json")
        result_code = 0 if receipt["result"] == "PASS" else 2
    except Exception as exc:
        output = append_suffix(prefix, ".comparison.json")
        receipt = {
            "mission": "SDR8266-TX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "source_device_alias": f"Board {args.source_board}",
            "result": "FAIL",
            "created_utc": now,
            "software_version": __version__,
            "baseline_receipts": getattr(exc, "baseline", []),
            "source_control": getattr(exc, "source_control", None),
            "failure": {
                "type": type(exc).__name__,
                "message": str(exc),
                "capture_error": ({
                    "type": type(exc.capture_error).__name__,
                    "message": str(exc.capture_error),
                    "partial_artifacts": getattr(exc.capture_error, "partial_artifacts", None),
                } if isinstance(exc, CustomTxCaptureError) and exc.capture_error else None),
            },
            "scope": "Bounded owner-controlled TX comparison failed; receiver data remains relative and uncalibrated.",
        }
        result_code = 2
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return result_code


def command_tx_ask_link(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "link" / (
        f"board-{args.source_board.lower()}-to-board-{args.board.lower()}-ask-2412-{now}"
    )
    output = append_suffix(prefix, ".ask-link.json")
    try:
        receipt = capture_custom_ask_frame(
            source_port=args.source_port,
            receiver_port=args.port,
            source_alias=f"Board {args.source_board}",
            receiver_alias=f"Board {args.board}",
            output_prefix=prefix,
            repeats=args.repeats,
            sample_count=args.samples,
            receiver_window_k=args.window_k,
            receiver_gain_profile=args.gain_profile,
            frame_profile_id=args.frame_id,
            receiver_decimation=args.decimation,
            receiver_pll_offset_units=args.rx_pll_offset_units,
            source_pll_offset_units=args.tx_pll_offset_units,
            capture_moments=args.capture_moments,
            receiver_low_if_hz=args.low_if_hz,
            receiver_low_if_decimation=args.low_if_decimation,
        )
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
        result_code = 0 if receipt["result"] == "PASS" else 2
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-LINK-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "source_device_alias": f"Board {args.source_board}",
            "result": "FAIL",
            "created_utc": now,
            "software_version": __version__,
            "baseline_captures": getattr(exc, "baseline", []),
            "source_control": getattr(exc, "source_control", None),
            "failure": {
                "type": type(exc).__name__,
                "message": str(exc),
                "capture_error": ({
                    "type": type(exc.capture_error).__name__,
                    "message": str(exc.capture_error),
                    "partial_artifacts": getattr(exc.capture_error, "partial_artifacts", None),
                } if isinstance(exc, CustomTxCaptureError) and exc.capture_error else None),
            },
            "scope": (
                "Fixed-frame controller failed. If a frame was armed, use an independent TX STATUS or "
                "ESTOP check before any further radio operation."
            ),
        }
        result_code = 2
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return result_code


def command_tx_e4_holdout(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan) if args.plan else ROOT / "research" / "receiver-inference-002" / "e4-prospective-holdout-plan.json"
    synthesis_root = Path(args.synthesis_root)
    if args.dry_run:
        try:
            preview = e4_holdout_dry_run(plan_path, synthesis_root, args.output_dir)
            _json(preview)
            return 2 if preview["output_collisions"] else 0
        except Exception as exc:
            _json({"result": "FAIL", "physical_operations": "NOT_RUN", "serial_accessed": False,
                   "failure": {"type": type(exc).__name__, "message": str(exc)}})
            return 2
    try:
        receipt = capture_e4_holdout_schedule(
            plan_path=plan_path,
            synthesis_root=synthesis_root,
            output_dir=args.output_dir,
            receiver_port=args.receiver_port,
            source_port=args.source_port,
            idle_port=args.idle_port,
            session_path=args.session,
            idle_baud=args.idle_baud,
        )
        _json(receipt)
        return 0
    except E4HoldoutCaptureError as exc:
        _json({
            "result": "FAIL",
            "physical_operations": "CAPTURE_ATTEMPTED",
            "manifest_file": _portable_path(exc.manifest_path),
            "completed_rows": exc.manifest.get("completed_rows"),
            "planned_rows": exc.manifest.get("planned_rows"),
            "runtime_postrun": exc.manifest.get("runtime_postrun"),
            "failure": {"type": type(exc).__name__, "message": redact_device_error(
                exc, (args.receiver_port, args.source_port, args.idle_port),
            )},
        })
        return 2
    except Exception as exc:
        _json({"result": "FAIL", "physical_operations": "NOT_RUN",
               "failure": {"type": type(exc).__name__, "message": redact_device_error(
                   exc, (args.receiver_port, args.source_port, args.idle_port),
               )}})
        return 2


def command_tx_e4_holdout_finalize(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan) if args.plan else ROOT / "research" / "receiver-inference-002" / "e4-prospective-holdout-plan.json"
    templates_path = (Path(args.templates) if args.templates else
                      ROOT / "research" / "receiver-inference-002" / "e4-prospective-templates.json")
    root = Path(args.synthesis_root).resolve()
    output = Path(args.output)
    if not output.is_absolute():
        output = root / output
    output = output.resolve()
    try:
        output.relative_to(root)
        if output.exists():
            raise FileExistsError(f"refusing to overwrite final E4 manifest: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        manifest = build_e4_holdout_final_manifest(
            capture_manifest_path=args.capture_manifest,
            session_path=args.session,
            plan_path=plan_path,
            templates_path=templates_path,
            synthesis_root=root,
        )
        digest = hashlib.sha256(
            (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
        ).hexdigest()
        with output.open("xb") as stream:
            stream.write((json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
        _json({"result": "PASS", "manifest_file": _portable_path(output), "sha256": digest,
               "records": len(manifest["records"]), "serial_accessed": False})
        return 0
    except Exception as exc:
        _json({"result": "FAIL", "serial_accessed": False,
               "failure": {"type": type(exc).__name__, "message": str(exc)}})
        return 2


def command_tx_e4_holdout_prepare(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan) if args.plan else ROOT / "research" / "receiver-inference-002" / "e4-prospective-holdout-plan.json"
    synthesis_root = Path(args.synthesis_root).resolve()
    ports = {
        "Board A": args.receiver_port,
        "Board B": args.source_port,
        "Board C": args.idle_port,
    }
    if args.dry_run:
        try:
            preview = e4_holdout_dry_run(plan_path, synthesis_root, args.output_dir)
            preview["physical_operations"] = "NONE; no serial access, flash or RF"
            preview["install_flag_required"] = "--install-pinned-images"
            _json(preview)
            return 2 if preview["output_collisions"] else 0
        except Exception as exc:
            _json({"result": "FAIL", "physical_operations": "NOT_RUN",
                   "serial_accessed": False,
                   "failure": {"type": type(exc).__name__, "message": str(exc)}})
            return 2
    if not args.install_pinned_images:
        _json({"result": "NOT_RUN", "physical_operations": "NONE",
               "serial_accessed": False,
               "failure": {"type": "ExplicitActionRequired",
                           "message": "rerun with --install-pinned-images to verify originals and install the pinned A/B images"}})
        return 2
    try:
        receipt = prepare_e4_holdout(
            synthesis_root=synthesis_root,
            output_dir=args.output_dir,
            ports=ports,
            cable_route=args.cable_route,
            plan_path=plan_path,
        )
        receipt["physical_operations"] = "Original app readback plus two pinned radio-off firmware writes; no TX START"
        _json(receipt)
        return 0
    except E4HoldoutProvisioningError as exc:
        _json({"result": "FAIL", "physical_operations": "PROVISIONING_ATTEMPTED",
               "failure_receipt": _portable_path(exc.receipt_path),
               "failure": {"type": type(exc).__name__, "message": redact_device_error(
                   exc, ports.values(),
               )}})
        return 2
    except Exception as exc:
        _json({"result": "FAIL", "physical_operations": "PREFLIGHT_OR_PROVISIONING_MAY_HAVE_BEEN_ATTEMPTED",
               "failure": {"type": type(exc).__name__, "message": redact_device_error(
                   exc, ports.values(),
               )}})
        return 2


def command_tx_e4_holdout_restore(args: argparse.Namespace) -> int:
    if not args.restore_original_images:
        _json({"result": "NOT_RUN", "physical_operations": "NONE",
               "serial_accessed": False,
               "failure": {"type": "ExplicitActionRequired",
                           "message": "rerun with --restore-original-images to restore and read back the original app images"}})
        return 2
    ports = {
        "Board A": args.receiver_port,
        "Board B": args.source_port,
        "Board C": args.idle_port,
    }
    try:
        receipt = restore_e4_holdout(
            synthesis_root=args.synthesis_root,
            preflight_session=args.session,
            output_dir=args.output_dir,
            ports=ports,
            plan_path=args.plan,
        )
        receipt["physical_operations"] = "Original app readback/restore and all-board radio-off checks; no TX START"
        _json(receipt)
        return 0
    except E4HoldoutProvisioningError as exc:
        _json({"result": "FAIL", "physical_operations": "RESTORATION_ATTEMPTED",
               "failure_receipt": _portable_path(exc.receipt_path),
               "failure": {"type": type(exc).__name__, "message": redact_device_error(
                   exc, ports.values(),
               )}})
        return 2
    except Exception as exc:
        _json({"result": "FAIL", "physical_operations": "RESTORATION_OR_POSTRUN_CHECK_MAY_HAVE_BEEN_ATTEMPTED",
               "failure": {"type": type(exc).__name__, "message": redact_device_error(
                   exc, ports.values(),
               )}})
        return 2


def command_tx_e4_board_c_v2_dry_run(args: argparse.Namespace) -> int:
    """Show the role-aware Board C v2 plan without serial or filesystem writes."""
    try:
        result = e4_board_c_v2_dry_run(
            synthesis_root=args.synthesis_root,
            output_dir=args.output_dir,
            ports_by_board={
                "Board A": args.board_a_port,
                "Board B": args.board_b_port,
                "Board C": args.board_c_port,
            },
            plan_path=args.plan,
            templates_path=args.templates,
        )
        _json(result)
        return 2 if result["output_collisions"] else 0
    except Exception as exc:
        _json({
            "result": "FAIL",
            "draft_status": "DRAFT_NOT_EXECUTABLE",
            "physical_execution_permitted": False,
            "physical_operations": "NONE",
            "serial_accessed": False,
            "hardware_accessed": False,
            "radio_emission": False,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
        })
        return 2


def _e4_board_c_v2_ports(args: argparse.Namespace) -> dict[str, str]:
    return {
        "Board A": args.board_a_port,
        "Board B": args.board_b_port,
        "Board C": args.board_c_port,
    }


def command_tx_e4_board_c_v2_provision_dry_run(args: argparse.Namespace) -> int:
    """Bind the v2 provisioning order to pinned images without hardware access."""
    try:
        result = e4_board_c_v2_provision_dry_run(
            synthesis_root=args.synthesis_root,
            output_dir=args.output_dir,
            ports_by_board=_e4_board_c_v2_ports(args),
            plan_path=args.plan,
            templates_path=args.templates,
        )
        _json(result)
        return 0
    except Exception as exc:
        _json({
            "result": "FAIL",
            "draft_status": "DRAFT_NOT_EXECUTABLE",
            "physical_execution_permitted": False,
            "physical_execution_available": False,
            "physical_operations": "NOT_RUN",
            "serial_accessed": False,
            "hardware_accessed": False,
            "flash_write": False,
            "radio_emission": False,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
        })
        return 2


def command_tx_e4_board_c_v2_restore_decision(args: argparse.Namespace) -> int:
    """Evaluate supplied state JSON as an offline restore decision only."""
    try:
        provision_preview = json.loads(args.provision_preview.read_text(encoding="utf-8"))
        observed_profiles = json.loads(args.observed_profiles.read_text(encoding="utf-8"))
        if not isinstance(provision_preview, dict) or not isinstance(observed_profiles, dict):
            raise ValueError("preview and observed profiles must both contain JSON objects")
        result = e4_board_c_v2_restore_decision(
            synthesis_root=args.synthesis_root,
            output_dir=args.output_dir,
            provision_output_dir=args.provision_output_dir,
            ports_by_board=_e4_board_c_v2_ports(args),
            provision_preview=provision_preview,
            observed_profiles=observed_profiles,
            plan_path=args.plan,
            templates_path=args.templates,
        )
        _json(result)
        return 0
    except Exception as exc:
        _json({
            "result": "FAIL",
            "draft_status": "DRAFT_NOT_EXECUTABLE",
            "physical_execution_permitted": False,
            "physical_execution_available": False,
            "physical_operations": "NOT_RUN",
            "serial_accessed": False,
            "hardware_accessed": False,
            "flash_write": False,
            "radio_emission": False,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
        })
        return 2


def command_tx_envelope_pilot(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "link" / (
        f"board-{args.source_board.lower()}-to-board-{args.board.lower()}-pilot-{args.pattern_bits}-2412-{now}"
    )
    output = append_suffix(prefix, ".pilot-link.json")
    try:
        receipt = capture_custom_envelope_pilot(
            source_port=args.source_port,
            receiver_port=args.port,
            source_alias=f"Board {args.source_board}",
            receiver_alias=f"Board {args.board}",
            output_prefix=prefix,
            repeats=args.repeats,
            sample_count=args.samples,
            receiver_window_k=args.window_k,
            receiver_gain_profile=args.gain_profile,
            pattern_bits=args.pattern_bits,
            receiver_pll_offset_units=args.rx_pll_offset_units,
        )
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
        result_code = 0 if receipt["result"] == "PASS" else 2
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-RX-001 / SDR8266-TX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "source_device_alias": f"Board {args.source_board}",
            "result": "FAIL",
            "created_utc": now,
            "software_version": __version__,
            "baseline_captures": getattr(exc, "baseline", []),
            "source_control": getattr(exc, "source_control", None),
            "failure": {
                "type": type(exc).__name__,
                "message": str(exc),
                "capture_error": ({
                    "type": type(exc.capture_error).__name__,
                    "message": str(exc.capture_error),
                    "partial_artifacts": getattr(exc.capture_error, "partial_artifacts", None),
                } if isinstance(exc, CustomTxCaptureError) and exc.capture_error else None),
            },
            "scope": (
                "Fixed envelope-pilot controller failed. If the source was armed, issue an independent "
                "TX STATUS or ESTOP check before any further radio operation."
            ),
        }
        result_code = 2
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return result_code


def command_tx_long_code_pilot(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.output) if args.output else ROOT / "evidence" / "physical" / "link" / (
        f"board-{args.source_board.lower()}-to-board-{args.board.lower()}-long-code-2412-{now}"
    )
    output = append_suffix(prefix, ".long-code-pilot.json")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing evidence: {output}")
    try:
        receipt = capture_long_code_pilot(
            source_port=args.source_port,
            receiver_port=args.port,
            source_alias=f"Board {args.source_board}",
            receiver_alias=f"Board {args.board}",
            output_prefix=prefix,
            repeats=args.repeats,
            sample_count=args.samples,
            receiver_window_k=args.window_k,
            receiver_gain_profile=args.gain_profile,
            receiver_pll_offset_units=args.rx_pll_offset_units,
            receiver_low_if_hz=args.low_if_hz,
            receiver_low_if_decimation=args.low_if_decimation,
        )
        receipt["created_utc"] = now
        receipt["software_version"] = __version__
        result_code = 0 if receipt["result"] == "PASS" else 2
    except Exception as exc:
        receipt = {
            "mission": "SDR8266-RX-001 / SDR8266-TX-001",
            "claim_class": "PHYSICAL",
            "device_alias": f"Board {args.board}",
            "source_device_alias": f"Board {args.source_board}",
            "result": "FAIL",
            "created_utc": now,
            "software_version": __version__,
            "baseline_captures": getattr(exc, "baseline", []),
            "source_control": getattr(exc, "source_control", None),
            "failure": {
                "type": type(exc).__name__,
                "message": str(exc),
                "capture_error": ({
                    "type": type(exc.capture_error).__name__,
                    "message": str(exc.capture_error),
                    "partial_artifacts": getattr(exc.capture_error, "partial_artifacts", None),
                } if isinstance(exc, CustomTxCaptureError) and exc.capture_error else None),
            },
            "scope": (
                "The fixed long-code controller failed. If the source was armed, issue an independent "
                "TX STATUS or ESTOP check before any further radio operation."
            ),
        }
        result_code = 2
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt["receipt_file"] = _portable_path(output)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(receipt)
    return result_code


def command_fixture(args: argparse.Namespace) -> int:
    path = Path(args.output) if args.output else ROOT / "research" / "fixtures" / f"{args.kind}.cf32"
    iq, metadata = fixtures.make_fixture(args.kind, args.sample_rate, args.duration,
                                         args.tone, args.seed)
    data_path, manifest_path = write_cf32(path, iq, args.sample_rate, metadata)
    result: dict[str, object] = {
        "result": "PASS",
        "fixture": args.kind,
        "complex_file": str(data_path),
        "metadata_file": str(manifest_path),
        "sample_count": int(iq.size),
        "sample_rate_hz": args.sample_rate,
        "duration_s": float(iq.size / args.sample_rate),
        "sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
        "metadata": metadata,
    }
    if args.wav:
        audio, delay = dsp.demodulate(iq, args.sample_rate, args.kind.upper(),
                                      cutoff_hz=args.cutoff,
                                      deviation_hz=float(metadata.get("deviation_hz", min(1500.0, args.sample_rate * 0.1))),
                                      beat_hz=float(metadata.get("tone_hz", args.tone)),
                                      taps=args.taps)
        wav_path = write_wav(args.wav, audio, args.sample_rate)
        result["audio_wav"] = str(wav_path)
        result["filter_delay_samples_trimmed"] = delay
        result["wav_sha256"] = hashlib.sha256(wav_path.read_bytes()).hexdigest()
    if args.reference_wav:
        reference = fixtures.procedural_audio(args.sample_rate, args.duration, args.tone)
        reference_path = write_wav(args.reference_wav, reference, args.sample_rate)
        result["reference_wav"] = str(reference_path)
        result["reference_wav_sha256"] = hashlib.sha256(reference_path.read_bytes()).hexdigest()
    _json(result)
    return 0


def command_analyze(args: argparse.Namespace) -> int:
    iq, metadata = read_cf32(args.path)
    fs = float(metadata["sample_rate_hz"])
    hz, db = dsp.spectrum(iq, fs, min(args.fft_size, iq.size))
    peak = int(np.argmax(db))
    guard = max(1, len(db) // 100)
    noise = np.concatenate((db[:max(0, peak - guard)], db[min(len(db), peak + guard + 1):]))

    def portable_path(value: str | Path) -> str:
        resolved = Path(value).resolve()
        try:
            return resolved.relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            return Path(value).name

    def optional_count(name: str) -> int | None:
        value = metadata.get(name)
        return int(value) if value is not None else None

    report = {
        "result": "PASS",
        "claim_class": "NATIVE-EXECUTED",
        "file": portable_path(args.path),
        "sample_rate_hz": fs,
        "sample_count": int(iq.size),
        "duration_s": float(iq.size / fs),
        "format": metadata.get("format"),
        "dc_i": float(np.mean(iq).real),
        "dc_q": float(np.mean(iq).imag),
        "rms_linear": dsp.rms(iq),
        "relative_iq_magnitude_percentiles": {
            "p05": float(np.percentile(np.abs(iq), 5)),
            "p50": float(np.percentile(np.abs(iq), 50)),
            "p95": float(np.percentile(np.abs(iq), 95)),
            "p99": float(np.percentile(np.abs(iq), 99)),
            "max": float(np.max(np.abs(iq))),
        },
        "strongest_bin_hz": float(hz[peak]),
        "strongest_bin_dbfs": float(db[peak]),
        "median_spectrum_dbfs_excluding_peak_guard": float(np.median(noise)) if noise.size else None,
        "gap_count": optional_count("gap_count"),
        "dropped_samples": optional_count("dropped_samples"),
        "metadata": metadata,
    }
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        report["receipt_file"] = portable_path(output)
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(report)
    return 0


def command_import_s3_i8(args: argparse.Namespace) -> int:
    report = import_s3_indexed_i8(args.input, args.integrity, args.erasures, args.output)
    _json(report)
    return 0


def command_demod(args: argparse.Namespace) -> int:
    iq, metadata = read_cf32(args.input)
    fs = float(metadata["sample_rate_hz"])
    deviation = args.deviation or float(metadata.get("deviation_hz", min(2500.0, fs * 0.1)))
    beat = args.beat or float(metadata.get("tone_hz", 700.0))
    audio, delay = dsp.demodulate(iq, fs, args.mode, offset_hz=args.offset,
                                  cutoff_hz=args.cutoff, deviation_hz=deviation,
                                  beat_hz=beat, taps=args.taps)
    path = write_wav(args.output, audio, fs, peak=args.peak)
    _json({"result": "PASS", "claim_class": "NATIVE-EXECUTED", "input": args.input,
           "output_wav": str(path), "mode": args.mode.upper(), "sample_rate_hz": fs,
           "audio_samples": int(audio.size), "filter_delay_samples_trimmed": delay,
           "wav_peak_fraction_full_scale": args.peak,
           "wav_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
           "source_gaps": int(metadata.get("gap_count", 0)),
           "source_dropped_samples": int(metadata.get("dropped_samples", 0))})
    return 0


def command_link(args: argparse.Namespace) -> int:
    payload = bytes.fromhex(args.payload_hex) if args.payload_hex else bytes(range(64)) + b"SDR8266"
    tx = digital.encode_frame(payload, args.sequence, args.sps, args.sample_rate)
    rx = digital.channel(tx, args.sample_rate, args.snr, args.cfo,
                         args.phase, args.timing_offset, args.seed)
    decoded = digital.decode_frame(rx, args.sps)
    report = {
        "mission": "SDR8266-LINK-001",
        "software_version": __version__,
        "result": "PASS" if decoded.frame_valid and decoded.payload == payload else "FAIL",
        "claim_class": "DERIVED/SIMULATED",
        "sequence": decoded.sequence,
        "payload_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "frame_valid": decoded.frame_valid,
        "payload_equal": decoded.payload == payload,
        "preamble_bit_errors": decoded.bit_errors,
        "timing_offset_recovered_samples": decoded.sample_offset,
        "estimated_cfo_cycles_per_symbol": decoded.cfo_cycles_per_symbol,
        "estimated_cfo_hz": decoded.cfo_cycles_per_symbol * args.sample_rate / args.sps,
        "channel": {"snr_db": args.snr, "cfo_hz": args.cfo,
                    "phase_rad": args.phase, "timing_offset_samples": args.timing_offset,
                    "seed": args.seed},
        "sample_rate_hz": args.sample_rate,
        "samples_per_symbol": args.sps,
        "duration_s": float(rx.size / args.sample_rate),
        "note": "Synthetic baseband link only; no board or RF was used.",
    }
    requested_outputs: list[Path] = []
    if args.capture:
        capture_candidate = Path(args.capture)
        requested_outputs.extend((
            capture_candidate,
            capture_candidate.with_suffix(capture_candidate.suffix + ".json"),
        ))
    if args.output:
        requested_outputs.append(Path(args.output))
    validate_distinct_paths(*requested_outputs)
    if args.capture:
        capture_path = Path(args.capture)
        capture_sidecar = capture_path.with_suffix(capture_path.suffix + ".json")
        if capture_path.exists() or capture_sidecar.exists():
            raise FileExistsError("refusing to overwrite an existing link capture or sidecar")
        capture_path, capture_sidecar = write_cf32(
            capture_path,
            rx,
            args.sample_rate,
            {
                "capture_mode": "synthetic-bpsk-channel-output",
                "claim_class": "DERIVED/SIMULATED",
                "source": "sdr8266.digital.encode_frame + channel",
                "sequence": args.sequence & 0xFFFFFFFF,
                "payload_bytes": len(payload),
                "payload_sha256": hashlib.sha256(payload).hexdigest(),
                "channel": report["channel"],
                "gap_count": 0,
                "dropped_samples": 0,
                "rf_or_hardware_used": False,
            },
        )
        report["capture"] = {
            "file": _portable_path(capture_path),
            "sha256": hashlib.sha256(capture_path.read_bytes()).hexdigest(),
            "metadata_file": _portable_path(capture_sidecar),
            "metadata_sha256": hashlib.sha256(capture_sidecar.read_bytes()).hexdigest(),
        }
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        report["receipt_file"] = _portable_path(output)
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(report)
    return 0 if report["result"] == "PASS" else 2


def command_link_replay(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    requested_paths = [input_path, input_path.with_suffix(input_path.suffix + ".json")]
    if args.output:
        requested_paths.append(Path(args.output))
    validate_distinct_paths(*requested_paths)
    payload = bytes.fromhex(args.expected_payload_hex) if args.expected_payload_hex else None
    report = replay_link_capture(
        input_path,
        samples_per_symbol=args.sps,
        expected_payload=payload,
        expected_sequence=args.expected_sequence,
        max_cfo_cycles_per_symbol=args.max_cfo_cycles_per_symbol,
    )
    report["software_version"] = __version__
    report["mission"] = "SDR8266-LINK-001"
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        report["receipt_file"] = _portable_path(output)
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    _json(report)
    return 0 if report["result"] == "PASS" else 2


def command_tx_model(args: argparse.Namespace) -> int:
    iq, metadata = fixtures.make_fixture(args.kind, args.sample_rate, args.duration,
                                         args.tone, args.seed)
    # Fixture peak is normalized to one for comparison against a symmetric DAC-like range.
    peak = max(float(np.max(np.abs(iq))), 1e-15)
    normalized = iq / peak
    quantized = dsp.quantize_iq(normalized, args.bits, 1.0)
    error = quantized - normalized
    phase_count, largest_phase_step = dsp.phase_jumps(quantized)
    report = {
        "result": "PASS",
        "claim_class": "DERIVED/SIMULATED",
        "modeled_modulation": metadata.get("modulation"),
        "quantizer_bits_per_component": args.bits,
        "sample_rate_hz": args.sample_rate,
        "sample_count": int(iq.size),
        "evm_rms_percent": float(dsp.rms(error) / max(dsp.rms(normalized), 1e-15) * 100.0),
        "quantization_snr_db": dsp.snr_db(normalized, quantized),
        "clipped_component_count": int(np.count_nonzero((np.abs(normalized.real) > 1.0) | (np.abs(normalized.imag) > 1.0))),
        "large_phase_steps_over_0_9pi": phase_count,
        "largest_phase_step_rad": largest_phase_step,
        "firmware_or_rf_emission": False,
        "note": "Offline quantization model only; no RF output, power, spectrum mask or compliance is inferred.",
    }
    _json(report)
    return 0


def command_workbench(args: argparse.Namespace) -> int:
    from workbench import launch
    launch(ROOT, args.geometry)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ports = sub.add_parser("ports", help="list enumerated CH340 candidates")
    ports.set_defaults(func=command_ports)

    info = sub.add_parser("info", help="verify the connected diagnostic board identity")
    info.add_argument("--port", required=True, help="explicit serial port, such as COM21")
    info.add_argument("--baud", type=int, default=115200)
    info.set_defaults(func=command_info)

    bench = sub.add_parser("bench", help="run a bounded deterministic serial transport test")
    bench.add_argument("--board", choices=("A", "B"), required=True)
    bench.add_argument("--port", required=True)
    bench.add_argument("--baud", type=int, default=115200)
    bench.add_argument("--bytes", type=int, default=262144)
    bench.add_argument("--seed", type=int, default=8266)
    bench.add_argument("--timeout", type=float, default=30.0)
    bench.add_argument("--output", help="receipt prefix; omit to use evidence/physical/transport")
    bench.set_defaults(func=command_bench)

    compute_bench = sub.add_parser(
        "compute-bench", help="measure a radio-disabled float/Q15 FIR kernel on an ESP8266",
    )
    compute_bench.add_argument("--board", choices=("A", "B"), required=True)
    compute_bench.add_argument("--port", required=True, help="explicit currently enumerated CH340 port")
    compute_bench.add_argument("--trials", type=int, choices=range(3, 16), default=7)
    compute_bench.add_argument("--timeout", type=float, default=15.0)
    compute_bench.add_argument("--output", help="write the physical DSP benchmark receipt")
    compute_bench.set_defaults(func=command_compute_bench)

    rx = sub.add_parser("rx-capture", help="capture a finite IQ_EST block from the RX specimen")
    rx.add_argument("--board", choices=("A", "B"), required=True)
    rx.add_argument("--port", required=True, help="explicit enumerated CH340 port")
    rx.add_argument("--source-label", required=True, help="operator attestation for an owned authorized RF fixture")
    rx.add_argument("--channel", type=int, required=True, choices=range(1, 14))
    rx.add_argument("--samples", type=int, default=1024)
    rx.add_argument("--k", type=int, default=10, choices=range(8, 13))
    rx.add_argument("--decimation", type=int, choices=(1, 4, 16), default=1,
                    help="average 4 or 16 adjacent IQ_EST windows per output")
    rx.add_argument("--gain-profile", choices=RX_GAIN_PROFILES,
                    default="sp8esa-rf0-vga0",
                    help="receiver gain mode (AGC or verified minimum RF0/VGA0)")
    rx.add_argument("--pll-offset-units", type=int, choices=range(-12, 13), default=0,
                    help="bounded receive LO offset from channel center in 1/1024 MHz steps")
    rx.add_argument("--capture-moments", action="store_true",
                    help="also record sparse raw RX_IQ register words (uninterpreted)")
    rx.add_argument("--low-if-hz", type=_bounded_integer("low-IF frequency", 20000, 400000),
                    metavar="HZ",
                    help="use the direct-IQ_EST low-IF path at this 20..400 kHz offset")
    rx.add_argument("--low-if-decimation", type=_bounded_integer("low-IF decimation", 4, 512),
                    metavar="N", default=256,
                    help="two-stage CIC decimation for low-IF acquisition")
    rx.add_argument("--timeout", type=float, default=60.0)
    rx.add_argument("--output", help="capture prefix; omit to use evidence/physical/rx")
    rx.set_defaults(func=command_rx_capture)

    rx_info = sub.add_parser("rx-info", help="verify RX candidate identity and radio-disabled startup")
    rx_info.add_argument("--board", choices=("A", "B"), required=True)
    rx_info.add_argument("--port", required=True)
    rx_info.add_argument("--output", help="write sanitized startup receipt to this path")
    rx_info.set_defaults(func=command_rx_info)

    ap = sub.add_parser("ap-fixture", help="operate the bounded owned standard-Wi-Fi RX source")
    ap.add_argument("--board", choices=("A", "B"), required=True,
                    help="explicitly identify the board currently running the AP fixture")
    ap.add_argument("--port", required=True, help="explicit currently enumerated CH340 port")
    ap.add_argument("--action", choices=("status", "start", "stop", "session", "timeout"), required=True)
    ap.add_argument("--session-ms", type=int, default=24_000,
                    help="for session only, hold source UART open for 1000..28000 ms before explicit stop")
    ap.add_argument("--output", help="write sanitized physical action receipt")
    ap.set_defaults(func=command_ap_fixture)

    rx_fixture = sub.add_parser(
        "rx-fixture-capture",
        help="start one board's bounded owned Wi-Fi source and capture it on the other",
    )
    rx_fixture.add_argument("--board", choices=("A", "B"), required=True,
                            help="the identified receiver board")
    rx_fixture.add_argument("--port", required=True, help="receiver board's current CH340 port")
    rx_fixture.add_argument("--source-board", choices=("A", "B"), required=True,
                            help="the other identified board running the owned standard-Wi-Fi fixture")
    rx_fixture.add_argument("--source-port", required=True, help="source board's current CH340 port")
    rx_fixture.add_argument("--samples", type=_rx_sample_count, default=1024)
    rx_fixture.add_argument("--k", type=int, default=12, choices=range(8, 13))
    rx_fixture.add_argument("--timeout", type=float, default=8.0)
    rx_fixture.add_argument("--output", help="capture prefix; omit to use evidence/physical/rx")
    rx_fixture.set_defaults(func=command_rx_fixture_capture)

    rx_response = sub.add_parser(
        "rx-channel-response",
        help="interleave owned-source-off/on IQ_EST captures across tuned ESP8266 channels",
    )
    rx_response.add_argument("--board", choices=("A", "B"), default="A")
    rx_response.add_argument("--port", required=True,
                             help="receiver board's current CH340 port")
    rx_response.add_argument("--source-board", choices=("A", "B"), default="B")
    rx_response.add_argument("--source-port", required=True,
                             help="source board running AP fixture 0.1.4 on its current CH340 port")
    rx_response.add_argument("--channels", type=_rx_channel_list, default=(13, 12, 8, 1),
                             help="comma-separated receiver tuning channels; must include 13")
    rx_response.add_argument("--repeats", type=int, choices=range(1, 5), default=2)
    rx_response.add_argument("--samples", type=_rx_sample_count, default=4096)
    rx_response.add_argument("--k", type=int, default=12, choices=range(8, 13))
    rx_response.add_argument("--timeout", type=float, default=5.0)
    rx_response.add_argument("--output", help="experiment prefix; existing evidence is never overwritten")
    rx_response.set_defaults(func=command_rx_channel_response)

    tx = sub.add_parser("tx-fixture", help="verify or emergency-stop a fixed TX specimen on either ESP8266 board")
    tx.add_argument("--board", choices=("A", "B"), required=True,
                    help="board currently running the fixed TX specimen")
    tx.add_argument("--port", required=True, help="TX board's current CH340 port")
    tx.add_argument("--action", choices=("status", "estop"), required=True)
    tx.add_argument("--output", help="write a sanitized physical status/stop receipt")
    tx.set_defaults(func=command_tx_fixture)

    tx_stop = sub.add_parser(
        "tx-active-estop",
        help="run one fixed burst and immediately queue TX ESTOP to exercise active shutdown",
    )
    tx_stop.add_argument("--board", choices=("A", "B"), required=True,
                         help="board currently running the fixed TX specimen")
    tx_stop.add_argument("--port", required=True, help="TX board's current CH340 port")
    tx_stop.add_argument("--pll-offset-units", type=int, choices=range(-12, 13), default=0,
                         help="optional bounded TX PLL setting; require center restore during ESTOP")
    tx_stop.add_argument("--output", help="write the single-run physical stop receipt")
    tx_stop.set_defaults(func=command_tx_active_estop)

    tx_test = sub.add_parser(
        "tx-toneburst-test",
        help="compare one ESP8266 receiver with the other board's fixed, bounded 2412 MHz toneburst",
    )
    tx_test.add_argument("--board", choices=("A", "B"), required=True,
                         help="receiver board alias (must differ from --source-board)")
    tx_test.add_argument("--port", required=True, help="receiver board's current CH340 port")
    tx_test.add_argument("--source-board", choices=("A", "B"), required=True,
                         help="source board running the fixed TX specimen")
    tx_test.add_argument("--source-port", required=True, help="source board's current CH340 port")
    tx_test.add_argument("--repeats", type=int, choices=(1, 2, 3), default=3)
    tx_test.add_argument("--samples", type=_rx_sample_count, default=4096,
                         help="receiver IQ_EST results per capture (64..4096)")
    tx_test.add_argument("--channel", type=int, choices=range(1, 14), default=1,
                         help="receiver Wi-Fi channel (source remains fixed on channel 1 / 2412 MHz)")
    tx_test.add_argument("--window-k", type=int, choices=range(8, 13), default=10,
                         help="RX IQ_EST window exponent (8..12; default 10)")
    tx_test.add_argument("--rx-pll-offset-units", type=int, choices=range(-12, 13), default=0,
                         help="receiver LO offset in 1/1024 MHz steps; test separately from TX offset")
    tx_test.add_argument("--tx-pll-offset-units", type=int, choices=range(-12, 13), default=0,
                         help="transmitter LO offset in 1/1024 MHz steps; test separately from RX offset")
    tx_test.add_argument("--low-if-hz", type=_bounded_integer("low-IF frequency", 20000, 400000),
                         metavar="HZ", help="capture the receiver through its direct low-IF path")
    tx_test.add_argument("--low-if-decimation", type=_bounded_integer("low-IF decimation", 4, 512),
                         metavar="N", default=256,
                         help="two-stage CIC decimation when --low-if-hz is set")
    tx_test.add_argument("--output", help="comparison output prefix; omit to use evidence/physical/tx")
    tx_test.set_defaults(func=command_tx_toneburst_test)

    tx_ask = sub.add_parser(
        "tx-ask-link",
        help="send one allowlisted fixed 1.2 s 2412 MHz ASK/OOK profile and decode peer ESP8266 IQ_EST",
    )
    tx_ask.add_argument("--board", choices=("A", "B"), required=True,
                        help="receiver board; it must differ from --source-board")
    tx_ask.add_argument("--port", required=True, help="receiver board's current CH340 port")
    tx_ask.add_argument("--source-board", choices=("A", "B"), required=True,
        help="source board running compatible fixed-waveform firmware 0.1.11 through 0.1.16")
    tx_ask.add_argument("--source-port", required=True, help="source board's current CH340 port")
    tx_ask.add_argument("--repeats", type=int, choices=(1, 2, 3), default=3)
    tx_ask.add_argument("--samples", type=_rx_sample_count, default=4096,
                        help="receiver IQ_EST results per capture (64..4096)")
    tx_ask.add_argument("--window-k", type=int, choices=range(8, 13), default=11,
                        help="IQ_EST receiver window setting (8..12; default 11)")
    tx_ask.add_argument("--decimation", type=int, choices=(4, 16), default=16,
                        help="receiver IQ_EST averaging factor (4 retains more updates; 4 or 16)")
    tx_ask.add_argument("--rx-pll-offset-units", type=int, choices=range(-12, 13), default=0,
                        help="receiver LO offset in 1/1024 MHz steps; test separately from TX offset")
    tx_ask.add_argument("--tx-pll-offset-units", type=int, choices=range(-12, 13), default=0,
                        help="transmitter LO offset in 1/1024 MHz steps; auto-stop must confirm center restore")
    tx_ask.add_argument("--gain-profile", choices=RX_GAIN_PROFILES,
                        default="sp8esa-rf0-vga0",
                        help="receiver gain mode for matched off/on captures")
    tx_ask.add_argument("--frame-id", type=int, choices=(0, 1, 2), default=0,
                        help="fixed firmware profile: 0=seq1/A5, 1=seq2/3C, 2=seq3/96")
    tx_ask.add_argument("--capture-moments", action="store_true",
                        help="also capture sparse raw RX_IQ register words on the receiver")
    tx_ask.add_argument("--low-if-hz", type=_bounded_integer("low-IF frequency", 20000, 400000),
                        metavar="HZ",
                        help="receive through direct-IQ_EST low-IF at this 20..400 kHz IF")
    tx_ask.add_argument("--low-if-decimation", type=_bounded_integer("low-IF decimation", 4, 512),
                        metavar="N", default=256,
                        help="two-stage CIC decimation for low-IF acquisition")
    tx_ask.add_argument("--output", help="output prefix; existing evidence is never overwritten")
    tx_ask.set_defaults(func=command_tx_ask_link)

    e4_prepare = sub.add_parser(
        "tx-e4-holdout-prepare",
        help="verify original ESP8266 profiles and install the pinned E4 RX/TX apps",
    )
    e4_prepare.add_argument("--synthesis-root", required=True,
                             help="root where plan-bound preflight/install receipts are stored")
    e4_prepare.add_argument("--receiver-port", required=True, help="current Board A CH340 port")
    e4_prepare.add_argument("--source-port", required=True, help="current Board B CH340 port")
    e4_prepare.add_argument("--idle-port", required=True, help="current Board C CH340 port")
    e4_prepare.add_argument("--output-dir", required=True,
                             help="new directory beneath --synthesis-root for receipts/readbacks")
    e4_prepare.add_argument("--cable-route", required=True,
                             help="as-found cable route; state when course/clearance is unmeasured")
    e4_prepare.add_argument("--plan", help="frozen plan path; defaults to the checked-in 20261203 plan")
    e4_prepare.add_argument("--install-pinned-images", action="store_true",
                             help="explicitly permit pinned A/B firmware writes after all identity/off/readback checks")
    e4_prepare.add_argument("--dry-run", action="store_true",
                             help="verify plan/output paths only; no serial access, flash or RF")
    e4_prepare.set_defaults(func=command_tx_e4_holdout_prepare)

    e4_holdout = sub.add_parser(
        "tx-e4-holdout",
        help="capture the frozen 36-row E4 schedule with bounded ASK source control",
    )
    e4_holdout.add_argument("--synthesis-root", required=True,
                            help="root where capture evidence will be stored, such as the main SDR8266 repo")
    e4_holdout.add_argument("--receiver-port", required=True, help="current Board A CH340 port")
    e4_holdout.add_argument("--source-port", required=True, help="current Board B CH340 port")
    e4_holdout.add_argument("--idle-port", required=True, help="current Board C CH340 port (read-only INFO? checks)")
    e4_holdout.add_argument("--idle-baud", type=int, choices=(460800,), default=460800,
                            help="pinned Board C rawburst 0.1.5 application baud")
    e4_holdout.add_argument("--output-dir", required=True,
                            help="new empty directory beneath --synthesis-root for all row artifacts")
    e4_holdout.add_argument("--session",
                            help="PASS plan-bound preflight/install JSON; mandatory for capture, ignored by --dry-run")
    e4_holdout.add_argument("--plan", help="frozen plan path; defaults to the checked-in 20261203 plan")
    e4_holdout.add_argument("--dry-run", action="store_true",
                            help="validate the plan and row order without serial access or file writes")
    e4_holdout.set_defaults(func=command_tx_e4_holdout)

    e4_finalize = sub.add_parser(
        "tx-e4-holdout-finalize",
        help="validate external preflight/install/restoration receipts and finalize an E4 capture manifest",
    )
    e4_finalize.add_argument("--synthesis-root", required=True,
                             help="root used by the capture manifest's relative evidence paths")
    e4_finalize.add_argument("--capture-manifest", required=True,
                             help="complete-but-incomplete capture manifest from tx-e4-holdout")
    e4_finalize.add_argument("--session", required=True,
                             help="completed session JSON based on session-scaffold.json")
    e4_finalize.add_argument("--output", required=True,
                             help="new final manifest path beneath --synthesis-root; never overwritten")
    e4_finalize.add_argument("--plan", help="frozen plan path; defaults to the checked-in 20261203 plan")
    e4_finalize.add_argument("--templates", help="frozen template artifact; defaults to the checked-in artifact")
    e4_finalize.set_defaults(func=command_tx_e4_holdout_finalize)

    e4_restore = sub.add_parser(
        "tx-e4-holdout-restore",
        help="restore pinned original Board A/B application images and verify all radios off",
    )
    e4_restore.add_argument("--synthesis-root", required=True,
                            help="root used by plan-bound provisioning and postrun receipts")
    e4_restore.add_argument("--session", required=True,
                            help="capture-ready preflight/install session JSON")
    e4_restore.add_argument("--receiver-port", required=True, help="current Board A CH340 port")
    e4_restore.add_argument("--source-port", required=True, help="current Board B CH340 port")
    e4_restore.add_argument("--idle-port", required=True, help="current Board C CH340 port")
    e4_restore.add_argument("--output-dir", required=True,
                             help="new directory beneath --synthesis-root for restoration receipts/readbacks")
    e4_restore.add_argument("--plan", help="frozen plan path; defaults to the checked-in 20261203 plan")
    e4_restore.add_argument("--restore-original-images", action="store_true",
                            help="explicitly restore A/B originals and verify C without flashing it")
    e4_restore.set_defaults(func=command_tx_e4_holdout_restore)

    e4_board_c_v2_preview = sub.add_parser(
        "tx-e4-board-c-v2-dry-run",
        help="validate and preview the non-executable Board C receiver replication plan",
    )
    e4_board_c_v2_preview.add_argument("--synthesis-root", required=True,
                                       help="root for the future evidence directory; it is not created")
    e4_board_c_v2_preview.add_argument("--output-dir", required=True,
                                       help="proposed future evidence directory beneath the synthesis root")
    e4_board_c_v2_preview.add_argument("--board-a-port", required=True,
                                       help="current locator for left idle Board A")
    e4_board_c_v2_preview.add_argument("--board-b-port", required=True,
                                       help="current locator for middle source Board B")
    e4_board_c_v2_preview.add_argument("--board-c-port", required=True,
                                       help="current locator for right receiver Board C")
    e4_board_c_v2_preview.add_argument("--plan", type=Path,
                                       help="draft plan path; defaults to the checked-in Board C plan")
    e4_board_c_v2_preview.add_argument("--templates", type=Path,
                                       help="template artifact; defaults to the checked-in frozen templates")
    e4_board_c_v2_preview.set_defaults(func=command_tx_e4_board_c_v2_dry_run)

    e4_board_c_v2_provision = sub.add_parser(
        "tx-e4-board-c-v2-provision-dry-run",
        help="bind the Board C v2 provision/restore order to local pinned images offline",
    )
    e4_board_c_v2_provision.add_argument("--synthesis-root", required=True,
                                         help="root for the future evidence directory; it is not created")
    e4_board_c_v2_provision.add_argument("--output-dir", required=True,
                                         help="proposed future evidence directory beneath the synthesis root")
    e4_board_c_v2_provision.add_argument("--board-a-port", required=True,
                                         help="current locator for left idle Board A")
    e4_board_c_v2_provision.add_argument("--board-b-port", required=True,
                                         help="current locator for middle source Board B")
    e4_board_c_v2_provision.add_argument("--board-c-port", required=True,
                                         help="current locator for right receiver Board C")
    e4_board_c_v2_provision.add_argument("--plan", type=Path,
                                         help="draft plan path; defaults to the checked-in Board C plan")
    e4_board_c_v2_provision.add_argument("--templates", type=Path,
                                         help="template artifact; defaults to the checked-in frozen templates")
    e4_board_c_v2_provision.set_defaults(func=command_tx_e4_board_c_v2_provision_dry_run)

    e4_board_c_v2_restore = sub.add_parser(
        "tx-e4-board-c-v2-restore-decision",
        help="classify caller-supplied Board C v2 states without querying or writing hardware",
    )
    e4_board_c_v2_restore.add_argument("--synthesis-root", required=True,
                                       help="root for the future evidence directory; it is not created")
    e4_board_c_v2_restore.add_argument("--output-dir", required=True,
                                       help="proposed restore-decision evidence path; it is not created")
    e4_board_c_v2_restore.add_argument("--provision-output-dir", required=True,
                                       help="same proposed evidence path used by the provision preview")
    e4_board_c_v2_restore.add_argument("--board-a-port", required=True,
                                       help="current locator for left idle Board A")
    e4_board_c_v2_restore.add_argument("--board-b-port", required=True,
                                       help="current locator for middle source Board B")
    e4_board_c_v2_restore.add_argument("--board-c-port", required=True,
                                       help="current locator for right receiver Board C")
    e4_board_c_v2_restore.add_argument("--provision-preview", type=Path, required=True,
                                       help="JSON produced by tx-e4-board-c-v2-provision-dry-run")
    e4_board_c_v2_restore.add_argument("--observed-profiles", type=Path, required=True,
                                       help="caller-supplied state JSON; no device query is performed")
    e4_board_c_v2_restore.add_argument("--plan", type=Path,
                                       help="draft plan path; defaults to the checked-in Board C plan")
    e4_board_c_v2_restore.add_argument("--templates", type=Path,
                                       help="template artifact; defaults to the checked-in frozen templates")
    e4_board_c_v2_restore.set_defaults(func=command_tx_e4_board_c_v2_restore_decision)

    tx_pilot = sub.add_parser(
        "tx-envelope-pilot",
        help="measure a fixed 1.6 s 2412 MHz ASK pilot on the peer ESP8266 RX",
    )
    tx_pilot.add_argument("--board", choices=("A", "B"), required=True,
                           help="receiver board; it must differ from --source-board")
    tx_pilot.add_argument("--port", required=True, help="receiver board's current CH340 port")
    tx_pilot.add_argument("--source-board", choices=("A", "B"), required=True,
                          help="source board running fixed TX envelope-pilot firmware 0.1.12 or 0.1.13")
    tx_pilot.add_argument("--source-port", required=True, help="source board's current CH340 port")
    tx_pilot.add_argument("--repeats", type=int, choices=(1, 2, 3), default=3)
    tx_pilot.add_argument("--samples", type=_rx_sample_count, default=4096,
                          help="receiver IQ_EST results per capture (64..4096)")
    tx_pilot.add_argument("--window-k", type=int, choices=range(8, 13), default=10)
    tx_pilot.add_argument("--gain-profile", choices=RX_GAIN_PROFILES,
                          default="sp8esa-rf0-vga0",
                          help="receiver gain mode for matched off/on captures")
    tx_pilot.add_argument("--pattern-bits", choices=("10101010", "11001100"),
                          default="10101010",
                          help="fixed ASK pattern selected by the transmitter")
    tx_pilot.add_argument("--rx-pll-offset-units", type=int, choices=range(-12, 13), default=0,
                          help="bounded receiver LO offset in 1/1024 MHz steps; transmitter remains centered")
    tx_pilot.add_argument("--output", help="output prefix; existing evidence is never overwritten")
    tx_pilot.set_defaults(func=command_tx_envelope_pilot)

    tx_long_code = sub.add_parser(
        "tx-long-code-pilot",
        help="compare matched radio-off and fixed 3.1 s long-code captures on the peer ESP8266",
    )
    tx_long_code.add_argument("--board", choices=("A", "B"), required=True,
                              help="receiver board; it must differ from --source-board")
    tx_long_code.add_argument("--port", required=True, help="receiver board's current CH340 port")
    tx_long_code.add_argument("--source-board", choices=("A", "B"), required=True,
                              help="source board running fixed TX long-code firmware 0.1.14 or later")
    tx_long_code.add_argument("--source-port", required=True,
                              help="source board's current CH340 port")
    tx_long_code.add_argument("--repeats", type=int, choices=(1, 2, 3), default=3)
    tx_long_code.add_argument("--samples", type=int, choices=(3072, 4096), default=4096,
                              help="finite receiver outputs; low-IF mode requires 4096")
    tx_long_code.add_argument("--window-k", type=int, choices=range(8, 13), default=12,
                              help="RX estimator window; the matched off baseline must fit the full code before TX")
    tx_long_code.add_argument("--gain-profile", choices=RX_GAIN_PROFILES,
                              default="sp8esa-rf0-vga0",
                              help="fixed receiver gain for matched off/on captures")
    tx_long_code.add_argument("--rx-pll-offset-units", type=int, choices=range(-12, 13), default=None,
                              help="bounded conventional receiver LO offset; default 8, forced to 0 for low-IF")
    tx_long_code.add_argument("--low-if-hz", type=_bounded_integer("low-IF frequency", 20000, 400000),
                              help="use the finite direct-IQ_EST low-IF path and magnitude-envelope timing fit")
    tx_long_code.add_argument("--low-if-decimation", type=_bounded_integer("low-IF decimation", 4, 512),
                              default=256,
                              help="low-IF CIC decimation; a 4096-sample capture is required")
    tx_long_code.add_argument("--output", help="output prefix; existing evidence is never overwritten")
    tx_long_code.set_defaults(func=command_tx_long_code_pilot)

    fixture = sub.add_parser("fixture", help="generate original reproducible complex I/Q")
    fixture.add_argument("--kind", choices=("am", "nfm", "usb", "lsb", "cw"), default="nfm")
    fixture.add_argument("--sample-rate", type=float, default=24000.0)
    fixture.add_argument("--duration", type=float, default=1.0)
    fixture.add_argument("--tone", type=float, default=1000.0)
    fixture.add_argument("--seed", type=int, default=8266)
    fixture.add_argument("--output")
    fixture.add_argument("--wav", help="also demodulate into conservative PCM16 WAV")
    fixture.add_argument("--reference-wav", help="also export the original procedural audio for comparison")
    fixture.add_argument("--cutoff", type=float, default=3000.0)
    fixture.add_argument("--taps", type=int, default=129)
    fixture.set_defaults(func=command_fixture)

    analyze = sub.add_parser("analyze", help="report IQ rates, DC, level and strongest spectral bin")
    analyze.add_argument("path")
    analyze.add_argument("--fft-size", type=int, default=8192)
    analyze.add_argument("--output", help="write the analysis receipt as JSON")
    analyze.set_defaults(func=command_analyze)

    import_s3 = sub.add_parser(
        "import-s3-i8",
        help="convert a gap-free ESP32-S3 indexed I/-Q int8 capture to workbench CF32",
    )
    import_s3.add_argument("--input", required=True, help="indexed interleaved signed-I8 I/-Q file")
    import_s3.add_argument("--integrity", required=True, help="paired IQ integrity JSON")
    import_s3.add_argument("--erasures", required=True, help="paired IQ erasure JSON")
    import_s3.add_argument("--output", required=True, help="output .cf32 path")
    import_s3.set_defaults(func=command_import_s3_i8)

    demod = sub.add_parser("demod", help="reconstruct audio from an SDR8266 CF32 capture")
    demod.add_argument("input")
    demod.add_argument("output")
    demod.add_argument("--mode", choices=("AM", "NFM", "USB", "LSB", "CW"), required=True)
    demod.add_argument("--offset", type=float, default=0.0)
    demod.add_argument("--cutoff", type=float, default=3000.0)
    demod.add_argument("--deviation", type=float)
    demod.add_argument("--beat", type=float)
    demod.add_argument("--taps", type=int, default=129)
    demod.add_argument("--peak", type=float, default=0.5)
    demod.set_defaults(func=command_demod)

    link = sub.add_parser("link", help="run a framed synthetic BPSK link with seeded impairments")
    link.add_argument("--payload-hex")
    link.add_argument("--sequence", type=int, default=1)
    link.add_argument("--sample-rate", type=float, default=24000.0)
    link.add_argument("--sps", type=int, default=8)
    link.add_argument("--snr", type=float, default=22.0)
    link.add_argument("--cfo", type=float, default=0.4)
    link.add_argument("--phase", type=float, default=1.2)
    link.add_argument("--timing-offset", type=int, default=3)
    link.add_argument("--seed", type=int, default=8266)
    link.add_argument("--capture", help="write channel output as reusable CF32; no RF or hardware")
    link.add_argument("--output", help="write the simulation receipt JSON")
    link.set_defaults(func=command_link)

    link_replay = sub.add_parser(
        "link-replay", help="decode and measure one framed BPSK record from a CF32 capture"
    )
    link_replay.add_argument("input", type=Path, help="CF32 complex I/Q file with JSON sidecar")
    link_replay.add_argument("--sps", type=int, default=8, help="samples per symbol (2..128)")
    link_replay.add_argument("--expected-payload-hex",
                             help="optional oracle payload for BER and exact-match accounting")
    link_replay.add_argument("--expected-sequence", type=int,
                             help="optional expected u32 frame sequence")
    link_replay.add_argument("--max-cfo-cycles-per-symbol", type=float, default=0.25,
                             help="bounded CFO acquisition span, 0..less than 0.5 cycles/symbol")
    link_replay.add_argument("--output", help="write the replay receipt JSON")
    link_replay.set_defaults(func=command_link_replay)

    model = sub.add_parser("tx-model", help="compare an offline waveform with a component quantizer")
    model.add_argument("--kind", choices=("am", "nfm", "usb", "lsb", "cw"), default="nfm")
    model.add_argument("--bits", type=int, choices=range(2, 17), default=4)
    model.add_argument("--sample-rate", type=float, default=24000.0)
    model.add_argument("--duration", type=float, default=1.0)
    model.add_argument("--tone", type=float, default=1000.0)
    model.add_argument("--seed", type=int, default=8266)
    model.set_defaults(func=command_tx_model)

    gui = sub.add_parser("workbench", help="open the replay-first Windows SDR workbench")
    gui.add_argument("--geometry", type=_window_geometry, default="1180x760",
                     help="initial window size (minimum 900x580), e.g. 1180x760")
    gui.set_defaults(func=command_workbench)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
