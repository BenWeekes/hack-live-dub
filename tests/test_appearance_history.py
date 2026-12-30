import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
import numpy as np
from live_dub.appearance_history import AppearanceHistory


class AppearanceHistoryChecks(unittest.TestCase):
    def test_source_capture_is_distinct_and_clear_deletes_the_current_identity_images(self):
        from collections import deque
        from test_mouth_evidence import fixture
        with tempfile.TemporaryDirectory() as directory:
            observation=fixture(.3);entry=dict(id=7,bin=3,observation=observation)
            worker=SimpleNamespace(samples=0,identity_revision=0,mouth_lab=SimpleNamespace(history_pending=deque([entry])))
            history=AppearanceHistory(directory)
            history.capture(worker,1000)
            row=history.report()['entries'][0]
            self.assertEqual(row['kind'],'source observation');self.assertEqual(row['mouth_state'],'open')
            self.assertEqual(row['donor_id'],7);self.assertIn('teeth',row['regions'])
            old=history.path(0);self.assertTrue(old.is_file())
            history.clear();self.assertFalse(old.exists());self.assertFalse(history.entries)
            self.assertEqual(history.generation,1)
    def test_only_real_neutral_material_revisions_are_recorded_and_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            points=np.full((468,2),128.,dtype=np.float32)
            points[61]=[80,120];points[291]=[176,120];points[2]=[128,95];points[152]=[128,200]
            image=np.full((256,256,3),120,np.uint8)
            worker=SimpleNamespace(samples=8,identity_revision=0,appearance_applied_revision=0,reference=points,pose_cache=(0,None,image,True))
            history=AppearanceHistory(directory,limit=2)
            history.capture(worker,100);history.capture(worker,200)
            self.assertEqual(len(history.entries),1)
            worker.appearance_applied_revision=1;worker.pose_cache=(0,None,image,False)
            history.capture(worker,300);self.assertEqual(len(history.entries),1)
            worker.pose_cache=(0,None,image,True);history.capture(worker,400)
            worker.appearance_applied_revision=2;history.capture(worker,500)
            self.assertEqual([e['revision'] for e in history.entries],[0,2])
            self.assertEqual(len(list(Path(directory).glob('*.jpg'))),2)
            self.assertNotIn('image',history.report()['entries'][0])
            self.assertEqual(history.entries[1]['source_ms'],500)

    def test_ring_evicts_pixels_and_dedup_keys_without_reusing_image_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            history=AppearanceHistory(directory,limit=3)
            image=np.full((8,8,3),120,'u1')
            for i in range(20):history.add(image,{'revision':i},('source',i))
            self.assertEqual([e['index'] for e in history.entries],[17,18,19])
            self.assertEqual(len(history.seen),3);self.assertEqual(len(history.keys),3)
            self.assertEqual(len(list(Path(directory).glob('*.jpg'))),3)

    def test_previous_identity_pending_crop_cannot_enter_new_generation(self):
        from collections import deque
        from test_mouth_evidence import fixture
        with tempfile.TemporaryDirectory() as directory:
            history=AppearanceHistory(directory)
            worker=SimpleNamespace(samples=0,identity_revision=2,mouth_lab=SimpleNamespace(history_pending=deque([{'id':1,'bin':0,'observation':fixture(.02)}])))
            history.capture(worker,1000)
            self.assertEqual(history.entries,[])
            self.assertFalse(list(Path(directory).glob('*.jpg')))
