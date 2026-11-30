from __future__ import annotations

import importlib.util
import contextlib
import io
import itertools
import json
import random
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "specimens" / "s3-rabbit-hole" / "tools" / "cross_family_iqs_tx_pilot.py"
SPEC = importlib.util.spec_from_file_location("cross_family_iqs_tx_pilot", TOOL_PATH)
pilot = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(pilot)


class FakeClock:
    def __init__(self) -> None:
        self.ns = 1_000_000_000

    def now_ns(self) -> int:
        return self.ns

    def sleep(self, seconds: float) -> None:
        self.ns += max(1, int(seconds * 1_000_000_000))


class FakeIqsHealth:
    def __init__(self) -> None:
        self.error: str | None = None
        self.check_count = 0

    def check_healthy(self) -> None:
        self.check_count += 1
        if self.error:
            raise pilot.PilotError(f"mock IQS error: {self.error}")


def source_info(*, version: str = pilot.TX_VERSION, firmware: str = pilot.TX_FIRMWARE) -> str:
    return json.dumps(
        {
            "type": "info",
            "firmware": firmware,
            "version": version,
            "chip": pilot.TX_CHIP,
            "cpu_mhz": pilot.TX_CPU_MHZ,
            "flash_bytes": pilot.TX_FLASH_BYTES,
            "capabilities": "fixed-toneburst,rawburst-window,fixed-ook-frame",
            "radio": "off",
            "ask": pilot.TX_ASK,
            "apwr_code": pilot.TX_APWR_CODE,
            "shutdown_checks_passed": True,
            "tone_gate_off_readback": True,
            "pbus_teardown_ok": True,
            "manual_mode_off_readback": True,
            "wifi_off_readback": True,
            "tx_clock_disable_issued": True,
            "tx_clock_readback": False,
        },
        separators=(",", ":"),
    )


def stopped_line(reason: str, *, active: int = 0, gate: int = 0, mode: str = "none") -> str:
    return (
        f"TX_STOPPED reason={reason} radio=off shutdown_checks_passed=1 "
        f"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
        f"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
        f"previous_active={active} previous_gate_active={gate} tx_mode={mode}\n"
    )


