import unittest
import cv2
import numpy as np
from live_dub.mouth_evidence import INNER,OUTER,EvidenceBank,prepare_observation,polygon
from live_dub.mouth_photo import photo_layer
from live_dub.appearance_settings import parse_options,options_for


def fixture(gap=.15,seq=1,colour=0):
    p=np.tile([80.,50.],(468,1)).astype('f4')
    p[33]=[45,30];p[263]=[115,30];p[1]=[80,45];p[205]=[52,65];p[425]=[108,65]
    for ids,width,height in ((INNER,18,gap*20),(OUTER,20,gap*20+4)):
        for i,k in enumerate(ids):
            theta=i*np.pi/10;p[k]=[80-width*np.cos(theta),75-height*np.sin(theta)]
    image=np.full((128,160,3),[70+colour,100+colour,160+colour],np.uint8)
    cv2.fillPoly(image,[np.rint(p[OUTER]).astype('i4')],(70+colour,70+colour,130+colour))
    oral=polygon(image.shape,p[INNER]);image[oral]=[25+colour,35+colour,45+colour]
    yy,xx=np.mgrid[:128,:160]
    teeth=oral&(yy<75)&(yy>75-gap*18)&(xx>67)&(xx<93);image[teeth]=[170+colour,180+colour,190+colour]
    # A real low-contrast lip gradient provides detail in a closed sample too.
    image[:,:,0]=np.clip(image[:,:,0].astype(int)+(xx%3),0,255)
    o,reason=prepare_observation(image,p,seq,seq*500,0)
    if reason:raise AssertionError(reason)
    return o


class MouthEvidenceChecks(unittest.TestCase):
    def test_capture_keeps_a_native_crop_and_open_closed_evidence(self):
        closed=fixture(.02);opened=fixture(.3,2)
        self.assertLess(closed.image.shape[1],100)
        self.assertEqual(round(closed.native_width),40)
        self.assertNotIn('teeth',closed.regions)
        self.assertIn('teeth',opened.regions)
        bank=EvidenceBank();bank.admit(closed);bank.admit(opened)
        self.assertEqual(bank.report()['bins'][0],1)
        self.assertEqual(bank.report()['stored'],2)
    def test_no_current_or_future_donor_and_identity_is_required(self):
        o=fixture();bank=EvidenceBank();entry=bank.admit(o)
        target=dict(o.descriptor,native_width=o.native_width)
        self.assertFalse(bank.candidates(target,o.seq,o.light))
        self.assertTrue(bank.candidates(target,o.seq+1,o.light))
        bank.reset(2);self.assertIsNone(bank.admit(o))
    def test_light_and_detail_mismatch_do_not_use_stale_photos(self):
        o=fixture();bank=EvidenceBank();entry=bank.admit(o)
        target=dict(o.descriptor,native_width=o.native_width)
        self.assertFalse(bank.candidates(target,3,o.light*1.8))
        target['native_width']=80
        self.assertFalse(bank.candidates(target,3,o.light))
    def test_new_lighting_can_displace_a_sharper_stale_sample_but_not_active(self):
        bank=EvidenceBank(limit=2)
        a=fixture(.08,1);b=fixture(.2,2,1)
        ea=bank.admit(a);eb=bank.admit(b);bank.active={ea['id']}
        c=fixture(.3,3,2);c.light*=1.5;c.detail=.5
        self.assertIsNotNone(bank.admit(c))
        self.assertIn(ea,bank.entries);self.assertNotIn(eb,bank.entries)
    def test_full_bank_preserves_last_closed_and_prefers_duplicate_bins(self):
        bank=EvidenceBank(limit=4)
        closed=bank.admit(fixture(.02,1))
        a=bank.admit(fixture(.15,2,1));b=bank.admit(fixture(.16,3,2))
        unique=bank.admit(fixture(.3,4,3))
        bank.admit(fixture(.4,5,4))
        ids={e['id'] for e in bank.entries}
        self.assertIn(closed['id'],ids);self.assertIn(unique['id'],ids)
        self.assertEqual(len({a['id'],b['id']}&ids),1)

    def test_bounded_frozen_and_repeated_content(self):
        bank=EvidenceBank(limit=3);o=fixture()
        bank.admit(o);self.assertIsNone(bank.admit(o))
        bank.frozen=True;self.assertIsNone(bank.admit(fixture(.25,3)))
        bank.frozen=False
        for i in range(15):bank.admit(fixture(.04+i*.02,i+2,i%4))
        self.assertLessEqual(len(bank.entries),3)
    def test_coverage_requires_closed_and_diverse_current_light_states(self):
        bank=EvidenceBank()
        for i,gap in enumerate((.02,.07,.14,.2,.27,.32)):bank.admit(fixture(gap,i+1,i))
        target=dict(fixture().descriptor)
        self.assertTrue(bank.coverage(99,fixture().light,target)['ready'])
        self.assertFalse(bank.coverage(99,fixture().light*2,target)['ready'])
    def test_photo_interior_is_rigid_instead_of_stretched(self):
        o=fixture(.3);entry=dict(observation=o)
        target=o.rings+np.array([70,40])
        layer=photo_layer(entry,target,(256,256,3))
        self.assertIsNotNone(layer)
        # At equal scale, the similarity layer is an exact translated photo.
        low=layer['low'];center=np.rint((target[5]+target[15])/2-low).astype(int)
        source=np.rint((o.rings[5]+o.rings[15])/2).astype(int)
        np.testing.assert_array_equal(layer['interior'][center[1],center[0]],o.image[source[1],source[0]])
    def test_settings_reject_unbounded_unknown_or_nonboolean_controls(self):
        for bad in ({'mode':'unknown'},{'opening_gain':float('nan')},{'opening_gain':5},{'collect':1},{'api_key':'x'}):
            with self.assertRaises(ValueError):parse_options(bad)
        self.assertTrue(parse_options({'lighting':True}).enabled)
        self.assertFalse(parse_options({'collect':False},options_for('auto')).collect)
        self.assertTrue(options_for('auto').collect)
        self.assertTrue(parse_options({'frozen':True},options_for('auto')).frozen)


