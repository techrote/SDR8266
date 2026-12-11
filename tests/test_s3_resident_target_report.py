import base64
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib
from tools.s3_resident_target_report import build_report, strict_json, csv_text, html_text, main, TargetReportError
from tools.s3_resident_decode import decode, MAX_FILE_BYTES

COMMIT="a"*40

def frame(payload,sequence=0):
    if len(payload)%2:payload+=b"!"
    prefix=struct.pack("<4sBBHHHIIIIIQQIII",b"SRI2",1,1,4,64,1,len(payload),sequence,1,1,7,0,0,125000,1,len(payload)//2)
    return prefix+struct.pack("<I",zlib.crc32(payload,zlib.crc32(prefix))&0xffffffff)+payload

def line(prefix,value):
    return prefix.encode()+b" "+json.dumps(value,separators=(",",":")).encode()+b"\n"

def start(commit=COMMIT):
    return line("SRI_TARGET",{"schema":"sri-target-application/1","status":"APPLICATION_START",
        "source_commit":commit,"source_dirty":False,"profile":"hybrid","memory":"sram","source":"GENERATED","source_generator":"lookup","radio":"off"})

def service(driver=0,**kwargs):
    return line("SRI_TARGET",{"schema":"sri-target-service/2","status":"PASS","source_commit":COMMIT,
        "profile":"hybrid","memory":"sram","generation":3,"rate_workload_hz":125000,
        "generated_samples":128,"processed_samples":128,"discarded_samples":0,"queue_refused_blocks":0,
        "completed":True,"source_calls":1,"generated_blocks":1,"source_callback_failures":0,"source_invalid_replies":0,
        "source_rejected_samples":0,"acquisition_offered_samples":128,"acquisition_published_samples":128,
        "acquisition_dropped_samples":0,"acquisition_consumed_samples":128,"acquisition_pending_samples":0,
        "queue_high_water_blocks":2,"accounting_valid":True,"cleanup_safe":True,"finish_complete":True,
        "wall_us":1050,"processing":{"count":1,"sum_us":90,"p50_upper_us":128,"p95_upper_us":128,"p99_upper_us":128,"max_us":90},
        "lanes":[{"lane":0,"driver_accepted_bytes":driver}],**kwargs})

def bench(kernel="portable-cached-FFT-natural-order"):
    return line("SRI_BENCH",{"kind":"timing","status":"OBSERVED","source":"generated","kernel":kernel,
        "fft_size":128,"repetitions":33,"sum_us":330,"p50_us":10,"p95_us":11,"p99_us":12,"max_us":12})

class TargetReportTests(unittest.TestCase):
    def test_mixed_binary_payload_never_becomes_console(self):
        spoof=line("SRI_BENCH",{"kind":"timing","status":"FAIL","kernel":"payload-spoof","max_us":999})
        binary=frame(spoof)
        raw=start()+binary+b"\n"+bench()+service(len(binary))
        report,framed=build_report(raw)
        self.assertEqual(len(report["observations"]),3)
        self.assertNotIn("payload-spoof",[row.get("kernel") for row in report["observations"]])
        self.assertEqual(framed,binary)
        self.assertEqual(report["source_log"]["sha256"],hashlib.sha256(raw).hexdigest())
        self.assertEqual(report["delivery_comparison"]["driver_minus_captured_bytes"],0)
        timing=report["observations"][1]
        self.assertEqual(timing["identity"]["source_commit"],COMMIT)
        self.assertEqual(timing["identity_basis"]["source_commit"],"application_start")
        self.assertIsNone(timing["identity"]["generation"])
        self.assertEqual(report["observations"][2]["identity"]["generation"],3)
        self.assertTrue(report["observations"][2]["sample_accounting_consistent"])
        self.assertEqual(report["physical_hardware_execution"],"NOT_AUTHENTICATED_BY_IMPORT")

    def test_corrupt_and_truncated_binary_candidates_excluded(self):
        spoof=frame(line("SRI_BENCH",{"kind":"timing","status":"FAIL","kernel":"not-console"}))
        corrupt=bytearray(spoof);corrupt[-1]^=1
        report,framed=build_report(start()+bytes(corrupt)+b"\n"+bench())
        self.assertEqual(len(report["observations"]),2)
        self.assertEqual(report["frame_faults"]["crc_errors"],1)
        self.assertEqual(framed,b"")
        report,_=build_report(start()+spoof[:-4])
        self.assertEqual(len(report["observations"]),1)
        self.assertEqual(report["frame_faults"]["truncated_payloads"],1)

    def test_duplicate_nonfinite_malformed_and_truncated_lines(self):
        raw=b'SRI_TARGET {"generation":1,"generation":{"count":2}}\n'
        raw+=b'SRI_BENCH {"power":NaN}\nSRI_BENCH {"power":1e999}\n'
        raw+=b'SRI_TARGET {broken}\nSRI_BENCH {"status":"PASS"}'
        report,_=build_report(raw)
        self.assertEqual(report["console_counts"]["malformed_json_lines"],4)
        self.assertEqual(report["console_counts"]["truncated_json_lines"],1)
        self.assertEqual(report["observations"],[])
        self.assertIn("duplicate JSON key",report["console_errors"][0]["message"])
        self.assertEqual(report["status"],"IMPORTED_WITH_ADVERSE_OBSERVATIONS")

    def test_receipt_matches_artifacts_without_physical_claim(self):
        image=b"test-image";image_sha=hashlib.sha256(image).hexdigest()
        receipt={"schema":"sri-target-build/1","source_commit":COMMIT,"profile":"hybrid","memory":"sram",
            "files":{"s3_resident_instrument.bin":{"sha256":image_sha}}}
        report,_=build_report(start()+bench()+service(),receipt=receipt,image_sha256=image_sha)
        self.assertEqual(report["receipt_comparison"]["status"],"MATCHED_REPORTED_FIELDS")
        self.assertFalse(report["receipt_comparison"]["hardware_image_authenticated"])
        mismatch,_=build_report(start("b"*40)+bench(),receipt=receipt,image_sha256="0"*64)
        self.assertEqual(mismatch["receipt_comparison"]["status"],"MISMATCH")
        old,_=build_report(bench(),receipt=receipt)
        self.assertIsNone(old["observations"][0]["identity"]["source_commit"])
        self.assertEqual(old["receipt_comparison"]["status"],"UNMATCHED")

    def test_application_restart_is_a_separate_group(self):
        report,_=build_report(start()+bench()+start()+bench())
        timing=[row for row in report["observations"] if row["category"]=="KERNEL_TIMING"]
        self.assertEqual([row["application_index"] for row in timing],[1,2])
        self.assertEqual({group["application_index"] for group in report["groups"]},{1,2})

    def test_exact_large_counters_and_adverse_service(self):
        huge=18446744073709551614
        report,_=build_report(service(generated_samples=huge,processed_samples=huge,discarded_samples=0,acquisition_offered_samples=huge,acquisition_published_samples=huge,acquisition_consumed_samples=huge))
        row=report["observations"][0]
        self.assertEqual(row["reported_counters"]["generated_samples"],str(huge))
        self.assertTrue(row["sample_accounting_consistent"])
        bad,_=build_report(service(generated_samples=100,processed_samples=99,discarded_samples=0))
        self.assertFalse(bad["observations"][0]["sample_accounting_consistent"])
        self.assertEqual(bad["status"],"IMPORTED_WITH_ADVERSE_OBSERVATIONS")
        loss,_=build_report(service(status="ACCOUNTED_LOSS",processed_samples=120,discarded_samples=8))
        self.assertEqual(loss["status"],"IMPORTED_WITH_ADVERSE_OBSERVATIONS")

    def test_loss_conservation_needs_exact_disjoint_sample_counters(self):
        raw=service(status="ACCOUNTED_LOSS",generated_samples=200,processed_samples=100,discarded_samples=20,
            acquisition_dropped_samples=30,source_rejected_samples=10,acquisition_pending_samples=40,
            acquisition_offered_samples=190,acquisition_published_samples=160,acquisition_consumed_samples=120,
            queue_refused_blocks=3)
        report,_=build_report(raw);row=report["observations"][0]
        self.assertTrue(row["sample_accounting_consistent"])
        self.assertEqual(row["sample_accounting_status"],"CONSISTENT")
        old=line("SRI_TARGET",{"schema":"sri-target-service/1","status":"ACCOUNTED_LOSS","generated_samples":200,
            "processed_samples":100,"discarded_samples":20,"queue_refused_blocks":3,"completed":True,"cleanup_safe":True})
        report,_=build_report(old)
        self.assertIsNone(report["observations"][0]["sample_accounting_consistent"])
        self.assertEqual(report["observations"][0]["sample_accounting_status"],"UNPROVABLE")
        legacy,_=build_report(service(schema="sri-target-service/1"))
        self.assertEqual(legacy["observations"][0]["sample_accounting_status"],"UNPROVABLE")
        self.assertEqual(legacy["observations"][0]["identity"]["source_generator"],None)
        stuck,_=build_report(service(status="STUCK_HELD",cleanup_safe=False))
        self.assertEqual(stuck["observations"][0]["sample_accounting_status"],"UNPROVABLE")

    def test_csv_html_keep_untrusted_strings_inert(self):
        report,_=build_report(bench("=1+2"),filename='<script>alert(1)</script>')
        self.assertIn("'=1+2",csv_text(report))
        self.assertIn("&lt;script&gt;",html_text(report))
        self.assertNotIn("<script>alert",html_text(report))
        self.assertIn("processing_p50_upper_us",csv_text(report))

    def test_limits_and_nonobjects(self):
        with self.assertRaises(TargetReportError):build_report(b"")
        with self.assertRaises(TargetReportError):build_report(b"x"*(MAX_FILE_BYTES+1))
        with self.assertRaises(TargetReportError):strict_json(b"[]")
        with self.assertRaises(TargetReportError):strict_json(b'{"a":'+b'['*34+b'0'+b']'*34+b'}')
        with patch("tools.s3_resident_target_report.MAX_TELEMETRY_RECORDS",2):
            report,_=build_report(bench()*3)
        self.assertEqual(len(report["observations"]),2)
        self.assertEqual(report["console_counts"]["telemetry_record_limit"],1)
        report,_=build_report(b'SRI_TARGET {"note":"'+b'x'*65536+b'"}\n')
        self.assertEqual(report["console_counts"]["oversized_json_lines"],1)

    def test_cli_retains_original_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/"source.bin";raw=start()+bench()+service();source.write_bytes(raw)
            output=root/"report"
            with redirect_stdout(io.StringIO()):main([str(source),"--output",str(output)])
            self.assertEqual((output/"original-log.bin").read_bytes(),raw)
            manifest=json.loads((output/"files.json").read_text())
            self.assertEqual(manifest["original-log.bin"]["sha256"],hashlib.sha256(raw).hexdigest())
            self.assertTrue((output/"report.html").is_file());self.assertTrue((output/"observations.csv").is_file())
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):main([str(source),"--output",str(output)])

if __name__=="__main__":unittest.main()