class FakeSourcePort:
    """Scriptable source UART. It never accesses a physical port."""

    ARM_ACK = (
        "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
        "arm_ms=5000 radio=armed\n"
    )
    START_ACK = (
        "TX_STARTING mode=rawburst-window pulse_ms=30 sdk_timer_gate_deadline_ms=100 "
        "channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
        "analog_scale_return_code=32 measured_rf_power=false\n"
    )

    def __init__(self, clock: FakeClock, health: FakeIqsHealth, *, failure: str | None = None) -> None:
        self.clock = clock
        self.health = health
        self.failure = failure
        self.buffer = bytearray()
        self.commands: list[str] = []
        self.active = False
        self.armed = False
        self.pulse_end_ns: int | None = None
        self.auto_stop_queued = False
        self.close_called = False
        self.start_writes = 0

    def _line(self, text: str) -> None:
        self.buffer.extend(text.encode("ascii"))

    def _pump_auto_stop(self) -> None:
        if self.active and self.pulse_end_ns is not None and self.clock.now_ns() >= self.pulse_end_ns and not self.auto_stop_queued:
            self.active = False
            self.armed = False
            self.auto_stop_queued = True
            self._line(stopped_line("rawburst-window-complete", active=1, gate=1, mode="rawburst-window"))

    def write(self, data: bytes) -> int:
        command = data.decode("ascii").strip()
        self.commands.append(command)
        if command == "INFO":
            self._line(source_info() + "\n")
        elif command == "TX GATE?":
            self.clock.sleep(3.796 / 1000)
            self._pump_auto_stop()
            if self.active and self.pulse_end_ns is not None:
                remaining = max(0, int((self.pulse_end_ns - self.clock.now_ns()) / 1000))
                if self.failure == "bad_active_tg":
                    self._line("TG 1 0 0 26000\n")
                else:
                    self._line(f"TG 1 1 0 {remaining}\n")
            else:
                self._line("TG 0 0 0 0\n")
        elif command == pilot.TX_ARM_COMMAND:
            self.armed = True
            phy_delay_ms = 500.0 if self.failure == "slow_arm" else pilot.ARM_PHY_INIT_MIN_MS
            self.clock.sleep(phy_delay_ms / 1000 + pilot.wire_ms(pilot.WIRE_BYTES["arm_command_ack"], pilot.SOURCE_BAUD) / 1000)
            self._line(self.ARM_ACK)
            if self.failure == "receiver_error_during_arm":
                self.health.error = "injected CRC/gap failure during ARM wait"
        elif command == pilot.TX_START_COMMAND:
            self.start_writes += 1
            self.clock.sleep(pilot.wire_ms(pilot.WIRE_BYTES["start_command_ack"], pilot.SOURCE_BAUD) / 1000)
            self.active = True
            self.armed = False
            self.auto_stop_queued = False
            self.pulse_end_ns = self.clock.now_ns() + 30_000_000
            if self.failure != "lost_start_ack":
                self._line(self.START_ACK)
            if self.failure == "receiver_error_after_start":
                self.health.error = "injected IQS gap after source START write"
        elif command == "TX STOP":
            if self.failure != "source_stop_failure":
                self.clock.sleep(pilot.wire_ms(pilot.WIRE_BYTES["operator_stop_command_ack"], pilot.SOURCE_BAUD) / 1000)
                self.active = False
                self.armed = False
                self._line(stopped_line("operator-stop"))
        elif command == "TX ESTOP":
            self.active = False
            self.armed = False
            self._line(stopped_line("emergency-stop", active=int(self.active), gate=int(self.active), mode="none"))
        return len(data)

    def read(self, size: int = 1) -> bytes:
        self._pump_auto_stop()
        if not self.buffer:
            return b""
        count = min(size, len(self.buffer))
        out = bytes(self.buffer[:count])
        del self.buffer[:count]
        return out

    def close(self) -> None:
        self.close_called = True


def make_controller(*, failure: str | None = None) -> tuple[pilot.SourceController, FakeSourcePort, FakeIqsHealth, FakeClock]:
    clock = FakeClock()
    health = FakeIqsHealth()
    port = FakeSourcePort(clock, health, failure=failure)
    controller = pilot.SourceController(
        port,
        health,
        session_start_ns=clock.now_ns(),
        now_ns=clock.now_ns,
        sleep=clock.sleep,
    )
    controller.verify_initial_off()
    controller.session_start_ns = clock.now_ns()
    return controller, port, health, clock


def make_frame(sequence: int, sample_index: int, count: int, *, bits: int = 8, decimation: int = 128) -> bytes:
    payload_size = count * (2 if bits == 8 else 4) if bits != 4 else count
    payload = bytes((sequence + i) & 0xFF for i in range(payload_size))
    header = pilot.IQS_HEADER.pack(b"IQS1", sequence, sample_index, count, bits, 0, decimation, 0, 7)
    crc = struct.pack("<I", zlib.crc32(header + payload) & 0xFFFFFFFF)
    return header + payload + crc


