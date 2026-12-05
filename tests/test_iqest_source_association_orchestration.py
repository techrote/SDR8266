from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import types
import time
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import iqest_source_association_capture as runner
from tools import flash_iqest_source_association_tx as txflash

EVIDENCE_ROOT = ROOT / "evidence/physical/iqest-source-association-001"


def _tx_info(version: str = "0.1.19") -> dict[str, object]:
    return {
        "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
        "version": version, "cpu_mhz": 80, "flash_bytes": 4 * 1024 * 1024,
        "radio": "off", "tx_window_ms": 0, "ask": 63, "apwr_code": 32,
        "capabilities": "fixed-ask-frame-profiles-0-1-2",
        "shutdown_checks_passed": True, "tone_gate_off_readback": True,
        "pbus_teardown_ok": True, "manual_mode_off_readback": True,
        "wifi_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }


def _runtime_preflight(source_version: str = "0.1.19") -> dict:
    def row(port: str, firmware: str, version: str, cpu_mhz: int,
            **extra: object) -> dict:
        info = {
            "chip": "ESP8266EX", "firmware": firmware, "version": version,
            "cpu_mhz": cpu_mhz, "flash_bytes": 4 * 1024 * 1024, "radio": "off",
        }
        info.update(extra)
        result = {"port_locator": port, "radio_off_verified": True,
                  "firmware_status": info}
        if firmware == "sdr8266-tx-fixed-2412":
            result["gate_response"] = (
                "TG 0 0 0 0" if version == "0.1.18" else "TG 0 0 0 0 63"
            )
        return result

    return {
        "schema": "sdr8266-iqest-source-association-preflight-v1",
        "result": "PASS", "created_utc": datetime.now(timezone.utc).isoformat(),
        "s3_endpoints_opened": False,
        "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
        "serial_ports_opened": ["COM21", "COM12", "COM24"],
        "devices_by_board": {
            "Board A": row("COM21", "sdr8266-rawburst", "0.1.3", 80),
            "Board B": row(
                "COM12", "sdr8266-tx-fixed-2412", source_version, 80,
                tx_window_ms=0, shutdown_checks_passed=True,
                tone_gate_off_readback=True, pbus_teardown_ok=True,
                manual_mode_off_readback=True, wifi_off_readback=True,
                tx_clock_disable_issued=True, tx_clock_readback=False,
            ),
            "Board C": row(
                "COM24", "sdr8266-rx-iqest", "0.2.1-rawreg", 160,
                rawreg_accept_ccount_supported=True,
            ),
        },
    }


_START_ACK = (
    "TX_STARTING mode=fixed-ask-frame frame_profile_id=0 frame_hex=55d301a5f5 "
    "bits=40 symbol_ms=30 ask_mark=32 ask_space=63 space_gate=on gate=ASK "
    "max_symbol_lateness_us=500 sdk_timer_gate_deadline_ms=1400 channel=1 "
    "center_mhz=2412 tone_k=0 apwr_code=32 analog_scale_return_code=32 "
    "measured_rf_power=false"
)
_FRAME_STOP = (
    "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
    "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
    "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
    "tx_mode=fixed-ask-frame frame_profile_id=0 previous_active=1 "
    "previous_gate_active=1 frame_bits_started=40 frame_symbol_updates=39 "
    "frame_max_symbol_lateness_us=0"
)
_ESTOP_STOP = (
    "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
    "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
    "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false"
)


class _FakeSource:
    def __init__(self) -> None:
        self.is_open = True
        self.active = False
        self.writes: list[bytes] = []
        self.close_count = 0

    def write(self, data: bytes) -> None:
        self.writes.append(data)
        if data.startswith(b"TX START"):
            self.active = True
        elif data == b"TX ESTOP\n":
            self.active = False

    def close(self) -> None:
        self.close_count += 1
        self.is_open = False


class _DeterministicHostClock:
    def __init__(self) -> None:
        self._now_ns = 10_000_000_000

    def perf_counter_ns(self) -> int:
        self._now_ns += 1_000_000
        return self._now_ns

    def monotonic(self) -> float:
        self._now_ns += 1_000_000
        return self._now_ns / 1_000_000_000


class IqestSourceAssociationOrchestrationTests(unittest.TestCase):
    def setUp(self) -> None:
        EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)

    def _make_rx_flash_receipt(self, directory: Path, *, include_path: bool,
                               build_path: str | None = None,
                               build_sha256: str | None = None) -> tuple[Path, Path, Path]:
        input_dir = directory / "inputs"
        output_dir = directory / "output"
        input_dir.mkdir()
        output_dir.mkdir()
        preflight_path = input_dir / "preflight.json"
        preflight_path.write_text(json.dumps({
            "schema": "sdr8266-e4-board-c-v2-identity-preflight-v1",
            "result": "PASS",
            "devices_by_board": {
                "Board C": {
                    "radio_off_verified": True,
                    "firmware_status": {
                        "firmware": "sdr8266-rawburst",
                        "version": "0.1.5",
                        "radio": "off",
                    },
                },
            },
        }), encoding="utf-8")
        flash = {
            "schema": "sdr8266-iqest-rawreg-flash-v1",
            "result": "PASS",
            "board": runner._RX_ALIAS,
            "port": "COM24",
            "chip": "ESP8266EX",
            "firmware_version": "0.2.1-rawreg",
            "cpu_mhz": 160,
            "flash_bytes": 4 * 1024 * 1024,
            "image_sha256": runner._RX_IMAGE_SHA256,
            "readback_sha256": runner._RX_IMAGE_SHA256,
            "readback_result": "PASS",
            "build_receipt_file": Path(runner._RX_BUILD_RECEIPT_PATH).name,
            "build_receipt_sha256": build_sha256 or runner._RX_BUILD_SHA256,
            "identity_preflight_file": preflight_path.name,
            "identity_preflight_sha256": hashlib.sha256(
                preflight_path.read_bytes()).hexdigest().upper(),
        }
        if include_path:
            flash["build_receipt_path"] = (
                build_path or runner._RX_BUILD_RECEIPT_PATH)
        flash_path = input_dir / "rx-flash.json"
        flash_path.write_text(json.dumps(flash), encoding="utf-8")
        return flash_path, output_dir, preflight_path

    def test_rx_flash_receipt_without_path_uses_only_the_pinned_build_path(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            flash_path, output_dir, _preflight_path = self._make_rx_flash_receipt(
                Path(temp), include_path=False)
            provenance = runner._load_rx_flash(flash_path, output_dir, "COM24")

            self.assertEqual(provenance["build_receipt_path"], runner._RX_BUILD_RECEIPT_PATH)
            self.assertEqual(provenance["build_receipt_file"],
                             Path(runner._RX_BUILD_RECEIPT_PATH).name)
            self.assertTrue((output_dir / flash_path.name).is_file())
            self.assertTrue((output_dir / "preflight.json").is_file())

    def test_rx_flash_receipt_rejects_a_conflicting_build_path(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            flash_path, output_dir, _preflight_path = self._make_rx_flash_receipt(
                Path(temp), include_path=True,
                build_path="evidence/build/tx-fixed-2412-0.1.19.json")

            with self.assertRaisesRegex(ValueError, "receiver build receipt path is invalid"):
                runner._load_rx_flash(flash_path, output_dir, "COM24")

    def test_rx_flash_receipt_rejects_a_build_hash_mismatch(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            flash_path, output_dir, _preflight_path = self._make_rx_flash_receipt(
                Path(temp), include_path=False, build_sha256="0" * 64)

            with self.assertRaisesRegex(ValueError, "does not bind the pinned Board C rawreg readback"):
                runner._load_rx_flash(flash_path, output_dir, "COM24")

    @unittest.skipUnless(
        sys.platform == "win32" and sys.version_info[:2] == (3, 12),
        "guards the pinned Windows Python 3.12 timing clock",
    )
    def test_python312_windows_perf_counter_resolution_supports_capture_gates(self) -> None:
        self.assertLess(time.get_clock_info("perf_counter").resolution, 0.001)

    @staticmethod
    def _session_diagnostic(manifest: dict) -> str:
        rows = manifest.get("rows")
        last_row = rows[-1] if isinstance(rows, list) and rows else None
        if isinstance(last_row, dict):
            last_row = {
                key: last_row.get(key)
                for key in (
                    "capture_id", "block_id", "block_kind", "slot", "capture_result",
                    "independent_replay_result", "capture_failure", "cleanup_errors",
                    "source_control_validation", "source_off_after_row",
                    "idle_board_off_after_row",
                )
            }
        else:
            last_row = None
        return json.dumps({
            "completed_captures": manifest.get("completed_captures"),
            "failure": manifest.get("failure"),
            "last_row": last_row,
        }, sort_keys=True, default=str)

    def _run_session(self, *, interrupt_active: bool = False,
                     fail_final_receiver_off: bool = False) -> tuple[dict, _FakeSource, list[bool], list[str]]:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            temp_path = Path(temp)
            preflight_path = temp_path / "preflight.json"
            preflight_path.write_text(json.dumps(_runtime_preflight()), encoding="utf-8")
            source_freeze_path = temp_path / "host-source-freeze.json"
            source_freeze_path.write_text(json.dumps({
                "schema": "sdr8266-iqest-source-association-host-freeze-v1",
                "result": "PASS", "source_commit": "1" * 40,
                "source_tree": "2" * 40,
            }), encoding="utf-8")
            source_freeze_sha256 = hashlib.sha256(source_freeze_path.read_bytes()).hexdigest().upper()
            source_freeze_validation = {
                "result": "PASS",
                "schema": "sdr8266-iqest-source-association-host-freeze-v1",
                "freeze_sha256": source_freeze_sha256,
                "source_commit": "1" * 40,
                "current_commit": "3" * 40,
                "current_tree": "4" * 40,
                "qualified_head_sha": "3" * 40,
                "qualified_head_verified": True,
                "plan_sha256": "D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD",
                "working_tree_clean": False,
                "source_worktree_clean": True,
            }
            source = _FakeSource()
            query_open_states: list[bool] = []
            source_states: list[str] = []
            capture_count = 0
            final_rx_calls = 0
            disarm_calls: list[str] = []
            replay_module = types.ModuleType("replay_iqest_raw_register_capture")

            def fake_replay(capture_path: Path, replay_path: Path) -> dict:
                replay_path.write_text(json.dumps({"result": "PASS"}), encoding="utf-8")
                return {"result": "PASS"}

            replay_module.replay_capture = fake_replay

            def fake_capture(**kwargs) -> dict:
                nonlocal capture_count
                capture_count += 1
                kwargs["before_capture"]()
                after_request = kwargs.get("after_capture_request")
                if after_request is not None:
                    after_request()
                begin_received_ns = runner.time.perf_counter_ns()
                slot = "on" if "slot=on" in kwargs["owned_source_label"] else "off"
                capture = {
                    "result": "PASS", "measurements": {
                        "capture_duration_s_from_cycles": 0.054624375,
                        "cycle_counter_u32": [100, 8740000],
                        "cycle_counter_cpu_mhz": 160,
                        "intervals_invalid": 0,
                        "cycle_interval_count": 63,
                        "capture_begin_received_monotonic_ns": begin_received_ns,
                        "command_accept_cycle_counter_u32": 1000,
                        "first_iq_cycle_counter_u32": 161000,
                        "command_accept_to_first_iq_cycles": 160000,
                        "command_accept_to_first_iq_s_from_cycles": 0.001,
                    },
                    "acquisition_integrity": "PASS",
                }
                capture_path = Path(str(kwargs["output_prefix"]) + ".capture.json")
                capture_path.write_text(json.dumps(capture, sort_keys=True) + "\n", encoding="utf-8")
                if interrupt_active and slot == "on":
                    raise KeyboardInterrupt
                return capture

            def fake_gate(ser: _FakeSource) -> str:
                query_open_states.append(ser.is_open)
                if ser.active:
                    return "TG 1 1 1 27000 32"
                return "TG 0 0 0 0 63"

            def fake_natural_stop(ser: _FakeSource, **_kwargs):
                ser.active = False
                return _FRAME_STOP, 1.4, 0.1

            def fake_receiver_off(_port: str) -> dict:
                nonlocal final_rx_calls
                final_rx_calls += 1
                if fail_final_receiver_off and final_rx_calls == 2:
                    return {"radio": "on", "version": "0.2.1-rawreg"}
                return {"radio": "off", "version": "0.2.1-rawreg"}

            def fake_read_line(_ser, _timeout: float, expected_prefix: str) -> str:
                if expected_prefix == "TX_ARMED ":
                    return runner._ARM_ACK
                if expected_prefix == "TX_STARTING ":
                    return _START_ACK
                if expected_prefix == "TX_STOPPED ":
                    return _ESTOP_STOP
                raise AssertionError(expected_prefix)

            idle_query_open_states: list[bool] = []

            def fake_idle(_port: str) -> dict:
                idle_query_open_states.append(source.is_open)
                return {"radio": "off", "version": "0.1.3"}

            with ExitStack() as stack:
                # Keep the synthetic schedule independent of Windows runner
                # preemption; the production timing gates remain unchanged.
                stack.enter_context(patch.object(runner, "time", _DeterministicHostClock()))
                stack.enter_context(patch.dict(sys.modules, {
                    "replay_iqest_raw_register_capture": replay_module,
                }))
                stack.enter_context(patch.object(runner, "verify_host_source_freeze",
                                                 return_value=source_freeze_validation))
                stack.enter_context(patch.object(runner, "validate_candidate"))
                stack.enter_context(patch.object(runner, "_connect", return_value=source))
                stack.enter_context(patch.object(runner, "_read_tx_info", side_effect=lambda _ser: _tx_info()))
                stack.enter_context(patch.object(runner, "_query_gate", side_effect=fake_gate))
                stack.enter_context(patch.object(runner, "_query_idle", side_effect=fake_idle))
                stack.enter_context(patch.object(runner, "_query_receiver_off", side_effect=fake_receiver_off))
                stack.enter_context(patch.object(runner, "_verify_runtime_flash_receipts",
                                                 return_value=({"file": "source", "sha256": "A" * 64},
                                                               {"file": "receiver", "sha256": "B" * 64})))
                stack.enter_context(patch.object(runner, "_rx_provenance_for_capture", return_value={}))
                stack.enter_context(patch.object(runner, "capture_rx", side_effect=fake_capture))
                stack.enter_context(patch.object(runner, "disarm_rx", side_effect=lambda p: disarm_calls.append(p)))
                stack.enter_context(patch.object(runner, "_select_ask_frame_tx_profile",
                                                 return_value={"start_command": b"TX START TEST\n",
                                                               "start_prefix": "TX_STARTING mode=fixed-ask-frame"}))
                stack.enter_context(patch.object(runner, "_read_line", side_effect=fake_read_line))
                stack.enter_context(patch.object(runner, "_read_e4_natural_stop", side_effect=fake_natural_stop))
                output_dir = temp_path / "session"
                manifest = runner.run_session(
                    board_a_port="COM21", board_b_port="COM12", board_c_port="COM24",
                    runtime_preflight_path=preflight_path,
                    source_flash_receipt_path=temp_path / "tx-flash.json",
                    receiver_flash_receipt_path=temp_path / "rx-flash.json",
                    source_freeze_path=source_freeze_path,
                    qualified_head_sha="3" * 40,
                    output_dir=output_dir,
                )
            self.assertEqual(manifest["host_source_freeze_sha256"], source_freeze_sha256)
            self.assertEqual((output_dir / "host-source-freeze.json").read_bytes(),
                             source_freeze_path.read_bytes())
            if source.close_count:
                source_states.append("closed")
            return manifest, source, query_open_states + idle_query_open_states, disarm_calls

    def test_source_freeze_failure_blocks_before_any_selected_port_validation(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            temp_path = Path(temp)
            output_dir = temp_path / "blocked-session"
            with patch.object(runner, "verify_host_source_freeze",
                              side_effect=ValueError("qualified head mismatch")), \
                    patch.object(runner, "validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "qualified head mismatch"):
                    runner.run_session(
                        board_a_port="COM21", board_b_port="COM12", board_c_port="COM24",
                        runtime_preflight_path=temp_path / "missing-preflight.json",
                        source_flash_receipt_path=temp_path / "missing-tx.json",
                        receiver_flash_receipt_path=temp_path / "missing-rx.json",
                        source_freeze_path=temp_path / "missing-freeze.json",
                        qualified_head_sha="f" * 40,
                        output_dir=output_dir,
                    )
            validate.assert_not_called()
            self.assertFalse(output_dir.exists())

    def test_full_schedule_starts_exactly_twelve_frames_and_keeps_source_open_through_postrun(self) -> None:
        manifest, source, open_states, disarm_calls = self._run_session()
        self.assertEqual(manifest["completed_captures"], 72,
                         self._session_diagnostic(manifest))
        self.assertIsNone(manifest["failure"], self._session_diagnostic(manifest))
        self.assertEqual(manifest["result"], "CAPTURE_COMPLETE_REQUIRES_OFFLINE_FINALIZATION_AND_RESTORATION")
        self.assertEqual(sum(write.startswith(b"TX START") for write in source.writes), 12)
        self.assertEqual(sum(write.startswith(b"TX ARM") for write in source.writes), 12)
        self.assertFalse(any(write == b"TX ESTOP\n" for write in source.writes))
        self.assertEqual(disarm_calls, [])
        self.assertEqual(manifest["runtime_postrun"]["Board B_radio_off"], True)
        self.assertTrue(all(open_states))
        self.assertEqual(source.close_count, 1)
        self.assertFalse(source.is_open)
        active_rows = [row for row in manifest["rows"] if row["slot"] == "on"]
        self.assertEqual(len(active_rows), 12)
        self.assertTrue(all(row["source_control_validation"]["result"] == "PASS"
                            for row in active_rows))

    def test_final_receiver_off_failure_prevents_complete_session_disposition(self) -> None:
        manifest, _source, _open_states, _disarm_calls = self._run_session(
            fail_final_receiver_off=True,
        )
        self.assertEqual(manifest["completed_captures"], 72,
                         self._session_diagnostic(manifest))
        self.assertIsNone(manifest["failure"], self._session_diagnostic(manifest))
        self.assertEqual(manifest["runtime_postrun"]["Board C_radio_off"], False)
        self.assertEqual(manifest["result"], "CAPTURE_INCOMPLETE")

    def test_keyboard_interrupt_estops_once_disarms_rx_and_preserves_interrupted_row(self) -> None:
        manifest, source, open_states, disarm_calls = self._run_session(interrupt_active=True)
        self.assertEqual(manifest["failure"]["type"], "KeyboardInterrupt")
        self.assertEqual(manifest["result"], "CAPTURE_INCOMPLETE")
        self.assertEqual(sum(write == b"TX ESTOP\n" for write in source.writes), 1)
        self.assertEqual(disarm_calls, ["COM24"])
        interrupted = manifest["interrupted_row"]
        self.assertEqual(interrupted["slot"], "on")
        self.assertTrue(any(name.endswith(".capture.json") for name in interrupted["existing_files"]))
        self.assertTrue(interrupted["source_control"]["operator_interrupted"])
        self.assertTrue(all(open_states))
        self.assertTrue(all(manifest["runtime_postrun"][f"Board {board}_radio_off"]
                            for board in "ABC"))
        self.assertEqual(source.close_count, 1)


class IqestSourceAssociationFlashSequenceTests(unittest.TestCase):
    def setUp(self) -> None:
        EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)

    def test_prewrite_safe_off_failure_does_not_probe_or_flash(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            temp_path = Path(temp)
            preflight_path = temp_path / "preflight.json"
            preflight_path.write_text(json.dumps(_runtime_preflight("0.1.18")), encoding="utf-8")
            receipt_path = temp_path / "flash.json"
            board_calls = 0
            esptool_calls: list[list[str]] = []

            def board_state(_port: str, **_query_context: str):
                nonlocal board_calls
                board_calls += 1
                if board_calls == 2:
                    raise RuntimeError("simulated prewrite safe-off failure")
                return _tx_info("0.1.18"), "TG 0 0 0 0 63", {}

            with patch.object(txflash, "validate_candidate"), \
                    patch.object(txflash, "_query_board_b", side_effect=board_state), \
                    patch.object(txflash, "_run", side_effect=lambda args: esptool_calls.append(args) or {"returncode": 0}), \
                    patch.object(txflash, "_probe_chip_identity") as probe:
                receipt = txflash.run_flash("install", preflight_path, receipt_path)

            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["failure"]["message"], "simulated prewrite safe-off failure")
            self.assertTrue(receipt_path.is_file())
            self.assertEqual(len(esptool_calls), 1)
            self.assertIn("image_info", esptool_calls[0])
            probe.assert_not_called()
            self.assertEqual(receipt["write_readback_result"], "NOT-RUN")

    def test_flash_success_orders_safe_off_rom_probe_write_full_readback_and_final_status(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            temp_path = Path(temp)
            preflight_path = temp_path / "preflight.json"
            preflight_path.write_text(json.dumps(_runtime_preflight("0.1.18")), encoding="utf-8")
            receipt_path = temp_path / "flash.json"
            image_bytes = txflash._TARGETS["install"]["image"].read_bytes()
            events: list[str] = []
            query_count = 0

            def board_state(_port: str, **_query_context: str):
                nonlocal query_count
                query_count += 1
                events.append(f"query-{query_count}")
                return (_tx_info("0.1.19" if query_count == 3 else "0.1.18"),
                        "TG 0 0 0 0 63", {})

            def esptool(args: list[str]) -> dict:
                if "image_info" in args:
                    events.append("image_info")
                elif "write_flash" in args:
                    events.append("write_flash")
                elif "read_flash" in args:
                    events.append("read_flash")
                    Path(args[-1]).write_bytes(image_bytes)
                return {"returncode": 0}

            def identity(_port: str):
                events.append("rom_probe")
                return "A" * 64, {"chip_family": "ESP8266EX", "device_identity_sha256": "A" * 64}

            original_load = txflash._load_target

            def load_target(action: str):
                events.append("load_image")
                return original_load(action)

            with patch.object(txflash, "validate_candidate", side_effect=lambda _p: events.append("candidate")), \
                    patch.object(txflash, "_query_board_b", side_effect=board_state), \
                    patch.object(txflash, "_load_target", side_effect=load_target), \
                    patch.object(txflash, "_run", side_effect=esptool), \
                    patch.object(txflash, "_probe_chip_identity", side_effect=identity):
                receipt = txflash.run_flash("install", preflight_path, receipt_path)

            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["write_readback_result"], "PASS")
            self.assertEqual(receipt["readback_sha256"], txflash._TARGETS["install"]["sha256"])
            self.assertEqual(events, [
                "candidate", "query-1", "load_image", "image_info", "query-2",
                "rom_probe", "write_flash", "read_flash", "query-3",
            ])

    def test_recovery_success_rechecks_rom_identity_before_exact_restore(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            temp_path = Path(temp)
            source_path = temp_path / "interrupted.json"
            source_path.write_text("{\"incomplete\":true}\n", encoding="utf-8")
            output_path = temp_path / "recovery.json"
            image_bytes = txflash._TARGETS["restore"]["image"].read_bytes()
            events: list[str] = []

            def identity(_port: str):
                events.append("rom_probe")
                return "A" * 64, {"chip_family": "ESP8266EX", "device_identity_sha256": "A" * 64}

            def esptool(args: list[str]) -> dict:
                if "image_info" in args:
                    events.append("image_info")
                elif "write_flash" in args:
                    events.append("write_flash")
                elif "read_flash" in args:
                    events.append("read_flash")
                    Path(args[-1]).write_bytes(image_bytes)
                return {"returncode": 0}

            def board_state(_port: str, **_query_context: str):
                events.append("final_off")
                return _tx_info("0.1.18"), "TG 0 0 0 0 63", {}

            original_load = txflash._load_target

            def load_target(action: str):
                events.append("load_restore_image")
                return original_load(action)

            with patch.object(txflash, "_load_recovery_source", return_value=(
                    {"device_identity_sha256": "A" * 64,
                     "preflight_file": "preflight.json",
                     "preflight_sha256": "C" * 64}, {}, "COM12")), \
                    patch.object(txflash, "validate_candidate", side_effect=lambda _p: events.append("candidate")), \
                    patch.object(txflash, "_probe_chip_identity", side_effect=identity), \
                    patch.object(txflash, "_load_target", side_effect=load_target), \
                    patch.object(txflash, "_run", side_effect=esptool), \
                    patch.object(txflash, "_query_board_b", side_effect=board_state):
                receipt = txflash.run_recovery(source_path, output_path)

            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["write_readback_result"], "PASS")
            self.assertTrue(receipt["radio_off_verified"])
            self.assertEqual(events, [
                "load_restore_image", "candidate", "rom_probe", "image_info",
                "rom_probe", "write_flash", "read_flash", "final_off",
            ])

    def test_rom_identity_change_during_recovery_prevents_restore_write(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
            temp_path = Path(temp)
            output_path = temp_path / "recovery.json"
            source_path = temp_path / "incomplete-install.json"
            source_path.write_text("{}", encoding="utf-8")
            with patch.object(txflash, "_load_recovery_source", return_value=(
                    {"device_identity_sha256": "A" * 64,
                     "preflight_file": "preflight.json",
                     "preflight_sha256": "C" * 64}, {}, "COM12")), \
                    patch.object(txflash, "validate_candidate"), \
                    patch.object(txflash, "_probe_chip_identity",
                                 return_value=("B" * 64, {"chip_family": "ESP8266EX"})), \
                    patch.object(txflash, "_run") as esptool:
                receipt = txflash.run_recovery(source_path, output_path)
            esptool.assert_not_called()
            saved = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertEqual(receipt["rom_identity_probe_result"], "FAIL")
            self.assertEqual(saved["write_readback_result"], "NOT-RUN")

    def test_recovery_port_validation_failure_and_interrupt_are_receipted(self) -> None:
        for label, failure, expected_result, expected_phase in (
            ("failed", RuntimeError("wrong CH340 mapping"), "BLOCKED", "FAIL"),
            ("interrupted", KeyboardInterrupt(), "INTERRUPTED", "INCONCLUSIVE"),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory(dir=EVIDENCE_ROOT) as temp:
                directory = Path(temp)
                source_path = directory / "source.json"
                source_path.write_text("{}", encoding="utf-8")
                output_path = directory / "recovery.json"
                source = {
                    "device_identity_sha256": "A" * 64,
                    "preflight_file": "preflight.json",
                    "preflight_sha256": "C" * 64,
                }
                with patch.object(txflash, "_load_recovery_source", return_value=(
                        source, {}, "COM12")), \
                        patch.object(txflash, "_load_target", return_value=(
                            {}, b"pinned-image", "D" * 64
                        )), \
                        patch.object(txflash, "validate_candidate", side_effect=failure), \
                        patch.object(txflash, "_probe_chip_identity") as probe, \
                        patch.object(txflash, "_run") as run_command:
                    receipt = txflash.run_recovery(source_path, output_path)

                saved = json.loads(output_path.read_text(encoding="utf-8"))
                self.assertEqual(receipt["result"], expected_result)
                self.assertEqual(saved["port_validation_result"], expected_phase)
                self.assertEqual(saved["write_readback_result"], "NOT-RUN")
                probe.assert_not_called()
                run_command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
