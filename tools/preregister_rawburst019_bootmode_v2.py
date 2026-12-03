#!/usr/bin/env python3
"""Freeze the unchanged boot-mode design for the block-count-corrected runner."""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import preregister_rawburst019_bootmode as v1  # noqa: E402
from rawburst019_bootmode_common import read_json  # noqa: E402

SCHEMA = "sdr8266-rawburst019-bootmode-preregistration/2"
RUNNER_REPO_PATH = "tools/run_rawburst019_bootmode_v2.py"
V2_WORKFLOW_SUPPORT_FILES = (
    # Installer and identity/safe-off dependency chain.
    "tools/install_rawburst019_prepare_go_receivers.py",
    "tools/install_raw32_matched_receivers.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/rxwire.py",
    # Local modules imported by those selected host operations.
    "python/sdr8266/__init__.py",
    "python/sdr8266/artifacts.py",
    "python/sdr8266/ask.py",
    "python/sdr8266/formats.py",
    "python/sdr8266/pilot.py",
    "python/sdr8266/protocol.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst018.py",
)
V2_IMPLEMENTATION_FILES = (
    "tools/preregister_rawburst019_bootmode_v2.py",
    "tools/rawburst019_bootmode_common_v2.py",
    "tools/run_rawburst019_bootmode_v2.py",
    "tools/install_rawburst019_bootmode_v2.py",
    "tools/restore_rawburst019_bootmode_v2.py",
    "tools/verify_rawburst019_bootmode_v2.py",
    "tools/analyze_rawburst019_bootmode_v2.py",
    *V2_WORKFLOW_SUPPORT_FILES,
)
expected_schedule = v1.expected_schedule
validate_schedule = v1.validate_schedule


def _planned_v2_outputs(outputs: dict[str, str]) -> dict[str, str]:
    old_root = outputs["root"]
    new_root = f"{old_root}-runner-v2"
    result: dict[str, str] = {}
    for key, value in outputs.items():
        if not value.startswith(old_root):
            raise ValueError(f"v1 output path is not rooted at {old_root!r}: {value!r}")
        result[key] = new_root + value[len(old_root):]
    return result


def build_plan(preflight_dir: Path, *, seed_hex: str,
               now_utc: datetime | None = None,
               repo_root: Path = ROOT) -> dict[str, Any]:
    """Re-use the frozen v1 design and add explicit v2 executable selection."""
    root = Path(repo_root).resolve()
    created = datetime.now(timezone.utc) if now_utc is None else now_utc
    if created.tzinfo is None or created.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    created = created.astimezone(timezone.utc)
    plan = v1.build_plan(
        preflight_dir, seed_hex=seed_hex, now_utc=created, repo_root=root)
    plan = dict(plan)
    hashes = dict(plan["implementation_file_sha256"])
    for relative in V2_IMPLEMENTATION_FILES:
        hashes[relative] = v1._canonical_source_sha256(
            v1._repo_file(relative, root=root))
    plan.update({
        "schema": SCHEMA,
        "implementation_file_sha256": hashes,
        "outputs": _planned_v2_outputs(plan["outputs"]),
        "runner_selection": {
            "version": 2,
            "builder": "tools/preregister_rawburst019_bootmode_v2.py",
            "common": "tools/rawburst019_bootmode_common_v2.py",
            "runner": RUNNER_REPO_PATH,
            "installer": "tools/install_rawburst019_bootmode_v2.py",
            "restorer": "tools/restore_rawburst019_bootmode_v2.py",
            "verifier": "tools/verify_rawburst019_bootmode_v2.py",
            "analyzer": "tools/analyze_rawburst019_bootmode_v2.py",
            "open_count_semantics": (
                "receiver_connection_open_count is cumulative across the scheduled capture-session "
                "opens; connection_sessions.open_count_for_block is local to the randomized mode block"),
            "open_count_scope": (
                "These counts include only receiver connections opened for the eight scheduled capture "
                "rows. Initial status and protocol-safety-probe serial connections are excluded."),
        },
    })
    return plan


def validate_plan(plan_path: Path, plan: dict[str, Any], *, live: bool = False,
                  repo_root: Path = ROOT) -> tuple[dict[str, str], dict[str, str]]:
    """Rebuild and compare a v2 plan, including selected executable hashes."""
    root = Path(repo_root).resolve()
    path = Path(plan_path).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError("preregistration path must remain inside the repository") from exc
    if not path.is_file():
        raise FileNotFoundError(f"preregistration is missing: {path}")
    on_disk = read_json(path)
    if not isinstance(on_disk, dict) or on_disk != plan:
        raise ValueError("in-memory plan differs from frozen preregistration")
    if plan.get("schema") != SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("boot-mode v2 tool requires a frozen NOT-RUN v2 preregistration")
    created = datetime.fromisoformat(str(plan["created_utc"]).replace("Z", "+00:00"))
    preflight_file = v1._repo_file(plan["preflight_collection_receipt"]["file"], root=root)
    rebuilt = build_plan(preflight_file.parent,
                         seed_hex=plan["randomization"]["seed_hex"],
                         now_utc=created, repo_root=root)
    if rebuilt != plan:
        raise ValueError("v2 plan differs from its frozen preflight, sources, artifacts, or design")
    expected_path = root / plan["outputs"]["preregistration"]
    if path != expected_path.resolve():
        raise ValueError("preregistration path differs from its unique v2 output map")
    ports = dict(plan["device_scope"]["selected_ports"])
    identities = dict(plan["usb_identity_sha256_by_alias"])
    if live:
        from sdr8266.serialbench import validate_candidate_fingerprint

        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports, identities


def write_plan(plan: dict[str, Any], *, repo_root: Path = ROOT) -> Path:
    root = Path(repo_root).resolve()
    output = root / plan["outputs"]["preregistration"]
    try:
        output.resolve().relative_to(root)
    except ValueError as exc:
        raise ValueError("v2 preregistration output must remain inside the repository") from exc
    if output.exists():
        raise FileExistsError("refusing to overwrite a frozen v2 plan")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, indent=2, sort_keys=True, allow_nan=False) + "\n",
                      encoding="utf-8", newline="\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True)
    parser.add_argument("--seed", type=str.upper,
                        help="optional 64-bit hexadecimal randomization seed")
    args = parser.parse_args()
    seed = args.seed or secrets.token_hex(8).upper()
    try:
        plan = build_plan(args.preflight_dir, seed_hex=seed)
        output = write_plan(plan)
        validate_plan(output, plan)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": "PASS",
        "schema": SCHEMA,
        "seed_hex": seed,
        "block_order": plan["randomization"]["block_order"],
        "capture_count": len(plan["schedule"]),
        "bounded_active_events": plan["randomization"]["bounded_active_events"],
        "selected_runner": RUNNER_REPO_PATH,
        "preregistration": output.relative_to(ROOT).as_posix(),
        "sha256": v1._sha256(output),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
