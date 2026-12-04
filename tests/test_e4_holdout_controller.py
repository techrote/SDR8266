from __future__ import annotations

import hashlib
import json
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))

import sdr8266.txcontrol as txcontrol
from sdr8266.ask import ASK_FRAME_PROFILES


def _write_json(path: Path, value: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def _ref(root: Path, path: Path) -> dict[str, str]:
    return {"path": path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _tx_info(version: str = "0.1.16") -> dict:
    return {
        "type": "info", "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
        "version": version, "radio": "off", "tx_window_ms": 0,
        "tone_gate_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False, "manual_mode_off_readback": True,
        "pbus_teardown_ok": True, "wifi_off_readback": True,
        "shutdown_checks_passed": True, "ask": 63, "apwr_code": 32,
        "capabilities": "fixed-ask-frame,fixed-ask-frame-profiles-0-1-2",
    }


def _tx_status(info: dict) -> dict:
    return {
        "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board B",
        "action": "status", "firmware": info, "response": None,
        "radio_off_verified": True, "shutdown_checks_passed": True,
        "tx_clock_readback_available": False,
    }


def _rx_info() -> dict:
    return {
        "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest", "version": "0.1.10",
        "radio": "off", "rx_gain_capture_profile": "sp8esa-rf0-vga0",
        "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0, "rx_pll_offset_units": 0,
    }


def _rawburst_info() -> dict:
    return {
        "chip": "ESP8266EX", "firmware": "sdr8266-rawburst", "version": "0.1.5",
        "serial_baud": 460800, "flash_bytes": 4 * 1024 * 1024, "radio": "off",
    }


def _frozen_test_plan(path: Path) -> tuple[dict, str]:
    source = ROOT / "research" / "receiver-inference-002" / "e4-prospective-holdout-plan.json"
    plan = json.loads(source.read_text(encoding="utf-8"))
    plan["fixed_protocol"]["geometry"]["nearby_power_cable"] = txcontrol.E4_HOLDOUT_NEARBY_POWER_CABLE
    plan["reference_template_sha256"] = txcontrol._canonical_text_sha256(
        (ROOT / "research" / "receiver-inference-002" / "e4-prospective-templates.json").read_bytes()
    )
    encoded = (json.dumps(plan, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    path.write_bytes(encoded)
    digest = txcontrol._canonical_text_sha256(encoded)
    return plan, digest


def _preflight_session(root: Path, plan_hash: str, path: Path) -> dict:
    original = {
        "Board A": ("sdr8266-rawburst", "0.1.3", txcontrol.E4_HOLDOUT_RESTORE_PROFILES["Board A"]["image_sha256"]),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", txcontrol.E4_HOLDOUT_RESTORE_PROFILES["Board B"]["image_sha256"]),
        "Board C": ("sdr8266-rawburst", "0.1.5", txcontrol.E4_HOLDOUT_RESTORE_PROFILES["Board C"]["image_sha256"]),
    }
    boards = {}
    for alias, (firmware, version, image) in original.items():
        board = {
            "device_alias": alias, "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
            "firmware": firmware, "version": version, "radio": "off",
            "app_image_sha256": image,
        }
        if alias == "Board B":
            board["tx_status"] = _tx_status(_tx_info("0.1.18"))
        boards[alias] = board
    state = {
        "schema": "sdr8266-e4-holdout-device-state-v1", "claim_class": "PHYSICAL",
        "result": "PASS", "phase": "preflight", "plan_sha256": plan_hash,
        "created_utc": "2026-12-03T20:00:00+00:00", "boards": boards,
    }
    preflight_path = root / "receipts" / "preflight.json"
    preflight_hash = _write_json(preflight_path, state)

    install_refs = {}
    for alias, firmware, version, target, original_hash in (
        ("Board A", "sdr8266-rx-iqest", "0.1.10", txcontrol.E4_HOLDOUT_TARGET_IMAGES["receiver"],
         txcontrol.E4_HOLDOUT_RESTORE_PROFILES["Board A"]["image_sha256"]),
        ("Board B", "sdr8266-tx-fixed-2412", "0.1.16", txcontrol.E4_HOLDOUT_TARGET_IMAGES["source"],
         txcontrol.E4_HOLDOUT_RESTORE_PROFILES["Board B"]["image_sha256"]),
    ):
        install = {
            "schema": "sdr8266-e4-holdout-install-v1", "claim_class": "PHYSICAL",
            "result": "PASS", "plan_sha256": plan_hash, "device_alias": alias,
            "chip": "ESP8266EX", "firmware": firmware, "version": version,
            "write_result": "PASS", "readback_verified": True,
            "target_image_sha256": target, "readback_image_sha256": target,
            "original_app_image_sha256": original_hash,
        }
        install_path = root / "receipts" / f"{alias.replace(' ', '-').lower()}-install.json"
        _write_json(install_path, install)
        install_refs[alias] = _ref(root, install_path)

    geometry = {
        "station_aliases": {"left": "Board A", "middle": "Board B", "right": "Board C"},
        "receiver_position": "left of middle source by one antenna-centre interval",
        "antenna_center_spacing_cm": 31, "pcb_edge_gap_cm": 29,
        "antenna_traces_same_direction": True, "boards_face": "down",
        "surface": "artexed gypsum board ceiling", "steel_rail_below_cm_approximately": 20,
        "nearby_power_cable": txcontrol.E4_HOLDOUT_NEARBY_POWER_CABLE,
        "cable_route": "USB cables descend together; nearby high-current cable remains as found",
    }
    firmware = {
        "receiver": "sdr8266-rx-iqest 0.1.10",
        "source": "sdr8266-tx-fixed-2412 0.1.16",
        "idle_board_radio_off": True,
        **txcontrol.E4_HOLDOUT_SESSION_IMAGE_FIELDS,
    }
    session = {
        "receiver_board": "Board A", "source_board": "Board B", "idle_board": "Board C",
        "identities_verified": True, "preflight_all_radios_off": True,
        "postrun_all_radios_off": None, "original_images_restored_and_read_back": None,
        "geometry": geometry, "firmware": firmware,
        "preflight_receipt": {"path": "receipts/preflight.json", "sha256": preflight_hash},
        "receiver_install_receipt": install_refs["Board A"],
        "source_install_receipt": install_refs["Board B"],
    }
    document = {
        "schema": "sdr8266-e4-holdout-session-v1", "claim_class": "PHYSICAL",
        "result": "PASS", "plan_sha256": plan_hash, "session": session,
    }
    _write_json(path, document)
    return document


class FakeTxSerial:
    def __init__(self, bad_natural_stop: bool = False):
        self.info = _tx_info()
        self.lines: list[bytes] = []
        self.writes: list[bytes] = []
        self.bad_natural_stop = bad_natural_stop

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def reset_input_buffer(self):
        pass

    def write(self, payload: bytes):
        self.writes.append(payload)
        if payload == b"INFO\n":
            self.lines.insert(0, json.dumps(self.info).encode() + b"\r\n")
        elif payload == b"TX ARM LOW_POWER_ISM_2412\n":
            self.lines.insert(0, b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n")
        elif payload.startswith(b"TX START ASK_LEVEL_FRAME"):
            profile = int(payload.decode().split()[-1]) if b"PROFILE" in payload else 0
            frame = ASK_FRAME_PROFILES[profile].hex()
            self.lines.insert(0, (
                f"TX_STARTING mode=fixed-ask-frame frame_profile_id={profile} frame_hex={frame} bits=40 symbol_ms=30 "
                "ask_mark=32 ask_space=63 space_gate=on gate=ASK max_symbol_lateness_us=500 "
                "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
                "analog_scale_return_code=0 measured_rf_power=false\r\n"
            ).encode())
            if self.bad_natural_stop:
                self.lines.append(b"TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 frame_bits_started=39\r\n")
            else:
                self.lines.append((
                    "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 gate_off_readback=1 "
                    "pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 "
                    f"tx_clock_readback=false tx_mode=fixed-ask-frame frame_profile_id={profile} previous_active=1 "
                    "previous_gate_active=1 frame_bits_started=40 frame_symbol_updates=39 frame_max_symbol_lateness_us=0\r\n"
                ).encode())
        elif payload == b"TX ESTOP\n":
            self.lines.insert(0, (
                b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 "
                b"pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 "
                b"tx_clock_readback=false previous_active=1 previous_gate_active=1\r\n"
            ))
            self.info = _tx_info()

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""


class FakeIdleSerial:
    def __init__(self):
        self.lines: list[bytes] = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def reset_input_buffer(self):
        pass

    def write(self, payload: bytes):
        if payload == b"INFO?\n":
            self.lines.insert(0, b"INFO " + json.dumps(_rawburst_info()).encode() + b"\r\n")

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""


class FakeClock:
    def __init__(self, now: float = 100.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += max(0.0, seconds)


class DelayedNaturalStopFakeTxSerial(FakeTxSerial):
    """TX source that completes its frame 1.2 s after START, under fake time."""

    def __init__(self, clock: FakeClock):
        super().__init__()
        self.clock = clock
        self.timeout = 0.25
        self.stop_due: float | None = None
        self.pending_stop: bytes | None = None

    def write(self, payload: bytes):
        if payload.startswith(b"TX START ASK_LEVEL_FRAME"):
            self.writes.append(payload)
            profile = int(payload.decode().split()[-1]) if b"PROFILE" in payload else 0
            frame = ASK_FRAME_PROFILES[profile].hex()
            self.lines.insert(0, (
                f"TX_STARTING mode=fixed-ask-frame frame_profile_id={profile} frame_hex={frame} bits=40 symbol_ms=30 "
                "ask_mark=32 ask_space=63 space_gate=on gate=ASK max_symbol_lateness_us=500 "
                "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
                "analog_scale_return_code=0 measured_rf_power=false\r\n"
            ).encode())
            self.stop_due = self.clock() + 1.2
            self.pending_stop = (
                "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 gate_off_readback=1 "
                "pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 "
                f"tx_clock_readback=false tx_mode=fixed-ask-frame frame_profile_id={profile} previous_active=1 "
                "previous_gate_active=1 frame_bits_started=40 frame_symbol_updates=39 frame_max_symbol_lateness_us=0\r\n"
            ).encode()
            return
        super().write(payload)

    def readline(self) -> bytes:
        if self.lines:
            return self.lines.pop(0)
        if self.pending_stop is not None and self.stop_due is not None:
            remaining = self.stop_due - self.clock()
            if remaining <= 0:
                line = self.pending_stop
                self.pending_stop = None
                return line
            self.clock.advance(min(0.05, remaining))
        return b""


class EmptyReadFakeSerial:
    def __init__(self, clock: FakeClock):
        self.clock = clock
        self.timeout = 0.25

    def readline(self) -> bytes:
        self.clock.advance(0.05)
        return b""


class E4HoldoutControllerTests(unittest.TestCase):
    def _plan(self, temp: Path) -> tuple[dict, Path, str]:
        plan_path = temp / "plan.json"
        plan, digest = _frozen_test_plan(plan_path)
        return plan, plan_path, digest

    def test_dry_run_preserves_frozen_order_and_opens_no_serial(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            plan, plan_path, digest = self._plan(temp)
            with patch.object(txcontrol, "E4_HOLDOUT_PLAN_SHA256", digest), \
                 patch.object(txcontrol, "_connect", side_effect=AssertionError("serial must stay closed")):
                preview = txcontrol.e4_holdout_dry_run(plan_path, temp / "synthesis", "run-a")
            self.assertEqual(preview["result"], "DRY_RUN")
            self.assertFalse(preview["serial_accessed"])
            self.assertEqual(preview["row_count"], 36)
            self.assertEqual(preview["capture_ids_in_order"], [row["capture_id"] for row in plan["schedule"]])
            self.assertFalse((temp / "synthesis" / "run-a").exists())

    def test_dry_run_reports_output_collisions_without_serial_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            _, plan_path, digest = self._plan(temp)
            out = temp / "synthesis" / "run-a"
            out.mkdir(parents=True)
            (out / "keep.txt").write_text("keep", encoding="utf-8")
            with patch.object(txcontrol, "E4_HOLDOUT_PLAN_SHA256", digest), \
                 patch.object(txcontrol, "_connect", side_effect=AssertionError("serial must stay closed")):
                preview = txcontrol.e4_holdout_dry_run(plan_path, temp / "synthesis", "run-a")
            self.assertEqual(preview["output_collisions"], ["run-a/keep.txt"])

    def test_active_and_off_source_state_receipts_match_reader_contract(self):
        planned_active = {
            "capture_id": "e4h-b01-p2-on", "sequence": 1, "profile": 2,
            "role": "active", "expected_frame_hex": ASK_FRAME_PROFILES[2].hex(),
        }
        control = {
            "start_command_sent": True, "start_verified": True,
            "frame_complete_verified": True, "stop_verified": True,
            "estop_command_sent": False,
        }
        active = txcontrol._e4_row_source_state(
            planned_active, _tx_info(), _tx_info(), control=control,
            command_trace=["TX ARM LOW_POWER_ISM_2412", "TX START ASK_LEVEL_FRAME PROFILE 2"],
        )
        self.assertEqual(active["result"], "PASS")
        self.assertEqual(active["tx_start_count"], 1)
        self.assertEqual(active["phase"], "post_active")
        txcontrol._validate_holdout_row_source_state(active, planned_active, control)

        planned_off = {
            "capture_id": "e4h-b01-p2-off", "sequence": 2, "profile": 2,
            "role": "off", "expected_frame_hex": None,
        }
        off = txcontrol._e4_row_source_state(
            planned_off, _tx_info(), _tx_info(), command_trace=["INFO", "INFO"],
        )
        self.assertEqual(off["result"], "PASS")
        self.assertEqual(off["tx_start_count"], 0)
        self.assertIsNone(off["frame_hex"])
        txcontrol._validate_holdout_row_source_state(off, planned_off, None)

    def test_capture_finalizer_rejects_missing_or_failed_board_c_off_receipts(self):
        plan_path = ROOT / "research/receiver-inference-002/e4-prospective-holdout-plan.json"
        plan, digest = txcontrol.load_e4_holdout_plan(plan_path)
        idle_status = txcontrol._holdout_info_status(
            _rawburst_info(), "Board C", "2026-12-03T00:00:00Z",
        )
        tx_status = txcontrol._holdout_tx_status(_tx_info(), "2026-12-03T00:00:00Z")
        capture_manifest = {
            "schema": "sdr8266-e4-prospective-holdout-capture-incomplete-v1",
            "claim_class": "PHYSICAL", "result": "CAPTURE_COMPLETE_RESTORATION_PENDING",
            "replay_ready": False, "capture_complete": True, "completed_rows": 36,
            "planned_rows": 36, "plan_sha256": digest,
            "schedule_sha256": txcontrol.E4_HOLDOUT_SCHEDULE_SHA256,
            "records": [
                {"capture_id": f"row-{index}",
                 "idle_board_pre_info": copy.deepcopy(idle_status),
                 "idle_board_post_info": copy.deepcopy(idle_status)}
                for index in range(36)
            ],
            "runtime_preflight": {
                "all_radios_off_verified": True, "receiver": _rx_info(),
                "source_status": tx_status, "idle_board": copy.deepcopy(idle_status),
            },
            "runtime_postrun": {
                "all_radios_off_verified": True, "receiver_radio_off_verified": True,
                "source_radio_off_verified": True, "idle_board_radio_off_verified": True,
                "source_status": tx_status, "source_status_receipt": tx_status,
                "idle_board_status": copy.deepcopy(idle_status),
                "receiver_disarm": {
                    "result": "PASS", "sdk_opmode_readback": "off",
                    "firmware": {"radio": "off"},
                },
            },
        }
        templates_path = ROOT / "research/receiver-inference-002/e4-prospective-templates.json"
        with self.subTest("row Board C pre-check"):
            candidate = copy.deepcopy(capture_manifest)
            candidate["records"][0].pop("idle_board_pre_info")
            with self.assertRaisesRegex(ValueError, "row-0 Board C pre-capture status"):
                txcontrol._validate_holdout_capture_manifest(
                    candidate, plan, digest, ROOT, templates_path,
                )
        with self.subTest("runtime Board C post-check"):
            candidate = copy.deepcopy(capture_manifest)
            candidate["runtime_postrun"]["idle_board_radio_off_verified"] = False
            with self.assertRaisesRegex(ValueError, "runtime postrun does not verify all boards"):
                txcontrol._validate_holdout_capture_manifest(
                    candidate, plan, digest, ROOT, templates_path,
                )

    def test_e4_receipt_error_redaction_removes_current_and_usb_identifiers(self):
        detail = txcontrol._holdout_exception_detail(
            RuntimeError(
                r"read failed on COM12 USB\VID_1A86&PID_7523\private-usb-serial "
                "serial_number=SECRET123 chip_id=ABCDEF"
            ),
            ("COM12", "COM24"),
        )
        self.assertNotIn("COM12", detail["message"])
        self.assertNotIn("VID_1A86", detail["message"])
        self.assertNotIn("private-usb-serial", detail["message"])
        self.assertNotIn("SECRET123", detail["message"])
        self.assertNotIn("ABCDEF", detail["message"])
        self.assertIn("<current-port>", detail["message"])
        self.assertIn("<usb-device-id>", detail["message"])
        self.assertIn("serial=<redacted>", detail["message"])

    def test_natural_stop_wait_keeps_reviewed_uart_bound(self):
        self.assertEqual(txcontrol._E4_TX_STOP_UART_MARGIN_S, 0.250)
        self.assertAlmostEqual(
            txcontrol._E4_TX_HARD_GATE_DEADLINE_S
            + txcontrol._E4_TX_STOP_UART_MARGIN_S
            + txcontrol._E4_TX_STOP_MIN_READ_WINDOW_S,
            1.750,
        )
        txcontrol._validate_holdout_natural_stop_wait(
            {"host_natural_stop_wait_timeout_s": 1.75}, "synthetic valid receipt",
        )
        with self.assertRaisesRegex(ValueError, "exceeds the frozen bounded deadline"):
            txcontrol._validate_holdout_natural_stop_wait(
                {"host_natural_stop_wait_timeout_s": 1.751}, "synthetic invalid receipt",
            )

    def test_missing_preflight_proof_fails_before_serial_or_output_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            _, plan_path, digest = self._plan(temp)
            out = temp / "synthesis" / "run-a"
            with patch.object(txcontrol, "E4_HOLDOUT_PLAN_SHA256", digest), \
                 patch.object(txcontrol, "_connect", side_effect=AssertionError("TX serial must stay closed")), \
                 patch.object(txcontrol, "identify_rx", side_effect=AssertionError("RX serial must stay closed")), \
                 patch.object(txcontrol, "capture_rx", side_effect=AssertionError("no RX capture allowed")):
                with self.assertRaisesRegex(ValueError, "requires --session"):
                    txcontrol.capture_e4_holdout_schedule(
                        plan_path, temp / "synthesis", "run-a", "A", "B", "C", None,
                    )
            self.assertFalse(out.exists())

    def test_invalid_preflight_proof_opens_fake_serial_without_any_tx_start(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            _, plan_path, digest = self._plan(temp)
            root = temp / "synthesis"
            session_path = temp / "session.json"
            document = _preflight_session(root, digest, session_path)
            # Keep the referenced receipts intact, but invalidate the explicit
            # all-radios-off assertion. Proof validation must fail closed
            # before any physical serial connection or TX command.
            document["session"]["preflight_all_radios_off"] = False
            _write_json(session_path, document)
            source = FakeTxSerial()
            opened = []

            def connect(*args, **kwargs):
                opened.append((args, kwargs))
                return source

            with patch.object(txcontrol, "E4_HOLDOUT_PLAN_SHA256", digest), \
                 patch.object(txcontrol, "_connect", side_effect=connect), \
                 patch.object(txcontrol, "identify_rx", side_effect=AssertionError("RX serial must stay closed")), \
                 patch.object(txcontrol, "capture_rx", side_effect=AssertionError("no RX capture allowed")):
                with self.assertRaisesRegex(ValueError, "all-off preflight"):
                    txcontrol.capture_e4_holdout_schedule(
                        plan_path, root, "run-invalid-proof", "A", "B", "C", session_path,
                    )

            starts = [write for write in source.writes if write.startswith(b"TX START")]
            self.assertEqual(opened, [])
            self.assertEqual(starts, [])
            self.assertFalse((root / "run-invalid-proof").exists())

    def test_nonempty_output_directory_is_rejected_before_serial(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            _, plan_path, digest = self._plan(temp)
            root = temp / "synthesis"
            session_path = temp / "session.json"
            _preflight_session(root, digest, session_path)
            output = root / "run-a"
            output.mkdir(parents=True)
            keep = output / "keep.txt"
            keep.write_text("keep", encoding="utf-8")
            with patch.object(txcontrol, "E4_HOLDOUT_PLAN_SHA256", digest), \
                 patch.object(txcontrol, "_connect", side_effect=AssertionError("serial must stay closed")):
                with self.assertRaises(FileExistsError):
                    txcontrol.capture_e4_holdout_schedule(
                        plan_path, root, "run-a", "A", "B", "C", session_path,
                    )
            self.assertEqual(keep.read_text(encoding="utf-8"), "keep")

    def test_invalid_natural_stop_estops_and_aborts_schedule_after_first_row(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            plan, plan_path, digest = self._plan(temp)
            root = temp / "synthesis"
            session_path = temp / "session.json"
            _preflight_session(root, digest, session_path)
            source = FakeTxSerial(bad_natural_stop=True)
            idle = FakeIdleSerial()
            capture_calls = []

            def failed_capture(_port, _alias, **kwargs):
                capture_calls.append(kwargs["output_prefix"])
                kwargs["after_capture_request"]()
                raise RuntimeError(
                    r"synthetic RX transfer failure on COM99 USB\VID_1A86&PID_7523\private-usb "
                    "serial_number=SECRET123"
                )

            def connect(port, *_args, **_kwargs):
                return source if port == "B" else idle

            with patch.object(txcontrol, "E4_HOLDOUT_PLAN_SHA256", digest), \
                 patch.object(txcontrol, "validate_candidate"), \
                 patch.object(txcontrol, "identify_rx", return_value=_rx_info()), \
                 patch.object(txcontrol, "_connect", side_effect=connect), \
                 patch.object(txcontrol, "capture_rx", side_effect=failed_capture), \
                 patch.object(txcontrol, "disarm_rx", return_value={
                     "result": "PASS", "sdk_opmode_readback": "off",
                     "firmware": {"radio": "off"},
                 }), \
                 patch.object(txcontrol.time, "sleep"):
                with self.assertRaises(txcontrol.E4HoldoutCaptureError) as raised:
                    txcontrol.capture_e4_holdout_schedule(
                        plan_path, root, "run-failed", "A", "B", "C", session_path,
                    )
            starts = [write for write in source.writes if write.startswith(b"TX START")]
            self.assertEqual(len(capture_calls), 1)
            self.assertEqual(len(starts), 1)
            self.assertIn(b"TX ESTOP\n", source.writes)
            self.assertEqual(raised.exception.manifest["result"], "FAIL")
            self.assertEqual(raised.exception.manifest["completed_rows"], 0)
            self.assertTrue(raised.exception.manifest["runtime_postrun"]["all_radios_off_verified"])
            failure_message = raised.exception.manifest["failure"]["message"]
            self.assertNotIn("COM99", failure_message)
            self.assertNotIn("VID_1A86", failure_message)
            self.assertNotIn("private-usb", failure_message)
            self.assertNotIn("SECRET123", failure_message)

    def test_early_rx_return_waits_for_delayed_natural_stop_without_estop(self):
        clock = FakeClock()
        source = DelayedNaturalStopFakeTxSerial(clock)
        planned = {
            "capture_id": "e4h-b01-p2-on", "sequence": 1, "block": 1,
            "pair_index_in_block": 1, "pair_id": "b01-p2", "profile": 2,
            "role": "active", "active_first": True,
            "expected_frame_hex": ASK_FRAME_PROFILES[2].hex(),
        }
        with tempfile.TemporaryDirectory() as temporary:
            prefix = Path(temporary) / "e4-active"

            def capture_returns_early(*_args, **kwargs):
                kwargs["after_capture_request"]()
                # Simulate RX returning 200 ms after the verified source start;
                # the normal 1.2 s frame stop is still pending.
                clock.advance(0.2)
                return {"result": "PASS", "claim_class": "PHYSICAL"}

            with patch.object(txcontrol.time, "monotonic", side_effect=clock), \
                 patch.object(txcontrol.time, "sleep", side_effect=clock.advance), \
                 patch.object(txcontrol, "capture_rx", side_effect=capture_returns_early):
                result = txcontrol._e4_active_capture(
                    source, "RX", prefix, planned, _tx_info(),
                )

        control = result["control"]
        self.assertIsNone(result["failure"])
        self.assertTrue(control["frame_complete_verified"])
        self.assertTrue(control["stop_verified"])
        self.assertFalse(control["estop_command_sent"])
        self.assertGreater(control["host_natural_stop_wait_elapsed_s"], 0.9)
        self.assertLessEqual(
            control["host_natural_stop_wait_timeout_s"],
            txcontrol._E4_TX_HARD_GATE_DEADLINE_S + txcontrol._E4_TX_STOP_UART_MARGIN_S,
        )
        self.assertIsNotNone(control["host_start_command_to_ack_elapsed_s"])
        self.assertGreater(control["host_start_ack_to_stop_line_elapsed_s"], 1.1)
        self.assertNotIn(b"TX ESTOP\n", source.writes)

    def test_missing_natural_stop_read_is_bounded_and_restores_serial_timeout(self):
        clock = FakeClock()
        source = EmptyReadFakeSerial(clock)
        with patch.object(txcontrol.time, "monotonic", side_effect=clock):
            response, timeout_s, elapsed_s = txcontrol._read_e4_natural_stop(
                source,
                tx_start_verified_monotonic_s=clock(),
                tx_start_command_sent_monotonic_s=clock(),
            )
        self.assertEqual(response, "")
        self.assertEqual(source.timeout, 0.25)
        self.assertAlmostEqual(
            timeout_s,
            txcontrol._E4_TX_HARD_GATE_DEADLINE_S
            + txcontrol._E4_TX_STOP_UART_MARGIN_S
            + txcontrol._E4_TX_STOP_MIN_READ_WINDOW_S,
        )
        self.assertLessEqual(elapsed_s, timeout_s + 0.05)


if __name__ == "__main__":
    unittest.main()
