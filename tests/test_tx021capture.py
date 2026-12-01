from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import tx021capture as tx021  # noqa: E402
from sdr8266.rawburst018 import _expected_prefill_crc32  # noqa: E402
from sdr8266.rawburst_gates import MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US  # noqa: E402


FINGERPRINT_A = "A" * 64
FINGERPRINT_B = "B" * 64


def _info(radio: str = "off") -> dict[str, object]:
    return {
        "type": "info",
        "firmware": tx021.TX021_FIRMWARE,
        "version": tx021.TX021_VERSION,
        "protocol": 1,
        "chip": "ESP8266EX",
        "capabilities": "fixed-toneburst,rawburst-window,fixed-ook-frame",
        "tx_pll_offset_supported": True,
        "tx_pll_offset_max_units": 12,
        "tx_pll_offset_units": 0,
        "tx_pll_offset_center_restore_issued": False,
        "cpu_mhz": 80,
        "flash_bytes": 4_194_304,
        "heap_free": 20_000,
        "radio": radio,
        "channel": 0 if radio == "off" else 1,
        "center_mhz": 0 if radio == "off" else 2412,
        "tx_window_ms": 0,
        "ask": 63,
        "apwr_code": 32,
        "shutdown_checks_passed": radio == "off",
        "tone_gate_off_readback": radio == "off",
        "pbus_teardown_ok": radio == "off",
        "manual_mode_off_readback": radio == "off",
        "wifi_off_readback": radio == "off",
        "wifi_force_sleep_call_ok": radio == "off",
        "tx_clock_disable_issued": True,
        "tx_clock_readback_available": False,
        "last_arm_tone_register_readback_valid": False,
        "last_arm_tone_register_readback": "0x00000000",
        "last_arm_tone_gate_off_readback": False,
        "tx_clock_readback": False,
    }


class FakeSerial:
    def __init__(self, *, gate_line: str = "TG 0 0 0 0 63\n",
                 bad_arm: bool = False, initial_radio: str = "off",
                 bad_info_snapshot: bool = False) -> None:
        self.lines: list[bytes] = []
        self.writes: list[bytes] = []
        self.gate_line = gate_line.encode("ascii")
        self.bad_arm = bad_arm
        self.initial_radio = initial_radio
        self.bad_info_snapshot = bad_info_snapshot
        self.info_count = 0
        self.armed = False
        self.active = False
        self.closed = False

    def __enter__(self) -> "FakeSerial":
        return self

    def __exit__(self, *_args: object) -> None:
        self.closed = True

    def reset_input_buffer(self) -> None:
        self.lines.clear()

    def write(self, payload: bytes) -> int:
        self.writes.append(payload)
        if payload == b"INFO\n":
            radio = (self.initial_radio if self.info_count == 0 else
                     "tx" if self.active else "armed" if self.armed else "off")
            self.info_count += 1
            info = _info(radio)
            if radio == "armed":
                info["last_arm_tone_register_readback_valid"] = True
                info["last_arm_tone_register_readback"] = (
                    "0x00040000" if self.bad_info_snapshot else "0x00000000")
                info["last_arm_tone_gate_off_readback"] = not self.bad_info_snapshot
            self.lines.append((json.dumps(info) + "\n").encode("utf-8"))
        elif payload == tx021.TX021_ARM_COMMAND:
            self.armed = True
            gate_bit = 1 if self.bad_arm else 0
            self.lines.append((
                "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                "arm_ms=5000 radio=armed tx_clock_disable_issued=1 "
                "tx_clock_readback_available=false arm_tone_register_readback=0x"
                f"{tx021.TONE_GATE_MASK if gate_bit else 0:08X} "
                f"arm_tone_gate_off_readback={0 if gate_bit else 1}\n"
            ).encode("ascii"))
        elif payload == tx021.TX021_GATE_COMMAND:
            self.lines.append(self.gate_line)
        elif payload == tx021.TX021_START_COMMAND:
            self.armed = False
            self.active = True
            self.lines.append((
                "TX_STARTING mode=rawburst-window pulse_ms=30 "
                "sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 "
                "ask=63 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\n"
            ).encode("ascii"))
        elif payload == tx021.TX021_ESTOP_COMMAND:
            self.armed = False
            self.active = False
            self.lines.append((
                "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                "previous_active=0 previous_gate_active=0\n"
            ).encode("ascii"))
        return len(payload)

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""

    def flush(self) -> None:
        pass


