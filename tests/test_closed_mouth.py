"""Do not expose source lips on render failure, tracking loss or silent output."""
import asyncio
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
import numpy as np
from live_dub.continuity import ClosedMouthVideo, SpeechActivity, SilencePose, minimum_mouth_width
from live_dub.live_session import LiveSession


class ClosedMouthChecks(unittest.TestCase):
    def video(self):
        v=ClosedMouthVideo(b'blank')
        v.update_neutral(b'closed',0)
        return v

    def test_no_failed_source_frame_can_be_published(self):
        for state in [None,{'state':'warming'},{'mouth_replaced':False,'reason':'frontal_registration_required'},
                      {'mouth_replaced':False,'reason':'source_mouth_exceeds_opaque_region'}]:
            v=self.video()
            frame,status=v.choose(b'original-english-mouth',state,0)
            self.assertEqual(frame,b'closed')
            self.assertTrue(status['neutral_hold']);self.assertTrue(status['mouth_hidden'])
            self.assertFalse(status['mouth_replaced'])

    def test_deadline_and_stalled_source_use_closed_not_old_open_pose(self):
        for stalled in [False,True]:
            v=self.video();v.choose(b'generated-open',{'mouth_replaced':True},0)
            frame,status=v.choose(None if not stalled else b'generated-open',{'mouth_replaced':True},33,stalled=stalled)
            self.assertEqual(frame,b'closed')
            self.assertTrue(status['neutral_hold'])

    def test_only_initial_warmup_is_blank_and_reset_freezes_closed_whole_frame(self):
        v=ClosedMouthVideo(b'blank')
        self.assertEqual(v.choose(b'source',{'mouth_replaced':False},0)[0],b'blank')
        v.update_neutral(b'old-person-closed',0)
        v.update_neutral(None,1)
        self.assertEqual(v.choose(b'new-person-source',{},100)[0],b'old-person-closed')
        v.update_neutral(b'new-person-closed',1)
        self.assertEqual(v.choose(None,None,133)[0],b'old-person-closed')
        for stamp in [166,200,234]:
            frame,status=v.choose(b'new-generated',dict(mouth_replaced=True,identity_revision=1),stamp)
        self.assertEqual(frame,b'new-generated')
        self.assertFalse(status['neutral_hold'])

    def test_rendered_frames_queued_before_identity_reset_are_rejected(self):
        v=self.video()
        old=dict(state='active',mouth_replaced=True,identity_revision=0)
        self.assertEqual(v.choose(b'old-person-generated',old,0)[0],b'old-person-generated')
        # Rendering runs ahead of publication; old generated frames can still be queued.
        v.update_neutral(None,1)
        frame,status=v.choose(b'old-person-generated',old,33)
        self.assertEqual(frame,b'closed')
        self.assertFalse(status['mouth_replaced'])
        v.update_neutral(b'new-person-closed',1)
        frame,status=v.choose(b'old-person-generated',old,66)
        self.assertEqual(frame,b'closed')
        self.assertEqual(status['reason'],'identity_changed')

    def test_repeated_scene_resets_never_flash_black_or_publish_source_lips(self):
        v=self.video()
        v.choose(b'generated',dict(mouth_replaced=True,identity_revision=0),0)
        for revision in range(1,8):
            v.update_neutral(None,revision)
            frame,status=v.choose(b'raw-source',dict(mouth_replaced=False),revision*100)
            self.assertEqual(frame,b'closed')
            self.assertTrue(status['neutral_hold'])
            self.assertEqual(status['reason'],'recalibrating')
            v.update_neutral(b'another-closed-frame',revision)
            self.assertEqual(v.choose(None,None,revision*100+33)[0],b'closed')

    def test_inflight_snapshot_cannot_reverse_manual_clear(self):
        v=self.video();v.update_neutral(None,1)
        v.update_neutral(b'late-old-calibration',0)
        self.assertEqual(v.identity,1)
        self.assertIsNone(v.neutral)
        self.assertEqual(v.choose(None,None,100)[0],b'closed')

    def test_recovery_requires_stable_frames_and_minimum_hold(self):
        v=self.video();v.choose(b'generated',{'mouth_replaced':True},0)
        v.choose(None,None,33)
        for stamp in [66,99,132]:
            self.assertEqual(v.choose(b'generated',{'mouth_replaced':True},stamp)[0],b'closed')
        self.assertEqual(v.choose(b'generated',{'mouth_replaced':True},165)[0],b'generated')
        v.choose(None,None,198)
        v.choose(b'generated',{'mouth_replaced':True},231)
        v.choose(None,None,264)
        self.assertEqual(v.choose(b'generated',{'mouth_replaced':True},297)[0],b'closed')

    def test_neutral_refresh_does_not_make_a_hold_jump(self):
        v=self.video();v.choose(b'generated',{'mouth_replaced':True},0)
        v.choose(None,None,33)
        v.update_neutral(b'newer-closed',0)
        self.assertEqual(v.choose(None,None,66)[0],b'closed')

    def test_microphone_silence_does_not_cancel_queued_translation(self):
        a=SpeechActivity();start=48000
        a.append(np.full(480,1200,'<i2').tobytes(),start)
        self.assertFalse(a.active(0))
        self.assertTrue(a.active(start))
        self.assertTrue(a.active(start+4800))
        self.assertFalse(a.active(start+12000))
        self.assertLessEqual(len(a.intervals),2048)

    def test_digital_silence_and_dither_cannot_drive_idle_animation(self):
        a=SpeechActivity()
        a.append(bytes(48000*2),0)
        a.append(np.full(48000,2,'<i2').tobytes(),48000)
        self.assertFalse(a.active(1000));self.assertFalse(a.active(50000))
        gate=SilencePose()
        for stamp in range(0,1000,33):
            np.testing.assert_array_equal(gate.apply([.4,.2],stamp,False),[0,0])

    def test_silence_closure_uses_last_pose_not_new_model_drift(self):
        gate=SilencePose()
        gate.apply([.8,.4],0,True)
        np.testing.assert_allclose(gate.apply([.9,.9],33,False),[.8,.4])
        np.testing.assert_allclose(gate.apply([.9,.9],83,False),[.4,.2])
        np.testing.assert_array_equal(gate.apply([.9,.9],133,False),[0,0])
        np.testing.assert_array_equal(gate.apply([.9,.9],1000,False),[0,0])
        np.testing.assert_allclose(gate.apply([.2,.1],1033,True),[.2,.1])

    def test_size_hysteresis_preserves_calibrated_29px_face(self):
        self.assertLess(29,minimum_mouth_width(7))
        self.assertGreater(29,minimum_mouth_width(8))
        self.assertGreaterEqual(minimum_mouth_width(8),24)


