import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "specimens" / "s3-psram-probe" / "gdma-eof-progress" / "capture_gdma_eof_progress.py"
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_progress_capture", SCRIPT)
CAPTURE = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(CAPTURE)


def records_for(trial="nonfinal", observer_mode="observe"):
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
    event = {
        "type": "eof", "trial": trial,
        "event_descriptor_address": addresses[15],
        "raw_intr_status": "0x00000003", "masked_intr_status": "0x00000003",
        "in_state": f"0x{int(addresses[15], 16) & 0x3FFFF:06X}",
        "in_suc_eof_des_addr": addresses[15], "in_dscr": "0x00000000",
        "in_dscr_bf0": addresses[15], "in_dscr_bf1": addresses[14],
        "normal_eof": True, "abnormal_eof": False,
    }
    case = {
        "type": "case", "trial": trial, "observer_mode": observer_mode,
        "rx_descriptor_count": 16, "rx_descriptor_bytes": 3072,
        "bytes": 49152, "eof_index": expected, "final_index": 15,
        "trailing_descriptors_after_eof": 15 - expected,
        "radio_initialized": False,
    }
    result = {
        "type": "result", "trial": trial, "observer_mode": observer_mode,
        "data_match": True, "matching_bytes": 49152, "expected_bytes": 49152,
        "rx_done_count": 16, "rx_eof_count": 1, "rx_error_count": 0,
        "tx_eof_count": 1, "rx_owner_cpu_mask": 0xFFFF,
        "rx_engine_idle": True, "event_valid": True,
        "target_transfer_complete": True, "await_timeout": False,
        "rx_done_snapshot_count": 16 if observer_mode == "observe" else 0,
        "rx_done_snapshot_overflow": 0,
    }
    snapshots = []
    if observer_mode == "observe":
        for ordinal in range(1, 17):
            address_index = ordinal - 1
            snapshots.append({
                "type": "rx_done", "trial": trial, "observer_mode": observer_mode,
                "ordinal": ordinal,
                "raw_intr_status": "0x00000001", "masked_intr_status": "0x00000001",
                "in_state": f"0x{int(addresses[address_index], 16) & 0x3FFFF:06X}",
                "in_suc_eof_des_addr": "0x00000000", "in_dscr": "0x00000000",
                "in_dscr_bf0": addresses[address_index],
                "in_dscr_bf1": addresses[max(0, address_index - 1)],
            })
    complete = {"type": "complete", "trial": trial}
    return [*descriptors, case, event, *snapshots, result, complete]


class GdmaEofProgressCaptureTests(unittest.TestCase):
    def test_observer_on_records_ordered_callback_pointer_series(self):
        analyzed = CAPTURE.analyze_case("nonfinal", "observe", records_for())
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["transfer_result"], "PASS")
        self.assertEqual(analyzed["rx_done_observer_result"], "PASS")
        self.assertEqual(len(analyzed["rx_done_pointer_observations"]), 16)
        self.assertEqual(
            analyzed["rx_done_pointer_observations"][0]["pointer_to_known_descriptor_indices"]["in_dscr_bf0"],
            [0],
        )
        self.assertEqual(
            analyzed["rx_done_pointer_observations"][-1]["pointer_to_known_descriptor_indices"]["in_dscr_bf0"],
            [15],
        )

    def test_observer_off_control_has_no_pointer_reads_and_transfer_passes(self):
        analyzed = CAPTURE.analyze_case("final", "count", records_for("final", "count"))
        self.assertEqual(analyzed["result"], "PASS")
        self.assertEqual(analyzed["transfer_result"], "PASS")
        self.assertEqual(analyzed["rx_done_observer_result"], "PASS")
        self.assertEqual(analyzed["rx_done_pointer_observations"], [])

    def test_missing_observer_snapshot_is_inconclusive_without_relabeling_transfer(self):
        records = records_for("nonfinal", "observe")
        records = [record for record in records if not (
            record.get("type") == "rx_done" and record.get("ordinal") == 4
        )]
        analyzed = CAPTURE.analyze_case("nonfinal", "observe", records)
        self.assertEqual(analyzed["result"], "INCONCLUSIVE")
        self.assertEqual(analyzed["transfer_result"], "PASS")
        self.assertEqual(analyzed["rx_done_observer_result"], "INCONCLUSIVE")

    def test_command_rejection_is_not_a_trial(self):
        analyzed = CAPTURE.analyze_case("nonfinal", "observe", [
            {"type": "protocol_rejected", "trial": "nonfinal", "detail": "ERR unsupported_command"},
        ])
        self.assertEqual(analyzed["result"], "NOT-RUN")


if __name__ == "__main__":
    unittest.main()
