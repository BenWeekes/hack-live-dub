"""Enlarge an internal tracking region while preserving the complete camera frame."""
import cv2
import numpy as np
import math


def processing_region(value):
    values=tuple(float(x) for x in value.split(',')) if isinstance(value,str) else tuple(value)
    if len(values)!=4 or not np.isfinite(values).all():raise ValueError('Invalid processing region')
    x,y,w,h=values
    if min(x,y)<0 or min(w,h)<.25 or x+w>1 or y+h>1 or abs(w-h)>1e-6:
        raise ValueError('Processing region must fit the frame and preserve its aspect ratio')
    return values


def restore_frame(frame, focused, rendered, alpha, region):
    """Lift premultiplied generated colour, never a rectangular source-image crop."""
    x,y,w,h=region
    if alpha is None or alpha.shape!=focused.shape[:2]:raise ValueError('Missing composite matte')
    result=frame.copy()
    sx,sy,sw,sh=cv2.boundingRect((alpha>0).astype('u1'))
    if not sw or not sh:return result
    # Align to the rational resize grid so this bounded resize equals a full-frame
    # INTER_AREA resize without allocating/converting all the untouched background.
    fh,fw=focused.shape[:2]
    gx,gy=fw//math.gcd(fw,w),fh//math.gcd(fh,h)
    left,top=sx//gx*gx,sy//gy*gy
    right,bottom=min(fw,math.ceil((sx+sw)/gx)*gx),min(fh,math.ceil((sy+sh)/gy)*gy)
    region_slice=np.s_[top:bottom,left:right]
    a=np.clip(alpha[region_slice].astype('f4'),0,1)
    colour=rendered[region_slice].astype('f4')-focused[region_slice].astype('f4')*(1-a[:,:,None])
    dw,dh=(right-left)*w//fw,(bottom-top)*h//fh
    dx,dy=x+left*w//fw,y+top*h//fh
    colour=cv2.resize(colour,(dw,dh),interpolation=cv2.INTER_AREA)
    a=cv2.resize(a,(dw,dh),interpolation=cv2.INTER_AREA)[:,:,None]
    dest=np.s_[dy:dy+dh,dx:dx+dw]
    result[dest]=np.rint(np.clip(colour+frame[dest]*(1-a),0,255)).astype('u1')
    return result


class FocusedCompositor:
    def __init__(self, inner, region, frame_size=None):
        self.inner=inner
        fractions=processing_region(region)
        width,height=frame_size or (inner.width,inner.height)
        self.region=tuple(round(fractions[i]*(width if i%2==0 else height)) for i in range(4))
        if hasattr(self.inner,'worker'):self.inner.worker.evidence_native_scale=inner.width/max(1,self.region[2])
        self.neutral_frame=None
        self.composite_alpha=None
        self.saved_neutral_revision=-1

    def __getattr__(self,name):return getattr(self.inner,name)

    def render(self,frame,*args,**kwargs):
        x,y,w,h=self.region
        focused=cv2.resize(frame[y:y+h,x:x+w],(self.inner.width,self.inner.height),interpolation=cv2.INTER_LINEAR)
        self.inner.moving_video=getattr(self,'moving_video',False)
        worker=getattr(self.inner,'worker',None)
        if worker is not None:worker.evidence_frame=frame[y:y+h,x:x+w]
        try:image,state=self.inner.render(focused,*args,**kwargs)
        finally:
            if worker is not None:worker.evidence_frame=None
        output=restore_frame(frame,focused,image,self.inner.composite_alpha,self.region) if state.get('mouth_replaced') else frame.copy()
        self.composite_alpha=None
        if state.get('mouth_replaced'):
            self.composite_alpha=np.zeros(frame.shape[:2],np.float32)
            self.composite_alpha[y:y+h,x:x+w]=cv2.resize(self.inner.composite_alpha,(w,h),interpolation=cv2.INTER_AREA)
        if self.saved_neutral_revision!=self.inner.neutral_revision:
            self.saved_neutral_revision=self.inner.neutral_revision
            self.neutral_frame=(restore_frame(frame,focused,self.inner.neutral_frame,self.inner.neutral_alpha,self.region)
                                if self.inner.neutral_frame is not None else None)
        return output,dict(state,processing_region=self.region,full_frame_preserved=True)

    def clear_scene(self):
        revision=self.inner.clear_scene()
        self.neutral_frame=None
        self.saved_neutral_revision=self.inner.neutral_revision
        return revision

    def sync_appearance_revision(self):
        changed=self.inner.sync_appearance_revision()
        if changed:
            self.neutral_frame=None;self.saved_neutral_revision=self.inner.neutral_revision
        return changed
