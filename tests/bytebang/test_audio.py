import unittest
import tempfile
from pathlib import Path
import wave
import numpy as np
from bytebang.audio import generate_audio,encode_audio,reconstruct_audio,write_wav,multiplex_audio,demultiplex_audio,AUDIO_KINDS
from bytebang.metrics import signal_metrics


class AudioTests(unittest.TestCase):
    def test_sigma_delta_sine_frequency_and_fidelity(self):
        a=generate_audio(duration=0.1,frequency=1000)
        w=encode_audio(a,oversample=64)
        b=reconstruct_audio(w)
        m=signal_metrics(a,b,48000,fundamental_hz=1000,band_hz=20000)
        self.assertLess(m["rms_error"],0.02)
        self.assertGreater(m["snr_db"],29)
        peak=int(np.argmax(np.abs(np.fft.rfft(b))))
        self.assertEqual(peak*48000/len(b),1000)
        self.assertEqual(w.sample_rate,3_072_000)
        self.assertFalse(w.metadata["television_sound_carrier"])

    def test_oscillator_portfolio_finite_and_deterministic(self):
        for kind in AUDIO_KINDS:
            a=generate_audio(kind,duration=0.02)
            np.testing.assert_array_equal(a,generate_audio(kind,duration=0.02))
            self.assertLessEqual(np.max(np.abs(a)),0.8+1e-12)
            self.assertGreater(float(np.std(a)),0.1)

    def test_multichannel_one_bit_roundtrip_preserves_independence(self):
        left=generate_audio(duration=0.02,frequency=500)
        right=generate_audio(duration=0.02,frequency=1500)
        wire=multiplex_audio((left,right))
        restored=reconstruct_audio(encode_audio(wire,oversample=64))
        a,b=demultiplex_audio(restored,2)
        self.assertLess(np.sqrt(np.mean((a-left)**2)),0.02)
        self.assertLess(np.sqrt(np.mean((b-right)**2)),0.02)
        self.assertGreater(np.sqrt(np.mean((a-b)**2)),0.5)

    def test_wav_header_and_samples(self):
        a=generate_audio(duration=0.01)
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"audio.wav"
            write_wav(p,a)
            with wave.open(str(p),"rb") as r:
                self.assertEqual((r.getframerate(),r.getnchannels(),r.getsampwidth(),r.getnframes()),(48000,1,2,len(a)))
                b=np.frombuffer(r.readframes(len(a)),dtype="<i2")/32767
        self.assertLess(np.max(np.abs(a-b)),1/32767)

    def test_invalid_and_resource_exhaustion(self):
        for kwargs in ({"duration":10},{"frequency":24000},{"sample_rate":0},{"duration":float("nan")}):
            with self.assertRaises(ValueError): generate_audio(**kwargs)
        with self.assertRaises(ValueError): encode_audio(np.zeros(100000),oversample=256)
        with self.assertRaises(ValueError): encode_audio([np.nan]*8)
        with self.assertRaises(ValueError): demultiplex_audio([1,2,3],2)


if __name__=="__main__": unittest.main()
