import base64
import json
import math
from pathlib import Path
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zlib
from tools.s3_resident_decode import decode, HEADER
from tools.s3_resident_signals import generate, SIGNALS, TRAIN_SEED, HOLDOUT_SEED, quantise
from tools.s3_resident_workbench import validated_settings, command_for, execute, make_server, WorkbenchError, attach_identity, iqs_identity, archived_examples, load_example, checked_json

def frame(kind,encoding,payload,*,sequence=0,first=0,count=1,flags=4,generation=1,epoch=1,stride=1,rate=125000):
    prefix=struct.pack("<4sBBHHHIIIIIQQIII",b"SRI2",1,kind,flags,64,encoding,len(payload),sequence,generation,epoch,7,first,123,rate,stride,count)
    checksum=zlib.crc32(payload,zlib.crc32(prefix))&0xffffffff
    return prefix+struct.pack("<I",checksum)+payload

def event(part,count,total=8,event_id=1,first=100,flags=0,sequence=0,values=None):
    values=values or bytes((j&255 for j in range(2*part,2*(part+count))))
    payload=struct.pack("<QQIII",event_id,103,total,part,flags)+values
    return frame(4,5,payload,sequence=sequence,first=first+part,count=count)

class DecoderTests(unittest.TestCase):
    def test_long_statistics_follow_latest_spectra_across_epochs(self):
        origin=9007199254741999
        pieces=[frame(7,4,b'{"schema":"sri-config/2"}',sequence=0,first=origin)]
        for ordinal in range(300):
            epoch=7 if ordinal<256 else 8
            first=origin+ordinal*64
            pieces.append(frame(2,2,bytes([ordinal%256])*64,sequence=ordinal*2+1,first=first,count=64,epoch=epoch))
            payload=json.dumps({"schema":"sri-graph-stats/2","ordinal":ordinal,"first_index":str(first)}).encode()
            pieces.append(frame(5,4,payload,sequence=ordinal*2+2,first=first,epoch=epoch))
        data=b"".join(pieces);result=decode(data)
        self.assertEqual(len(result["stats"]),256)
        self.assertEqual(result["stats"][0]["value"]["ordinal"],44)
        self.assertEqual(result["stats"][-1]["value"]["ordinal"],299)
        self.assertEqual(result["stats"][-1]["record"]["epoch"],8)
        self.assertEqual(result["stats"][-1]["record"]["first_index"],result["spectra"][-1]["first_index"])
        self.assertEqual(result["diagnostics"]["omitted_stats_records"],44)
        self.assertEqual(result["diagnostics"]["omitted_json_records"],44)
        self.assertEqual(result["diagnostics"]["omitted_spectral_rows"],44)
        self.assertEqual(result["diagnostics"]["valid_frames"],601)
        self.assertEqual(len(result["configs"]),1)
        self.assertEqual(result["errors"],[])
        self.assertEqual(result["file_bytes"],len(data))

    def test_independent_header_and_crc(self):
        self.assertEqual(HEADER.size,64)
        raw=struct.pack("bbbb",12,-3,-128,127)
        result=decode(frame(1,1,raw,count=2,first=9007199254741000))
        self.assertEqual(result["raw_preview"],[[12,-3],[-128,127]])
        self.assertEqual(result["raw_windows"][0]["first_index"],"9007199254741000")
        corrupt=bytearray(frame(1,1,raw,count=2));corrupt[-1]^=1
        result=decode(bytes(corrupt)+frame(1,1,raw,count=2,sequence=1))
        self.assertEqual(result["diagnostics"]["crc_errors"],1)
        self.assertEqual(result["diagnostics"]["raw_pairs"],2)

    def test_lane_sequences_wrap_and_gap(self):
        spectrum=bytes([1]*64)
        stream=frame(1,1,b"\x01\x02",sequence=0xffffffff)
        stream+=frame(2,2,spectrum,sequence=50,count=64)
        stream+=frame(1,1,b"\x03\x04",sequence=0,first=1)
        stream+=frame(2,2,spectrum,sequence=52,count=64,first=64)
        result=decode(stream)
        self.assertEqual(result["diagnostics"]["missing_export_records"],1)
        self.assertNotIn("raw_index_discontinuities",result["diagnostics"])
        self.assertEqual(result["sequence_issues"][0]["lane"],"summary")
        reverse=decode(frame(1,1,b"\x01\x02",sequence=2,first=2)+frame(1,1,b"\x01\x02",sequence=1,first=1))
        self.assertEqual(reverse["diagnostics"]["reordered_or_duplicate_export"],1)

    def test_event_chunks_reorder_missing_and_conflict(self):
        result=decode(event(4,4,sequence=1)+event(0,4,sequence=0))
        e=result["events"][0]
        self.assertTrue(e["complete"])
        self.assertEqual(base64.b64decode(e["iq8_b64"]),bytes(range(16)))
        self.assertEqual(e["first_index"],"100")
        missing=decode(event(0,4))["events"][0]
        self.assertFalse(missing["complete"]);self.assertIsNone(missing["iq8_b64"])
        self.assertEqual(missing["missing_ranges"],[[4,8]])
        conflict=decode(event(0,4)+event(0,4,sequence=1,values=b"\xff"*8))
        self.assertTrue(conflict["events"][0]["corrupt"])
        self.assertEqual(conflict["diagnostics"]["invalid_payloads"],1)

    def test_event_bounds_and_truncated_retention(self):
        result=decode(event(0,4,total=4,flags=0x100))["events"][0]
        self.assertTrue(result["complete"]);self.assertTrue(result["retention_truncated"])
        self.assertFalse(result["short_prehistory"])
        self.assertEqual(result["retention_reasons"],["acquisition gap"])
        short=decode(event(0,4,total=4,flags=0x800))["events"][0]
        self.assertTrue(short["complete"]);self.assertFalse(short["retention_truncated"])
        self.assertTrue(short["short_prehistory"])
        self.assertEqual(short["retention_reasons"],["short pre-trigger history"])
        self.assertEqual(base64.b64decode(short["iq8_b64"]),bytes(range(8)))
        bad=struct.pack("<QQIII",1,103,8,7,0)+b"\0"*4
        result=decode(frame(4,5,bad,count=2,first=107))
        self.assertEqual(result["diagnostics"]["invalid_payloads"],1)
        huge=struct.pack("<QQIII",1,103,300000,0,0)+b"\0"*2
        result=decode(frame(4,5,huge,count=1,first=100))
        self.assertEqual(result["diagnostics"]["event_storage_refusals"],1)

    def test_channel_encodings_and_finite_validation(self):
        prefix=struct.pack("<IIffI",2,64,15000.0,15625.0,1)
        iq16=frame(3,7,prefix+struct.pack("<hhhh",-32768,32767,16384,-16384),count=2,stride=8,first=128)
        rich=frame(3,6,struct.pack("<IIffI",3,64,-15000,15625,1)+struct.pack("<ffff",.2,.3,.36,99),count=1,stride=8)
        result=decode(iq16+rich)
        self.assertEqual(result["channels"][0]["samples"][0],[-1.0,32767/32768])
        self.assertEqual(result["channels"][0]["input_indices"],["128","136"])
        self.assertEqual(result["channels"][1]["samples"][0][3],99)
        bad=frame(3,3,struct.pack("<ff",math.nan,0))
        self.assertEqual(decode(bad)["diagnostics"]["invalid_payloads"],1)
        partial=frame(3,3,struct.pack("<ffff",.1,.2,math.nan,0),count=2)
        rejected=decode(partial)
        self.assertEqual(rejected["channels"],[])

    def test_channel_refuses_zero_stride_count_and_wrong_lengths(self):
        prefix=struct.pack("<IIffI",2,64,15000,15625,0)
        payloads={3:struct.pack("<ff",.2,.3),6:prefix+struct.pack("<ffff",.2,.3,.36,99),
                  7:prefix+struct.pack("<hh",100,-100),8:prefix+struct.pack("<Q",1)+struct.pack("<ffff",.2,.3,.36,99)}
        for encoding,payload in payloads.items():
            for count,stride,body in ((1,0,payload),(0,8,payload),(2,8,payload),(1,8,payload[:-1])):
                with self.subTest(encoding=encoding,count=count,stride=stride,bytes=len(body)):
                    result=decode(frame(3,encoding,body,count=count,stride=stride))
                    self.assertEqual(result["channels"],[])
                    self.assertEqual(result["diagnostics"]["invalid_payloads"],1)
                    self.assertTrue(result["errors"])
        wrong_kind=decode(frame(2,3,payloads[3],count=1))
        self.assertEqual(wrong_kind["diagnostics"]["invalid_payloads"],1)

    def test_source_json_and_presentation_bounds(self):
        self.assertEqual(decode(frame(1,1,b"\0\0",flags=12))["diagnostics"]["invalid_records"],1)
        result=decode(frame(5,4,b'{"index":18446744073709551614}'))
        self.assertEqual(result["stats"][0]["value"]["index"],"18446744073709551614")
        bad=decode(frame(5,4,b'{"power":NaN}'))
        self.assertEqual(bad["diagnostics"]["invalid_payloads"],1)
        stream=b"".join(frame(2,2,bytes([j])*64,sequence=j,count=64,first=j*64) for j in range(10))
        result=decode(stream,max_rows=3)
        self.assertEqual(len(result["spectra"]),3)
        self.assertEqual(result["diagnostics"]["spectrum_frames"],10)
        self.assertEqual(result["diagnostics"]["omitted_spectral_rows"],7)
        self.assertEqual(result["spectra"][0]["codes"][0],7)

    def test_per_output_fm_validity_and_output_gaps(self):
        prefix=struct.pack("<IIffI",2,64,15000.0,15625.0,1)
        values=b"".join(struct.pack("<ffff",.2,.1,.2236,float(j)) for j in range(4))
        first=frame(3,8,prefix+struct.pack("<Q",0b1010)+values,count=4,stride=8)
        second_prefix=struct.pack("<IIffI",2,64,15000.0,15625.0,0)
        second=frame(3,8,second_prefix+struct.pack("<Q",3)+values[:32],count=2,stride=8,first=40,sequence=1)
        result=decode(first+second);channel=result["channels"][0]
        self.assertEqual(channel["fm_valid"],[False,True,False,True,True,True])
        self.assertEqual(channel["break_before"],[False,False,False,False,True,False])
        self.assertEqual(channel["discontinuities"],1)
        self.assertEqual(channel["input_indices"],["0","8","16","24","40","48"])
        self.assertEqual(channel["fm_validity_semantics"],"PER_OUTPUT_VALIDITY_MASK")
        bad=frame(3,8,prefix+struct.pack("<Q",16)+values,count=4,stride=8)
        self.assertEqual(decode(bad)["diagnostics"]["invalid_payloads"],1)
        self.assertEqual(decode(bad)["channels"],[])
        mismatch=frame(3,8,prefix+struct.pack("<Q",15)+values,count=4,stride=8)
        self.assertEqual(decode(mismatch)["diagnostics"]["invalid_payloads"],1)

    def test_event_chunks_cannot_change_source_identity(self):
        a=event(0,4)
        payload=struct.pack("<QQIII",1,103,8,4,0)+bytes(range(8,16))
        b=frame(4,5,payload,sequence=1,first=104,count=4,flags=8)
        result=decode(a+b)
        self.assertTrue(result["events"][0]["corrupt"])
        self.assertFalse(result["events"][0]["complete"])
        self.assertIsNone(result["events"][0]["iq8_b64"])

    def test_compact_spectral_tracks_and_strict_json(self):
        columns=["bin","consecutive","age","power","first_index","last_index","active"]
        value={"schema":"sri-graph-stats/2","spectral_features":{"track_columns":columns,
            "tracks":[[63,5,0,.2,9007199254741999,"9007199254742999",True]]}}
        result=decode(frame(5,4,json.dumps(value).encode()))
        track=result["stats"][0]["value"]["spectral_features"]["tracks"][0]
        self.assertEqual(track["bin"],63);self.assertEqual(track["first_index"],"9007199254741999")
        self.assertTrue(track["active"])
        value["spectral_features"]["track_columns"][0]={"bad":"column"}
        self.assertEqual(decode(frame(5,4,json.dumps(value).encode()))["diagnostics"]["invalid_payloads"],1)
        for payload in (b'{"x":1,"x":2}',b'{"x":1e999}'):
            self.assertEqual(decode(frame(5,4,payload))["diagnostics"]["invalid_payloads"],1)

    def test_truncation_and_uint64_span(self):
        self.assertEqual(decode(frame(1,1,b"\0\0")[:-1])["diagnostics"]["truncated_payloads"],1)
        overflow=decode(frame(1,1,b"\0\0"*2,count=2,first=0xffffffffffffffff))
        self.assertEqual(overflow["diagnostics"]["invalid_payloads"],1)
        last=decode(frame(1,1,b"\x01\x02",count=1,first=0xffffffffffffffff))
        self.assertEqual(last["raw_windows"][0]["first_index"],"18446744073709551615")
        self.assertEqual(decode(frame(1,1,b"\0\0",generation=0))["diagnostics"]["invalid_records"],1)
        self.assertEqual(decode(frame(1,1,b"\0\0",stride=2))["diagnostics"]["invalid_payloads"],1)

