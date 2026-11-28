import unittest
import numpy as np
from bytebang.television import TvConfig,generate_tv,tv_levels


class TelevisionTests(unittest.TestCase):
    def test_pal_reference_rate_and_exact_pulses(self):
        c=TvConfig(width=64,height=48)
        w=generate_tv(c)
        self.assertEqual(w.bit_count,800000)
        self.assertEqual(w.metadata["total_lines"],625)
        self.assertEqual(w.metadata["frames_per_second"],25)
        self.assertEqual(w.metadata["lines_per_second"],15625)
        self.assertEqual(w.metadata["fields_per_frame"],2)
        levels=tv_levels(c,np.full((48,64),127,dtype=np.uint8))
        # Independent literal20MHz timing oracle: 2.35us=47 bits,
        # 27.3us=546 bits, half-line640bits, field400000bits.
        for field in (0,400000):
            for half in range(15):
                width=546 if 5<=half<10 else 47
                start=field+640*half
                self.assertTrue(np.all(levels[start:start+width]==0))
                self.assertTrue(np.all(levels[start+width:start+640]==0.3))
        self.assertTrue(np.all(levels[20*1280:20*1280+94]==0))

    def test_interlace_has_halfline_offset_and_even_odd_source_rows(self):
        c=TvConfig(width=2,height=240)
        source=np.repeat(np.arange(240,dtype=np.uint8)[:,None],2,axis=1)
        levels=tv_levels(c,source)
        for r in (0,1,70,143,287):
            p0=levels[(22+r)*1280+210]
            p1=levels[(335+r)*1280+210]
            self.assertAlmostEqual(p0,0.3+0.7*((2*r)*240//576)/255)
            self.assertAlmostEqual(p1,0.3+0.7*((2*r+1)*240//576)/255)
        self.assertEqual(400000%1280,640)

    def test_80mbit_reference_budget_is_derived(self):
        c=TvConfig(sample_rate=80_000_000)
        self.assertEqual(c.line_samples,5120)
        self.assertEqual(c.line_samples//8,640)
        self.assertEqual(c.samples//8,400000)

    def test_progressive_has_actual_312_line_rate(self):
        w=generate_tv(TvConfig(profile="pal-progressive",width=64,height=48))
        self.assertAlmostEqual(w.metadata["frames_per_second"],50.080128205128204)
        self.assertEqual(w.metadata["fields_per_frame"],1)
        self.assertNotEqual(w.metadata["frames_per_second"],50)

    def test_tal_repeat_reverse_and_custom_clock(self):
        c=TvConfig(profile="tal",width=64,height=48,line_us=80.0,active_end_us=78,
                   line_repeat=2,reverse_x=True,reverse_y=True)
        src=np.tile(np.arange(64,dtype=np.uint8),(48,1))
        levels=tv_levels(c,src).reshape(c.lines,c.line_samples)
        np.testing.assert_array_equal(levels[16],levels[17])
        self.assertGreater(levels[16,210],levels[16,1559])
        self.assertEqual(c.lines,128)

    def test_bad_formats_and_resource_exhaustion(self):
        cases=[TvConfig(profile="ntsc"),TvConfig(width=321),TvConfig(height=0),
               TvConfig(sample_rate=12345678),TvConfig(profile="pal625",total_lines=624),
               TvConfig(active_start_us=1),TvConfig(line_us=65),
               TvConfig(profile="tal",total_lines=32),
               TvConfig(profile="tal",sample_rate=160_000_000,line_us=256,total_lines=2048),
               TvConfig(sample_rate=float("nan")),TvConfig(line_us="64"),
               TvConfig(reverse_x="false"),TvConfig(active_end_us=None)]
        for c in cases:
            with self.subTest(c=c),self.assertRaises(ValueError): c.validate()


if __name__=="__main__": unittest.main()
