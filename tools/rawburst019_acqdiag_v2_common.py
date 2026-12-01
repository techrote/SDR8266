"""Shared fail-closed validation for the matched Board A/C RAW32 workflow."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from install_rawburst019_prepare_go_receivers import (
    _install_image, _read_json, _safe_final, _source_status, _write_json,
    _receiver_status,
)
from preregister_rawburst019_acqdiag_v2 import (
    SCHEMA as PLAN_SCHEMA,
    validate_plan as _validate_preregistration,
)

ROOT = Path(__file__).resolve().parents[1]
INSTALL_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-installation/1"
RUN_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-run-order/1"
RESTORE_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-restoration/1"
ANALYSIS_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-analysis/1"
TARGET_VERSION = "0.1.9"
SOURCE_VERSION = "0.1.18"
SOURCE_MAX_EVENTS = 4


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is forbidden: {value}")


def _finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"non-finite JSON float is forbidden: {value}")
    return result


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"),
                       parse_constant=_reject_constant, parse_float=_finite_float)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def source_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def repo_path(path: str | Path, label: str) -> Path:
    candidate = Path(path)
    resolved = (candidate if candidate.is_absolute() else ROOT / candidate).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the repository: {path}") from exc
    return resolved


def run_file(path: str | Path, *, run_dir: Path, label: str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"{label} must stay relative to the run directory")
    resolved = (run_dir / candidate).resolve()
    try:
        resolved.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the run directory") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is missing: {resolved}")
    return resolved


def ports(plan: dict[str, Any]) -> dict[str, str]:
    selected = plan.get("device_scope", {}).get("selected_ports")
    if not isinstance(selected, dict) or set(selected) != set("ABC"):
        raise ValueError("v2 plan must bind ports for all three ESP8266 boards")
    result = {alias: str(selected[alias]) for alias in "ABC"}
    if any(not value.strip() for value in result.values()) or len(
            {value.casefold() for value in result.values()}) != 3:
        raise ValueError("v2 board ports must be nonempty and distinct")
    return result


def identities(plan: dict[str, Any]) -> dict[str, str]:
    values = plan.get("usb_identity_sha256_by_alias")
    if not isinstance(values, dict) or set(values) != set("ABC"):
        raise ValueError("v2 plan must bind USB identities for A/B/C")
    result = {alias: values[alias] for alias in "ABC"}
    if any(not isinstance(value, str) or len(value) != 64 or
           any(ch not in "0123456789abcdefABCDEF" for ch in value)
           for value in result.values()):
        raise ValueError("v2 plan contains an invalid USB identity SHA-256")
    if len(set(value.upper() for value in result.values())) != 3:
        raise ValueError("v2 plan USB identities must be distinct")
    return result


def validate_plan(plan_path: Path, plan: dict[str, Any], *, live: bool = False
                  ) -> tuple[dict[str, str], dict[str, str]]:
    """Rebuild and check the frozen plan; optionally check current USB devices."""
    resolved = repo_path(plan_path, "preregistration")
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("v2 tools require the frozen NOT-RUN preregistration")
    ports_by_alias = ports(plan)
    identities_by_alias = identities(plan)
    verified = _validate_preregistration(resolved, plan, live=live)
    if verified != (ports_by_alias, identities_by_alias):
        raise ValueError("preregistration validator returned a different device map")
    return ports_by_alias, identities_by_alias


def validate_restore_plan(plan_path: Path, plan: dict[str, Any],
                          install: dict[str, Any]
                          ) -> tuple[dict[str, str], dict[str, str]]:
    """Check recovery bindings without depending on mutable experiment sources."""
    resolved = repo_path(plan_path, "preregistration")
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("restoration requires the frozen v2 NOT-RUN plan")
    ports_by_alias = ports(plan)
    identities_by_alias = identities(plan)
    if (install.get("schema") != INSTALL_SCHEMA or
            install.get("preregistration_sha256") != sha256(resolved) or
            install.get("ports") != ports_by_alias or
            install.get("usb_identity_sha256_by_alias") != identities_by_alias):
        raise ValueError("installation checkpoint does not bind this frozen plan and devices")
    for alias in ("A", "C"):
        restore = plan.get("artifacts", {}).get(f"restore_{alias}", {})
        image_path = repo_path(restore.get("image_file", ""), f"Board {alias} restore image")
        receipt_path = repo_path(restore.get("receipt_file", ""), f"Board {alias} restore build receipt")
        if (not image_path.is_file() or not receipt_path.is_file() or
                sha256(image_path) != restore.get("image_sha256") or
                sha256(receipt_path) != restore.get("receipt_sha256")):
            raise ValueError(f"Board {alias} restore artifact changed or is missing")
        receipt = read_json(receipt_path)
        if (receipt.get("result") != "PASS" or
                receipt.get("sha256") != restore.get("image_sha256") or
                receipt.get("bytes") != image_path.stat().st_size or
                restore.get("image_bytes") != image_path.stat().st_size):
            raise ValueError(f"Board {alias} exact restore build receipt does not match")
    return ports_by_alias, identities_by_alias


def receiver_status(alias: str, port: str, identity: str, *, version: str,
                    baud: int) -> dict[str, Any]:
    return _receiver_status(alias, port, identity, version=version, baud=baud)


def source_status(port: str, identity: str, *, action: str = "status") -> dict[str, Any]:
    return _source_status(port, action=action, identity_sha256=identity)


def safe_all_off(ports_by_alias: dict[str, str],
                 identities_by_alias: dict[str, str]) -> dict[str, Any]:
    """Issue known firmware-specific safe-off and verify A/B/C independently."""
    return _safe_final(ports_by_alias, identities_by_alias)


def all_off(statuses: dict[str, Any]) -> bool:
    return set(statuses) == set("ABC") and all(
        row.get("result") == "PASS" and row.get("radio_off_verified") is True
        for row in statuses.values())


def write_checkpoint(path: Path, value: dict[str, Any]) -> None:
    path = repo_path(path, "checkpoint")
    value["updated_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(path, value)
