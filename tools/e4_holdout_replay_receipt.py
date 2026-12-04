"""Bind a verified E4 Node replay and Python oracle to their exact inputs."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


RECEIPT_SCHEMA = "sdr8266-e4-prospective-replay-invocation-v1"
ADAPTER_SCHEMA = "sdr8266-e4-source-state-reference-adapter-v1"
CAPTURE_SCHEMA = "sdr8266-e4-prospective-holdout-captures-v1"
NODE_REPLAY_SCHEMA = "sdr8266-e4-prospective-holdout-replay-v1"


class ReplayReceiptError(ValueError):
    """Raised when replay inputs, derived view, or cross-language results disagree."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.replace(b"\r\n", b"\n"))


def _resolve_inside(root: Path, value: str | Path, label: str) -> Path:
    selected = Path(value)
    candidate = selected if selected.is_absolute() else root / selected
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ReplayReceiptError(f"{label} must stay inside the synthesis root") from exc
    return resolved


def _relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root).as_posix()


def _read_json(path: Path, label: str) -> tuple[bytes, dict[str, Any]]:
    data = path.read_bytes()
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReplayReceiptError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ReplayReceiptError(f"{label} root must be an object")
    return data, value


def _require_pinned_source(templates: dict[str, Any], path: str, digest: str) -> None:
    sources = templates.get("source_files")
    if not isinstance(sources, list):
        raise ReplayReceiptError("templates omit their source-file identity list")
    matches = [row for row in sources if isinstance(row, dict) and row.get("path") == path]
    if len(matches) != 1 or str(matches[0].get("sha256", "")).lower() != digest.lower():
        raise ReplayReceiptError(f"source identity is not pinned by templates: {path}")


def _close(actual: Any, expected: Any, label: str, tolerance: float = 1e-9) -> None:
    if (not isinstance(actual, (int, float)) or isinstance(actual, bool)
            or not isinstance(expected, (int, float)) or isinstance(expected, bool)
            or not math.isfinite(float(actual)) or not math.isfinite(float(expected))
            or abs(float(actual) - float(expected)) > tolerance):
        raise ReplayReceiptError(f"Node and Python {label} values differ")


