import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.compute_bench import parse_bench_result


def valid_result():
    return {
        "type": "dspbench",
        "firmware": "sdr8266-foundation",
        "version": "0.1.3",
        "radio": "off",
        "cpu_mhz": 80,
        "trials": 7,
        "repetitions": 8,
        "samples": 256,
        "taps": 17,
        "float_cycles_min": 10_000,
        "float_cycles_median": 12_000,
        "float_cycles_max": 14_000,
        "q15_cycles_min": 500,
        "q15_cycles_median": 700,
        "q15_cycles_max": 900,
        "error_rms_micro_lsb": 600_000,
        "error_peak_micro_lsb": 1_000_000,
        "numeric_match": True,
        "float_scratch_bytes": 2176,
        "q15_scratch_bytes": 1056,
        "heap_free_start": 40_000,
        "heap_free_end": 40_000,
    }


class ComputeBenchTests(unittest.TestCase):
    def test_valid_firmware_line_is_parsed(self):
        parsed = parse_bench_result((json.dumps(valid_result()) + "\r\n").encode())
        self.assertEqual(parsed["samples"], 256)
        self.assertEqual(parsed["q15_cycles_median"], 700)

    def test_wrong_radio_state_fails_closed(self):
        result = valid_result()
        result["radio"] = "on"
        with self.assertRaisesRegex(ValueError, "radio state"):
            parse_bench_result(json.dumps(result))

    def test_wrong_specimen_version_is_rejected(self):
        result = valid_result()
        result["version"] = "0.1.2"
        with self.assertRaisesRegex(ValueError, "0.1.3"):
            parse_bench_result(json.dumps(result))

    def test_inconsistent_cycle_distribution_is_rejected(self):
        result = valid_result()
        result["q15_cycles_median"] = result["q15_cycles_max"] + 1
        with self.assertRaisesRegex(ValueError, "cycle distribution"):
            parse_bench_result(json.dumps(result))

    def test_boolean_cannot_masquerade_as_integer(self):
        result = valid_result()
        result["float_cycles_median"] = True
        with self.assertRaisesRegex(ValueError, "nonnegative integer"):
            parse_bench_result(json.dumps(result))


if __name__ == "__main__":
    unittest.main()
