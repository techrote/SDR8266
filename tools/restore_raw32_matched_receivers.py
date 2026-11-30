#!/usr/bin/env python3
"""Restore Boards A/C and verify exact flash readback plus all-board safe-off."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from install_raw32_matched_receivers import (  # noqa: E402
    _assert_receiver,
    _esptool,
    _hash,
    _read_json,
    _repo_file,
    _safe_final,
    _source_status,
    _validate_plan,
    _identities,
    _validate_hardware_map,
    _write_json,
)
from sdr8266.rawburst_capture import emergency_rawburst_off, identify_rawburst_port  # noqa: E402
from sdr8266.serialbench import validate_candidate, validate_candidate_fingerprint  # noqa: E402


def _ports_from_plan(plan: dict[str, Any]) -> dict[str, str]:
    return {
        "A": plan["receivers"]["A"]["port_at_preflight"],
        "B": plan["source_profile"]["port_at_preflight"],
        "C": plan["receivers"]["C"]["port_at_preflight"],
    }


def _repo_relative(path: Path, label: str) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc


def _validate_installation_receipt(path: Path, plan_path: Path,
                                   plan: dict[str, Any],
                                   receipt: dict[str, Any]) -> dict[str, str]:
    if (receipt.get("schema") != "sdr8266-raw32-matched-receiver-installation/1" or
            receipt.get("preregistration_sha256") != _hash(plan_path)):
        raise ValueError("installation receipt schema/preregistration does not match")
    ports = _ports_from_plan(plan)
    identities = _identities(plan)
    if receipt.get("ports") != ports or receipt.get("installation_order") != ["A", "C"]:
        raise ValueError("installation receipt port map/order differs from preregistration")
    if receipt.get("usb_identity_sha256_by_alias") != identities:
        raise ValueError("installation receipt USB identities differ from preregistration")
    initial = receipt.get("status_snapshots", {})
    expected = {"A": ("0.1.3", 115200), "C": ("0.1.5", 460800)}
    for alias, (version, baud) in expected.items():
        status = initial.get(alias)
        if not isinstance(status, dict):
            raise ValueError(f"installation receipt has no Board {alias} baseline identity")
        _assert_receiver(status, alias, version, baud)
        if status.get("usb_identity_sha256") != identities[alias]:
            raise ValueError(f"Board {alias} initial USB identity differs from preregistration")
    steps = receipt.get("steps", [])
    seen: list[str] = []
    for step in steps:
        alias = step.get("board_alias")
        if alias not in {"A", "C"} or step.get("port") != ports[alias]:
            raise ValueError("installation step is not bound to its frozen board port")
        if step.get("usb_identity_sha256") != identities[alias]:
            raise ValueError("installation step USB identity differs from preregistration")
        if step.get("flash", {}).get("image_sha256") != plan["artifacts"]["raw32_target"]["image_sha256"]:
            raise ValueError("installation step used an image outside the preregistered RAW32 artifact")
        seen.append(alias)
    if seen not in ([], ["A"], ["A", "C"]):
        raise ValueError("installation step order is not A then C")
    for step in steps:
        alias = step["board_alias"]
        other = "C" if alias == "A" else "A"
        expected_other_version = "0.1.5" if alias == "A" else "0.1.7"
        other_status = step.get("other_receiver_status", {})
        other_info = other_status.get("firmware", {})
        if (other_status.get("port") != ports[other] or
                other_status.get("usb_identity_sha256") != identities[other] or
                other_status.get("radio_off_verified") is not True or
                other_info.get("version") != expected_other_version):
            raise ValueError(f"Board {other} did not provide the expected identity checkpoint")
    if receipt.get("result") == "PASS" and (
            seen != ["A", "C"] or receipt.get("identity_chain_passed") is not True or
            receipt.get("all_devices_radio_off_verified") is not True):
        raise ValueError("passing installation receipt is incomplete")
    if receipt.get("result") not in {"PASS", "FAIL"}:
        raise ValueError("installation receipt has an unknown result")
    return ports


def _flash_id_4m(port: str, identity_sha256: str | None = None) -> dict[str, Any]:
    if identity_sha256 is not None:
        validate_candidate_fingerprint(port, identity_sha256)
    else:
        validate_candidate(port)
    result = subprocess.run(
        [sys.executable, "-m", "esptool", "--chip", "esp8266", "--port", port,
         "--baud", "115200", "flash_id"], cwd=ROOT, capture_output=True,
        text=True, timeout=120,
    )
    text = result.stdout + "\n" + result.stderr
    lowered = text.lower()
    if result.returncode != 0 or "detected flash size: 4mb" not in lowered:
        raise RuntimeError("esptool flash_id did not positively confirm ESP8266 4 MiB flash")
    return {"result": "PASS", "chip_argument": "esp8266",
            "detected_flash_bytes": 4_194_304,
            "method": "esptool flash_id; transient output omitted"}


def _restore_image(alias: str, port: str, artifact: dict[str, Any],
                   baud: int, identity_sha256: str | None = None) -> dict[str, Any]:
    image = _repo_file(artifact["image_file"])
    receipt_path = _repo_file(artifact["receipt_file"])
    build_receipt = _read_json(receipt_path)
    if (_hash(image) != artifact["image_sha256"] or
            _hash(receipt_path) != artifact["receipt_sha256"] or
            build_receipt.get("result") != "PASS" or
            build_receipt.get("image_header_and_checksum") != "PASS" or
            build_receipt.get("sha256") != artifact["image_sha256"] or
            image.stat().st_size != artifact["image_bytes"] or
            build_receipt.get("bytes") != image.stat().st_size):
        raise RuntimeError(f"Board {alias} restore image/build receipt changed")
    flash_id = _flash_id_4m(port, identity_sha256)
    _esptool(port, "write_flash", "--verify", "--flash_size", "keep", "0x0", str(image),
             identity_sha256=identity_sha256)
    with tempfile.TemporaryDirectory(prefix="sdr8266-raw32-restore-readback-") as directory:
        readback = Path(directory) / "image-readback.bin"
        _esptool(port, "read_flash", "0x0", f"0x{image.stat().st_size:X}", str(readback),
                 identity_sha256=identity_sha256)
        readback_bytes = readback.stat().st_size
        readback_sha = _hash(readback)
    if readback_bytes != image.stat().st_size or readback_sha != artifact["image_sha256"]:
        raise RuntimeError(f"Board {alias} restore readback length/SHA-256 mismatch")
    if identity_sha256 is not None:
        validate_candidate_fingerprint(port, identity_sha256)
    restored = identify_rawburst_port(port, baud=baud)
    expected_version = {"A": "0.1.3", "C": "0.1.5"}[alias]
    valid = (restored.get("firmware") == "sdr8266-rawburst" and
             restored.get("version") == expected_version and
             restored.get("chip") == "ESP8266EX" and
             restored.get("flash_bytes") == 4_194_304 and
             restored.get("radio") == "off" and
             restored.get("channel") == 0 and
             restored.get("rx_pll_offset_units") == 0 and
             restored.get("map_safe") is True and
             restored.get("cpu_mhz") == (80 if alias == "A" else 160) and
             restored.get("serial_baud") == baud)
    if not valid:
        raise RuntimeError(f"Board {alias} restored firmware/status profile did not pass")
    return {
        "result": "PASS", "board_alias": alias, "port": port,
        "usb_identity_sha256": identity_sha256,
        "image_file": artifact["image_file"], "image_sha256": artifact["image_sha256"],
        "image_bytes": image.stat().st_size,
        "readback_bytes": readback_bytes, "readback_sha256": readback_sha,
        "write_verify": "PASS", "flash_id": flash_id,
        "post_restore_status": restored, "radio_off_verified": True,
        "centered": True, "created_utc": datetime.now(timezone.utc).isoformat(),
    }


def restore(preregistration: Path, installation_receipt_path: Path,
            output: Path, run_order_path: Path | None = None) -> dict[str, Any]:
    plan = _read_json(preregistration)
    _validate_plan(preregistration, plan)
    _validate_hardware_map(plan)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite restoration receipt: {output}")
    _repo_relative(preregistration, "preregistration")
    _repo_relative(installation_receipt_path, "installation receipt")
    _repo_relative(output, "restoration receipt")
    if run_order_path is not None:
        _repo_relative(run_order_path, "run-order receipt")
    installation = _read_json(installation_receipt_path)
    ports = _validate_installation_receipt(
        installation_receipt_path, preregistration, plan, installation)
    identities = _identities(plan)
    initial_bauds = {
        "A": int(plan["receivers"]["A"]["serial_baud_at_preflight"]),
        "C": int(plan["receivers"]["C"]["serial_baud_at_preflight"]),
    }
    steps: dict[str, Any] = {}
    errors: dict[str, Any] = {}
    current_run_order: dict[str, Any] | None = None
    run_order_hash: str | None = None
    if run_order_path is not None:
        current_run_order = _read_json(run_order_path)
        if current_run_order.get("preregistration_sha256") != _hash(preregistration):
            raise ValueError("run-order receipt references another preregistration")
        run_order_hash = _hash(run_order_path)

    for alias in ("A", "C"):
        try:
            artifact = plan["artifacts"][f"restore_{alias}"]
            steps[alias] = _restore_image(
                alias, ports[alias], artifact, initial_bauds[alias], identities[alias])
        except (Exception, KeyboardInterrupt) as exc:
            errors[alias] = {"type": type(exc).__name__, "message": str(exc)}
            if isinstance(exc, KeyboardInterrupt):
                break

    final_bauds = {"A": [initial_bauds["A"]], "C": [initial_bauds["C"], 115200]}
    safe_final = _safe_final(ports, final_bauds, identities)
    all_off = all(safe_final.get(alias, {}).get("radio_off_verified") is True
                  for alias in "ABC")
    receivers_restored = all(
        steps.get(alias, {}).get("result") == "PASS" and
        safe_final.get(alias, {}).get("firmware", {}).get("version") ==
        {"A": "0.1.3", "C": "0.1.5"}[alias]
        for alias in ("A", "C"))
    result = "PASS" if receivers_restored and all_off and not errors else "FAIL"
    receipt = {
        "schema": "sdr8266-raw32-matched-receiver-restoration/1",
        "mission": "SDR8266-RX-001",
        "result": result,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": preregistration.resolve().relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "usb_identity_sha256_by_alias": identities,
        "installation_receipt_file": _repo_relative(installation_receipt_path,
                                                       "installation receipt"),
        "installation_receipt_sha256": _hash(installation_receipt_path),
        "run_order_file": (
            _repo_relative(run_order_path, "run-order receipt")
            if run_order_path is not None else None),
        "run_order_sha256": run_order_hash,
        "restorations": steps,
        "restoration_errors": errors,
        "final_status": safe_final,
        "receivers_restored_to_preregistered_profiles": receivers_restored,
        "all_devices_radio_off_verified": all_off,
        "flash_method": (
            "esptool ESP8266 flash_id 4 MiB gate; write_flash --verify; exact-length read_flash; "
            "SHA-256 equality; read-only INFO status profile, center and radio-off checks"
        ),
        "scope": "Restoration/session safety only; capture result and scientific disposition remain separate.",
    }
    _write_json(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--run-order", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = restore(args.preregistration, args.installation_receipt,
                         args.output, args.run_order)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
