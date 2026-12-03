from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_rawburst019snapshot_smoke as smoke  # noqa: E402
from sdr8266.rawburst019snapshot import END_FIELDS, MAX_SAMPLES, prefill_crc32  # noqa: E402


IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}
SEQUENCE = 41
NONCE = "DEADBEEF"
COUNT = smoke.CAPTURE_COUNT
PREFILL = 0x5AA


def prefill_word(sequence: int, prefill: int, index: int) -> int:
    marker = (((prefill & 0x0FFF) << 20) |
              (0x00050000 ^ ((sequence & 0x0FFF) << 4)))
    return (marker ^ index) & 0xFFFFFFFF


def words_crc(words: list[int]) -> int:
    return zlib.crc32(b"".join(word.to_bytes(4, "little") for word in words)) & 0xFFFFFFFF


def synthetic_exchange(nonce: str = NONCE) -> smoke.CaptureExchange:
    words = [0x12340000 + index for index in range(COUNT)]
    payload = b"".join(word.to_bytes(4, "little") for word in words)
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    tail_crc = words_crc([
        prefill_word(SEQUENCE, PREFILL, index)
        for index in range(COUNT, MAX_SAMPLES)
    ])
    guard_crc = words_crc([
        (0xCAFE0000 ^ SEQUENCE ^ index) & 0xFFFFFFFF
        for index in range(16)
    ])
    fields = {
        "seq": SEQUENCE, "nonce": int(nonce, 16), "changed": COUNT,
        "outside": 0, "guard": 0, "radio_off": 1,
        "prefill": PREFILL, "prefill_words": MAX_SAMPLES,
        "prefill_mismatches": 0, "prefill_crc32": prefill_crc32(SEQUENCE, PREFILL),
        "source_pre_words": COUNT, "source_pre_mismatches": 0,
        "source_pre_first": 0xFFFFFFFF, "source_pre_crc32": payload_crc,
        "source_post_words": COUNT, "source_post_mismatches": 0,
        "source_post_first": 0xFFFFFFFF, "source_post_crc32": payload_crc,
        "saved_crc_before_off": payload_crc, "saved_crc_after_off": payload_crc,
        "saved_crc_stable": 1, "tail_post_words": MAX_SAMPLES - COUNT,
        "tail_post_mismatches": 0, "tail_post_first": 0xFFFFFFFF,
        "tail_post_crc32": tail_crc, "guard_post_words": 16,
        "guard_post_mismatches": 0, "guard_post_first": 0xFFFFFFFF,
        "guard_post_crc32": guard_crc,
    }
    hex_fields = {
        "nonce", "prefill_crc32", "source_pre_first", "source_pre_crc32",
        "source_post_first", "source_post_crc32", "saved_crc_before_off",
        "saved_crc_after_off", "tail_post_first", "tail_post_crc32",
        "guard_post_first", "guard_post_crc32",
    }
    trailer = "RAW32END " + " ".join(
        f"{name}={fields[name]:08X}" if name in hex_fields else
        f"{name}={fields[name]:03X}" if name == "prefill" else
        f"{name}={fields[name]}"
        for name in END_FIELDS
    ) + "\n"
    frame = (f"RAW32DATA {COUNT} {payload_crc:08x} 600 120\n".encode("ascii") +
             payload + trailer.encode("ascii"))
    ready = (f"RAW32READY seq={SEQUENCE} nonce={nonce} count={COUNT} "
             f"prefill=5AA crc32={prefill_crc32(SEQUENCE, PREFILL):08X} "
             f"lease_ms=1500 prefill_words={MAX_SAMPLES} prefill_mismatches=0\n"
             ).encode("ascii")
    source_control = {
        "source_start_attempted": True,
        "start": {"start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30"},
        "gate_go_admission": {"result": "PASS"},
        "stop_method": "fixed-window-natural-completion",
        "stop": {
            "shutdown_checks_passed": True,
            "final_firmware": {"radio": "off", "shutdown_checks_passed": True},
        },
    }
    return smoke.CaptureExchange(
        ready_line=ready, frame=frame, ready_to_go_ms=0.2,
        source_control=source_control)


def rx_info(version: str, cpu_mhz: int, serial_baud: int) -> dict[str, object]:
    return {
        "firmware": "sdr8266-rawburst", "version": version,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": cpu_mhz, "serial_baud": serial_baud,
        "radio": "off", "channel": 0, "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False, "map_safe": True,
        "encoding": "CAP20-LSB20-S10",
    }


