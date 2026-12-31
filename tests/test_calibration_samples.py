import unittest
import numpy as np
from live_dub.calibration_samples import quiet_neutral_samples


class QuietNeutralChecks(unittest.TestCase):
    def fixture(self):
        p=np.full((100,468,2),50.,'f4')
        p[:,33]=[10,20];p[:,263]=[90,20];p[:,1]=[50,40]
        p[:,61]=[30,50];p[:,291]=[70,50]
        return p,np.zeros(round(100*16000/30),'<i2')

    def test_samples_require_real_quiet_and_consecutive_visual_closure(self):
        p,a=self.fixture();p[:35,14,1]+=5;a[:round(45*16000/30)]=2000
        ids=quiet_neutral_samples(p,a,before_frame=80)
        self.assertEqual(len(set(ids)),8)
        self.assertGreaterEqual(ids[0],60)
        self.assertLess(ids[-1],80)
        metadata=quiet_neutral_samples(p,a,before_frame=80,return_report=True)
        self.assertEqual(ids,metadata['frames'])
        self.assertGreaterEqual(metadata['candidate_count'],8)
        self.assertGreater(metadata['minimum_sample_spacing_ms'],0)

    def test_future_speech_and_landmarks_cannot_choose_earlier_calibration(self):
        p,a=self.fixture();ids=quiet_neutral_samples(p,a,before_frame=60)
        p[60:]=np.nan;a[32000:]=32767
        self.assertEqual(ids,quiet_neutral_samples(p,a,before_frame=60))

    def test_silent_open_mouth_and_audible_closed_mouth_do_not_qualify(self):
        for kind in ('open','audible','yaw'):
            p,a=self.fixture()
            if kind=='open':p[:,14,1]+=5
            if kind=='audible':a[:]=2000
            if kind=='yaw':p[:,1]=[89,40]
            with self.assertRaises(ValueError):quiet_neutral_samples(p,a,before_frame=80)

    def test_insufficient_evidence_and_short_audio_fail_closed(self):
        p,a=self.fixture()
        for end,audio in [(10,a),(60,a[:100])]:
            with self.assertRaises(ValueError):quiet_neutral_samples(p,audio,before_frame=end)


class CaptureEdgeChecks(unittest.TestCase):
    def test_only_nearby_unknown_colours_change_and_counts_stay_unknown(self):
        from live_dub.calibration_samples import extend_capture_edges
        texture=np.full((20,20,3),[5,100,250],'f4');counts=np.zeros((20,20),'i4')
        counts[8:12,8:12]=8;texture[8:12,8:12]=[80,90,100];before=counts.copy()
        result,report=extend_capture_edges(texture,counts,np.ones(counts.shape,'u1'),radius=2)
        np.testing.assert_array_equal(counts,before)
        np.testing.assert_array_equal(result[counts>0],texture[counts>0])
        np.testing.assert_array_equal(result[0,0],texture[0,0])
        np.testing.assert_array_equal(result[7,9],[80,90,100])
        self.assertGreater(report['filled_texels'],0)
        self.assertTrue(report['extrapolated_not_observed'])
        self.assertEqual(counts[7,9],0)

    def test_donors_cannot_cross_disconnected_skin_islands_or_mouth_core(self):
        from live_dub.calibration_samples import extend_capture_edges
        texture=np.zeros((20,20,3),'f4');counts=np.zeros((20,20),'i4');mask=np.zeros((20,20),'u1')
        mask[6:12,3:9]=1;mask[6:12,10:15]=1
        texture[8,4]=[200,100,50];counts[8,4]=8
        texture[8,10]=[10,20,30];counts[8,10]=8
        texture[8,9]=[255,255,255];counts[8,9]=8
        result,report=extend_capture_edges(texture,counts,mask,radius=5)
        np.testing.assert_array_equal(result[8,8],[200,100,50])
        np.testing.assert_array_equal(result[mask==0],texture[mask==0])
        self.assertEqual(report['skin_components'],2)

    def test_no_capture_or_unbounded_radius_is_refused(self):
        from live_dub.calibration_samples import extend_capture_edges
        for radius in (2,0,100,float('nan')):
            with self.assertRaises(ValueError):extend_capture_edges(np.zeros((10,10,3)),np.zeros((10,10),'i4'),np.ones((10,10),'u1'),radius)


if __name__=='__main__':unittest.main()