class SignalTests(unittest.TestCase):
    def test_all_fixtures_repeat_and_have_identity(self):
        hashes=[]
        for signal in SIGNALS:
            data,identity=generate(signal,2048,125000,TRAIN_SEED)
            again,other=generate(signal,2048,125000,TRAIN_SEED)
            self.assertEqual(data,again);self.assertEqual(identity,other)
            self.assertEqual(len(data),4096);self.assertFalse(identity["rf_calibrated"])
            hashes.append(identity["input_sha256"])
        self.assertEqual(len(set(hashes)),len(SIGNALS))

    def test_holdout_and_truth(self):
        development,dev=generate("bursts",4096,seed=TRAIN_SEED)
        holdout,held=generate("bursts",4096,seed=HOLDOUT_SEED)
        self.assertNotEqual(development,holdout)
        self.assertEqual(len(dev["truth_intervals"]),2)
        no_noise,identity=generate("bursts",4096,seed=HOLDOUT_SEED,noise=0)
        samples=list(struct.iter_unpack("bb",no_noise))
        first=int(identity["truth_intervals"][0]["first"])
        self.assertEqual(samples[first-1],(0,0))
        self.assertGreater(sum(x*x for x in samples[first]),4000)
        self.assertEqual([quantise(x) for x in (-200,-.5,.5,200)],[-128,-1,1,127])