class FakeRawburstReceiver(FakeSerial):
    def __init__(self) -> None:
        super().__init__()
        self.prepared: tuple[str, int, str] | None = None

    def write(self, payload: bytes) -> int:
        self.writes.append(payload)
        if payload.startswith(b"RAW32 PREPARE "):
            fields = payload.decode("ascii").strip().split()
            _, _, count_text, prefill, nonce = fields
            sequence = 7
            crc = _expected_prefill_crc32(prefill, int(count_text), sequence)
            self.prepared = (prefill, sequence, nonce)
            self.lines.append((
                f"RAW32READY seq={sequence} nonce={nonce} count={count_text} "
                f"prefill={prefill} crc32={crc:08X} lease_ms=1500 "
                "prefill_words=2048 prefill_mismatches=0\n"
            ).encode("ascii"))
        elif payload.startswith(b"RAW32 GO "):
            fields = payload.decode("ascii").strip().split()
            prefill, sequence, nonce = self.prepared or ("", 0, "")
            self.lines.append((
                f"RAW32END seq={sequence} nonce={nonce} changed=2048 outside=0 guard=0 "
                f"radio_off=1 prefill={prefill} prefill_words=2048 "
                f"prefill_mismatches=0 prefill_crc32="
                f"{_expected_prefill_crc32(prefill, 2048, sequence):08X}\n"
            ).encode("ascii"))
        return len(payload)


