"""A stopped studio must not retain decoded media into the next session."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
import numpy as np
from live_dub.live_session import LiveSession


class SessionBufferCleanupChecks(unittest.IsolatedAsyncioTestCase):
    async def test_close_releases_media_but_keeps_pcm_and_counter_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','fr')
            s.video.append((0,0,b'queued-video'))
            s.frames[0]=(b'rendered-video',{})
            s.observations[0]=(np.ones((4,4,3),'u1'),None)
            s.frame_mattes[0]=np.ones((4,4),'u1');s.pending_marks.append({'time':0})
            s.input_pending=np.ones(320,'f4');s.input_audio.put_nowait(b'input-audio')
            s.ledger.silence_until(480);evidence=s.ledger.evidence()
            s.counts['output_frames']=7
            s.last_render_state={'samples':8,'identity_revision':4};s.calibration_revision=4
            await s.close()
            for collection in (s.video,s.frames,s.observations,s.frame_mattes,s.pending_marks,s.ledger.parts):
                self.assertFalse(collection)
            self.assertEqual(s.input_pending.size,0);self.assertTrue(s.input_audio.empty())
            self.assertEqual(s.report()['ledger'],evidence)
            self.assertEqual(s.report()['counts']['output_frames'],7)
            self.assertEqual(s.report()['calibration_samples'],8)
            s.calibration_revision=5
            self.assertEqual(s.report()['calibration_samples'],0)
            self.assertTrue(s.finished)
