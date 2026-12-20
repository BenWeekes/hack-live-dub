import unittest
import numpy as np
from live_dub.video_recovery import VideoRecovery,Matte,validate_mode


class VisualHoldChecks(unittest.TestCase):
    def fixture(self):
        alpha=np.zeros((8,8),'f4');alpha[2:6,2:6]=.5;alpha[3:5,3:5]=1
        raw=bytes([40])*64+bytes([128])*32
        image=np.rint(40*(1-alpha)+200*alpha).astype('u1').tobytes()+bytes([128])*32
        return raw,image,Matte.capture(alpha)

    def test_original_mode_and_unprimed_hold_preserve_current_bytes(self):
        raw,frame,matte=self.fixture();recovery=VideoRecovery(8,8)
        recovery.remember(raw,frame,matte,1,100,0)
        current=bytes([80])*64+bytes([128])*32
        self.assertEqual(recovery.fallback(current,2,200,0)[0],current)
        recovery.clear();recovery.mode='freeze_frame'
        self.assertEqual(recovery.fallback(current,2,200,0)[0],current)

    def test_held_overlay_keeps_current_body_and_refeathers_against_current_source(self):
        raw,frame,matte=self.fixture();recovery=VideoRecovery(8,8,'hold_overlay')
        recovery.remember(raw,frame,matte,1,100,0)
        current=bytes([80])*64+bytes([128])*32
        output,state=recovery.fallback(current,2,350,0);pixels=np.frombuffer(output,'u1')[:64].reshape(8,8)
        self.assertEqual(pixels[0,0],80);self.assertEqual(pixels[3,3],200)
        self.assertAlmostEqual(int(pixels[2,2]),140,delta=1)
        self.assertEqual(output[64:],current[64:]);self.assertTrue(state['overlay_held'])
        self.assertFalse(state['mouth_hidden']);self.assertEqual(state['held_age_ms'],250)
        self.assertEqual(state['held_from_source_frame_id'],1)

    def test_full_frame_hold_and_live_mode_changes_use_one_last_valid_cache(self):
        raw,frame,matte=self.fixture();recovery=VideoRecovery(8,8,'freeze_frame')
        recovery.remember(raw,frame,matte,1,100,0)
        current=bytes([80])*64+bytes([128])*32
        output,state=recovery.fallback(current,2,200,0)
        self.assertEqual(output,frame);self.assertTrue(state['whole_frame_held'])
        recovery.mode='original';self.assertEqual(recovery.fallback(current,2,200,0)[0],current)
        recovery.mode='hold_overlay';self.assertNotEqual(recovery.fallback(current,2,200,0)[0],frame)

    def test_identity_change_clear_and_future_source_never_reuse_an_old_face(self):
        raw,frame,matte=self.fixture();recovery=VideoRecovery(8,8,'freeze_frame')
        recovery.remember(raw,frame,matte,5,100,0)
        self.assertEqual(recovery.fallback(raw,4,90,0)[0],raw)
        self.assertEqual(recovery.fallback(raw,6,150,1)[0],raw)
        self.assertIsNone(recovery.frame)
        recovery.remember(raw,frame,matte,6,150,1);recovery.clear()
        self.assertEqual(recovery.fallback(raw,7,200,1)[0],raw)

    def test_invalid_or_empty_matte_cannot_create_a_rectangular_overlay(self):
        self.assertIsNone(Matte.capture(np.zeros((8,8),'f4')))
        self.assertIsNone(Matte.capture(np.full((8,8),np.nan,'f4')))
        for mode in [None,[],{},'cover','hold']:
            with self.assertRaises(ValueError):validate_mode(mode)
