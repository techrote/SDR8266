#!/usr/bin/env python3
"""Freeze one bounded Board B TX ARM byte-capture diagnostic."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.build_provenance import sha256_text_lf  # noqa: E402
from sdr8266 import raw32_tx_arm_probe as method  # noqa: E402


RESTORE_PROFILES = {
    "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
    "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
    "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
}


def _path(value: str | Path, label: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the SDR8266 repository")
    return candidate


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object in {path}")
    return value


def _validate_artifact(artifact: Any, *, specimen: str, label: str) -> dict[str, Any]:
    if not isinstance(artifact, dict) or artifact.get("specimen") != specimen:
        raise ValueError(f"reference plan {label} artifact has the wrong specimen")
    image = _path(artifact.get("image_file", ""), f"{label} image")
    receipt = _path(artifact.get("receipt_file", ""), f"{label} build receipt")
    if (not image.is_file() or image.stat().st_size != artifact.get("image_bytes") or
            _sha256(image) != artifact.get("image_sha256") or
            not receipt.is_file() or _sha256(receipt) != artifact.get("receipt_sha256")):
        raise ValueError(f"reference plan {label} image or build receipt is missing/changed")
    build = _read_json(receipt)
    build_sha = build.get("artifact_sha256") or build.get("sha256")
    build_bytes = build.get("artifact_bytes") or build.get("bytes")
    if (build.get("result") != "PASS" or build.get("claim_class") != "TARGET-BUILD" or
            build.get("image_header_and_checksum") != "PASS" or
            build.get("specimen") != specimen or
            str(build_sha).upper() != str(artifact.get("image_sha256", "")).upper() or
            build_bytes != artifact.get("image_bytes")):
        raise ValueError(f"reference plan {label} build receipt does not validate the image")
    return artifact


def validate_preflight(collection_path: Path, *, require_fresh: bool = True
                       ) -> tuple[dict[str, Any], dict[str, Any]]:
    collection_path = _path(collection_path, "preflight collection")
    collection = _read_json(collection_path)
    ports = collection.get("selected_ports", {})
    identities = collection.get("usb_identity_sha256_by_alias", {})
    safe_off = collection.get("preflight_safe_off", {})
    receipts = collection.get("receipts", {})
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            not isinstance(ports, dict) or set(ports) != set("ABC") or
            len({str(value).casefold() for value in ports.values()}) != 3 or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            not isinstance(safe_off, dict) or set(safe_off) != set("ABC") or
            not isinstance(receipts, dict) or set(receipts) != set("ABC")):
        raise ValueError("fresh A/B/C identity and radio-off preflight must pass")
    seen_identities: set[str] = set()
    board_receipts: dict[str, Any] = {}
    for alias in "ABC":
        port = ports[alias]
        identity = str(identities[alias]).upper()
        safe = safe_off[alias]
        if (len(identity) != 64 or any(ch not in "0123456789ABCDEF" for ch in identity) or
                identity in seen_identities):
            raise ValueError("preflight must bind three distinct saved USB identities")
        seen_identities.add(identity)
        if (not isinstance(safe, dict) or safe.get("result") != "PASS" or
                safe.get("device_alias") != f"Board {alias}" or
                safe.get("port") != port or
                str(safe.get("usb_identity_sha256", "")).upper() != identity or
                safe.get("radio_off_verified") is not True):
            raise ValueError(f"Board {alias} fresh safe-off receipt does not match identity")
        receipt_name = receipts[alias]
        if not isinstance(receipt_name, str) or Path(receipt_name).name != receipt_name:
            raise ValueError(f"Board {alias} preflight receipt filename is invalid")
        receipt_path = _path(collection_path.parent / receipt_name,
                             f"Board {alias} preflight receipt")
        receipt = _read_json(receipt_path)
        if receipt.get("preflight_safe_off") != safe:
            raise ValueError(f"Board {alias} receipt safe-off result differs from collection")
        profile = RESTORE_PROFILES[alias]
        info = receipt.get("firmware", {})
        passed = (
            receipt.get("result") == "PASS" and
            receipt.get("device_alias") == f"Board {alias}" and
            receipt.get("port") == port and
            str(receipt.get("usb_identity_sha256", "")).upper() == identity and
            receipt.get("capture_started") is False and
            receipt.get("rf_stimulus_used") is False and
            info.get("firmware") == profile[0] and info.get("version") == profile[1] and
            info.get("chip") == "ESP8266EX" and info.get("flash_bytes") == 4_194_304 and
            info.get("cpu_mhz") == profile[2] and info.get("radio") == "off" and
            receipt.get("host_serial", {}).get("baud") == profile[3]
        )
        if not passed:
            raise ValueError(f"Board {alias} preflight profile is not the restore profile")
        if alias in "AC":
            passed = (info.get("channel") == 0 and info.get("rx_pll_offset_units") == 0 and
                      info.get("map_safe") is True and
                      receipt.get("radio_off_verified_at_collection_end") is True)
        else:
            passed = (info.get("channel") == 0 and info.get("center_mhz") == 0 and
                      info.get("tx_pll_offset_units") == 0 and
                      info.get("tone_gate_off_readback") is True and
                      info.get("tx_clock_readback") is False and
                      info.get("wifi_off_readback") is True and
                      info.get("shutdown_checks_passed") is True and
                      receipt.get("radio_off_verified") is True and
                      receipt.get("radio_off_verified_at_collection_end") is True and
                      receipt.get("shutdown_checks_passed") is True)
        if not passed:
            raise ValueError(f"Board {alias} is not centered and firmware-radio-off")
        board_receipts[alias] = {
            "file": receipt_path.relative_to(ROOT).as_posix(),
            "sha256": _sha256(receipt_path),
        }

    created = datetime.fromisoformat(str(collection.get("created_utc", "")).replace("Z", "+00:00"))
    if created.tzinfo is None:
        raise ValueError("preflight timestamp must include a timezone")
    age_s = (datetime.now(timezone.utc) - created.astimezone(timezone.utc)).total_seconds()
    if age_s < -5:
        raise ValueError("preflight timestamp is in the future")
    if require_fresh and age_s > method.MAX_PREFLIGHT_AGE_S:
        raise ValueError("fresh status-only preflight is older than the 30-minute plan limit")
    return collection, {
        "collection": {
            "file": collection_path.relative_to(ROOT).as_posix(),
            "sha256": _sha256(collection_path),
        },
        "boards": board_receipts,
        "age_seconds_at_freeze": max(0.0, age_s),
    }


def create_plan(reference_plan_path: Path, preflight_dir: Path,
                output_dir: Path) -> dict[str, Any]:
    reference_plan_path = _path(reference_plan_path, "reference q-transfer plan")
    if _sha256(reference_plan_path) != method.REFERENCE_PLAN_SHA256:
        raise ValueError("reference q-transfer plan differs from the exact completed frozen plan")
    reference = _read_json(reference_plan_path)
    if reference.get("schema") != "sdr8266-raw32-q-transfer-plan/1":
        raise ValueError("reference file is not the expected frozen q-transfer plan")
    artifacts = reference.get("artifacts", {})
    source = _validate_artifact(
        artifacts.get("source_target"), specimen="tx-fixed-2412-timing-0.1.24",
        label="TX 0.1.24 source")
    restore_b = _validate_artifact(
        artifacts.get("restore_B"), specimen="tx-fixed-2412-0.1.18",
        label="Board B TX 0.1.18 restore")
    restore_a = _validate_artifact(
        artifacts.get("restore_A"), specimen="rx-rawburst-0.1.3",
        label="Board A restore")
    restore_c = _validate_artifact(
        artifacts.get("restore_C"), specimen="rx-rawburst-460800-0.1.5",
        label="Board C restore")
    preflight_dir = _path(preflight_dir, "preflight directory")
    collection, preflight = validate_preflight(preflight_dir / "collection.json")
    output_dir = _path(output_dir, "probe output directory")
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite diagnostic output directory: {output_dir}")
    plan_path = output_dir / "preregistration.json"
    implementation = {}
    for relative in method.IMPLEMENTATION_FILES:
        source_path = _path(relative, "probe implementation source")
        if not source_path.is_file():
            raise FileNotFoundError(f"probe implementation source is missing: {relative}")
        implementation[relative] = sha256_text_lf(source_path)
    boards = {}
    for alias in "ABC":
        boards[alias] = {
            "port_at_preflight": collection["selected_ports"][alias],
            "usb_identity_sha256": str(
                collection["usb_identity_sha256_by_alias"][alias]).upper(),
            "restore_profile": {
                "firmware": RESTORE_PROFILES[alias][0],
                "version": RESTORE_PROFILES[alias][1],
                "cpu_mhz": RESTORE_PROFILES[alias][2],
                "baud": RESTORE_PROFILES[alias][3],
            },
        }
    plan = {
        "schema": method.PLAN_SCHEMA,
        "result": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "claim_class": "PHYSICAL-ONE-EVENT-SERIAL-DIAGNOSTIC",
        "question": (
            "Does one TX 0.1.24 ARM response arrive as a complete expected line, "
            "a complete malformed line, or a partial/empty host timeout read?"),
        "reference_q_transfer_plan": {
            "file": reference_plan_path.relative_to(ROOT).as_posix(),
            "sha256": method.REFERENCE_PLAN_SHA256,
        },
        "preflight": preflight,
        "boards": boards,
        "artifacts": {
            "source_target": source,
            "restore_A": restore_a,
            "restore_B": restore_b,
            "restore_C": restore_c,
        },
        "procedure": method.procedure_manifest(),
        "restore_policy": {
            "Board_B": "Restore the exact TX 0.1.18 application image and verify full image-length readback SHA-256.",
            "Boards_A_C": "Do not flash; status-only verify original centered/off profiles after Board B restoration.",
            "all_board_postflight": "Fresh A/B/C identity, expected restore profile, and radio-off collection required.",
        },
        "interpretation": {
            "expected_complete_line": "COMPLETE_EXPECTED_ACK",
            "complete_profile_mismatch": "COMPLETE_PROFILE_MISMATCH",
            "timeout_without_terminator": "TRUNCATED or EMPTY_TIMEOUT; retain exact bytes and read timing",
            "no_rf_edge_or_output_measurement": True,
            "one_event_cannot_estimate_response_reliability": True,
        },
        "implementation_file_sha256_semantics": "normalized UTF-8 text with LF line endings",
        "implementation_file_sha256": implementation,
        "outputs": {
            "root": output_dir.relative_to(ROOT).as_posix(),
            "preregistration": plan_path.relative_to(ROOT).as_posix(),
            "installation": (output_dir / "installation.json").relative_to(ROOT).as_posix(),
            "run": (output_dir / "run.json").relative_to(ROOT).as_posix(),
            "restoration": (output_dir / "restoration.json").relative_to(ROOT).as_posix(),
            "postflight_dir": (output_dir / "postflight").relative_to(ROOT).as_posix(),
            "analysis": (output_dir / "analysis.json").relative_to(ROOT).as_posix(),
        },
        "immutability": {
            "exclusive_create": True,
            "filesystem_read_only_after_freeze": True,
            "mutating_plan_invalidates_experiment": True,
        },
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    with plan_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    os.chmod(plan_path, stat.S_IREAD)
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-plan", type=Path,
                        default=ROOT / method.REFERENCE_PLAN)
    parser.add_argument("--preflight-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    plan = create_plan(args.reference_plan, args.preflight_dir, args.output_dir)
    print(json.dumps({
        "result": plan["result"],
        "plan": plan["outputs"]["preregistration"],
        "reference_plan_sha256": plan["reference_q_transfer_plan"]["sha256"],
        "boards": {alias: item["port_at_preflight"]
                   for alias, item in plan["boards"].items()},
        "preflight_age_seconds_at_freeze": plan["preflight"]["age_seconds_at_freeze"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
