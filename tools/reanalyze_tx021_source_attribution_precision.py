#!/usr/bin/env python3
"""Reanalyze TX021 after documented post-run host-side corrections.

This tool is intentionally pinned to the 2026-12-01 Board C run. It leaves the
frozen plan and original analyzer failure untouched. It reconstructs the exact
historical plan while normalizing only three exact post-run host-side source
corrections: q precision, exclusive campaign-claim validation, and opening
ESP8266 serial ports with DTR/RTS inactive before open. It separately pins and
normalizes the later geometry-mode extension to the TX021 planner, which is
needed by a new campaign but did not change TX021's default strict behavior.
The serial correction does not affect offline reanalysis. It then delegates
all row, identity, control, payload and restoration checks to the existing
analyzer using its corrected float64 path. It performs no hardware I/O.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

# Load the package before importing another tools module, since tools/
# contains a legacy `sdr8266.py` command shim with the same top-level name.
import sdr8266  # noqa: E402,F401

import analyze_tx021_source_attribution as analyzer  # noqa: E402
from preregister_tx021_source_attribution import (  # noqa: E402
    _read_json,
    _sha256,
    _source_sha256,
    build_plan,
)

PLAN_SHA256 = "C15479C9AA25B4BDC5A74A118D3FBE25C4953C7105B249108AC06D6459C2D604"
ORIGINAL_Q_SOURCE_SHA256 = "D6E6951671EE8DC8CFFE47C8987137C3921A0D4272C2E7E409E2D86BEB9D75D1"
CORRECTED_Q_SOURCE_SHA256 = "2F39A8F6AEB6C6E4436ED521B53237A5702D3B5BA6F1EAB704AD186C6371CA81"
Q_SOURCE_PATH = "python/sdr8266/tx021analysis.py"
RUNNER_SOURCE_PATH = "tools/run_tx021_source_attribution.py"
FROZEN_RUNNER_SOURCE_SHA256 = "6196F338AE2DB5126D67A76196A9733E9D306A9EFA72907329B166449902F194"
CLAIM_RUNNER_SOURCE_SHA256 = "FA6193A82AA0ECB28251B741F29083ADDA7E6C8DCC98B5252486F9128CB5965B"
SERIALBENCH_SOURCE_PATH = "python/sdr8266/serialbench.py"
ORIGINAL_SERIALBENCH_SOURCE_SHA256 = "55AF284FCAF017CE318F1016DA55A9C09ADAD4F0AABD6B7E3D689C7507042552"
CURRENT_SERIALBENCH_SOURCE_SHA256 = "4F21F63FF3C92FAB5684E87F067C5F5210FE77A474950AD53DAD387A2C8225B6"
TX021_PREREG_SOURCE_PATH = "tools/preregister_tx021_source_attribution.py"
ORIGINAL_TX021_PREREG_SOURCE_SHA256 = "081483487768A02E2AD97E9E35B31E862E573E4A78CFA312CD20B50B4387A4B7"
CURRENT_TX021_PREREG_SOURCE_SHA256 = "37F6150E9F7035B4BB88756D3FA3DEBC7532D5CCBBB1185B06C99BBC352CEAB9"
INITIAL_ANALYSIS_SHA256 = "5371BC254C7982BB68C26ADA9CD399A14D65BBF3096F255DB93DADBFDC4E8D87"
INITIAL_ANALYSIS_NAME = "analysis-initial-float32-precision-failure.json"


def validate_postrun_precision_plan(plan_path: Path, plan: dict[str, Any]) -> None:
    """Validate the exact frozen plan with pinned post-run source normalizations."""
    path = Path(plan_path).resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("preregistration must remain inside this repository") from exc
    if _read_json(path) != plan or _sha256(path) != PLAN_SHA256:
        raise ValueError("input differs from the exact frozen TX021 plan")
    if plan.get("schema") != "sdr8266-tx021-source-state-preregistration/1" or \
            plan.get("result") != "NOT-RUN":
        raise ValueError("expected the exact frozen NOT-RUN TX021 plan")
    expected_plan_path = (ROOT / plan["outputs"]["preregistration"]).resolve()
    if path != expected_plan_path:
        raise ValueError("preregistration path differs from its frozen output path")

    pinned_sources = plan.get("implementation_file_sha256")
    if not isinstance(pinned_sources, dict) or \
            pinned_sources.get(Q_SOURCE_PATH) != ORIGINAL_Q_SOURCE_SHA256 or \
            pinned_sources.get(RUNNER_SOURCE_PATH) != FROZEN_RUNNER_SOURCE_SHA256 or \
            pinned_sources.get(SERIALBENCH_SOURCE_PATH) != ORIGINAL_SERIALBENCH_SOURCE_SHA256 or \
            pinned_sources.get(TX021_PREREG_SOURCE_PATH) != ORIGINAL_TX021_PREREG_SOURCE_SHA256:
        raise ValueError("frozen plan does not contain its exact pre-run q, runner, and serialbench hashes")
    current_q_source = _source_sha256(ROOT / Q_SOURCE_PATH)
    if current_q_source != CORRECTED_Q_SOURCE_SHA256:
        raise ValueError("current q source is not the reviewed float64 precision repair")
    if _source_sha256(ROOT / RUNNER_SOURCE_PATH) != CLAIM_RUNNER_SOURCE_SHA256:
        raise ValueError("current campaign runner is not the reviewed exclusive-claim correction")
    if _source_sha256(ROOT / SERIALBENCH_SOURCE_PATH) != CURRENT_SERIALBENCH_SOURCE_SHA256:
        raise ValueError("current serial helper is not the reviewed reset-safe opener correction")
    if _source_sha256(ROOT / TX021_PREREG_SOURCE_PATH) != CURRENT_TX021_PREREG_SOURCE_SHA256:
        raise ValueError("current TX021 planner is not the reviewed geometry-mode extension")

    created = datetime.fromisoformat(str(plan["created_utc"]).replace("Z", "+00:00"))
    preflight_file = (ROOT / plan["preflight_collection"]["file"]).resolve()
    rebuilt = build_plan(
        preflight_file.parent,
        seed_hex=plan["randomization"]["seed_hex"],
        now_utc=created,
        repo_root=ROOT,
    )
    rebuilt_sources = rebuilt.get("implementation_file_sha256")
    if not isinstance(rebuilt_sources, dict) or set(rebuilt_sources) != set(pinned_sources):
        raise ValueError("rebuilt implementation source inventory differs from the plan")
    if rebuilt_sources.get(Q_SOURCE_PATH) != CORRECTED_Q_SOURCE_SHA256:
        raise ValueError("rebuilt plan does not bind the reviewed corrected q source")
    if rebuilt_sources.get(SERIALBENCH_SOURCE_PATH) != CURRENT_SERIALBENCH_SOURCE_SHA256:
        raise ValueError("rebuilt plan does not bind the reviewed reset-safe serial helper")
    if rebuilt_sources.get(TX021_PREREG_SOURCE_PATH) != CURRENT_TX021_PREREG_SOURCE_SHA256:
        raise ValueError("rebuilt plan does not bind the reviewed geometry-mode planner extension")

    rebuilt_original_view = copy.deepcopy(rebuilt)
    rebuilt_original_view["implementation_file_sha256"][Q_SOURCE_PATH] = ORIGINAL_Q_SOURCE_SHA256
    rebuilt_original_view["implementation_file_sha256"][RUNNER_SOURCE_PATH] = FROZEN_RUNNER_SOURCE_SHA256
    rebuilt_original_view["implementation_file_sha256"][SERIALBENCH_SOURCE_PATH] = (
        ORIGINAL_SERIALBENCH_SOURCE_SHA256)
    rebuilt_original_view["implementation_file_sha256"][TX021_PREREG_SOURCE_PATH] = (
        ORIGINAL_TX021_PREREG_SOURCE_SHA256)
    if rebuilt_original_view != plan:
        raise ValueError(
            "post-run plan rebuild differs beyond the three pinned host-side corrections "
            "and the exact planner-source normalization")

    initial_path = path.parent / INITIAL_ANALYSIS_NAME
    if not initial_path.is_file() or _sha256(initial_path) != INITIAL_ANALYSIS_SHA256:
        raise ValueError("original float32 precision-failure analysis is missing or changed")
    initial = _read_json(initial_path)
    if (initial.get("acquisition_integrity") != "FAIL" or
            initial.get("sample_domain_disposition") != "INCONCLUSIVE" or
            len(initial.get("integrity_invalid_rows", [])) != 18 or
            any("NumPy q differs from independent standard-library RAW32 reference" not in
                row.get("error", "") for row in initial["integrity_invalid_rows"])):
        raise ValueError("preserved initial analysis is not the expected numeric precision failure")


def run_reanalysis(run_order_path: Path, output_path: Path | None = None) -> dict[str, Any]:
    run_path = Path(run_order_path).resolve()
    run = _read_json(run_path)
    if run.get("schema") != "sdr8266-tx021-source-state-run-order/1":
        raise ValueError("unsupported TX021 run-order schema")
    plan_path = (ROOT / run["preregistration_file"]).resolve()
    plan = _read_json(plan_path)
    validate_postrun_precision_plan(plan_path, plan)
    expected_run_path = (ROOT / plan["outputs"]["run_order"]).resolve()
    if run_path != expected_run_path or \
            run.get("preregistration_sha256") != PLAN_SHA256:
        raise ValueError("run-order path or plan binding differs from the frozen batch")

    # The ordinary analyzer remains strict. This process-local substitution
    # authorizes only the exact, independently rebuilt post-run correction above.
    analyzer.validate_plan = validate_postrun_precision_plan
    if output_path is None:
        output_path = ROOT / plan["outputs"]["analysis"]
    output_path = Path(output_path).resolve()
    report = analyzer.analyze(run_path, output_path=output_path)
    report["post_run_precision_reanalysis"] = {
        "status": "POST-RUN ARITHMETIC CORRECTION",
        "frozen_plan_sha256": PLAN_SHA256,
        "original_analysis": INITIAL_ANALYSIS_NAME,
        "original_analysis_sha256": INITIAL_ANALYSIS_SHA256,
        "original_q_source_sha256": ORIGINAL_Q_SOURCE_SHA256,
        "corrected_q_source_sha256": CORRECTED_Q_SOURCE_SHA256,
        "original_serialbench_source_sha256": ORIGINAL_SERIALBENCH_SOURCE_SHA256,
        "current_serialbench_source_sha256": CURRENT_SERIALBENCH_SOURCE_SHA256,
        "source_closure_exception": (
            "The rebuilt plan is byte-for-byte identical to the frozen plan after "
            "normalizing three exact post-run host source corrections: the "
            "float64-before-square q precision repair, the exclusive campaign-claim "
            "runner correction, and the reset-safe serial opener. The serial opener "
            "does not participate in this offline analysis."
        ),
        "correction": (
            "Promote decoded I/Q components to float64 before squaring; the previous "
            "float32 magnitude square rounded before its float64 mean reduction."
        ),
        "hardware_io": False,
    }
    temporary = output_path.with_name(output_path.name + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(output_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = run_reanalysis(args.run_order, args.output)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": result["result"],
        "sample_domain_disposition": result["sample_domain_disposition"],
        "run_execution_result": result["run_execution_result"],
        "restoration_result": result["restoration_result"],
        "acquisition_integrity": result["acquisition_integrity"],
        "source_state_validation": result["source_state_validation"],
        "primary_detector": result["primary_detector"],
        "post_run_precision_reanalysis": result["post_run_precision_reanalysis"],
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
