"""Reference replay is fixed, paced, bounded and owned by its session."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from live_dub.reference_source import ReferenceClip,ReferencePublisher


class ReferenceChecks(unittest.IsolatedAsyncioTestCase):
    def test_rejects_unprepared_or_mismatched_fixture(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with self.assertRaises(ValueError):ReferenceClip(root)
            (root/'audio.pcm').write_bytes(b'\0'*960)
            (root/'padded-lead10.h264').write_bytes(b'\0\0\0\1\x09\xf0')
            with self.assertRaisesRegex(ValueError,'duration mismatch'):ReferenceClip(root).video_frames()

    async def test_stop_cancels_both_feeders_without_closing_recursively(self):
        session=SimpleNamespace(closed=True,close=AsyncMock())
        publisher=ReferencePublisher(session,SimpleNamespace(duration=.02))
        publisher.transport=SimpleNamespace(send=AsyncMock())
        publisher.task=asyncio.create_task(publisher.run([b'h264'],b'\0'*1920,asyncio.get_running_loop().time()+10,10000))
        await asyncio.sleep(0)
        await publisher.close()
        self.assertTrue(publisher.task.done())
        publisher.transport.send.assert_not_awaited()
        session.close.assert_not_awaited()

    async def test_duplicate_start_is_rejected_before_spawning(self):
        publisher=ReferencePublisher(SimpleNamespace(),SimpleNamespace())
        publisher.started=True
        with self.assertRaises(ValueError):await publisher.start()

    async def test_stop_joins_worker_and_releases_its_pipe(self):
        publisher=ReferencePublisher(SimpleNamespace(),SimpleNamespace())
        process=Mock(pid=123)
        process.is_alive.side_effect=[True,False]
        publisher.process=process;publisher.connection=Mock()
        connection=publisher.connection
        await publisher.close()
        process.terminate.assert_called_once()
        process.join.assert_called_once_with(5)
        process.close.assert_called_once()
        connection.close.assert_called_once()
        self.assertIsNone(publisher.process)

    async def test_monitor_finishes_session_only_after_worker_exits(self):
        session=SimpleNamespace(closed=False,error=None,end_reason=None,close=AsyncMock())
        publisher=ReferencePublisher(session,SimpleNamespace())
        publisher.process=Mock(exitcode=0)
        publisher.process.is_alive.return_value=False
        await publisher.monitor();await asyncio.sleep(0)
        self.assertEqual(session.end_reason,'reference_complete')
        session.close.assert_awaited_once()
