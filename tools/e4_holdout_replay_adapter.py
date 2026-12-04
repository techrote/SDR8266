"""Build an auditable manifest bridge for the frozen E4 replay reader.

The original reader expects ``phase`` and ``device_alias`` on each
``source_state`` reference, while the capture controller stores those fields in
the referenced, hash-bound source-state receipt. This tool verifies that receipt
and adds only those two redundant fields to a new manifest. It leaves the
finalized capture manifest and all capture artifacts unchanged.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any


ADAPTER_SCHEMA = "sdr8266-e4-source-state-reference-adapter-v1"
CAPTURE_SCHEMA = "sdr8266-e4-prospective-holdout-captures-v1"
SOURCE_STATE_SCHEMA = "sdr8266-e4-holdout-row-source-state-v1"


class ReplayAdapterError(ValueError):
    """Raised when the finalized manifest or a referenced receipt is invalid."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.replace(b"\r\n", b"\n"))


def _json_bytes(value: dict[str, Any]) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _resolve_inside(root: Path, value: str | Path, label: str) -> Path:
    selected = Path(value)
    candidate = selected if selected.is_absolute() else root / selected
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ReplayAdapterError(f"{label} must stay inside the synthesis root") from exc
    return resolved


def _relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root).as_posix()


def _read_json(path: Path, label: str) -> tuple[bytes, dict[str, Any]]:
    data = path.read_bytes()
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReplayAdapterError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ReplayAdapterError(f"{label} root must be an object")
    return data, value


def adapt_replay_manifest(
    synthesis_root: str | Path,
    plan_path: str | Path,
    capture_manifest_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    """Write a new reader-compatible manifest after checking every source receipt."""
    root = Path(synthesis_root).resolve()
    plan_file = _resolve_inside(root, plan_path, "plan path")
    capture_file = _resolve_inside(root, capture_manifest_path, "capture manifest path")
    output_file = _resolve_inside(root, output_path, "adapter output path")
    if output_file in {plan_file, capture_file}:
        raise ReplayAdapterError("adapter output must be a new file distinct from its inputs")
    if output_file.exists():
        raise FileExistsError(f"refusing to overwrite replay adapter output: {_relative(root, output_file)}")

    plan_bytes, plan = _read_json(plan_file, "frozen plan")
    manifest_bytes, manifest = _read_json(capture_file, "final capture manifest")
    plan_hash = _canonical_text_sha256(plan_bytes)
    if (plan.get("schema") != "sdr8266-e4-prospective-holdout-plan-v1"
            or not isinstance(plan.get("schedule"), list)
            or len(plan["schedule"]) != 36):
        raise ReplayAdapterError("plan is not the frozen 36-row E4 holdout schedule")
    if (manifest.get("schema") != CAPTURE_SCHEMA
            or manifest.get("plan_sha256", "").lower() != plan_hash.lower()
            or manifest.get("result") != "PASS"
            or ("capture_complete" in manifest and manifest["capture_complete"] is not True)
            or ("completed_rows" in manifest and manifest["completed_rows"] != 36)):
        raise ReplayAdapterError("capture manifest is not a finalized complete run for this plan")
    records = manifest.get("records")
    if not isinstance(records, list) or len(records) != 36:
        raise ReplayAdapterError("capture manifest must contain exactly 36 records")

    adapted = copy.deepcopy(manifest)
    adapted_records = adapted["records"]
    bindings: list[dict[str, str]] = []
    seen_source_paths: set[str] = set()
    seen_source_hashes: set[str] = set()

    for index, (planned, record) in enumerate(zip(plan["schedule"], adapted_records), start=1):
        capture_id = planned.get("capture_id")
        role = planned.get("role")
        expected_phase = "post_active" if role == "active" else "off_capture"
        if (record.get("capture_id") != capture_id
                or record.get("role") != role
                or record.get("sequence") != index):
            raise ReplayAdapterError(f"capture row {index} differs from the frozen schedule")
        reference = record.get("source_state")
        if not isinstance(reference, dict):
            raise ReplayAdapterError(f"{capture_id} has no source-state file reference")
        relative_path = reference.get("path")
        expected_hash = reference.get("sha256")
        if (not isinstance(relative_path, str) or not relative_path
                or not isinstance(expected_hash, str) or len(expected_hash) != 64):
            raise ReplayAdapterError(f"{capture_id} source-state reference is incomplete")
        source_file = _resolve_inside(root, relative_path, "source-state receipt path")
        source_path = _relative(root, source_file)
        if source_path in seen_source_paths:
            raise ReplayAdapterError(f"{capture_id} reuses a source-state receipt path")
        source_bytes, source = _read_json(source_file, f"{capture_id} source-state receipt")
        source_hash = _sha256(source_bytes)
        if source_hash.lower() != expected_hash.lower():
            raise ReplayAdapterError(f"{capture_id} source-state receipt hash differs from its reference")
        if source_hash in seen_source_hashes:
            raise ReplayAdapterError(f"{capture_id} reuses a source-state receipt hash")
        if (source.get("schema") != SOURCE_STATE_SCHEMA
                or source.get("capture_id") != capture_id
                or source.get("role") != role
                or source.get("sequence") != index
                or source.get("phase") != expected_phase
                or source.get("device_alias") != "Board B"
                or source.get("result") != "PASS"):
            raise ReplayAdapterError(f"{capture_id} source-state receipt fields disagree with the frozen row")
        if (("phase" in reference and reference["phase"] != source["phase"])
                or ("device_alias" in reference and reference["device_alias"] != source["device_alias"])):
            raise ReplayAdapterError(f"{capture_id} source-state reference contains conflicting phase metadata")

        # The pinned reader checks these values on the reference object before it
        # opens the hash-bound receipt. Copy only the verified receipt fields.
        reference["phase"] = source["phase"]
        reference["device_alias"] = source["device_alias"]
        bindings.append({
            "capture_id": capture_id,
            "source_state_path": source_path,
            "source_state_sha256": source_hash,
            "phase": source["phase"],
            "device_alias": source["device_alias"],
        })
        seen_source_paths.add(source_path)
        seen_source_hashes.add(source_hash)

    adapter = {
        "schema": ADAPTER_SCHEMA,
        "source_capture_manifest": {
            "path": _relative(root, capture_file),
            "sha256": _sha256(manifest_bytes),
        },
        "plan": {"path": _relative(root, plan_file), "sha256": plan_hash},
        "adapter_source_sha256": _sha256(Path(__file__).read_bytes()),
        "derived_reference_fields": ["source_state.phase", "source_state.device_alias"],
        "source_state_bindings": bindings,
    }
    adapted["replay_adapter"] = adapter
    output_bytes = _json_bytes(adapted)
    with output_file.open("xb") as stream:
        stream.write(output_bytes)
    return {
        "result": "PASS",
        "schema": ADAPTER_SCHEMA,
        "physical_operations": "NONE",
        "serial_accessed": False,
        "records": len(bindings),
        "source_manifest": adapter["source_capture_manifest"],
        "adapted_manifest": {"path": _relative(root, output_file), "sha256": _sha256(output_bytes)},
        "derived_reference_fields": adapter["derived_reference_fields"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthesis-root", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--capture-manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = adapt_replay_manifest(args.synthesis_root, args.plan, args.capture_manifest, args.output)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
