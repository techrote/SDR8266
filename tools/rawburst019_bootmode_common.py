"""Shared fail-closed paths and safe-state helpers for the C boot-mode crossover."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INSTALL_SCHEMA = "sdr8266-rawburst019-bootmode-installation/1"
RUN_SCHEMA = "sdr8266-rawburst019-bootmode-run-order/1"
RESTORE_SCHEMA = "sdr8266-rawburst019-bootmode-restoration/1"
ANALYSIS_SCHEMA = "sdr8266-rawburst019-bootmode-analysis/1"
VERIFY_SCHEMA = "sdr8266-rawburst019-bootmode-independent-verification/1"


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is forbidden: {value}")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite JSON float is forbidden: {value}")
    return number


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON object key is forbidden: {key}")
        value[key] = item
    return value


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"),
                       parse_constant=_reject_constant,
                       parse_float=_finite_float,
                       object_pairs_hook=_unique_object)
    if not isinstance(value, dict):
        raise ValueError(f"JSON receipt must contain an object: {path}")
    return value


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def repo_file(relative: str | Path, *, label: str = "repository file") -> Path:
    value = Path(relative)
    if value.is_absolute() or ".." in value.parts:
        raise ValueError(f"{label} must remain repository-relative: {relative}")
    resolved = (ROOT / value).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the repository: {relative}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is missing: {resolved}")
    return resolved


def run_file(relative: str | Path, *, run_dir: Path, label: str) -> Path:
    value = Path(relative)
    if value.is_absolute() or ".." in value.parts:
        raise ValueError(f"{label} must remain run-relative: {relative}")
    base = run_dir.resolve()
    resolved = (base / value).resolve()
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"{label} escapes the run directory: {relative}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is missing: {resolved}")
    return resolved


def validate_plan(path: Path, *, live: bool = False
                  ) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
    from preregister_rawburst019_bootmode import validate_plan as validate

    path = path.resolve()
    plan = read_json(path)
    ports, identities = validate(path, plan, live=live)
    return plan, ports, identities


def write_checkpoint(path: Path, value: dict[str, Any]) -> None:
    path = path.resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("checkpoint must remain inside the repository") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    value["updated_utc"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


# These helpers retain the reviewed hardware identity/status/safe-off behavior
# from the v2 physical workflow. The new layer only narrows writes to Board C.
from rawburst019_acqdiag_v2_common import (  # noqa: E402
    all_off,
    receiver_status,
    safe_all_off,
    source_status,
)

