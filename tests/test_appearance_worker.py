import threading
import unittest
from unittest.mock import Mock
from types import SimpleNamespace
import numpy as np
from live_dub.appearance_worker import MaterialWorker
from live_dub.passive_mouth import PassiveMouth


class MaterialWorkerChecks(unittest.TestCase):
    def test_only_one_snapshot_can_be_pending(self):
        worker=MaterialWorker();gate=threading.Event()
        try:
            self.assertTrue(worker.submit(3,100,lambda:gate.wait(1)))
            self.assertFalse(worker.submit(3,101,lambda:None));self.assertTrue(worker.busy)
            self.assertIsNone(worker.poll(3,200));gate.set()
            worker.future.result(timeout=1)
            self.assertTrue(worker.poll(3,200));self.assertFalse(worker.busy)
        finally:gate.set();worker.close()
    def test_ready_material_cannot_enter_its_capture_frame(self):
        worker=MaterialWorker()
        try:
            worker.submit(2,100,lambda:'material');worker.future.result(timeout=1)
            self.assertIsNone(worker.poll(2,100));self.assertTrue(worker.busy)
            self.assertEqual(worker.poll(2,101),'material')
        finally:worker.close()


class MaterialIntegrationChecks(unittest.TestCase):
    def worker(self):
        worker=PassiveMouth.__new__(PassiveMouth)
        worker.owner=threading.get_ident();worker.samples=8;worker.progressive_appearance=True
        worker.identity_revision=1;worker.appearance_failed=False;worker.appearance_report=None
        worker.appearance_jobs=None;worker.appearance=None
        return worker

    def test_worker_error_disables_learning_without_clearing_face(self):
        worker=self.worker();worker.appearance_jobs=MaterialWorker()
        def fail():raise RuntimeError('private worker diagnostic')
        try:
            worker.appearance_jobs.submit(1,100,fail)
            with self.assertRaises(RuntimeError):worker.appearance_jobs.future.result(timeout=1)
            report=worker.refine_appearance(np.zeros((8,8,3),np.uint8),200,True,{'mouth_replaced':True})
            self.assertTrue(worker.appearance_failed);self.assertEqual(worker.samples,8)
            self.assertEqual(report['worker_error'],'RuntimeError');self.assertNotIn('private',str(report))
        finally:worker.appearance_jobs.close()

    def test_preparation_failure_is_latched_per_identity(self):
        worker=self.worker();worker._prepare_appearance=Mock(return_value=False)
        frame=np.zeros((8,8,3),np.uint8)
        for stamp in (100,133,166):
            report=worker.refine_appearance(frame,stamp,None,{})
            self.assertTrue(report['sampling_disabled'])
        worker._prepare_appearance.assert_called_once()

    def test_owner_calculation_error_also_latches(self):
        worker=self.worker();worker._prepare_appearance=Mock(side_effect=ValueError('private'))
        report=worker.refine_appearance(np.zeros((8,8,3),np.uint8),100,None,{})
        self.assertTrue(report['sampling_disabled']);self.assertEqual(report['worker_error'],'ValueError')
        self.assertEqual(worker.samples,8)

    def test_pause_during_pending_work_restarts_dwell_on_return(self):
        worker=self.worker();worker.appearance_jobs=MaterialWorker()
        worker.appearance=SimpleNamespace(eligible_since=100)
        worker.appearance_pause_pending=False;worker.appearance_motion=object();worker.last_landmarks=None
        gate=threading.Event()
        try:
            worker.appearance_jobs.submit(1,100,lambda:gate.wait(1) and None)
            worker.pause_appearance_sampling()
            self.assertTrue(worker.appearance_pause_pending)
            self.assertEqual(worker.appearance.eligible_since,100)
            gate.set();worker.appearance_jobs.future.result(timeout=1)
            worker.refine_appearance(np.zeros((8,8,3),np.uint8),200,True,{})
            self.assertFalse(worker.appearance_pause_pending)
            self.assertIsNone(worker.appearance.eligible_since)
        finally:gate.set();worker.appearance_jobs.close()

    def test_partial_upload_flips_rows_and_preserves_other_texels(self):
        worker=self.worker();worker.texture=np.full((4,4,3),100,np.float32)
        worker.appearance_texture_u8=worker.texture.astype('u1');worker.atlas_size=4
        worker.ys=np.array([1,2]);worker.xs=np.array([1,2]);worker.pose_cache=None
        texture=Mock();worker.renderer=SimpleNamespace(face_prims=[{'tex':texture}])
        result=SimpleNamespace(ids=np.array([0,1]),colours=np.array([[10,20,30],[40,50,60]]),
                               source_ms=100,compute_ms=1,report={'revision':1})
        worker._apply_appearance_result(result,200)
        args,kwargs=texture.write.call_args
        self.assertEqual(kwargs['viewport'],(1,1,2,2))
        pixels=np.frombuffer(args[0],np.uint8).reshape(2,2,3)
        np.testing.assert_array_equal(pixels,[[[100,100,100],[40,50,60]],[[10,20,30],[100,100,100]]])
        self.assertEqual(worker.appearance_applied_revision,1)
    def test_clear_scene_invalidates_even_a_running_result(self):
        worker=MaterialWorker();gate=threading.Event();started=threading.Event()
        def job():started.set();gate.wait(1);return 'old-face'
        try:
            worker.submit(7,100,job);self.assertTrue(started.wait(1));worker.invalidate();gate.set();worker.future.result(timeout=1)
            self.assertIsNone(worker.poll(8,200));self.assertFalse(worker.busy)
            self.assertTrue(worker.submit(8,201,lambda:'new-face'));worker.future.result(timeout=1)
            self.assertEqual(worker.poll(8,202),'new-face')
        finally:gate.set();worker.close()
    def test_identity_mismatch_discards_ready_result(self):
        worker=MaterialWorker()
        try:
            worker.submit(2,100,lambda:'wrong-face');worker.future.result(timeout=1)
            self.assertIsNone(worker.poll(3,200));self.assertFalse(worker.busy)
        finally:worker.close()
    def test_closed_worker_never_admits_more_work(self):
        worker=MaterialWorker();worker.close();self.assertFalse(worker.submit(1,0,lambda:None))
    def test_regressed_source_clock_invalidates_instead_of_wedging(self):
        worker=MaterialWorker()
        try:
            worker.submit(1,100,lambda:'old-clock');worker.future.result(timeout=1)
            with self.assertRaisesRegex(ValueError,'regressed'):worker.poll(1,50)
            self.assertIsNone(worker.poll(1,51));self.assertFalse(worker.busy)
            self.assertTrue(worker.submit(1,52,lambda:'new-clock'));worker.future.result(timeout=1)
            self.assertEqual(worker.poll(1,53),'new-clock')
        finally:worker.close()
