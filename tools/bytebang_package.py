#!/usr/bin/env python3
"""Package build outputs with source and image identities; never flash a board."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    commit = git("rev-parse", "HEAD")
    return {"commit": commit, "tree": git("rev-parse", "HEAD^{tree}"),
            "dirty": bool(git("status", "--porcelain")), "repository": "techrote/SDR8266",
            "source_url": "https://github.com/techrote/SDR8266/tree/" + commit}


def firmware(args):
    source_identity = identity()
    if source_identity["dirty"]:
        raise RuntimeError("refusing release packaging from a dirty source checkout")
    project = ROOT / "specimens/bytebang-tv-001" / args.project
    build = project / ".pio/build" / args.environment
    target = args.output
    target.mkdir(parents=True, exist_ok=False)
    required = ["firmware.bin", "firmware.elf"]
    if args.project == "esp32s3":
        required += ["bootloader.bin", "partitions.bin"]
    rows = []
    for name in required:
        source = build / name
        if not source.is_file() or source.stat().st_size == 0:
            raise RuntimeError(f"required build output missing: {source}")
        shutil.copy2(source, target / name)
        rows.append({"path": name, "bytes": source.stat().st_size, "sha256": digest(source)})
    for name in ("platformio.ini", "sdkconfig.defaults", "partitions.csv", "README.md", "NOTICE.md",
                 "LICENSE-LGPL-2.1.txt", "LICENSE-ESP-IDF-APACHE-2.0.txt"):
        if (project / name).is_file():
            shutil.copy2(project / name, target / name)
    effective = project / ("sdkconfig." + args.environment)
    if effective.is_file():
        shutil.copy2(effective, target / "effective-sdkconfig")
    dependencies = subprocess.run(["pio", "pkg", "list", "-d", str(project), "-e", args.environment],
                                  check=True, capture_output=True, text=True)
    (target / "build-dependencies.txt").write_text(dependencies.stdout, encoding="utf-8")
    receipt = {
        "schema": "bytebang.firmware-build/1", "evidence_class": "COMPILED",
        "source": source_identity, "host": platform.platform(),
        "project": args.project, "environment": args.environment,
        "platformio_frontend": "6.2.0", "build_configuration_sha256": digest(project / "platformio.ini"),
        "images": rows, "device_execution": "NOT_RUN", "digital_output": "NOT_RUN",
        "analogue_output": "NOT_RUN", "rf_output": "NOT_RUN", "receiver_decode": "NOT_RUN",
        "flash_warning": "These are firmware candidates. Identify board/flash/USB mapping and authorization before flashing.",
    }
    if args.project == "esp8266":
        receipt["flash_layout"] = [{"offset": "0x00000", "file": "firmware.bin"}]
        receipt["digital_pin_routing"] = "I2S pins remain unrouted; GPIO3 bridge conflict preserved"
    else:
        receipt["flash_layout"] = [{"offset": "0x0000", "file": "bootloader.bin"},
                                  {"offset": "0x8000", "file": "partitions.bin"},
                                  {"offset": "0x10000", "file": "firmware.bin"}]
        receipt["flash_layout_basis"] = "Pinned ESP-IDF specimen partition configuration; not detection of an owner's board"
    (target / "build-receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (target / "SHA256SUMS").write_text("\n".join(f"{digest(p)}  {p.name}" for p in sorted(target.iterdir()) if p.is_file()) + "\n")
    print(json.dumps(receipt, indent=2))


def host(args):
    source_identity = identity()
    if source_identity["dirty"]:
        raise RuntimeError("refusing release packaging from a dirty source checkout")
    target = args.output
    target.mkdir(parents=True, exist_ok=False)
    # Only tracked source goes into the portable toolkit. No unrelated local files.
    names = subprocess.check_output(["git", "ls-files", "python/bytebang", "tools/bytebang.py",
                                    "tools/bytebang_qualify.py", "tools/bytebang_package.py",
                                    "requirements-bytebang.txt", ".gitignore", "docs/bytebang", "research/bytebang",
                                    "specimens/bytebang-tv-001/common", "tests/bytebang",
                                    "specimens/bytebang-tv-001/esp8266/src/elapsed_clock.h",
                                    "specimens/bytebang-tv-001/esp32s3/src/protocol_limits.h",
                                    "specimens/bytebang-tv-001/esp32s3/test_protocol.cpp"],
                                   cwd=ROOT, text=True).splitlines()
    if not names:
        raise RuntimeError("host source must be committed before delivery packaging")
    archive = target / "bytebang-host-toolkit.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
        provenance = zipfile.ZipInfo("BYTEBANG-SOURCE.json", date_time=(2026, 11, 28, 0, 0, 0))
        provenance.compress_type = zipfile.ZIP_DEFLATED
        bundle.writestr(provenance, json.dumps(source_identity, indent=2, sort_keys=True) + "\n")
        for name in sorted(names):
            data = (ROOT / name).read_bytes()
            item = zipfile.ZipInfo(name, date_time=(2026, 11, 28, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o644 << 16
            bundle.writestr(item, data)
    receipt = {"schema": "bytebang.host-package/1", "source": source_identity, "files": len(names) + 1,
               "archive": archive.name, "bytes": archive.stat().st_size, "sha256": digest(archive),
               "requires": "Python 3.12 and requirements-bytebang.txt", "entrypoint": "python tools/bytebang.py --help"}
    (target / "host-package.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="kind", required=True)
    p = sub.add_parser("firmware")
    p.add_argument("--project", choices=("esp8266", "esp32s3"), required=True)
    p.add_argument("--environment", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.set_defaults(func=firmware)
    p = sub.add_parser("host")
    p.add_argument("--output", type=Path, required=True)
    p.set_defaults(func=host)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
