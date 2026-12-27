#!/usr/bin/env python3
"""Regenerate the pinned 250 kcomplex-pair/s, 2 s firmware overlay patch."""
from __future__ import annotations

import argparse
import difflib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FIRMWARE_ROOT = Path("C:/cyd-diviner/s3-spool-firmware")
PATCH_PATH = Path(__file__).resolve().parents[1] / "patches" / "s3-spool-250k2s-profile.patch"

REPLACEMENTS = {
    "main/targets/esp32s3/receiver.c": (
        (
            "#define SPOOL_CAPTURE_MS 4500u\n",
            "#define SPOOL_CAPTURE_MS 2000u\n#define SPOOL_DECIMATION 64u\n",
        ),
        ("spool_put_u16(header + 72, 128u);", "spool_put_u16(header + 72, SPOOL_DECIMATION);"),
        (".iq_dec = 128u,", ".iq_dec = SPOOL_DECIMATION,"),
        (
            "RX_IQS_SPOOL_V1 SPOOL_EXPORT_V1",
            "RX_IQS_SPOOL_V1 RX_IQS_SPOOL_250K2S_V1 SPOOL_EXPORT_V1",
        ),
    ),
    "main/common/ring_capture.c": (
        (
            "(cfg->iq_spool &&\n         (!iq || cfg->duration_ms != 4500u || cfg->rate != 6u "
            "|| cfg->iq_dec != 128u || cfg->iq_bits != 8u ||",
            "(cfg->iq_spool &&\n         (!iq || cfg->duration_ms != 2000u || cfg->rate != 6u "
            "|| cfg->iq_dec != 64u || cfg->iq_bits != 8u ||",
        ),
    ),
}


def transformed_patch(firmware_root: Path) -> str:
    chunks: list[str] = []
    for relative, replacements in REPLACEMENTS.items():
        path = firmware_root / relative
        original = path.read_text(encoding="utf-8")
        modified = original
        for before, after in replacements:
            count = modified.count(before)
            if count != 1:
                raise ValueError(f"{relative}: expected one occurrence of {before!r}, found {count}")
            modified = modified.replace(before, after, 1)
        diff = list(difflib.unified_diff(
            original.splitlines(keepends=True), modified.splitlines(keepends=True),
            fromfile=f"a/{relative}", tofile=f"b/{relative}", n=3,
        ))
        if not diff:
            raise ValueError(f"{relative}: no source change produced")
        chunks.append(f"diff --git a/{relative} b/{relative}\n" + "".join(diff))
    return "".join(chunks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware-root", type=Path, default=DEFAULT_FIRMWARE_ROOT,
                        help="pinned ESP-SDR tree with the base radio-off spool patch applied")
    args = parser.parse_args()
    if not args.firmware_root.is_dir():
        parser.error(f"firmware source directory does not exist: {args.firmware_root}")
    try:
        patch = transformed_patch(args.firmware_root)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    PATCH_PATH.parent.mkdir(parents=True, exist_ok=True)
    PATCH_PATH.write_text(patch, encoding="utf-8", newline="")
    print(PATCH_PATH)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