class FakeReceiverPort:
    CAPS = "CAPS VERSION SAFEINFO FREQ RX_CAP RX_SPEC RX_IQS RX_RINGCAP\n"

    def __init__(self, *, wrong_identity: bool = False, wrong_iqs_config: bool = False) -> None:
        self.buffer = bytearray()
        self.commands: list[str] = []
        self.wrong_identity = wrong_identity
        self.wrong_iqs_config = wrong_iqs_config

    def _line(self, text: str) -> None:
        self.buffer.extend(text.encode("ascii"))

    def write(self, data: bytes) -> int:
        command = data.decode("ascii").strip()
        self.commands.append(command)
        if command == "SAFEINFO?":
            self._line(pilot.SAFEINFO + "\n")
        elif command == "VERSION?":
            revision = "wrong-revision" if self.wrong_identity else pilot.SAFE_RX_REVISION
            self._line("VERSION " + json.dumps({"revision": revision, "profile": pilot.SAFE_RX_PROFILE}, separators=(",", ":")) + "\n")
        elif command == "CAPS":
            self._line(self.CAPS)
        elif command == "FREQ 2412":
            self._line("OK stored\n")
        elif command == pilot.IQS_COMMAND:
            decimation = 64 if self.wrong_iqs_config else 128
            self._line("RXACTIVE bounded\n")
            self._line(f"IQS 16000000 {decimation} 8 7 0 2412\n")
            frame = make_frame(0, 0, 512, decimation=decimation)
            self.buffer.extend(frame)
            report = "IQSEND 0 0 0 40000000 2500000 0 0 1 0 0 0 0\n"
            self._line(report)
            self._line("RXIDLE\n")
        return len(data)

    def read(self, size: int = 1) -> bytes:
        if not self.buffer:
            return b""
        count = min(size, len(self.buffer))
        out = bytes(self.buffer[:count])
        del self.buffer[:count]
        return out

    def close(self) -> None:
        pass


