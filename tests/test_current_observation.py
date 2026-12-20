"""Current-frame recovery must not inherit failed detections or chained flow drift."""
import unittest
import asyncio
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import cv2
import numpy as np
from live_dub.current_observation import current_landmarks
from live_dub.passive_mouth import track_observation


class CurrentRegistrationChecks(unittest.TestCase):
    def test_rejected_exact_detection_recovers_from_independent_reference(self):
        image=np.zeros((64,64,3),'u1')
        bad=np.full((468,2),np.nan,'f4');good=np.full((468,2),20,'f4')
        references=[(image,bad),(image,good)]
        with patch('live_dub.current_observation.track_observation',side_effect=[bad,good]) as track:
            points,flow,attempts=current_landmarks(image,bad,references,lambda p:p[0,0]>=0)
        self.assertIs(points,good);self.assertTrue(flow);self.assertEqual(attempts,2)
        self.assertEqual(track.call_count,2)
        np.testing.assert_array_equal(references[0][1],bad)

    def test_rejected_visible_pose_cannot_be_overwritten_by_different_neighbour(self):
        image=np.zeros((64,64,3),'u1')
        turned=np.full((468,2),30,'f4');frontal=np.full((468,2),20,'f4')
        with patch('live_dub.current_observation.track_observation',return_value=frontal):
            selected,flow,_=current_landmarks(image,turned,[(image,frontal)],lambda p:p[0,0]<25)
        self.assertIsNone(selected);self.assertFalse(flow)

    def test_exact_detection_does_not_evaluate_lazy_neighbour_crops(self):
        image=np.zeros((64,64,3),'u1');points=np.ones((468,2),'f4')
        def references():
            raise AssertionError('Unnecessary neighbour work')
            yield
        selected,flow,_=current_landmarks(image,points,references())
        self.assertIs(selected,points);self.assertFalse(flow)

    def test_exact_valid_detection_does_not_invoke_flow(self):
        image=np.zeros((64,64,3),'u1');points=np.ones((468,2),'f4')
        with patch('live_dub.current_observation.track_observation') as track:
            selected,flow,attempts=current_landmarks(image,points,[(image,points)])
        self.assertIs(selected,points);self.assertFalse(flow);self.assertEqual(attempts,0)
        track.assert_not_called()

    def test_missing_exact_detection_can_recover_but_uncertain_candidates_stay_rejected(self):
        image=np.zeros((64,64,3),'u1');points=np.ones((468,2),'f4')
        with patch('live_dub.current_observation.track_observation',return_value=points):
            selected,flow,_=current_landmarks(image,None,[(image,points)],lambda p:False)
        self.assertIsNone(selected);self.assertFalse(flow)

    def test_recovery_work_is_bounded(self):
        image=np.zeros((64,64,3),'u1');points=np.ones((468,2),'f4')
        with patch('live_dub.current_observation.track_observation',return_value=None) as track:
            selected,_,attempts=current_landmarks(image,None,[(image,points)]*20)
        self.assertIsNone(selected);self.assertEqual(attempts,3);self.assertEqual(track.call_count,3)

    def test_missing_backward_flow_is_a_tracking_miss(self):
        image=np.zeros((64,64),'u1');points=np.full((468,2),20,'f4')
        forward=(np.full((26,1,2),20,'f4'),np.ones((26,1),'u1'),np.zeros((26,1),'f4'))
        with patch('cv2.calcOpticalFlowPyrLK',side_effect=[forward,(None,None,None)]):
            self.assertIsNone(track_observation(image,image,points))

    def test_real_flow_preserves_current_motion_not_reference_pixels(self):
        rng=np.random.default_rng(24)
        before=rng.integers(0,256,(96,128,3),'u1')
        image=cv2.warpAffine(before,np.array([[1,0,2],[0,1,1]],'f4'),(128,96))
        points=rng.uniform([25,25],[100,70],(468,2)).astype('f4')
        chosen,flow,_=current_landmarks(image,None,[(before,points)])
        self.assertTrue(flow)
        self.assertLess(np.median(np.linalg.norm(chosen-points-[2,1],axis=1)),.25)



class SceneBoundaryChecks(unittest.IsolatedAsyncioTestCase):
    async def test_clear_scene_discards_inflight_old_calibration_result(self):
        from live_dub.live_session import LiveSession
        from live_dub.colour709 import encode_i420_fast
        with tempfile.TemporaryDirectory() as directory:
            session=LiveSession(SimpleNamespace(work=Path(directory)),'palabra','es')
            image=np.full((360,640,3),100,'u1');raw=encode_i420_fast(image)
            session.epoch=time.monotonic()-4.35;session.counts['source_frames']=1
            session.video.append((0,0,raw));session.observations[0]=(image,None)
            entered=asyncio.Event();release=asyncio.Event()
            visual=SimpleNamespace(worker=SimpleNamespace(),identity_revision=0,
                composite_alpha=np.ones((360,640),'f4'),push_marks=lambda marks:None,close=lambda:None)
            visual.render=lambda image,*args,**kwargs:(image,dict(state='engineering_preview',mouth_replaced=True,samples=8))
            def clear():visual.identity_revision=1;return 1
            visual.clear_scene=clear;session.visual=visual
            original_owner=session.owner
            async def owner(fn,*args):
                if fn==visual.clear_scene:return fn(*args)
                result=fn(*args);entered.set();await release.wait();return result
            session.owner=owner
            task=asyncio.create_task(session.video_render())
            try:
                await asyncio.wait_for(entered.wait(),1)
                await session.clear_scene();release.set()
                await asyncio.sleep(.02)
                self.assertFalse(session.calibration_ready)
                self.assertNotIn(0,session.frames)
                self.assertEqual(session.counts['stale_scene_renders_discarded'],1)
            finally:
                release.set();task.cancel();await asyncio.gather(task,return_exceptions=True)
                session.owner=original_owner;await session.close()


if __name__=='__main__':unittest.main()
