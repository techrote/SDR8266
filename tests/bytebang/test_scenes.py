import unittest
import hashlib
import numpy as np
from bytebang.scenes import SCENES,render_scene,ordered_dither


class SceneTests(unittest.TestCase):
    def test_portfolio_is_deterministic_distinct_and_animated(self):
        hashes=set()
        for name in SCENES:
            a=render_scene(name,96,72,13)
            b=render_scene(name,96,72,14)
            np.testing.assert_array_equal(a,render_scene(name,96,72,13))
            self.assertEqual(a.dtype,np.uint8)
            self.assertGreater(float(a.std()),15)
            hashes.add(hashlib.sha256(a.tobytes()).hexdigest())
            if name!="testcard": self.assertGreater(np.count_nonzero(a!=b),72)
        self.assertEqual(len(hashes),len(SCENES))

    def test_ordered_dither_is_bounded_and_uses_declared_levels(self):
        a=ordered_dither(render_scene("plasma",64,48),4)
        self.assertTrue(set(np.unique(a)).issubset({0,85,170,255}))

    def test_invalid_parameters(self):
        for args in (("unknown",64,48,0),("plasma",640,480,0),("gate",1,1,-1),("rain",1.5,1,0)):
            with self.assertRaises(ValueError): render_scene(*args)


if __name__=="__main__": unittest.main()
