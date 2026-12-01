#!/usr/bin/env python3
"""Package and validate the TX 0.1.22 burst-timing target build."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from firmware_receipts import ROOT, collect


ENVIRONMENT = "fixed2412timing"
SPECIMEN_ID = "tx-fixed-2412-timing"
BINARY_DIR = ROOT / "dist" / "tx-burst-timing-0.1.22"
RECEIPT_DIR = ROOT / "evidence" / "build"
GLOBAL_CHECKSUMS = ROOT / "dist" / "SHA256SUMS.txt"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def build_receipt() -> dict[str, object]:
    results = collect(
        RECEIPT_DIR,
        BINARY_DIR,
        selected=["tx-burst-timing"],
        environment=ENVIRONMENT,
    )
    if len(results) != 1 or results[0].get("specimen") != f"{SPECIMEN_ID}-0.1.22":
        raise RuntimeError("receipt collector did not select the TX 0.1.22 timing target")

    receipt_path = RECEIPT_DIR / f"{SPECIMEN_ID}-0.1.22.json"
    manifest = json.loads(receipt_path.read_text(encoding="utf-8"))
    source_path = ROOT / "specimens" / "tx-burst-timing" / "src" / "main.cpp"
    platformio_path = ROOT / "specimens" / "tx-burst-timing" / "platformio.ini"
    pinned_legacy_source = ROOT / "specimens" / "tx" / "src" / "main.cpp"
    generic_receipt_tool = ROOT / "tools" / "firmware_receipts.py"
    this_receipt_tool = Path(__file__).resolve()
    manifest.update({
        "build_environment": ENVIRONMENT,
        "build_command": "py -m platformio run -d specimens/tx-burst-timing -e fixed2412timing",
        "execution_scope": "Built and image-validated; not flashed or run on hardware",
        "source_sha256": {
            source_path.relative_to(ROOT).as_posix(): _sha256(source_path),
            platformio_path.relative_to(ROOT).as_posix(): _sha256(platformio_path),
            generic_receipt_tool.relative_to(ROOT).as_posix(): _sha256(generic_receipt_tool),
            this_receipt_tool.relative_to(ROOT).as_posix(): _sha256(this_receipt_tool),
        },
        "pinned_legacy_reference": {
            "source_path": pinned_legacy_source.relative_to(ROOT).as_posix(),
            "source_sha256": _sha256(pinned_legacy_source),
            "source_version": "TX 0.1.21 armreadback baseline",
            "source_file_preserved": True,
            "baseline_image_sha256": "21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B",
        },
        "telemetry_scope": {
            "pattern": "four 10 ms on pulses separated by three 10 ms off gaps",
            "sdk_hard_gate_deadline_ms": 100,
            "expected_gate_edge_offsets_us": [0, 10000, 20000, 30000,
                                               40000, 50000, 60000, 70000],
            "clock": "ESP8266 micros() around tone-gate register writes/readbacks",
            "rf_edge_measurement": False,
            "rf_frequency_or_power_calibration": False,
        },
    })
    receipt_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    firmware_file = str(manifest["firmware_file"])
    checksum_path = f"tx-burst-timing-0.1.22/{firmware_file}"
    checksum_line = f"{manifest['sha256']}  {checksum_path}"
    existing = GLOBAL_CHECKSUMS.read_text(encoding="ascii").splitlines()
    retained = [line for line in existing if not line.endswith(f"  {checksum_path}")]
    GLOBAL_CHECKSUMS.write_text(
        "\n".join([*retained, checksum_line]) + "\n",
        encoding="ascii",
        newline="\n",
    )
    manifest["receipt_file"] = receipt_path.relative_to(ROOT).as_posix()
    return manifest


def main() -> int:
    print(json.dumps(build_receipt(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
