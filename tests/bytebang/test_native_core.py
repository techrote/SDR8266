"""Compile and independently exercise the exact portable firmware core on host."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class NativeCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = os.environ.get("CXX") or shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise RuntimeError("A C++11 compiler is required; native qualification cannot silently skip")
        cls.temp = tempfile.TemporaryDirectory(prefix="bytebang-core-")
        cls.binary = Path(cls.temp.name) / ("core-checks.exe" if os.name == "nt" else "core-checks")
        subprocess.run([compiler, "-std=c++11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-I", str(ROOT / "specimens/bytebang-tv-001/common"),
                        str(ROOT / "tests/bytebang/native/core_checks.cpp"), "-o", str(cls.binary)],
                       check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def check_case(self, case):
        proc = subprocess.run([str(self.binary), case], check=True, capture_output=True, text=True, timeout=60)
        self.assertEqual(json.loads(proc.stdout)["status"], "PASS")

    def test_encoder_density_and_state_continuity(self):
        self.check_case("encoders")

    def test_independent_pal_halfline_and_tal_oracle(self):
        self.check_case("timing")

    def test_optimised_renderer_matches_scalar_bit_oracle(self):
        self.check_case("render")

    def test_invalid_geometry_buffer_and_enum_rejection(self):
        self.check_case("invalid")

    def test_firmware_protocol_and_fail_closed_rejection(self):
        self.check_case("protocol")

    def test_deadline_wrap_underrun_stop_and_restart(self):
        self.check_case("guard")

    def test_firmware_elapsed_clock_latches_halt_and_wraps(self):
        self.check_case("clock")


if __name__ == "__main__":
    unittest.main()
