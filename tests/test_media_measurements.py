"""Audio onset measurements must reject isolated pre-roll clicks, without media services."""
import unittest
import numpy as np
from scripts.run_media_trial import energetic_onset

class AudioOnsetChecks(unittest.TestCase):
    def test_sustained_voice_is_distinct_from_short_click_or_dither(self):
        pcm=np.full(480*20,2,dtype='<i2')
        pcm[0:10]=5000
        pcm[480*10:480*12]=1000
        self.assertEqual(energetic_onset(pcm.tobytes()),100)
        pcm[480*10:480*12]=2
        self.assertIsNone(energetic_onset(pcm.tobytes()))
    def test_empty_audio_has_no_onset(self):
        self.assertIsNone(energetic_onset(b''))