def tx_status() -> dict[str, object]:
    return {
        "result": "PASS", "device_alias": "Board B", "action": "status",
        "radio_off_verified": True, "shutdown_checks_passed": True,
        "firmware": {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304,
            "radio": "off", "channel": 0, "tx_pll_offset_units": 0,
            "center_mhz": 0, "tone_gate_off_readback": True,
            "tx_clock_readback": False, "wifi_off_readback": True,
            "shutdown_checks_passed": True,
            "capabilities": "rawburst-window",
        },
    }


class FakeHardwareOps(smoke.HardwareOps):
    def __init__(self) -> None:
        self.events: list[tuple[object, ...]] = []
        self.current_a = "0.1.3"
        self.fail_identity_alias: str | None = None
        self.fail_prior_readback = False
        self.fail_capture = False
        self.fail_candidate_install = False
        self.fail_restore = False

    def validate_identity(self, port: str, identity_sha256: str) -> None:
        alias = next(alias for alias, selected in PORTS.items() if selected == port)
        self.events.append(("identity", alias))
        if self.fail_identity_alias == alias:
            raise smoke.SmokeError(f"synthetic identity mismatch for {alias}")

    def receiver_info(self, alias: str, port: str, identity_sha256: str,
                      baud: int) -> dict[str, object]:
        self.events.append(("info", alias, self.current_a if alias == "A" else baud))
        if alias == "A":
            if self.current_a == smoke.TARGET_VERSION:
                return {
                    **rx_info(smoke.TARGET_VERSION, 80, smoke.BAUD),
                    "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
                    "raw32_prepare_go": True,
                    "raw32_prefill_patterns": "5AA,A55",
                    "raw32_prefill_echo": True, "raw32_prefill_readback": True,
                }
            return rx_info(self.current_a, 80, smoke.BAUD)
        return rx_info("0.1.5", 160, 460800)

    def source_status(self, port: str, identity_sha256: str,
                      action: str) -> dict[str, object]:
        self.events.append(("source", action))
        return tx_status()

    def read_app_image(self, port: str, identity_sha256: str,
                       byte_count: int) -> dict[str, Any]:
        self.events.append(("readback-before-install", byte_count))
        return {
            "readback_bytes": byte_count,
            "readback_sha256": "0" * 64 if self.fail_prior_readback else smoke.RESTORE_IMAGE_SHA256,
        }

    def install_and_verify(self, port: str, identity_sha256: str,
                           image_path: Path, image_sha256: str,
                           image_bytes: int) -> dict[str, Any]:
        if image_sha256 == smoke.TARGET_IMAGE_SHA256:
            self.events.append(("install-target", image_sha256))
            if self.fail_candidate_install:
                raise smoke.SmokeError("synthetic candidate write/readback failure")
            self.current_a = smoke.TARGET_VERSION
        elif image_sha256 == smoke.RESTORE_IMAGE_SHA256:
            self.events.append(("install-restore", image_sha256))
            if self.fail_restore:
                raise smoke.SmokeError("synthetic restore write/readback failure")
            self.current_a = "0.1.3"
        else:
            raise AssertionError("runner supplied an unpinned image")
        return {"write_verify": "PASS", "readback_bytes": image_bytes,
                "readback_sha256": image_sha256, "readback_sha256_check": "PASS"}

    def capture_one(self, port: str, identity_sha256: str, *,
                    source_port: str, source_identity_sha256: str,
                    count: int, prefill: str, nonce: str,
                    on_go_pending, on_source_attempt, on_source_control,
                    on_go_sent, on_go_not_sent) -> smoke.CaptureExchange:
        self.events.append(("capture", count, prefill, source_port))
        if self.fail_capture:
            raise smoke.SmokeError("synthetic capture refusal before GO")
        on_go_pending()
        on_source_attempt()
        source_control = synthetic_exchange(nonce).source_control
        on_source_control(source_control)
        on_go_sent()
        return synthetic_exchange(nonce)

    def safe_off_all(self, ports, identities, *, stop_source=False) -> dict[str, Any]:
        self.events.append(("final-status", stop_source))
        return {
            alias: {"result": "PASS", "radio_off_verified": True,
                    "device_alias": f"Board {alias}"}
            for alias in "ABC"
        }


