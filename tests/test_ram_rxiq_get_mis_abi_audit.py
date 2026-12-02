from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import audit_ram_rxiq_get_mis_abi as audit  # noqa: E402


FIXTURE_PATH = ROOT / "tests" / "fixtures" / "ram_rxiq_get_mis_abi_190703.json"


class RamRxiqGetMisAbiAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def evaluate(self, *, rx_source: str = "void capture() {}",
                 symbol_table: str | None = None,
                 relocations: str | None = None,
                 disassembly: str | None = None) -> dict:
        return audit.evaluate_disassembly(
            self.fixture["symbol_table"] if symbol_table is None else symbol_table,
            self.fixture["relocations"] if relocations is None else relocations,
            self.fixture["disassembly"] if disassembly is None else disassembly,
            rx_source,
        )

    def test_pinned_fixture_proves_static_abi_shape_and_call_chain(self) -> None:
        result = self.evaluate()
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["static_disassembly_checks"], "PASS")
        self.assertEqual(result["call_path"]["table_slot_18_install"], "PASS")
        self.assertIn("unconditional inside ram_rfcal_rxiq",
                      result["call_path"]["slot_67_call_gate"])
        self.assertEqual(
            result["call_path"]["static_loop_counts"][
                "slot_18_calls_if_entire_conditional_path_runs"], 40)
        self.assertEqual(
            result["call_path"]["static_loop_counts"][
                "set_rx_gain_cal_iq_calls_ram_rfcal_rxiq_if_entry_gate_passes"], 20)
        self.assertEqual(
            result["call_path"]["baseband_initialization_to_gated_rx_calibration_path"],
            "PASS")
        self.assertEqual(result["call_path"]["normal_path_reachability"], "INCONCLUSIVE")
        self.assertEqual(result["callback_abi_shape"]["stack_arguments_observed"], 1)
        self.assertEqual(result["callback_abi_shape"]["output_semantics"], "INCONCLUSIVE")

    def test_argument_trace_maps_static_flow_but_refuses_runtime_claims(self) -> None:
        result = self.evaluate()
        trace = result["call_argument_trace"]
        self.assertEqual(trace["result"], "INCONCLUSIVE")
        self.assertEqual(trace["static_register_and_stack_mapping"], "PASS")
        self.assertEqual(trace["exact_runtime_argument_values"], "INCONCLUSIVE")
        self.assertEqual(trace["entry_gate_values"], "INCONCLUSIVE")
        self.assertEqual(trace["firmware_call_recommendation"], "PROHIBITED")
        self.assertEqual(
            trace["set_rx_gain_testchip_50_to_set_rx_gain_cal_iq"][
                "register_arguments"]["a2"], "0 (literal)")
        self.assertEqual(
            trace["set_rx_gain_testchip_50_to_set_rx_gain_cal_iq"][
                "register_arguments"]["a6"],
            "u8(set_rx_gain_testchip_50 entry stack argument 8)")
        self.assertEqual(
            trace["slot_67_wrapper_to_slot_18_callback"][
                "register_arguments"]["a2"],
            "wrapper entry a2 (13 in this call path)")
        self.assertEqual(
            trace["slot_67_wrapper_to_slot_18_callback"][
                "callback_a2_minus_two_register"],
            "11 (static arithmetic from callback a2=13; meaning unknown)")
        self.assertEqual(trace["rawburst_data_provenance"], "NOT-ESTABLISHED")

    def test_changed_static_callback_argument_fails_closed(self) -> None:
        changed = self.fixture["disassembly"].replace(
            "30b: movi.n a2, 13", "30b: movi.n a2, 12")
        with self.assertRaisesRegex(audit.AuditError, "first argument constant"):
            self.evaluate(disassembly=changed)

    def test_changed_dynamic_entry_gate_fails_closed(self) -> None:
        changed = self.fixture["disassembly"].replace(
            "8a3: bbsi a9, 16, 8bf", "8a3: bbsi a9, 16, 8c0")
        with self.assertRaisesRegex(audit.AuditError, "config bit-16 skip gate"):
            self.evaluate(disassembly=changed)

    def test_changed_archive_symbol_layout_fails_closed(self) -> None:
        changed = self.fixture["symbol_table"].replace(
            "000001ca ram_rxiq_get_mis", "000001cb ram_rxiq_get_mis")
        with self.assertRaisesRegex(audit.AuditError, "offset/size changed"):
            self.evaluate(symbol_table=changed)

    def test_missing_slot_install_fails(self) -> None:
        changed = self.fixture["disassembly"].replace(
            "3bc2: s32i a13, a2, 72", "3bc2: s32i a13, a2, 68")
        with self.assertRaisesRegex(audit.AuditError, "table slot 18"):
            self.evaluate(disassembly=changed)

    def test_missing_outer_loop_back_edge_fails(self) -> None:
        changed = self.fixture["disassembly"].replace(
            "39f: j 30b", "39f: j 30c")
        with self.assertRaisesRegex(audit.AuditError, "calibration loop back-edge"):
            self.evaluate(disassembly=changed)

    def test_direct_application_callback_call_fails(self) -> None:
        with self.assertRaisesRegex(audit.AuditError, "direct callback invocation"):
            self.evaluate(rx_source="void capture() { ram_rxiq_get_mis(1); }")

    def test_archive_hash_mismatch_is_rejected_before_objdump(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            archive = Path(temp_dir) / audit.EXPECTED_VARIANT / "libphy.a"
            archive.parent.mkdir()
            archive.write_bytes(b"not the pinned SDK archive")
            nonexistent_objdump = Path(temp_dir) / "missing-objdump.exe"
            with self.assertRaisesRegex(audit.AuditError, "SHA-256 mismatch"):
                audit.audit_archive(archive, nonexistent_objdump)


if __name__ == "__main__":
    unittest.main()
