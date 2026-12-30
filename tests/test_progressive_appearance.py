import unittest
import numpy as np
from live_dub.progressive_appearance import ProgressiveAtlas,NeutralMotionWindow,to_linear,to_srgb


class ProgressiveAppearanceChecks(unittest.TestCase):
    def make(self):
        baseline=np.full((40,3),120,np.float32);anchors=np.arange(40)<12
        return ProgressiveAtlas(baseline,anchors,7),baseline
    def feed(self,atlas,samples,t,**extra):
        args=dict(identity_revision=7,source_quiet=True,gap=.02,velocity=.01,registration_p90=.4,sharpness=80,expression_error=0)
        args.update(extra)
        return atlas.update(samples,np.ones(40,bool),t,**args)
    def test_speaking_and_unknown_source_audio_never_change_identity(self):
        a,b=self.make();candidate=b.copy();candidate[15:]+=10
        for quiet in [False,None]:
            for t in range(0,1100,33):self.assertIsNone(self.feed(a,candidate,t,source_quiet=quiet))
        np.testing.assert_array_equal(a.linear,to_linear(b));self.assertEqual(a.revision,0)
    def test_small_stable_material_detail_is_bounded_and_causal(self):
        a,b=self.make();candidate=b.copy();candidate[15:]+=10
        for t in range(0,1200,33):self.feed(a,candidate,t)
        self.assertEqual(a.revision,2)
        result=to_srgb(a.linear)
        self.assertTrue((result[15:]>120).all());self.assertLessEqual(float(abs(result-b).max()),4.001)
        previous=a.linear.copy();self.assertIsNone(self.feed(a,candidate,1000));np.testing.assert_array_equal(a.linear,previous)
    def test_mouth_closure_without_dwell_or_with_motion_is_rejected(self):
        for extra in [dict(gap=.08),dict(velocity=.3),dict(registration_p90=4),dict(sharpness=5)]:
            a,b=self.make()
            for t in range(0,1200,33):self.assertIsNone(self.feed(a,b+5,t,**extra))
        a,b=self.make()
        for t in [0,33,66]:self.assertIsNone(self.feed(a,b+5,t))
        self.assertIsNone(self.feed(a,b+5,400));self.assertEqual(a.revision,0)
    def test_exposure_gain_is_not_baked_into_identity(self):
        a,b=self.make();brighter=to_srgb(to_linear(b)*1.15)
        for t in range(0,1000,33):self.feed(a,brighter,t)
        np.testing.assert_allclose(a.linear,to_linear(b),atol=1e-6);self.assertEqual(a.revision,0)
    def test_identity_change_and_colour_jump_are_rejected(self):
        a,b=self.make()
        for t in range(0,1000,33):self.assertIsNone(self.feed(a,b+50,t,identity_revision=8))
        for t in range(1000,2000,33):self.assertIsNone(self.feed(a,b+70,t))
        self.assertEqual(a.revision,0)
    def test_partial_occlusion_does_not_enter_bad_texels(self):
        a,b=self.make();candidate=b.copy();candidate[15:30]+=8;candidate[30:]=[20,220,20]
        for t in range(0,1000,33):self.feed(a,candidate,t)
        np.testing.assert_allclose(to_srgb(a.linear[30:]),120,atol=1e-4)
    def test_colour_conversion_roundtrip(self):
        x=np.arange(256,dtype='f4')[:,None].repeat(3,axis=1)
        np.testing.assert_allclose(to_srgb(to_linear(x)),x,atol=4e-5)

    def test_sparse_full_detections_keep_dwell_but_long_gaps_reset(self):
        a,b=self.make();candidate=b.copy();candidate[15:]+=10
        for t in (0,100,233,333,433):self.feed(a,candidate,t)
        self.assertGreater(a.revision,0)
        a,b=self.make()
        for t in (0,100,300,400):self.feed(a,candidate,t)
        self.assertEqual(a.revision,0)