def _verify_adapter_is_exact(
    root: Path,
    original: dict[str, Any],
    original_bytes: bytes,
    adapted: dict[str, Any],
    plan_hash: str,
) -> dict[str, Any]:
    metadata = adapted.get("replay_adapter")
    if not isinstance(metadata, dict) or metadata.get("schema") != ADAPTER_SCHEMA:
        raise ReplayReceiptError("derived manifest has no recognized replay-adapter receipt")
    original_ref = metadata.get("source_capture_manifest")
    if (not isinstance(original_ref, dict)
            or original_ref.get("sha256", "").lower() != _sha256(original_bytes).lower()):
        raise ReplayReceiptError("adapter does not bind the exact original capture manifest")
    if metadata.get("plan", {}).get("sha256", "").lower() != plan_hash.lower():
        raise ReplayReceiptError("adapter does not bind the frozen plan")
    if metadata.get("derived_reference_fields") != [
            "source_state.phase", "source_state.device_alias"]:
        raise ReplayReceiptError("adapter derived fields differ from the reviewed compatibility bridge")

    adapted_base = copy.deepcopy(adapted)
    adapted_base.pop("replay_adapter", None)
    original_base = copy.deepcopy(original)
    original_records = original_base.get("records")
    adapted_records = adapted_base.get("records")
    bindings = metadata.get("source_state_bindings")
    if (not isinstance(original_records, list) or len(original_records) != 36
            or not isinstance(adapted_records, list) or len(adapted_records) != 36
            or not isinstance(bindings, list) or len(bindings) != 36):
        raise ReplayReceiptError("adapter must cover exactly 36 source-state bindings")

    for index, (original_row, adapted_row, binding) in enumerate(
            zip(original_records, adapted_records, bindings), start=1):
        original_ref = original_row.get("source_state")
        adapted_ref = adapted_row.get("source_state")
        if not isinstance(original_ref, dict) or not isinstance(adapted_ref, dict):
            raise ReplayReceiptError(f"row {index} has no source-state reference")
        if adapted_ref.get("phase") not in {"post_active", "off_capture"}:
            raise ReplayReceiptError(f"row {index} has an invalid derived phase")
        if adapted_ref.get("device_alias") != "Board B":
            raise ReplayReceiptError(f"row {index} has an invalid derived source alias")
        source_path = _resolve_inside(root, original_ref.get("path", ""), "source-state receipt path")
        source_bytes, source = _read_json(source_path, f"row {index} source-state receipt")
        source_hash = _sha256(source_bytes)
        if source_hash.lower() != str(original_ref.get("sha256", "")).lower():
            raise ReplayReceiptError(f"row {index} original source-state receipt hash is invalid")
        expected_phase = "post_active" if original_row.get("role") == "active" else "off_capture"
        if (source.get("schema") != "sdr8266-e4-holdout-row-source-state-v1"
                or source.get("capture_id") != original_row.get("capture_id")
                or source.get("role") != original_row.get("role")
                or source.get("sequence") != original_row.get("sequence")
                or source.get("phase") != expected_phase
                or source.get("device_alias") != "Board B"
                or source.get("result") != "PASS"
                or source.get("phase") != adapted_ref["phase"]
                or source.get("device_alias") != adapted_ref["device_alias"]):
            raise ReplayReceiptError(f"row {index} derived reference values differ from the receipt")
        if (binding.get("capture_id") != original_row.get("capture_id")
                or binding.get("source_state_path") != _relative(root, source_path)
                or binding.get("source_state_sha256", "").lower() != source_hash.lower()
                or binding.get("phase") != source.get("phase")
                or binding.get("device_alias") != source.get("device_alias")):
            raise ReplayReceiptError(f"row {index} adapter ledger differs from the verified receipt")
        if ({key: value for key, value in adapted_ref.items()
             if key not in {"phase", "device_alias"}} != original_ref):
            raise ReplayReceiptError(f"row {index} adapter changed the source-state path or hash")
        adapted_ref.pop("phase")
        adapted_ref.pop("device_alias")

    if adapted_base != original_base:
        raise ReplayReceiptError("adapter manifest changed fields beyond the verified source-state bridge")
    return metadata


