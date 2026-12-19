import asyncio
import unittest
from unittest.mock import patch,AsyncMock
from live_dub.live_guard import watchdog,GIB

class PressureWatchChecks(unittest.IsolatedAsyncioTestCase):
    async def test_sustained_io_stops_media_callback_without_killing_controller(self):
        state=dict(available=10*GIB,disk_free=10*GIB,load=0,io_full=40)
        close=AsyncMock()
        with patch('live_dub.live_guard.snapshot',return_value=state),patch('live_dub.live_guard.asyncio.sleep',side_effect=[None,None,asyncio.CancelledError()]),patch('os.kill') as kill:
            with self.assertRaises(asyncio.CancelledError):await watchdog(close)
        close.assert_awaited_once_with('Host disk I/O pressure is high');kill.assert_not_called()

    async def test_failed_monitor_closes_media_but_leaves_ui_process_alive(self):
        close=AsyncMock()
        with patch('live_dub.live_guard.snapshot',side_effect=OSError()),patch('live_dub.live_guard.asyncio.sleep',side_effect=[None,asyncio.CancelledError()]),patch('os.kill') as kill:
            with self.assertRaises(asyncio.CancelledError):await watchdog(close)
        close.assert_awaited_once_with('Host pressure monitor unavailable');kill.assert_not_called()
