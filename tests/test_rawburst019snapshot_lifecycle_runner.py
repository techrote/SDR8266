from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
import sys
import tempfile
import time
import unittest
from typing import Any
from unittest import mock
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import run_rawburst019snapshot_smoke as smoke  # noqa: E402
from sdr8266.rawburst019snapshot import (  # noqa: E402
    END_FIELDS,
    LIFECYCLE_END_FIELDS,
    MAX_SAMPLES,
    parse_capture_frame,
    parse_ready_line,
    prefill_crc32,
)


PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}
IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
SEQUENCE = 41
NONCE = "DEADBEEF"
COUNT = smoke.CAPTURE_COUNT
PREFILL = 0x5AA


def _prefill_word(sequence: int, prefill: int, index: int) -> int:
    marker = (((prefill & 0x0FFF) << 20) |
              (0x00050000 ^ ((sequence & 0x0FFF) << 4)))
    return (marker ^ index) & 0xFFFFFFFF


def _words_crc(words: list[int]) -> int:
    crc = 0
    for word in words:
        crc = zlib.crc32(word.to_bytes(4, "little"), crc)
    return crc & 0xFFFFFFFF


def lifecycle_exchange(*, fail_lifecycle: bool = False,
                       sequence: int = SEQUENCE,
                       nonce: str = NONCE) -> smoke.CaptureExchange:
    payload = bytes((index * 17 + 3) & 0xFF for index in range(COUNT * 4))
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    tail_crc = _words_crc([
        _prefill_word(sequence, PREFILL, index)
        for index in range(COUNT, MAX_SAMPLES)
    ])
    guard_crc = _words_crc([
        (0xCAFE0000 ^ sequence ^ index) & 0xFFFFFFFF
        for index in range(16)
    ])
    base = {
        "seq": sequence,
        "nonce": int(nonce, 16),
        "changed": COUNT,
        "outside": 0,
        "guard": 0,
        "radio_off": 1,
        "prefill": PREFILL,
        "prefill_words": MAX_SAMPLES,
        "prefill_mismatches": 0,
        "prefill_crc32": prefill_crc32(sequence, PREFILL),
        "source_pre_words": COUNT,
        "source_pre_mismatches": 0,
        "source_pre_first": 0xFFFFFFFF,
        "source_pre_crc32": payload_crc,
        "source_post_words": COUNT,
        "source_post_mismatches": 0,
        "source_post_first": 0xFFFFFFFF,
        "source_post_crc32": payload_crc,
        "saved_crc_before_off": payload_crc,
        "saved_crc_after_off": payload_crc,
        "saved_crc_stable": 1,
        "tail_post_words": MAX_SAMPLES - COUNT,
        "tail_post_mismatches": 0,
        "tail_post_first": 0xFFFFFFFF,
        "tail_post_crc32": tail_crc,
        "guard_post_words": 16,
        "guard_post_mismatches": 0,
        "guard_post_first": 0xFFFFFFFF,
        "guard_post_crc32": guard_crc,
    }
    lifecycle: dict[str, int] = {"lifecycle_off_return_uptime_us": 123456}
    for point, target in (("life10", 10_000), ("life100", 100_000)):
        point_start = target + 100
        point_end = point_start + 1_000
        lifecycle.update({
            f"{point}_target_us": target,
            f"{point}_start_us": point_start,
            f"{point}_end_us": point_end,
            f"{point}_gate": 1,
        })
        scans = (
            ("prefix", COUNT, payload_crc),
            ("tail", MAX_SAMPLES - COUNT, tail_crc),
            ("guard", 16, guard_crc),
        )
        scan_start = point_start + 10
        for kind, words, checksum in scans:
            prefix = f"{point}_{kind}_"
            lifecycle.update({
                prefix + "start_us": scan_start,
                prefix + "end_us": scan_start + 10,
                prefix + "words": words,
                prefix + "mismatches": 0,
                prefix + "first": 0xFFFFFFFF,
                prefix + "crc32": checksum,
            })
            scan_start += 20
    lifecycle["lifecycle_gate"] = 0 if fail_lifecycle else 1
    trailer_fields = {**base, **lifecycle}
    hex_fields = {
        key for key in trailer_fields
        if (key in {"nonce", "prefill", "saved_crc_before_off", "saved_crc_after_off"} or
            key.endswith("_crc32") or key.endswith("_first"))
    }
    trailer = "RAW32END " + " ".join(
        f"{key}={trailer_fields[key]:03X}" if key == "prefill" else
        f"{key}={trailer_fields[key]:08X}" if key in hex_fields else
        f"{key}={trailer_fields[key]}"
        for key in END_FIELDS + LIFECYCLE_END_FIELDS
    ) + "\n"
    frame = (
        f"RAW32DATA {COUNT} {payload_crc:08x} 600 120\n".encode("ascii") +
        payload + trailer.encode("ascii")
    )
    ready = (
        f"RAW32READY seq={sequence} nonce={nonce} count={COUNT} prefill=5AA "
        f"crc32={prefill_crc32(sequence, PREFILL):08X} lease_ms=1500 "
        f"prefill_words={MAX_SAMPLES} prefill_mismatches=0\n"
    ).encode("ascii")
    source_control = {
        "source_alias": "B",
        "source_start_attempted": True,
        "start": {"start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30"},
        "gate_go_admission": {"result": "PASS"},
        "stop_method": "fixed-window-natural-completion",
        "stop": {
            "stop_ack": "TX_STOPPED reason=rawburst-window-complete radio=off",
            "shutdown_checks_passed": True,
            "final_firmware": {"radio": "off", "shutdown_checks_passed": True},
        },
    }
    return smoke.CaptureExchange(
        ready_line=ready, frame=frame, ready_to_go_ms=0.2,
        source_control=source_control,
    )


