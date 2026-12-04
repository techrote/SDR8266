#!/usr/bin/env python3
"""Clean-rebuild the five Board C v2 firmware images from pinned Git commits.

This is a software-only qualification. It extracts each immutable historical
tree into a temporary directory, builds the pinned PlatformIO environment,
checks the ESP8266 image checksum, and requires byte-for-byte parity with the
tracked image. It never opens serial ports or accesses hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "tools" / "pinned_firmware_provenance_candidates.json"
PROOF_SCHEMA = "sdr8266-pinned-firmware-source-image-rebuild-v1"
BUILD_TIMEOUT_SECONDS = 900


class QualificationError(RuntimeError):
    """Raised when pinned firmware provenance or a clean rebuild fails."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Mapping[str, Any]) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _proof_identity(value: Mapping[str, Any]) -> dict[str, Any]:
    """Select source/image facts that must match across qualification hosts."""
    row_fields = (
        "firmware_id", "source_commit", "source_tree", "source_path", "source_sha256",
        "config_path", "config_sha256", "build_receipt_path", "build_receipt_sha256",
        "artifact_path", "expected_artifact_sha256", "build_command",
        "image_header_and_checksum", "rebuilt_artifact_sha256", "image_parity",
        "build_timeout_s",
    )
    return {
        "schema": value.get("schema"),
        "claim_class": value.get("claim_class"),
        "status": value.get("status"),
        "physical_execution": value.get("physical_execution"),
        "hardware_accessed": value.get("hardware_accessed"),
        "serial_ports_opened": value.get("serial_ports_opened"),
        "radio_emission": value.get("radio_emission"),
        "rebuild_isolation": value.get("rebuild_isolation"),
        "candidate_manifest_sha256": value.get("candidate_manifest_sha256"),
        "qualification_tools": value.get("qualification_tools"),
        "target_toolchain": value.get("target_toolchain"),
        "build_requirements": value.get("build_requirements"),
        "rows": [
            {key: row.get(key) for key in row_fields}
            for row in value.get("rows", []) if isinstance(row, dict)
        ],
    }


