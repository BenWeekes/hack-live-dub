"""Explicit visual holds; audio and source timestamps are never held or retimed."""
from dataclasses import dataclass
import cv2
import numpy as np

MODES=('original','hold_overlay','freeze_frame')


def validate_mode(mode):
    if not isinstance(mode,str) or mode not in MODES:raise ValueError('Unsupported video recovery mode')
    return mode


@dataclass
class Matte:
    x: int
    y: int
    alpha: object

    @classmethod
    def capture(cls,alpha):
        if alpha is None or alpha.ndim!=2 or not np.isfinite(alpha).all():return None
        x,y,w,h=cv2.boundingRect((alpha>0).astype('u1'))
        if not w or not h:return None
        right=min(alpha.shape[1],(x+w+1)//2*2);bottom=min(alpha.shape[0],(y+h+1)//2*2)
        x=x//2*2;y=y//2*2
        return cls(x,y,np.rint(np.clip(alpha[y:bottom,x:right],0,1)*255).astype('u1'))


class VideoRecovery:
    def __init__(self,width,height,mode='original'):
        self.width=width;self.height=height;self.mode=validate_mode(mode);self.clear()

    def clear(self):
        self.frame=None;self.patch=None;self.identity=None;self.source_id=None;self.source_ms=None

    def remember(self,raw,frame,matte,source_id,source_ms,identity):
        if len(raw)!=self.width*self.height*3//2 or len(frame)!=len(raw):return
        self.frame=bytes(frame);self.identity=identity;self.source_id=source_id;self.source_ms=source_ms;self.patch=None
        if matte is None:return
        x,y=matte.x,matte.y;h,w=matte.alpha.shape
        alpha=matte.alpha.astype('f4')/255
        uv=alpha.reshape(h//2,2,w//2,2).mean((1,3))
        originals=np.frombuffer(raw,'u1');generated=np.frombuffer(frame,'u1');size=self.width*self.height
        planes=[]
        for offset,width,height,left,top,a in [(0,self.width,self.height,x,y,alpha),
            (size,self.width//2,self.height//2,x//2,y//2,uv),
            (size*5//4,self.width//2,self.height//2,x//2,y//2,uv)]:
            ph,pw=a.shape;region=np.s_[top:top+ph,left:left+pw]
            base=originals[offset:offset+width*height].reshape(height,width)[region]
            final=generated[offset:offset+width*height].reshape(height,width)[region]
            # Remove the old source contribution at the feather. Only the
            # held face patch is retained; current body/background stay current.
            colour=final.astype('f4')-base.astype('f4')*(1-a)
            planes.append((offset,width,height,left,top,a,colour))
        self.patch=planes

    def fallback(self,raw,source_id,source_ms,identity):
        if self.identity!=identity:self.clear()
        available=self.frame is not None and self.source_id<source_id
        age=max(0,source_ms-self.source_ms) if available else 0
        info=dict(video_recovery_mode=self.mode,source_passthrough=True,mouth_hidden=False)
        if not available or self.mode=='original':return raw,info
        held=dict(held_from_source_frame_id=self.source_id,held_age_ms=age,source_passthrough=False)
        if self.mode=='freeze_frame':return self.frame,dict(info,**held,whole_frame_held=True,mouth_hidden=True)
        if self.patch is None:return raw,info
        result=np.frombuffer(raw,'u1').copy()
        for offset,width,height,left,top,a,colour in self.patch:
            ph,pw=a.shape;region=result[offset:offset+width*height].reshape(height,width)[top:top+ph,left:left+pw]
            mask=a>0
            region[mask]=np.rint(np.clip(colour[mask]+region[mask]*(1-a[mask]),0,255)).astype('u1')
        return result.tobytes(),dict(info,**held,overlay_held=True)
