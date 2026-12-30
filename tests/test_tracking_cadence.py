"""Reference startup must not track every buffered frame awaiting calibration."""
import asyncio
from collections import Counter
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from live_dub.live_session import LiveSession


class TrackingCadenceChecks(unittest.IsolatedAsyncioTestCase):
    async def test_reference_dense_warmup_is_bounded_before_rendered_calibration(self):
        s=object.__new__(LiveSession)
        s.visual=SimpleNamespace(region=None,width=640,height=360)
        s.source_kind='reference';s.calibration_source_after=0;s.calibration_ready=False
        s.now_sample=lambda:0;s.source_video_delay_ms=8000;s.headroom_ms=2000
        s.width=640;s.height=360;s.fps=30;s.tracking_pool=None
        s.video=[(i*1000/30,i,None) for i in range(40)]
        s.counts=Counter();s.observations={};s.tracking_timings=[]
        observed=[];done=asyncio.Event()
        def observe(raw,width,height,source_id,*args):
            observed.append(source_id)
            return None,None,0,{}
        # The event belongs to the controller, not the executor thread.
        loop=asyncio.get_running_loop()
        def capture(*args):
            result=observe(*args)
            if args[3]>=35:loop.call_soon_threadsafe(done.set)
            return result
        with patch('live_dub.source_tracking.observe',side_effect=capture):
            task=asyncio.create_task(s.prepare_video())
            try:
                await asyncio.wait_for(done.wait(),2)
                self.assertEqual(observed[:12],list(range(12)))
                self.assertLess(len(observed),25)
                self.assertTrue(all(b-a>=3 for a,b in zip(observed[11:],observed[12:])))
                self.assertFalse(s.calibration_ready)
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True)
