"""Packed capture must preserve every sampled colour, including large query sets."""
import unittest
import threading
from types import SimpleNamespace
import cv2
import numpy as np
from live_dub.passive_mouth import compact_capture,PassiveMouth


class CalibrationChecks(unittest.TestCase):
    def test_packed_coordinates_match_original_atlas_sampling(self):
        rng=np.random.default_rng(6412)
        frame=rng.integers(0,256,(42,68,3),dtype=np.uint8)
        for n in [1,255,256,257,70001]:
            points=rng.uniform([-3,-3],[72,46],(n,2)).astype('f4')
            ids=rng.choice(512*512,n,replace=False)
            ys,xs=ids//512,ids%512
            mapx=np.full((512,512),-1,np.float32);mapy=mapx.copy()
            mapx[ys,xs]=points[:,0];mapy[ys,xs]=points[:,1]
            expected=cv2.remap(frame,mapx,mapy,cv2.INTER_LINEAR)[ys,xs]
            np.testing.assert_array_equal(compact_capture(frame,points),expected)

    def test_invalid_capture_geometry_refused(self):
        frame=np.zeros((32,48,3),np.uint8)
        for points in [np.zeros((3,3)),np.broadcast_to(np.zeros((1,2),np.float32),(2048**2+1,2))]:
            with self.assertRaises(ValueError):compact_capture(frame,points)
        self.assertEqual(compact_capture(frame,np.zeros((0,2))).shape,(0,3))

    def test_nonfinite_capture_is_masked_like_original(self):
        frame=np.full((32,48,3),99,np.uint8)
        points=np.array([[float('nan'),0],[0,float('inf')],[2,3]],np.float32)
        np.testing.assert_array_equal(compact_capture(frame,points),[[0,0,0],[0,0,0],[99,99,99]])

    def test_largest_atlas_stays_within_native_remap_dimensions(self):
        frame=np.full((4,4,3),73,np.uint8)
        points=np.zeros((2048**2,2),np.float32)
        sampled=compact_capture(frame,points)
        self.assertEqual(sampled.shape,(2048**2,3));self.assertTrue((sampled==73).all())

    def calibrated_worker(self):
        worker=PassiveMouth.__new__(PassiveMouth)
        worker.owner=threading.get_ident();worker.deferred_calibration=True
        worker.crop_landmark_model=None;worker.last_good=(0,0,None,None)
        worker.samples=8;worker.patch=object();worker.shape=np.ones((468,2),np.float32)
        worker.count=np.ones((8,8),np.int32);worker.original_texture=np.zeros((8,8,3),np.float32)
        worker.texture=np.ones((8,8,3),np.float32);worker.reset_counts={}
        worker.thumb=np.zeros((36,64),np.float32);worker.last_time=1000;worker.last_landmarks=None
        worker.lost_frames=0;worker.lost_since=None;worker.ever_ready=True
        worker.detector=SimpleNamespace(detect=lambda *args:None)
        return worker

    def test_tracking_timeout_discards_captured_identity(self):
        worker=self.calibrated_worker();frame=np.zeros((80,120,3),np.uint8)
        worker._render(frame,None,1033)
        self.assertEqual(worker.samples,8)
        image,state=worker._render(frame,None,1567)
        self.assertEqual(worker.reset_counts,{'tracking_timeout':1})
        self.assertEqual(worker.samples,0);self.assertIsNone(worker.last_good)
        self.assertIsNone(worker.patch);self.assertFalse(worker.count.any())
        np.testing.assert_array_equal(image,frame)
        np.testing.assert_array_equal(worker.texture,worker.original_texture)

    def test_cut_clears_old_texture_before_waiting_for_new_samples(self):
        worker=self.calibrated_worker();frame=np.full((80,120,3),255,np.uint8)
        image,state=worker._render(frame,None,1033)
        self.assertEqual(worker.reset_counts,{'scene_cut':1})
        self.assertEqual(state['samples'],0);self.assertIsNone(worker.patch)
        self.assertIsNone(worker.last_good);np.testing.assert_array_equal(image,frame)
        np.testing.assert_array_equal(worker.texture,worker.original_texture)

    def test_live_scene_motion_does_not_clear_calibration(self):
        worker=self.calibrated_worker();worker.automatic_scene_reset=False
        frame=np.full((80,120,3),255,np.uint8)
        for stamp in [1033,1600,2300]:
            _,state=worker._render(frame,None,stamp)
            self.assertEqual(worker.samples,8)
            self.assertIsNotNone(worker.patch)
            self.assertEqual(worker.reset_counts,{})
        worker.reset('manual')
        self.assertEqual(worker.samples,0)
        self.assertEqual(worker.reset_counts,{'manual':1})

    def test_manual_clear_discards_progressive_identity_and_motion(self):
        worker=self.calibrated_worker();worker.appearance=object();worker.appearance_motion=object()
        from unittest.mock import Mock
        worker.appearance_jobs=Mock();worker.appearance_failed=True
        worker.appearance_report={'revision':3};worker.appearance_applied_revision=3
        worker.appearance_sampler=object()
        worker.reset('manual')
        self.assertIsNone(worker.appearance);self.assertIsNone(worker.appearance_motion)
        self.assertEqual(worker.samples,0);self.assertIsNone(worker.shape)
        worker.appearance_jobs.invalidate.assert_called_once()
        self.assertIsNone(worker.appearance_report);self.assertIsNone(worker.appearance_sampler)
        self.assertFalse(worker.appearance_failed);self.assertEqual(worker.appearance_applied_revision,0)

    def test_deferred_requires_existing_eight_sample_gate(self):
        with self.assertRaises(ValueError):PassiveMouth('unused',deferred_calibration=True)


class NativeCalibrationChecks(unittest.TestCase):
    def test_native_sampling_preserves_resize_pixel_centres(self):
        from live_dub.passive_mouth import native_calibration_source
        yy,xx=np.mgrid[:80,:100]
        native=np.stack((xx+yy,xx,yy),axis=2).astype('u1')
        small=cv2.resize(native,(50,40),interpolation=cv2.INTER_AREA)
        points=np.array([[2,3],[15,17],[35,21]],'f4')
        image,mapped=native_calibration_source(small,points,native,.5)
        np.testing.assert_array_equal(mapped,points*2+.5)
        np.testing.assert_allclose(compact_capture(image,mapped),compact_capture(small,points),atol=1)
    def test_native_sampling_rejects_another_region_or_bad_scale(self):
        from live_dub.passive_mouth import native_calibration_source
        frame=np.zeros((20,30,3),'u1');native=np.zeros((40,60,3),'u1');points=np.zeros((1,2),'f4')
        for source,scale in ((None,.5),(native,0),(native,float('nan')),(native,1.)):
            with self.assertRaises(ValueError):native_calibration_source(frame,points,source,scale)


class CalibrationUploadChecks(unittest.TestCase):
    def test_shared_upload_retains_original_quantization_channels_and_row_order(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import Mock
        worker=PassiveMouth.__new__(PassiveMouth);worker.owner=threading.get_ident()
        worker.texture=np.array([[[0.9,256.1,-1],[12.7,20.5,100.9]],[[31.9,89.1,55.8],[15,27,33]]],'f4')
        textures=[Mock(),Mock()];worker.renderer=SimpleNamespace(face_prims=[{'tex':t} for t in textures])
        expected=np.ascontiguousarray(np.uint8(np.clip(worker.texture,0,255))[::-1]).tobytes()
        worker.upload_calibration_texture()
        for texture in textures:texture.write.assert_called_once_with(expected)


if __name__=='__main__':unittest.main()
