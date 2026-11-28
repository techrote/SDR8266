"""Independent portable-package admission and extracted-toolkit qualification."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
from bytebang import artifacts


class EmbeddedProvenanceTests(unittest.TestCase):
    def probe(self, directory, value, *, raw=False):
        toolkit = Path(directory) / "kit"
        module = toolkit / "python/bytebang/artifacts.py"
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_text("# extracted source stand-in\n", encoding="utf-8")
        (toolkit / "BYTEBANG-SOURCE.json").write_text(
            value if raw else json.dumps(value), encoding="utf-8")
        with patch.object(artifacts, "__file__", str(module)):
            return artifacts.source_identity()

    def test_embedded_receipt_does_not_claim_unverified_clean_files(self):
        with tempfile.TemporaryDirectory(prefix="bytebang-provenance-") as tmp:
            declared = {"commit": "a"*40, "tree": "b"*40, "dirty": False}
            result = self.probe(tmp, declared)
            self.assertEqual(result["commit"], declared["commit"])
            self.assertEqual(result["tree"], declared["tree"])
            self.assertIsNone(result["dirty"])
            self.assertEqual(result["extracted_file_integrity"], "NOT_CHECKED")

    def test_malformed_receipts_return_unknown_provenance(self):
        for bad in ([], {"commit":"wrong", "tree":"b"*40}, {"commit":"a"*40}, "{broken"):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory(prefix="bytebang-provenance-") as tmp:
                result = self.probe(tmp, bad, raw=isinstance(bad,str))
                self.assertIsNone(result["commit"])
                self.assertIsNone(result["dirty"])

    @unittest.skipUnless(shutil.which("git"), "Git required to create the adversarial outer-repository fixture")
    def test_unrelated_outer_git_commit_is_not_toolkit_identity(self):
        with tempfile.TemporaryDirectory(prefix="bytebang-outer-git-") as tmp:
            outer = Path(tmp)
            subprocess.run(["git", "init", "-q", str(outer)], check=True, capture_output=True)
            (outer / "outer.txt").write_text("unrelated repository\n", encoding="utf-8")
            subprocess.run(["git", "add", "outer.txt"], cwd=outer, check=True, capture_output=True)
            subprocess.run(["git", "-c", "user.name=Package Test", "-c", "user.email=package@example.invalid",
                            "commit", "-qm", "independent outer repository"], cwd=outer, check=True, capture_output=True)
            outer_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=outer, text=True).strip()
            result = self.probe(outer, {"commit":"a"*40, "tree":"b"*40})
            self.assertNotEqual(result["commit"], outer_sha)
            self.assertEqual(result["commit"], "a"*40)
            self.assertIsNone(result["dirty"])


@unittest.skipUnless(shutil.which("git"), "Git required for a clean tracked-source package fixture")
class HostPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A fresh repository gives this test a truly clean source tree even
        # when a developer is running tests before committing their changes.
        # It uses the actual packaging script and actual source files.
        cls.temp = tempfile.TemporaryDirectory(prefix="bytebang-package-")
        cls.workspace = Path(cls.temp.name)
        cls.source = cls.workspace / "source"
        cls.source.mkdir()
        for name in ("python/bytebang", "docs/bytebang", "research/bytebang",
                     "specimens/bytebang-tv-001/common", "tests/bytebang"):
            shutil.copytree(ROOT/name, cls.source/name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("tools/bytebang.py", "tools/bytebang_package.py", "tools/bytebang_qualify.py",
                     "requirements-bytebang.txt", ".gitignore",
                     "specimens/bytebang-tv-001/esp8266/src/elapsed_clock.h",
                     "specimens/bytebang-tv-001/esp32s3/src/protocol_limits.h",
                     "specimens/bytebang-tv-001/esp32s3/test_protocol.cpp"):
            target = cls.source/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT/name, target)
        cls.git("init", "-q")
        cls.git("add", ".")
        cls.git("-c", "user.name=Package Test", "-c", "user.email=package@example.invalid",
                "commit", "-qm", "isolated package qualification fixture")
        cls.commit = cls.git("rev-parse", "HEAD").strip()
        cls.tree = cls.git("rev-parse", "HEAD^{tree}").strip()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def git(cls, *args):
        return subprocess.check_output(["git", *args], cwd=cls.source, text=True, stderr=subprocess.PIPE)

    def python(self, script, *args, cwd=None):
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run([sys.executable, str(script), *map(str,args)], cwd=cwd or self.workspace,
                              env=environment, capture_output=True, text=True, timeout=60)

    def assert_success(self, process):
        self.assertEqual(process.returncode, 0, process.stdout[-2000:]+process.stderr[-2000:])

    def test_dirty_source_is_rejected_before_delivery_directory_creation(self):
        path = self.source / "python/bytebang/__init__.py"
        original = path.read_bytes()
        output = self.workspace / "rejected-dirty-package"
        try:
            path.write_bytes(original+b"\n# uncommitted package mutation\n")
            process = self.python(self.source/"tools/bytebang_package.py", "host", "--output", output)
            self.assertNotEqual(process.returncode, 0, "dirty source was packaged as deliverable")
            self.assertFalse(output.exists(), "failed admission created a delivery directory")
        finally:
            path.write_bytes(original)
        self.assertEqual(self.git("status", "--porcelain").strip(), "")

    def test_extracted_zip_runs_render_replay_and_tui_without_repository_or_sdk(self):
        output = self.workspace / "clean-package"
        process = self.python(self.source/"tools/bytebang_package.py", "host", "--output", output)
        self.assert_success(process)
        receipt = json.loads((output/"host-package.json").read_text(encoding="utf-8"))
        archive = output/receipt["archive"]
        self.assertEqual(receipt["source"]["commit"], self.commit)
        self.assertEqual(receipt["source"]["tree"], self.tree)
        self.assertFalse(receipt["source"]["dirty"])
        self.assertEqual(receipt["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
        extracted = self.workspace / "extracted"
        with zipfile.ZipFile(archive) as bundle:
            names = bundle.namelist()
            self.assertIn("BYTEBANG-SOURCE.json", names)
            self.assertIn("tools/bytebang.py", names)
            self.assertIn("specimens/bytebang-tv-001/common/native_render.cpp", names)
            self.assertIn("tests/bytebang/test_decoder.py", names)
            self.assertIn("specimens/bytebang-tv-001/esp8266/src/elapsed_clock.h", names)
            self.assertFalse(any(Path(name).is_absolute() or ".." in Path(name).parts for name in names))
            self.assertFalse(any(part in (".git", ".pio", "__pycache__") for name in names for part in Path(name).parts))
            self.assertFalse(any("framework-" in name or name.endswith((".elf", ".bin")) for name in names))
            bundle.extractall(extracted)
        self.assertFalse((extracted/".git").exists())
        native = self.python(extracted/"tests/bytebang/test_native_core.py", cwd=extracted)
        self.assert_success(native)
        source_receipt = json.loads((extracted/"BYTEBANG-SOURCE.json").read_text(encoding="utf-8"))
        self.assertEqual(source_receipt["commit"], self.commit)
        cli = extracted/"tools/bytebang.py"
        generated = self.workspace/"generated"
        process = self.python(cli, "render", "--profile", "tal", "--scene", "gate", "--width",64,
                              "--height",48,"--output",generated)
        self.assert_success(process)
        capture = generated/"frame-000000"
        manifest = json.loads((capture/"manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source_identity"]["commit"],self.commit)
        self.assertIsNone(manifest["source_identity"]["dirty"])
        self.assertEqual(manifest["source_identity"]["extracted_file_integrity"],"NOT_CHECKED")
        process = self.python(cli,"verify","--input",capture)
        self.assert_success(process)
        self.assertEqual(json.loads(process.stdout)["integrity"],"PASS")
        replayed = self.workspace/"replayed.png"
        process = self.python(cli,"replay","--input",capture,"--width",64,"--height",48,"--output",replayed)
        self.assert_success(process)
        self.assertEqual(json.loads(process.stdout)["diagnostics"]["profile_detected"],"tal")
        from PIL import Image
        with Image.open(replayed) as replay_image, Image.open(capture/"decoded.png") as rendered_image:
            self.assertEqual(replay_image.tobytes(),rendered_image.tobytes())
        tui_output = self.workspace/"tui-output"
        process = self.python(cli,"tui","--mode","replay","--input",capture,"--width",64,
                              "--height",48,"--ticks",2,"--script","C,X","--output",tui_output)
        self.assert_success(process)
        self.assertIn("SOURCE REPLAY",process.stdout)
        self.assertIn("PROFILE TAL",process.stdout)
        self.assertIn("SCENE GATE",process.stdout)
        self.assertTrue((tui_output/"capture-0000/replay.json").is_file())


if __name__=="__main__": unittest.main()
