"""Colour parity and bounded lower-face-flow checks, without GPU/provider calls."""
import unittest
import cv2
import numpy as np
from live_dub.colour709 import encode_i420,decode_i420,encode_i420_fast,decode_i420_fast,preserve_source_i420,encode_i420_composite
from live_dub.passive_jaw import CONTROLS,correct_jaw


class CandidateChecks(unittest.TestCase):
    def test_fast_colour_matches_bt709_to_one_code(self):
        rng=np.random.default_rng(427)
        for h,w in [(2,2),(18,30),(360,640)]:
            bgr=rng.integers(0,256,(h,w,3),dtype=np.uint8)
            slow=np.frombuffer(encode_i420(bgr),np.uint8).astype('i2')
            fast=np.frombuffer(encode_i420_fast(bgr),np.uint8).astype('i2')
            self.assertLessEqual(abs(slow-fast).max(),1)
            # Include out-of-gamut decoded YUV, not just encoded BGR.
            for data in [slow.astype('u1').tobytes(),rng.integers(0,256,slow.size,dtype=np.uint8).tobytes()]:
                a=decode_i420(data,w,h).astype('i2');b=decode_i420_fast(data,w,h).astype('i2')
                self.assertLessEqual(abs(a-b).max(),1)

    def test_bounded_face_encode_equals_full_encode_with_source_retention(self):
        rng=np.random.default_rng(931)
        for rect in [(3,5,7,5),(0,0,12,8),(10,6,2,2)]:
            bgr=rng.integers(0,256,(8,12,3),dtype='u1')
            source=rng.integers(0,256,8*12*3//2,dtype='u1').tobytes()
            alpha=np.zeros((8,12),'f4');x,y,w,h=rect;alpha[y:y+h,x:x+w]=.7
            expected=preserve_source_i420(source,encode_i420_fast(bgr),alpha,12,8)
            self.assertEqual(encode_i420_composite(source,bgr,alpha),expected)

    def test_current_source_is_byte_identical_outside_generated_support(self):
        rng=np.random.default_rng(930)
        original=rng.integers(0,256,8*12*3//2,dtype='u1')
        rendered=np.full_like(original,255)
        alpha=np.zeros((8,12),'f4');alpha[3:5,5:7]=1
        out=np.frombuffer(preserve_source_i420(original.tobytes(),rendered.tobytes(),alpha,12,8),'u1')
        y=out[:96].reshape(8,12);source_y=original[:96].reshape(8,12)
        np.testing.assert_array_equal(y[alpha==0],source_y[alpha==0])
        self.assertTrue((y[alpha>0]==255).all())
        self.assertEqual(out[-1],original[-1])

    def test_colour_bars_keep_skin_and_primaries(self):
        colours=np.array([[0,0,0],[255,255,255],[0,0,255],[0,255,0],
                          [255,0,0],[80,130,180],[140,170,205]],np.uint8)
        bgr=np.repeat(np.repeat(colours[None],8,axis=0),16,axis=1)
        out=decode_i420_fast(encode_i420_fast(bgr),112,8)
        np.testing.assert_allclose(out[4,8::16],colours,atol=2)

    def test_balanced_rigid_registration_ignores_lips_and_recovers_similarity(self):
        from live_dub.passive_mouth import balanced_similarity
        rng=np.random.default_rng(9)
        points=rng.normal(size=(468,2)).astype('f4')*20+64
        expected=cv2.getRotationMatrix2D((64,64),17,1.2);expected[:,2]+=[7,-4]
        observed=cv2.transform(points[None],expected)[0]
        observed[[13,14,61,291,152]]+=70
        actual=balanced_similarity(points,observed)
        np.testing.assert_allclose(actual,expected,atol=1e-5)

    def points(self):
        source=np.full((468,2),64,np.float32)
        # Convex contour and a few interior controls in a small lower-face box.
        angle=np.linspace(np.pi,0,21)
        source[CONTROLS[:21]]=np.column_stack((64+30*np.cos(angle),55+30*np.sin(angle)))
        source[CONTROLS[21:]]=[[45,60],[83,60],[56,52],[64,55],[72,52]]
        return source

    def test_jaw_identity_and_outside_region(self):
        rng=np.random.default_rng(9);frame=rng.integers(0,256,(128,128,3),dtype=np.uint8)
        points=self.points()
        output,state,_=correct_jaw(frame,points,points)
        np.testing.assert_array_equal(output,frame)
        self.assertTrue(state['jaw_corrected'])
        target=points.copy();target[CONTROLS,1]-=2
        output,state,_=correct_jaw(frame,points,target)
        self.assertTrue(state['jaw_corrected'])
        np.testing.assert_array_equal(output[:30],frame[:30])
        # A target pixel on the translated control hull samples its old location.
        np.testing.assert_allclose(output[66,64],frame[68,64],atol=1)

    def test_clipped_face_and_fold_refused(self):
        points=self.points();frame=np.zeros((128,128,3),np.uint8)
        edge=points-[40,40]
        target=edge.copy();target[CONTROLS,1]-=2
        _,state,_=correct_jaw(frame,edge,target)
        self.assertEqual(state['jaw_reason'],'frame_edge')
        target=points.copy();target[CONTROLS,1]-=14
        _,state,_=correct_jaw(frame,points,target)
        self.assertEqual(state['jaw_reason'],'flow_fold')

    def test_excessive_or_invalid_jaw_motion_refused(self):
        points=self.points();frame=np.zeros((128,128,3),np.uint8)
        for target in [points+40,np.full_like(points,np.nan)]:
            out,state,_=correct_jaw(frame,points,target)
            self.assertFalse(state['jaw_corrected'])
            np.testing.assert_array_equal(out,frame)


if __name__=='__main__':unittest.main()
