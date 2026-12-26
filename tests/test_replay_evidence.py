import hashlib
from pathlib import Path
import tempfile
import unittest
from live_dub.replay_evidence import verify_source,verify_cached_audio,local_bundle_directory


class ReplayEvidenceChecks(unittest.TestCase):
    def test_client_bundle_refuses_review_root_and_descendants(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for out in [root/'.run/reviews',root/'.run/reviews/batch',root/'outside']:
                with self.assertRaises(ValueError):local_bundle_directory(out,root)
            self.assertEqual(local_bundle_directory(root/'.run/local-bundle',root),root/'.run/local-bundle')
    def test_tampered_source_refused_before_export(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.mp4';source.write_bytes(b'fixture')
            report={'source_video_sha256':hashlib.sha256(b'fixture').hexdigest()}
            verify_source(report,source);source.write_bytes(b'other clip')
            with self.assertRaisesRegex(ValueError,'Source video'):verify_source(report,source)

    def test_pcm_mismatch_refused_before_encoding(self):
        with tempfile.TemporaryDirectory() as folder:
            audio=Path(folder)/'replay.m4a';audio.write_bytes(b'not read')
            audio.with_suffix('.pcm').write_bytes(b'wrong samples')
            with self.assertRaisesRegex(ValueError,'PCM does not match'):
                verify_cached_audio({'body_pcm_sha256':'0'*64},audio)