def snapshot_exchange(nonce: str = NONCE) -> smoke.CaptureExchange:
    extended = lifecycle_exchange(nonce=nonce)
    newline = extended.frame.find(b"\n")
    payload_end = newline + 1 + COUNT * 4
    trailer = extended.frame[payload_end:].decode("ascii").strip()
    fields = dict(token.split("=", 1) for token in trailer.split()[1:])
    base_trailer = "RAW32END " + " ".join(
        f"{key}={fields[key]}" for key in END_FIELDS
    ) + "\n"
    return smoke.CaptureExchange(
        ready_line=extended.ready_line,
        frame=extended.frame[:payload_end] + base_trailer.encode("ascii"),
        ready_to_go_ms=extended.ready_to_go_ms,
        source_control=extended.source_control,
    )


def receiver_info(version: str, *, radio: str = "off") -> dict[str, object]:
    cpu_mhz, serial_baud = ((160, 460800) if version == "0.1.5"
                            else (80, smoke.BAUD))
    info: dict[str, object] = {
        "firmware": "sdr8266-rawburst", "version": version,
        "chip": "ESP8266EX", "flash_bytes": 4_194_304,
        "cpu_mhz": cpu_mhz, "serial_baud": serial_baud,
        "radio": radio, "channel": 0, "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False, "map_safe": True,
        "encoding": "CAP20-LSB20-S10",
    }
    if version in {smoke.TARGET_VERSION, smoke.LIFECYCLE_VERSION,
                   smoke.LIFECYCLE_V2_VERSION}:
        info.update({
            "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
            "raw32_prepare_go": True,
            "raw32_prefill_patterns": "5AA,A55", "raw32_prefill_echo": True,
            "raw32_prefill_readback": True,
        })
    return info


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
            "shutdown_checks_passed": True, "capabilities": "rawburst-window",
        },
    }


