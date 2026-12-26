"""One bounded CPU appearance task; only the render owner applies GPU changes."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import time

import cv2
import numpy as np


@dataclass
class MaterialResult:
    source_ms: float
    ids: np.ndarray
    colours: np.ndarray
    report: dict
    compute_ms: float


class MaterialWorker:
    def __init__(self):
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='appearance')
        self.future=None;self.generation=0;self.ticket=None;self.closed=False;self.last_poll=None
    @property
    def busy(self):return self.future is not None
    def submit(self,identity,source_ms,fn,*args):
        if self.closed or self.busy:return False
        self.ticket=(self.generation,identity,float(source_ms))
        self.future=self.executor.submit(fn,*args)
        return True
    def poll(self,identity,source_ms):
        current_ticket=self.ticket is not None and self.ticket[:2]==(self.generation,identity)
        if (self.last_poll is not None and source_ms<self.last_poll) or (current_ticket and source_ms<self.ticket[2]):
            self.invalidate()
            raise ValueError('Appearance source clock regressed')
        self.last_poll=source_ms
        if self.future is None or not self.future.done():return None
        generation,owner,observed=self.ticket
        if generation==self.generation and owner==identity and source_ms<=observed:return None
        future=self.future;self.future=None;self.ticket=None
        if generation!=self.generation or owner!=identity:return None
        return future.result()
    def invalidate(self):
        self.generation+=1
        self.last_poll=None
        if self.future is not None:self.future.cancel()
    def close(self):
        self.closed=True;self.invalidate();self.executor.shutdown(wait=False,cancel_futures=True)


class MaterialSampler:
    """Readonly UV geometry and one immutable source snapshot per calculation."""
    def __init__(self,map_ids,map_weights,capture_ids,neutral_points,learnable_mask,width):
        self.capture_ids=np.asarray(capture_ids,np.int32).copy()
        self.ids=np.asarray(map_ids)[self.capture_ids].copy()
        self.weights=np.asarray(map_weights)[self.capture_ids].copy()
        self.neutral=np.asarray(neutral_points).copy();self.learnable=np.asarray(learnable_mask).copy()
        self.width=width
    def project(self,points):return np.einsum('ni,nij->nj',self.weights,points[self.ids],optimize=False)
    def run(self,atlas,frame,points,aligned,box,source_ms,metadata):
        start=time.monotonic()
        x0,y0,x1,y1=box;crop=frame[y0:y1,x0:x1]
        sharp=float(cv2.Laplacian(cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY),cv2.CV_32F).var()) if crop.size else 0
        if sharp<20:
            atlas.eligible_since=None;atlas.admitted_time=None;atlas.stats['blur_gate']+=1
            return MaterialResult(source_ms,np.empty(0,np.int32),np.empty((0,3),np.float32),atlas.report(),(time.monotonic()-start)*1000)
        projected=self.project(points);h,w=frame.shape[:2]
        valid=(projected[:,0]>=0)&(projected[:,0]<w-1)&(projected[:,1]>=0)&(projected[:,1]<h-1)
        motion=np.linalg.norm(self.project(aligned-self.neutral),axis=1)/self.width
        valid &= motion<.025
        # Only the admitted exterior subset is sampled; no full-atlas remap.
        n=len(projected);mw=min(n,256);mh=(n+mw-1)//mw
        packed=np.full((mh*mw,2),-1,np.float32);packed[:n]=projected
        packed=packed.reshape(mh,mw,2)
        observed=cv2.remap(frame,packed[:,:,0],packed[:,:,1],cv2.INTER_LINEAR).reshape(-1,3)[:n]
        samples=np.zeros(atlas.srgb.shape,np.uint8);mask=np.zeros(len(atlas.srgb),bool)
        samples[self.capture_ids]=observed;mask[self.capture_ids]=valid & self.learnable
        metadata=dict(metadata,sharpness=sharp)
        changed=atlas.update(samples,mask,source_ms,**metadata)
        ids=atlas.last_changed_ids.copy() if changed is not None else np.empty(0,np.int32)
        colours=atlas.srgb[ids].copy()
        return MaterialResult(source_ms,ids,colours,atlas.report(),(time.monotonic()-start)*1000)
