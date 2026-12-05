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
from sdr8266.serialbench import validate_candidate  # noqa: E402
from tools.qualify_rxrawreg023_ci import verify_receipt as verify_live_ci_receipt  # noqa: E402
from tools.restore_iqest_raw_candidate_v2 import _live_board_a_b_off, _normalize_chip_id  # noqa: E402

EXPECTED_BUILD_SCHEMA = "sdr8266-iqest-raw-register-build-v1"
EXPECTED_PREFLIGHT_SCHEMA = "sdr8266-e4-board-c-v2-identity-preflight-v1"
RECEIPT_SCHEMA = "sdr8266-iqest-rawreg-flash-v1"
ROM_IDENTITY_SCHEMA = "sdr8266-iqest-raw-candidate-rom-identity-v1"
DIAGNOSTIC_BASELINE_MAX_AGE = timedelta(minutes=2)
DIAGNOSTIC_ROM_MAX_AGE = timedelta(minutes=1)
DIAGNOSTIC_SOURCE_OFF_MAX_AGE = timedelta(seconds=15)
DIAGNOSTIC_ROM_QUERY_TIMEOUT_S = 10
_CHIP_ID_RE = re.compile(r"(?im)^\s*Chip ID:\s*(?:0x)?([0-9a-f]+)\s*$")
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


def _parse_timestamp(receipt: dict[str, Any], field: str, label: str) -> datetime:
    value = receipt.get(field)
    if not isinstance(value, str):
        raise ValueError(f"{label} lacks {field}")
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} has an invalid {field}") from exc
    if timestamp.tzinfo is None:
        raise ValueError(f"{label} {field} has no timezone")
    return timestamp.astimezone(timezone.utc)


def _fresh_timestamp(receipt: dict[str, Any], now: datetime,
                     max_age: timedelta = timedelta(hours=1)) -> str:
    timestamp = _parse_timestamp(receipt, "completed_utc", "identity preflight")
    age = now.astimezone(timezone.utc) - timestamp
    if age < timedelta(seconds=-5) or age > max_age:
        age_text = "one hour" if max_age == timedelta(hours=1) else f"{max_age.total_seconds():g} seconds"
        raise ValueError(f"identity preflight is older than {age_text} or has a future timestamp")
    return str(receipt["completed_utc"])


def _latest_ci_completion(ci: dict[str, Any]) -> datetime:
    runs = ci.get("runs")
    if not isinstance(runs, list) or len(runs) != 3:
        raise ValueError("live exact-head CI result lacks its three required run completion times")
    times = [_parse_timestamp(run, "completed_at_utc", "hosted CI run")
             for run in runs if isinstance(run, dict)]
    if len(times) != 3:
        raise ValueError("live exact-head CI result has malformed run completion entries")
    return max(times)


def _validate_post_ci_baseline(preflight: dict[str, Any], ci: dict[str, Any]) -> datetime:
    baseline_at = _parse_timestamp(preflight, "completed_utc", "identity preflight")
    if baseline_at <= _latest_ci_completion(ci):
        raise ValueError("all-board identity preflight must be captured after all exact-head CI runs complete")
    return baseline_at


def _validate_rom_identity(path: Path, port: str, identity_path: Path,
                           baseline_at: datetime, ci: dict[str, Any],
                           now: datetime) -> tuple[dict[str, Any], str]:
    path = path.resolve()
    rom = _read_json(path)
    if (rom.get("schema") != ROM_IDENTITY_SCHEMA
            or rom.get("result") != "PASS"
            or rom.get("board") != "Board C/right Wemos D1 mini"
            or not isinstance(rom.get("port"), str)
            or rom["port"].upper() != port.upper()
            or rom.get("chip_family") != "ESP8266EX"
            or rom.get("live_board_c_status_result") != "PASS"
            or str(rom.get("identity_preflight_sha256", "")).upper() != _sha256(identity_path)
            or not isinstance(rom.get("rom_chip_id_sha256"), str)
            or re.fullmatch(r"[A-Fa-f0-9]{64}", rom["rom_chip_id_sha256"]) is None):
        raise ValueError("Board C ROM identity receipt does not match the fresh baseline and selected port")
    rom_at = _parse_timestamp(rom, "completed_utc", "Board C ROM identity receipt")
    if (rom_at <= baseline_at or rom_at <= _latest_ci_completion(ci)
            or now.astimezone(timezone.utc) - rom_at > DIAGNOSTIC_ROM_MAX_AGE
            or rom_at - now.astimezone(timezone.utc) > timedelta(seconds=5)):
        raise ValueError("Board C ROM identity must postdate the baseline and be no more than one minute old")
    return rom, _sha256(path)