class NeutralMotionChecks(unittest.TestCase):
    def test_full_detection_cadence_survives_a_single_133ms_period(self):
        w=NeutralMotionWindow();points=np.zeros((4,2))
        for t in (0,100,233):value=w.observe(points,t,40)
        self.assertEqual(value,0)
        self.assertTrue(np.isinf(w.observe(points,434,40)))

    def test_noisy_stillness_and_real_motion_are_distinguished(self):
        rng=np.random.default_rng(92);still=NeutralMotionWindow();moving=NeutralMotionWindow()
        base=np.zeros((20,2),np.float32)
        for i in range(10):
            noise=rng.normal(0,.10,base.shape)
            a=still.observe(base+noise,i*1000/30,40)
            b=moving.observe(base+noise+[i*1.2,0],i*1000/30,40)
        self.assertLess(a,.20);self.assertGreater(b,.5)
    def test_gap_requires_new_motion_evidence(self):
        w=NeutralMotionWindow()
        for i in range(10):w.observe(np.zeros((4,2)),i*33,40)
        self.assertTrue(np.isinf(w.observe(np.zeros((4,2)),1000,40)))

class AppearanceGuardrailChecks(unittest.TestCase):
    make=ProgressiveAppearanceChecks.make
    feed=ProgressiveAppearanceChecks.feed
    def test_slow_drift_is_bounded_against_original_reference(self):
        a,b=self.make()
        for i,t in enumerate(range(0,45000,33)):
            candidate=b.copy();candidate[15:]+=min(i/40,20)
            self.feed(a,candidate,t)
        self.assertGreater(a.revision,5)
        self.assertLessEqual(a.max_drift_srgb,12.001)
        self.assertLessEqual(a.max_drift_linear,.035001)
    def test_only_observed_calibration_texels_can_change(self):
        a,b=self.make();learnable=np.arange(40)<30
        a=ProgressiveAtlas(b,np.arange(40)<12,7,learnable=learnable)
        candidate=b.copy();candidate[15:]+=10
        for t in range(0,1200,33):self.feed(a,candidate,t)
        np.testing.assert_array_equal(a.linear[30:],to_linear(b[30:]))
        self.assertTrue((a.linear[15:25]>to_linear(b[15:25])).all())
    def test_visibility_fraction_uses_visible_texels(self):
        a,b=self.make();candidate=b.copy();candidate[15:20]+=10
        valid=np.arange(40)<20
        for t in range(0,1200,33):
            a.update(candidate,valid,t,identity_revision=7,source_quiet=True,gap=.02,velocity=.01,registration_p90=.4,sharpness=80,expression_error=0)
        self.assertGreater(a.revision,0)
    def test_closed_smile_is_rejected_even_with_quiet_audio(self):
        a,b=self.make()
        for t in range(0,1200,33):self.assertIsNone(self.feed(a,b+8,t,expression_error=.06))
        self.assertEqual(a.revision,0);self.assertGreater(a.stats['nonneutral_expression'],0)


class ProtectedMaterialChecks(unittest.TestCase):
    def test_protected_texels_keep_exact_display_values(self):
        baseline=np.arange(256,dtype='f4')[:,None].repeat(3,axis=1)
        learnable=np.arange(256)>=64;anchors=(np.arange(256)>=80)&(np.arange(256)<100)
        atlas=ProgressiveAtlas(baseline,anchors,4,learnable=learnable)
        candidate=baseline.copy();candidate[120:160]+=8
        for t in range(0,1200,33):
            atlas.update(candidate,np.ones(256,bool),t,identity_revision=4,source_quiet=True,gap=.01,velocity=.01,registration_p90=.1,sharpness=80,expression_error=0)
        self.assertGreater(atlas.revision,0)
        np.testing.assert_array_equal(atlas.srgb[~learnable],baseline[~learnable])
        np.testing.assert_array_equal(atlas.srgb[~learnable].astype('u1'),baseline[~learnable].astype('u1'))
