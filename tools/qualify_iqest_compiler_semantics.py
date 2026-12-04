#!/usr/bin/env python3
"""Compile IQ_EST integer-semantics assertions with pinned Xtensa GCC."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tools" / "iqest_target_semantics_probe.cpp"
EXPECTED_TOOLCHAIN = "2.100300.220621"


def _find_compiler(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise FileNotFoundError(path)
        return path.resolve()
    on_path = shutil.which("xtensa-lx106-elf-g++")
    if on_path:
        return Path(on_path).resolve()
    executable_names = ("xtensa-lx106-elf-g++.exe", "xtensa-lx106-elf-g++")
    roots: list[Path] = []
    core_dir = os.environ.get("PLATFORMIO_CORE_DIR")
    if core_dir:
        roots.append(Path(core_dir))
    roots.append(Path.home() / ".platformio")
    for root in roots:
        packages = root / "packages"
        if not packages.is_dir():
            continue
        for package in sorted(packages.glob("toolchain-xtensa*")):
            for name in executable_names:
                candidate = package / "bin" / name
                if candidate.is_file():
                    return candidate.resolve()
    raise FileNotFoundError("xtensa-lx106-elf-g++ was not found on PATH or in PlatformIO packages")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _toolchain_manifest(compiler: Path) -> dict[str, object]:
    for parent in compiler.parents:
        manifest = parent / "package.json"
        if manifest.is_file():
            value = json.loads(manifest.read_text(encoding="utf-8"))
            if value.get("name") == "toolchain-xtensa":
                return value
    raise RuntimeError("compiler is not located in a PlatformIO toolchain-xtensa package")


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def qualify(compiler: Path) -> dict[str, object]:
    version = subprocess.check_output([str(compiler), "--version"],
                                      text=True).splitlines()[0]
    if "GCC) 10.3.0" not in version:
        raise RuntimeError(f"unexpected Xtensa compiler version: {version}")
    package = _toolchain_manifest(compiler)
    if package.get("version") != EXPECTED_TOOLCHAIN:
        raise RuntimeError(
            f"unexpected toolchain package version: {package.get('version')!r}; "
            f"expected {EXPECTED_TOOLCHAIN}"
        )
    dirty = _git("status", "--porcelain=v1", "--untracked-files=all")
    if dirty:
        raise RuntimeError("generate the compiler-semantics receipt from a clean committed checkout")
    with tempfile.TemporaryDirectory(prefix="sdr8266-iqest-semantics-") as temp:
        obj = Path(temp) / "iqest_target_semantics_probe.o"
        command = [str(compiler), "-std=gnu++17", "-x", "c++", "-c",
                   str(PROBE), "-o", str(obj)]
        completed = subprocess.run(command, text=True, capture_output=True)
        if completed.returncode != 0:
            raise RuntimeError(
                "Xtensa IQ_EST semantics compile failed:\n"
                + completed.stdout + completed.stderr
            )
        if not obj.is_file() or obj.stat().st_size == 0:
            raise RuntimeError("compiler emitted no object after static assertions passed")
    return {
        "schema": "sdr8266.iqest-compiler-semantics.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "claim_class": "PINNED_COMPILER_COMPILE_TIME_SEMANTICS",
        "result": "PASS",
        "source_commit": _git("rev-parse", "HEAD"),
        "source_tree": _git("rev-parse", "HEAD^{tree}"),
        "working_tree_clean": True,
        "compiler": {
            "path_basename": compiler.name,
            "version": version,
            "sha256": _sha256_file(compiler),
            "package_name": package["name"],
            "package_version": package["version"],
        },
        "language_mode": "gnu++17",
        "probe_path": PROBE.relative_to(ROOT).as_posix(),
        "probe_sha256": _sha256_file(PROBE),
        "assertions_passed": [
            "uint32-to-int32 two's-complement sign mapping",
            "uint32 0x80000000 maps to INT32_MIN",
            "negative int32 right shift is arithmetic",
            "negative shift rounds toward negative infinity",
            "negative signed division truncates toward zero",
        ],
        "target_execution": "NOT-RUN; compile-time assertions only",
        "rf_or_hardware_activity": "NONE",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", help="explicit xtensa-lx106-elf-g++ path")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "dist" / "iqest-compiler-semantics.json")
    args = parser.parse_args()
    receipt = qualify(_find_compiler(args.compiler))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps({"result": receipt["result"],
                      "assertion_count": len(receipt["assertions_passed"]),
                      "compiler": receipt["compiler"]["version"],
                      "output": str(args.output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
