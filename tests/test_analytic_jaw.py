"""Analytic forward/inverse geometry and bounded image displacement checks."""
import unittest
import numpy as np
from live_dub.analytic_jaw import influence,inverse_y,correct_jaw

class AnalyticJawChecks(unittest.TestCase):
    def test_inverse_recovers_forward_motion_including_neck_and_boundaries(self):
        rng=np.random.default_rng(17)
        source=np.concatenate((rng.uniform(-20,130,10000),[0,60,105]))
        displacement=rng.uniform(-9,9,len(source))
        dest=source+displacement*influence(source,60,45)
        recovered,residual=inverse_y(dest,displacement,60,45)
        np.testing.assert_allclose(recovered,source,atol=1e-5)
        self.assertLess(float(residual.max()),1e-5)

    def test_inverse_near_gate_admitted_limits(self):
        source=np.linspace(-5,100,10001)
        for delta in [-12.5,12.5]:
            extent=max(36*.75,abs(delta)*2.5)
            dest=source+delta*influence(source,20,extent)
            recovered,residual=inverse_y(dest,np.full_like(source,delta),20,extent)
            np.testing.assert_allclose(recovered,source,atol=.05)
            self.assertLess(float(residual.max()),.05)

    def geometry(self):
        landmarks=np.full((468,2),[80,65],np.float32)
        landmarks[2]=[80,40];landmarks[152]=[80,90]
        landmarks[61]=[62,65];landmarks[291]=[98,65]
        return landmarks

    def test_chin_target_moves_correct_distance_and_keeps_outer_cheek(self):
        points=self.geometry();frame=np.zeros((160,160,3),np.uint8)
        frame[90,75:86]=255;frame[:,20]=110
        out,state,_=correct_jaw(frame,points,[0,1],36,5)
        self.assertTrue(state['jaw_corrected'])
        self.assertEqual(int(np.argmax(out[:,80,0])),95)
        np.testing.assert_array_equal(out[:,20],frame[:,20])
        self.assertGreaterEqual(state['jaw_min_jacobian'],.25)

    def test_zero_is_exact_and_unsafe_motion_refused(self):
        points=self.geometry();frame=np.arange(160*160*3,dtype=np.uint8).reshape(160,160,3)
        out,state,_=correct_jaw(frame,points,[0,1],36,0)
        self.assertTrue(state['jaw_corrected']);np.testing.assert_array_equal(out,frame)
        for delta in [-40,40]:
            out,state,_=correct_jaw(frame,points,[0,1],36,delta)
            self.assertFalse(state['jaw_corrected']);np.testing.assert_array_equal(out,frame)

    def test_support_retains_changed_neck_pixels_and_excludes_untouched_background(self):
        points=self.geometry();frame=np.random.default_rng(3).integers(0,256,(160,160,3),dtype=np.uint8)
        support=np.zeros((160,160),np.float32)
        for delta in (-5.,0.,5.):
            out,state,_=correct_jaw(frame,points,[0,1],36,delta,support=support)
            self.assertTrue(state['jaw_corrected'])
            changed=np.any(out!=frame,axis=2)
            self.assertTrue((support[changed]==1).all())
            self.assertFalse(support[:,:30].any())
            self.assertFalse(support[:,130:].any())
            if delta==0:self.assertFalse(support.any())

if __name__=='__main__':unittest.main()
