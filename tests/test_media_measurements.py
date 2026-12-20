"""Audio onset measurements must reject isolated pre-roll clicks, without media services."""
import unittest
import numpy as np
from scripts.run_media_trial import energetic_onset,energetic_end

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

    def test_end_excludes_trailing_dither_and_isolated_click(self):
        pcm=np.full(480*30,2,dtype='<i2');pcm[480*5:480*8]=1000;pcm[480*25:480*25+10]=5000
        self.assertEqual(energetic_end(pcm.tobytes()),80)
        self.assertIsNone(energetic_end(b''))

class EncodedFixtureChecks(unittest.TestCase):
    def test_access_units_keep_headers_and_variable_annexb_prefixes(self):
        from scripts.run_media_trial import annexb_access_units
        first=b'\x00\x00\x00\x01\x09\x10\x00\x00\x01\x65\x88'
        second=b'\x00\x00\x01\x09\x30\x00\x00\x01\x41\x99'
        self.assertEqual(annexb_access_units(first+second),[first,second])
        with self.assertRaises(ValueError):annexb_access_units(b'no frame delimiters')
