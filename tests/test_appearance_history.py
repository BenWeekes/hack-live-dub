import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
import numpy as np
from live_dub.appearance_history import AppearanceHistory


class AppearanceHistoryChecks(unittest.TestCase):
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
            self.assertEqual([e['revision'] for e in history.entries],[0,1])
            self.assertEqual(len(list(Path(directory).glob('*.jpg'))),2)
            self.assertNotIn('image',history.report()['entries'][0])
            self.assertEqual(history.entries[1]['source_ms'],400)
