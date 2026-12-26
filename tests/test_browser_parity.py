import json
from pathlib import Path
import tempfile
import unittest
import cv2
import numpy as np
from scripts.check_browser_parity import compare


class BrowserParityChecks(unittest.TestCase):
    def fixture(self,root):
        (root/'bundle-sha256.json').write_text(json.dumps({'sha256':'fixture'}))
        (root/'browser-check.json').write_text(json.dumps({'bundle_sha256':'fixture'}))
        image=np.full((8,8,3),80,np.uint8)
        for frame in (0,166,443):
            for prefix in ('parity','browser'):cv2.imwrite(str(root/f'{prefix}-{frame}.png'),image)
        return image

    def test_matching_images_pass_and_materially_changed_image_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);image=self.fixture(root);compare(root,verbose=False)
            self.assertTrue(json.loads((root/'parity-check.json').read_text())['passed'])
            image[:]=180;cv2.imwrite(str(root/'browser-166.png'),image)
            with self.assertRaises(SystemExit):compare(root,verbose=False)
            self.assertFalse(json.loads((root/'parity-check.json').read_text())['passed'])

    def test_stale_export_bundle_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.fixture(root)
            (root/'browser-check.json').write_text(json.dumps({'bundle_sha256':'stale'}))
            with self.assertRaisesRegex(ValueError,'another bundle'):compare(root,verbose=False)

    def test_blank_render_pair_does_not_pass_as_perfect_parity(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);image=self.fixture(root);image[:]=0
            for frame in (0,166,443):
                for prefix in ('parity','browser'):cv2.imwrite(str(root/f'{prefix}-{frame}.png'),image)
            with self.assertRaises(SystemExit):compare(root,verbose=False)
