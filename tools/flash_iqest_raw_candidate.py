#!/usr/bin/env python3
"""Flash Board C's pinned RX candidate and verify its complete readback."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxrawreg023_freeze import verify_execution_prerequisites  # noqa: E402
from tools.qualify_rxrawreg023_ci import verify_receipt as verify_live_ci_receipt  # noqa: E402

EXPECTED_BUILD_SCHEMA = "sdr8266-iqest-raw-register-build-v1"
EXPECTED_PREFLIGHT_SCHEMA = "sdr8266-e4-board-c-v2-identity-preflight-v1"
RECEIPT_SCHEMA = "sdr8266-iqest-rawreg-flash-v1"
EXPECTED_BUILDS = {
    "rxrawreg160": {"cpu_mhz": 160, "firmware_version": "0.2.0-rawreg"},
    "rxrawreg160timing": {"cpu_mhz": 160, "firmware_version": "0.2.1-rawreg"},
    "rxrawreg160accept": {"cpu_mhz": 160, "firmware_version": "0.2.2-rawreg"},
    "rxrawreg160diag460800": {
        "cpu_mhz": 160, "firmware_version": "0.2.3-rawreg", "serial_baud": 460800,
    },
}
_PORT_RE = re.compile(r"COM([1-9][0-9]*)\Z", re.IGNORECASE)


class FlashCandidateError(RuntimeError):
    def __init__(self, message: str, receipt: dict[str, Any] | None = None):
        super().__init__(message)
        self.receipt = receipt


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def _fresh_timestamp(receipt: dict[str, Any], now: datetime) -> str:
    value = receipt.get("completed_utc")
    if not isinstance(value, str):
        raise ValueError("identity preflight lacks completed_utc")
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        raise ValueError("identity preflight timestamp has no timezone")
    age = now - timestamp.astimezone(timezone.utc)
    if age < timedelta(seconds=-60) or age > timedelta(hours=1):
        raise ValueError("identity preflight is older than one hour or has a future timestamp")
    return value


def validate_inputs(port: str, image_path: Path, build_receipt_path: Path,
                    identity_receipt_path: Path, output_path: Path,
                    now: datetime | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    normalized_port = port.strip().upper()
    if _PORT_RE.fullmatch(normalized_port) is None:
        raise ValueError("port must be an explicit COM locator")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    image_path = image_path.resolve()
    build_receipt_path = build_receipt_path.resolve()
    identity_receipt_path = identity_receipt_path.resolve()
    if not image_path.is_file():
        raise FileNotFoundError(image_path)

    build = _read_json(build_receipt_path)
    image = build.get("image")
    build_profile = EXPECTED_BUILDS.get(str(build.get("environment")))
    if (build.get("schema") != EXPECTED_BUILD_SCHEMA or build.get("result") != "PASS"
            or build_profile is None
            or build.get("cpu_mhz") != build_profile["cpu_mhz"]
            or build.get("firmware_version") != build_profile["firmware_version"]
            or ("serial_baud" in build_profile
                and build.get("serial_baud") != build_profile["serial_baud"])
            or not isinstance(image, dict)):
        raise ValueError("build receipt is not a PASS for a pinned 160 MHz raw-register profile")
    expected_commit = build.get("source_commit_at_build")
    current_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", str(expected_commit), current_commit],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if ancestor.returncode != 0:
        raise ValueError("build receipt source commit is not an ancestor of the current checkout")
    source_hashes = build.get("source_sha256")
    if not isinstance(source_hashes, dict) or not source_hashes:
        raise ValueError("build receipt lacks source-blob identities")
    for relative_path, expected_hash in source_hashes.items():
        committed_bytes = subprocess.check_output(
            ["git", "show", f"HEAD:{relative_path}"], cwd=ROOT
        )
        actual_hash = hashlib.sha256(committed_bytes).hexdigest().upper()
        if actual_hash != expected_hash:
            raise ValueError(f"current source differs from built source: {relative_path}")
    image_hash = _sha256(image_path)
    if image.get("sha256") != image_hash or image.get("bytes") != image_path.stat().st_size:
        raise ValueError("candidate image bytes or SHA-256 differ from the build receipt")

    preflight = _read_json(identity_receipt_path)
    if preflight.get("schema") != EXPECTED_PREFLIGHT_SCHEMA or preflight.get("result") != "PASS":
        raise ValueError("fresh Board A/B/C identity and radio-off preflight is not PASS")
    ports = preflight.get("ports_by_board", {})
    devices = preflight.get("devices_by_board", {})
    if ports.get("Board C") != normalized_port:
        raise ValueError("explicit flash port does not match Board C in the identity preflight")
    for board in ("Board A", "Board B", "Board C"):
        device = devices.get(board, {})
        status = device.get("firmware_status") or {}
        if device.get("status_result") != "PASS" or device.get("radio_off_verified") is not True:
            raise ValueError(f"{board} does not have a verified radio-off preflight")
        if status.get("chip") != "ESP8266EX" or status.get("flash_bytes") != 4 * 1024 * 1024:
            raise ValueError(f"{board} identity is not the expected ESP8266 / 4 MiB specimen")
    expected_profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80),
        "Board C": ("sdr8266-rawburst", "0.1.5", 160),
    }
    for board, (firmware, version, cpu_mhz) in expected_profiles.items():
        status = devices[board]["firmware_status"]
        if (status.get("firmware") != firmware or status.get("version") != version
                or status.get("cpu_mhz") != cpu_mhz):
            raise ValueError(f"{board} identity does not match its restoration/holdout profile")
    if (ports.get("Board A") == normalized_port
            or ports.get("Board B") == normalized_port):
        raise ValueError("Board C does not match the pinned rawburst 0.1.5 restore profile")
    _fresh_timestamp(preflight, now or datetime.now(timezone.utc))
    return build, preflight


def flash_candidate(port: str, image_path: Path, build_receipt_path: Path,
                    identity_receipt_path: Path, output_path: Path,
                    runner: Callable[..., Any] = subprocess.run,
                    esptool_version: str | None = None,
                    one_shot_freeze_path: Path | None = None,
                    ci_qualification_path: Path | None = None) -> dict[str, Any]:
    build, preflight = validate_inputs(
        port, image_path, build_receipt_path, identity_receipt_path, output_path
    )
    execution_provenance: dict[str, Any] | None = None
    if build.get("environment") == "rxrawreg160diag460800":
        if one_shot_freeze_path is None or ci_qualification_path is None:
            raise ValueError(
                "RX 0.2.3 flashing requires its committed source freeze and exact-head CI receipt"
            )
        execution_provenance = verify_execution_prerequisites(
            one_shot_freeze_path, ci_qualification_path
        )
        verify_live_ci_receipt(ci_qualification_path,
                               head_sha=execution_provenance["git_head"])
    normalized_port = port.strip().upper()
    image_path = image_path.resolve()
    build_receipt_path = build_receipt_path.resolve()
    identity_receipt_path = identity_receipt_path.resolve()
    actual_esptool_version = esptool_version or importlib.metadata.version("esptool")
    if actual_esptool_version != "4.14.0":
        raise ValueError(f"esptool 4.14.0 is required; found {actual_esptool_version}")

    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "claim_class": "PHYSICAL-FLASH-READBACK",
        "result": "IN_PROGRESS",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "board": "Board C/right Wemos D1 mini",
        "port": normalized_port,
        "chip": "ESP8266EX",
        "firmware_version": build["firmware_version"],
        "cpu_mhz": 160,
        "serial_baud": EXPECTED_BUILDS[build["environment"]].get("serial_baud", 115200),
        "flash_bytes": 4 * 1024 * 1024,
        "image_file": image_path.name,
        "image_bytes": image_path.stat().st_size,
        "image_sha256": _sha256(image_path),
        "readback_sha256": None,
        "readback_result": "NOT-RUN",
        "preflight_result": preflight.get("result"),
        "preflight_radio_off": all(
            preflight["devices_by_board"][board]["radio_off_verified"] is True
            for board in ("Board A", "Board B", "Board C")
        ),
        "identity_preflight_file": identity_receipt_path.name,
        "identity_preflight_sha256": _sha256(identity_receipt_path),
        "build_receipt_file": build_receipt_path.name,
        "build_receipt_sha256": _sha256(build_receipt_path),
        "source_commit_at_build": build["source_commit_at_build"],
        "host_execution_provenance": execution_provenance,
        "esptool_version": actual_esptool_version,
        "commands": [],
        "failure": None,
    }

    def run_step(name: str, args: list[str]) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-m", "esptool", "--chip", "esp8266"] + args
        record: dict[str, Any] = {"step": name, "command": command}
        receipt["commands"].append(record)
        try:
            result = runner(command, cwd=ROOT, text=True, capture_output=True, check=False)
        except OSError as exc:
            raise FlashCandidateError(f"esptool {name} could not start: {exc}", receipt) from exc
        record.update({
            "returncode": result.returncode,
            "stdout_bytes": len(result.stdout.encode("utf-8", errors="replace")),
            "stderr_bytes": len(result.stderr.encode("utf-8", errors="replace")),
            "stdout_sha256": hashlib.sha256(result.stdout.encode("utf-8", errors="replace")).hexdigest().upper(),
            "stderr_sha256": hashlib.sha256(result.stderr.encode("utf-8", errors="replace")).hexdigest().upper(),
        })
        if result.returncode != 0:
            raise FlashCandidateError(f"esptool {name} failed with exit code {result.returncode}", receipt)
        return result

    try:
        run_step("image_info", ["image_info", str(image_path)])
        run_step("write_flash_verify", ["--port", normalized_port, "--baud", "115200",
                                        "write_flash", "--verify", "0x0", str(image_path)])
        with tempfile.TemporaryDirectory(prefix="sdr8266-rawreg-readback-") as temp_dir:
            readback_path = Path(temp_dir) / "readback.bin"
            run_step("read_flash", ["--port", normalized_port, "--baud", "115200",
                                     "read_flash", "0x0", str(receipt["image_bytes"]),
                                     str(readback_path)])
            try:
                readback_hash = _sha256(readback_path)
            except OSError as exc:
                raise FlashCandidateError(f"esptool readback output is unavailable: {exc}", receipt) from exc
        receipt["readback_sha256"] = readback_hash
        receipt["readback_result"] = "PASS" if readback_hash == receipt["image_sha256"] else "FAIL"
        if readback_hash != receipt["image_sha256"]:
            raise FlashCandidateError("flash readback SHA-256 differs from the pinned candidate image", receipt)
        receipt["result"] = "PASS"
        receipt["completed_utc"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except FlashCandidateError as exc:
        receipt = exc.receipt or receipt
        receipt["result"] = "FAIL" if receipt.get("readback_result") == "FAIL" else "INCONCLUSIVE"
        receipt["failure"] = str(exc)
        receipt["completed_utc"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    output_path = output_path.resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="freshly mapped Board C ESP8266 CH340 port")
    parser.add_argument("--image", type=Path, required=True,
                        help="exact raw-register 160 MHz candidate firmware.bin")
    parser.add_argument("--build-receipt", type=Path, required=True)
    parser.add_argument("--identity-preflight", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new physical flash receipt path")
    parser.add_argument("--one-shot-freeze", type=Path,
                        help="required for the RX 0.2.3 one-shot candidate")
    parser.add_argument("--ci-qualification", type=Path,
                        help="required for the RX 0.2.3 one-shot candidate")
    args = parser.parse_args()
    try:
        receipt = flash_candidate(args.port, args.image, args.build_receipt,
                                  args.identity_preflight, args.output,
                                  one_shot_freeze_path=args.one_shot_freeze,
                                  ci_qualification_path=args.ci_qualification)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