class TX021PeerTests(unittest.TestCase):
    def test_arm_only_verifies_ack_live_gate_then_estops_without_start(self) -> None:
        fake = FakeSerial()
        peer = tx021.TX021Peer(fake)  # type: ignore[arg-type]
        peer.preflight()
        arm = peer.arm_only()
        gate = peer.verify_capture_gate()
        stopped = peer.finish()

        self.assertTrue(arm["arm_tone_gate_off_readback"])
        self.assertFalse(arm["tx_start_command_sent"])
        self.assertEqual(gate["response"], "TG 0 0 0 0 63")
        self.assertTrue(stopped["radio_off_verified"])
        self.assertNotIn(tx021.TX021_START_COMMAND, fake.writes)
        self.assertEqual(fake.writes.count(tx021.TX021_ARM_COMMAND), 1)

    def test_arm_only_requires_fresh_info_snapshot_to_match_ack(self) -> None:
        fake = FakeSerial(bad_info_snapshot=True)
        peer = tx021.TX021Peer(fake)  # type: ignore[arg-type]
        peer.preflight()
        with self.assertRaisesRegex(RuntimeError, "did not match"):
            peer.arm_only()
        self.assertTrue(peer.arm_verified)
        self.assertFalse(peer.arm_info_crosscheck)
        self.assertNotIn(tx021.TX021_START_COMMAND, fake.writes)

    def test_bounded_active_requires_the_fixed_30ms_profile_and_live_gate(self) -> None:
        fake = FakeSerial(gate_line="TG 1 1 0 12000 63\n")
        peer = tx021.TX021Peer(fake)  # type: ignore[arg-type]
        peer.preflight()
        started = peer.bounded_active_start()
        gate = peer.verify_capture_gate()

        self.assertEqual(started["bounded_pulse_ms"], 30)
        self.assertEqual(started["independent_sdk_hard_deadline_ms"], 100)
        self.assertTrue(gate["gate"])
        self.assertEqual(fake.writes.count(tx021.TX021_START_COMMAND), 1)

    def test_arm_ack_with_gate_bit_set_fails_closed(self) -> None:
        fake = FakeSerial(bad_arm=True)
        peer = tx021.TX021Peer(fake)  # type: ignore[arg-type]
        peer.preflight()
        with self.assertRaisesRegex(RuntimeError, "readback gate"):
            peer.arm_only()
        self.assertNotIn(tx021.TX021_START_COMMAND, fake.writes)

    def test_arm_only_gate_query_rejects_high_live_gate(self) -> None:
        fake = FakeSerial(gate_line="TG 1 1 0 9000 63\n")
        peer = tx021.TX021Peer(fake)  # type: ignore[arg-type]
        peer.preflight()
        with self.assertRaisesRegex(RuntimeError, "arm-only control"):
            peer.arm_only()
        self.assertNotIn(tx021.TX021_START_COMMAND, fake.writes)

    def test_gate_admission_rejects_expired_lease_before_query(self) -> None:
        fake = FakeSerial()
        peer = tx021.TX021Peer(fake)  # type: ignore[arg-type]
        peer.arm_verified = True
        peer.arm_host_started_ns = 0
        with self.assertRaisesRegex(TimeoutError, "lease"):
            peer.verify_capture_gate()
        self.assertNotIn(tx021.TX021_GATE_COMMAND, fake.writes)

    def test_gate_query_rtt_is_subtracted_before_post_go_admission(self) -> None:
        fake = FakeSerial(gate_line="TG 1 1 0 30000 63\n")
        peer = tx021.TX021Peer(fake)  # type: ignore[arg-type]
        peer.preflight()
        peer.bounded_active_start()
        with patch.object(tx021.time, "perf_counter_ns",
                          side_effect=(1_000_000, 5_461_000)):
            gate = peer.verify_capture_gate()
        self.assertEqual(gate["query_rtt_us"], 4461)
        self.assertEqual(gate["remaining_us_lower_bound_at_host_reply"], 25539)
        go_wire_us = 2600
        host_reply_to_go_write_us = 150
        remaining_after_go = (
            gate["remaining_us_lower_bound_at_host_reply"]
            - host_reply_to_go_write_us - go_wire_us)
        self.assertGreaterEqual(
            remaining_after_go, MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US)

    def test_adapter_refuses_raw32_go_after_arm_ack_bound(self) -> None:
        source = FakeSerial()
        peer = tx021.TX021Peer(source)  # type: ignore[arg-type]
        peer.arm_ack_received_monotonic_ns = 0

        class Adapter:
            writes: list[bytes] = []

            def write(self, data: bytes) -> int:
                self.writes.append(data)
                return len(data)

        adapter = Adapter()
        wrapped = tx021._TX021PreparedReceiver(
            adapter, peer, enforce_arm_lease=False, enforce_ack_to_go=True)  # type: ignore[arg-type]
        with self.assertRaisesRegex(TimeoutError, "ARM-ACK-to-GO"):
            wrapped.write(b"RAW32 2048\n")
        self.assertEqual(adapter.writes, [])


