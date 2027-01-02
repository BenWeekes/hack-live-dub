"""Publishing must not leave a verified claim after a failed watch export."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.build_mask_watch import invalidate_watch,publish_watch,read_watch_inputs


class WatchPublicationChecks(unittest.TestCase):
    def test_invalid_source_cannot_leave_old_success_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'watch.html').write_text('old page')
            (root/'watch-report.json').write_text('{"verified":true}');(root/'report.json').write_text('invalid')
            (root/'timeline.json').write_text('{}')
            with self.assertRaises(json.JSONDecodeError):read_watch_inputs(root)
            self.assertFalse((root/'watch.html').exists())
            self.assertFalse(json.loads((root/'watch-report.json').read_text())['verified'])

    def test_failed_publication_hides_page_and_invalidates_previous_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);staging=root/'staging';staging.mkdir()
            (root/'watch.html').write_text('old page');(root/'watch-report.json').write_text('{"verified":true}')
            (staging/'a-watch.mp4').write_bytes(b'first');(staging/'b-watch.mp4').write_bytes(b'second')
            invalidate_watch(root)
            original=Path.replace
            def replace(source,target):
                if source.name=='b-watch.mp4':raise OSError('Simulated publication failure')
                return original(source,target)
            with patch.object(Path,'replace',replace):
                with self.assertRaises(OSError):publish_watch(root,staging,'new page',{'verified':True})
            self.assertFalse((root/'watch.html').exists())
            self.assertFalse(json.loads((root/'watch-report.json').read_text())['verified'])

    def test_verification_is_written_after_media_and_page(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);staging=root/'staging';staging.mkdir();(staging/'a-watch.mp4').write_bytes(b'new movie')
            invalidate_watch(root);original=Path.replace;order=[]
            def replace(source,target):
                order.append(Path(target).name)
                if Path(target).name=='watch-report.json':
                    self.assertEqual((root/'watch.html').read_text(),'new page')
                    self.assertEqual((root/'a-watch.mp4').read_bytes(),b'new movie')
                return original(source,target)
            with patch.object(Path,'replace',replace):publish_watch(root,staging,'new page',{'verified':True,'media_files':{'a-watch.mp4':'fixture'}})
            self.assertEqual(order,['a-watch.mp4','watch.html','watch-report.json'])
            self.assertTrue(json.loads((root/'watch-report.json').read_text())['verified'])


if __name__=='__main__':unittest.main()
