import unittest
import numpy as np
from live_dub.appearance_keyframes import AppearanceKeyframes,SceneLightWatch,appearance_state


def state(yaw=0.,light=100.,background=150.):
    return dict(yaw=yaw,pitch=.5,roll=0.,gap=.01,width=80.,face=np.full((2,3),light,'f4'),background=None if background is None else np.full(3,background,'f4'))


class KeyframeChecks(unittest.TestCase):
    def capture(self,bank,values,meta,seq,ms,quality,**kwargs):
        bank.note_rendered_source(seq,ms);return bank.capture(values,meta,seq,ms,quality,**kwargs)
    def bank(self):return AppearanceKeyframes(np.full((5,3),100.,'f4'),state(),0,0)
    def test_future_capture_cannot_change_current_material(self):
        bank=self.bank();bank.capture(np.full((5,3),50.),state(.08,60,90),100,3300,5.)
        self.assertEqual(len(bank.entries),1)
        for i in range(20):self.assertIsNone(bank.step(state(.08,60,90),i,i*50))
        self.assertEqual(bank.applied,{1:1.})
    def test_persistent_view_change_fades_then_reuses_earlier_reference(self):
        bank=self.bank();entry=self.capture(bank,np.full((5,3),50.),state(.08),1,10,5.)
        commits=[]
        for i in range(2,35):
            values=bank.step(state(.08),i,i*100)
            if values is not None:commits.append(values.copy())
        self.assertEqual(bank.applied,{entry['id']:1.})
        self.assertTrue(any(50<q[0,0]<100 for q in commits))
        for i in range(35,65):bank.step(state(),i,i*100)
        self.assertEqual(bank.applied,{1:1.})
    def test_brief_pose_noise_does_not_switch(self):
        bank=self.bank();self.capture(bank,np.full((5,3),50.),state(.08),1,10,5.)
        for i in range(2,30):bank.step(state(.08 if i%2 else 0),i,i*100)
        self.assertEqual(bank.applied,{1:1.})
    def test_unknown_state_or_time_gap_cannot_complete_a_stale_dwell(self):
        bank=self.bank();self.capture(bank,np.full((5,3),50.),state(.08),1,10,5.)
        bank.step(state(.08),2,100);bank.step(state(.08),3,200)
        bank.step(None,4,300);bank.step(state(.08),5,400);bank.step(state(.08),6,500)
        self.assertEqual(bank.applied,{1:1.});self.assertIsNone(bank.switch_ms)
        bank=self.bank();self.capture(bank,np.full((5,3),50.),state(.08),1,10,5.)
        bank.step(state(.08),2,100);bank.step(state(.08),3,200);bank.step(state(.08),5,800)
        self.assertIsNone(bank.switch_ms)

    def test_bank_is_bounded_and_input_values_are_copied(self):
        bank=self.bank();values=np.full((5,3),50.,'f4');meta=state(.08)
        entry=self.capture(bank,values,meta,1,10,5.);values[:]=0;meta['face'][:]=1
        self.assertEqual(entry['values'][0,0],50);self.assertEqual(entry['state']['face'][0,0],100)
        for i in range(2,40):self.capture(bank,np.full((5,3),50.),state(.08,50+i,100+i),i,i*100,5+i)
        self.assertLessEqual(len(bank.entries),6);self.assertIn(1,[e['id'] for e in bank.entries])
    def test_bad_identity_open_mouth_and_reordered_capture_are_refused(self):
        bank=self.bank();meta=state();meta['gap']=.3
        self.assertIsNone(bank.capture(np.ones((5,3)),meta,1,10,5.))
        self.assertIsNone(bank.capture(np.ones((5,3)),state(),2,20,5.,identity=9))
        self.assertIsNone(bank.capture(np.ones((5,3)),state(),0,0,5.))


