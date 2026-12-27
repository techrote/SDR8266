import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-probe" / "capture_gdma_eof_probe.py"
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_capture", SCRIPT)
CAPTURE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(CAPTURE)


def descriptor(index, address, next_address):
    return {
        "type": "descriptor", "trial": "nonfinal", "role": "rx", "index": index,
        "descriptor_address": address, "control_word": "0x00000120",
        "buffer_address": f"0x3FC900{index * 32:02X}", "next_address": next_address,
    }


def records_for(trial="nonfinal", pointer_override=None):
    eof_index = 2 if trial == "final" else 1
    addresses = ["0x3FCE1000", "0x3FCE1010", "0x3FCE1020"]
    nexts = ["0x3FCE1010", "0x3FCE1020", "0x00000000"]
    descriptors = [descriptor(i, addresses[i], nexts[i]) for i in range(3)]
    for item in descriptors:
        item["trial"] = trial
    expected = addresses[eof_index] if pointer_override is None else pointer_override
    event = {
        "type": "eof", "trial": trial, "event_descriptor_address": expected,
        "raw_intr_status": "0x00000003", "masked_intr_status": "0x00000003",
        "in_state": f"0x{int(expected, 16) & 0x3FFFF:06X}",
        "in_suc_eof_des_addr": expected, "in_dscr": "0x00000000",
        "in_dscr_bf0": expected, "in_dscr_bf1": addresses[max(0, eof_index - 1)],
        "normal_eof": True, "abnormal_eof": False,
    }
    case = {
        "type": "case", "trial": trial, "rx_descriptor_count": 3, "bytes": 96,
        "eof_index": eof_index, "final_index": 2, "radio_initialized": False,
    }
    result = {
        "type": "result", "trial": trial, "data_match": True, "rx_done_count": 3,
        "rx_eof_count": 1, "rx_error_count": 0, "tx_eof_count": 1,
        "rx_owner_cpu_mask": 7, "event_valid": True, "matching_bytes": 96,
        "expected_bytes": 96, "rx_engine_idle": True, "target_transfer_complete": True,
    }
    complete = {"type": "complete", "trial": trial}
    return [*descriptors, case, event, result, complete]


class GdmaEofCaptureTests(unittest.TestCase):
    def test_nonfinal_event_is_matched_to_middle_descriptor_with_following_link(self):
        analyzed = CAPTURE.analyze_case("nonfinal", records_for("nonfinal"))
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["expected_eof_descriptor_index"], 1)
        self.assertTrue(analyzed["link_shape_ok"])
        self.assertEqual(analyzed["pointer_to_known_descriptor_indices"]["event_descriptor_address"], [1])

    def test_final_event_is_matched_to_terminal_descriptor(self):
        analyzed = CAPTURE.analyze_case("final", records_for("final"))
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["expected_eof_descriptor_index"], 2)
        self.assertEqual(analyzed["final_descriptor_next_address"], "0x00000000")

    def test_pointer_association_mismatch_is_preserved_as_measurement(self):
        analyzed = CAPTURE.analyze_case(
            "nonfinal", records_for("nonfinal", pointer_override="0x3FCE1020"))
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["transfer_result"], "PASS")
        self.assertEqual(analyzed["eof_association_result"], "MISMATCH")
        self.assertFalse(analyzed["event_descriptor_matches_expected"])
        self.assertEqual(analyzed["pointer_to_known_descriptor_indices"]["event_descriptor_address"], [2])

    def test_transfer_integrity_failure_remains_a_failure(self):
        records = records_for("final")
        next(item for item in records if item["type"] == "result")["data_match"] = False
        analyzed = CAPTURE.analyze_case("final", records)
        self.assertEqual(analyzed["result"], "FAIL")
        self.assertEqual(analyzed["transfer_result"], "FAIL")
        self.assertEqual(analyzed["eof_association_result"], "MATCH")

    def test_bad_nonfinal_link_shape_is_preserved_as_failure(self):
        records = records_for("nonfinal")
        records[1]["next_address"] = "0x00000000"
        analyzed = CAPTURE.analyze_case("nonfinal", records)
        self.assertEqual(analyzed["result"], "FAIL")
        self.assertFalse(analyzed["link_shape_ok"])

    def test_partial_transfer_output_is_preserved_as_inconclusive(self):
        analyzed = CAPTURE.analyze_case("final", [
            {"type": "descriptor", "trial": "final", "role": "rx", "index": 0,
             "descriptor_address": "0x3FCE1000", "control_word": "0x0",
             "buffer_address": "0x3FC90000", "next_address": "0x3FCE1010"},
            {"type": "host_timeout", "trial": "final", "detail": "synthetic timeout"},
        ])
        self.assertEqual(analyzed["result"], "INCONCLUSIVE")
        self.assertTrue(analyzed["host_timeout_observed"])
        self.assertEqual(len(analyzed["raw_probe_records"]), 2)

    def test_v010_three_done_callback_gate_is_inconclusive_not_a_transfer_failure(self):
        records = records_for("nonfinal")
        records.remove(next(item for item in records if item["type"] == "eof"))
        records.remove(next(item for item in records if item["type"] == "result"))
        records.insert(-1, {
            "type": "timeout", "trial": "nonfinal",
            "rx_done_count": 1, "rx_eof_count": 1, "tx_eof_count": 1,
        })
        analyzed = CAPTURE.analyze_case("nonfinal", records)
        self.assertEqual(analyzed["result"], "INCONCLUSIVE")
        self.assertIn("did not establish a hardware transfer timeout", analyzed["interpretation_scope"])


if __name__ == "__main__":
    unittest.main()
