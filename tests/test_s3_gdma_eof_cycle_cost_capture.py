import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-cycle-cost" /
          "capture_gdma_eof_cost.py")
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_cycle_cost_capture", SCRIPT)
COST = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(COST)


def receipt_for(observer_mode="observe"):
    trial = "nonfinal"
    records = [
        {
            "type": "callback_cycles",
            "trial": trial,
            "observer_mode": observer_mode,
            "ordinal": ordinal,
            "cycles": 70 + ordinal if observer_mode == "observe" else 8 + ordinal,
            "counter": "esp_cpu_get_cycle_count",
            "interval": "callback-entry-to-after-observer",
        }
        for ordinal in range(1, 17)
    ]
    return {
        "result": "PASS",
        "runs": [{
            "result": "PASS",
            "transfer_result": "PASS",
            "trial": trial,
            "observer_mode": observer_mode,
            "completion": {
                "callback_cycle_sample_count": 16,
                "callback_cycle_overflow": 0,
            },
            "raw_probe_records": records,
        }],
    }


class GdmaEofCycleCostCaptureTests(unittest.TestCase):
    def test_complete_bounded_cycle_samples_are_attached_to_transfer_receipt(self):
        receipt = COST.validate_and_attach_cycle_measurements(receipt_for())
        run = receipt["runs"][0]
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(run["cycle_measurement_result"], "PASS")
        self.assertEqual(run["callback_cycle_measurement"]["sample_count"], 16)
        self.assertEqual(run["callback_cycle_measurement"]["minimum_cycles"], 71)
        self.assertEqual(run["callback_cycle_measurement"]["maximum_cycles"], 86)

    def test_count_only_arm_still_requires_the_same_cycle_measurement(self):
        receipt = COST.validate_and_attach_cycle_measurements(receipt_for("count"))
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["runs"][0]["callback_cycle_measurement"]["sample_count"], 16)

    def test_missing_cycle_sample_does_not_relabel_transfer_integrity(self):
        receipt = receipt_for()
        receipt["runs"][0]["raw_probe_records"].pop()
        checked = COST.validate_and_attach_cycle_measurements(receipt)
        run = checked["runs"][0]
        self.assertEqual(checked["result"], "INCONCLUSIVE")
        self.assertEqual(run["result"], "INCONCLUSIVE")
        self.assertEqual(run["transfer_result"], "PASS")

    def test_duplicate_cycle_ordinal_is_rejected(self):
        receipt = receipt_for()
        record = dict(receipt["runs"][0]["raw_probe_records"][0])
        receipt["runs"][0]["raw_probe_records"].append(record)
        checked = COST.validate_and_attach_cycle_measurements(receipt)
        self.assertEqual(checked["runs"][0]["cycle_measurement_result"], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
