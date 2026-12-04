#!/usr/bin/env python3
"""Run fixed IQ_EST register-arithmetic vectors and write a provenance receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_register_model import (  # noqa: E402
    arithmetic_shift_i32,
    model_register_words,
    normalize_i16_to_complex,
    reinterpret_i32,
    saturate_i16,
)


SOURCE_PATH = "specimens/rx/src/main.cpp"
CONFIG_PATH = "specimens/rx/platformio.ini"
MODEL_PATH = "python/sdr8266/iqest_register_model.py"
TEST_PATH = "tests/test_iqest_register_model.py"
SCRIPT_PATH = "tools/qualify_iqest_register_model.py"
COMPILER_PROBE_PATH = "tools/iqest_target_semantics_probe.cpp"
COMPILER_QUALIFIER_PATH = "tools/qualify_iqest_compiler_semantics.py"
REQUIRED_SOURCE = (
    "sumI += rawI >> windowK;",
    "sumQ += rawQ >> windowK;",
    "energyGroup += energy;",
    "sumI / decimation",
    "sumQ / decimation",
    "energyGroup / decimation",
    "index % kE4SampleStride",
    "constexpr uint8_t kE4SampleStride = 4;",
)


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def _git_bytes(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"HEAD:{path}"], cwd=ROOT)


def _provenance() -> dict[str, object]:
    dirty = _git("status", "--porcelain=v1", "--untracked-files=all")
    if dirty:
        raise RuntimeError("generate the conformance receipt from a clean committed checkout")
    paths = (SOURCE_PATH, CONFIG_PATH, MODEL_PATH, TEST_PATH, SCRIPT_PATH,
             COMPILER_PROBE_PATH, COMPILER_QUALIFIER_PATH,
             "evidence/build/rx-iqest-0.1.16.json",
             "evidence/build/rx-iqest-0.1.17.json")
    inputs = {}
    for path in paths:
        content = _git_bytes(path)
        inputs[path] = {
            "git_blob": _git("rev-parse", f"HEAD:{path}"),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    historical_receipts = {}
    for version in ("0.1.16", "0.1.17"):
        path = ROOT / "evidence" / "build" / f"rx-iqest-{version}.json"
        receipt = json.loads(path.read_text(encoding="utf-8"))
        if receipt.get("result") != "PASS" or receipt.get("claim_class") != "TARGET-BUILD":
            raise RuntimeError(f"historical target-build receipt is not PASS: {path}")
        historical_receipts[version] = {
            "receipt_path": path.relative_to(ROOT).as_posix(),
            "firmware_file": receipt["firmware_file"],
            "image_sha256": receipt["sha256"],
            "settings": receipt["settings"],
            "receipt_lacks_source_commit_binding": True,
        }
    return {
        "source_commit": _git("rev-parse", "HEAD"),
        "source_tree": _git("rev-parse", "HEAD^{tree}"),
        "working_tree_clean": True,
        "tracked_input_identities": inputs,
        "historical_firmware_receipts": historical_receipts,
    }


def run_fixed_vectors() -> list[str]:
    source = _git_bytes(SOURCE_PATH).decode("utf-8")
    normalized_source = re.sub(r"\s+", " ", source)
    for fragment in REQUIRED_SOURCE:
        if fragment not in normalized_source:
            raise AssertionError(f"pinned RX source no longer contains {fragment!r}")

    signed_words = (0, 1, 0xFFFFFFFF, 0xFFFFFFFE, 0x80000000, 0x7FFFFFFF)
    signed_expected = (0, 1, -1, -2, -2147483648, 2147483647)
    if tuple(reinterpret_i32(word) for word in signed_words) != signed_expected:
        raise AssertionError("signed int32 reinterpretation vector failed")

    for k in range(8, 13):
        scale = 1 << k
        vector = ((0, 0), (1, 0), (scale - 1, 0), (scale + 1, 1),
                  (0xFFFFFFFF, -1), ((-scale - 1) % (1 << 32), -2),
                  (0x80000000, -(1 << (31 - k))))
        for word, expected in vector:
            if arithmetic_shift_i32(word, k) != expected:
                raise AssertionError(f"window-k shift vector failed for k={k}")

    saturation = (0x007FFF00, 0x00800000, 0xFF800000, 0xFF7FFF00)
    expected_iq = ((32767, 32767), (32767, 32767),
                   (-32768, -32768), (-32768, -32768))
    saturated = model_register_words(saturation, saturation, (0, 0, 0, 0), 8, 1)
    if saturated.iq_i16 != expected_iq:
        raise AssertionError("int16 saturation vector failed")
    if (saturate_i16(32768), saturate_i16(-32769)) != (32767, -32768):
        raise AssertionError("int16 clamp edge vector failed")

    for decimation, expected_i in ((1, -1), (4, 0), (16, 0)):
        raw_i = (0xFFFFFF00,) + (0,) * (decimation - 1)
        zeros = (0,) * decimation
        result = model_register_words(raw_i, zeros, zeros, 8, decimation)
        if result.iq_i16 != ((expected_i, 0),):
            raise AssertionError(f"signed decimation vector failed for D={decimation}")

    for k in range(8, 13):
        for decimation in (1, 4, 16):
            result = model_register_words(
                (1 << k,) * decimation,
                ((-(1 << k)) % (1 << 32),) * decimation,
                (9,) * decimation,
                k,
                decimation,
            )
            if result.iq_i16 != ((1, -1),) or result.e4_decimated_u32 != (9,):
                raise AssertionError(
                    f"k/D cross-product vector failed for k={k}, D={decimation}"
                )

    e4_words = (0xFFFFFFFF,) * 4 + (0, 1, 2, 3)
    e4 = model_register_words((0,) * 8, (0,) * 8, e4_words, 8, 4)
    if e4.e4_decimated_u32 != (0xFFFFFFFF, 1):
        raise AssertionError("unsigned E4 accumulation/average vector failed")
    if (e4.e4_raw_count, e4.e4_raw_mean_u32,
            e4.e4_raw_min_u32, e4.e4_raw_max_u32) != (8, 2147483648, 0, 0xFFFFFFFF):
        raise AssertionError("RX_BEGIN raw E4 summary vector failed")

    stride = model_register_words((0,) * 10, (0,) * 10,
                                  tuple(range(10, 20)), 8, 1)
    if stride.e4_series_u32 != (10, 14, 18):
        raise AssertionError("phase-zero E4 stride vector failed")
    if len(stride.e4_series_u32) != (10 + 3) // 4:
        raise AssertionError("odd-length E4 series count failed")

    normalized = normalize_i16_to_complex((-32768, 32767), (32767, -32768))
    if normalized != (complex(-1.0, 32767 / 32768.0),
                      complex(32767 / 32768.0, -1.0)):
        raise AssertionError("host complex normalization vector failed")

    return [
        "source-arithmetic-fragments",
        "int32-word-reinterpretation",
        "arithmetic-right-shift-k8-through-k12",
        "int16-saturation-edges",
        "signed-decimation-D1-D4-D16",
        "window-k8-through-k12-by-decimation-D1-D4-D16-cross-product",
        "unsigned-E4-wide-average-and-RX_BEGIN-summary",
        "phase-zero-E4-stride-four-and-ceiling-count",
        "host-complex-code-normalization",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=ROOT / "research" / "iqest-register-model-001" / "conformance.json",
    )
    args = parser.parse_args()

    checks = run_fixed_vectors()
    receipt = {
        "schema": "sdr8266.iqest-register-model-conformance.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "claim_class": "OFFLINE_APPLICATION_ARITHMETIC_MODEL",
        "result": "PASS",
        "checks_passed": checks,
        "check_count": len(checks),
        "window_k_values": [8, 9, 10, 11, 12],
        "decimation_values": [1, 4, 16],
        "e4_output_stride": 4,
        "provenance": _provenance(),
        "limitations": [
            "This receipt tests an offline Python reference against fixed integer vectors and source-fragment checks; it is not target execution.",
            "Pinned Xtensa GCC compile-time assertions verify two's-complement int32 conversion, arithmetic right shift, and truncating signed division; the probe is compile-only, not target execution.",
            "Retained captures do not contain the raw I, Q, and E4 register words needed to replay this transform against observed producer inputs.",
            "The pinned ROM map identifies entry addresses but does not reveal IQ_EST producer implementation or E4 meaning.",
            "No ADC sample count, RF amplitude, calibrated frequency, power, or sample-rate claim follows.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps({"result": receipt["result"], "check_count": len(checks),
                      "output": str(args.output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
