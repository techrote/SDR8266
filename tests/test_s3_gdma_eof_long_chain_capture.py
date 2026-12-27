import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-long-chain" / "capture_gdma_eof_long_chain.py"
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_long_chain_capture", SCRIPT)
CAPTURE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(CAPTURE)


def records_for(trial="nonfinal"):
    addresses = [f"0x{0x3FCE1000 + index * 12:08X}" for index in range(16)]
    expected = 15 if trial == "final" else 1
    descriptors = [
        {
            "type": "descriptor", "trial": trial, "role": "rx", "index": index,
            "descriptor_address": addresses[index], "control_word": "0x00000C00",
            "buffer_address": f"0x{0x3FC90000 + index * 3072:08X}",
            "next_address": addresses[index + 1] if index < 15 else "0x00000000",
        }
        for index in range(16)
    ]
    prior = addresses[expected - 1] if expected else "0x00000000"
    event = {
        "type": "eof", "trial": trial,
        "event_descriptor_address": addresses[expected],
        "raw_intr_status": "0x00000003", "masked_intr_status": "0x00000003",
        "in_state": f"0x{int(addresses[expected], 16) & 0x3FFFF:06X}",
        "in_suc_eof_des_addr": addresses[expected], "in_dscr": "0x00000000",
        "in_dscr_bf0": addresses[expected], "in_dscr_bf1": prior,
        "normal_eof": True, "abnormal_eof": False,
    }
    case = {
        "type": "case", "trial": trial, "rx_descriptor_count": 16,
        "rx_descriptor_bytes": 3072, "bytes": 49152,
        "eof_index": expected, "final_index": 15,
        "trailing_descriptors_after_eof": 15 - expected,
        "radio_initialized": False,
    }
    result = {
        "type": "result", "trial": trial, "data_match": True,
        "matching_bytes": 49152, "expected_bytes": 49152,
        "rx_done_count": 16, "rx_eof_count": 1, "rx_error_count": 0,
        "tx_eof_count": 1, "rx_owner_cpu_mask": (1 << 16) - 1,
        "rx_engine_idle": True, "event_valid": True,
        "target_transfer_complete": True,
    }
    return [*descriptors, case, event, result, {"type": "complete", "trial": trial}]


class GdmaLongChainCaptureTests(unittest.TestCase):
    def test_nonfinal_eof_transfer_and_expected_pointer_associations_pass(self):
        analyzed = CAPTURE.analyze_case("nonfinal", records_for("nonfinal"))
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["expected_eof_descriptor_index"], 1)
        self.assertEqual(analyzed["pointer_to_known_descriptor_indices"]["event_descriptor_address"], [1])
        self.assertTrue(analyzed["event_descriptor_matches_expected"])
        self.assertTrue(analyzed["suc_eof_register_matches_expected"])

    def test_terminal_eof_transfer_passes(self):
        analyzed = CAPTURE.analyze_case("final", records_for("final"))
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["expected_eof_descriptor_index"], 15)
        self.assertEqual(analyzed["pointer_to_known_descriptor_indices"]["event_descriptor_address"], [15])

    def test_pointer_association_is_measurement_not_transfer_integrity(self):
        records = records_for("nonfinal")
        event = next(record for record in records if record["type"] == "eof")
        event["event_descriptor_address"] = "0x3FCE10B4"
        event["in_suc_eof_des_addr"] = "0x3FCE10B4"
        analyzed = CAPTURE.analyze_case("nonfinal", records)
        self.assertEqual(analyzed["transfer_result"], "PASS")
        self.assertFalse(analyzed["event_descriptor_matches_expected"])
        self.assertFalse(analyzed["suc_eof_register_matches_expected"])

    def test_payload_failure_is_a_transfer_failure(self):
        records = records_for("final")
        next(record for record in records if record["type"] == "result")["data_match"] = False
        analyzed = CAPTURE.analyze_case("final", records)
        self.assertEqual(analyzed["transfer_result"], "FAIL")

    def test_command_rejection_is_not_a_physical_trial(self):
        analyzed = CAPTURE.analyze_case("nonfinal", [
            {"type": "protocol_rejected", "trial": "nonfinal", "detail": "ERR unsupported_command"},
        ])
        self.assertEqual(analyzed["result"], "NOT-RUN")
        self.assertIn("rejected the trial command", analyzed["reason"])


if __name__ == "__main__":
    unittest.main()
