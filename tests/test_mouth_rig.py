import unittest
from types import SimpleNamespace
import numpy as np
from test_mouth_evidence import fixture
from live_dub.mouth_evidence import LIPS
from live_dub.passive_mouth import PassiveMouth
from live_dub.mouth_lab import RigContours


class RigOpeningChecks(unittest.TestCase):
    def worker(self):
        o=fixture(.02);reference=o.points.copy()+176
        vertices=np.column_stack((reference[LIPS]-256,np.ones(40))).astype('f4')
        morph=np.zeros((1,40,3),'f4')
        for i in range(40):
            j=i%20
            if j>10:morph[0,i,1]=10*np.sin(np.pi*(20-j)/10)
        primitive=dict(role='opaque',V=vertices,M=morph,cols=[0])
        worker=SimpleNamespace(reference=reference,shape=reference,cfg={'resultOrder':['jaw']},
            renderer=SimpleNamespace(face_prims=[primitive],rvec=np.zeros(3),tvec=np.zeros(3),focal=1.,offset_cols=np.zeros(1),appearance_opening=1.))
        worker.posed_vertices=lambda p,ids,values,scale=None:PassiveMouth.posed_vertices(worker,p,ids,values,scale)
        return worker,primitive
    def test_upper_and_lower_bindings_do_not_collapse_and_gain_preserves_neutral_offsets(self):
        worker,p=self.worker();rig=RigContours(worker)
        self.assertTrue(rig.valid)
        neutral=rig.reference_rings(np.zeros(1));opened=rig.reference_rings(np.ones(1))
        self.assertAlmostEqual(float(opened[5,1]-neutral[5,1]),0,places=4)
        self.assertAlmostEqual(float(opened[15,1]-neutral[15,1]),10,places=4)
        np.testing.assert_allclose(opened[1:10,1]-neutral[1:10,1],(opened[1:10,1]-neutral[1:10,1])[::-1],atol=.15)
        trimmed=rig.reference_rings(np.ones(1),.75)
        self.assertAlmostEqual(float(trimmed[15,1]-neutral[15,1]),7.5,places=4)
        worker.renderer.offset_cols[:]=.2
        a=worker.posed_vertices(p,np.arange(40),np.zeros(1),.5)
        b=worker.posed_vertices(p,np.arange(40),np.zeros(1),1.)
        np.testing.assert_array_equal(a,b)

    def test_photo_outer_ring_retains_calibrated_lip_thickness(self):
        worker,p=self.worker()
        worker.patch=SimpleNamespace(frame_points=lambda points,transform:points.copy())
        p['M'][0,25,1]=-40
        rig=RigContours(worker)
        target=rig.frame_rings(np.ones(1),np.array([[1,0,0],[0,1,0]],'f4'))
        expected=(worker.shape[LIPS[25]]-worker.shape[LIPS[5]])*np.clip(np.linalg.norm(target[10]-target[0])/np.linalg.norm(worker.shape[308]-worker.shape[78]),.8,1.25)
        np.testing.assert_allclose(target[25]-target[5],expected,atol=.001)

    def test_contour_projection_batches_vertices_per_primitive(self):
        worker,p=self.worker();rig=RigContours(worker);calls=[];original=rig.project
        def measured(*args):
            calls.append(len(args[1]));return original(*args)
        rig.project=measured
        rig.reference_rings(np.ones(1))
        self.assertEqual(len(calls),3)
        self.assertGreater(calls[0],20)

    def test_fitted_lips_remain_symmetric_after_center_moves(self):
        from live_dub.mouth_lab import MouthLab
        target=fixture(.3).rings.copy();before=target.copy()
        MouthLab.fit_lips(target,.17,.18,40)
        shift=target[20:,1]-before[20:,1]
        np.testing.assert_allclose(shift[1:10],shift[1:10][::-1],atol=.00001)
        np.testing.assert_allclose(shift[11:20],shift[11:20][::-1],atol=.00001)
        self.assertGreater(abs(float(shift[5])),.1)
