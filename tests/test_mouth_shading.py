"""Opt-in EGL check: tooth highlight changes stay inside the mouth interior."""
import json
import os
from pathlib import Path
import unittest
import numpy as np


@unittest.skipUnless(os.getenv('LIVE_DUB_GPU_CHECKS') == '1', 'requires a healthy EGL GPU context')
class MouthShadingChecks(unittest.TestCase):
    def test_highlights_dim_without_changing_other_pixels(self):
        from live_dub.renderer import Renderer
        from live_dub.lighting import apply_lighting_defaults
        from live_dub.wrinkles import apply_wm_defaults
        package = Path(__file__).resolve().parents[1] / 'live_dub'
        cfg = json.loads((package / 'render_config.json').read_text())
        apply_lighting_defaults(cfg)
        apply_wm_defaults(cfg)
        cfg['render'].update(width=512, height=512, supersample=1,
                             rvec=[float(np.pi), 0, 0], tvec=[0, -.15, 12.3257], background=0)
        cfg['render'].pop('frameRef', None)
        renderer = Renderer(cfg, package / 'assets/reference', cfg['resultOrder'], light=False)
        try:
            weights = np.zeros(len(cfg['resultOrder']), np.float32)
            for name, value in [('lipsBothCenterPart', .75), ('lipsBothQuarterPart', .35), ('lipsJawDown', .6)]:
                weights[cfg['resultOrder'].index(name)] = value
            renderer.submit(weights)
            before, _, _ = renderer.collect()
            renderer.mouth_highlight_gain = (.64, .69, .74)
            renderer.submit(weights)
            after, _, _ = renderer.collect()
            changed = np.any(before != after, axis=2)
            self.assertGreater(changed.sum(), 100)
            self.assertLess(changed.sum(), 512 * 512 * .03)
            self.assertLess(after[changed].mean(), before[changed].mean())
            ys, xs = np.nonzero(changed)
            # Unchanged pixels outside a compact mouth box catch tint leakage into skin.
            self.assertLess(np.ptp(xs), 80)
            self.assertLess(np.ptp(ys), 80)
            np.testing.assert_array_equal(before[:200], after[:200])
            # Shadow fill lifts only dark mouth texels; bright teeth and skin stay exact.
            renderer.mouth_shadow_fill = (.012, .018, .035)
            renderer.submit(weights)
            filled, _, _ = renderer.collect()
            lifted = np.any(filled != after, axis=2)
            self.assertGreater(lifted.sum(), 20)
            self.assertLess(lifted.sum(), 512 * 512 * .03)
            self.assertTrue((filled[lifted].astype('i2') >= after[lifted]).all())
            self.assertLess(after[lifted].max(axis=1).mean(), 110)
            self.assertGreater(filled[lifted, 2].mean(), filled[lifted, 0].mean())
            np.testing.assert_array_equal(filled[:200], after[:200])
            bright = after.max(axis=2) > 125
            np.testing.assert_array_equal(filled[bright], after[bright])

        finally:
            renderer.ctx.release()

    def test_eased_region_weights_restore_baseline_and_vary_continuously(self):
        from live_dub.renderer import Renderer
        package=Path(__file__).resolve().parents[1]/'live_dub'
        cfg=json.loads((package/'render_config.json').read_text())
        from live_dub.lighting import apply_lighting_defaults
        from live_dub.wrinkles import apply_wm_defaults
        apply_lighting_defaults(cfg);apply_wm_defaults(cfg)
        cfg['render'].update(width=512,height=512,supersample=1,rvec=[float(np.pi),0,0],tvec=[0,-.15,12.3257],background=0,appearanceLab=True)
        cfg['render'].pop('frameRef',None)
        r=Renderer(cfg,package/'assets/reference',cfg['resultOrder'],light=False)
        try:
            values=np.zeros(len(cfg['resultOrder']),'f4')
            for key,value in [('lipsBothCenterPart',.75),('lipsBothQuarterPart',.35),('lipsJawDown',.6)]:values[cfg['resultOrder'].index(key)]=value
            def draw():r.submit(values);return r.collect()[0]
            baseline=draw();r.appearance_palette={'teeth':np.array([.05,.1,.15])};r.appearance_mix=1.
            images=[]
            for weight in (0.,.5,1.):
                r.appearance_weights={'teeth':weight};images.append(draw())
            np.testing.assert_array_equal(images[0],baseline)
            self.assertGreater(np.any(images[2]!=baseline,axis=2).sum(),50)
            low=np.minimum(images[0],images[2]).astype(int);high=np.maximum(images[0],images[2]).astype(int)
            self.assertTrue(((images[1]>=low-1)&(images[1]<=high+1)).all())
            self.assertGreater(np.any(images[1]!=images[2],axis=2).sum(),50)
        finally:r.ctx.release()
