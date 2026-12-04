"""Scientific regression checks for the S3 renaissance re-analysis."""
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock
import zlib

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("research_s3_architecture",ROOT/"tools/research_s3_architecture.py")
M=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def frame(sequence=0,index=0,count=4,bits=8):
    header=M.IQS_HEADER.pack(b"IQS1",sequence,index,count,bits,0,128,0,7)
    raw=header+bytes(count*bits//4)
    return raw+struct.pack("<I",zlib.crc32(raw)&0xFFFFFFFF)


def header(accepted,highwater=1600):
    return dict(accepted_bytes=accepted,queue_remaining_bytes=0,
                capture_elapsed_us=3000000,queue_high_water_bytes=highwater)


def event(t,index,q,ok=True):
    return dict(timestamp_us=t,sample_index=index,queue_after=q,enqueued=ok)


class IQSParserTests(unittest.TestCase):
    def test_independent_crc_and_counts(self):
        result=M.parse_iqs(frame()+frame(1,4,3))
        self.assertEqual(result["sample_count"],7)
        self.assertEqual(result["frame_count"],2)
        self.assertEqual(result["last_sample_index_exclusive"],7)
        self.assertEqual(result["sample_index_gap_events"],0)

    def test_corruption_rejected(self):
        raw=bytearray(frame())
        raw[24]^=1
        with self.assertRaisesRegex(ValueError,"CRC"):
            M.parse_iqs(bytes(raw))

    def test_truncation_rejected(self):
        with self.assertRaisesRegex(ValueError,"truncated"):
            M.parse_iqs(frame()[:-1])

    def test_sample_gap_separate_from_sequence_gap(self):
        result=M.parse_iqs(frame()+frame(1,8))
        self.assertEqual(result["sample_index_gap_events"],1)
        self.assertEqual(result["sequence_gap_events"],0)

    def test_component_widths(self):
        for bits in (4,8,16):
            with self.subTest(bits=bits):
                self.assertEqual(M.parse_iqs(frame(bits=bits))["sample_count"],4)

    def test_empty_rejected(self):
        with self.assertRaisesRegex(ValueError,"empty"):
            M.parse_iqs(b"")


class QueueScienceTests(unittest.TestCase):
    def test_atomic_drop_can_happen_below_full_queue(self):
        es=[event(1000000,0,1052),event(2000000,512,1000,False),event(3000000,1024,1200)]
        r=M.queue_accounting(header(2104,1200),es,1536,2048)
        self.assertEqual(r["drop_admission"][0]["atomic_shortfall_bytes"],4)
        self.assertEqual(r["removed_before_last_event_bytes"],904)
        self.assertTrue(r["all_drops_explained_by_atomic_capacity"])
        self.assertEqual(r["offered_frame_bytes"],3156)
        self.assertEqual(r["enqueued_frame_bytes"],2104)

    def test_zero_drift_and_conservation(self):
        es=[event(1000000,0,1052),event(2000000,512,1052),event(3000000,1024,1052)]
        r=M.queue_accounting(header(3156,1052),es,1536,16384)
        self.assertEqual(r["occupancy_slope_after_first_second_bytes_per_second"],0)
        self.assertEqual(r["removed_before_last_event_bytes"]+r["queue_after_last_event_bytes"],3156)

    def test_partial_final_frame_not_rounded_up(self):
        es=[event(1000000,0,1052),event(2000000,512,1052),event(3000000,1024,28+2*10)]
        r=M.queue_accounting(header(1052*2+48,1052),es,1034,16384)
        self.assertEqual(r["offered_frame_bytes"],2152)

    def test_impossible_negative_service_rejected(self):
        es=[event(1000000,0,2000),event(2000000,512,2000)]
        with self.assertRaisesRegex(ValueError,"negative"):
            M.queue_accounting(header(2104,2000),es,1024,16384)

    def test_missing_final_frame_length_rejected(self):
        es=[event(1000000,0,1052),event(2000000,512,1000,False)]
        with self.assertRaisesRegex(ValueError,"final rejection"):
            M.queue_accounting(header(1052,1052),es,1024,16384)

    def test_source_rate_includes_frame_overhead(self):
        self.assertEqual(M.NOMINAL_FRAMED_RATE,256835.9375)
        self.assertAlmostEqual(16384/M.NOMINAL_FRAMED_RATE*1000,63.791695817490485)



class PinnedSourceTests(unittest.TestCase):
    def test_source_identity_checked_and_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            path=root/"input.bin"
            path.write_bytes(b"known input")
            digest=M.hashlib.sha1(b"blob 11\0known input").hexdigest()
            with mock.patch.object(M,"PINNED_ROOT",root), \
                 mock.patch.object(M,"PINNED_TREE",{"input.bin":digest}), \
                 mock.patch.object(M,"SOURCE_INPUTS",{}):
                self.assertEqual(M.read_input(path),b"known input")
                self.assertEqual(M.SOURCE_INPUTS,{"input.bin":digest})

    def test_modified_or_untracked_input_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            path=root/"input.bin"
            path.write_bytes(b"modified")
            with mock.patch.object(M,"PINNED_ROOT",root), \
                 mock.patch.object(M,"PINNED_TREE",{"input.bin":"0"*40}), \
                 mock.patch.object(M,"SOURCE_INPUTS",{}):
                with self.assertRaisesRegex(ValueError,"differs from pinned"):
                    M.read_input(path)
            with mock.patch.object(M,"PINNED_ROOT",root), \
                 mock.patch.object(M,"PINNED_TREE",{}), \
                 mock.patch.object(M,"SOURCE_INPUTS",{}):
                with self.assertRaisesRegex(ValueError,"differs from pinned"):
                    M.read_input(path)


class RetainedEvidenceTests(unittest.TestCase):

    def test_hybrid_16_kib_boundary_is_binary_not_decimal(self):
        telemetry=M.module_from_path("test_renaissance_s3_boundary",
            ROOT/"specimens/s3-rabbit-hole/tools/iqs_telemetry.py")
        maxima=[]
        for spec in M.run_specs():
            if spec["group"]!="hybrid_32k":
                continue
            directory=ROOT/"evidence/physical/auxiliary"/spec["directory"]
            receipt=M.load_json(directory/"com27-iqs-telemetry-experiment.json")
            raw=M.checked_bytes(directory,receipt["iqs_stream"]["transport_telemetry"])
            block=telemetry.parse_block(raw,queue_capacity_bytes=32768)
            maxima.append(block.header["queue_high_water_bytes"])
            if spec["directory"].endswith("trial-txq32768-hybrid-r6-07"):
                self.assertEqual(block.header["queue_high_water_bytes"],16170)
                self.assertEqual(max(e["queue_bytes_after"] for e in block.events),16170)
        self.assertEqual(len(maxima),10)
        self.assertEqual(sum(v>16*1024 for v in maxima),7)
        self.assertEqual(sum(v>16000 for v in maxima),8)


    def test_early_run_matches_independent_v8_reanalysis(self):
        telemetry=M.module_from_path("test_renaissance_s3_telemetry",
            ROOT/"specimens/s3-rabbit-hole/tools/iqs_telemetry.py")
        result=M.analyze_stream(ROOT,M.run_specs()[0],telemetry)
        self.assertEqual(result["iqs"]["frame_count"],1099)
        self.assertEqual(result["iqs"]["sample_count"],562600)
        self.assertEqual(result["header"]["queue_high_water_bytes"],1328)
        self.assertEqual(result["iqtel_sha256"],
            "A16AB1CC443BDF559333D5924D94BC44749781DD2BA1F8C26C8ACB6ABE699869")
        golden_path=ROOT/"evidence/derived/sdr-renaissance-001/s3-v8-telemetry.json"
        if golden_path.is_file():
            golden=M.load_json(golden_path)["runs"][0]["queue"]
            for key in ("offered_frame_bytes","enqueued_frame_bytes","removed_before_last_event_bytes",
                        "queue_after_last_event_bytes"):
                self.assertEqual(result["queue"][key],golden[key])
            self.assertAlmostEqual(result["queue"]["occupancy_slope_after_first_second_bytes_per_second"],
                golden["occupancy_slope_after_first_second_bytes_per_second"],places=7)


if __name__=="__main__":
    unittest.main()
