"""Bounded observation hold, clock and opt-in animation checks; no GPU/provider."""
import json
from pathlib import Path
import unittest
import numpy as np
from live_dub.passive_mouth import PassiveMouth,animation_pipeline


class ContinuityChecks(unittest.TestCase):
    def worker(self,steady=True):
        w=PassiveMouth.__new__(PassiveMouth)
        w.steady=steady;w.last_good=None
        w.last_time=None;w.last_landmarks=None;w.thumb=None
        w.lost_frames=0;w.lost_since=None;w.jaw_identity_delta=0.;w.jaw_identity_time=0
        def render(frame,values,stamp,output_ms=None):
            w.last_time=stamp
            if frame[0,0,0]==99:
                w.last_landmarks=None;w.lost_frames+=1;w.lost_since=stamp
                return frame.copy(),dict(state='degraded',reason='single_face_required')
            w.last_landmarks=np.zeros((468,2),np.float32)
            return np.full_like(frame,round(values[0]*100)),dict(state='engineering_preview',mouth_replaced=True)
        w._render=render
        return w

    def test_hold_updates_french_pose_and_preserves_failed_observation(self):
        w=self.worker();frame=np.zeros((8,8,3),np.uint8)
        w.render(frame,[.1],1000,output_ms=3000)
        out,state=w.render(frame+99,[.8],1067,output_ms=3067)
        self.assertTrue(state['observation_held'])
        self.assertTrue((out==80).all())  # today's French pose, not old generated pixels
        self.assertEqual(w.last_good[0],3000)  # holds cannot renew their own lease
        self.assertIsNone(w.last_landmarks)
        self.assertEqual(w.last_time,1067)

    def test_hold_expires_on_audio_clock_even_with_frozen_source_clock(self):
        w=self.worker();frame=np.zeros((8,8,3),np.uint8)
        w.render(frame,[.1],1000,output_ms=3000)
        _,state=w.render(frame+99,[.8],1000,output_ms=3200)
        self.assertTrue(state['observation_held'])
        out,state=w.render(frame+99,[.8],1000,output_ms=3201)
        self.assertFalse(state['observation_held']);self.assertEqual(state['state'],'degraded')
        self.assertTrue((out==99).all())

    def test_cached_success_does_not_extend_observation_lease(self):
        w=self.worker();frame=np.zeros((8,8,3),np.uint8)
        w.render(frame,[.1],1000,output_ms=3000)
        w.render(frame,[.3],1000,output_ms=3199)
        self.assertEqual(w.last_good[0],3000)
        _,state=w.render(frame+99,[.8],1000,output_ms=3201)
        self.assertFalse(state['observation_held'])

    def test_safety_refusals_do_not_trigger_hold(self):
        w=self.worker();frame=np.zeros((8,8,3),np.uint8)
        w.render(frame,[.1],1000,output_ms=3000)
        for reason in ['jaw_correction_refused','source_mouth_exceeds_opaque_region','generated_mouth_exceeds_opaque_region']:
            w._render=lambda *a:(frame+99,dict(state='degraded',reason=reason))
            _,state=w.render(frame+99,[.8],1067,output_ms=3067)
            self.assertFalse(state['observation_held'])

    def test_hold_preserves_jaw_filter_state(self):
        w=self.worker();frame=np.zeros((8,8,3),np.uint8)
        w.render(frame,[.1],1000,output_ms=3000)
        original=w._render
        def render(*a):
            result=original(*a)
            if result[1].get('mouth_replaced'):
                w.jaw_identity_delta=99.;w.jaw_identity_time=1067
            return result
        w._render=render
        w.render(frame+99,[.8],1067,output_ms=3067)
        self.assertEqual(w.jaw_identity_delta,0.);self.assertEqual(w.jaw_identity_time,0)

    def test_default_does_not_hold(self):
        w=self.worker(False);frame=np.zeros((8,8,3),np.uint8)
        w.render(frame,[.1],1000)
        out,state=w.render(frame+99,[.8],1067)
        self.assertEqual(state['state'],'degraded');self.assertTrue((out==99).all())
        self.assertIsNone(w.last_good)

    def test_new_identity_reset_clears_hold(self):
        w=self.worker();w.last_good=('old identity',)
        w.count=np.zeros((2,2),np.int32);w.original_texture=np.zeros((2,2,3));w.texture=w.original_texture.copy()
        w.reset();self.assertIsNone(w.last_good);self.assertEqual(w.samples,0)

    def test_interpolation_is_opt_in_and_does_not_shift_timestamps(self):
        cfg=json.loads((Path(__file__).parents[1]/'live_dub/render_config.json').read_text())
        old=json.loads(json.dumps(cfg))
        stage,mx=animation_pipeline(cfg,15,True)
        self.assertFalse(stage.no_euro);self.assertEqual(stage.filters,{})
        self.assertTrue(stage.driver_filters);self.assertEqual(mx.lookahead_ms,40)
        self.assertEqual(cfg,old)
        a=np.zeros(len(cfg['resultOrder']));b=a.copy();b[0]=.1
        mx.push(1000,a);mx.push(1040,b)
        values=mx.tick(1020)
        self.assertAlmostEqual(values[0],.05)
        self.assertEqual(mx.times,[1000,1040])
        stage,default=animation_pipeline(cfg,15,False)
        self.assertFalse(stage.no_euro);self.assertEqual(default.lookahead_ms,0)


if __name__=='__main__':unittest.main()
