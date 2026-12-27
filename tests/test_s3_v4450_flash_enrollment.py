import importlib.util
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "specimens" / "s3-spool" / "tools" / "flash_s3_app.py"
SPOOL_TOOLS = TOOL.parent
sys.path.insert(0, str(SPOOL_TOOLS))
SPEC = importlib.util.spec_from_file_location("s3_v4450_flash_s3_app", TOOL)
FLASH = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(FLASH)


CAPABILITY = (
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control"
)
PROFILE = (
    "s3-quad-psram-copybench-4.45.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control"
)


class V4450FlashEnrollmentTests(unittest.TestCase):
    def test_v4450_capability_is_registered_for_candidate_and_restore_checks(self):
        self.assertEqual(FLASH.COPYBENCH_INFO_PROFILES[CAPABILITY], PROFILE)
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", CAPABILITY,
            "--require-current-capability-mode", "baseline", "--preflight-only",
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, CAPABILITY)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertTrue(args.preflight_only)

    def test_v4450_preflight_requires_the_exact_pointer_capture_caps(self):
        caps = " ".join((
            "COPYBENCH_V4450_RX_DONE_POINTER_CAPTURE_AB_1752_V320_CONTROL",
            "RXDONEOBS", "RXDONEPTR",
            "COPYBENCH_V4440_RX_DONE_OBSERVER_AB_1752_V319_CONTROL",
            "COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL",
            "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
            "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
            "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
        ))
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({"revision": PROFILE, "profile": FLASH.EXPECTED_PROFILE}),
            "CAPS": f"CAPS SAFEINFO {caps}",
            "INFO?": "MCOPY " + json.dumps({
                "profile": PROFILE,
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
                result = FLASH.verify_application("S3-A", {}, CAPABILITY, Path("."))
        self.assertEqual(result[0], "COM16")
        self.assertIn("COPYBENCH_V4450_RX_DONE_POINTER_CAPTURE_AB_1752_V320_CONTROL", result[2])


if __name__ == "__main__":
    unittest.main()
