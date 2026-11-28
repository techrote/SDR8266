"""Actual CLI colour capture, adverse acquisition and host-only palette tests."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


class ColourCLITests(unittest.TestCase):
    def call(self,*args,success=True):
        process=subprocess.run([sys.executable,str(ROOT/"tools/bytebang.py"),*map(str,args)],
                               cwd=ROOT,capture_output=True,text=True,timeout=30)
        self.assertEqual(process.returncode==0,success,process.stdout[-2000:]+process.stderr[-2000:])
        return process

    def test_pal_and_tal_line_export_decodes_actual_saved_capture(self):
        with tempfile.TemporaryDirectory(prefix="bytebang-colour-") as tmp:
            for mode,rate,limit in (("pal",80_000_000,15),("tal-phase",20_000_000,6)):
                target=Path(tmp)/mode
                process=self.call("chroma","--mode",mode,"--sample-rate",rate,"--output",target)
                result=json.loads(process.stdout)
                self.assertEqual(result["decode_status"],"ACQUIRED")
                self.assertTrue(result["experiment_complete"])
                self.assertLess(result["rgb_metrics"]["rmse_lsb"],limit)
                self.assertEqual(result["physical_observation"],"NOT_RUN")
                self.assertEqual(result["full_pal_colour_framing"],"NOT_IMPLEMENTED")
                self.assertEqual(json.loads((target/"chroma.json").read_text()),result)
                verified=json.loads(self.call("verify","--input",target/"waveform").stdout)
                self.assertEqual(verified["integrity"],"PASS")
                self.assertEqual(verified["manifest"]["waveform_sha256"],result["waveform_sha256"])
                with Image.open(target/"source.png") as source,Image.open(target/"decoded.png") as decoded:
                    self.assertEqual(source.mode,"RGB")
                    self.assertEqual(source.size,decoded.size)

    def test_unacquired_burst_retains_capture_and_negative_receipt(self):
        with tempfile.TemporaryDirectory(prefix="bytebang-no-burst-") as tmp:
            target=Path(tmp)/"negative"
            process=self.call("chroma","--mode","pal","--sample-rate",40_000_000,
                              "--encoder","pdm","--output",target)
            result=json.loads(process.stdout)
            self.assertEqual(result["decode_status"],"NO_BURST")
            self.assertIsNone(result["rgb_metrics"])
            self.assertIsNone(result["decoded_image"])
            self.assertTrue((target/"source.png").is_file())
            self.assertTrue((target/"waveform/waveform.bits").is_file())
            self.assertTrue((target/"chroma.json").is_file())
            self.assertFalse((target/"decoded.png").exists())

    def test_false_colour_is_explicit_and_leaves_waveform_unchanged(self):
        with tempfile.TemporaryDirectory(prefix="bytebang-palette-") as tmp:
            base=Path(tmp)
            self.call("render","--profile","tal","--width",64,"--height",48,"--output",base/"render")
            capture=base/"render/frame-000000"
            raw=capture/"waveform.bits"
            before=hashlib.sha256(raw.read_bytes()).hexdigest()
            process=self.call("palette","--input",capture,"--palette","phosphor","--width",64,
                              "--height",48,"--output",base/"palette")
            result=json.loads(process.stdout)
            self.assertEqual(result["colour_application"],"HOST_ONLY_FALSE_COLOUR")
            self.assertFalse(result["signal_chrominance_added"])
            self.assertFalse(result["waveform_modified"])
            self.assertEqual(hashlib.sha256(raw.read_bytes()).hexdigest(),before)
            with Image.open(base/"palette/monochrome.png") as mono,Image.open(base/"palette/host-palette.png") as coloured:
                self.assertEqual(coloured.mode,"RGB")
                self.assertEqual(coloured.size,mono.size)
                self.assertEqual(coloured.getchannel("G").tobytes(),mono.tobytes())

    def test_invalid_aperture_and_existing_outputs_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="bytebang-colour-invalid-") as tmp:
            target=Path(tmp)/"bad"
            self.call("chroma","--mode","tal-phase","--width",320,"--output",target,success=False)
            self.assertFalse(target.exists())
            target.mkdir()
            (target/"keep.txt").write_text("original evidence")
            self.call("chroma","--output",target,success=False)
            self.assertEqual((target/"keep.txt").read_text(),"original evidence")


if __name__=="__main__": unittest.main()