class CrossFamilyPilotTests(unittest.TestCase):
    def test_pair_order_matches_preregistered_seed_and_explicit_list(self) -> None:
        prereg_path = ROOT / "evidence" / "physical" / "auxiliary" / "cross-family-iqs-com16-com24-20261130" / "preregistration.json"
        preregistration = json.loads(prereg_path.read_text(encoding="utf-8"))
        randomization = preregistration["paired_design"]["randomization"]
        assignments = [
            tuple(("ON", "OFF") if pair_index in on_off_positions else ("OFF", "ON") for pair_index in range(5))
            for on_off_positions in itertools.combinations(range(5), 2)
        ]
        seeded_order = random.Random(randomization["seed"]).choice(assignments)
        explicit_order = tuple(tuple(row["order"]) for row in randomization["pair_order"])
        self.assertEqual(seeded_order, explicit_order)
        self.assertEqual(pilot.PAIR_ORDERS, explicit_order)

    def test_normal_five_pair_schedule_completes_with_140ms_arm_floor(self) -> None:
        controller, source, _, clock = make_controller()
        expected_on_ms = (
            3 * 10.0
            + controller._max_arm_rtt_ms
            + controller._max_start_rtt_ms
            + 30.0
            + controller._max_stop_line_ms
            + controller._max_stop_rtt_ms
        )
        self.assertAlmostEqual(controller._project_event_ms("ON"), expected_on_ms)
        start_ns = clock.now_ns()
        pairs = controller.run_pairs()
        elapsed_ms = (clock.now_ns() - start_ns) / 1_000_000
        self.assertEqual([tuple(pair["order"]) for pair in pairs], list(pilot.PAIR_ORDERS))
        self.assertEqual(controller.potential_starts, 5)
        self.assertEqual(controller.source_start_writes, 5)
        self.assertEqual(source.start_writes, 5)
        self.assertGreaterEqual(elapsed_ms, 5 * pilot.ARM_PHY_INIT_MIN_MS)
        self.assertLessEqual(elapsed_ms, pilot.SCHEDULE_CUTOFF_MS)
        self.assertTrue(controller.source_verified_off)

    def test_five_second_schedule_retains_guard_with_live_projection(self) -> None:
        clock = FakeClock()
        health = FakeIqsHealth()
        source = FakeSourcePort(clock, health)
        controller = pilot.SourceController(
            source,
            health,
            session_start_ns=clock.now_ns(),
            session_duration_ms=5000,
            schedule_cutoff_ms=4800,
            now_ns=clock.now_ns,
            sleep=clock.sleep,
        )
        controller.verify_initial_off()
        controller.session_start_ns = clock.now_ns()
        pairs = controller.run_pairs()
        self.assertEqual(len(pairs), 5)
        self.assertEqual(controller.potential_starts, 5)
        self.assertLessEqual((clock.now_ns() - controller.session_start_ns) / 1_000_000, 4800)

    def test_slow_live_arm_is_recorded_and_aborts_before_start(self) -> None:
        controller, source, _, _ = make_controller(failure="slow_arm")
        with self.assertRaises(pilot.PilotError):
            controller.run_pairs()
        self.assertEqual(controller.source_start_writes, 0)
        self.assertEqual(source.start_writes, 0)
        incomplete = next(event["incomplete_on_event"] for event in controller.events if "incomplete_on_event" in event)
        self.assertEqual(incomplete["phase"], "post_arm_schedule_admission")
        self.assertGreater(incomplete["arm"]["rtt_ms"], pilot.ARM_PHY_INIT_MIN_MS)
        self.assertGreater(incomplete["projected_finish_before_start_ms"], controller.schedule_cutoff_ms)
        self.assertTrue(controller.source_verified_off)
        self.assertEqual(source.commands.count("TX ESTOP"), 1)

    def test_wrong_identity_and_iqs_configuration_are_rejected(self) -> None:
        good_caps = "CAPS VERSION SAFEINFO FREQ RX_CAP RX_SPEC RX_IQS RX_RINGCAP"
        boot_fragment = "I (150) esp_image: segment 4: paddr=000a553c vaddr=4037aec4 size"
        accepted = pilot.validate_receiver_identity(
            'VERSION {"revision":"' + pilot.SAFE_RX_REVISION + '","profile":"' + pilot.SAFE_RX_PROFILE + '"}',
            good_caps,
            boot_fragment + pilot.SAFEINFO,
        )
        self.assertEqual(accepted["safeinfo_console_prefix"], boot_fragment)
        self.assertEqual(
            pilot.validate_receiver_identity(
                'VERSION {"revision":"' + pilot.SAFE_RX_REVISION + '","profile":"' + pilot.SAFE_RX_PROFILE + '"}',
                good_caps,
                pilot.SAFEINFO,
            )["safeinfo_console_prefix"],
            "",
        )
        with self.assertRaises(pilot.PilotError):
            pilot.validate_receiver_identity(
                'VERSION {"revision":"wrong","profile":"esp32s3"}', good_caps, pilot.SAFEINFO
            )
        with self.assertRaises(pilot.PilotError):
            pilot.validate_receiver_identity(
                'VERSION {"revision":"' + pilot.SAFE_RX_REVISION + '","profile":"' + pilot.SAFE_RX_PROFILE + '"}',
                good_caps,
                boot_fragment + "SAFEINFO radio=on",
            )
        with self.assertRaises(pilot.PilotError):
            pilot.validate_iqs_config("IQS 16000000 64 8 7 0 2412")
        with self.assertRaises(pilot.PilotError):
            pilot.validate_source_identity(source_info(version="0.1.19"), "TG 0 0 0 0")

    def test_source_initial_off_requires_all_shutdown_readbacks(self) -> None:
        info = json.loads(source_info())
        info["pbus_teardown_ok"] = False
        with self.assertRaises(pilot.PilotError):
            pilot.validate_source_identity(json.dumps(info), "TG 0 0 0 0")

    def test_receiver_identity_failure_cannot_start_source(self) -> None:
        receiver = FakeReceiverPort(wrong_identity=True)
        clock = FakeClock()
        health = FakeIqsHealth()
        source = FakeSourcePort(clock, health)
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(pilot.PilotError):
                pilot.run_authorized_pilot(receiver, source, Path(temporary))
        self.assertNotIn(pilot.TX_START_COMMAND, source.commands)
        self.assertEqual(source.start_writes, 0)

    def test_main_does_not_open_source_before_receiver_identity_pass(self) -> None:
        opened: list[str] = []
        receiver = FakeReceiverPort(wrong_identity=True)

        def fake_open(port_name: str, baud: int):
            opened.append(port_name)
            if port_name == pilot.RECEIVER_PORT:
                return receiver
            raise AssertionError("source endpoint must stay unopened after receiver preflight failure")

        with tempfile.TemporaryDirectory() as temporary:
            output_dir = Path(temporary) / "failed-preflight"
            with patch.object(pilot, "_open_serial", side_effect=fake_open), contextlib.redirect_stdout(io.StringIO()):
                result = pilot.main([
                    "--execute-authorized-pilot",
                    "--duration-ms",
                    "4500",
                    "--output-dir",
                    str(output_dir),
                ])
            self.assertEqual(result, 1)
            self.assertEqual(opened, [pilot.RECEIVER_PORT])
            receipt = json.loads((output_dir / "run-receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["potential_source_starts"], 0)
            self.assertEqual(receipt["source_port_opened"], False)

    def test_wrong_iqs_config_prevents_all_source_starts(self) -> None:
        receiver = FakeReceiverPort(wrong_iqs_config=True)
        clock = FakeClock()
        health = FakeIqsHealth()
        source = FakeSourcePort(clock, health)
        with tempfile.TemporaryDirectory() as temporary:
            receipt = pilot.run_authorized_pilot(receiver, source, Path(temporary))
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["potential_source_starts"], 0)
        self.assertNotIn(pilot.TX_START_COMMAND, source.commands)

    def test_receiver_error_during_arm_prevents_tx_start(self) -> None:
        controller, source, _, _ = make_controller(failure="receiver_error_during_arm")
        with self.assertRaises(pilot.PilotError):
            controller.run_pairs()
        self.assertEqual(controller.potential_starts, 0)
        self.assertNotIn(pilot.TX_START_COMMAND, source.commands)
        self.assertEqual(source.commands.count("TX ESTOP"), 1)
        self.assertTrue(controller.source_verified_off)

    def test_receiver_error_after_start_is_polled_and_estopped(self) -> None:
        controller, source, _, _ = make_controller(failure="receiver_error_after_start")
        with self.assertRaises(pilot.PilotError):
            controller.run_pairs()
        self.assertEqual(controller.potential_starts, 1)
        self.assertEqual(source.start_writes, 1)
        self.assertEqual(source.commands.count(pilot.TX_START_COMMAND), 1)
        self.assertEqual(source.commands.count("TX ESTOP"), 1)
        self.assertLess(source.commands.index("TX ESTOP"), len(source.commands))
        self.assertTrue(controller.source_verified_off)

    def test_lost_start_ack_is_one_potential_start_then_estop(self) -> None:
        controller, source, _, _ = make_controller(failure="lost_start_ack")
        with self.assertRaises(TimeoutError):
            controller.run_pairs()
        self.assertEqual(controller.potential_starts, 1)
        self.assertEqual(controller.source_start_writes, 1)
        self.assertEqual(source.start_writes, 1)
        self.assertEqual(source.commands.count(pilot.TX_START_COMMAND), 1)
        self.assertEqual(source.commands.count("TX ESTOP"), 1)
        self.assertTrue(controller.source_verified_off)

    def test_active_tg_failure_allows_at_most_one_potential_pulse(self) -> None:
        controller, source, _, _ = make_controller(failure="bad_active_tg")
        with self.assertRaises(pilot.PilotError):
            controller.run_pairs()
        self.assertEqual(controller.potential_starts, 1)
        self.assertEqual(source.start_writes, 1)
        self.assertEqual(source.commands.count(pilot.TX_START_COMMAND), 1)
        self.assertEqual(source.commands.count("TX ESTOP"), 1)
        self.assertTrue(controller.source_verified_off)

    def test_operator_stop_failure_estops_and_prevents_later_starts(self) -> None:
        controller, source, _, _ = make_controller(failure="source_stop_failure")
        with self.assertRaises(TimeoutError):
            controller.run_pairs()
        self.assertEqual(controller.potential_starts, 1)
        self.assertEqual(source.start_writes, 1)
        self.assertEqual(source.commands.count(pilot.TX_START_COMMAND), 1)
        self.assertEqual(source.commands.count("TX ESTOP"), 1)
        self.assertTrue(controller.source_verified_off)


if __name__ == "__main__":
    unittest.main()
