import unittest
import numpy as np
from live_dub.source_activity import SourceQuietTimeline


class SourceQuietChecks(unittest.TestCase):
    def pcm(self,n,level=0):return np.full(n,level,dtype='<i2').tobytes()
    def test_quiet_is_tied_to_requested_source_time(self):
        t=SourceQuietTimeline();t.add(0,self.pcm(24000));t.add(24000,self.pcm(24000,1000))
        self.assertTrue(t.quiet(20000));self.assertFalse(t.quiet(40000));self.assertTrue(t.quiet(20000))
    def test_missing_context_is_unknown(self):
        t=SourceQuietTimeline();t.add(4800,self.pcm(12000));self.assertIsNone(t.quiet(12000))
    def test_audio_gaps_are_not_silence(self):
        t=SourceQuietTimeline();t.add(0,self.pcm(4800));t.add(9600,self.pcm(12000));self.assertIsNone(t.quiet(12000))
    def test_old_and_overlapping_packets_do_not_rewrite_evidence(self):
        t=SourceQuietTimeline();t.add(0,self.pcm(24000,1000));t.add(0,self.pcm(24000));self.assertFalse(t.quiet(20000))
    def test_retention_is_bounded(self):
        t=SourceQuietTimeline(history_seconds=1)
        for i in range(400):t.add(i*480,self.pcm(480))
        self.assertLess(len(t.blocks),103);self.assertIsNone(t.quiet(12000));self.assertTrue(t.quiet(190000))
    def test_muted_observations_remain_unknown_after_unmute(self):
        t=SourceQuietTimeline();t.add(0,self.pcm(24000),known=False)
        t.add(24000,self.pcm(24000));self.assertIsNone(t.quiet(20000));self.assertTrue(t.quiet(40000))
    def test_repaired_or_misaligned_video_never_reuses_quiet_evidence(self):
        t=SourceQuietTimeline();t.add(0,self.pcm(24000))
        t.note_video(1,True);t.note_video(2,False)
        self.assertTrue(t.video_quiet(1,20000));self.assertIsNone(t.video_quiet(2,20000))
        t.clear();self.assertIsNone(t.video_quiet(1,20000));self.assertFalse(t.blocks)
    def test_video_clock_evidence_is_bounded(self):
        t=SourceQuietTimeline()
        for i in range(1000):t.note_video(i,True)
        self.assertEqual(len(t.video),512);self.assertNotIn(0,t.video)
