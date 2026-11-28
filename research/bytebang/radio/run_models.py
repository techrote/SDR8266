"""Reproduce the finite payload cases and aperture arithmetic without hardware.

Usage: python research/bytebang/radio/run_models.py --output dist/radio-models.json
The output is newly executed MODELLED evidence and records its source digest.
"""
from pathlib import Path
import argparse
import hashlib
import json
import platform
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "python"))
from bytebang import radio


def campaign():
    cases = []
    for width, height in [(64, 48), (96, 72), (128, 96), (160, 120), (256, 192), (320, 240)]:
        frame = [[(x * 255) // (width - 1) for x in range(width)] for _ in range(height)]
        for osr in (1, 4, 8):
            result, _ = radio.run_experiment(frame, osr=osr, requested_symbol_hz=4_416_000)
            cases.append(result)
    frame = [[(x * 255) // 159 for x in range(160)] for _ in range(120)]
    for options in ({"drop_probability": 0.1}, {"bit_error_probability": 0.001}, {"row_stride": 4}):
        result, _ = radio.run_experiment(frame, osr=8, requested_symbol_hz=4_416_000, **options)
        cases.append(result)
    budgets = []
    for rate in (4_416_000, 8_832_000):
        for rx in (40_000_000, 80_000_000):
            base = radio.aperture_budget(requested_symbol_hz=rate, nominal_rx_sample_hz=rx)
            for width, osr in ((64, 1), (64, 8), (160, 1), (160, 8), (320, 8)):
                packet_bits = len(radio.encode_frame([[0] * width], osr=osr)[0]) * 8
                budgets.append(dict(base, requested_symbol_hz=rate, nominal_rx_sample_hz=rx,
                                    width=width, osr=osr, packet_bits=packet_bits,
                                    ideal_whole_packets_upper_bound=base["ideal_payload_bit_upper_bound"] // packet_bits))
    return {"schema": "bytebang-finite-radio-campaign/1", "evidence_class": "MODELLED",
            "host_execution": "NATIVE PASS", "host": platform.platform(),
            "source_sha256": hashlib.sha256((ROOT / "python/bytebang/radio.py").read_bytes()).hexdigest(),
            "physical_execution": "NOT RUN", "acquisition_modelled": False,
            "cases": cases, "aperture_budgets": budgets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = campaign()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"cases": len(report["cases"]), "aperture_budgets": len(report["aperture_budgets"]),
                      "evidence_class": report["evidence_class"], "output": str(args.output)}))


if __name__ == "__main__":
    main()
