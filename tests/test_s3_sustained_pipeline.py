import unittest
from tools.s3_sustained_model import simulate, report, export_bytes
from tools.s3_sustained_evaluator import parse, svg
import json

class ModelTests(unittest.TestCase):
    def test_accounting(self):
        for m in ("raw","batch","decim2","decim4","spectral128","spectral512","stats","trigger"):
            r=simulate(m,blocks=20000,stalls=((10000,500000),(400000,800000)))
            r.check()
            self.assertLessEqual(r.high,32768)
            self.assertLessEqual(r.processing_high,2)
    def test_capacity_not_service(self):
        short=simulate(blocks=1100)
        long=simulate(blocks=20000)
        self.assertEqual(short.export_rejected,0)
        self.assertGreater(long.export_rejected,0)
        self.assertEqual(long.export_offered,simulate("batch",blocks=20000).export_offered)
        self.assertEqual(simulate("decim4",blocks=20000).export_rejected,0)
    def test_overload_and_restart(self):
        r=simulate(blocks=1000,process_us=9000,delayed=((5,50000),))
        self.assertGreater(r.acquisition_drop,0)
        self.assertEqual(r.processing_high,2)
        self.assertEqual(simulate(blocks=1000),simulate(blocks=1000))
        self.assertTrue(simulate(allocation_ok=False).allocation_refused)
        self.assertEqual(simulate(allocation_ok=False).offered,0)
    def test_stalls_and_delayed_completion(self):
        self.assertGreater(simulate(blocks=1000,stalls=((0,300000),)).export_rejected,0)
        self.assertGreater(simulate(blocks=1000,delayed=((1,100000),)).acquisition_drop,0)
        self.assertEqual(simulate(blocks=1000,stalls=((0,300000),(10000,20000))),simulate(blocks=1000,stalls=((0,300000),)))
    def test_export_budget(self):
        self.assertEqual(export_bytes("raw",1),1052)
        self.assertEqual(export_bytes("decim4",1),284)
        self.assertEqual(export_bytes("spectral512",4),540)
        self.assertAlmostEqual(report()["nominal_raw_framed_Bps"],256835.9375)
    def test_evaluator(self):
        lab={"status":"PASS","source":"synthetic","offered_blocks":1,"released_blocks":1,"dropped_blocks":0,"pending_blocks":0,"fft_n":128,"peak_bin":1}
        row=[0,1]+[0]*126
        txt="S3LAB "+json.dumps(lab)+"\nS3ROW "+json.dumps(row)
        self.assertEqual(parse(txt)["S3ROW"],row)
        self.assertIn("<polyline",svg(row))
        with self.assertRaises(ValueError):parse(txt+"\n"+txt)
        with self.assertRaises(ValueError):parse(txt.replace('"released_blocks": 1','"released_blocks": 0'))
        with self.assertRaises(ValueError):parse("S3LAB "+json.dumps(lab))
if __name__=="__main__":unittest.main()
