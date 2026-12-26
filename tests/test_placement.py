import unittest
import numpy as np
from live_dub.placement import registration_width
from live_dub.continuity import minimum_mouth_width


class PlacementChecks(unittest.TestCase):
    def setUp(self):
        self.neutral=np.zeros((468,2),np.float32)
        self.neutral[61]=[30,50];self.neutral[291]=[61,50]

    def test_expression_narrowing_does_not_masquerade_as_distance(self):
        current=self.neutral.copy();current[61]=[34,50];current[291]=[57,50]
        t=np.array([[1.,0,4],[0,1.,-3]])
        self.assertLess(registration_width(current,self.neutral,t,8),24)
        self.assertEqual(registration_width(current,self.neutral,t,8,rigid=True),31)

    def test_actual_distance_still_fails_physical_resolution_gate(self):
        angle=.4;scale=.65
        t=np.array([[np.cos(angle),-np.sin(angle),0],[np.sin(angle),np.cos(angle),0]])
        t[:,:2]*=scale
        self.assertLess(registration_width(self.neutral,self.neutral,t,8,rigid=True),minimum_mouth_width(8))

    def test_acquisition_still_uses_observed_width(self):
        current=self.neutral.copy();current[291]=[53,50]
        self.assertEqual(registration_width(current,self.neutral,np.eye(2,3),7,rigid=True),23)

    def test_scale_rotation_and_translation_have_expected_effect(self):
        for angle in (-1.,0,.7):
            t=np.array([[np.cos(angle),-np.sin(angle),300],[np.sin(angle),np.cos(angle),-40]])
            t[:,:2]*=1.2
            self.assertAlmostEqual(registration_width(self.neutral,self.neutral,t,8,rigid=True),37.2)

    def test_collapsed_contour_keeps_corruption_rejection(self):
        current=self.neutral.copy();current[291]=[35,50]
        self.assertEqual(registration_width(current,self.neutral,np.eye(2,3),8,rigid=True),0)

    def test_ratio_boundary_and_measured_resolution_floor(self):
        neutral=self.neutral.copy();neutral[291]=[70,50]
        for width,accepted in [(27.99,False),(28.,True),(28.01,True)]:
            current=neutral.copy();current[291]=[30+width,50]
            self.assertEqual(registration_width(current,neutral,np.eye(2,3),8,rigid=True)>0,accepted)
        current=self.neutral.copy();current[291]=[52.99,50]
        self.assertEqual(registration_width(current,self.neutral,np.eye(2,3),8,rigid=True),0)

    def test_invalid_or_missing_neutral_evidence_fails_closed(self):
        self.assertEqual(registration_width(self.neutral,None,np.eye(2,3),8,rigid=True),0)
        current=self.neutral.copy();current[61]=np.nan
        self.assertEqual(registration_width(current,self.neutral,np.eye(2,3),8,rigid=True),0)

    def test_physical_downscale_rejects_even_when_lips_are_widened(self):
        current=self.neutral.copy();current[291]=[55,50]
        self.assertGreaterEqual(registration_width(current,self.neutral,np.eye(2,3),8),24)
        self.assertLess(registration_width(current,self.neutral,np.eye(2,3)*.74,8,rigid=True),24)

    def test_rigid_transform_does_not_consume_mouth_or_jaw(self):
        from live_dub.passive_mouth import balanced_similarity,ANCHORS
        rng=np.random.default_rng(73);reference=rng.normal(size=(468,2)).astype('f4')*30+[200,100]
        changed=reference.copy();changed[[61,291,13,14,152]]+=[100,-50]
        self.assertFalse(set(ANCHORS)&{61,291,13,14,152})
        np.testing.assert_array_equal(balanced_similarity(reference,reference),balanced_similarity(reference,changed))

    def test_frontal_gate_still_rejects_yawed_landmarks(self):
        from live_dub.passive_mouth import PassiveMouth
        reference=self.neutral.copy();reference[33]=[10,20];reference[263]=[80,20];reference[1]=[45,30]
        worker=PassiveMouth.__new__(PassiveMouth);worker.shape=worker.reference=reference
        worker.samples=8;worker.jaw_correction=True;worker.rigid_size_gate=True
        self.assertTrue(worker.accepts_observation(reference))
        yawed=reference.copy();yawed[1]=[78,30]
        self.assertFalse(worker.accepts_observation(yawed))

    def test_calibrated_shape_not_generic_reference_owns_scale(self):
        from live_dub.passive_mouth import PassiveMouth
        shape=self.neutral.copy();shape[33]=[10,20];shape[263]=[80,20];shape[1]=[45,30]
        worker=PassiveMouth.__new__(PassiveMouth);worker.shape=shape;worker.reference=shape*2+[20,10]
        worker.samples=8;worker.jaw_correction=True;worker.rigid_size_gate=True
        current=shape.copy();current[291]=[53,50]
        self.assertTrue(worker.accepts_observation(current))
