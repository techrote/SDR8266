#!/usr/bin/env python3
"""Identity-gated installation of the same RAW32 0.1.8 image on Boards A/C."""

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
sys.path.insert(0, str(ROOT / "tools"))

from install_raw32_matched_receivers import (  # noqa: E402
    _hash, _install_image, _read_json, _repo_file, _source_status, _write_json,
)
from sdr8266.rawburst_capture import (  # noqa: E402
    emergency_rawburst_off, identify_rawburst_port,
)
from sdr8266.rawburst018 import (  # noqa: E402
    emergency_rawburst018_off, identify_rawburst018_port,
)
from sdr8266.rawburst018_analysis import (  # noqa: E402
    REQUIRED_BUILD_FLAGS, REQUIRED_IMPLEMENTATION_FILES,
    _validate_target_build_source,
)
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402


def _identities(plan: dict[str, Any]) -> dict[str, str]:
    values = {"A": plan["receivers"]["A"]["usb_identity_sha256"],
              "B": plan["source_profile"]["usb_identity_sha256"],
              "C": plan["receivers"]["C"]["usb_identity_sha256"]}
    if any(not isinstance(value, str) or len(value) != 64 for value in values.values()):
        raise ValueError("preregistration is missing a frozen A/B/C identity fingerprint")
    if len(set(values.values())) != 3:
        raise ValueError("preregistered A/B/C hardware identities are not distinct")
    return values


def _source_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")).hexdigest().upper()


def _ports(plan: dict[str, Any]) -> dict[str, str]:
    values = {"A": plan["receivers"]["A"]["port_at_preflight"],
              "B": plan["source_profile"]["port_at_preflight"],
              "C": plan["receivers"]["C"]["port_at_preflight"]}
    if len({str(value).casefold() for value in values.values()}) != 3:
        raise ValueError("preregistered A/B/C ports are not distinct")
    return values


def _repository_path(path: Path, label: str) -> Path:
    """Resolve one evidence path and reject anything outside the checkout."""
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc
    return resolved


def _validate_preregistration(path: Path, plan: dict[str, Any], *,
                              check_live_identities: bool = True) -> dict[str, str]:
    if (plan.get("schema") != "sdr8266-rawburst018-prefill-preregistration/1" or
            plan.get("result") != "NOT-RUN"):
        raise ValueError("installation requires the frozen NOT-RUN 0.1.8 preregistration")
    identities = _identities(plan)
    ports = _ports(plan)
    implementation = plan.get("implementation_file_sha256")
    if (not isinstance(implementation, dict) or
            set(implementation) != REQUIRED_IMPLEMENTATION_FILES):
        raise ValueError("preregistration does not bind the complete required implementation hash set")
    for relative, expected in implementation.items():
        source = _repo_file(relative)
        if not source.is_file() or _source_hash(source) != expected:
            raise ValueError(f"preregistered implementation file changed: {relative}")
    preflights = plan.get("preflight_receipts")
    if not isinstance(preflights, dict) or set(preflights) != set("ABC"):
        raise ValueError("preregistration must bind all three Board A/B/C preflight receipts")
    for alias, item in preflights.items():
        receipt = _repo_file(item["file"])
        if not receipt.is_file() or _hash(receipt) != item["sha256"]:
            raise ValueError(f"fresh preflight receipt changed: {item['file']}")
        preflight = _read_json(receipt)
        if (preflight.get("device_alias") != f"Board {alias}" or
                preflight.get("port") != ports[alias] or
                preflight.get("usb_identity_sha256") != identities[alias] or
                preflight.get("result") != "PASS" or
                preflight.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} frozen preflight receipt is not a matching safe-off record")
    collection_ref = plan.get("preflight_collection_receipt")
    if not isinstance(collection_ref, dict):
        raise ValueError("preregistration is missing the whole-enumeration preflight receipt")
    collection_path = _repo_file(collection_ref.get("file", ""))
    if not collection_path.is_file() or _hash(collection_path) != collection_ref.get("sha256"):
        raise ValueError("preflight collection enumeration receipt changed")
    collection = _read_json(collection_path)
    if (collection.get("result") != "PASS" or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("selected_ports") != ports or
            collection.get("usb_identity_sha256_by_alias") != identities):
        raise ValueError("whole-enumeration receipt does not bind all three safe-off board identities")
    artifacts = plan.get("artifacts")
    if (not isinstance(artifacts, dict) or
            not {"rawburst018_target", "restore_A", "restore_C"}.issubset(artifacts)):
        raise ValueError("preregistration must bind the target and both exact receiver restore artifacts")
    for name in ("rawburst018_target", "restore_A", "restore_C"):
        item = artifacts[name]
        image = _repo_file(item["image_file"])
        receipt = _repo_file(item["receipt_file"])
        if (not image.is_file() or not receipt.is_file() or
                _hash(image) != item["image_sha256"] or
                _hash(receipt) != item["receipt_sha256"]):
            raise ValueError("preregistered build or restoration image changed")
        build = _read_json(receipt)
        if (build.get("result") != "PASS" or
                build.get("sha256") != item["image_sha256"] or
                image.stat().st_size != item.get("image_bytes")):
            raise ValueError(f"preregistered artifact {name} does not match its passing build receipt")
        if name == "rawburst018_target":
            _validate_target_build_source(build, implementation, name)
            if not set(REQUIRED_BUILD_FLAGS).issubset(build.get("build_flags", [])):
                raise ValueError("rawburst 0.1.8 build receipt omits required RAW32 selector flags")
    map_ref = plan["raw32_map_receipt"]
    map_path = _repo_file(map_ref["file"])
    if not map_path.is_file() or _hash(map_path) != map_ref["sha256"]:
        raise ValueError("preregistered linked map receipt did not pass its hash/result gate")
    map_receipt = _read_json(map_path)
    target_receipt = _read_json(_repo_file(artifacts["rawburst018_target"]["receipt_file"]))
    settings = target_receipt.get("settings", {})
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("elf_sha256") != target_receipt.get("elf_sha256") or
            target_receipt.get("linked_map_receipt_sha256") != map_ref["sha256"] or
            target_receipt.get("specimen") != "rx-rawburst-raw32-prefill-0.1.8" or
            settings.get("cpu_hz") != "80000000L" or
            settings.get("runtime_serial_baud") != "115200" or
            settings.get("max_samples") != 2048 or
            settings.get("raw32_encoding") != "raw32-le-u32" or
            settings.get("prefill_readback_words") != 2048):
        raise ValueError("0.1.8 image, linked map, or target profile differs from the frozen profile")
    if check_live_identities:
        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], identities[alias])
    return identities


