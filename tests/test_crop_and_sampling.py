"""Crop geometry/gates and single-sample colour tests without runtime model loads."""
from types import SimpleNamespace
import unittest
import cv2
import numpy as np
from live_dub.crop_landmarks import CropLandmarks,crop_transform
from live_dub.face_warp import IdentityPatch


class CropAndSamplingChecks(unittest.TestCase):
    def test_crop_rotation_and_inverse_geometry(self):
        centre=np.array([130.,95.]);angle=.27;side=120.
        matrix=crop_transform(centre,side,angle)
        points=np.array([centre,centre+np.array([np.cos(angle),np.sin(angle)])*side/2],np.float32)
        mapped=cv2.transform(points[None],matrix)[0]
        np.testing.assert_allclose(mapped,[[96,96],[192,96]],atol=1e-5)
        np.testing.assert_allclose(cv2.transform(mapped[None],cv2.invertAffineTransform(matrix))[0],points,atol=1e-5)
        with self.assertRaises(ValueError):crop_transform(centre,0,angle)

    def test_full_frame_gate_refuses_zero_and_multiple_faces(self):
        for count in [0,2,3]:
            tracker=CropLandmarks.__new__(CropLandmarks)
            tracker.previous=np.ones((468,2));tracker.mp=SimpleNamespace(Image=lambda **kw:kw,ImageFormat=SimpleNamespace(SRGB=1))
            tracker.detector=SimpleNamespace(detect=lambda _:SimpleNamespace(detections=[None]*count))
            tracker._landmarks=lambda *a: self.fail('Ambiguous face must not run crop inference')
            self.assertIsNone(tracker.detect(np.zeros((80,80,3),np.uint8)))
            self.assertIsNone(tracker.previous);self.assertEqual(tracker.last_faces,count)

    def test_acquisition_roll_uses_pixel_aspect_ratio(self):
        tracker=CropLandmarks.__new__(CropLandmarks);tracker.previous=None;tracker.video=True
        tracker.mp=SimpleNamespace(Image=lambda **kw:kw,ImageFormat=SimpleNamespace(SRGB=1))
        box=SimpleNamespace(origin_x=200,origin_y=80,width=140,height=170)
        keys=[SimpleNamespace(x=.4,y=.3),SimpleNamespace(x=.6,y=.4)]
        detection=SimpleNamespace(bounding_box=box,keypoints=keys)
        tracker.detector=SimpleNamespace(detect=lambda _:SimpleNamespace(detections=[detection]))
        captured=[]
        def infer(rgb,matrix):
            captured.append(matrix);return np.full((468,2),[270,165],np.float32),.99
        tracker._landmarks=infer
        tracker.detect(np.zeros((360,640,3),np.uint8))
        expected=crop_transform([270,165],255,np.arctan2(.1*360,.2*640))
        np.testing.assert_allclose(captured[0],expected,atol=1e-8)

    def patch(self,direct):
        patch=IdentityPatch.__new__(IdentityPatch)
        yy,xx=np.mgrid[:24,:24]
        patch.mapx=xx.astype('f4')+.4;patch.mapy=yy.astype('f4')
        patch.alpha=np.ones((24,24),np.float32)
        patch.x0=patch.y0=0;patch.localized=False;patch.direct=direct
        patch.weighted_mapx=patch.mapx*patch.alpha;patch.weighted_mapy=patch.mapy*patch.alpha
        return patch

    def test_single_sample_avoids_cancelled_shift_blur(self):
        # Two opposite subpixel transforms should nearly cancel, preserving the
        # high-contrast source signal instead of filtering it twice.
        yy,xx=np.mgrid[:32,:32];pattern=np.uint8((xx%2)*255)
        generated=np.repeat(pattern[:,:,None],3,axis=2)
        frame=np.full((32,32,3),90,np.uint8)
        transform=np.array([[1.,0,.3],[0,1.,.2]])
        landmarks=np.full((468,2),8,np.float32)
        legacy,_=self.patch(False).composite(frame,generated,transform,landmarks)
        direct,state=self.patch(True).composite(frame,generated,transform,landmarks)
        self.assertTrue(state['mouth_replaced'])
        self.assertLess(direct[8,8,0],40);self.assertGreater(legacy[8,8,0],90)
        # Opaque generated colour remains independent of original mouth pixels.
        mutated=frame.copy();mutated[6:11,6:11]=[0,255,0]
        result,_=self.patch(True).composite(mutated,generated,transform,landmarks)
        np.testing.assert_array_equal(result[6:11,6:11],direct[6:11,6:11])

    def test_direct_preserves_constant_colour_and_outside_region(self):
        patch=self.patch(True);patch.alpha[[0,-1]]=0;patch.alpha[:,[0,-1]]=0
        patch.weighted_mapx=patch.mapx*patch.alpha;patch.weighted_mapy=patch.mapy*patch.alpha
        frame=np.full((32,32,3),30,np.uint8);generated=np.full((32,32,3),170,np.uint8)
        output,state=patch.composite(frame,generated,np.array([[1.,0,1],[0,1.,2]]),np.full((468,2),8,np.float32))
        self.assertTrue(state['mouth_replaced']);self.assertTrue((output[8,8]==170).all())
        np.testing.assert_array_equal(output[29:],frame[29:])


if __name__=='__main__':unittest.main()
