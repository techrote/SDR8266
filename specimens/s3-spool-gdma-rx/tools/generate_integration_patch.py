#!/usr/bin/env python3
"""Derive the GDMA-only overlay from pinned 250k/2s and candidate trees."""
from __future__ import annotations

import argparse
import difflib
import hashlib
from pathlib import Path
import subprocess
import sys


UPSTREAM_COMMIT = "3ab3b65bb62f2d9427ee33c2c3b627427e729294"


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(root), *args], check=True,
                            capture_output=True, text=True)
    return result.stdout.strip()


def make_patch(baseline: Path, candidate: Path) -> tuple[str, list[str]]:
    for root in (baseline, candidate):
        if git(root, "rev-parse", "HEAD") != UPSTREAM_COMMIT:
            raise ValueError(f"{root} does not use pinned ESP-SDR {UPSTREAM_COMMIT}")
    changed = set(git(baseline, "diff", "--name-only").splitlines())
    changed.update(git(candidate, "diff", "--name-only").splitlines())
    sections: list[str] = []
    differing: list[str] = []
    for relative in sorted(changed):
        left_path, right_path = baseline / relative, candidate / relative
        if not left_path.is_file() or not right_path.is_file():
            raise ValueError(f"tracked variant path is missing: {relative}")
        left = left_path.read_text(encoding="utf-8").splitlines(keepends=True)
        right = right_path.read_text(encoding="utf-8").splitlines(keepends=True)
        if left == right:
            continue
        differing.append(relative.replace("\\", "/"))
        sections.append(f"diff --git a/{relative} b/{relative}\n")
        sections.extend(difflib.unified_diff(
            left, right, fromfile=f"a/{relative}", tofile=f"b/{relative}", n=3))
    return "".join(sections), differing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path,
                        help="pinned ESP-SDR source with base-spool and 250k/2s patches applied")
    parser.add_argument("--candidate", required=True, type=Path,
                        help="pinned GDMA candidate source tree")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite patch: {args.output}")
    patch, files = make_patch(args.baseline.resolve(), args.candidate.resolve())
    if not files:
        parser.error("candidate has no changes relative to the baseline tree")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(patch, encoding="utf-8", newline="\n")
    check = subprocess.run(["git", "-C", str(args.baseline.resolve()), "apply", "--check",
                            str(args.output.resolve())], check=False, capture_output=True, text=True)
    if check.returncode:
        args.output.unlink(missing_ok=True)
        print(check.stderr or check.stdout, file=sys.stderr)
        return check.returncode
    digest = hashlib.sha256(args.output.read_bytes()).hexdigest().upper()
    print(f"files={len(files)} sha256={digest} patch={args.output} changed={','.join(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
