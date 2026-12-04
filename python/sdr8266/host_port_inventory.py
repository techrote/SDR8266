"""Passive Windows Ports-class inventory; this module never opens a port."""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence


SCHEMA = "sdr8266-present-port-inventory-v2"
METHOD = (
    "Read-only PowerShell Get-PnpDevice -Class Ports -PresentOnly enumeration; "
    "PnP identifiers reduced to VID/PID; no serial endpoint opened and no device command sent."
)
CH340_VID_PID = "1A86:7523"
ESP32_S3_VID_PID = "303A:1001"
_COM_RE = re.compile(r"\((COM[1-9][0-9]*)\)\s*$", re.IGNORECASE)
_VID_PID_RE = re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.IGNORECASE)

POWERSHELL_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$rows = @(Get-PnpDevice -Class Ports -PresentOnly | ForEach-Object {
    [pscustomobject]@{
        FriendlyName = [string]$_.FriendlyName
        Status = [string]$_.Status
        InstanceId = [string]$_.InstanceId
    }
})
ConvertTo-Json -InputObject $rows -Compress -Depth 3
""".strip()


class HostPortInventoryError(RuntimeError):
    """A passive inventory query or receipt operation failed safely."""


def _port_from_name(name: str) -> str | None:
    match = _COM_RE.search(name)
    return match.group(1).upper() if match else None


def _vid_pid_from_instance_id(instance_id: str) -> str | None:
    matches = list(_VID_PID_RE.finditer(instance_id))
    if len(matches) > 1:
        pairs = {(m.group(1).upper(), m.group(2).upper()) for m in matches}
        if len(pairs) > 1:
            raise HostPortInventoryError("PnP instance has ambiguous VID/PID values")
    if not matches:
        return None
    return f"{matches[0].group(1).upper()}:{matches[0].group(2).upper()}"


def _classification(vid_pid: str | None) -> str:
    if vid_pid == CH340_VID_PID:
        return "CH340_CANDIDATE_PENDING_INFO"
    if vid_pid == ESP32_S3_VID_PID:
        return "EXCLUDED_ESP32_S3_CLASS"
    return "UNKNOWN"


def parse_pnp_json(payload: str | bytes) -> list[dict[str, Any]]:
    """Parse sanitized PowerShell JSON into stable, non-identifying port rows."""
    if not isinstance(payload, (str, bytes)):
        raise HostPortInventoryError("PowerShell PnP query returned no JSON text")
    try:
        text = payload.decode("utf-8-sig") if isinstance(payload, bytes) else payload.lstrip("\ufeff")
        decoded = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HostPortInventoryError("PowerShell PnP query returned invalid JSON") from exc

    if isinstance(decoded, Mapping):
        devices: Sequence[Any] = [decoded]
    elif isinstance(decoded, list):
        devices = decoded
    else:
        raise HostPortInventoryError("PowerShell PnP query must return a JSON array or object")

    rows: list[dict[str, Any]] = []
    seen_ports: set[str] = set()
    for device in devices:
        if not isinstance(device, Mapping):
            raise HostPortInventoryError("PowerShell PnP query contains a non-object device")
        name = device.get("FriendlyName")
        status = device.get("Status")
        instance_id = device.get("InstanceId")
        if not isinstance(name, str) or not name.strip():
            raise HostPortInventoryError("PnP device is missing a friendly name")
        if not isinstance(status, str) or not status.strip():
            raise HostPortInventoryError("PnP device is missing a status")
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise HostPortInventoryError("PnP device is missing an instance identifier")

        port = _port_from_name(name)
        if port is not None:
            if port in seen_ports:
                raise HostPortInventoryError("PnP query returned a duplicate COM locator")
            seen_ports.add(port)
        vid_pid = _vid_pid_from_instance_id(instance_id)
        rows.append({
            "port": port,
            "name": name.strip(),
            "status": status.strip(),
            "vid_pid": vid_pid,
            "classification": _classification(vid_pid),
            "opened": False,
        })

    return sorted(rows, key=lambda row: (row["port"] is None, row["port"] or "", row["name"].casefold()))


def query_present_ports(
    *,
    run: Callable[..., Any] = subprocess.run,
    powershell: str = "powershell.exe",
    timeout_seconds: float = 20.0,
) -> list[dict[str, Any]]:
    """Run the single read-only PnP query without opening any serial endpoint."""
    command = [
        powershell,
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        POWERSHELL_QUERY,
    ]
    try:
        completed = run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise HostPortInventoryError("PowerShell PnP query could not be completed") from exc
    if completed.returncode != 0:
        raise HostPortInventoryError("PowerShell PnP query failed")
    if not isinstance(completed.stdout, (str, bytes)):
        raise HostPortInventoryError("PowerShell PnP query returned no JSON text")
    return parse_pnp_json(completed.stdout)


def build_receipt(
    rows: Sequence[Mapping[str, Any]],
    *,
    observed_at_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build a presence-only receipt without assigning board identities."""
    observed_at = observed_at_utc or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        raise HostPortInventoryError("receipt timestamp must include a timezone")
    stamp = observed_at.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    ports = [dict(row) for row in rows]
    ch340 = [row["port"] for row in ports if row.get("classification") == "CH340_CANDIDATE_PENDING_INFO"]
    excluded = [row["port"] for row in ports if row.get("classification") == "EXCLUDED_ESP32_S3_CLASS"]
    return {
        "schema": SCHEMA,
        "observed_at_utc": stamp,
        "method": METHOD,
        "inventory_scope": "Present Windows Ports-class devices",
        "ports": ports,
        "ch340_candidate_ports": ch340,
        "excluded_s3_ports": excluded,
        "all_ports_opened": False,
        "hardware_accessed": False,
        "radio_emission": False,
    }


def validate_output_path(
    output: str | Path,
    *,
    evidence_root: str | Path,
    repo_root: str | Path,
) -> Path:
    """Require a new receipt path inside the repository's evidence root."""
    try:
        root = Path(evidence_root).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise HostPortInventoryError("evidence root cannot be resolved") from exc
    if not root.is_dir():
        raise HostPortInventoryError("evidence root is not a directory")
    requested = Path(output)
    if not requested.is_absolute():
        requested = Path(repo_root) / requested
    try:
        resolved = requested.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise HostPortInventoryError("receipt path cannot be resolved safely") from exc
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise HostPortInventoryError("receipt path must remain inside evidence/physical/receiver-inference-002") from exc
    if requested.exists() or requested.is_symlink():
        raise HostPortInventoryError("refusing to overwrite an existing receipt path")
    if not requested.parent.exists() or not requested.parent.is_dir():
        raise HostPortInventoryError("receipt parent directory must already exist")
    return resolved


def write_receipt(path: Path, receipt: Mapping[str, Any]) -> None:
    """Create one JSON receipt exclusively; a concurrent existing file is kept."""
    payload = (json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    try:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise HostPortInventoryError("refusing to overwrite an existing receipt path") from exc
    except OSError as exc:
        raise HostPortInventoryError("could not write the inventory receipt") from exc


def create_inventory_receipt(
    output: str | Path,
    *,
    evidence_root: str | Path,
    repo_root: str | Path,
    run: Callable[..., Any] = subprocess.run,
    powershell: str = "powershell.exe",
    observed_at_utc: datetime | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Validate destination, query PnP, then exclusively write a new receipt."""
    path = validate_output_path(output, evidence_root=evidence_root, repo_root=repo_root)
    rows = query_present_ports(run=run, powershell=powershell)
    receipt = build_receipt(rows, observed_at_utc=observed_at_utc)
    write_receipt(path, receipt)
    return path, receipt