def _validate_source_off_freshness(source_off: dict[str, Any], now: datetime) -> datetime:
    if source_off.get("result") != "PASS":
        raise ValueError("live Board A/B source-off check did not PASS")
    completed = _parse_timestamp(source_off, "completed_utc", "live Board A/B source-off check")
    age = now.astimezone(timezone.utc) - completed
    if age < timedelta(seconds=-5) or age > DIAGNOSTIC_SOURCE_OFF_MAX_AGE:
        raise ValueError("live Board A/B source-off check is stale before the candidate flash write")
    return completed


def validate_inputs(port: str, image_path: Path, build_receipt_path: Path,
                    identity_receipt_path: Path, output_path: Path,
                    now: datetime | None = None,
                    max_preflight_age: timedelta = timedelta(hours=1)
                    ) -> tuple[dict[str, Any], dict[str, Any]]:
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
    _fresh_timestamp(preflight, now or datetime.now(timezone.utc), max_preflight_age)
    return build, preflight


def flash_candidate(port: str, image_path: Path, build_receipt_path: Path,
                    identity_receipt_path: Path, output_path: Path,
                    runner: Callable[..., Any] = subprocess.run,
                    esptool_version: str | None = None,
                    one_shot_freeze_path: Path | None = None,
                    ci_qualification_path: Path | None = None,
                    rom_identity_receipt_path: Path | None = None,
                    now: datetime | None = None) -> dict[str, Any]:
    build_preview = _read_json(build_receipt_path.resolve())
    is_diagnostic = build_preview.get("environment") == "rxrawreg160diag460800"
    execution_provenance: dict[str, Any] | None = None
    live_ci: dict[str, Any] | None = None
    rom_identity: dict[str, Any] | None = None
    rom_identity_sha: str | None = None
    baseline_at: datetime | None = None
    if is_diagnostic:
        if (one_shot_freeze_path is None or ci_qualification_path is None
                or rom_identity_receipt_path is None):
            raise ValueError(
                "RX 0.2.3 flashing requires its committed source freeze, exact-head CI receipt, and prepared ROM identity"
            )
        execution_provenance = verify_execution_prerequisites(
            one_shot_freeze_path, ci_qualification_path
        )
        live_ci = verify_live_ci_receipt(
            ci_qualification_path, head_sha=execution_provenance["git_head"]
        )
    observed_now = now or datetime.now(timezone.utc)
    build, preflight = validate_inputs(
        port, image_path, build_receipt_path, identity_receipt_path, output_path,
        now=observed_now,
        max_preflight_age=(DIAGNOSTIC_BASELINE_MAX_AGE if is_diagnostic
                           else timedelta(hours=1)),
    )
    normalized_port = port.strip().upper()
    image_path = image_path.resolve()
    build_receipt_path = build_receipt_path.resolve()
    identity_receipt_path = identity_receipt_path.resolve()
    if is_diagnostic:
        assert live_ci is not None
        baseline_at = _validate_post_ci_baseline(preflight, live_ci)
        rom_identity, rom_identity_sha = _validate_rom_identity(
            rom_identity_receipt_path, normalized_port, identity_receipt_path,
            baseline_at, live_ci, observed_now,
        )
        rom_identity_receipt_path = rom_identity_receipt_path.resolve()
        if not rom_identity_receipt_path.is_relative_to(ROOT):
            raise ValueError("ROM identity receipt must be stored inside this repository")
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
        "identity_preflight_completed_utc": preflight.get("completed_utc"),
        "build_receipt_file": build_receipt_path.name,
        "build_receipt_sha256": _sha256(build_receipt_path),
        "source_commit_at_build": build["source_commit_at_build"],
        "host_execution_provenance": execution_provenance,
        "rom_identity_receipt_file": (
            rom_identity_receipt_path.name if is_diagnostic and rom_identity_receipt_path else None
        ),
        "rom_identity_receipt_sha256": rom_identity_sha,
        "rom_chip_id_sha256_expected": (
            rom_identity.get("rom_chip_id_sha256") if rom_identity else None
        ),
        "rom_chip_id_sha256_observed": None,
        "rom_chip_id_query_completed_utc": None,
        "rom_identity_match": "NOT-RUN" if is_diagnostic else None,
        "selected_port_validation": "NOT-RUN" if is_diagnostic else None,
        "source_off_check_before_rom_identity": "NOT-RUN" if is_diagnostic else None,
        "pre_write_source_off_check": "NOT-RUN" if is_diagnostic else None,
        "pre_write_source_off_check_freshness": "NOT-RUN" if is_diagnostic else None,
        "pre_write_checks_completed_utc": None,
        "write_flash_started_utc": None,
        "esptool_version": actual_esptool_version,
        "commands": [],
        "failure": None,
    }

    def run_step(name: str, args: list[str], *,
                 timeout_s: float | None = None) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-m", "esptool", "--chip", "esp8266"] + args
        record: dict[str, Any] = {"step": name, "command": command}
        receipt["commands"].append(record)
        try:
            run_kwargs: dict[str, Any] = {
                "cwd": ROOT, "text": True, "capture_output": True, "check": False,
            }
            if timeout_s is not None:
                run_kwargs["timeout"] = timeout_s
            result = runner(command, **run_kwargs)
        except subprocess.TimeoutExpired as exc:
            record.update({"timed_out": True, "timeout_s": timeout_s})
            timeout_label = (f"{timeout_s:g} seconds" if timeout_s is not None
                             else "its configured limit")
            raise FlashCandidateError(
                f"esptool {name} exceeded {timeout_label}", receipt
            ) from exc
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
        if is_diagnostic:
            assert live_ci is not None and baseline_at is not None
            assert rom_identity is not None and rom_identity_receipt_path is not None
            try:
                validate_candidate(normalized_port)
            except Exception as exc:
                receipt["selected_port_validation"] = "FAIL"
                raise FlashCandidateError(
                    f"selected Board C endpoint is no longer an enumerated CH340: {exc}", receipt
                ) from exc
            receipt["selected_port_validation"] = "PASS"
            try:
                source_off_check = _live_board_a_b_off(preflight)
            except Exception as exc:
                receipt["source_off_check_before_rom_identity"] = {
                    "result": "FAIL", "failure": f"{type(exc).__name__}: {exc}",
                }
                raise FlashCandidateError(
                    f"live Board A/B source-off check failed before candidate write: {exc}", receipt
                ) from exc
            receipt["source_off_check_before_rom_identity"] = source_off_check
            if source_off_check.get("result") != "PASS":
                raise FlashCandidateError("live Board A/B source-off check did not PASS", receipt)
            _fresh_timestamp(preflight, datetime.now(timezone.utc), DIAGNOSTIC_BASELINE_MAX_AGE)
            _validate_post_ci_baseline(preflight, live_ci)
            _validate_rom_identity(
                rom_identity_receipt_path, normalized_port, identity_receipt_path,
                baseline_at, live_ci, datetime.now(timezone.utc),
            )
            rom_result = run_step("rom_identity_chip_id", [
                "--port", normalized_port, "chip_id",
            ], timeout_s=DIAGNOSTIC_ROM_QUERY_TIMEOUT_S)
            rom_query_completed = datetime.now(timezone.utc)
            receipt["rom_chip_id_query_completed_utc"] = rom_query_completed.isoformat(
                timespec="milliseconds"
            ).replace("+00:00", "Z")
            match = _CHIP_ID_RE.search(rom_result.stdout + "\n" + rom_result.stderr)
            if match is None:
                receipt["rom_identity_match"] = "FAIL"
                raise FlashCandidateError(
                    "immediate pre-write esptool query did not return a ROM chip ID", receipt
                )
            observed_chip_id = _normalize_chip_id(match.group(1))
            observed_hash = hashlib.sha256(observed_chip_id.encode("ascii")).hexdigest().upper()
            receipt["rom_chip_id_sha256_observed"] = observed_hash
            receipt["rom_identity_match"] = (
                "PASS" if observed_hash == str(rom_identity["rom_chip_id_sha256"]).upper()
                else "FAIL"
            )
            if receipt["rom_identity_match"] != "PASS":
                raise FlashCandidateError(
                    "immediate pre-write ROM chip ID differs from the prepared Board C identity", receipt
                )
            try:
                source_off_check = _live_board_a_b_off(preflight)
                receipt["pre_write_source_off_check"] = source_off_check
                source_off_completed = _validate_source_off_freshness(
                    source_off_check, datetime.now(timezone.utc)
                )
                if source_off_completed < rom_query_completed:
                    raise ValueError("live Board A/B source-off recheck predates the Board C ROM query")
            except Exception as exc:
                receipt["pre_write_source_off_check_freshness"] = "FAIL"
                raise FlashCandidateError(
                    f"fresh live Board A/B source-off recheck failed after ROM identity: {exc}",
                    receipt,
                ) from exc
            receipt["pre_write_source_off_check_freshness"] = "PASS"
            _fresh_timestamp(preflight, datetime.now(timezone.utc), DIAGNOSTIC_BASELINE_MAX_AGE)
            _validate_rom_identity(
                rom_identity_receipt_path, normalized_port, identity_receipt_path,
                baseline_at, live_ci, datetime.now(timezone.utc),
            )
            receipt["pre_write_checks_completed_utc"] = datetime.now(timezone.utc).isoformat(
                timespec="milliseconds"
            ).replace("+00:00", "Z")
        receipt["write_flash_started_utc"] = datetime.now(timezone.utc).isoformat(
            timespec="milliseconds"
        ).replace("+00:00", "Z")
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
    parser.add_argument("--rom-identity", type=Path,
                        help="prepared, fresh Board C ROM identity for the RX 0.2.3 candidate")
    args = parser.parse_args()
    try:
        receipt = flash_candidate(args.port, args.image, args.build_receipt,
                                  args.identity_preflight, args.output,
                                  one_shot_freeze_path=args.one_shot_freeze,
                                  ci_qualification_path=args.ci_qualification,
                                  rom_identity_receipt_path=args.rom_identity)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
