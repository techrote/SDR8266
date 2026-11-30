#!/usr/bin/env python3
"""Store queue-sweep host-read JSON traces as deterministic lossless gzip files."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path


def digest(path: Path) -> tuple[int, str]:
    hasher = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(block)
            hasher.update(block)
    return size, hasher.hexdigest().upper()


def compress_trace(source: Path) -> dict:
    target = source.with_name(source.name + ".gz")
    if target.exists():
        raise FileExistsError(f"refusing to overwrite {target}")
    source_size, source_sha = digest(source)
    with source.open("rb") as input_stream, target.open("xb") as output_stream:
        with gzip.GzipFile(filename="", mode="wb", fileobj=output_stream, compresslevel=9, mtime=0) as compressor:
            for block in iter(lambda: input_stream.read(1024 * 1024), b""):
                compressor.write(block)

    decoded_size = 0
    decoded_hasher = hashlib.sha256()
    with gzip.open(target, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            decoded_size += len(block)
            decoded_hasher.update(block)
    if decoded_size != source_size or decoded_hasher.hexdigest().upper() != source_sha:
        target.unlink(missing_ok=True)
        raise RuntimeError(f"gzip verification failed for {source.name}")
    stored_size, stored_sha = digest(target)
    return {
        "source_file": source.name,
        "source_bytes": source_size,
        "source_sha256": source_sha,
        "compressed_file": target.name,
        "compressed_bytes": stored_size,
        "compressed_sha256": stored_sha,
        "encoding": "gzip",
        "gzip_mtime": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-root",
        type=Path,
        default=Path("evidence/physical/auxiliary/s3-txq-sweep-20261130"),
    )
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    root = args.evidence_root.resolve()
    manifest_path = args.manifest.resolve()
    if manifest_path.exists():
        parser.error(f"refusing to overwrite existing manifest: {manifest_path}")
    traces = sorted(root.rglob("*host-reads.json"))
    if not traces:
        parser.error(f"no host-read traces found under {root}")
    records = [
        {"directory": path.parent.relative_to(root).as_posix(), **compress_trace(path)}
        for path in traces
    ]
    manifest = {
        "schema": "s3-queue-host-trace-gzip/1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "trace_count": len(records),
        "raw_total_bytes": sum(record["source_bytes"] for record in records),
        "compressed_total_bytes": sum(record["compressed_bytes"] for record in records),
        "traces": records,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "manifest": str(manifest_path),
        "trace_count": len(records),
        "raw_total_bytes": manifest["raw_total_bytes"],
        "compressed_total_bytes": manifest["compressed_total_bytes"],
    }, indent=2))


if __name__ == "__main__":
    main()
