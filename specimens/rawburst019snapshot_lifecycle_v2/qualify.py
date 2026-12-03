#!/usr/bin/env python3
"""Build and receipt the isolated delayed-read-point firmware candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SPECIMEN = Path(__file__).resolve().parent
ROOT = SPECIMEN.parents[1]
ENVIRONMENT = "rawburst019snapshotlifecyclev2080raw32"
SOURCE = SPECIMEN / "src" / "main.cpp"
CONFIG = SPECIMEN / "platformio.ini"
GATE = SPECIMEN / "lifecycle_gate.py"
TEST = SPECIMEN / "tests" / "test_lifecycle_diagnostic.py"
QUALIFIER = Path(__file__).resolve()
BASE_SOURCE = ROOT / "specimens" / "rawburst019snapshot" / "src" / "main.cpp"
BASE_SOURCE_SHA256 = "90FF684C73889CE1ACE7D8E86850D2665FBA8E7441B21EA00327234FB3DDECA6"
MAP_TOOL = ROOT / "tools" / "qualify_rawburst_map.py"
BUILD_DIR = SPECIMEN / ".pio" / "build" / ENVIRONMENT
ELF = BUILD_DIR / "firmware.elf"
BUILD_IMAGE = BUILD_DIR / "firmware.bin"
ARTIFACT_NAME = "sdr8266-rx-rawburst-0.1.9-snapshot-lifecycle.2.bin"
DIST_DIR = SPECIMEN / "dist"
DIST_IMAGE = DIST_DIR / ARTIFACT_NAME
DIST_CHECKSUM = DIST_DIR / f"{ARTIFACT_NAME}.sha256"
MAP_RECEIPT = SPECIMEN / "qualification-map.json"
BUILD_RECEIPT = SPECIMEN / "qualification-build-receipt.json"
README = SPECIMEN / "README.md"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _run(command: list[str], *, timeout: int = 240) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          timeout=timeout, check=False)


def _require_run(command: list[str], *, timeout: int = 240) -> str:
    result = _run(command, timeout=timeout)
    output = "\n".join(
        part.strip() for part in (result.stdout, result.stderr) if part.strip()
    )
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n{output}"
        )
    return output


def _write_json(path: Path, value: dict[str, Any]) -> None:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    temporary = path.with_name(path.name + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def _git_status(paths: tuple[Path, ...]) -> str:
    relative = [path.resolve().relative_to(ROOT.resolve()).as_posix() for path in paths]
    return _require_run(["git", "status", "--porcelain", "--untracked-files=all",
                         "--", *relative])


def _pio(explicit: str | None) -> Path:
    if explicit:
        candidate = Path(explicit).expanduser().resolve()
    else:
        candidate = ROOT.parent / ".venv" / "Scripts" / "pio.exe"
    if not candidate.is_file():
        raise FileNotFoundError(f"PlatformIO executable not found: {candidate}")
    return candidate


def build(*, pio: Path, force: bool) -> dict[str, Any]:
    for path in (DIST_IMAGE, DIST_CHECKSUM, MAP_RECEIPT, BUILD_RECEIPT):
        if path.exists() and not force:
            raise FileExistsError(
                f"qualification output exists; pass --force to replace: {path}"
            )
    if force:
        for path in (DIST_IMAGE, DIST_CHECKSUM, MAP_RECEIPT, BUILD_RECEIPT):
            if path.exists():
                path.unlink()
    if sha256(BASE_SOURCE) != BASE_SOURCE_SHA256:
        raise ValueError("snapshot.1 baseline source changed; review the successor diff")

    source_paths = (SOURCE, CONFIG, GATE, TEST, QUALIFIER, MAP_TOOL)
    source_status = _git_status(source_paths)
    git_head = _require_run(["git", "rev-parse", "HEAD"])
    test_command = [sys.executable, "-m", "unittest", "discover", "-s",
                    SPECIMEN.relative_to(ROOT).as_posix() + "/tests", "-v"]
    test_result = _run(test_command, timeout=180)
    test_output = "\n".join(
        part.strip() for part in (test_result.stdout, test_result.stderr)
        if part.strip()
    )
    test_match = re.search(r"Ran (\d+) tests? in ", test_output)
    if test_result.returncode or test_match is None:
        raise RuntimeError("focused lifecycle tests failed or omitted unittest summary:\n" +
                           test_output)

    pio_version = _require_run([str(pio), "--version"])
    _require_run([str(pio), "run", "-d", SPECIMEN.relative_to(ROOT).as_posix(), "-t", "clean"])
    build_output = _require_run(
        [str(pio), "run", "-d", SPECIMEN.relative_to(ROOT).as_posix()], timeout=600
    )
    if not ELF.is_file() or not BUILD_IMAGE.is_file():
        raise RuntimeError("PlatformIO did not create the expected ELF and firmware image")

    with tempfile.TemporaryDirectory(prefix="sdr8266-snapshot-lifecycle-map-") as temp:
        fresh_map_path = Path(temp) / "qualification-map.json"
        map_output = _require_run([
            sys.executable, MAP_TOOL.relative_to(ROOT).as_posix(),
            "--elf", ELF.relative_to(ROOT).as_posix(),
            "--output", str(fresh_map_path),
        ])
        fresh_map = json.loads(fresh_map_path.read_text(encoding="utf-8"))

    if fresh_map.get("result") != "PASS":
        raise RuntimeError("fresh linked-memory-map gate did not pass")
    if not all(fresh_map.get("checks", {}).values()):
        raise RuntimeError("fresh linked-memory-map gate has a false check")

    image_hash = sha256(BUILD_IMAGE)
    image_bytes = BUILD_IMAGE.stat().st_size
    if image_bytes < 200_000:
        raise RuntimeError("firmware image is unexpectedly small")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BUILD_IMAGE, DIST_IMAGE)
    if sha256(DIST_IMAGE) != image_hash or DIST_IMAGE.stat().st_size != image_bytes:
        raise RuntimeError("durable candidate image differs from the validated build output")
    checksum_text = f"{image_hash}  {ARTIFACT_NAME}\n"
    DIST_CHECKSUM.write_text(checksum_text, encoding="ascii", newline="\n")
    if DIST_CHECKSUM.read_text(encoding="ascii") != checksum_text:
        raise RuntimeError("candidate checksum sidecar did not read back exactly")

    _write_json(MAP_RECEIPT, fresh_map)
    receipt = {
        "schema": "sdr8266-rawburst019snapshot-lifecycle-build/2",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "candidate": "rawburst019snapshot-lifecycle.2",
        "physical_status": "NOT-RUN",
        "timing_physical_status": "PHYSICAL-NOT-RUN",
        "git_head": git_head,
        "source_worktree_clean": not bool(source_status),
        "source_worktree_status": source_status,
        "snapshot1_baseline_source_sha256": BASE_SOURCE_SHA256,
        "candidate_source_file": SOURCE.relative_to(ROOT).as_posix(),
        "candidate_source_sha256": sha256(SOURCE),
        "platformio_config_file": CONFIG.relative_to(ROOT).as_posix(),
        "platformio_config_sha256": sha256(CONFIG),
        "host_gate_file": GATE.relative_to(ROOT).as_posix(),
        "host_gate_sha256": sha256(GATE),
        "focused_test_file": TEST.relative_to(ROOT).as_posix(),
        "focused_test_sha256": sha256(TEST),
        "qualifier_file": QUALIFIER.relative_to(ROOT).as_posix(),
        "qualifier_sha256": sha256(QUALIFIER),
        "readme_file": README.relative_to(ROOT).as_posix(),
        "readme_sha256": sha256(README),
        "map_tool_file": MAP_TOOL.relative_to(ROOT).as_posix(),
        "map_tool_sha256": sha256(MAP_TOOL),
        "focused_tests": {
            "result": "PASS",
            "count": int(test_match.group(1)),
            "command": test_command,
            "output": test_output,
        },
        "platformio_executable": str(pio),
        "platformio_version": pio_version,
        "build_output_tail": "\n".join(build_output.splitlines()[-60:]),
        "elf_file": ELF.relative_to(ROOT).as_posix(),
        "elf_sha256": sha256(ELF),
        "image_file": DIST_IMAGE.relative_to(ROOT).as_posix(),
        "image_sha256": image_hash,
        "image_bytes": image_bytes,
        "checksum_file": DIST_CHECKSUM.relative_to(ROOT).as_posix(),
        "checksum_file_sha256": sha256(DIST_CHECKSUM),
        "map_file": MAP_RECEIPT.relative_to(ROOT).as_posix(),
        "map_sha256": sha256(MAP_RECEIPT),
        "map_result": fresh_map["result"],
        "map_gate_stdout_tail": "\n".join(map_output.splitlines()[-30:]),
        "scope": (
            "Offline build and linked-layout qualification only. No target was "
            "flashed or operated. PHYSICAL-NOT-RUN: lifecycle timing after the "
            "scan optimization remains unverified. Delayed diagnostics compare "
            "observed memory values at fixed post-radio-off read points; they "
            "do not infer sample semantics or exclude changes between reads."
        ),
    }
    _write_json(BUILD_RECEIPT, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pio", help="explicit PlatformIO executable")
    parser.add_argument("--force", action="store_true",
                        help="replace the durable candidate image and receipts")
    args = parser.parse_args()
    try:
        receipt = build(pio=_pio(args.pio), force=args.force)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": receipt["result"],
        "candidate": receipt["candidate"],
        "image_bytes": receipt["image_bytes"],
        "image_sha256": receipt["image_sha256"],
        "map_result": receipt["map_result"],
        "map_sha256": receipt["map_sha256"],
        "focused_tests": receipt["focused_tests"]["count"],
        "source_worktree_clean": receipt["source_worktree_clean"],
        "receipt": BUILD_RECEIPT.relative_to(ROOT).as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
