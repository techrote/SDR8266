#!/usr/bin/env python3
"""Compare the synthetic low-IF reference with archived physical captures."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))

from research.lowif_spectrum import spectral_band_fractions  # noqa: E402
from sdr8266.artifacts import validate_distinct_paths  # noqa: E402
from sdr8266.ask import SYMBOL_RATE_BPS  # noqa: E402
from sdr8266.formats import read_cf32  # noqa: E402


MODEL_CF32 = Path("evidence/offline/lowif-model-profile0-100k-d256.cf32")
MODEL_RECEIPT = Path("evidence/offline/lowif-model-profile0-100k-d256.simulation.json")
FIXED_ANALYSIS = Path("evidence/offline/lowif-d256-profile0-rx0115-scaledcic-analysis-20261129T1407Z.json")
AGC_ANALYSIS = Path("evidence/offline/lowif-d256-profile0-rx0115-agc-analysis-20261129T1408Z.json")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return data


def _resolve_repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def _verify_hash(path: Path, expected: str, label: str) -> str:
    actual = _sha256(path)
    if actual.upper() != expected.upper():
        raise ValueError(f"{label} hash mismatch: {path}")
    return actual


def _portable(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def _read_physical_capture(
    pair: dict[str, Any],
    role: str,
    symbol_rate_hz: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    role_key = "active" if role == "active" else "radio_off"
    capture_key = "active_capture" if role == "active" else "radio_off_capture"
    relative_capture = pair["inputs"][capture_key]
    capture_path = _resolve_repo_path(relative_capture)
    if not capture_path.is_file():
        raise FileNotFoundError(capture_path)
    expected = pair["inputs"]["sha256"][role_key]
    capture_sha = _verify_hash(capture_path, expected["capture_receipt_sha256"], "capture receipt")
    capture = _load_json(capture_path)
    if role == "radio_off":
        if capture.get("transmitter_state_verified_off") is not True:
            raise ValueError(f"radio-off state is not verified in {capture_path}")
    else:
        tx = capture.get("transmission_control", {})
        config = tx.get("configuration", {})
        final_info = tx.get("final_info", {})
        if (tx.get("start_verified") is not True or tx.get("stop_verified") is not True or
                final_info.get("radio") != "off" or
                config.get("center_frequency_hz") != 2_412_000_000 or
                config.get("band_scope") != "2.4 GHz ISM only"):
            raise ValueError(f"active low-power ISM source scope is not verified in {capture_path}")
    low_if = capture.get("low_if", {})
    if low_if.get("cic_decimation") != 256 or low_if.get("requested_if_hz") != 100_000:
        raise ValueError(f"capture is outside the 100 kHz / D=256 comparison in {capture_path}")

    cf32_path = (capture_path.parent / capture["complex_file"]).resolve()
    metadata_path = (capture_path.parent / capture["metadata_file"]).resolve()
    cf32_sha = _verify_hash(cf32_path, expected["cf32_sha256"], "CF32")
    metadata_sha = _verify_hash(metadata_path, expected["cf32_metadata_sha256"], "CF32 metadata")
    iq, metadata = read_cf32(cf32_path)
    if len(iq) != int(capture["received_samples"]):
        raise ValueError(f"capture sample count mismatch: {cf32_path}")
    metrics = spectral_band_fractions(iq, float(metadata["sample_rate_hz"]), symbol_rate_hz)
    return metrics, {
        "capture_receipt": _portable(capture_path),
        "capture_receipt_sha256": capture_sha,
        "sample_file": _portable(cf32_path),
        "sample_sha256": cf32_sha,
        "metadata_file": _portable(metadata_path),
        "metadata_sha256": metadata_sha,
        "firmware_version": capture.get("firmware", {}).get("version"),
        "gain_profile": capture.get("receiver_gain_profile_requested"),
        "radio_state": "off" if role == "radio_off" else "active source capture",
    }


def _read_analysis_pairs(path: Path, gain_label: str, symbol_rate_hz: float) -> list[dict[str, Any]]:
    analysis = _load_json(path)
    if analysis.get("capture_integrity") != "PASS" or analysis.get("hardware_accessed") is not False:
        raise ValueError(f"unexpected analysis disposition in {path}")
    link_path = _resolve_repo_path(analysis["link_receipt"])
    link_sha = _verify_hash(link_path, analysis["link_receipt_sha256"], "paired link receipt")
    if len(analysis.get("pairs", [])) != int(analysis.get("pair_count", -1)):
        raise ValueError(f"pair count mismatch in {path}")

    output = []
    for index, pair in enumerate(analysis["pairs"], start=1):
        if pair.get("hardware_accessed") is not False or pair.get("gain_profile") != gain_label:
            raise ValueError(f"unexpected capture scope or gain profile in {path}, pair {index}")
        active, active_hashes = _read_physical_capture(pair, "active", symbol_rate_hz)
        off, off_hashes = _read_physical_capture(pair, "radio_off", symbol_rate_hz)
        output.append({
            "comparison_label": pair.get("comparison_label", f"{gain_label}-{index}"),
            "gain_profile": gain_label,
            "analysis_file": _portable(path),
            "analysis_sha256": _sha256(path),
            "paired_link_receipt": _portable(link_path),
            "paired_link_receipt_sha256": link_sha,
            "active": {"input": active_hashes, "spectrum": active},
            "radio_off": {"input": off_hashes, "spectrum": off},
            "active_minus_radio_off": {
                stream: {
                    metric: active[stream][metric] - off[stream][metric]
                    for metric in ("below_1x_symbol_fraction", "above_4x_symbol_fraction")
                }
                for stream in ("complex", "magnitude")
            },
        })
    return output


def _summary(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for state in ("active", "radio_off"):
        for metric in ("below_1x_symbol_fraction", "above_4x_symbol_fraction"):
            for stream in ("complex", "magnitude"):
                values = [pair[state]["spectrum"][stream][metric] for pair in pairs]
                output[f"{state}_{stream}_{metric}"] = {
                    "count": len(values),
                    "minimum": min(values),
                    "median": statistics.median(values),
                    "maximum": max(values),
                }
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-cf32", default=str(MODEL_CF32))
    parser.add_argument("--model-receipt", default=str(MODEL_RECEIPT))
    parser.add_argument("--fixed-analysis", default=str(FIXED_ANALYSIS))
    parser.add_argument("--agc-analysis", default=str(AGC_ANALYSIS))
    parser.add_argument("--output", required=True, help="new JSON receipt path")
    parser.add_argument("--symbol-rate-hz", type=float, default=SYMBOL_RATE_BPS)
    return parser


def analyze(args: argparse.Namespace) -> dict[str, Any]:
    model_path = _resolve_repo_path(args.model_cf32)
    model_receipt_path = _resolve_repo_path(args.model_receipt)
    fixed_path = _resolve_repo_path(args.fixed_analysis)
    agc_path = _resolve_repo_path(args.agc_analysis)
    output_path = _resolve_repo_path(args.output)
    validate_distinct_paths(model_path, model_receipt_path, fixed_path, agc_path, output_path)
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    if not math.isfinite(args.symbol_rate_hz) or args.symbol_rate_hz <= 0:
        raise ValueError("symbol rate must be finite and positive")

    model_receipt = _load_json(model_receipt_path)
    if (model_receipt.get("result") != "PASS" or
            model_receipt.get("claim_class") != "DERIVED/SIMULATED" or
            model_receipt.get("hardware_accessed") is not False or
            model_receipt.get("radio_emission") is not False):
        raise ValueError("model receipt does not confirm a successful synthetic-only capture")
    model_sha = _verify_hash(model_path, model_receipt["sample_sha256"], "synthetic CF32")
    model_metadata_path = model_path.with_suffix(model_path.suffix + ".json")
    model_sidecar_sha = _verify_hash(
        model_metadata_path, model_receipt["sidecar_sha256"], "synthetic CF32 metadata"
    )
    model_iq, model_metadata = read_cf32(model_path)
    model_metrics = spectral_band_fractions(
        model_iq, float(model_metadata["sample_rate_hz"]), args.symbol_rate_hz
    )
    model = {
        "claim_class": model_receipt.get("claim_class", "DERIVED/SIMULATED"),
        "hardware_accessed": model_receipt.get("hardware_accessed", False),
        "radio_emission": model_receipt.get("radio_emission", False),
        "sample_file": _portable(model_path),
        "sample_sha256": model_sha,
        "metadata_file": _portable(model_metadata_path),
        "metadata_sha256": model_sidecar_sha,
        "simulation_receipt": _portable(model_receipt_path),
        "simulation_receipt_sha256": _sha256(model_receipt_path),
        "spectrum": model_metrics,
    }

    pairs = _read_analysis_pairs(fixed_path, "sp8esa-rf0-vga0", args.symbol_rate_hz)
    pairs += _read_analysis_pairs(agc_path, "agc", args.symbol_rate_hz)
    low_deltas = [pair["active_minus_radio_off"]["magnitude"]["below_1x_symbol_fraction"]
                  for pair in pairs]
    high_deltas = [pair["active_minus_radio_off"]["magnitude"]["above_4x_symbol_fraction"]
                   for pair in pairs]
    receipt = {
        "schema": "sdr8266-lowif-model-physical-spectrum-comparison-v1",
        "claim_class": "OFFLINE-ANALYSIS",
        "hardware_accessed": False,
        "radio_emission": False,
        "result": "DESCRIPTIVE_ONLY",
        "scope": "Hann-periodogram band fractions of the synthetic low-IF model and four archived RX 0.1.15 active/radio-off pairs",
        "method": {
            "periodogram": "two-sided FFT power after arithmetic-mean removal and symmetric np.hanning window",
            "bands": "low: |f| <= 1x nominal ASK symbol rate; high: |f| > 4x nominal ASK symbol rate; other bins are retained in the denominator",
            "nominal_symbol_rate_hz": args.symbol_rate_hz,
            "samples_compared": "complex CF32 and its magnitude envelope, summarized separately",
            "threshold_or_pass_gate": None,
        },
        "model": model,
        "physical_pairs": pairs,
        "physical_summary": _summary(pairs),
        "paired_magnitude_fraction_deltas": {
            "below_1x_symbol": {"count": len(low_deltas), "values": low_deltas,
                                 "minimum": min(low_deltas), "median": statistics.median(low_deltas),
                                 "maximum": max(low_deltas)},
            "above_4x_symbol": {"count": len(high_deltas), "values": high_deltas,
                                "minimum": min(high_deltas), "median": statistics.median(high_deltas),
                                "maximum": max(high_deltas)},
            "active_low_band_delta_changes_sign": min(low_deltas) < 0 < max(low_deltas),
            "all_active_high_band_deltas_positive": all(value > 0 for value in high_deltas),
        },
        "limitations": [
            "the synthetic estimator codes and amplitudes are arbitrary and do not model ESP8266 analog RF noise",
            "physical data are two repeated pairs per gain profile, not a randomized or independently calibrated study",
            "the band fractions describe estimator-output sequences, not RF bandwidth, sensitivity or received power",
            "this exploratory comparison selected fixed bands from the known nominal symbol rate and is not a pre-registered physical gate",
            "positive high-band active-minus-off differences do not identify whether the source, ambient RF, estimator or acquisition timing caused them",
        ],
        "interpretation": "The model concentrates magnitude variation in the low band, while the archived physical captures and their radio-off controls have substantially more high-band energy. Active low-band changes are not directionally consistent across the four pairs. This supports further receiver-path discrimination, but does not identify a physical failure cause or justify a decoder/firmware change.",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        receipt = analyze(args)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
