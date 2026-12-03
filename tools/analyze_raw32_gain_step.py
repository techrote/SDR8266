#!/usr/bin/env python3
"""Analyze endpoint-code expansion and source association for a frozen gain run.

Required manifest fields are documented in --help. Payload files are relative
to the manifest and must each contain 2,048 little-endian uint32 words. The
fixed endpoint discriminator and fixed long-code association score are
reported as separate gates. It also reports descriptive opaque upper-12-bit
histograms per capture and by gain/state across all 2,048 words, including row
31. Those histograms are not gates. The tool is read-only and reports no ADC,
clipping, RF-level, or calibrated-gain claim.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_gain_step_analysis import (  # noqa: E402
    MANIFEST_SCHEMA,
    GainStepAnalysisError,
    analyze_manifest,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Manifest JSON requires schema='" + MANIFEST_SCHEMA + "', a plan object with "
            "36 assignments ({capture_id,gain_index,state}), and 36 captures "
            "({capture_id,gain_index,state,payload_file,payload_sha256,integrity_pass,"
            "source_event_eligible}). Assignments must cover four captures for every "
            "gain 0/1/2 by state source-off/arm-only/bounded-active cell. Payload files "
                "are manifest-relative, exactly 8,192 bytes, little-endian uint32 words. "
                "Rows 0..30 use the existing fixed |r|>=0.80 scorer with no lag search; "
                "this threshold is synthetic-method qualified only. Overall endpoint PASS "
                "requires a clean gain-0 baseline, zero outside codes in all 24 controls, and "
                "all 36 integrity/source-event gates. Per-capture upper-12 histograms and "
                "gain/state aggregate histograms cover all 2,048 words, including guard row 31, "
                "and remain descriptive only. "
            "Use --output for a new report file; existing files are never overwritten."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("manifest", type=Path,
                        help="JSON analysis manifest with frozen plan assignments and payload references")
    parser.add_argument("--output", type=Path,
                        help="new JSON report path; omit to write the report to stdout")
    args = parser.parse_args()

    try:
        manifest_path = args.manifest.resolve()
        report = analyze_manifest(manifest_path)
        serialized = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(serialized)
        else:
            output = args.output.resolve()
            if output == manifest_path:
                raise GainStepAnalysisError("output path must not overwrite the input manifest")
            if output.exists():
                raise GainStepAnalysisError(f"output already exists; refusing overwrite: {output}")
            for capture in report["captures"]:
                payload = (manifest_path.parent / capture["payload_file"]).resolve()
                if output == payload:
                    raise GainStepAnalysisError("output path must not overwrite a RAW32 payload")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(serialized, encoding="utf-8", newline="\n")
            print(json.dumps({
                "analysis_result": report["analysis_result"],
                "scientific_disposition": report["scientific_disposition"],
                "qualifying_gain_indices": report["qualifying_gain_indices"],
                "controlled_source_expansion": report["controlled_source_expansion"]["disposition"],
                "controlled_source_gain_indices": report["controlled_source_expansion"]["qualifying_gain_indices"],
                "output": str(output),
            }, sort_keys=True))
        return 0
    except (GainStepAnalysisError, OSError) as exc:
        print(f"gain-step analysis failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