class WorkbenchTests(unittest.TestCase):
    def test_iqs_frame_provenance_and_independent_crc(self):
        origin=9007199254741001
        descriptions=[(0xfffffffe,origin,0,7),(0xffffffff,origin+4,2,7),(1,origin+10,0,8)]
        data=b"";native=[]
        for sequence,first,flags,epoch in descriptions:
            header=struct.pack("<4sIQHBBHBB",b"IQS1",sequence,first,4,8,flags,512,31,4)
            payload=bytes(range(8));body=header+payload
            data+=body+struct.pack("<I",zlib.crc32(body)&0xffffffff)
            native.append({"sequence":sequence,"first_index":str(first),"count":4,"bits":8,"flags":flags,
                "decimation":512,"gain":31,"shift":4,"mapped_epoch":epoch})
        report={"source_kind":"ARCHIVED_IQS_REPLAY","input_samples":12,
            "iqs_source":{"crc32":zlib.crc32(data)&0xffffffff,"frames":native}}
        settings=validated_settings({"epoch":7})
        identity=iqs_identity(data,settings,report,"authorized.iqs")
        self.assertEqual(identity["first_index"],str(origin))
        self.assertEqual([f["epoch"] for f in identity["frames"]],[7,7,8])
        self.assertEqual([f["payload_offset"] for f in identity["frames"]],[24,60,96])
        self.assertEqual(identity["index_semantics"],"ORIGINAL_IQS1_FRAME_IDENTITIES")
        self.assertEqual(identity["index_span_pairs"],"14")
        self.assertEqual(identity["missing_index_pairs"],"2")
        self.assertNotIn("segments",identity)
        bad=bytearray(data);bad[25]^=1
        with self.assertRaises(WorkbenchError):iqs_identity(bytes(bad),settings,report,"bad.iqs")
        with self.assertRaises(WorkbenchError):iqs_identity(data[:-1],settings,report,"truncated.iqs")
        wrong=json.loads(json.dumps(report));wrong["iqs_source"]["frames"][1]["mapped_epoch"]=8
        with self.assertRaises(WorkbenchError):iqs_identity(data,settings,wrong,"wrong.iqs")
        with self.assertRaises(WorkbenchError):iqs_identity(data,settings,report,"wrong.iqs",{"input_sha256":"0"*64})
        args=command_for(Path("engine"),Path("input"),Path("out"),Path("report"),settings,False,True)
        self.assertIn("--input-iqs",args);self.assertNotIn("--input",args);self.assertNotIn("--generated-input",args)
        with self.assertRaises(WorkbenchError):execute({"source":"iqs","authorized":False},None)

    def test_configuration_and_argument_boundaries(self):
        settings=validated_settings({})
        command=command_for(Path("engine"),Path("input"),Path("output"),Path("report"),settings,True)
        self.assertIn("--generated-input",command)
        self.assertEqual(command[command.index("--block")+1],"256")
        self.assertEqual(command.count("--center-hz"),1)
        self.assertEqual(command[command.index("--power-backend")+1],"log10")
        threshold=validated_settings({"power_backend":"threshold"})
        args=command_for(Path("engine"),Path("in"),Path("out"),Path("report"),threshold,True)
        self.assertEqual(args[args.index("--power-backend")+1],"threshold")
        for bad in ({"fft":65},{"rate":True},{"rate":2**2000},{"trigger_ratio":2**2000},{"centers_hz":[float("nan")]},{"profile":"other"},{"pre":-1},{"power_backend":"fast"}):
            with self.assertRaises(WorkbenchError):validated_settings(bad)


    def test_extended_configuration_and_exact_origin(self):
        settings=validated_settings({"stages":[4,8],"first_index":"18446744073709550000","window":"rect",
            "channel_backend":"q15","centers_hz":[1000,-2000],"profile":"multichannel"})
        self.assertEqual(settings["factor"],32)
        command=command_for(Path("engine"),Path("in"),Path("out"),Path("report"),settings,True)
        self.assertEqual(command[command.index("--stages")+1],"4,8")
        self.assertEqual(command[command.index("--first-index")+1],"18446744073709550000")
        self.assertLess(command.index("--factor"),command.index("--stages"))
        for bad in ({"stages":[8,8,8]},{"stages":[True]},{"first_index":9007199254740992.0},
                    {"release_ratio":8},{"pre":2048},{"gap_at":10},{"taps":64},
                    {"profile":"multichannel","centers_hz":[1000]},{"band_low_hz":1000,"band_high_hz":1000},
                    {"band_high_hz":62501},{"occupied_fraction":0},{"stats_every_samples":0}):
            with self.assertRaises(WorkbenchError):validated_settings(bad)
        raw=b"\0"*128
        import hashlib
        digest=hashlib.sha256(raw).hexdigest()
        exact=validated_settings({"first_index":"9007199254741001","epoch":7,"generation":8})
        identity=attach_identity({"truth_intervals":[]},raw,exact,{"input_sha256":digest,
            "first_index":"9007199254741001","epoch":7,"generation":8,"sample_rate_hz":125000})
        self.assertEqual(identity["segments"][0]["first_index"],"9007199254741001")
        self.assertEqual(identity["index_semantics"],"SHA256_MATCHED_SUPPLIED_ORIGIN")
        with self.assertRaises(WorkbenchError):attach_identity({},raw,exact,{"input_sha256":"0"*64})
        gaps=validated_settings({"first_index":"1000","gap_at":20,"gap_size":100})
        identity=attach_identity({"truth_intervals":[{"first":"15","end_exclusive":"25"}]},raw,gaps,generated=True)
        self.assertEqual([s["first_index"] for s in identity["segments"]],["1000","1120"])
        self.assertEqual([(t["first"],t["end_exclusive"]) for t in identity["truth_intervals"]],
            [("1015","1020"),("1120","1125")])

    def test_saved_records_available_without_engine(self):
        data=frame(1,1,b"\x01\xff")
        result=execute({"source":"records","data_b64":base64.b64encode(data).decode()},None)
        self.assertEqual(result["classification"],"SAVED_RECORD_REPLAY")
        self.assertEqual(result["decoded"]["raw_preview"],[[1,-1]])
        with self.assertRaises(WorkbenchError):
            execute({"source":"iq8","authorized":False,"data_b64":base64.b64encode(b"\0"*128).decode()},None)
        with self.assertRaises(WorkbenchError):
            execute({"source":"generated","generator":{"pairs":64}},None)

    def test_bundled_archive_identity_and_tamper_refusal(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);data=b"immutable original IQS fixture bytes"
            (root/"example.iqs").write_bytes(data)
            metadata={"id":"archive-a","input_file":"example.iqs","input_sha256":hashlib.sha256(data).hexdigest(),
                "sample_rate_hz":125000,"source_commit":"b"*40,
                "git_blob":hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()}
            (root/"example.json").write_text(json.dumps(metadata))
            entry={"id":"archive-a","label":"Preserved example","file":"example.iqs","manifest":"example.json"}
            (root/"index.json").write_text(json.dumps([entry]))
            catalog=archived_examples(root)
            self.assertEqual(catalog["status"],"AVAILABLE");self.assertEqual(catalog["errors"],[])
            chosen,original=load_example("archive-a",root)
            self.assertEqual(original,data);self.assertEqual(chosen["provenance"],metadata)
            with self.assertRaisesRegex(WorkbenchError,"native sri_host engine is missing"):
                execute({"source":"example","example_id":"archive-a"},None,root)
            with self.assertRaises(WorkbenchError):load_example("../archive-a",root)
            (root/"example.iqs").write_bytes(data+b"changed")
            self.assertEqual(archived_examples(root)["status"],"UNAVAILABLE")
            with self.assertRaises(WorkbenchError):load_example("archive-a",root)

    def test_bundled_archive_paths_schema_and_json_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            self.assertEqual(archived_examples(root)["status"],"NOT_PACKAGED")
            (root/"index.json").write_text(json.dumps([{"id":"a","label":"x","file":"../secret.iqs","manifest":"x.json"}]))
            catalog=archived_examples(root)
            self.assertEqual(catalog["status"],"UNAVAILABLE")
            self.assertIn("basename",catalog["errors"][0])
            (root/"index.json").write_text(json.dumps([{}]*17))
            self.assertEqual(archived_examples(root)["status"],"INVALID_INDEX")
        for invalid in ('{"a":1,"a":2}','{"a":NaN}','{"a":1e999}','['*34+'0'+']'*34):
            with self.assertRaises(WorkbenchError):checked_json(invalid)
        self.assertEqual(checked_json('{"first_index":"18446744073709551615"}')["first_index"],"18446744073709551615")

    def test_local_api_auth_and_no_cors(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory,"index.html").write_text("fixture",encoding="utf-8")
            server=make_server(None,0,Path(directory))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            address="http://127.0.0.1:"+str(server.server_port)
            try:
                with urllib.request.urlopen(address+"/api/info") as response:
                    info=json.load(response)
                    self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))
                data=frame(1,1,b"\x01\xff")
                body=json.dumps({"source":"records","data_b64":base64.b64encode(data).decode()}).encode()
                req=urllib.request.Request(address+"/api/run",data=body,headers={"Content-Type":"application/json"})
                with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
                self.assertEqual(error.exception.code,403)
                req.add_header("X-SRI-Session",info["session"])
                with urllib.request.urlopen(req) as response:self.assertEqual(json.load(response)["classification"],"SAVED_RECORD_REPLAY")
                req.add_header("Origin","https://example.invalid")
                with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
                self.assertEqual(error.exception.code,403)
            finally:server.shutdown();server.server_close();thread.join(timeout=2)
if __name__=="__main__":unittest.main()
