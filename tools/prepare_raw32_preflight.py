#!/usr/bin/env python3
"""Collect fresh, status-only identity receipts for the RAW32 A/C experiment."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import emergency_rawburst_off, identify_rawburst_port  # noqa: E402
from sdr8266.serialbench import (  # noqa: E402
    candidates,
    hardware_id_fingerprint,
    validate_candidate_fingerprint,
)
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402


def _receiver_receipt(alias: str, port: str, baud: int,
                      identity_sha256: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity_sha256)
    info = identify_rawburst_port(port, baud=baud)
    return {
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-STATUS-ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "device_alias": f"Board {alias}",
        "port": port,
        "usb_identity_sha256": identity_sha256,
        "host_serial": {"baud": baud, "format": "8N1"},
        "result": "PASS",
        "firmware": info,
        "capture_started": False,
        "rf_stimulus_used": False,
        "scope": "Status-only INFO identity, linked memory-map gate and radio-off state.",
    }


def _source_receipt(port: str, identity_sha256: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity_sha256)
    status = operate_tx_fixture(port, "Board B", "status")
    return {
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-STATUS-ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "device_alias": "Board B",
        "port": port,
        "usb_identity_sha256": identity_sha256,
        "host_serial": {"baud": 115200, "format": "8N1"},
        "action": "status",
        "result": status.get("result"),
        "firmware": status.get("firmware", {}),
        "radio_off_verified": status.get("radio_off_verified") is True,
        "shutdown_checks_passed": status.get("shutdown_checks_passed") is True,
        "source_status_scope": status.get("scope"),
        "capture_started": False,
        "rf_stimulus_used": False,
    }


def _require_profile(receipt: dict[str, Any], alias: str) -> None:
    if (receipt.get("result") != "PASS" or
            receipt.get("device_alias") != f"Board {alias}" or
            receipt.get("capture_started") is not False or
            receipt.get("rf_stimulus_used") is not False):
        raise RuntimeError(f"Board {alias} status-only preflight did not pass")
    fingerprint = receipt.get("usb_identity_sha256")
    if not isinstance(fingerprint, str) or len(fingerprint) != 64:
        raise RuntimeError(f"Board {alias} has no frozen USB hardware identity")
    info = receipt.get("firmware", {})
    if alias in {"A", "C"}:
        expected = {"A": ("0.1.3", 80, 115200), "C": ("0.1.5", 160, 460800)}[alias]
        if (info.get("firmware") != "sdr8266-rawburst" or
                info.get("version") != expected[0] or info.get("cpu_mhz") != expected[1] or
                receipt.get("host_serial", {}).get("baud") != expected[2] or
                info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
                info.get("channel") != 0 or info.get("rx_pll_offset_units") != 0 or
                info.get("map_safe") is not True or info.get("radio") != "off"):
            raise RuntimeError(f"Board {alias} is not at its expected centered/off rawburst profile")
    else:
        capabilities = set(str(info.get("capabilities", "")).split(","))
        if (receipt.get("action") != "status" or
                info.get("firmware") != "sdr8266-tx-fixed-2412" or
                info.get("version") != "0.1.18" or
                info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
                info.get("channel") != 0 or info.get("tx_pll_offset_units") != 0 or
                info.get("center_mhz") != 0 or info.get("radio") != "off" or
                info.get("tone_gate_off_readback") is not True or
                info.get("tx_clock_readback") is not False or
                info.get("wifi_off_readback") is not True or
                info.get("shutdown_checks_passed") is not True or
                "rawburst-window" not in capabilities or
                receipt.get("radio_off_verified") is not True or
                receipt.get("shutdown_checks_passed") is not True):
            raise RuntimeError("Board B is not the centered/off TX 0.1.18 rawburst-window profile")


def collect(ports: dict[str, str], output_dir: Path) -> dict[str, Any]:
    if len({port.casefold() for port in ports.values()}) != 3:
        raise ValueError("Boards A, B and C require distinct explicit ports")
    try:
        output_dir.resolve().relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("preflight evidence directory must be inside the repository") from exc
    discovered = candidates()
    enumerated = sorted(item["port"] for item in discovered)
    missing = [port for port in ports.values()
               if port.casefold() not in {item.casefold() for item in enumerated}]
    if missing:
        raise RuntimeError(f"selected ports are not enumerated CH340 bridges: {missing}")
    identity = {}
    for alias, port in ports.items():
        matches = [item for item in discovered if item["port"].casefold() == port.casefold()]
        if len(matches) != 1:
            raise RuntimeError(f"Board {alias} port does not map to one CH340 identity")
        identity[alias] = hardware_id_fingerprint(matches[0].get("hardware_id"))
    if len(set(identity.values())) != 3:
        raise RuntimeError("Boards A/B/C need three distinct CH340 hardware identities")
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite preflight directory: {output_dir}")
    output_dir.mkdir(parents=True)
    failures: dict[str, str] = {}
    receipts: dict[str, dict[str, Any]] = {}
    baud_by_alias = {"A": 115200, "B": 115200, "C": 460800}
    for alias in "ABC":
        try:
            receipt = (_source_receipt(ports[alias], identity[alias]) if alias == "B" else
                       _receiver_receipt(alias, ports[alias], baud_by_alias[alias], identity[alias]))
            _require_profile(receipt, alias)
        except (Exception, KeyboardInterrupt) as exc:
            receipt = {
                "mission": "SDR8266-RX-001",
                "claim_class": "PHYSICAL-STATUS-ONLY",
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "device_alias": f"Board {alias}",
                "port": ports[alias],
                "usb_identity_sha256": identity[alias],
                "result": "FAIL",
                "capture_started": False,
                "rf_stimulus_used": False,
                "failure": {"type": type(exc).__name__, "message": str(exc)},
            }
            failures[alias] = f"{type(exc).__name__}: {exc}"
        receipts[alias] = receipt

    safe_off: dict[str, dict[str, Any]] = {}
    safe_off_interruptions: list[str] = []
    for alias in "ABC":
        try:
            validate_candidate_fingerprint(ports[alias], identity[alias])
            if alias == "B":
                status = operate_tx_fixture(ports[alias], "Board B", "estop")
                passed = (status.get("radio_off_verified") is True and
                          status.get("shutdown_checks_passed") is True)
            else:
                status = emergency_rawburst_off(ports[alias], baud_by_alias[alias])
                passed = (status.get("radio_off_verified") is True and
                          status.get("centered") is True)
            safe_off[alias] = {
                "result": "PASS" if passed else "FAIL",
                "device_alias": f"Board {alias}",
                "port": ports[alias],
                "usb_identity_sha256": identity[alias],
                "radio_off_verified": passed,
                "status": status,
                "attempts": [{
                    "attempt": 1,
                    "result": "PASS" if passed else "FAIL",
                    "status": status,
                }],
            }
        except KeyboardInterrupt as exc:
            safe_off_interruptions.append(alias)
            first_failure = {"type": type(exc).__name__, "message": str(exc)}
            attempts = [{"attempt": 1, "result": "INTERRUPTED", "failure": first_failure}]
            try:
                # The first serial context has unwound. Revalidate the frozen bridge
                # identity, then make one bounded, idempotent OFF/ESTOP retry.
                validate_candidate_fingerprint(ports[alias], identity[alias])
                if alias == "B":
                    status = operate_tx_fixture(ports[alias], "Board B", "estop")
                    passed = (status.get("radio_off_verified") is True and
                              status.get("shutdown_checks_passed") is True)
                else:
                    status = emergency_rawburst_off(ports[alias], baud_by_alias[alias])
                    passed = (status.get("radio_off_verified") is True and
                              status.get("centered") is True)
                attempts.append({
                    "attempt": 2,
                    "result": "PASS" if passed else "FAIL",
                    "status": status,
                })
                safe_off[alias] = {
                    "result": "PASS" if passed else "FAIL",
                    "device_alias": f"Board {alias}",
                    "port": ports[alias],
                    "usb_identity_sha256": identity[alias],
                    "radio_off_verified": passed,
                    "status": status,
                    "attempts": attempts,
                    "interrupted_attempt_retried": True,
                }
            except (Exception, KeyboardInterrupt) as retry_exc:
                attempts.append({
                    "attempt": 2,
                    "result": "FAIL",
                    "failure": {"type": type(retry_exc).__name__,
                                "message": str(retry_exc)},
                })
                safe_off[alias] = {
                    "result": "FAIL", "device_alias": f"Board {alias}",
                    "port": ports[alias], "usb_identity_sha256": identity[alias],
                    "radio_off_verified": False,
                    "failure": {"type": "KeyboardInterruptDuringSafeOff",
                                "first_attempt": first_failure,
                                "retry": attempts[-1]["failure"]},
                    "attempts": attempts,
                    "interrupted_attempt_retried": True,
                }
        except Exception as exc:
            safe_off[alias] = {
                "result": "FAIL", "device_alias": f"Board {alias}",
                "port": ports[alias], "usb_identity_sha256": identity[alias],
                "radio_off_verified": False,
                "failure": {"type": type(exc).__name__, "message": str(exc)},
                "attempts": [{"attempt": 1, "result": "FAIL",
                              "failure": {"type": type(exc).__name__,
                                          "message": str(exc)}}],
            }
        receipts[alias]["preflight_safe_off"] = safe_off[alias]
        receipts[alias]["radio_off_verified_at_collection_end"] = (
            safe_off[alias].get("radio_off_verified") is True)
        path = output_dir / f"board-{alias.lower()}.json"
        path.write_text(json.dumps(receipts[alias], indent=2, sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
    all_off = all(safe_off[alias].get("result") == "PASS" and
                  safe_off[alias].get("radio_off_verified") is True for alias in "ABC")
    safe_off_failures = {
        alias: safe_off[alias].get("failure", {"message": "safe-off verification failed"})
        for alias in "ABC" if safe_off[alias].get("result") != "PASS"
    }
    report = {
        "schema": "sdr8266-raw32-preflight-collection/1",
        "result": "PASS" if not failures and all_off and not safe_off_interruptions else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "enumerated_ch340_ports": enumerated,
        "selected_ports": ports,
        "usb_identity_sha256_by_alias": identity,
        "receipts": {alias: f"board-{alias.lower()}.json" for alias in "ABC"},
        "failures": failures,
        "safe_off_failures": safe_off_failures,
        "safe_off_interruptions": safe_off_interruptions,
        "preflight_profiles_passed": not failures,
        "preflight_safe_off": safe_off,
        "all_devices_radio_off_verified": all_off,
        "scope": "Status-only identity and safe-off preflight; no capture or RF stimulus.",
    }
    (output_dir / "collection.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for alias in "ABC":
        parser.add_argument(f"--board-{alias.lower()}-port", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = collect({alias: getattr(args, f"board_{alias.lower()}_port")
                          for alias in "ABC"}, args.output_dir)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