def create_replay_invocation_receipt(
    synthesis_root: str | Path,
    *,
    plan_path: str | Path,
    templates_path: str | Path,
    original_manifest_path: str | Path,
    adapted_manifest_path: str | Path,
    adapter_source_path: str | Path,
    node_analyzer_path: str | Path,
    node_report_path: str | Path,
    python_oracle_path: str | Path,
    python_report_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    """Verify adapter provenance and cross-language results; write a bound receipt."""
    root = Path(synthesis_root).resolve()
    names = {
        "plan": plan_path,
        "templates": templates_path,
        "original_manifest": original_manifest_path,
        "adapted_manifest": adapted_manifest_path,
        "adapter_source": adapter_source_path,
        "node_analyzer": node_analyzer_path,
        "node_report": node_report_path,
        "python_oracle": python_oracle_path,
        "python_report": python_report_path,
        "output": output_path,
    }
    files = {name: _resolve_inside(root, path, f"{name} path") for name, path in names.items()}
    output_file = files["output"]
    if output_file in {path for name, path in files.items() if name != "output"}:
        raise ReplayReceiptError("replay receipt output must be distinct from every input")
    if output_file.exists():
        raise FileExistsError(f"refusing to overwrite replay invocation receipt: {_relative(root, output_file)}")

    plan_bytes, plan = _read_json(files["plan"], "frozen plan")
    templates_bytes, templates = _read_json(files["templates"], "frozen templates")
    original_bytes, original = _read_json(files["original_manifest"], "original capture manifest")
    adapted_bytes, adapted = _read_json(files["adapted_manifest"], "adapted capture manifest")
    node_bytes, node = _read_json(files["node_report"], "Node replay report")
    python_bytes, python = _read_json(files["python_report"], "Python oracle report")
    analyzer_bytes = files["node_analyzer"].read_bytes()
    oracle_bytes = files["python_oracle"].read_bytes()

    plan_hash = _canonical_text_sha256(plan_bytes)
    template_hash = _canonical_text_sha256(templates_bytes)
    if (plan.get("reference_template_sha256", "").lower() != template_hash.lower()
            or original.get("schema") != CAPTURE_SCHEMA
            or original.get("result") != "PASS"
            or original.get("plan_sha256", "").lower() != plan_hash.lower()):
        raise ReplayReceiptError("frozen plan, templates, and original finalized manifest do not agree")
    adapter = _verify_adapter_is_exact(root, original, original_bytes, adapted, plan_hash)
    if (adapter.get("source_capture_manifest", {}).get("path") != _relative(root, files["original_manifest"])
            or adapter.get("plan", {}).get("path") != _relative(root, files["plan"])):
        raise ReplayReceiptError("adapter input paths differ from the invocation paths")

    analyzer_hash = _sha256(analyzer_bytes)
    oracle_hash = _sha256(oracle_bytes)
    adapter_hash = _sha256(files["adapter_source"].read_bytes())
    if adapter.get("adapter_source_sha256", "").lower() != adapter_hash.lower():
        raise ReplayReceiptError("adapter source hash differs from the embedded adapter provenance")
    analyzer_rel = _relative(root, files["node_analyzer"])
    oracle_rel = _relative(root, files["python_oracle"])
    _require_pinned_source(templates, analyzer_rel, analyzer_hash)
    _require_pinned_source(templates, oracle_rel, oracle_hash)

    if (node.get("schema") != NODE_REPLAY_SCHEMA
            or node.get("plan_sha256", "").lower() != plan_hash.lower()
            or node.get("template_artifact_sha256", "").lower() != template_hash.lower()
            or node.get("hardware_accessed_by_replay") is not False
            or node.get("radio_emission_by_replay") is not False
            or node.get("integrity_gate") != "PASS"
            or node.get("source_state_gate") != "PASS"):
        raise ReplayReceiptError("Node replay is not a verified offline replay for the frozen inputs")
    counts = node.get("input_counts")
    exact = node.get("exact_frame_recovery")
    shape = node.get("shape_gate")
    profile_stats = shape.get("profile_specificity_randomization") if isinstance(shape, dict) else None
    source_stats = shape.get("secondary_source_state_association") if isinstance(shape, dict) else None
    if (not isinstance(counts, dict) or counts.get("records") != 36
            or counts.get("active") != 18 or counts.get("off") != 18
            or not isinstance(exact, dict) or not isinstance(profile_stats, dict)
            or not isinstance(source_stats, dict)):
        raise ReplayReceiptError("Node replay omits the complete E4 record or test summary")

    if (python.get("status") != "PASS" or python.get("records") != 36
            or python.get("pairs") != 18):
        raise ReplayReceiptError("Python independent oracle did not verify all 36 records and 18 pairs")
    comparisons = [
        (python.get("active_exact_frame_and_crc"), exact.get("active_exact_frame_and_crc"), "active exact-frame count"),
        (python.get("off_exact_expected_frame_and_crc"), exact.get("off_exact_expected_frame_and_crc"), "off exact-frame count"),
        (python.get("profile_randomization_assignments"), profile_stats.get("assignments"), "profile assignment count"),
        (python.get("profile_randomization_statistic"), profile_stats.get("statistic_mean_active_minus_off_profile_margin"), "profile difference statistic"),
        (python.get("profile_randomization_p_value"), profile_stats.get("p_value_one_sided"), "profile difference p value"),
        (python.get("profile_active_specificity_statistic"), profile_stats.get("statistic_mean_active_profile_margin"), "profile specificity statistic"),
        (python.get("profile_active_specificity_p_value"), profile_stats.get("p_value_active_profile_margin_one_sided"), "profile specificity p value"),
        (python.get("source_state_randomization_assignments"), source_stats.get("assignments"), "source-state assignment count"),
        (python.get("source_state_randomization_statistic"), source_stats.get("statistic_mean_active_minus_off"), "source-state statistic"),
        (python.get("source_state_randomization_p_value"), source_stats.get("p_value_one_sided"), "source-state p value"),
    ]
    for actual, expected, label in comparisons:
        _close(actual, expected, label)

    receipt = {
        "schema": RECEIPT_SCHEMA,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "PASS",
        "physical_operations": "NONE",
        "serial_accessed": False,
        "python_oracle_input": "adapted manifest; adapter is independently checked against original manifest and each hash-bound source-state receipt",
        "scientific_gate_status": shape.get("status"),
        "input_counts": counts,
        "exact_frame_recovery": {
            "active_exact_frame_and_crc": exact.get("active_exact_frame_and_crc"),
            "active_records": exact.get("active_records"),
            "off_exact_expected_frame_and_crc": exact.get("off_exact_expected_frame_and_crc"),
            "off_records": exact.get("off_records"),
        },
        "profile_specificity_randomization": {
            key: profile_stats.get(key) for key in (
                "assignments", "statistic_mean_active_profile_margin",
                "p_value_active_profile_margin_one_sided",
            )
        },
        "profile_difference_randomization": {
            key: profile_stats.get(key) for key in (
                "assignments", "statistic_mean_active_minus_off_profile_margin",
                "p_value_one_sided",
            )
        },
        "source_state_randomization": {
            key: source_stats.get(key) for key in (
                "assignments", "statistic_mean_active_minus_off", "p_value_one_sided",
            )
        },
        "artifacts": {
            "plan": {"path": _relative(root, files["plan"]), "sha256": _sha256(plan_bytes)},
            "templates": {"path": _relative(root, files["templates"]), "sha256": _sha256(templates_bytes)},
            "original_capture_manifest": {
                "path": _relative(root, files["original_manifest"]), "sha256": _sha256(original_bytes),
            },
            "adapted_replay_manifest": {
                "path": _relative(root, files["adapted_manifest"]), "sha256": _sha256(adapted_bytes),
            },
            "adapter_source": {
                "path": _relative(root, files["adapter_source"]),
                "sha256": _sha256(files["adapter_source"].read_bytes()),
            },
            "node_analyzer": {"path": analyzer_rel, "sha256": analyzer_hash},
            "node_replay_report": {"path": _relative(root, files["node_report"]), "sha256": _sha256(node_bytes)},
            "python_oracle": {"path": oracle_rel, "sha256": oracle_hash},
            "python_oracle_report": {"path": _relative(root, files["python_report"]), "sha256": _sha256(python_bytes)},
        },
        "adapter_source_sha256": adapter.get("adapter_source_sha256"),
        "receipt_tool_sha256": _sha256(Path(__file__).read_bytes()),
    }
    encoded = (json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    with output_file.open("xb") as stream:
        stream.write(encoded)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthesis-root", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--templates", required=True, type=Path)
    parser.add_argument("--original-manifest", required=True, type=Path)
    parser.add_argument("--adapted-manifest", required=True, type=Path)
    parser.add_argument("--adapter-source", required=True, type=Path)
    parser.add_argument("--node-analyzer", required=True, type=Path)
    parser.add_argument("--node-report", required=True, type=Path)
    parser.add_argument("--python-oracle", required=True, type=Path)
    parser.add_argument("--python-report", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    receipt = create_replay_invocation_receipt(
        args.synthesis_root,
        plan_path=args.plan,
        templates_path=args.templates,
        original_manifest_path=args.original_manifest,
        adapted_manifest_path=args.adapted_manifest,
        adapter_source_path=args.adapter_source,
        node_analyzer_path=args.node_analyzer,
        node_report_path=args.node_report,
        python_oracle_path=args.python_oracle,
        python_report_path=args.python_report,
        output_path=args.output,
    )
    print(json.dumps({
        "result": receipt["result"],
        "scientific_gate_status": receipt["scientific_gate_status"],
        "input_counts": receipt["input_counts"],
        "receipt": str(args.output),
        "physical_operations": receipt["physical_operations"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