class PublishedMouthChecks(unittest.IsolatedAsyncioTestCase):
    async def test_manual_clear_runs_on_gl_owner_and_keeps_translation(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','fr')
            import threading
            cleared=[]
            def clear():cleared.append(threading.get_ident());return 1
            s.visual=SimpleNamespace(clear_scene=clear,close=lambda:None)
            translator=object();s.translator=translator
            s.continuity=ClosedMouthVideo(b'blank');s.continuity.update_neutral(b'closed',0)
            try:
                self.assertEqual(await s.clear_scene(),{'cleared':True})
                self.assertNotEqual(cleared[0],threading.get_ident())
                self.assertIs(s.translator,translator)
                self.assertEqual(s.counts['scene_clears'],1)
                self.assertEqual(s.continuity.choose(None,None,33)[0],b'closed')
            finally:
                s.translator=None
                await s.close()

    async def test_actual_publisher_preserves_each_original_on_missing_invalid_or_stale_overlay(self):
        with tempfile.TemporaryDirectory() as directory:
            s=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','fr')
            s.epoch=time.monotonic()+.01;s.epoch_ms=1000;s.last_input_video=time.monotonic()
            s.continuity=ClosedMouthVideo(b'blank');s.continuity.update_neutral(b'closed',0)
            s.frames[0]=(b'original-english',{'state':'degraded','mouth_replaced':False})
            originals=[bytes([80+i])*(s.width*s.height)+bytes([128])*(s.width*s.height//2) for i in range(7)]
            s.frames[2]=(b'wrong-frame',dict(state='active',mouth_replaced=True,source_frame_id=1,identity_revision=0))
            s.frames[3]=(b'old-identity',dict(state='active',mouth_replaced=True,source_frame_id=3,identity_revision=99))
            s.frames[4]=(b'invalid-state',None)
            s.frames[5]=(b'valid-overlay',dict(state='active',mouth_replaced=True,source_frame_id=5,identity_revision=0))
            for i,raw in enumerate(originals):s.video.append((-4500+i*1000/30,i,raw))
            sent=[];done=asyncio.Event()
            async def send(kind,data,*args):
                sent.append(data)
                if len(sent)>=len(originals):done.set()
            s.output=SimpleNamespace(send=send)
            task=asyncio.create_task(s.video_publish())
            try:
                await asyncio.wait_for(done.wait(),1)
                self.assertEqual(sent,originals[:5]+[b'valid-overlay',originals[6]])
                self.assertEqual(s.counts['source_passthrough_frames'],6)
                self.assertEqual(s.counts['moving_source_cover_frames'],0)
                self.assertEqual(s.states['degraded'],6)
                self.assertFalse(s.latest_state['mouth_hidden'])
                self.assertTrue(s.latest_state['source_passthrough'])
                self.assertEqual(s.counts['neutral_hold_frames'],0)
                self.assertEqual(s.counts['source_return_runs'],1)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True)
                await s.close()