def _receiver_status(alias: str, port: str, identity: str, *,
                     version: str, baud: int) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    if version == "0.1.8":
        info = identify_rawburst018_port(
            port, baud=baud, expected_usb_identity_sha256=identity)
    else:
        info = identify_rawburst_port(port, baud=baud)
    expected_cpu = 160 if version == "0.1.5" else 80
    if (info.get("firmware") != "sdr8266-rawburst" or
            info.get("version") != version or info.get("chip") != "ESP8266EX" or
            info.get("flash_bytes") != 4_194_304 or info.get("cpu_mhz") != expected_cpu or
            info.get("radio") != "off" or info.get("channel") != 0 or
            info.get("rx_pll_offset_units") != 0 or info.get("map_safe") is not True):
        raise RuntimeError(f"Board {alias} failed the centered/off rawburst {version} status gate")
    return {"result": "PASS", "device_alias": f"Board {alias}", "port": port,
            "host_baud": baud, "usb_identity_sha256": identity,
            "firmware": info, "radio_off_verified": True}


def _safe_final(ports: dict[str, str], identities: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for alias in ("A", "C"):
        port, identity = ports[alias], identities[alias]
        attempts: list[dict[str, Any]] = []
        off_state: dict[str, Any] | None = None
        for baud in (115200, 460800):
            try:
                validate_candidate_fingerprint(port, identity)
                try:
                    off = emergency_rawburst018_off(
                        port, baud=baud, expected_usb_identity_sha256=identity)
                except Exception as version_018_error:
                    attempts.append({"baud": baud, "profile": "0.1.8",
                                     "result": "NOT-ADMITTED",
                                     "message": str(version_018_error)})
                    validate_candidate_fingerprint(port, identity)
                    off = emergency_rawburst_off(port, baud=baud)
                info = off["firmware"]
                if info.get("version") == "0.1.8":
                    checked = identify_rawburst018_port(
                        port, baud=baud, expected_usb_identity_sha256=identity)
                else:
                    validate_candidate_fingerprint(port, identity)
                    checked = identify_rawburst_port(port, baud=baud)
                off_state = {"result": "PASS", "device_alias": f"Board {alias}",
                             "port": port, "host_baud": baud,
                             "usb_identity_sha256": identity,
                             "off_command": off, "firmware": checked,
                             "radio_off_verified": checked.get("radio") == "off" and
                                                   checked.get("rx_pll_offset_units") == 0}
                attempts.append({"baud": baud, "profile": checked.get("version"),
                                 "result": off_state["result"]})
                break
            except (Exception, KeyboardInterrupt) as exc:
                attempts.append({"baud": baud, "result": "FAIL",
                                 "type": type(exc).__name__, "message": str(exc)})
        if off_state is None:
            off_state = {"result": "FAIL", "device_alias": f"Board {alias}",
                         "port": port, "usb_identity_sha256": identity,
                         "radio_off_verified": False}
        off_state["attempts"] = attempts
        result[alias] = off_state
    try:
        result["B"] = _source_status(
            ports["B"], action="estop", identity_sha256=identities["B"])
    except (Exception, KeyboardInterrupt) as exc:
        result["B"] = {"result": "FAIL", "port": ports["B"],
                       "usb_identity_sha256": identities["B"],
                       "radio_off_verified": False,
                       "failure": {"type": type(exc).__name__, "message": str(exc)}}
    return result


def install(preregistration: Path, output: Path) -> dict[str, Any]:
    # Validate every path before identity enumeration or any serial operation.
    preregistration = _repository_path(preregistration, "preregistration")
    output = _repository_path(output, "installation receipt")
    plan = _read_json(preregistration)
    identities = _validate_preregistration(preregistration, plan)
    ports = _ports(plan)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite installation receipt: {output}")
    receiver_profiles = plan["receiver_profiles_before_install"]
    target = plan["artifacts"]["rawburst018_target"]
    steps: list[dict[str, Any]] = []
    initial: dict[str, Any] = {}
    failure: dict[str, Any] | None = None
    complete = False
    try:
        initial["A"] = _receiver_status(
            "A", ports["A"], identities["A"], version="0.1.3", baud=115200)
        initial["C"] = _receiver_status(
            "C", ports["C"], identities["C"], version="0.1.5", baud=460800)
        initial["B"] = _source_status(
            ports["B"], action="status", identity_sha256=identities["B"])
        if initial["B"].get("radio_off_verified") is not True:
            raise RuntimeError("Board B was not positively identified and safely off at install preflight")

        for sequence, alias in enumerate(("A", "C"), start=1):
            before_profile = receiver_profiles[alias]
            before = _receiver_status(
                alias, ports[alias], identities[alias],
                version=before_profile["version"], baud=before_profile["baud"])
            flash = _install_image(ports[alias], target, identities[alias])
            installed = _receiver_status(
                alias, ports[alias], identities[alias], version="0.1.8", baud=115200)
            other = "C" if alias == "A" else "A"
            other_profile = ({"version": "0.1.5", "baud": 460800} if other == "C" else
                             {"version": "0.1.8", "baud": 115200})
            other_status = _receiver_status(
                other, ports[other], identities[other],
                version=other_profile["version"], baud=other_profile["baud"])
            source = _source_status(
                ports["B"], action="status", identity_sha256=identities["B"])
            if source.get("radio_off_verified") is not True:
                raise RuntimeError("Board B source was not verified off after receiver installation")
            steps.append({"sequence": sequence, "board_alias": alias,
                          "port": ports[alias], "usb_identity_sha256": identities[alias],
                          "pre_install_status": before, "flash": flash,
                          "post_install_status": installed,
                          "other_receiver_status": other_status,
                          "source_status": source, "order_identity_gate": "PASS"})

        final = {
            "A": _receiver_status("A", ports["A"], identities["A"], version="0.1.8", baud=115200),
            "C": _receiver_status("C", ports["C"], identities["C"], version="0.1.8", baud=115200),
            "B": _source_status(ports["B"], action="status", identity_sha256=identities["B"]),
        }
        if final["B"].get("radio_off_verified") is not True:
            raise RuntimeError("Board B source did not finish the install sequence radio-off")
        initial["final"] = final
        complete = True
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}

    safe_final = _safe_final(ports, identities)
    all_off = all(safe_final.get(alias, {}).get("radio_off_verified") is True
                  for alias in "ABC")
    result = "PASS" if complete and failure is None and all_off else "FAIL"
    receipt = {
        "schema": "sdr8266-rawburst018-prefill-installation/1",
        "mission": "SDR8266-RX-001", "result": result,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": preregistration.resolve().relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "ports": ports, "usb_identity_sha256_by_alias": identities,
        "installation_order": ["A", "C"], "steps": steps,
        "identity_chain_passed": complete and failure is None,
        "status_snapshots": initial, "final_safe_off_status": safe_final,
        "all_devices_radio_off_verified": all_off,
        "target_image_sha256": target["image_sha256"],
        "target_receipt_sha256": target["receipt_sha256"],
        "failure": failure,
        "scope": "Same pinned 0.1.8 image installed on A/C after identity and profile checks; B remained the identified off source. No capture or RF stimulus in this phase.",
    }
    _write_json(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = install(args.preregistration, args.output)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
