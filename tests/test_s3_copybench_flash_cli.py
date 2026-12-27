import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
import importlib.util
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
FLASH_TOOL = ROOT / "specimens" / "s3-spool" / "tools" / "flash_s3_app.py"
FLASH_SPEC = importlib.util.spec_from_file_location("s3_flash_s3_app", FLASH_TOOL)
FLASH = importlib.util.module_from_spec(FLASH_SPEC)
assert FLASH_SPEC is not None and FLASH_SPEC.loader is not None
FLASH_SPEC.loader.exec_module(FLASH)


class S3CopybenchFlashCliTests(unittest.TestCase):
    def test_v4430_interrupt_status_profile_is_accepted_and_caps_are_verified(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-state-registers-1752-post-result-"
            "gdma-interrupt-status-strict-idle-rx-reset-v3.18-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.43.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-state-registers-1752-post-result-"
            "gdma-interrupt-status-strict-idle-rx-reset-v3.18-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

        caps = " ".join((
            "COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL",
            "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
            "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
            "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
        ))
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({"revision": expected, "profile": FLASH.EXPECTED_PROFILE}),
            "CAPS": f"CAPS SAFEINFO {caps}",
            "INFO?": "MCOPY " + json.dumps({
                "profile": expected,
                "radio_initialized": False,
                "psram_initialized": True,
                "psram_bytes": 2_097_152,
            }),
        }

        class FakeSerial:
            def __init__(self, **kwargs):
                self.reply = b""
                self.dtr = False
                self.rts = False

            def open(self):
                pass

            def close(self):
                pass

            def reset_input_buffer(self):
                pass

            def write(self, payload):
                command = payload.decode("ascii").strip()
                self.reply = (responses[command] + "\r\n").encode("ascii")
                return len(payload)

            def flush(self):
                pass

            def readline(self):
                reply, self.reply = self.reply, b""
                return reply

        enrolled_port = SimpleNamespace(device="COM16")
        with patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=FakeSerial)}):
            with patch.object(FLASH, "enrolled_port", return_value=(object(), enrolled_port)):
                result = FLASH.verify_application("S3-A", {}, capability, Path("."))
        self.assertEqual(result[0], "COM16")
        self.assertIn("COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL", result[2])

    def test_v440_state_register_profile_is_accepted_and_caps_are_verified(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-state-registers-1752-capture-v3.18-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.40.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-state-registers-1752-capture-v3.18-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

        caps = " ".join((
            "COPYBENCH_V4400_GDMA_STATE_REGISTERS_1752_V318_CONTROL",
            "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
            "COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL",
            "COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL",
            "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL",
            "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
            "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
            "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
            "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
            "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
            "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
            "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
            "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
        ))
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({"revision": expected, "profile": FLASH.EXPECTED_PROFILE}),
            "CAPS": f"CAPS {caps}",
            "INFO?": "MCOPY " + json.dumps({
                "profile": expected,
                "radio_initialized": False,
                "psram_initialized": True,
                "psram_bytes": 2_097_152,
            }),
        }

        class FakeSerial:
            def __init__(self, **kwargs):
                self.reply = b""
                self.dtr = False
                self.rts = False

            def open(self):
                pass

            def close(self):
                pass

            def reset_input_buffer(self):
                pass

            def write(self, payload):
                command = payload.decode("ascii").strip()
                self.reply = (responses[command] + "\r\n").encode("ascii")
                return len(payload)

            def flush(self):
                pass

            def readline(self):
                reply, self.reply = self.reply, b""
                return reply

        enrolled_port = SimpleNamespace(device="COM16")
        with patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=FakeSerial)}):
            with patch.object(FLASH, "enrolled_port", return_value=(object(), enrolled_port)):
                result = FLASH.verify_application("S3-A", {}, capability, Path("."))
        self.assertEqual(result[0], "COM16")
        self.assertIn("COPYBENCH_V4400_GDMA_STATE_REGISTERS_1752_V318_CONTROL", result[2])

    def test_v4401_compact_caps_profile_is_accepted_and_caps_are_verified(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.40.1-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertTrue(args.preflight_only)

        caps = "CAPS SAFEINFO COPYBENCH_V4401_GDMA_STATE_REGISTERS_1752_V318_COMPACT_CAPS COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED"
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({"revision": expected, "profile": FLASH.EXPECTED_PROFILE}),
            "CAPS": caps,
            "INFO?": "MCOPY " + json.dumps({
                "profile": expected,
                "radio_initialized": False,
                "psram_initialized": True,
                "psram_bytes": 2_097_152,
            }),
        }

        class FakeSerial:
            def __init__(self, **kwargs):
                self.reply = b""
                self.dtr = False
                self.rts = False

            def open(self):
                pass

            def close(self):
                pass

            def reset_input_buffer(self):
                pass

            def write(self, payload):
                command = payload.decode("ascii").strip()
                self.reply = (responses[command] + "\r\n").encode("ascii")
                return len(payload)

            def flush(self):
                pass

            def readline(self):
                reply, self.reply = self.reply, b""
                return reply

        enrolled_port = SimpleNamespace(device="COM16")
        with patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=FakeSerial)}):
            with patch.object(FLASH, "enrolled_port", return_value=(object(), enrolled_port)):
                result = FLASH.verify_application("S3-A", {}, capability, Path("."))
        self.assertEqual(result[0], "COM16")
        self.assertIn("COPYBENCH_V4401_GDMA_STATE_REGISTERS_1752_V318_COMPACT_CAPS", result[2])

    def test_v438_observer_ab_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.38.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v439_descriptor_ownership_profile_and_caps_are_verified(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.39.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability, "--output", "receipt.json",
        ]):
            self.assertEqual(FLASH.parse_args().capability_mode, capability)

        prior_caps = [
            "COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL",
            "COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL",
            "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL",
            "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
            "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
            "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
            "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
            "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
            "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
        ]
        caps = " ".join([
            "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
            *prior_caps,
            "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
            "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
        ])
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({
                "revision": FLASH.COPYBENCH_INFO_PROFILES[capability],
                "profile": FLASH.EXPECTED_PROFILE,
            }),
            "CAPS": f"CAPS {caps}",
            "INFO?": "MCOPY " + json.dumps({
                "profile": FLASH.COPYBENCH_INFO_PROFILES[capability],
                "radio_initialized": False,
                "psram_initialized": True,
                "psram_bytes": 2_097_152,
            }),
        }

        class FakeSerial:
            def __init__(self, **kwargs):
                self.reply = b""
                self.port = None
                self.dtr = False
                self.rts = False

            def open(self):
                pass

            def close(self):
                pass

            def reset_input_buffer(self):
                pass

            def write(self, payload):
                command = payload.decode("ascii").strip()
                self.reply = (responses[command] + "\r\n").encode("ascii")
                return len(payload)

            def flush(self):
                pass

            def readline(self):
                reply, self.reply = self.reply, b""
                return reply

        enrolled_port = SimpleNamespace(device="COM27")
        with patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=FakeSerial)}):
            with patch.object(FLASH, "enrolled_port", return_value=(object(), enrolled_port)):
                result = FLASH.verify_application("S3-B", {}, capability, Path("."))
        self.assertEqual(result[0], "COM27")
        self.assertIn("COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL", result[2])

    def test_v427_running_caps_are_checked_without_uninitialized_state(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-history-window-relocation-v3.7-control"
        )
        caps = " ".join((
            "COPYBENCH_V4270_OP651_HISTORY_WINDOW_RELOCATION_V37_CONTROL",
            "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
            "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
            "OP651TARGET652", "OP651MATCHED",
        ))
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({
                "revision": FLASH.COPYBENCH_INFO_PROFILES[capability],
                "profile": FLASH.EXPECTED_PROFILE,
            }),
            "CAPS": f"CAPS {caps}",
            "INFO?": "MCOPY " + json.dumps({
                "profile": FLASH.COPYBENCH_INFO_PROFILES[capability],
                "radio_initialized": False,
                "psram_initialized": True,
                "psram_bytes": 2_097_152,
            }),
        }

        class FakeSerial:
            def __init__(self, **kwargs):
                self.reply = b""
                self.port = None
                self.dtr = False
                self.rts = False

            def open(self):
                pass

            def close(self):
                pass

            def reset_input_buffer(self):
                pass

            def write(self, payload):
                command = payload.decode("ascii").strip()
                self.reply = (responses[command] + "\r\n").encode("ascii")
                return len(payload)

            def flush(self):
                pass

            def readline(self):
                reply, self.reply = self.reply, b""
                return reply

        enrolled_port = SimpleNamespace(device="COM27")
        with patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=FakeSerial)}):
            with patch.object(FLASH, "enrolled_port", return_value=(object(), enrolled_port)):
                result = FLASH.verify_application("S3-B", {}, capability, Path("."))
        self.assertEqual(result[0], "COM27")
        self.assertIn("COPYBENCH_V4270_OP651_HISTORY_WINDOW_RELOCATION_V37_CONTROL", result[2])

    def test_v427_history_window_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-history-window-relocation-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.27.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-history-window-relocation-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v428_head_pitch_window_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-head-pitch-window-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.28.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-head-pitch-window-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v429_runtime_history_window_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-crossover-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.29.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-crossover-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v431_poststart_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-poststart-1752-capture-v3.9-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-poststart-1752-capture-v3.9-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v432_pre_tx_fifo_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.32.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v433_tx_start_fifo_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.33.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v426_local_history_order_profile_is_accepted_for_candidate_and_preflight(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-local-history-order-crossover-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.26.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "op651-local-history-order-crossover-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, capability)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v425_matched_predecessor_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-fixed-op651-op652-"
            "matched-predecessor-crossover-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.25.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-fixed-op651-op652-"
            "matched-predecessor-crossover-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability, "--output", "receipt.json",
        ]):
            self.assertEqual(FLASH.parse_args().capability_mode, capability)

    def test_v424_fixed_target_prefix_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-fixed-op652-target-"
            "op651-prefix-crossover-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.24.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-fixed-op652-target-"
            "op651-prefix-crossover-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability, "--output", "receipt.json",
        ]):
            self.assertEqual(FLASH.parse_args().capability_mode, capability)

    def test_v423_prefix_crossover_ack_polling_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-"
            "op651-prefix-crossover-ack-polling-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.23.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-"
            "op651-prefix-crossover-ack-polling-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability, "--output", "receipt.json",
        ]):
            self.assertEqual(FLASH.parse_args().capability_mode, capability)

    def test_v422_prefix_crossover_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-"
            "op651-prefix-crossover-transaction-geometry-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.22.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-"
            "op651-prefix-crossover-transaction-geometry-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability, "--output", "receipt.json",
        ]):
            self.assertEqual(FLASH.parse_args().capability_mode, capability)

    def test_v418_runtime_phase_address_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_v419_runtime_phase_sweep_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-phase-sweep-84-117-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-phase-sweep-84-117-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_v420_runtime_stride_rotation_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.20.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_v4201_transaction_geometry_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-"
            "transaction-geometry-v3.7-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-"
            "transaction-geometry-v3.7-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability, "--output", "receipt.json",
        ]):
            self.assertEqual(FLASH.parse_args().capability_mode, capability)

    def test_v421_phase_preserving_rotation_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
            "post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)
        with patch.object(sys, "argv", [
            str(FLASH_TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", capability, "--output", "receipt.json",
        ]):
            self.assertEqual(FLASH.parse_args().capability_mode, capability)

    def test_v41_no_reset_internal_canary_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-internal-canary-no-reset-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-internal-canary-no-reset-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_v40_boundary_internal_canary_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-internal-canary-control"
        )
        expected = (
            "s3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-internal-canary-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_v39_boundary_state_snapshot_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-state-snapshot-control"
        )
        expected = (
            "s3-quad-psram-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-boundary-state-snapshot-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_v37_no_reset_capability_profile_is_exact(self):
        capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-no-reset-control"
        )
        expected = (
            "s3-quad-psram-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-"
            "source1-rotate8-origin24-no-reset-control"
        )
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_raw_status_capability_mode_is_accepted(self):
        result = subprocess.run(
            [sys.executable, str(FLASH_TOOL), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("copybench-gdma-raw-status", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame", result.stdout)
        self.assertIn("copybench-gdma-aligned-psram", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-live-status", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-status", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-backlog-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-aligned-destination-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phase28-destination-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phase28-guard-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control", result.stdout)
        self.assertIn("copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control", result.stdout)

    def test_channelreset_interval_backlog4_profile_is_exact(self):
        capability = "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control"
        expected = "s3-quad-psram-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control"
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_unrecognized_channelreset_interval_capability_is_rejected_before_io(self):
        invalid_capability = (
            "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-"
            "origin24-channelreset-interval-backlog4-control-unknown"
        )
        result = subprocess.run(
            [sys.executable, str(FLASH_TOOL),
             "--board-id", "S3-B", "--board-manifest", "unused.json",
             "--identity-map", "unused.json", "--image", "unused.bin",
             "--sha256", "0" * 64, "--capability-mode", invalid_capability,
             "--output", "unused-receipt.json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid choice", result.stderr)
        self.assertIn(invalid_capability, result.stderr)

    def test_channelreset_each_backlog4_profile_is_exact(self):
        capability = "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control"
        expected = "s3-quad-psram-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control"
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_channelrecreate_groupkeeper_profile_is_exact(self):
        capability = "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control"
        expected = "s3-quad-psram-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control"
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[capability], expected)

    def test_copybench_postflash_verification_profiles_are_exact(self):
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame"],
            "s3-quad-psram-copybench-1.0.1-gdma-freeze-frame",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-raw-status"],
            "s3-quad-psram-copybench-0.9.0-gdma-raw-status",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-aligned-psram"],
            "s3-quad-psram-copybench-1.1.0-aligned-psram",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null"],
            "s3-quad-psram-copybench-1.2.0-rx-null-termination",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-live-status"],
            "s3-quad-psram-copybench-1.3.0-rx-null-live-status",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-status"],
            "s3-quad-psram-copybench-1.4.0-rx-null-extmem-status",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-backlog-control"],
            "s3-quad-psram-copybench-1.5.0-rx-null-extmem-backlog-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-aligned-destination-control"],
            "s3-quad-psram-copybench-1.6.0-rx-null-extmem-aligned-destination-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phase28-destination-control"],
            "s3-quad-psram-copybench-1.7.0-rx-null-extmem-phase28-destination-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phase28-guard-control"],
            "s3-quad-psram-copybench-1.8.0-rx-null-extmem-phase28-guard-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-control"],
            "s3-quad-psram-copybench-1.9.0-rx-null-extmem-phasecycle-gap32-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control"],
            "s3-quad-psram-copybench-2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control"],
            "s3-quad-psram-copybench-2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control"],
            "s3-quad-psram-copybench-2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control"],
            "s3-quad-psram-copybench-2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control"],
            "s3-quad-psram-copybench-2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control"],
            "s3-quad-psram-copybench-2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control"],
            "s3-quad-psram-copybench-2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control"],
            "s3-quad-psram-copybench-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control"],
            "s3-quad-psram-copybench-2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control",
        )
        self.assertEqual(
            FLASH.COPYBENCH_INFO_PROFILES["copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control"],
            "s3-quad-psram-copybench-2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control",
        )


if __name__ == "__main__":
    unittest.main()
