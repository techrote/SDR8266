import unittest
import numpy as np
from bytebang.metrics import signal_metrics,image_metrics


class MetricsTests(unittest.TestCase):
    def test_independent_amplitude_phase_harmonic_oracle(self):
        rate=48000
        t=np.arange(4800)/rate
        a=np.sin(2*np.pi*997*t)
        b=1.3*np.sin(2*np.pi*997*t+0.4)+0.05*np.sin(2*np.pi*3*997*t)+0.03
        m=signal_metrics(a,b,rate,fundamental_hz=997)
        self.assertAlmostEqual(m["gain"],1.3,places=10)
        self.assertAlmostEqual(m["phase_error_degrees"],np.degrees(0.4),places=10)
        self.assertAlmostEqual(m["thd_ratio"],0.05/1.3,places=10)

    def test_in_band_energy_uses_parseval_units(self):
        rate=48000
        t=np.arange(4800)/rate
        a=np.sin(2*np.pi*1000*t)
        b=a+0.01*np.sin(2*np.pi*3000*t)+0.04*np.sin(2*np.pi*12000*t)
        m=signal_metrics(a,b,rate,band_hz=5000)
        self.assertAlmostEqual(m["in_band_residual_rms"],0.01/np.sqrt(2),places=12)

    def test_perfect_and_zero_are_json_finite(self):
        m=signal_metrics(np.zeros(16),np.zeros(16),48000)
        self.assertIsNone(m["snr_db"])
        self.assertTrue(m["exact_match"])
        self.assertEqual(image_metrics(np.zeros((4,4)),np.ones((4,4)))["rmse_lsb"],1)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): signal_metrics([0]*16,[0]*15,48000)
        with self.assertRaises(ValueError): signal_metrics([0]*16,[0]*16,0)
        with self.assertRaises(ValueError): signal_metrics([0]*16,[0]*16,48000,band_hz=24001)

    def test_no_in_band_harmonic_is_not_reported_as_zero_distortion(self):
        source=np.sin(2*np.pi*18000*np.arange(4800)/48000)
        measured=signal_metrics(source,source,48000,fundamental_hz=18000)
        self.assertEqual(measured["harmonic_orders"],[])
        self.assertIsNone(measured["thd_ratio"])


if __name__=="__main__": unittest.main()
