#!/usr/bin/env python3
"""Run the frozen, balanced Board A/C RAW32 sentinel screen with Board B as source."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import (  # noqa: E402
    capture_port,
    emergency_rawburst_off,
    identify_rawburst_port,
)
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402


SCHEDULE = ["A", "C", "C", "A", "A", "C"]


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def _identities(plan: dict[str, Any]) -> dict[str, str]:
    identities = {
        "A": plan.get("receivers", {}).get("A", {}).get("usb_identity_sha256"),
        "B": plan.get("source_profile", {}).get("usb_identity_sha256"),
        "C": plan.get("receivers", {}).get("C", {}).get("usb_identity_sha256"),
    }
    if any(not isinstance(value, str) or len(value) != 64 for value in identities.values()):
        raise ValueError("preregistration has no frozen CH340 hardware identity fingerprints")
    if len(set(identities.values())) != 3:
        raise ValueError("preregistered Board A/B/C hardware identities are not distinct")
    return identities


def _ports(plan: dict[str, Any]) -> dict[str, str]:
    return {
        "A": plan["receivers"]["A"]["port_at_preflight"],
        "B": plan["source_profile"]["port_at_preflight"],
        "C": plan["receivers"]["C"]["port_at_preflight"],
    }


def _validate_hardware_map(plan: dict[str, Any]) -> None:
    ports, identities = _ports(plan), _identities(plan)
    if len({port.casefold() for port in ports.values()}) != 3:
        raise ValueError("preflight must bind three distinct serial ports to A/B/C")
    for alias in "ABC":
        validate_candidate_fingerprint(ports[alias], identities[alias])


def _verify_plan(path: Path, plan: dict[str, Any]) -> None:
    if plan.get("schema") != "sdr8266-raw32-matched-receiver-preregistration/1":
        raise ValueError("unsupported RAW32 preregistration schema")
    if plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires a frozen preregistration whose result remains NOT-RUN")
    _identities(plan)
    schedule = [item.get("receiver") for item in plan.get("balanced_schedule", [])]
    if schedule != SCHEDULE:
        raise ValueError("preregistered receiver schedule differs from the fixed A/C order")
    files = plan.get("implementation_file_sha256")
    if not isinstance(files, dict) or not files:
        raise ValueError("preregistration has no implementation-file hash set")
    for relative, expected in files.items():
        source = ROOT / relative
        if not source.is_file() or _hash(source) != expected:
            raise ValueError(f"preregistered implementation hash changed: {relative}")
    artifacts = plan.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("preregistration has no firmware artifacts")
    for key, item in artifacts.items():
        image = ROOT / item["image_file"]
        receipt = ROOT / item["receipt_file"]
        if (not image.is_file() or not receipt.is_file() or
                _hash(image) != item["image_sha256"] or
                _hash(receipt) != item["receipt_sha256"]):
            raise ValueError(f"preregistered {key} firmware artifact changed")
    for item in plan.get("preflight_receipts", {}).values():
        receipt = ROOT / item["file"]
        if not receipt.is_file() or _hash(receipt) != item["sha256"]:
            raise ValueError(f"preflight receipt changed: {item['file']}")
    map_ref = plan.get("raw32_map_receipt", {})
    map_receipt = ROOT / map_ref.get("file", "")
    if (not map_receipt.is_file() or _hash(map_receipt) != map_ref.get("sha256") or
            _json(map_receipt).get("result") != "PASS"):
        raise ValueError("preregistered RAW32 map receipt hash/result check failed")
    profile = plan.get("receiver_profile_during_run", {})
    if (profile.get("version") != "0.1.7" or profile.get("cpu_mhz") != 80 or
            profile.get("serial_baud") != 115200 or profile.get("channel") != 1 or
            profile.get("sample_count") != 2048 or
            profile.get("receiver_pll_offset_units") != 0):
        raise ValueError("preregistered receiver profile differs from the fixed RAW32 screen")
    ports = [plan.get("receivers", {}).get(alias, {}).get("port_at_preflight")
             for alias in ("A", "C")]
    ports.append(plan.get("source_profile", {}).get("port_at_preflight"))
    if any(not isinstance(port, str) or not port for port in ports) or len(
            {port.casefold() for port in ports}) != 3:
        raise ValueError("preflight must bind three distinct serial ports to A/B/C")


def _receiver_status(alias: str, port: str, identity_sha256: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity_sha256)
    info = identify_rawburst_port(port, baud=115200)
    if (info.get("firmware") != "sdr8266-rawburst" or
            info.get("version") != "0.1.7" or info.get("raw32_capable") is not True or
            info.get("raw32_encoding") != "raw32-le-u32" or
            info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
            info.get("cpu_mhz") != 80 or info.get("radio") != "off" or
            info.get("channel") != 0 or info.get("rx_pll_offset_units") != 0 or
            info.get("map_safe") is not True):
        raise RuntimeError(f"Board {alias} is not the centered/off RAW32 0.1.7 profile")
    return {"result": "PASS", "device_alias": f"Board {alias}", "port": port,
            "usb_identity_sha256": identity_sha256,
            "firmware": info, "radio_off_verified": True}


def _source_status(port: str, identity_sha256: str, action: str = "status") -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity_sha256)
    receipt = operate_tx_fixture(port, "Board B", action)
    firmware = receipt.get("firmware", {})
    capabilities = set(str(firmware.get("capabilities", "")).split(","))
    if (firmware.get("firmware") != "sdr8266-tx-fixed-2412" or
            firmware.get("version") != "0.1.18" or
            firmware.get("chip") != "ESP8266EX" or
            firmware.get("flash_bytes") != 4_194_304 or
            firmware.get("channel") != 0 or firmware.get("center_mhz") != 0 or
            firmware.get("tx_pll_offset_units") != 0 or
            "rawburst-window" not in capabilities or
            firmware.get("radio") != "off" or
            firmware.get("tone_gate_off_readback") is not True or
            firmware.get("tx_clock_readback") is not False or
            firmware.get("wifi_off_readback") is not True or
            receipt.get("shutdown_checks_passed") is not True):
        raise RuntimeError("Board B is not the centered/off TX 0.1.18 rawburst-window profile")
    return {**receipt, "port": port, "usb_identity_sha256": identity_sha256}


def _verify_installation(path: Path, preregistration: Path,
                         plan: dict[str, Any]) -> dict[str, Any]:
    install = _json(path)
    ports = {
        "A": plan["receivers"]["A"]["port_at_preflight"],
        "B": plan["source_profile"]["port_at_preflight"],
        "C": plan["receivers"]["C"]["port_at_preflight"],
    }
    identities = _identities(plan)
    if (install.get("schema") != "sdr8266-raw32-matched-receiver-installation/1" or
            install.get("result") != "PASS" or
            install.get("preregistration_sha256") != _hash(preregistration) or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("installation_order") != ["A", "C"] or
            install.get("identity_chain_passed") is not True or
            install.get("all_devices_radio_off_verified") is not True):
        raise ValueError("ordered A-then-C installation receipt did not pass its identity/off gates")
    steps = install.get("steps", [])
    if [step.get("board_alias") for step in steps] != ["A", "C"]:
        raise ValueError("installation receipt does not prove the A-then-C flash sequence")
    initial_status = install.get("status_snapshots", {})
    for alias, version, baud in (("A", "0.1.3", 115200), ("C", "0.1.5", 460800)):
        state = initial_status.get(alias, {})
        if (state.get("port") != ports[alias] or
                state.get("usb_identity_sha256") != identities[alias] or
                state.get("host_baud") != baud or
                state.get("radio_off_verified") is not True or
                state.get("firmware", {}).get("version") != version):
            raise ValueError(f"installation baseline does not bind Board {alias} USB identity/profile")
    initial_b = initial_status.get("B", {})
    if (initial_b.get("port") != ports["B"] or
            initial_b.get("usb_identity_sha256") != identities["B"] or
            initial_b.get("radio_off_verified") is not True or
            initial_b.get("firmware", {}).get("version") != "0.1.18"):
        raise ValueError("installation baseline does not bind Board B USB identity/profile")
    expected = (("A", "C", "0.1.5"), ("C", "A", "0.1.7"))
    target_hash = plan["artifacts"]["raw32_target"]["image_sha256"]
    for step, (alias, other, other_version) in zip(steps, expected):
        other_status = step.get("other_receiver_status", {})
        other_info = other_status.get("firmware", {})
        before = step.get("pre_install_status", {})
        installed = step.get("post_install_status", {})
        source = step.get("source_status", {})
        if (step.get("port") != ports[alias] or
                step.get("usb_identity_sha256") != identities[alias] or
                before.get("usb_identity_sha256") != identities[alias] or
                installed.get("usb_identity_sha256") != identities[alias] or
                source.get("usb_identity_sha256") != identities["B"] or
                step.get("flash", {}).get("image_sha256") != target_hash or
                step.get("flash", {}).get("readback_sha256") != target_hash or
                other_status.get("port") != ports[other] or
                other_status.get("usb_identity_sha256") != identities[other] or
                other_info.get("version") != other_version or
                other_status.get("radio_off_verified") is not True):
            raise ValueError(f"Board {alias} install step does not preserve the alias identity chain")
    final_status = install.get("status_snapshots", {}).get("final", {})
    for alias in ("A", "C"):
        state = final_status.get(alias, {})
        info = state.get("firmware", {})
        if (state.get("port") != ports[alias] or
                state.get("usb_identity_sha256") != identities[alias] or
                state.get("radio_off_verified") is not True or
                info.get("version") != "0.1.7" or
                info.get("raw32_capable") is not True or info.get("radio") != "off"):
            raise ValueError(f"installation final status for Board {alias} did not pass")
    state_b = final_status.get("B", {})
    if (state_b.get("port") != ports["B"] or
            state_b.get("usb_identity_sha256") != identities["B"] or
            state_b.get("radio_off_verified") is not True or
            state_b.get("firmware", {}).get("version") != "0.1.18"):
        raise ValueError("installation final Board B source status did not pass")
    return install


def _final_safe_off(receiver_ports: dict[str, str], source_port: str,
                    identities: dict[str, str]) -> dict[str, Any]:
    final: dict[str, Any] = {}
    for alias in ("A", "C"):
        try:
            validate_candidate_fingerprint(receiver_ports[alias], identities[alias])
            off = emergency_rawburst_off(receiver_ports[alias], baud=115200)
            status = _receiver_status(alias, receiver_ports[alias], identities[alias])
            final[alias] = {**status, "off_command": off}
        except (Exception, KeyboardInterrupt) as exc:
            final[alias] = {"result": "FAIL", "port": receiver_ports[alias],
                            "radio_off_verified": False,
                            "failure": {"type": type(exc).__name__, "message": str(exc)}}
    try:
        final["B"] = _source_status(
            source_port, identities["B"], action="estop")
        final["B"]["radio_off_verified"] = (
            final["B"].get("radio_off_verified") is True and
            final["B"].get("shutdown_checks_passed") is True)
    except (Exception, KeyboardInterrupt) as exc:
        final["B"] = {"result": "FAIL", "port": source_port,
                       "radio_off_verified": False,
                       "failure": {"type": type(exc).__name__, "message": str(exc)}}
    return final


def run(preregistration: Path, installation_receipt_path: Path,
        output_dir: Path) -> dict[str, Any]:
    plan = _json(preregistration)
    _verify_plan(preregistration, plan)
    _validate_hardware_map(plan)
    _relative(preregistration)
    installation = _verify_installation(installation_receipt_path, preregistration, plan)
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite RAW32 run directory: {output_dir}")
    _relative(output_dir)
    _relative(installation_receipt_path)
    receiver_ports = {
        alias: plan["receivers"][alias]["port_at_preflight"] for alias in ("A", "C")
    }
    source_port = plan["source_profile"]["port_at_preflight"]
    identities = _identities(plan)
    output_dir.mkdir(parents=True)
    entries: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    initial: dict[str, Any] = {}
    profile = plan["receiver_profile_during_run"]

    try:
        for alias in ("A", "C"):
            initial[alias] = _receiver_status(alias, receiver_ports[alias], identities[alias])
        initial["B"] = _source_status(source_port, identities["B"])
        for index, alias in enumerate(SCHEDULE, start=1):
            output = output_dir / f"capture-{index:02d}-{alias}.raw32"
            try:
                validate_candidate_fingerprint(receiver_ports[alias], identities[alias])
                validate_candidate_fingerprint(source_port, identities["B"])
                receipt = capture_port(
                    receiver_ports[alias], output,
                    channel=profile["channel"],
                    sample_count=profile["sample_count"],
                    sample_rate_hz=profile["sample_rate_hz_user_supplied"],
                    source_label=(
                        "Board B TX 0.1.18 fixed 30 ms RAWBURST_WINDOW; "
                        "upper-word diagnostic only"
                    ),
                    baud=profile["serial_baud"],
                    timeout_s=10.0,
                    source_port=source_port,
                    capture_encoding="raw32",
                    capture_port_usb_identity_sha256=identities[alias],
                    source_port_usb_identity_sha256=identities["B"],
                )
                sidecar = Path(f"{output}.capture.json")
                if (receipt.get("capture_port") != receiver_ports[alias] or
                        receipt.get("channel") != profile["channel"] or
                        receipt.get("sample_count") != profile["sample_count"] or
                        receipt.get("serial_baud") != profile["serial_baud"] or
                        receipt.get("capture_port_usb_identity_sha256") != identities[alias] or
                        receipt.get("source_port_usb_identity_sha256") != identities["B"]):
                    raise RuntimeError("capture sidecar port/settings differ from the frozen receiver plan")
                entries.append({
                    "sequence": index,
                    "receiver_alias": alias,
                    "receiver_port_at_preflight": receiver_ports[alias],
                    "receiver_usb_identity_sha256": identities[alias],
                    "source_alias": "B",
                    "source_port_at_preflight": source_port,
                    "source_usb_identity_sha256": identities["B"],
                    "channel": profile["channel"],
                    "sample_count": profile["sample_count"],
                    "baud": profile["serial_baud"],
                    "capture_encoding": "raw32",
                    "result": "PASS",
                    "payload_file": output.name,
                    "payload_sha256": _hash(output),
                    "capture_receipt_file": sidecar.name,
                    "capture_receipt_sha256": _hash(sidecar),
                    "capture_sequence": receipt.get("capture_sequence"),
                    "source_stop_verified": receipt.get("source_control", {}).get(
                        "finish", {}).get("shutdown_checks_passed") is True,
                    "capture_end_checks": receipt.get("capture_end_checks"),
                })
            except (Exception, KeyboardInterrupt) as exc:
                failure = {
                    "sequence": index,
                    "receiver_alias": alias,
                    "type": type(exc).__name__,
                    "message": str(exc),
                    "capture_recovery": getattr(exc, "capture_recovery", None),
                }
                break
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"phase": "preflight", "type": type(exc).__name__, "message": str(exc)}

    try:
        final = _final_safe_off(receiver_ports, source_port, identities)
    except KeyboardInterrupt as exc:
        if failure is None:
            failure = {"phase": "final-safe-off", "type": type(exc).__name__,
                       "message": str(exc)}
        final = {alias: {"result": "FAIL", "radio_off_verified": False,
                         "failure": {"type": "KeyboardInterrupt",
                                     "message": "interrupted during final safe-off"}}
                 for alias in ("A", "B", "C")}
    all_off = all(item.get("result") == "PASS" and
                  item.get("radio_off_verified") is True for item in final.values())
    complete = len(entries) == len(SCHEDULE)
    result = "PASS" if complete and failure is None and all_off else "FAIL"
    try:
        installation_file = _relative(installation_receipt_path)
    except ValueError as exc:
        raise ValueError("installation receipt must be inside the repository") from exc
    run_order = {
        "schema": "sdr8266-raw32-matched-receiver-run-order/1",
        "mission": "SDR8266-RX-001",
        "result": result,
        "scientific_disposition": "DESCRIPTIVE_ONLY" if result == "PASS" else "NOT-QUALIFIED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": _relative(preregistration),
        "preregistration_sha256": _hash(preregistration),
        "installation_receipt_file": installation_file,
        "installation_receipt_sha256": _hash(installation_receipt_path),
        "raw32_map_receipt_sha256": plan["raw32_map_receipt"]["sha256"],
        "usb_identity_sha256_by_alias": identities,
        "implementation_file_sha256": plan["implementation_file_sha256"],
        "expected_schedule": SCHEDULE,
        "completed_schedule": [entry["receiver_alias"] for entry in entries],
        "captures": entries,
        "initial_status": initial,
        "final_status": final,
        "all_devices_radio_off_verified": all_off,
        "failure": failure,
        "scope": (
            "Integrity and firmware gates are separate from the descriptive high-bit sentinel summary. "
            "This run does not test source association, decode signals, or calibrate RF/sample timing."
        ),
    }
    _write_json(output_dir / "run-order.json", run_order)
    return run_order


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(args.preregistration, args.installation_receipt, args.output_dir)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