class TX021RunnerTests(unittest.TestCase):
    def _run_with_capture_stub(self, condition: str, restoration_hook=None):
        source = FakeSerial(
            gate_line=("TG 1 1 0 30000 63\n" if condition == "bounded-active"
                       else "TG 0 0 0 0 63\n"))
        receiver = FakeRawburstReceiver()
        serials = {"COM24": source, "COM12": receiver}

        class Context:
            def __init__(self, fake):
                self.fake = fake

            def __enter__(self):
                return self.fake

            def __exit__(self, *_args):
                self.fake.closed = True

        def connect(port, *_args, **_kwargs):
            return Context(serials[port])

        def capture(prepared_receiver, _output, **kwargs):
            ready = kwargs["receiver_prepare"]()
            source_control = {"receiver_prepare": ready}
            source_start = kwargs.get("source_start")
            if source_start is not None:
                source_control["start"] = source_start()
                guard_callback = kwargs.get("source_capture_guard")
                if guard_callback is not None:
                    gate = guard_callback()
                    source_control["capture_gate_check"] = gate
                    go_write_ns = tx021.time.perf_counter_ns()
                    host_delay_us = max(0, (go_write_ns - gate["_host_reply_monotonic_ns"] + 999) // 1000)
                    wire_us = ready["go_command_wire_time_estimate_us"]
                    margin_us = gate["remaining_us_lower_bound_at_host_reply"] - host_delay_us - wire_us
                    if margin_us < MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US:
                        raise RuntimeError("mock active source did not retain post-GO margin")
                    source_control["capture_gate_go_admission"] = {
                        "host_reply_to_go_write_us": host_delay_us,
                        "go_command_wire_time_estimate_us": wire_us,
                        "estimated_remaining_after_go_line_us": margin_us,
                        "required_remaining_after_go_line_us": MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US,
                        "result": "PASS",
                    }
            prepared_receiver.write(b"RAW32 2048\n")
            prepared_receiver.readline()
            source_finish = kwargs.get("source_finish")
            if source_finish is not None:
                source_control["finish"] = source_finish()
            post = kwargs["source_post_capture_check"]()
            return {
                "result": "PASS",
                "source_post_capture_status": post,
                "source_rf_stimulus_commanded_by_capture_host": condition == "bounded-active",
                "receiver_preparation": ready,
                "source_control": source_control,
            }

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "capture.raw32"
            with (patch.object(tx021, "validate_candidate_fingerprint") as fingerprint,
                  patch.object(tx021, "_connect", side_effect=connect),
                  patch.object(tx021, "capture_on_serial", side_effect=capture)):
                result = tx021.capture_tx021_condition(
                    source_port="COM24", receiver_port="COM12",
                    source_usb_identity_sha256=FINGERPRINT_A,
                    receiver_usb_identity_sha256=FINGERPRINT_B,
                    condition=condition, output_path=output,
                    source_alias="B", receiver_alias="C",
                    source_label="owned fixed 2412 MHz source",
                    channel=1, sample_count=2048, sample_rate_hz=40_000_000,
                    nonce="ABCDEF01",
                    restoration_hook=restoration_hook)
            self.assertEqual(fingerprint.call_count, 4)
            self.assertTrue(output.with_suffix(".raw32.capture.json").exists())
            self.assertEqual(receiver.writes[0], b"RAW32 PREPARE 2048 5AA ABCDEF01\n")
            self.assertEqual(receiver.writes[1], b"RAW32 GO 7 ABCDEF01\n")
        return result, source, receiver

    def test_arm_only_runner_records_no_start_and_not_rf_off_claim(self) -> None:
        result, source, receiver = self._run_with_capture_stub("arm-only")
        self.assertEqual(result["tx021_condition"], "arm-only")
        self.assertFalse(result["tx_start_command_sent"])
        self.assertFalse(result["source_rf_stimulus_commanded_by_capture_host"])
        self.assertIn("not an RF-off", result["radio_off_interpretation"])
        self.assertNotIn(tx021.TX021_START_COMMAND, source.writes)
        self.assertTrue(source.closed)
        self.assertTrue(receiver.closed)

    def test_active_runner_sends_only_fixed_bounded_start(self) -> None:
        result, source, _receiver = self._run_with_capture_stub("bounded-active")
        self.assertTrue(result["tx_start_command_sent"])
        self.assertIn(tx021.TX021_START_COMMAND, source.writes)
        self.assertEqual(source.writes.count(tx021.TX021_START_COMMAND), 1)
        admission = result["source_control"]["capture_gate_go_admission"]
        self.assertEqual(admission["result"], "PASS")
        self.assertGreaterEqual(
            admission["estimated_remaining_after_go_line_us"],
            MIN_SOURCE_GATE_MARGIN_AFTER_RAW32_GO_US)
        raw32 = result["raw32_prepare_go"]
        self.assertLessEqual(raw32["arm_ack_to_go_ms"], tx021.ARM_ACK_TO_GO_MAX_MS)
        self.assertEqual(raw32["arm_ack_to_go_maximum_ms"], 1000)

    def test_restoration_hook_runs_after_serial_close_and_must_verify_off(self) -> None:
        observed: dict[str, bool] = {}
        source = FakeSerial()
        receiver = FakeRawburstReceiver()
        serials = {"COM24": source, "COM12": receiver}

        class Context:
            def __init__(self, fake):
                self.fake = fake

            def __enter__(self):
                return self.fake

            def __exit__(self, *_args):
                self.fake.closed = True

        def restore():
            observed["ports_closed"] = source.closed and receiver.closed
            return {"result": "PASS", "radio_off_verified": True,
                    "firmware": {"version": "0.1.18"}}

        def capture(prepared_receiver, _output, **kwargs):
            ready = kwargs["receiver_prepare"]()
            prepared_receiver.write(b"RAW32 2048\n")
            prepared_receiver.readline()
            return {
                "result": "PASS",
                "source_post_capture_status": kwargs["source_post_capture_check"](),
                "receiver_preparation": ready,
                "source_control": {},
            }

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "capture.raw32"
            with (patch.object(tx021, "validate_candidate_fingerprint"),
                  patch.object(tx021, "_connect", side_effect=lambda port, *_a, **_k: Context(serials[port])),
                  patch.object(tx021, "capture_on_serial", side_effect=capture)):
                result = tx021.capture_tx021_condition(
                    source_port="COM24", receiver_port="COM12",
                    source_usb_identity_sha256=FINGERPRINT_A,
                    receiver_usb_identity_sha256=FINGERPRINT_B,
                    condition="source-off", output_path=output,
                    source_alias="B", receiver_alias="C", source_label="off control",
                    channel=1, sample_count=2048, sample_rate_hz=40_000_000,
                    restoration_hook=restore)
        self.assertTrue(observed["ports_closed"])
        self.assertEqual(result["firmware_restoration"]["result"], "PASS")

    def test_active_preflight_is_estopped_then_aborted_before_capture(self) -> None:
        source = FakeSerial(initial_radio="tx")
        receiver = FakeSerial()
        serials = {"COM24": source, "COM12": receiver}
        restoration_calls = []

        class Context:
            def __init__(self, fake):
                self.fake = fake

            def __enter__(self):
                return self.fake

            def __exit__(self, *_args):
                self.fake.closed = True

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "active.raw32"
            with (patch.object(tx021, "validate_candidate_fingerprint"),
                  patch.object(tx021, "_connect", side_effect=lambda port, *_a, **_k: Context(serials[port])),
                  patch.object(tx021, "capture_on_serial") as capture):
                with self.assertRaisesRegex(RuntimeError, "radio=off"):
                    tx021.capture_tx021_condition(
                        source_port="COM24", receiver_port="COM12",
                        source_usb_identity_sha256=FINGERPRINT_A,
                        receiver_usb_identity_sha256=FINGERPRINT_B,
                        condition="arm-only", output_path=output,
                        source_alias="B", receiver_alias="C", source_label="arm-only test",
                        channel=1, sample_count=2048, sample_rate_hz=40_000_000,
                        restoration_hook=lambda: restoration_calls.append(True) or {
                            "result": "PASS", "radio_off_verified": True})
                capture.assert_not_called()
            failure = json.loads(output.with_suffix(".raw32.failure.json").read_text())
        self.assertIn(tx021.TX021_ESTOP_COMMAND, source.writes)
        self.assertNotIn(tx021.TX021_START_COMMAND, source.writes)
        self.assertTrue(source.closed)
        self.assertTrue(failure["tx021_device_identity_verified"])
        self.assertTrue(failure["tx021_recovery"]["estop_attempted"])
        self.assertTrue(failure["source_final_radio_off_verified"])
        self.assertEqual(failure["restoration"]["result"], "NOT-RUN")
        self.assertEqual(restoration_calls, [])

    def test_fingerprint_mismatch_prevents_all_serial_opens_and_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "no-open.raw32"
            with (patch.object(tx021, "validate_candidate_fingerprint",
                               side_effect=RuntimeError("fingerprint mismatch")),
                  patch.object(tx021, "_connect") as connect,
                  patch.object(tx021, "capture_on_serial") as capture):
                with self.assertRaisesRegex(RuntimeError, "fingerprint mismatch"):
                    tx021.capture_tx021_condition(
                        source_port="COM24", receiver_port="COM12",
                        source_usb_identity_sha256=FINGERPRINT_A,
                        receiver_usb_identity_sha256=FINGERPRINT_B,
                        condition="source-off", output_path=output,
                        source_alias="B", receiver_alias="C", source_label="off control",
                        channel=1, sample_count=2048, sample_rate_hz=40_000_000)
            connect.assert_not_called()
            capture.assert_not_called()
            self.assertFalse(output.exists())
            self.assertFalse(output.with_suffix(".raw32.failure.json").exists())


if __name__ == "__main__":
    unittest.main()
