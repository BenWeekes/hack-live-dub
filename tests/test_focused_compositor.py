"""Internal tracking enlargement must preserve the full image and opaque replacement."""
import unittest
from types import SimpleNamespace
import cv2
import numpy as np
from live_dub.focused_compositor import FocusedCompositor,processing_region,restore_frame


class FocusChecks(unittest.TestCase):
    def images(self):
        frame=np.random.default_rng(8).integers(0,256,(36,64,3),dtype=np.uint8)
        region=(16,9,32,18)
        focused=cv2.resize(frame[9:27,16:48],(64,36))
        alpha=np.zeros((36,64),np.float32);alpha[8:28,16:48]=1
        rendered=np.rint(focused*(1-alpha[:,:,None])+125*alpha[:,:,None]).astype('u1')
        return frame,region,focused,alpha,rendered

    def test_background_geometry_and_source_suppression_survive_downsampling(self):
        frame,region,focused,alpha,rendered=self.images()
        out=restore_frame(frame,focused,rendered,alpha,region)
        mapped=np.zeros(frame.shape[:2],np.float32);mapped[9:27,16:48]=cv2.resize(alpha,(32,18),interpolation=cv2.INTER_AREA)
        np.testing.assert_array_equal(out[mapped==0],frame[mapped==0])
        self.assertGreater(np.count_nonzero(mapped==1),20)
        self.assertTrue((out[mapped==1]==125).all())
        # Change source skin inside the generated region: no original muscle pixels leak.
        changed=255-frame
        new_focus=cv2.resize(changed[9:27,16:48],(64,36))
        new_render=np.rint(new_focus*(1-alpha[:,:,None])+125*alpha[:,:,None]).astype('u1')
        other=restore_frame(changed,new_focus,new_render,alpha,region)
        np.testing.assert_array_equal(other[mapped==1],out[mapped==1])
        self.assertEqual(out.shape,frame.shape)

    def test_neutral_snapshot_keeps_its_whole_source_frame(self):
        frame,region,focused,alpha,rendered=self.images()
        inner=SimpleNamespace(width=64,height=36,neutral_revision=0,neutral_frame=None,neutral_alpha=None,composite_alpha=alpha)
        def render(image,*args,**kwargs):
            if inner.neutral_frame is None:
                inner.neutral_frame=np.rint(image*(1-alpha[:,:,None])+125*alpha[:,:,None]).astype('u1')
                inner.neutral_alpha=alpha;inner.neutral_revision+=1
            return inner.neutral_frame,dict(mouth_replaced=True)
        inner.render=render
        wrapper=FocusedCompositor(inner,(.25,.25,.5,.5))
        wrapper.render(frame,0,0);neutral=wrapper.neutral_frame.copy()
        wrapper.render(255-frame,1,33)
        np.testing.assert_array_equal(wrapper.neutral_frame,neutral)
        np.testing.assert_array_equal(neutral[:9],frame[:9])

    def test_invalid_regions_and_missing_mattes_are_refused(self):
        for region in ['nan,0,.5,.5','.8,0,.5,.5','0,0,.5,.4','0,0,.1,.1']:
            with self.assertRaises(ValueError):processing_region(region)
        frame,region,focused,alpha,rendered=self.images()
        with self.assertRaises(ValueError):restore_frame(frame,focused,rendered,None,region)
