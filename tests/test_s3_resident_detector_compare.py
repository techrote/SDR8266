import unittest
from tools.s3_resident_detector_compare import fixture, retention_coverage, choose_candidate, PRESETS, RECIPES, DEVELOPMENT_SEED, HOLDOUT_SEED

class DetectorComparisonTests(unittest.TestCase):
    def test_fresh_populations_repeat_with_exact_identities(self):
        raw,metadata=fixture("brief-bursts",4096,DEVELOPMENT_SEED)
        again,second=fixture("brief-bursts",4096,DEVELOPMENT_SEED)
        held,held_metadata=fixture("brief-bursts",4096,HOLDOUT_SEED)
        self.assertEqual(raw,again);self.assertEqual(metadata,second)
        self.assertNotEqual(raw,held);self.assertNotEqual(metadata["input_sha256"],held_metadata["input_sha256"])
        self.assertTrue(all(int(t["end_exclusive"])-int(t["first"])==24 for t in metadata["truth_intervals"]))
        self.assertFalse(metadata["rf_calibrated"])
        for name in ("quiet-low","noise-floor-step","impulsive-noise"):
            data,identity=fixture(name,4096,DEVELOPMENT_SEED)
            self.assertEqual(identity["truth_intervals"],[])
        data,identity=fixture("clipped-bursts",4096,DEVELOPMENT_SEED)
        self.assertGreater(identity["clipped_pairs"],0)
        self.assertIn(127,data);self.assertIn(128,data)

    def test_primary_selection_does_not_consult_holdout(self):
        summary={"conservative":{"false_positive_events":5,"detected_truth_events":10,"latency_samples":{"median":20}},
            "sensitive":{"false_positive_events":3,"detected_truth_events":12,"latency_samples":{"median":15}},
            "rapid":{"false_positive_events":3,"detected_truth_events":12,"latency_samples":{"median":10}}}
        self.assertEqual(choose_candidate(summary),"rapid")
        summary["rapid"]["false_positive_events"]=4
        self.assertEqual(choose_candidate(summary),"sensitive")
        self.assertEqual(PRESETS["conservative"]["window"]*PRESETS["conservative"]["warmup_windows"],256)
        self.assertEqual(PRESETS["rapid"]["window"]*PRESETS["rapid"]["warmup_windows"],256)

    def test_retention_is_separate_from_strict_temporal_trigger(self):
        truth=[{"first":"100","end_exclusive":"124"},{"first":"200","end_exclusive":"250"}]
        events=[{"first_index":"90","total_pairs":50,"trigger_index":"130","complete":True},
            {"first_index":"195","total_pairs":20,"trigger_index":"205","complete":True},
            {"first_index":"210","total_pairs":50,"trigger_index":"220","complete":True},
            {"first_index":"0","total_pairs":1000,"trigger_index":"0","complete":False}]
        coverage=retention_coverage(events,truth)
        self.assertEqual(coverage["truth_onsets_retained"],2)
        self.assertEqual(coverage["complete_truth_intervals_retained"],2)
        self.assertEqual(coverage["truth_samples_retained"],74)
        self.assertEqual(coverage["outside_truth_triggers_with_raw_overlap"],1)

if __name__=="__main__":unittest.main()
