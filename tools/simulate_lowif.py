#!/usr/bin/env python3
"""Generate a deterministic CF32 fixture through the RX low-IF fixed-point model."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))

from research.lowif_model import make_synthetic_profile0
from sdr8266.ask import decode_ask_frame
from sdr8266.artifacts import validate_distinct_paths
from sdr8266.formats import read_cf32, write_cf32


def _integer(label: str, low: int, high: int):
    def parse(value: str) -> int:
        try:
            result = int(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"{label} must be an integer") from exc
        if not low <= result <= high:
            raise argparse.ArgumentTypeError(f"{label} must be in {low}..{high}")
        return result
    return parse


def _finite_float(label: str, low: float, high: float):
    def parse(value: str) -> float:
        try:
            result = float(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"{label} must be numeric") from exc
        if not math.isfinite(result) or not low <= result <= high:
            raise argparse.ArgumentTypeError(f"{label} must be finite and in {low}..{high}")
        return result
    return parse


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _portable_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="new .cf32 output path")
    parser.add_argument("--receipt", help="simulation receipt path; default is OUTPUT.simulation.json")
    parser.add_argument("--if-hz", type=_integer("IF", 20_000, 400_000), default=100_000)
    parser.add_argument("--decimation", type=_integer("CIC decimation", 32, 512), default=256)
    parser.add_argument("--cpu-mhz", type=int, choices=(80, 160), default=80)
    parser.add_argument("--raw-rate-hz", type=_finite_float("raw estimator rate", 100_000, 550_000),
                        default=250_000.0)
    parser.add_argument("--frequency-error-hz", type=_finite_float("frequency error", -100_000, 100_000),
                        default=0.0)
    parser.add_argument("--noise-rms", type=_finite_float("input noise RMS", 0, 1000), default=2.0)
    parser.add_argument("--cycle-jitter", type=_integer("cycle jitter", 0, 32), default=2)
    parser.add_argument("--seed", type=int, default=8266)
    return parser


def simulate(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output).resolve()
    if output.suffix.lower() != ".cf32":
        raise ValueError("--output must end in .cf32")
    receipt = (Path(args.receipt).resolve() if args.receipt else
               output.with_suffix(".simulation.json"))
    sidecar = output.with_suffix(output.suffix + ".json")
    validate_distinct_paths(output, sidecar, receipt)
    if any(path.exists() for path in (output, sidecar, receipt)):
        raise FileExistsError("refusing to overwrite a synthetic fixture or receipt")

    iq, output_rate_hz, details = make_synthetic_profile0(
        requested_if_hz=args.if_hz,
        decimation=args.decimation,
        cpu_mhz=args.cpu_mhz,
        raw_estimator_rate_hz=args.raw_rate_hz,
        frequency_error_hz=args.frequency_error_hz,
        noise_rms=args.noise_rms,
        cycle_jitter=args.cycle_jitter,
        seed=args.seed,
    )
    fixture_metadata = {
        "capture_mode": "synthetic-lowif-fixedpoint-model",
        "receiver_method": "host emulation of RX 0.1.15 bounded low-IF loop",
        **details,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    write_cf32(output, iq, output_rate_hz, fixture_metadata)
    replay_iq, replay_metadata = read_cf32(output)
    decode = decode_ask_frame(replay_iq, float(replay_metadata["sample_rate_hz"]))
    receipt_data = {
        **fixture_metadata,
        "sample_file": _portable_path(output),
        "sample_sha256": _sha256(output),
        "sidecar_file": _portable_path(sidecar),
        "sidecar_sha256": _sha256(sidecar),
        "receipt_file": _portable_path(receipt),
        "decoder": decode,
        "result": "PASS" if decode.get("crc_valid") and decode.get("expected_frame_match") else "FAIL",
    }
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(receipt_data, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8", newline="\n")
    return receipt_data


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        receipt = simulate(args)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