class LegacyReceiverBaudTests(unittest.TestCase):
    def test_a_013_profile_uses_selected_host_baud_when_info_omits_it(self) -> None:
        info = rx_info("0.1.3", 80, smoke.BAUD)
        del info["serial_baud"]

        self.assertIsNone(smoke._profile_problem(
            info, alias="A", version="0.1.3", cpu_mhz=80, baud=smoke.BAUD))
        self.assertIn("omits serial_baud", smoke._profile_problem(
            info, alias="C", version="0.1.3", cpu_mhz=80, baud=smoke.BAUD) or "")
        self.assertIn("omits serial_baud", smoke._profile_problem(
            info, alias="A", version="0.1.3", cpu_mhz=80, baud=460800) or "")

    def test_reported_baud_must_match_selected_host_baud(self) -> None:
        info = rx_info("0.1.3", 80, 460800)

        self.assertIn("expected 115200", smoke._profile_problem(
            info, alias="A", version="0.1.3", cpu_mhz=80, baud=smoke.BAUD) or "")

    def test_receiver_off_identity_admits_only_known_legacy_baud_omission(self) -> None:
        legacy = rx_info("0.1.3", 80, smoke.BAUD)
        del legacy["serial_baud"]
        current = rx_info("0.1.5", 160, 460800)
        del current["serial_baud"]

        self.assertIsNone(smoke._receiver_off_identity_problem(
            legacy, alias="A", version="0.1.3", host_baud=smoke.BAUD))
        self.assertIn("selected host baud", smoke._receiver_off_identity_problem(
            legacy, alias="A", version="0.1.3", host_baud=460800) or "")
        self.assertIn("omits serial_baud", smoke._receiver_off_identity_problem(
            current, alias="C", version="0.1.5", host_baud=460800) or "")

    def test_hardware_off_verifies_legacy_a_without_fabricating_info_baud(self) -> None:
        before = rx_info("0.1.3", 80, smoke.BAUD)
        after = rx_info("0.1.3", 80, smoke.BAUD)
        del before["serial_baud"]
        del after["serial_baud"]
        ser = mock.MagicMock()
        context = mock.MagicMock()
        context.__enter__.return_value = ser
        ops = smoke.HardwareOps()
        ops.validate_identity = mock.Mock()
        ops._read_line = mock.Mock(return_value=b"OFF ok\r\n")

        with (mock.patch.object(smoke.serialbench, "_connect", return_value=context),
              mock.patch.object(smoke.rawburst_capture, "_request_rawburst_info",
                                side_effect=[before, after])):
            result = ops.off_receiver(
                "A", "COM21", IDENTITIES["A"], smoke.BAUD, ("0.1.3",))

        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["radio_off_verified"])
        self.assertEqual(result["host_baud"], smoke.BAUD)
        self.assertNotIn("serial_baud", result["firmware"])
        ser.write.assert_called_once_with(b"OFF\n")
        self.assertEqual(ops._read_line.call_count, 1)


class SnapshotSmokeRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(
            dir=ROOT / "evidence" / "physical", prefix=".snapshot-smoke-test-")
        self.root = Path(self.temp.name)
        self.artifact_patch = mock.patch.object(
            smoke, "_validate_artifacts",
            return_value={"target_image_sha256": smoke.TARGET_IMAGE_SHA256,
                          "restore_image_sha256": smoke.RESTORE_IMAGE_SHA256})
        self.artifact_patch.start()

    def tearDown(self) -> None:
        self.artifact_patch.stop()
        self.temp.cleanup()

    def run_path(self, name: str = "run") -> Path:
        return self.root / name

    def test_success_captures_once_and_restores_exact_a_image(self) -> None:
        ops = FakeHardwareOps()
        receipt = smoke.run_smoke(
            self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE,
            authorize_bounded_tx=True)

        self.assertEqual(receipt["result"], "PASS")
        self.assertFalse(receipt["restore_required"])
        self.assertEqual(receipt["capture_command_count"], 1)
        self.assertEqual(receipt["acquisition_integrity"]["result"], "PASS")
        self.assertEqual(receipt["snapshot_stability"]["result"], "PASS")
        self.assertTrue(receipt["all_devices_radio_off_verified"])
        self.assertEqual(ops.events.count(("capture", COUNT, "5AA", PORTS["B"])), 1)
        self.assertEqual(receipt["source_start_command_count"], 1)
        self.assertEqual(receipt["source_control_gate"]["result"], "PASS")
        self.assertIn(("final-status", False), ops.events)
        self.assertLess(
            next(i for i, event in enumerate(ops.events) if event[0] == "readback-before-install"),
            next(i for i, event in enumerate(ops.events) if event[0] == "install-target"))
        self.assertLess(
            next(i for i, event in enumerate(ops.events) if event[0] == "install-target"),
            next(i for i, event in enumerate(ops.events) if event[0] == "install-restore"))
        self.assertEqual([event[1] for event in ops.events if event[0] == "source"],
                         ["status"])
        self.assertEqual(
            (self.run_path() / "rawburst019snapshot-frame.bin").read_bytes(),
            synthetic_exchange().frame)
        payload = (self.run_path() / "rawburst019snapshot-payload.raw32").read_bytes()
        self.assertEqual(len(payload), COUNT * 4)

    def test_bounded_source_authorization_is_required_before_receipt_or_io(self) -> None:
        ops = FakeHardwareOps()
        with self.assertRaisesRegex(ValueError, "explicit bounded-source authorization"):
            smoke.run_smoke(self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE)
        self.assertFalse(self.run_path().exists())
        self.assertEqual(ops.events, [])

    def test_candidate_install_failure_still_attempts_exact_restore(self) -> None:
        ops = FakeHardwareOps()
        ops.fail_candidate_install = True
        receipt = smoke.run_smoke(
            self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE,
            authorize_bounded_tx=True)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failure"]["type"], "SmokeError")
        self.assertTrue(receipt["install_attempted"])
        self.assertFalse(receipt["restore_required"])
        self.assertEqual(
            [event[0] for event in ops.events if event[0].startswith("install-")],
            ["install-target", "install-restore"])
        self.assertFalse(any(event[0] == "capture" for event in ops.events))

    def test_capture_refusal_after_install_restores_and_marks_no_go(self) -> None:
        ops = FakeHardwareOps()
        ops.fail_capture = True
        receipt = smoke.run_smoke(
            self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE,
            authorize_bounded_tx=True)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertTrue(receipt["install_attempted"])
        self.assertEqual(receipt["capture_command_count"], 0)
        self.assertFalse(receipt["capture_started"])
        self.assertFalse(receipt["restore_required"])
        self.assertTrue(any(event[0] == "install-restore" for event in ops.events))

    def test_identity_refusal_performs_no_flash_or_capture(self) -> None:
        ops = FakeHardwareOps()
        ops.fail_identity_alias = "B"
        receipt = smoke.run_smoke(
            self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE,
            authorize_bounded_tx=True)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertFalse(receipt["install_attempted"])
        self.assertFalse(receipt["restore_required"])
        self.assertFalse(any(event[0] in {"install-target", "install-restore", "capture"}
                             for event in ops.events))

    def test_prior_app_readback_mismatch_refuses_install(self) -> None:
        ops = FakeHardwareOps()
        ops.fail_prior_readback = True
        receipt = smoke.run_smoke(
            self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE,
            authorize_bounded_tx=True)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertFalse(receipt["install_attempted"])
        self.assertFalse(any(event[0] in {"install-target", "install-restore", "capture"}
                             for event in ops.events))

    def test_final_source_status_failure_triggers_estop_and_verified_recovery(self) -> None:
        ops = smoke.HardwareOps()
        ops.validate_identity = mock.Mock()
        ops.off_receiver = mock.Mock(return_value={
            "result": "PASS", "radio_off_verified": True,
        })
        recovered = tx_status()
        recovered["action"] = "estop"
        ops.source_status = mock.Mock(side_effect=[
            smoke.SmokeError("synthetic final status failure"), recovered,
        ])

        states = ops.safe_off_all(PORTS, IDENTITIES, stop_source=False)

        self.assertTrue(states["B"]["radio_off_verified"])
        self.assertEqual(states["B"]["result"], "PASS")
        self.assertEqual(states["B"]["final_safe_off_action"],
                         "estop-after-status-failure")
        self.assertEqual(states["B"]["status_failure_before_recovery"]["message"],
                         "synthetic final status failure")
        self.assertEqual(
            [call.args[2] for call in ops.source_status.call_args_list],
            ["status", "estop"],
        )

    def test_capture_serial_failure_after_go_estops_source(self) -> None:
        class FakeSerial:
            def __init__(self, on_write=None) -> None:
                self._buffer = bytearray()
                self._on_write = on_write
                self.writes: list[bytes] = []

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def write(self, data: bytes) -> int:
                self.writes.append(data)
                if self._on_write is not None:
                    self._on_write(data, self._buffer)
                return len(data)

            def flush(self) -> None:
                pass

            def read(self, size: int = 1) -> bytes:
                count = min(size, len(self._buffer))
                output = bytes(self._buffer[:count])
                del self._buffer[:count]
                return output

            @property
            def in_waiting(self) -> int:
                return len(self._buffer)

        def receiver_write(data: bytes, buffer: bytearray) -> None:
            if data.startswith(b"INIT "):
                buffer.extend(b"INIT ok channel=1 rx_pll_offset_units=0 pll_offset_readback=false\n")
            elif data.startswith(b"RAW32 PREPARE "):
                buffer.extend(synthetic_exchange().ready_line)
            elif data.startswith(b"RAW32 GO "):
                buffer.extend(b"ERR synthetic receiver failure after GO\n")

        receiver = FakeSerial(receiver_write)
        source = FakeSerial()
        shutdown = (
            "TX_STOPPED reason=estop radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false\n"
        )
        peer = mock.Mock()
        peer.preflight.return_value = {"result": "PASS"}
        peer.start.return_value = {"start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30"}
        peer.verify_capture_gate.return_value = {
            "remaining_us_lower_bound_at_host_reply": 30_000,
            "_host_reply_monotonic_ns": time.perf_counter_ns(),
        }
        peer.abort.return_value = {
            "abort_stop_ack": shutdown, "radio_off_verified": True,
        }
        ops = smoke.HardwareOps()
        ops.validate_identity = mock.Mock()
        info = {
            **rx_info(smoke.TARGET_VERSION, 80, smoke.BAUD),
            "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
            "raw32_prepare_go": True, "raw32_prefill_patterns": "5AA,A55",
            "raw32_prefill_echo": True, "raw32_prefill_readback": True,
        }
        callback_events: list[str] = []
        source_controls: list[dict[str, object]] = []

        with (mock.patch.object(
                smoke.serialbench, "_connect",
                side_effect=lambda port, *_args, **_kwargs:
                    receiver if port == PORTS["A"] else source),
              mock.patch.object(smoke.rawburst_capture,
                                "_request_rawburst_info", return_value=info),
              mock.patch.object(smoke.rawburst_capture,
                                "FixedToneburstPeer", return_value=peer)):
            with self.assertRaisesRegex(smoke.SmokeError, "rejected"):
                ops.capture_one(
                    PORTS["A"], IDENTITIES["A"],
                    source_port=PORTS["B"], source_identity_sha256=IDENTITIES["B"],
                    count=COUNT, prefill="5AA", nonce=NONCE,
                    on_go_pending=lambda: callback_events.append("go-pending"),
                    on_source_attempt=lambda: callback_events.append("source-attempt"),
                    on_source_control=lambda value: source_controls.append(dict(value)),
                    on_go_sent=lambda: callback_events.append("go-sent"),
                    on_go_not_sent=lambda: callback_events.append("go-not-sent"),
                )

        self.assertEqual(sum(write.startswith(b"RAW32 GO ") for write in receiver.writes), 1)
        self.assertIn("go-sent", callback_events)
        self.assertNotIn("go-not-sent", callback_events)
        peer.abort.assert_called_once_with()
        self.assertEqual(source_controls[-1]["stop_method"], "ESTOP_RECOVERY")
        self.assertTrue(source_controls[-1]["stop"])

    def test_restore_only_recovers_a_pending_restore_checkpoint(self) -> None:
        ops = FakeHardwareOps()
        ops.fail_restore = True
        first = smoke.run_smoke(
            self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE,
            authorize_bounded_tx=True)
        self.assertTrue(first["restore_required"])
        self.assertEqual(first["result"], "FAIL")

        ops.fail_restore = False
        recovered = smoke.restore_only(self.run_path(), ops=ops)
        self.assertEqual(recovered["restore_only_result"], "PASS")
        self.assertFalse(recovered["restore_required"])
        self.assertEqual(recovered["restoration"]["readback_sha256"],
                         smoke.RESTORE_IMAGE_SHA256)
        self.assertTrue(recovered["all_devices_radio_off_verified"])

    def test_restore_only_refuses_a_receipt_without_restore_required(self) -> None:
        ops = FakeHardwareOps()
        receipt = smoke.run_smoke(
            self.run_path(), PORTS, IDENTITIES, ops=ops, nonce=NONCE,
            authorize_bounded_tx=True)
        self.assertFalse(receipt["restore_required"])
        events_before = list(ops.events)
        with self.assertRaisesRegex(smoke.SmokeError, "durable restore_required"):
            smoke.restore_only(self.run_path(), ops=ops)
        self.assertEqual(ops.events, events_before)


if __name__ == "__main__":
    unittest.main()
