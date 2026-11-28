import unittest
from fractions import Fraction
import numpy as np
from bytebang.chroma import (apply_palette,pal_phase,pal_colour_framing,generate_colour_line,
                            decode_colour_line,encode_phase_palette,decode_phase_palette,
                            encode_line_sequential,decode_line_sequential,artifact_colour_model)
from bytebang.encoders import encode_levels,unpack_bits


class ChromaTests(unittest.TestCase):
    def test_pal_frequency_relationship_and_eight_field_phase(self):
        frequency=Fraction(17734475,4)
        self.assertEqual(frequency/Fraction(15625),Fraction(1135,4)+Fraction(1,625))
        n=3_200_000 # 40ms at80MHz
        p=pal_phase(np.array([0,1,5120,n,2*n,3*n,4*n]),80_000_000)
        self.assertAlmostEqual(p[3],3*np.pi/2)
        self.assertAlmostEqual(p[4],np.pi)
        self.assertAlmostEqual(p[5],np.pi/2)
        self.assertAlmostEqual(p[6],0)
        left=pal_phase(np.arange(5100,5140),80_000_000)
        right=np.concatenate((pal_phase(np.arange(5100,5120),80_000_000),pal_phase(np.arange(20),80_000_000,5120)))
        np.testing.assert_array_equal(left,right)
        np.testing.assert_array_equal(pal_phase(np.array([0,1,20],dtype=np.int16),80_000_000),
                                      pal_phase(np.array([0,1,20],dtype=np.int64),80_000_000))
        self.assertEqual(pal_colour_framing()["colour_fields_to_repeat"],8)

    def test_pal_independent_burst_and_colour_reconstruction(self):
        errors=[]
        for line_index in (22,23,24,335):
            c=generate_colour_line(line_index=line_index)
            rgb,d=decode_colour_line(c.packed,c.sample_rate,c.bit_count,line_index=line_index,return_diagnostics=True)
            errors.append(np.sqrt(np.mean((rgb.astype(float)-c.source)**2)))
            self.assertGreater(d["burst_amplitude"],0.08)
            self.assertLess(d["burst_amplitude"],0.16)
            self.assertLess(abs(d["phase_offset_degrees"]),10)
            self.assertTrue(np.all((c.levels>=0)&(c.levels<=1)))
        self.assertLess(max(errors),15)

    def test_chroma_no_burst_and_invalid_width_refused(self):
        c=generate_colour_line()
        a=c.levels.copy()
        a[c.metadata["burst_start_sample"]:c.metadata["burst_end_sample"]]=0.24
        with self.assertRaises(ValueError): decode_colour_line(encode_levels(a),c.sample_rate,c.bit_count)
        with self.assertRaises(ValueError): decode_colour_line(c.packed,c.sample_rate,c.bit_count,width=321)

    def test_tal_phase_palette_carries_indices(self):
        symbols=np.tile(np.arange(8),7)
        ideal=encode_phase_palette(symbols)
        wire=unpack_bits(encode_levels(ideal),len(ideal))
        decoded=decode_phase_palette(wire)
        np.testing.assert_array_equal(decoded,symbols)
        with self.assertRaises(ValueError): decode_phase_palette(wire[:-1])
        with self.assertRaises(ValueError): decode_phase_palette(wire,samples_per_symbol=0)

    def test_line_sequential_carries_three_planes_and_rejects_missing_line(self):
        a=np.arange(4*12*3,dtype=np.uint8).reshape(4,12,3)
        wire=encode_line_sequential(a)
        np.testing.assert_array_equal(wire[0],a[0,:,0])
        np.testing.assert_array_equal(wire[1],a[0,:,1])
        np.testing.assert_array_equal(wire[2],a[0,:,2])
        np.testing.assert_array_equal(decode_line_sequential(wire),a)
        with self.assertRaises(ValueError): decode_line_sequential(wire[:-1])

    def test_artifact_prediction_detects_carrier_component(self):
        rate=20_000_000
        t=np.arange(4096)/rate
        pattern=0.5+0.2*np.sin(2*np.pi*4_433_618.75*t)
        d=artifact_colour_model(pattern)
        self.assertAlmostEqual(d["predicted_u"],0.2,places=10)
        self.assertAlmostEqual(d["predicted_v"],0,places=10)
        self.assertEqual(d["physical_artifact_colour"],"NOT RUN")

    def test_host_palette_is_explicit_software_mapping(self):
        gray=np.arange(256,dtype=np.uint8).reshape(16,16)
        rgb=apply_palette(gray,"phosphor")
        np.testing.assert_array_equal(rgb[:,:,1],gray)
        self.assertLess(int(rgb[8,0,0]),int(rgb[8,0,1]))
        with self.assertRaises(ValueError): apply_palette(gray,"rf-colour")


if __name__=="__main__": unittest.main()