def _git(root: Path, *args: str, binary: bool = False) -> str | bytes:
    result = subprocess.run(
        ["git", *args], cwd=root, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout
    return result if binary else result.decode("utf-8").strip()


def load_manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise QualificationError(f"cannot read candidate manifest: {exc}") from exc
    rows = manifest.get("rows") if isinstance(manifest, dict) else None
    if (not isinstance(manifest, dict)
            or manifest.get("schema") != "sdr8266-pinned-firmware-provenance-candidates-v1"
            or not isinstance(rows, list) or len(rows) != 5):
        raise QualificationError("candidate manifest schema or five-image inventory is invalid")
    ids: set[str] = set()
    required = {
        "firmware_id", "source_commit", "source_tree", "specimen", "environment",
        "source_path", "source_sha256", "config_path", "config_sha256",
        "build_receipt_path", "build_receipt_sha256", "artifact_path", "artifact_sha256",
    }
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != required:
            raise QualificationError(f"candidate row {index} has an unexpected shape")
        if row["firmware_id"] in ids:
            raise QualificationError(f"candidate row {index} duplicates firmware_id")
        ids.add(row["firmware_id"])
        for key in ("source_commit", "source_tree", "source_sha256", "config_sha256",
                    "build_receipt_sha256", "artifact_sha256"):
            digest = row[key]
            expected_length = 40 if key in {"source_commit", "source_tree"} else 64
            if not isinstance(digest, str) or len(digest) != expected_length or not re.fullmatch(
                    r"[0-9a-f]+", digest):
                raise QualificationError(f"candidate row {index} has an invalid {key}")
    tools = manifest.get("qualification_tools")
    target_toolchain = manifest.get("target_toolchain")
    build_requirements = manifest.get("build_requirements")
    if (not isinstance(tools, dict)
            or set(tools) != {"platformio_core", "standalone_esptool"}
            or any(not isinstance(item, str) or not item for item in tools.values())
            or not isinstance(target_toolchain, dict)
            or set(target_toolchain) != {"xtensa", "platform", "framework", "board_profile"}
            or any(not isinstance(item, str) or not item for item in target_toolchain.values())
            or not isinstance(build_requirements, dict)
            or set(build_requirements) != {"requirements-build.txt", "requirements.txt"}
            or any(not isinstance(item, str) or not re.fullmatch(r"[0-9a-f]{64}", item)
                   for item in build_requirements.values())):
        raise QualificationError("candidate manifest tool versions are invalid")
    return manifest


def _validate_build_requirements(root: Path, commit: str, expected: Mapping[str, str]) -> dict[str, str]:
    observed: dict[str, str] = {}
    for path, digest in expected.items():
        data = _git(root, "show", f"{commit}:{path}", binary=True)
        observed[path] = _sha256(data)
        if observed[path] != digest:
            raise QualificationError(f"pinned build requirements changed at {commit}:{path}")
    build_lines = {
        line.strip() for line in _git(root, "show", f"{commit}:requirements-build.txt", binary=True)
        .decode("utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    for pinned in ("-r requirements.txt", "platformio==6.2.0", "esptool==4.14.0"):
        if pinned not in build_lines:
            raise QualificationError(f"historical build requirements omit {pinned!r} at {commit}")
    return observed


def _validate_row_sources(
    root: Path,
    row: Mapping[str, str],
    qualification_tools: Mapping[str, str],
    target_toolchain: Mapping[str, str],
    build_requirements: Mapping[str, str],
) -> dict[str, Any]:
    commit = row["source_commit"]
    if _git(root, "cat-file", "-t", commit) != "commit":
        raise QualificationError(f"candidate commit is unavailable: {commit}")
    tree = str(_git(root, "rev-parse", f"{commit}^{{tree}}"))
    if tree != row["source_tree"]:
        raise QualificationError(f"candidate tree changed for {row['firmware_id']}")
    _validate_build_requirements(root, commit, build_requirements)

    source_bytes = _git(root, "show", f"{commit}:{row['source_path']}", binary=True)
    config_bytes = _git(root, "show", f"{commit}:{row['config_path']}", binary=True)
    receipt_bytes = _git(root, "show", f"{commit}:{row['build_receipt_path']}", binary=True)
    artifact_bytes = _git(root, "show", f"{commit}:{row['artifact_path']}", binary=True)
    for label, data, expected in (
        ("source", source_bytes, row["source_sha256"]),
        ("PlatformIO config", config_bytes, row["config_sha256"]),
        ("co-located build receipt", receipt_bytes, row["build_receipt_sha256"]),
        ("co-located image", artifact_bytes, row["artifact_sha256"]),
    ):
        if _sha256(data) != expected:
            raise QualificationError(f"{label} hash changed for {row['firmware_id']}")
    try:
        old_receipt = json.loads(receipt_bytes)
    except json.JSONDecodeError as exc:
        raise QualificationError(f"build receipt is not valid JSON for {row['firmware_id']}") from exc
    if (old_receipt.get("sha256", "").lower() != row["artifact_sha256"]
            or old_receipt.get("result") != "PASS"
            or old_receipt.get("platformio_core") != qualification_tools["platformio_core"]
            or old_receipt.get("standalone_esptool") != qualification_tools["standalone_esptool"]
            or old_receipt.get("xtensa_toolchain_pin") != target_toolchain["xtensa"]
            or old_receipt.get("settings", {}).get("platform") != target_toolchain["platform"]
            or old_receipt.get("settings", {}).get("framework")
                != target_toolchain["framework"]
            or old_receipt.get("settings", {}).get("board_profile") != target_toolchain["board_profile"]):
        raise QualificationError(f"co-located build receipt does not bind image for {row['firmware_id']}")

    current_path = ROOT / row["artifact_path"]
    if not current_path.is_file() or _sha256(current_path.read_bytes()) != row["artifact_sha256"]:
        raise QualificationError(f"tracked candidate image differs for {row['firmware_id']}")
    return {
        "source_commit": commit,
        "source_tree": tree,
        "source_path": row["source_path"],
        "source_sha256": row["source_sha256"],
        "config_path": row["config_path"],
        "config_sha256": row["config_sha256"],
        "build_receipt_path": row["build_receipt_path"],
        "build_receipt_sha256": row["build_receipt_sha256"],
        "artifact_path": row["artifact_path"],
        "expected_artifact_sha256": row["artifact_sha256"],
    }


def _safe_extract_git_archive(root: Path, commit: str, paths: list[str], destination: Path) -> None:
    archive = _git(root, "archive", "--format=tar", commit, *paths, binary=True)
    if not isinstance(archive, bytes):
        raise QualificationError("git archive did not return bytes")
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tf:
        for member in tf.getmembers():
            if not (member.isfile() or member.isdir()):
                raise QualificationError(f"unexpected archive entry type: {member.name}")
            target = (destination / member.name).resolve()
            if destination.resolve() not in target.parents and target != destination.resolve():
                raise QualificationError(f"unsafe archive path: {member.name}")
        tf.extractall(destination, filter="data")


def _image_checksum_valid(image_path: Path) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "esptool", "--chip", "esp8266", "image_info", str(image_path)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    if result.returncode != 0 or not re.search(r"Checksum: .*\(valid\)", result.stdout):
        raise QualificationError(f"ESP8266 image header/checksum failed for {image_path.name}: {result.stdout[-2000:]}")
    return "PASS"


def qualify(output_path: Path | None, expected_path: Path | None,
            manifest_path: Path = MANIFEST_PATH,
            pio_home: Path | None = None) -> dict[str, Any]:
    manifest = load_manifest(manifest_path)
    pio_path = shutil.which("pio") or shutil.which("platformio")
    if not pio_path:
        raise QualificationError("PlatformIO executable was not found on PATH")
    pio_version = subprocess.check_output([pio_path, "--version"], text=True).strip()
    pio_core = pio_version.replace("PlatformIO Core, version ", "")
    esptool_version = importlib.metadata.version("esptool")
    expected_tools = manifest["qualification_tools"]
    if pio_core != expected_tools["platformio_core"]:
        raise QualificationError(f"PlatformIO version {pio_core} differs from pinned {expected_tools['platformio_core']}")
    if esptool_version != expected_tools["standalone_esptool"]:
        raise QualificationError(f"esptool version {esptool_version} differs from pinned {expected_tools['standalone_esptool']}")
    current_requirements = _validate_build_requirements(
        ROOT, "HEAD", manifest["build_requirements"]
    )

    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="sdr8266-pinned-rebuild-") as temp_name:
        temp_root = Path(temp_name)
        env = os.environ.copy()
        env["PLATFORMIO_CORE_DIR"] = str(
            pio_home.resolve() if pio_home is not None else temp_root / "platformio-home"
        )
        for candidate in manifest["rows"]:
            row: dict[str, Any] = {
                "firmware_id": candidate["firmware_id"],
                "source_commit": candidate["source_commit"],
            }
            try:
                row.update(_validate_row_sources(
                    ROOT, candidate, manifest["qualification_tools"], manifest["target_toolchain"],
                    manifest["build_requirements"],
                ))
                project_root = temp_root / "source" / candidate["source_commit"]
                _safe_extract_git_archive(
                    ROOT, candidate["source_commit"],
                    [f"specimens/{candidate['specimen']}", "requirements-build.txt", "requirements.txt"],
                    project_root,
                )
                specimen_dir = project_root / "specimens" / candidate["specimen"]
                command = [pio_path, "run", "-e", candidate["environment"]]
                build = subprocess.run(
                    command, cwd=specimen_dir, env=env, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    timeout=BUILD_TIMEOUT_SECONDS,
                )
                if build.returncode != 0:
                    raise QualificationError(
                        f"historical PlatformIO build failed ({build.returncode}): {build.stdout[-4000:]}"
                    )
                built_image = specimen_dir / ".pio" / "build" / candidate["environment"] / "firmware.bin"
                if not built_image.is_file():
                    raise QualificationError("PlatformIO exited successfully without firmware.bin")
                image_check = _image_checksum_valid(built_image)
                rebuilt_sha = _sha256(built_image.read_bytes())
                row.update({
                    "build_command": ["pio", "run", "-e", candidate["environment"]],
                    "build_settings_source": candidate["config_path"],
                    "image_header_and_checksum": image_check,
                    "rebuilt_artifact_sha256": rebuilt_sha,
                    "image_parity": "PASS" if rebuilt_sha == candidate["artifact_sha256"] else "FAIL",
                    "build_timeout_s": BUILD_TIMEOUT_SECONDS,
                })
                if rebuilt_sha != candidate["artifact_sha256"]:
                    row["error"] = "clean rebuild SHA-256 differs from the tracked candidate image"
            except (OSError, subprocess.CalledProcessError, QualificationError) as exc:
                row["image_parity"] = "FAIL"
                row["error"] = str(exc)
            except subprocess.TimeoutExpired as exc:
                row["image_parity"] = "FAIL"
                row["build_timeout_s"] = BUILD_TIMEOUT_SECONDS
                row["error"] = f"historical PlatformIO build exceeded {BUILD_TIMEOUT_SECONDS}s"
            rows.append(row)

    result: dict[str, Any] = {
        "schema": PROOF_SCHEMA,
        "claim_class": "HISTORICAL_CLEAN_REBUILD_IMAGE_PARITY",
        "status": "PASS" if all(row.get("image_parity") == "PASS" for row in rows) else "FAIL",
        "physical_execution": "NOT_RUN",
        "hardware_accessed": False,
        "serial_ports_opened": False,
        "radio_emission": False,
        "rebuild_isolation": (
            "each exact Git commit extracted with git archive into a new temporary project; "
            "each PlatformIO .pio build directory starts absent"
        ),
        "candidate_manifest_sha256": _sha256(manifest_path.read_bytes()),
        "qualification_tools": {
            "platformio_core": pio_core,
            "standalone_esptool": esptool_version,
        },
        "target_toolchain": manifest["target_toolchain"],
        "build_requirements": current_requirements,
        "execution_environment": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "architecture": platform.machine(),
            "platformio_package_cache": "reused" if pio_home is not None else "temporary isolated",
        },
        "rows": rows,
    }
    payload = _json_bytes(result)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(payload)
    if expected_path is not None:
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        if _proof_identity(result) != _proof_identity(expected):
            raise QualificationError(
                f"source/image qualification facts differ from pinned proof: {expected_path}"
            )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--output", type=Path, default=None,
                        help="write the complete machine receipt at this path")
    parser.add_argument("--expected", type=Path, default=None,
                        help="require source/image/tool identity parity with this proof receipt")
    parser.add_argument("--pio-home", type=Path, default=None,
                        help="reuse a PlatformIO package cache; extracted project builds stay temporary")
    args = parser.parse_args()
    try:
        result = qualify(args.output, args.expected, args.manifest, args.pio_home)
    except (OSError, subprocess.CalledProcessError, QualificationError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
