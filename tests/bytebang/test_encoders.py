import unittest
import numpy as np
from bytebang.encoders import (EncoderState, encode_levels, encode_bits, pack_bits, unpack_bits,
                               reconstruct, pattern_dictionary, encode_sigma_delta2)


class EncoderTests(unittest.TestCase):
    def test_msb_wire_order_and_nonbyte_tail(self):
        values = np.array([1,0,1,0,0,0,0,1,1],dtype=np.uint8)
        self.assertEqual(pack_bits(values).tolist(),[0xA1,0x80])
        np.testing.assert_array_equal(unpack_bits(bytes([0xA1,0x80]),9),values)
        with self.assertRaises(ValueError): unpack_bits(bytes([0xA1,0x81]),9)

    def test_every_popcount_and_endpoints(self):
        for n in (8,16,32):
            for k in range(n+1):
                for method in ("pwm","pdm","sigma-delta"):
                    bits=encode_bits(np.full(n,k/n),method,n)
                    self.assertEqual(int(bits.sum()),k)
        for method in ("pwm","pdm","sigma-delta"):
            self.assertTrue(np.all(encode_bits(np.zeros(17),method)==0))
            self.assertTrue(np.all(encode_bits(np.ones(17),method)==1))

    def test_sigma_delta_area_conservation_and_chunk_state(self):
        levels=np.tile(np.array([0.125,0.25,0.375,0.75,0.875]),207)
        state=EncoderState(0.125)
        split=np.concatenate([encode_bits(levels[:111],state=state),encode_bits(levels[111:501],state=state),encode_bits(levels[501:],state=state)])
        whole=encode_bits(levels,state=EncoderState(0.125))
        np.testing.assert_array_equal(split,whole)
        self.assertLess(abs(whole.sum()-levels.sum()),1)
        self.assertGreaterEqual(state.residual,0)
        self.assertLess(state.residual,1)

    def test_dc_reconstruction_and_pattern_quantization(self):
        for value in (0.1,0.3,0.5,0.9):
            out=reconstruct(encode_levels(np.full(8192,value)),8192,64)
            self.assertLess(abs(float(out[128:-128].mean())-value),0.001)
        # Memoryless word encoders expose a real accuracy tradeoff.
        p=encode_bits(np.full(8192,0.3),"pwm")
        self.assertAlmostEqual(float(p.mean()),0.25)

    def test_optimized_dictionary_preserves_density_and_improves_objective(self):
        for n in (8,16,32):
            plain,optimized=pattern_dictionary(n),pattern_dictionary(n,optimize=True)
            np.testing.assert_array_equal(optimized.sum(axis=1),np.arange(n+1))
            for k in range(n+1):
                score=lambda x:np.square(np.cumsum(x-k/n)).sum()
                self.assertLessEqual(score(optimized[k]),score(plain[k])+1e-12)

    def test_sd2_is_finite_and_rejects_overload(self):
        a=0.5+0.35*np.sin(np.arange(4096)*2*np.pi/127)
        b=unpack_bits(encode_sigma_delta2(a),len(a))
        self.assertLess(abs(float(b.mean()-a.mean())),0.002)
        with self.assertRaises(ValueError): encode_sigma_delta2([0.0,1.0])

    def test_invalid_bounds(self):
        for a in ([],[np.nan],[-0.1],[1.01],[[0.5]]):
            with self.assertRaises(ValueError): encode_levels(a)
        for method in ("fake",None):
            with self.assertRaises(ValueError): encode_levels([0.5],method)
        with self.assertRaises(ValueError): encode_levels([0.5],word_bits=7)
        with self.assertRaises(ValueError): encode_levels([0.5],state=EncoderState(1.0))
        with self.assertRaises(ValueError): unpack_bits(b"\x00",9)
        with self.assertRaises(ValueError): reconstruct(b"\x00",8,0)


if __name__=="__main__": unittest.main()