class FakeHardwareOps(smoke.HardwareOps):
    def __init__(self, *, fail_lifecycle: bool = False,
                 fail_restore: bool = False) -> None:
        super().__init__()
        self.events: list[tuple[object, ...]] = []
        self.current_a = "0.1.3"
        self.fail_lifecycle = fail_lifecycle
        self.fail_restore = fail_restore
        self.exchange: smoke.CaptureExchange | None = None

    def validate_identity(self, port: str, identity_sha256: str) -> None:
        self.events.append(("identity", port, identity_sha256))

    def receiver_info(self, alias: str, port: str, identity_sha256: str,
                      baud: int) -> dict[str, object]:
        self.events.append(("info", alias, self.current_a if alias == "A" else baud))
        if alias == "A":
            return receiver_info(self.current_a)
        return receiver_info("0.1.5")

    def source_status(self, port: str, identity_sha256: str,
                      action: str) -> dict[str, object]:
        self.events.append(("source", action))
        return tx_status()

    def read_app_image(self, port: str, identity_sha256: str,
                       byte_count: int) -> dict[str, Any]:
        self.events.append(("readback-before-install", byte_count))
        return {"readback_bytes": byte_count,
                "readback_sha256": smoke.RESTORE_IMAGE_SHA256}

    def install_and_verify(self, port: str, identity_sha256: str,
                           image_path: Path, image_sha256: str,
                           image_bytes: int) -> dict[str, Any]:
        if image_sha256 == self.target_image_sha256:
            self.events.append(("install-target", image_sha256))
            self.current_a = self.target_version
        elif image_sha256 == smoke.RESTORE_IMAGE_SHA256:
            self.events.append(("install-restore", image_sha256))
            if self.fail_restore:
                raise smoke.SmokeError("synthetic restore failure")
            self.current_a = "0.1.3"
        else:
            raise AssertionError(f"unrecognized image pin {image_sha256}")
        return {
            "write_verify": "PASS", "readback_bytes": image_bytes,
            "readback_sha256": image_sha256, "readback_sha256_check": "PASS",
        }

    @property
    def target_image_sha256(self) -> str:
        lifecycle_versions = {smoke.LIFECYCLE_VERSION, smoke.LIFECYCLE_V2_VERSION}
        if self.target_version == smoke.LIFECYCLE_V2_VERSION:
            return smoke.LIFECYCLE_V2_IMAGE_SHA256
        if self.target_version in lifecycle_versions:
            return smoke.LIFECYCLE_IMAGE_SHA256
        return smoke.TARGET_IMAGE_SHA256

    def capture_one(self, port: str, identity_sha256: str, *,
                    source_port: str, source_identity_sha256: str,
                    count: int, prefill: str, nonce: str,
                    on_go_pending, on_source_attempt, on_source_control,
                    on_go_sent, on_go_not_sent) -> smoke.CaptureExchange:
        self.events.append(("capture", count, prefill, source_port))
        exchange = self.exchange or (
            lifecycle_exchange(fail_lifecycle=self.fail_lifecycle, nonce=nonce)
            if self.target_version in {smoke.LIFECYCLE_VERSION,
                                      smoke.LIFECYCLE_V2_VERSION}
            else snapshot_exchange(nonce=nonce))
        on_go_pending()
        on_source_attempt()
        on_source_control(exchange.source_control)
        on_go_sent()
        self.events.append(("source-start",))
        self.events.append(("go",))
        return exchange

    def safe_off_all(self, ports, identities, *, stop_source=False) -> dict[str, Any]:
        self.events.append(("final-off", stop_source))
        return {
            alias: {"result": "PASS", "radio_off_verified": True,
                    "firmware": {"radio": "off"}}
            for alias in "ABC"
        }


def lifecycle_info() -> dict[str, object]:
    return receiver_info(smoke.LIFECYCLE_VERSION)


def lifecycle_v2_info() -> dict[str, object]:
    return receiver_info(smoke.LIFECYCLE_V2_VERSION)


class LifecycleRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(
            dir=ROOT / "evidence" / "physical", prefix=".snapshot-lifecycle-runner-test-")
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def output_path(self, name: str) -> Path:
        return self.root / name

    def test_checksum_sidecar_hash_is_independent_of_checkout_newlines(self) -> None:
        expected = (
            f"{smoke.LIFECYCLE_IMAGE_SHA256}  "
            f"{smoke.LIFECYCLE_IMAGE_REL.name}\n"
        ).encode("ascii")
        with tempfile.TemporaryDirectory() as directory:
            lf_path = Path(directory) / "checksum-lf.sha256"
            crlf_path = Path(directory) / "checksum-crlf.sha256"
            lf_path.write_bytes(expected)
            crlf_path.write_bytes(expected.replace(b"\n", b"\r\n"))
            self.assertEqual(smoke._sha256_lf_text(lf_path),
                             smoke.LIFECYCLE_CHECKSUM_SHA256)
            self.assertEqual(smoke._sha256_lf_text(crlf_path),
                             smoke.LIFECYCLE_CHECKSUM_SHA256)

    def test_candidate_profile_is_accepted_and_other_versions_are_refused(self) -> None:
        info = lifecycle_info()
        self.assertIsNone(smoke._target_profile_problem(
            info, target_version=smoke.LIFECYCLE_VERSION))
        self.assertIn("version", smoke._target_profile_problem(
            info, target_version=smoke.TARGET_VERSION) or "")
        self.assertIsNone(smoke._receiver_off_identity_problem(
            info, alias="A", version=smoke.LIFECYCLE_VERSION,
            host_baud=smoke.BAUD))

        ops = smoke.HardwareOps()
        ops.validate_identity = mock.Mock()
        ops.off_receiver = mock.Mock(return_value={
            "result": "PASS", "radio_off_verified": True,
        })
        ops.source_status = mock.Mock(return_value=tx_status())
        states = ops.safe_off_all(PORTS, IDENTITIES)
        self.assertEqual(states["A"]["result"], "PASS")
        allowed = ops.off_receiver.call_args_list[0].args[4]
        self.assertIn(smoke.LIFECYCLE_VERSION, allowed)

        v2_info = lifecycle_v2_info()
        self.assertIsNone(smoke._target_profile_problem(
            v2_info, target_version=smoke.LIFECYCLE_V2_VERSION))
        self.assertIsNone(smoke._receiver_off_identity_problem(
            v2_info, alias="A", version=smoke.LIFECYCLE_V2_VERSION,
            host_baud=smoke.BAUD))
        ops.off_receiver.reset_mock()
        ops.safe_off_all(PORTS, IDENTITIES)
        allowed_v2 = ops.off_receiver.call_args_list[0].args[4]
        self.assertIn(smoke.LIFECYCLE_V2_VERSION, allowed_v2)

    def test_lifecycle_v2_artifact_receipt_is_exactly_pinned(self) -> None:
        artifacts = smoke._validate_artifacts(smoke.LIFECYCLE_V2_PROFILE)
        self.assertEqual(artifacts["target_profile"], "lifecycle-v2")
        self.assertEqual(artifacts["target_version"], smoke.LIFECYCLE_V2_VERSION)
        self.assertEqual(artifacts["target_image_sha256"], smoke.LIFECYCLE_V2_IMAGE_SHA256)
        self.assertEqual(artifacts["target_build_receipt_sha256"],
                         smoke.LIFECYCLE_V2_BUILD_RECEIPT_SHA256)
        self.assertEqual(artifacts["target_lifecycle_gate_sha256"],
                         smoke.LIFECYCLE_V2_GATE_SHA256)
        self.assertEqual(artifacts["target_lifecycle_test_sha256"],
                         smoke.LIFECYCLE_V2_TEST_SHA256)

    def test_lifecycle_v2_pin_failure_happens_before_device_io(self) -> None:
        ops = FakeHardwareOps()
        original_sha256 = smoke._sha256

        def mismatch_candidate_image(path: Path) -> str:
            if Path(path).resolve() == smoke._repo_path(smoke.LIFECYCLE_V2_IMAGE_REL).resolve():
                return "0" * 64
            return original_sha256(path)

        with mock.patch.object(smoke, "_sha256", side_effect=mismatch_candidate_image):
            with self.assertRaisesRegex(smoke.SmokeError,
                                        "pinned lifecycle candidate image"):
                smoke.run_smoke(
                    self.output_path("v2-pin-failure"), PORTS, IDENTITIES,
                    ops=ops, nonce=NONCE, authorize_bounded_tx=True,
                    profile="lifecycle-v2")
        self.assertEqual(ops.events, [])

    def test_artifact_pin_failure_happens_before_any_device_io(self) -> None:
        ops = FakeHardwareOps()
        original_sha256 = smoke._sha256

        def mismatch_candidate_image(path: Path) -> str:
            if Path(path).resolve() == smoke._repo_path(smoke.LIFECYCLE_IMAGE_REL).resolve():
                return "0" * 64
            return original_sha256(path)

        with mock.patch.object(smoke, "_sha256", side_effect=mismatch_candidate_image):
            with self.assertRaisesRegex(smoke.SmokeError,
                                        "pinned lifecycle candidate image"):
                smoke.run_smoke(
                    self.output_path("pin-failure"), PORTS, IDENTITIES,
                    ops=ops, nonce=NONCE, authorize_bounded_tx=True,
                    profile="lifecycle")
        self.assertEqual(ops.events, [])

    def test_strict_extended_parser_keeps_snapshot_gates_and_lifecycle_fields(self) -> None:
        exchange = lifecycle_exchange()
        ready = parse_ready_line(
            exchange.ready_line, requested_count=COUNT,
            requested_nonce=NONCE, requested_prefill="5AA")
        parsed = parse_capture_frame(
            exchange.frame, ready, go_sequence=ready.sequence,
            go_nonce=NONCE, expected_count=COUNT,
            extra_end_fields=LIFECYCLE_END_FIELDS)
        self.assertEqual(parsed.acquisition_integrity.result, "PASS")
        self.assertEqual(parsed.snapshot_stability.result, "PASS")
        self.assertEqual(parsed.trailer["life100_gate"], 1)
        with self.assertRaisesRegex(ValueError, "RAW32END fields differ"):
            parse_capture_frame(
                exchange.frame, ready, go_sequence=ready.sequence,
                go_nonce=NONCE, expected_count=COUNT)

    def test_delayed_data_header_still_consumes_natural_stop_once(self) -> None:
        payload = b"\x93\x21\x07\xc4" * COUNT
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        ready = (
            f"RAW32READY seq={SEQUENCE} nonce={NONCE} count={COUNT} prefill=5AA "
            f"crc32={prefill_crc32(SEQUENCE, PREFILL):08X} lease_ms=1500 "
            f"prefill_words={MAX_SAMPLES} prefill_mismatches=0\n"
        ).encode("ascii")
        trailer = f"RAW32END seq={SEQUENCE} nonce={NONCE}\n".encode("ascii")
        data_header = f"RAW32DATA {COUNT} {crc:08x} 600 120\n".encode("ascii")

        class FakeSerial:
            def __init__(self, *, receiver: bool) -> None:
                self.receiver = receiver
                self.buffer = bytearray()
                self.writes: list[bytes] = []
                self.go_time: float | None = None
                self.delayed_data_supplied = False

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def reset_input_buffer(self) -> None:
                self.buffer.clear()

            def write(self, data: bytes) -> int:
                self.writes.append(data)
                if data.startswith(b"INIT "):
                    self.buffer.extend(b"INIT ok channel=1 rx_pll_offset_units=0 pll_readback=false\n")
                elif data.startswith(b"RAW32 PREPARE "):
                    self.buffer.extend(ready)
                elif data.startswith(b"RAW32 GO "):
                    self.go_time = time.monotonic()
                return len(data)

            def flush(self) -> None:
                pass

            def read(self, size: int = 1) -> bytes:
                if (self.receiver and self.go_time is not None and
                        not self.delayed_data_supplied):
                    time.sleep(0.12)
                    self.delayed_data_supplied = True
                    self.buffer.extend(data_header + payload + trailer)
                amount = min(size, len(self.buffer))
                result = bytes(self.buffer[:amount])
                del self.buffer[:amount]
                return result

            @property
            def in_waiting(self) -> int:
                return len(self.buffer)

        receiver = FakeSerial(receiver=True)
        source = FakeSerial(receiver=False)
        events: list[str] = []
        finish_after_delayed_header: list[bool] = []
        peer = mock.Mock()
        peer.preflight.return_value = {"result": "PASS"}
        peer.start.side_effect = lambda: events.append("start") or {
            "start_ack": "TX_STARTING mode=rawburst-window pulse_ms=30"
        }
        peer.verify_capture_gate.side_effect = lambda: {
            "remaining_us_lower_bound_at_host_reply": 30_000,
            "_host_reply_monotonic_ns": time.perf_counter_ns(),
        }
        def finish_peer():
            events.append("natural-stop")
            finish_after_delayed_header.append(receiver.delayed_data_supplied)
            return {
                "stop_ack": "TX_STOPPED reason=rawburst-window-complete radio=off",
                "shutdown_checks_passed": True,
                "final_firmware": {"radio": "off", "shutdown_checks_passed": True},
            }

        peer.finish.side_effect = finish_peer
        peer.abort.return_value = {"radio_off_verified": True}
        ops = smoke.HardwareOps()
        ops.target_version = smoke.LIFECYCLE_VERSION
        with (mock.patch.object(
                smoke.serialbench, "_connect",
                side_effect=lambda port, *_a, **_k:
                    nullcontext(receiver if port == PORTS["A"] else source)),
              mock.patch.object(smoke.serialbench,
                                "validate_candidate_fingerprint", return_value=None),
              mock.patch.object(smoke.rawburst_capture,
                                "_request_rawburst_info", return_value=lifecycle_info()),
              mock.patch.object(smoke.rawburst_capture,
                                "FixedToneburstPeer", return_value=peer)):
            exchange = ops.capture_one(
                PORTS["A"], IDENTITIES["A"],
                source_port=PORTS["B"], source_identity_sha256=IDENTITIES["B"],
                count=COUNT, prefill="5AA", nonce=NONCE,
                on_go_pending=lambda: events.append("go-pending"),
                on_source_attempt=lambda: events.append("source-attempt"),
                on_source_control=lambda _value: None,
                on_go_sent=lambda: events.append("go-sent"),
                on_go_not_sent=lambda: events.append("go-withheld"),
            )

        self.assertGreaterEqual(time.monotonic() - (receiver.go_time or 0), 0.1)
        self.assertEqual(sum(write.startswith(b"RAW32 GO ") for write in receiver.writes), 1)
        self.assertEqual(sum(write.startswith(b"RAW32 PREPARE ") for write in receiver.writes), 1)
        self.assertEqual(peer.start.call_count, 1)
        self.assertEqual(peer.finish.call_count, 1)
        self.assertEqual(peer.abort.call_count, 0)
        self.assertEqual(events.count("start"), 1)
        self.assertEqual(events.count("natural-stop"), 1)
        self.assertEqual(finish_after_delayed_header, [True])
        self.assertLess(events.index("go-sent"), events.index("natural-stop"))
        self.assertEqual(exchange.frame, data_header + payload + trailer)

    def test_lifecycle_failure_still_restores_and_final_offs(self) -> None:
        ops = FakeHardwareOps(fail_lifecycle=True)
        with mock.patch.object(smoke, "_validate_artifacts",
                               side_effect=lambda profile: smoke._validate_lifecycle_artifacts()):
            receipt = smoke.run_smoke(
                self.output_path("lifecycle-fail"), PORTS, IDENTITIES,
                ops=ops, nonce=NONCE, authorize_bounded_tx=True,
                profile="lifecycle")

        self.assertEqual(receipt["lifecycle_gate"]["result"], "FAIL")
        self.assertEqual(receipt["acquisition_integrity"]["result"], "PASS")
        self.assertEqual(receipt["snapshot_stability"]["result"], "PASS")
        self.assertEqual(receipt["capture_command_count"], 1)
        self.assertEqual(receipt["source_start_command_count"], 1)
        self.assertEqual(receipt["result"], "FAIL")
        self.assertFalse(receipt["restore_required"])
        self.assertTrue(receipt["all_devices_radio_off_verified"])
        self.assertEqual(sum(event[0] == "install-target" for event in ops.events), 1)
        self.assertEqual(sum(event[0] == "install-restore" for event in ops.events), 1)
        self.assertEqual(sum(event[0] == "final-off" for event in ops.events), 1)

    def test_lifecycle_v2_profile_uses_its_pinned_gate_and_restores(self) -> None:
        ops = FakeHardwareOps()
        with mock.patch.object(
                smoke, "_validate_artifacts",
                side_effect=lambda profile: smoke._validate_lifecycle_artifacts(profile)):
            receipt = smoke.run_smoke(
                self.output_path("lifecycle-v2"), PORTS, IDENTITIES,
                ops=ops, nonce=NONCE, authorize_bounded_tx=True,
                profile="lifecycle-v2")

        self.assertEqual(receipt["schema"], smoke.LIFECYCLE_V2_SCHEMA)
        self.assertEqual(receipt["target_profile"], "lifecycle-v2")
        self.assertEqual(receipt["target_profile_version"], smoke.LIFECYCLE_V2_VERSION)
        self.assertEqual(receipt["artifacts"]["target_image_sha256"],
                         smoke.LIFECYCLE_V2_IMAGE_SHA256)
        self.assertEqual(receipt["lifecycle_gate"]["result"], "PASS")
        self.assertEqual(receipt["acquisition_integrity"]["result"], "PASS")
        self.assertEqual(receipt["snapshot_stability"]["result"], "PASS")
        self.assertEqual(receipt["capture_command_count"], 1)
        self.assertEqual(receipt["source_start_command_count"], 1)
        self.assertEqual(receipt["result"], "PASS")
        self.assertFalse(receipt["restore_required"])
        self.assertTrue(receipt["all_devices_radio_off_verified"])

    def test_invalid_extended_trailer_is_not_run_and_still_restores(self) -> None:
        ops = FakeHardwareOps()
        exchange = lifecycle_exchange()
        newline = exchange.frame.find(b"\n")
        payload_end = newline + 1 + COUNT * 4
        bad_frame = (exchange.frame[:payload_end] +
                     exchange.frame[payload_end:-1] + b" unknown=1\n")
        ops.exchange = smoke.CaptureExchange(
            ready_line=exchange.ready_line, frame=bad_frame,
            ready_to_go_ms=exchange.ready_to_go_ms,
            source_control=exchange.source_control,
        )
        with mock.patch.object(smoke, "_validate_artifacts",
                               side_effect=lambda profile: smoke._validate_lifecycle_artifacts()):
            receipt = smoke.run_smoke(
                self.output_path("invalid-lifecycle-trailer"), PORTS, IDENTITIES,
                ops=ops, nonce=NONCE, authorize_bounded_tx=True,
                profile="lifecycle")

        self.assertEqual(receipt["lifecycle_gate"]["result"], "NOT_RUN")
        self.assertEqual(receipt["lifecycle_gate"]["failures"],
                         ["lifecycle_frame_parse_failed"])
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["capture_command_count"], 1)
        self.assertEqual(receipt["source_start_command_count"], 1)
        self.assertFalse(receipt["restore_required"])
        self.assertTrue(receipt["all_devices_radio_off_verified"])
        self.assertEqual(sum(event[0] == "install-restore" for event in ops.events), 1)

    def test_default_snapshot_profile_remains_the_default(self) -> None:
        ops = FakeHardwareOps()
        with mock.patch.object(smoke, "_validate_artifacts", return_value={
                "target_image_sha256": smoke.TARGET_IMAGE_SHA256,
                "restore_image_sha256": smoke.RESTORE_IMAGE_SHA256}) as validate:
            receipt = smoke.run_smoke(
                self.output_path("default-snapshot"), PORTS, IDENTITIES,
                ops=ops, nonce=NONCE, authorize_bounded_tx=True)
        validate.assert_called_once_with()
        self.assertEqual(receipt["schema"], smoke.SCHEMA)
        self.assertEqual(receipt["target_profile"], "snapshot")
        self.assertEqual(receipt["target_profile_version"], smoke.TARGET_VERSION)
        self.assertNotIn("lifecycle_gate", receipt)
        self.assertEqual(receipt["result"], "PASS")

    def test_restore_only_rejects_profile_mismatch_before_io(self) -> None:
        ops = FakeHardwareOps(fail_restore=True)
        with mock.patch.object(smoke, "_validate_artifacts",
                               side_effect=lambda profile: smoke._validate_lifecycle_artifacts()):
            receipt = smoke.run_smoke(
                self.output_path("pending-lifecycle-restore"), PORTS, IDENTITIES,
                ops=ops, nonce=NONCE, authorize_bounded_tx=True,
                profile="lifecycle")
        self.assertTrue(receipt["restore_required"])
        ops.events.clear()
        with self.assertRaisesRegex(smoke.SmokeError, "requested profile differs"):
            smoke.restore_only(self.output_path("pending-lifecycle-restore"),
                               ops=ops, expected_profile="snapshot")
        self.assertEqual(ops.events, [])
        ops.fail_restore = False
        recovered = smoke.restore_only(
            self.output_path("pending-lifecycle-restore"), ops=ops,
            expected_profile="lifecycle")
        self.assertEqual(recovered["restore_only_result"], "PASS")
        self.assertFalse(recovered["restore_required"])

    def test_lifecycle_v2_restore_only_checks_profile_before_recovery_io(self) -> None:
        ops = FakeHardwareOps(fail_restore=True)
        with mock.patch.object(
                smoke, "_validate_artifacts",
                side_effect=lambda profile: smoke._validate_lifecycle_artifacts(profile)):
            receipt = smoke.run_smoke(
                self.output_path("pending-v2-restore"), PORTS, IDENTITIES,
                ops=ops, nonce=NONCE, authorize_bounded_tx=True,
                profile="lifecycle-v2")
        self.assertTrue(receipt["restore_required"])
        ops.events.clear()
        with self.assertRaisesRegex(smoke.SmokeError, "requested profile differs"):
            smoke.restore_only(self.output_path("pending-v2-restore"), ops=ops,
                               expected_profile="lifecycle")
        self.assertEqual(ops.events, [])

        ops.fail_restore = False
        recovered = smoke.restore_only(
            self.output_path("pending-v2-restore"), ops=ops,
            expected_profile="lifecycle-v2")
        self.assertEqual(recovered["restore_only_result"], "PASS")
        self.assertEqual(recovered["schema"], smoke.LIFECYCLE_V2_SCHEMA)
        self.assertFalse(recovered["restore_required"])


if __name__ == "__main__":
    unittest.main()
