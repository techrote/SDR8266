#!/usr/bin/env python3
"""Install the same RAW32 image on Boards A/C with an ordered identity chain."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import emergency_rawburst_off, identify_rawburst_port  # noqa: E402
from sdr8266.serialbench import validate_candidate, validate_candidate_fingerprint  # noqa: E402
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _repo_file(relative: str) -> Path:
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError(f"repository path escapes checkout: {relative}")
    return path


def _repo_relative(path: Path, label: str) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc


def _identities(plan: dict[str, Any]) -> dict[str, str]:
    values = {
        "A": plan.get("receivers", {}).get("A", {}).get("usb_identity_sha256"),
        "B": plan.get("source_profile", {}).get("usb_identity_sha256"),
        "C": plan.get("receivers", {}).get("C", {}).get("usb_identity_sha256"),
    }
    if any(not isinstance(value, str) or len(value) != 64 for value in values.values()):
        raise ValueError("preregistration has no frozen CH340 hardware identity fingerprints")
    if len(set(values.values())) != 3:
        raise ValueError("preregistered Board A/B/C hardware identities are not distinct")
    return values


def _validate_hardware_map(plan: dict[str, Any]) -> dict[str, str]:
    ports = {
        "A": plan["receivers"]["A"]["port_at_preflight"],
        "B": plan["source_profile"]["port_at_preflight"],
        "C": plan["receivers"]["C"]["port_at_preflight"],
    }
    identities = _identities(plan)
    if len({port.casefold() for port in ports.values()}) != 3:
        raise ValueError("frozen Board A/B/C serial ports are not distinct")
    for alias in "ABC":
        validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def _validate_plan(plan_path: Path, plan: dict[str, Any]) -> None:
    if plan.get("schema") != "sdr8266-raw32-matched-receiver-preregistration/1" or plan.get("result") != "NOT-RUN":
        raise ValueError("installation requires the frozen NOT-RUN RAW32 preregistration")
    _identities(plan)
    for relative, expected in plan.get("implementation_file_sha256", {}).items():
        source = _repo_file(relative)
        if not source.is_file() or _hash(source) != expected:
            raise ValueError(f"preregistered implementation source changed: {relative}")
    for item in plan.get("preflight_receipts", {}).values():
        receipt = _repo_file(item["file"])
        if not receipt.is_file() or _hash(receipt) != item["sha256"]:
            raise ValueError(f"preflight receipt changed: {item['file']}")
    map_ref = plan.get("raw32_map_receipt", {})
    map_path = _repo_file(map_ref.get("file", ""))
    if (not map_path.is_file() or _hash(map_path) != map_ref.get("sha256") or
            _read_json(map_path).get("result") != "PASS"):
        raise ValueError("RAW32 linked memory-map receipt hash/result check failed")
    for key, item in plan.get("artifacts", {}).items():
        image = _repo_file(item["image_file"])
        receipt = _repo_file(item["receipt_file"])
        if (not image.is_file() or not receipt.is_file() or
                _hash(image) != item["image_sha256"] or
                _hash(receipt) != item["receipt_sha256"]):
            raise ValueError(f"preregistered firmware artifact changed: {key}")


def _receiver_status(alias: str, port: str, baud: int,
                     identity_sha256: str | None = None) -> dict[str, Any]:
    if identity_sha256 is not None:
        validate_candidate_fingerprint(port, identity_sha256)
    else:
        validate_candidate(port)
    info = identify_rawburst_port(port, baud=baud)
    return {"result": "PASS", "device_alias": f"Board {alias}", "port": port,
            "host_baud": baud, "firmware": info,
            "usb_identity_sha256": identity_sha256,
            "radio_off_verified": info.get("radio") == "off" and
                                  info.get("rx_pll_offset_units") == 0}


def _source_status(port: str, action: str = "status",
                   identity_sha256: str | None = None) -> dict[str, Any]:
    if identity_sha256 is not None:
        validate_candidate_fingerprint(port, identity_sha256)
    else:
        validate_candidate(port)
    receipt = operate_tx_fixture(port, "Board B", action)
    firmware = receipt.get("firmware", {})
    capabilities = set(str(firmware.get("capabilities", "")).split(","))
    passed = (receipt.get("result") == "PASS" and
              firmware.get("firmware") == "sdr8266-tx-fixed-2412" and
              firmware.get("version") == "0.1.18" and
              firmware.get("chip") == "ESP8266EX" and
              firmware.get("flash_bytes") == 4_194_304 and
              firmware.get("channel") == 0 and
              firmware.get("center_mhz") == 0 and
              firmware.get("tx_pll_offset_units") == 0 and
              firmware.get("tone_gate_off_readback") is True and
              firmware.get("tx_clock_readback") is False and
              firmware.get("wifi_off_readback") is True and
              firmware.get("radio") == "off" and
              firmware.get("shutdown_checks_passed") is True and
              "rawburst-window" in capabilities)
    return {**receipt, "port": port, "result": "PASS" if passed else "FAIL",
            "usb_identity_sha256": identity_sha256,
            "radio_off_verified": passed and receipt.get("radio_off_verified") is True,
            "shutdown_checks_passed": passed and receipt.get("shutdown_checks_passed") is True}


def _assert_receiver(status: dict[str, Any], alias: str, version: str,
                     baud: int, raw32: bool = False) -> None:
    info = status.get("firmware", {})
    valid = (status.get("result") == "PASS" and
             status.get("device_alias") == f"Board {alias}" and
             status.get("radio_off_verified") is True and
             info.get("firmware") == "sdr8266-rawburst" and
             info.get("version") == version and
             info.get("chip") == "ESP8266EX" and
             info.get("flash_bytes") == 4_194_304 and
             info.get("channel") == 0 and
             info.get("rx_pll_offset_units") == 0 and
             info.get("radio") == "off" and info.get("map_safe") is True)
    if raw32:
        valid = (valid and status.get("host_baud") == 115200 and
                 info.get("cpu_mhz") == 80 and
                 info.get("raw32_capable") is True and
                 info.get("raw32_encoding") == "raw32-le-u32")
    elif alias == "A":
        valid = valid and status.get("host_baud") == 115200 and info.get("cpu_mhz") == 80
    elif alias == "C":
        valid = valid and status.get("host_baud") == 460800 and info.get("cpu_mhz") == 160
    if not valid:
        raise RuntimeError(f"Board {alias} failed profile {version}/radio-off/center/map gate")


def _esptool(port: str, *arguments: str, identity_sha256: str | None = None) -> None:
    if identity_sha256 is not None:
        validate_candidate_fingerprint(port, identity_sha256)
    else:
        validate_candidate(port)
    result = subprocess.run(
        [sys.executable, "-m", "esptool", "--chip", "esp8266", "--port", port,
         "--baud", "115200", *arguments], cwd=ROOT, capture_output=True,
        text=True, timeout=120,
    )
    if result.returncode != 0:
        operation = arguments[0] if arguments else "command"
        raise RuntimeError(f"esptool {operation} failed with exit code {result.returncode}")


def _install_image(port: str, artifact: dict[str, Any],
                   identity_sha256: str | None = None) -> dict[str, Any]:
    image = _repo_file(artifact["image_file"])
    if _hash(image) != artifact["image_sha256"]:
        raise RuntimeError("RAW32 install image hash changed after preregistration")
    image_receipt = _repo_file(artifact["receipt_file"])
    receipt = _read_json(image_receipt)
    if (receipt.get("result") != "PASS" or receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("sha256") != artifact["image_sha256"] or
            receipt.get("bytes") != image.stat().st_size):
        raise RuntimeError("RAW32 firmware build receipt does not match the install image")
    _esptool(port, "write_flash", "--verify", "--flash_size", "keep", "0x0", str(image),
             identity_sha256=identity_sha256)
    with tempfile.TemporaryDirectory(prefix="sdr8266-raw32-install-readback-") as directory:
        readback = Path(directory) / "image-readback.bin"
        _esptool(port, "read_flash", "0x0", f"0x{image.stat().st_size:X}", str(readback),
                 identity_sha256=identity_sha256)
        readback_hash = _hash(readback)
        readback_bytes = readback.stat().st_size
    if readback_bytes != image.stat().st_size or readback_hash != artifact["image_sha256"]:
        raise RuntimeError("RAW32 flash readback length or SHA-256 mismatch")
    return {"image_file": artifact["image_file"],
            "image_sha256": artifact["image_sha256"],
            "readback_bytes": readback_bytes,
            "readback_sha256": readback_hash,
            "write_verify": "PASS", "readback_sha256_check": "PASS"}


def _safe_final(ports: dict[str, str], baud_by_alias: dict[str, list[int]],
                identities: dict[str, str] | None = None) -> dict[str, Any]:
    states: dict[str, Any] = {}
    for alias in ("A", "C"):
        failures = []
        for baud in baud_by_alias[alias]:
            try:
                if identities is not None:
                    validate_candidate_fingerprint(ports[alias], identities[alias])
                off = emergency_rawburst_off(ports[alias], baud)
                info = off["firmware"]
                states[alias] = {
                    "result": "PASS" if off.get("radio_off_verified") is True else "FAIL",
                    "device_alias": f"Board {alias}", "port": ports[alias],
                    "usb_identity_sha256": identities[alias] if identities is not None else None,
                    "host_baud": baud,
                    "radio_off_verified": off.get("radio_off_verified") is True,
                    "centered": off.get("centered") is True, "firmware": info,
                }
                break
            except (Exception, KeyboardInterrupt) as exc:
                failures.append({"baud": baud, "type": type(exc).__name__,
                                 "message": str(exc)})
        else:
            states[alias] = {"result": "FAIL", "port": ports[alias],
                             "usb_identity_sha256": identities[alias] if identities is not None else None,
                             "radio_off_verified": False, "attempts": failures}
    try:
        states["B"] = _source_status(
            ports["B"], action="estop",
            identity_sha256=identities["B"] if identities is not None else None)
    except (Exception, KeyboardInterrupt) as exc:
        states["B"] = {"result": "FAIL", "port": ports["B"],
                        "usb_identity_sha256": identities["B"] if identities is not None else None,
                        "radio_off_verified": False,
                        "failure": {"type": type(exc).__name__, "message": str(exc)}}
    return states


def install(preregistration: Path, output: Path) -> dict[str, Any]:
    plan = _read_json(preregistration)
    _validate_plan(preregistration, plan)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite installation receipt: {output}")
    _repo_relative(preregistration, "preregistration")
    _repo_relative(output, "installation receipt")
    ports = {
        "A": plan["receivers"]["A"]["port_at_preflight"],
        "B": plan["source_profile"]["port_at_preflight"],
        "C": plan["receivers"]["C"]["port_at_preflight"],
    }
    identities = _identities(plan)
    _validate_hardware_map(plan)
    original_bauds = {
        "A": int(plan["receivers"]["A"]["serial_baud_at_preflight"]),
        "C": int(plan["receivers"]["C"]["serial_baud_at_preflight"]),
    }
    expected_original = {"A": "0.1.3", "C": "0.1.5"}
    statuses: dict[str, Any] = {}
    steps: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    complete = False
    install_artifact = plan["artifacts"]["raw32_target"]
    try:
        for alias in ("A", "C"):
            statuses[alias] = _receiver_status(
                alias, ports[alias], original_bauds[alias], identities[alias])
            _assert_receiver(statuses[alias], alias, expected_original[alias],
                             original_bauds[alias])
        statuses["B"] = _source_status(ports["B"], identity_sha256=identities["B"])
        if statuses["B"].get("result") != "PASS" or statuses["B"].get("radio_off_verified") is not True:
            raise RuntimeError("Board B source preflight did not pass safe-off checks")

        for alias in ("A", "C"):
            other = "C" if alias == "A" else "A"
            before_other_version = expected_original[other] if alias == "A" else "0.1.7"
            before_other_baud = original_bauds[other] if alias == "A" else 115200
            before = _receiver_status(
                alias, ports[alias], original_bauds[alias], identities[alias])
            _assert_receiver(before, alias, expected_original[alias], original_bauds[alias])
            flash = _install_image(ports[alias], install_artifact, identities[alias])
            installed = _receiver_status(alias, ports[alias], 115200, identities[alias])
            _assert_receiver(installed, alias, "0.1.7", 115200, raw32=True)
            other_status = _receiver_status(
                other, ports[other], before_other_baud, identities[other])
            _assert_receiver(other_status, other, before_other_version,
                             before_other_baud, raw32=(other == "A" and alias == "C"))
            source = _source_status(ports["B"], identity_sha256=identities["B"])
            if source.get("result") != "PASS" or source.get("radio_off_verified") is not True:
                raise RuntimeError("Board B was not verified stopped/off after image installation")
            steps.append({
                "sequence": len(steps) + 1,
                "board_alias": alias,
                "port": ports[alias],
                "usb_identity_sha256": identities[alias],
                "pre_install_status": before,
                "flash": flash,
                "post_install_status": installed,
                "other_receiver_status": other_status,
                "source_status": source,
                "order_identity_gate": "PASS",
            })

        final = {
            "A": _receiver_status("A", ports["A"], 115200, identities["A"]),
            "C": _receiver_status("C", ports["C"], 115200, identities["C"]),
            "B": _source_status(ports["B"], identity_sha256=identities["B"]),
        }
        _assert_receiver(final["A"], "A", "0.1.7", 115200, raw32=True)
        _assert_receiver(final["C"], "C", "0.1.7", 115200, raw32=True)
        if (final["B"].get("result") != "PASS" or
                final["B"].get("radio_off_verified") is not True):
            raise RuntimeError("Board B final source status did not pass")
        statuses["final"] = final
        complete = True
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}

    safe_final = _safe_final(ports, {
        "A": [115200],
        "C": [115200, original_bauds["C"]],
    }, identities)
    all_off = all(safe_final.get(alias, {}).get("radio_off_verified") is True
                  for alias in "ABC")
    result = "PASS" if complete and failure is None and all_off else "FAIL"
    receipt = {
        "schema": "sdr8266-raw32-matched-receiver-installation/1",
        "mission": "SDR8266-RX-001",
        "result": result,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": _repo_relative(preregistration, "preregistration"),
        "preregistration_sha256": _hash(preregistration),
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "installation_order": ["A", "C"],
        "steps": steps,
        "identity_chain_passed": complete and failure is None,
        "status_snapshots": statuses,
        "final_safe_off_status": safe_final,
        "all_devices_radio_off_verified": all_off,
        "failure": failure,
        "scope": (
            "A is flashed first while C still has its distinct preregistered profile; then C is flashed. "
            "Each image uses esptool write verification and exact-length flash readback SHA-256. "
            "This ordered chain binds the otherwise identical post-install receiver images to their aliases."
        ),
    }
    _write_json(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = install(args.preregistration, args.output)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
