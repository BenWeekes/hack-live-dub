import os,unittest
import numpy as np
from test_mouth_evidence import fixture
from live_dub.mouth_photo import photo_layer

@unittest.skipUnless(os.getenv('LIVE_DUB_GPU_CHECKS')=='1','requires a healthy EGL GPU context')
class MouthPhotoGpuChecks(unittest.TestCase):
    def test_rigid_dentition_matches_cpu_and_preserves_transport_texture_bindings(self):
        import moderngl
        from live_dub.mouth_photo_gpu import PhotoGPU
        from live_dub.gpu_colour import GpuColour
        ctx=moderngl.create_standalone_context(backend='egl');photo=PhotoGPU(ctx);colour=GpuColour(ctx,160,128)
        try:
            observation=fixture(.3);entry={'id':1,'observation':observation};target=observation.rings+[70,40]
            raw=np.r_[np.full(160*128,120,'u1'),np.full(160*128//4,100,'u1'),np.full(160*128//4,155,'u1')].tobytes()
            before=colour.decode(raw)
            cpu=photo_layer(entry,target,(256,256,3));gpu=photo.layer(entry,target,(256,256,3),np.ones(3))
            mask=(cpu['inner_alpha']>.98)&(gpu['inner_alpha']>.98)
            self.assertGreater(mask.sum(),250)
            np.testing.assert_allclose(cpu['interior'][mask],gpu['interior'][mask],atol=1)
            np.testing.assert_array_equal(colour.decode(raw),before)
            encoded=colour.encode(before);photo.layer(entry,target,(256,256,3),np.ones(3))
            self.assertEqual(colour.encode(before),encoded)
            photo.trim(set());self.assertFalse(photo.cache)
        finally:photo.close();colour.close();ctx.release()
