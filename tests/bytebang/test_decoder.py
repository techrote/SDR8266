import unittest
import numpy as np
from bytebang.decoder import decode_tv
from bytebang.encoders import encode_levels,unpack_bits,pack_bits
from bytebang.television import TvConfig,generate_tv


class DecoderTests(unittest.TestCase):
    def test_independently_constructed_tal_raster(self):
        # Deliberately does not use tv_levels or generator config/raster code.
        wave=np.full((48,1280),0.3)
        wave[:,:94]=0
        wave[:3,:1186]=0
        row=np.repeat(np.linspace(0.1,0.9,16),65)
        wave[16:32,210:1250]=0.3+0.7*row
        bits=encode_levels(wave.ravel())
        d=decode_tv(bits,20_000_000,width=16,height=16)
        self.assertEqual(d.diagnostics["profile_detected"],"tal")
        self.assertLess(np.max(np.abs(d.frame.astype(float)-np.linspace(0.1,0.9,16)*255)),5)

    def test_all_scan_families_and_resolutions_lock(self):
        for profile in ("pal625","pal-progressive","tal"):
            for width,height in ((64,48),(96,72),(128,96),(160,120),(256,192),(320,240)):
                with self.subTest(profile=profile,width=width):
                    w=generate_tv(TvConfig(profile=profile,width=width,height=height))
                    d=decode_tv(w.packed,w.sample_rate,w.bit_count,width,height)
                    self.assertEqual(d.diagnostics["status"],"PASS")
                    self.assertEqual(d.diagnostics["line_samples"],1280)
                    self.assertEqual(d.frame.shape,(height,width))

    def test_monochrome_intensity_fidelity(self):
        for value in (0,32,127,192,255):
            source=np.full((48,64),value,dtype=np.uint8)
            w=generate_tv(TvConfig(width=64,height=48),source=source)
            d=decode_tv(w.packed,w.sample_rate,w.bit_count,64,48)
            self.assertLess(abs(float(d.frame.mean())-value),1)

    def test_tampered_sync_and_truncation_fail(self):
        w=generate_tv(TvConfig(width=64,height=48))
        b=unpack_bits(w.packed,w.bit_count)
        b[50*1280:50*1280+94]=1
        with self.assertRaisesRegex(ValueError,"missing horizontal"):
            decode_tv(pack_bits(b),20_000_000,len(b),64,48)
        with self.assertRaises(ValueError): decode_tv(w.packed[:-8],20_000_000,width=64,height=48)
        with self.assertRaises(ValueError): decode_tv(bytes([0xFF])*10000,20_000_000)

    def test_wrong_field_spacing_rejected(self):
        w=generate_tv(TvConfig(width=64,height=48))
        b=unpack_bits(w.packed,w.bit_count)
        # Inserting half a line changes the otherwise valid two-field spacing.
        b=np.concatenate((b[:400000],np.tile([0,0,1,0,1],128),b[400000:]))
        with self.assertRaises(ValueError): decode_tv(pack_bits(b),20_000_000,len(b),64,48)

    def test_profile_hint_cannot_override_observed_marker(self):
        w=generate_tv(TvConfig(profile="tal",width=64,height=48))
        with self.assertRaises(ValueError): decode_tv(w.packed,20_000_000,w.bit_count,64,48,profile="pal625")

    def test_low_clock_outside_decoder_bandwidth_is_not_false_pass(self):
        # The model encoder can construct 2 Mbit/s timing, but the declared
        # eight-bit reconstruction aperture is too wide to resolve its sync.
        # Preserve the unsuccessful experiment instead of manufacturing lock.
        for encoder in ("pwm", "pdm", "sigma-delta"):
            w=generate_tv(TvConfig(sample_rate=2_000_000,width=64,height=48),encoder=encoder)
            with self.subTest(encoder=encoder),self.assertRaises(ValueError):
                decode_tv(w.packed,w.sample_rate,w.bit_count,64,48)


if __name__=="__main__": unittest.main()
