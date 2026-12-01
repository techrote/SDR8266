from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "specimens/tx/src/main.cpp"
PIO_PATH = ROOT / "specimens/tx/platformio.ini"
IMAGE_PATH = ROOT / (
    "dist/tx-armreadback-0.1.21/"
    "sdr8266-tx-fixed-2412-armreadback-0.1.21.bin"
)
RECEIPT_PATH = ROOT / "evidence/build/tx-fixed-2412-armreadback-0.1.21.json"
GLOBAL_CHECKSUMS = ROOT / "dist/SHA256SUMS.txt"
LOCAL_CHECKSUMS = ROOT / "dist/tx-armreadback-0.1.21/SHA256SUMS.txt"


class TxArmReadbackFirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SOURCE_PATH.read_text(encoding="utf-8")
        cls.arm_source = cls.source[
            cls.source.index("void armTx("):cls.source.index("void startTx(")
        ]

    def test_arm_path_records_disable_issue_then_live_gate_register_readback(self) -> None:
        clock_call = self.arm_source.index("setTxClock(0);")
        issued_flag = self.arm_source.index(
            "txClockDisableIssued = true;", clock_call)
        register_read = self.arm_source.index(
            "lastArmToneRegisterReadback = readRegister(kTone1);", issued_flag)
        gate_check = self.arm_source.index(
            "lastArmToneGateOffReadback =", register_read)
        armed_state = self.arm_source.index("txArmed = true;", gate_check)

        self.assertLess(clock_call, issued_flag)
        self.assertLess(issued_flag, register_read)
        self.assertLess(register_read, gate_check)
        self.assertLess(gate_check, armed_state)
        self.assertIn("if (!lastArmToneGateOffReadback)", self.arm_source)
        self.assertIn('"arm_tone_register_readback=0x%08lX "', self.arm_source)
        self.assertIn('"arm_tone_gate_off_readback=%u"', self.arm_source)
        self.assertNotIn("startTx(", self.arm_source)

    def test_info_keeps_clock_state_unavailable_and_reports_arm_snapshot(self) -> None:
        self.assertIn('"tx_clock_readback_available\\":false', self.source)
        self.assertIn('"tx_clock_readback\\":false', self.source)
        self.assertIn('"last_arm_tone_register_readback_valid\\":%s', self.source)
        self.assertIn('"last_arm_tone_register_readback\\":\\"0x%08lX\\"', self.source)
        self.assertIn('"last_arm_tone_gate_off_readback\\":%s', self.source)
        self.assertNotRegex(self.source, r"tx_clock_readback[\"']?\s*=\s*true")

    def test_0_1_21_profile_enables_new_telemetry_only_for_that_target(self) -> None:
        config = PIO_PATH.read_text(encoding="utf-8")
        profile = config.split("[env:fixed2412armreadback]", 1)[1]
        self.assertIn('SDR_FIRMWARE_VERSION=\\\"0.1.21\\\"', profile)
        self.assertIn("SDR_REPORT_ARM_READBACK=1", profile)
        self.assertIn("SDR_REPORT_PHY_XTAL_SELECTOR=1", profile)

        legacy = config.split("[env:fixed2412armreadback]", 1)[0]
        self.assertNotIn("SDR_REPORT_ARM_READBACK=1", legacy)

    def test_built_image_and_receipt_match_and_embed_truthful_status_fields(self) -> None:
        receipt = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
        image = IMAGE_PATH.read_bytes()
        image_hash = hashlib.sha256(image).hexdigest().upper()

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["claim_class"], "TARGET-BUILD")
        self.assertEqual(receipt["execution_scope"],
                         "Built and image-validated; not flashed or run on hardware")
        self.assertEqual(receipt["sha256"], image_hash)
        self.assertEqual(receipt["bytes"], len(image))
        self.assertEqual(receipt["source_sha256"]["specimens/tx/src/main.cpp"],
                         hashlib.sha256(SOURCE_PATH.read_bytes()).hexdigest().upper())
        self.assertEqual(receipt["source_sha256"]["specimens/tx/platformio.ini"],
                         hashlib.sha256(PIO_PATH.read_bytes()).hexdigest().upper())
        manifest_line = (
            f"{image_hash}  tx-armreadback-0.1.21/{IMAGE_PATH.name}"
        )
        self.assertIn(manifest_line,
                      GLOBAL_CHECKSUMS.read_text(encoding="utf-8").splitlines())
        self.assertIn(f"{image_hash}  {IMAGE_PATH.name}",
                      LOCAL_CHECKSUMS.read_text(encoding="utf-8").splitlines())

        for token in (
            b"TX_ARMED channel=",
            b"tx_clock_disable_issued=%u",
            b"tx_clock_readback_available=false",
            b"arm_tone_register_readback=0x%08lX",
            b"arm_tone_gate_off_readback=%u",
            b"\"tx_clock_readback_available\":false",
            b"\"tx_clock_readback\":false",
            b"last_arm_tone_register_readback_valid",
            b"last_arm_tone_gate_off_readback",
        ):
            with self.subTest(token=token):
                self.assertIn(token, image)


if __name__ == "__main__":
    unittest.main()