class FrozenIdentityChecks(unittest.TestCase):
    def test_clear_discards_frozen_prior_identity_colours_and_photos(self):
        from types import SimpleNamespace
        from live_dub.mouth_lab import MouthLab
        worker=SimpleNamespace(identity_revision=0,renderer=SimpleNamespace(appearance_palette={},appearance_mix=0,appearance_opening=1))
        lab=MouthLab(worker,parse_options({'frozen':True},options_for('auto')))
        try:
            lab.bank.admit(fixture(.3));lab.frozen_palette={'teeth':np.array([180,190,200])};lab.material_mix=1.
            worker.identity_revision=2;lab.reset()
            self.assertEqual(lab.identity,2);self.assertFalse(lab.bank.entries)
            self.assertEqual(lab.frozen_palette,{});self.assertEqual(lab.material_mix,0.)
            self.assertTrue(lab.bank.frozen);self.assertFalse(worker.renderer.appearance_palette)
        finally:lab.close()

class CostGuardChecks(unittest.TestCase):
    def test_latched_guard_skips_expensive_photo_contour_work(self):
        from types import SimpleNamespace
        from live_dub.mouth_lab import MouthLab
        worker=SimpleNamespace(identity_revision=0,last_landmarks=fixture().points)
        lab=MouthLab(worker,options_for('nearest'))
        try:
            def unexpected(*args):raise AssertionError('cost guard reached contour work')
            lab.rig=SimpleNamespace(valid=True,frame_rings=unexpected);lab.cost_disabled=True
            image=np.full((12,12,3),120,'u1')
            result=lab.finish(image,image,np.ones(1),3,100,np.array([[1,0,0],[0,1,0]],'f4'))
            self.assertIs(result,image)
            self.assertIn('cost guard',lab.reason)
        finally:lab.close()

class PhotoEpisodeChecks(unittest.TestCase):
    def test_rejected_closed_frame_still_starts_a_new_open_episode(self):
        from types import SimpleNamespace
        from live_dub.mouth_lab import MouthLab
        from live_dub.mouth_evidence import LIPS
        closed,opened=fixture(.02,1),fixture(.3,2)
        points=[closed.points]
        calls=[]
        def reject(entry,*args):calls.append(entry['id']);return None
        worker=SimpleNamespace(identity_revision=0,last_landmarks=closed.points,lab_future_values=[])
        lab=MouthLab(worker,options_for('nearest'))
        try:
            a=lab.bank.admit(closed);b=lab.bank.admit(opened)
            lab.current_light=closed.light
            lab.rig=SimpleNamespace(valid=True,frame_rings=lambda *args:points[0][LIPS])
            lab.photo_gpu=SimpleNamespace(trim=lambda ids:None,layer=reject,close=lambda:None)
            lab.armed=True;lab.previous_closed=False;lab.episode_used=True;lab.active_id=a['id']
            image=np.full((128,160,3),120,'u1');transform=np.array([[1,0,0],[0,1,0]],'f4')
            lab.finish(image,image,np.zeros(1),10,100,transform)
            self.assertTrue(lab.previous_closed)
            points[0]=opened.points;worker.last_landmarks=opened.points
            lab.finish(image,image,np.ones(1),11,133,transform)
            self.assertEqual(calls[-1],b['id'])
            self.assertFalse(lab.previous_closed);self.assertFalse(lab.episode_used)
        finally:lab.close()

if __name__=='__main__':unittest.main()
