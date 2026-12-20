"""Process-owned source observations, ahead of the live playout clock.

MediaPipe and its GL context never block the controller's Python interpreter or
share a render context. The child inherits the service's bounded resource slice.
"""
import time
import cv2
from .colour709 import decode_i420_fast

_tracker=None


def initialize(model,delegate):
    global _tracker
    from .passive_mouth import Landmarks
    cv2.setNumThreads(1)
    _tracker=Landmarks(model,delegate=delegate)


def ready():return _tracker is not None


def observe(raw,width,height,source_id,fps,region,processing_size,flow_enabled):
    started=time.perf_counter()
    bgr=decode_i420_fast(raw,width,height)
    image=bgr
    if region:
        x,y,w,h=region
        image=cv2.resize(bgr[y:y+h,x:x+w],processing_size,interpolation=cv2.INTER_LINEAR)
    _tracker.flow_period_ms=50 if flow_enabled else 0
    points=_tracker.detect(image,round(source_id*1000/fps))
    return bgr,points,(time.perf_counter()-started)*1000,dict(
        tracking_flow_frames=_tracker.flow_frames,tracking_cached_frames=_tracker.cached_frames,
        tracking_full_frames=_tracker.full_frames)


def close():
    global _tracker
    if _tracker is not None:_tracker.close();_tracker=None


async def shutdown(pool,started,timeout=2):
    """Bound a faulty GPU worker's shutdown without blocking the controller loop."""
    import asyncio
    failed=False
    if started:
        try:await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(pool,close),timeout)
        except Exception:failed=True
    if failed:
        # Python 3.12 has no public terminate_workers(). These are exclusively
        # this session's one spawned worker, never a process group or GPU reset.
        for process in list((getattr(pool,'_processes',None) or {}).values()):
            if process.is_alive():process.terminate()
            await asyncio.to_thread(process.join,1)
            if process.is_alive():
                process.kill();await asyncio.to_thread(process.join,1)
    pool.shutdown(wait=False,cancel_futures=True)
    return not failed
