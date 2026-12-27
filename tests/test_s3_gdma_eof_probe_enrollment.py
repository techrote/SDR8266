import importlib.util
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "specimens" / "s3-spool" / "tools" / "flash_s3_app.py"
sys.path.insert(0, str(TOOL.parent))
SPEC = importlib.util.spec_from_file_location("s3_gdma_eof_flash_s3_app", TOOL)
FLASH = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(FLASH)


class GdmaEofProbeEnrollmentTests(unittest.TestCase):
    def test_probe_mode_is_available_for_candidate_and_restore_checks(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_EOF_PROBE_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_PROBE_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")

    def test_long_chain_mode_is_available_for_candidate_and_current_checks(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_LONG_CHAIN_MODE,
            "--require-current-capability-mode", FLASH.GDMA_LONG_CHAIN_MODE,
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_LONG_CHAIN_MODE)
        self.assertEqual(args.require_current_capability_mode, FLASH.GDMA_LONG_CHAIN_MODE)

    def test_progress_observer_mode_is_registered_for_candidate_and_current_checks(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_EOF_PROGRESS_MODE,
            "--require-current-capability-mode", FLASH.GDMA_EOF_PROGRESS_MODE,
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_PROGRESS_MODE)
        self.assertEqual(args.require_current_capability_mode, FLASH.GDMA_EOF_PROGRESS_MODE)
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_PROGRESS_MODE],
            ("s3-gdma-eof-progress-0.1.0", "GDMA_EOF_PROGRESS_V1"),
        )

    def test_cycle_cost_mode_is_registered_for_candidate_and_current_checks(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_EOF_CYCLE_COST_MODE,
            "--require-current-capability-mode", FLASH.GDMA_EOF_CYCLE_COST_MODE,
            "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_CYCLE_COST_MODE)
        self.assertEqual(args.require_current_capability_mode, FLASH.GDMA_EOF_CYCLE_COST_MODE)
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_CYCLE_COST_MODE],
            ("s3-gdma-eof-cycle-cost-0.1.0", "GDMA_EOF_CYCLE_COST_V1"),
        )

    def test_memory_domain_mode_is_registered_for_candidate_and_restore_checks(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_EOF_MEMORY_DOMAIN_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_MEMORY_DOMAIN_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_MEMORY_DOMAIN_MODE],
            ("s3-gdma-eof-memory-domain-0.1.5", "GDMA_EOF_MEMORY_DOMAIN_V1"),
        )

    def test_geometry_1052_mode_is_registered_and_requires_psram(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_EOF_GEOMETRY_1052_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_GEOMETRY_1052_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_GEOMETRY_1052_MODE],
            ("s3-gdma-eof-geometry-1052-0.1.0", "GDMA_EOF_GEOMETRY_1052_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[FLASH.GDMA_EOF_GEOMETRY_1052_MODE],
            "internal_sram_and_psram_destination",
        )

    def test_raw_geometry_mode_is_registered_and_requires_psram(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-B", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_EOF_GEOMETRY_1052_RAW_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_GEOMETRY_1052_RAW_MODE)
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_GEOMETRY_1052_RAW_MODE],
            ("s3-gdma-eof-geometry-1052-raw-0.1.1", "GDMA_EOF_GEOMETRY_1052_RAW_V1"),
        )

    def test_cut32_geometry_mode_is_registered_and_requires_psram(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", FLASH.GDMA_EOF_GEOMETRY_1052_CUT32_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_GEOMETRY_1052_CUT32_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_GEOMETRY_1052_CUT32_MODE],
            ("s3-gdma-eof-geometry-1052-cut32-0.2.0", "GDMA_EOF_GEOMETRY_1052_CUT32_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[FLASH.GDMA_EOF_GEOMETRY_1052_CUT32_MODE],
            "internal_sram_and_psram_destination",
        )

    def test_descriptor_cut_sweep_mode_is_registered_and_requires_psram(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode",
            FLASH.GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE],
            ("s3-gdma-eof-geometry-1052-cutsweep-0.3.0",
             "GDMA_EOF_GEOMETRY_1052_CUTSWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[FLASH.GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE],
            "internal_sram_and_psram_destination",
        )

    def test_burst_sweep_mode_is_registered_and_requires_psram(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode",
            FLASH.GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE],
            ("s3-gdma-eof-geometry-1052-burst-sweep-0.4.0",
             "GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[FLASH.GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE],
            "internal_sram_and_psram_destination",
        )

    def test_phase_sweep_mode_is_registered_and_requires_psram(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode",
            FLASH.GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE],
            ("s3-gdma-eof-geometry-1052-phase-sweep-0.5.0",
             "GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[FLASH.GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE],
            "internal_sram_and_psram_destination",
        )

    def test_source_phase_sweep_mode_is_registered_and_requires_psram(self):
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode",
            FLASH.GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, FLASH.GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE],
            ("s3-gdma-eof-geometry-1052-source-phase-sweep-0.6.0",
             "GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[FLASH.GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE],
            "internal_sram_and_psram_destination",
        )

    def test_idf_cache_split_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-idf-cache-split-0.1.2",
             "GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )
    def test_idf_cache_split_tail_control_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-0.1.3",
             "GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )

    def test_shared_gap_control_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-shared-gap-control-0.1.4",
             "GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )

    def test_destination_offset_sweep_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-destination-offset-sweep-0.2.1",
             "GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )

    def test_fixed_offset_burst_sweep_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-0.1.0",
             "GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )

    def test_fixed_offset_cut_sweep_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-0.1.0",
             "GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )
        self.assertEqual(
            FLASH.verification_commands(mode),
            (("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION "),
             ("PROBE?", "PROBE ")),
        )
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", "baseline",
            "--require-current-capability-mode", mode, "--output", "restore.json",
        ]):
            restore_args = FLASH.parse_args()
        self.assertEqual(restore_args.require_current_capability_mode, mode)

    def test_boundary_microcut_sweep_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-boundary-microcut-sweep-0.1.0",
             "GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )
        self.assertEqual(
            FLASH.verification_commands(mode),
            (("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION "),
             ("PROBE?", "PROBE ")),
        )
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "baseline.bin",
            "--sha256", "0" * 64, "--capability-mode", "baseline",
            "--require-current-capability-mode", mode, "--output", "restore.json",
        ]):
            restore_args = FLASH.parse_args()
        self.assertEqual(restore_args.require_current_capability_mode, mode)

    def test_source_tail_discriminator_mode_is_registered_for_app_only_experiments(self):
        mode = FLASH.GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "candidate.bin",
            "--sha256", "0" * 64, "--capability-mode", mode,
            "--require-current-capability-mode", "baseline", "--output", "receipt.json",
        ]):
            args = FLASH.parse_args()
        self.assertEqual(args.capability_mode, mode)
        self.assertEqual(args.require_current_capability_mode, "baseline")
        self.assertEqual(
            FLASH.GDMA_PROBE_PROFILES[mode],
            ("s3-gdma-eof-geometry-1052-source-tail-discriminator-0.1.0",
             "GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_V1"),
        )
        self.assertEqual(
            FLASH.GDMA_PROBE_MEMORY_DOMAINS[mode],
            "internal_sram_and_psram_destination",
        )
        self.assertEqual(
            FLASH.verification_commands(mode),
            (("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION "),
             ("PROBE?", "PROBE ")),
        )
        with patch.object(sys, "argv", [
            str(TOOL), "--board-id", "S3-A", "--board-manifest", "boards.json",
            "--identity-map", "identities.json", "--image", "baseline.bin",
            "--sha256", "0" * 64, "--capability-mode", "baseline",
            "--require-current-capability-mode", mode, "--output", "restore.json",
        ]):
            restore_args = FLASH.parse_args()
        self.assertEqual(restore_args.require_current_capability_mode, mode)

    def test_memory_domain_verification_requires_initialized_psram(self):
        profile, capability = FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_EOF_MEMORY_DOMAIN_MODE]
        probe = {
            "profile": profile,
            "radio_initialized": False,
            "test_ready": True,
            "memory_domain": "internal_sram_and_psram_destination",
            "psram_initialized": True,
            "psram_bytes": 2 * 1024 * 1024,
            "transport": "usb_serial_jtag",
        }
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({
                "revision": profile, "profile": FLASH.EXPECTED_PROFILE,
            }),
            "CAPS": f"CAPS SAFEINFO {capability}",
            "PROBE?": "PROBE " + json.dumps(probe),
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
                result = FLASH.verify_application(
                    "S3-A", {}, FLASH.GDMA_EOF_MEMORY_DOMAIN_MODE, Path("."))
        self.assertEqual(result[0], "COM16")
        self.assertIn("psram_initialized", result[3])

        probe["psram_initialized"] = False
        responses["PROBE?"] = "PROBE " + json.dumps(probe)
        with patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=FakeSerial)}):
            with patch.object(FLASH, "enrolled_port", return_value=(object(), enrolled_port)):
                with self.assertRaisesRegex(FLASH.FlashError, "no initialized PSRAM"):
                    FLASH.verify_application(
                        "S3-A", {}, FLASH.GDMA_EOF_MEMORY_DOMAIN_MODE,
                        Path("."), timeout_s=0.1)

    def test_long_chain_verification_requires_exact_radio_off_probe_identity(self):
        profile, capability = FLASH.GDMA_PROBE_PROFILES[FLASH.GDMA_LONG_CHAIN_MODE]
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({
                "revision": profile, "profile": FLASH.EXPECTED_PROFILE,
            }),
            "CAPS": f"CAPS SAFEINFO {capability}",
            "PROBE?": "PROBE " + json.dumps({
                "profile": profile,
                "radio_initialized": False,
                "test_ready": True,
                "memory_domain": "internal_sram",
                "transport": "usb_serial_jtag",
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
                result = FLASH.verify_application(
                    "S3-A", {}, FLASH.GDMA_LONG_CHAIN_MODE, Path("."))
        self.assertEqual(result[0], "COM16")
        self.assertIn(profile, result[3])

    def test_probe_verification_requires_radio_off_internal_sram_identity(self):
        profile = FLASH.GDMA_EOF_PROBE_PROFILE
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({
                "revision": profile, "profile": FLASH.EXPECTED_PROFILE,
            }),
            "CAPS": "CAPS SAFEINFO GDMA_EOF_PROBE_V1",
            "PROBE?": "PROBE " + json.dumps({
                "profile": profile,
                "radio_initialized": False,
                "test_ready": True,
                "memory_domain": "internal_sram",
                "transport": "usb_serial_jtag",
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
                result = FLASH.verify_application(
                    "S3-A", {}, FLASH.GDMA_EOF_PROBE_MODE, Path("."))
        self.assertEqual(result[0], "COM16")
        self.assertIn(FLASH.GDMA_EOF_PROBE_PROFILE, result[3])

    def test_probe_verification_rejects_radio_enabled_state(self):
        profile = FLASH.GDMA_EOF_PROBE_PROFILE
        responses = {
            "SAFEINFO?": FLASH.PREP.SAFEINFO,
            "VERSION?": "VERSION " + json.dumps({
                "revision": profile, "profile": FLASH.EXPECTED_PROFILE,
            }),
            "CAPS": "CAPS SAFEINFO GDMA_EOF_PROBE_V1",
            "PROBE?": "PROBE " + json.dumps({
                "profile": profile,
                "radio_initialized": True,
                "test_ready": True,
                "memory_domain": "internal_sram",
                "transport": "usb_serial_jtag",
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
                with self.assertRaisesRegex(FLASH.FlashError, "radio state"):
                    FLASH.verify_application(
                        "S3-A", {}, FLASH.GDMA_EOF_PROBE_MODE, Path("."), timeout_s=0.1)


if __name__ == "__main__":
    unittest.main()