class LightChecks(unittest.TestCase):
    def test_head_shading_without_background_change_is_not_a_scene_event(self):
        watch=SceneLightWatch();watch.observe(state(),0)
        for ms in range(100,2000,100):watch.observe(state(.1,65,150),ms)
        self.assertEqual(len(watch.events),0)
    def test_scene_change_requires_persistence_and_detects_return(self):
        watch=SceneLightWatch();watch.observe(state(),0)
        for ms in range(100,400,100):watch.observe(state(light=70,background=105),ms)
        self.assertEqual(len(watch.events),0)
        watch.observe(state(),400)
        for ms in range(500,1300,100):watch.observe(state(light=70,background=105),ms)
        self.assertEqual(len(watch.events),1)
        for ms in range(1300,2100,100):watch.observe(state(),ms)
        self.assertEqual(len(watch.events),2)
    def test_oscillating_background_is_not_a_persistent_scene_change(self):
        watch=SceneLightWatch();watch.observe(state(),0)
        for ms in range(100,2000,100):watch.observe(state(light=70,background=105 if ms%200 else 190),ms)
        self.assertEqual(len(watch.events),0)

    def test_background_only_change_is_labelled_unconfirmed(self):
        watch=SceneLightWatch();watch.observe(state(),0)
        report=watch.observe(state(background=100),100)
        self.assertIn('Background changed',report['state']);self.assertEqual(len(watch.events),0)

    def test_source_pixels_supply_face_and_robust_background_descriptors(self):
        image=np.full((160,160,3),[100,120,140],'u1');p=np.full((468,2),[80,100],'f4')
        p[33]=[60,60];p[263]=[100,60];p[1]=[80,75];p[2]=[80,90]
        p[61]=[64,112];p[291]=[96,112];p[13]=[80,110];p[14]=[80,110.2]
        p[205]=[65,100];p[425]=[95,100];p[152]=[80,145]
        observed=appearance_state(image,p)
        np.testing.assert_array_equal(observed['face'],[[100,120,140]]*2)
        np.testing.assert_array_equal(observed['background'],[100,120,140])
        image[3:14,19:33]=[30,40,50]
        np.testing.assert_array_equal(appearance_state(image,p)['background'],[100,120,140])
        p[0]=np.nan;self.assertIsNone(appearance_state(image,p))

    def test_unavailable_background_cannot_confirm_scene_change(self):
        watch=SceneLightWatch();watch.observe(state(background=None),0)
        for ms in range(100,2000,100):watch.observe(state(light=70,background=None),ms)
        self.assertEqual(len(watch.events),0)



class RefinementChecks(unittest.TestCase):
    def test_neck_and_lip_core_have_zero_influence(self):
        from live_dub.appearance_keyframes import refinement_weights
        p=np.full((468,2),[100,100],'f4')
        from live_dub.face_warp import LOWER_FACE
        angle=np.linspace(np.pi,0,len(LOWER_FACE));p[LOWER_FACE]=np.c_[100+90*np.cos(angle),50+130*np.sin(angle)]
        p[33]=[60,40];p[263]=[140,40];p[61]=[60,100];p[291]=[140,100]
        p[0]=[100,95];p[17]=[100,105];p[234]=[10,50];p[454]=[190,50];p[152]=[100,180]
        q=np.array([[100,100],[60,100],[140,100],[100,190],[170,100],[175,100],[175,140],[25,140]],'f4')
        w=refinement_weights(p,q)
        np.testing.assert_array_equal(w[:4],0);np.testing.assert_array_equal(w[6:],0)
        self.assertGreater(w[4],0);self.assertLessEqual(float(w.max()),1)
    def test_eligibility_feathers_instead_of_a_hard_material_boundary(self):
        from live_dub.appearance_keyframes import eligibility_feather
        valid=np.zeros((30,30),'u1');valid[2:28,2:28]=1;valid[15,15]=0
        weights=eligibility_feather(valid)
        self.assertEqual(weights[15,15],0);self.assertLess(weights[15,14],weights[15,10])
        self.assertEqual(weights[0,0],0)

    def test_outlier_shadow_cannot_paint_a_black_object(self):
        from live_dub.appearance_keyframes import bounded_refinement
        seed=np.full((3,3),130,'f4');candidate=np.zeros_like(seed)
        values=bounded_refinement(seed,candidate,np.array([0,.5,1],'f4'))
        np.testing.assert_array_equal(values[:,0],[130,120,110])
        self.assertLessEqual(np.max(abs(values-seed)),20)


if __name__=='__main__':unittest.main()
