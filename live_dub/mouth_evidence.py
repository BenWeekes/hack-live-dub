"""Bounded photographed source-mouth evidence; never translated articulation.

No full video frames, weights, source audio or generated outputs are retained.
Images and landmarks remain private; reports expose bounded descriptors only.
"""
from collections import Counter,deque
from dataclasses import dataclass
import hashlib
import cv2
import numpy as np

INNER=np.array([78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95])
OUTER=np.array([61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146])
LIPS=np.r_[INNER,OUTER]
SIZE_BINS=(.045,.12,.22,.35)


def polygon(shape,points,erode=0):
    mask=np.zeros(shape[:2],np.uint8)
    cv2.fillPoly(mask,[np.rint(points).astype('i4')],1)
    if erode:mask=cv2.erode(mask,np.ones((3,3),'u1'),iterations=erode)
    return mask.astype(bool)


def describe(points):
    p=np.asarray(points,np.float32)
    if p.shape!=(468,2) or not np.isfinite(p).all():return None
    axis=p[291]-p[61];width=float(np.linalg.norm(axis))
    if width<1:return None
    x=axis/width;y=np.array([-x[1],x[0]])
    eye=p[263]-p[33];eye2=float(eye@eye)
    if eye2<1:return None
    yaw=float((p[1]-p[33])@eye/eye2-.5)
    gap=max(0,float((p[14]-p[13])@y/width))
    return dict(width=width,gap=gap,yaw=yaw,roundness=width/np.sqrt(eye2),axis=x,vertical=y)


def skin_light(image,points):
    width=float(np.linalg.norm(points[61]-points[291]));radius=max(2,round(width*.12))
    values=[]
    for point in points[[205,425]]:
        x,y=np.rint(point).astype(int)
        patch=image[max(0,y-radius):y+radius+1,max(0,x-radius):x+radius+1]
        pixels=patch.reshape(-1,3)
        valid=pixels[(pixels.min(1)>15)&(pixels.max(1)<245)]
        if len(valid)<4:return None
        values.append(np.median(valid,axis=0))
    return np.asarray(values,np.float32)


def light_distance(a,b):
    if a is None or b is None:return float('inf')
    # Both cheeks: a directional-light change cannot be hidden by a global gain.
    ratio=np.asarray(a)/np.maximum(b,12)
    return float(max(np.max(abs(np.log(np.clip(ratio,.01,100)))),
                     np.max(abs(ratio[0]-ratio[1]))))


def classify(image,rings):
    outer=polygon(image.shape,rings[20:]);inner=polygon(image.shape,rings[:20],erode=1)
    bgr=image.astype('f4');r,g,b=bgr[:,:,2],bgr[:,:,1],bgr[:,:,0]
    lum=.2126*r+.7152*g+.0722*b
    valid=(lum>8)&(lum<245);oral=inner&valid
    masks={'lip':outer&~polygon(image.shape,rings[:20])&valid}
    if oral.sum()>=12:
        dark=float(np.quantile(lum[oral],.25));high=np.max(bgr,2);low=np.min(bgr,2)
        tooth=oral&(lum>max(65,dark+20))&(r<g*1.5)&(b>g*.65)&((high-low)/np.maximum(high,1)<.45)
        masks.update(teeth=tooth,cavity=oral&~tooth&(lum<=min(100,float(np.median(lum[oral])))),
                     tissue=oral&~tooth&(r>g*1.5)&(r-g>15)&(lum>30)&(lum<170))
    result={}
    for name,mask in masks.items():
        minimum=12 if name=='lip' else 6
        if mask.sum()>=minimum:result[name]=dict(bgr=np.median(bgr[mask],axis=0),pixels=int(mask.sum()))
    return result


@dataclass
class Observation:
    seq: int
    source_ms: float
    identity: int
    content: str
    image: np.ndarray
    rings: np.ndarray
    points: np.ndarray
    descriptor: dict
    light: np.ndarray
    detail: float
    native_width: float
    regions: dict


def prepare_observation(image,points,seq,source_ms,identity,native_scale=1.,content_key=None):
    p=np.asarray(points,np.float32);state=describe(p)
    if state is None or abs(state['yaw'])>.15 or state['gap']>.65:return None,'frontal_face_required'
    native=state['width']/max(native_scale,.001)
    if native<20:return None,'insufficient_native_detail'
    light=skin_light(image,p)
    if light is None:return None,'invalid_cheek_light'
    center=(p[13]+p[14])/2;width=state['width']
    low=np.floor(center-[width*.85,width*.65]).astype(int)
    high=np.ceil(center+[width*.85,width*.65]).astype(int)
    h,w=image.shape[:2]
    if (low<0).any() or (high>=[w,h]).any():return None,'clipped_crop'
    # Copy a native crop, never a view retaining a complete delayed frame.
    # Undo a processing-only upsample; do not create detail by normalizing size.
    crop=image[low[1]:high[1],low[0]:high[0]].copy()
    scale=min(1.,1/max(native_scale,1.),384/crop.shape[1],288/crop.shape[0])
    if scale<1:crop=cv2.resize(crop,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    local=(p-low+.5)*scale-.5;rings=local[LIPS]
    native=min(native,state['width']*scale)
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY).astype('f4')
    area=polygon(crop.shape,rings[20:])
    values=gray[area]
    if len(values)<20 or np.mean((values<5)|(values>248))>.15:return None,'clipped_or_small_mouth'
    detail=float(np.mean(abs(np.diff(gray,axis=1))[area[:,1:]]))
    if detail<1.:return None,'soft_mouth'
    content=hashlib.sha256(np.ascontiguousarray(crop).tobytes()).hexdigest()[:24]
    if content_key is not None:content=str(content_key)+':'+content
    return Observation(int(seq),float(source_ms),int(identity),content,crop,rings.copy(),local.copy(),state,light,detail,native,classify(crop,rings)),None


class EvidenceBank:
    def __init__(self,limit=24):
        self.limit=limit;self.reset(0)
    def reset(self,identity):
        self.identity=identity;self.entries=[];self.serial=0;self.accepted=0
        self.seen=deque(maxlen=2048);self.rejected=Counter();self.last_reason='Waiting for source observations'
        self.frozen=False;self.freeze_id=0;self.active=set();self.latest=None
    def reject(self,reason):self.rejected[reason]+=1;self.last_reason=reason
    def admit(self,observation):
        o=observation
        if self.frozen:self.reject('frozen');return None
        if o.identity!=self.identity:self.reject('identity_mismatch');return None
        if o.content in self.seen:self.reject('repeated_content');return None
        state=o.descriptor;bin_id=int(np.searchsorted(SIZE_BINS,state['gap']));width_bin=int(np.clip((state['roundness']-.4)/.12,0,2))
        related=[e for e in self.entries if e['bin']==bin_id and e['width_bin']==width_bin and light_distance(o.light,e['observation'].light)<.22]
        score=o.detail*np.sqrt(o.native_width)
        replace=None
        if len(related)>=2:
            available=[e for e in related if e['id'] not in self.active]
            if not available:self.reject('active_donor_protected');return None
            replace=min(available,key=lambda e:e['score'])
            if score<replace['score']*1.03:self.reject('no_better_state');return None
        elif len(self.entries)>=self.limit:
            available=[e for e in self.entries if e['id'] not in self.active]
            if not available:self.reject('active_donor_protected');return None
            closed=[e for e in self.entries if e['bin']==0 and light_distance(o.light,e['observation'].light)<.25]
            if bin_id!=0 and len(closed)==1:
                available=[e for e in available if e['id']!=closed[0]['id']]
                if not available:self.reject('last_closed_donor_protected');return None
            # A new lighting/view group can displace sharper but stale evidence.
            groups=Counter((e['bin'],e['width_bin']) for e in self.entries)
            replace=max(available,key=lambda e:(light_distance(o.light,e['observation'].light)>.35,groups[e['bin'],e['width_bin']]>1,light_distance(o.light,e['observation'].light),-e['score']))
        if replace:self.entries.remove(replace)
        self.serial+=1;entry=dict(id=self.serial,observation=o,bin=bin_id,width_bin=width_bin,score=score)
        self.entries.append(entry);self.seen.append(o.content);self.accepted+=1;self.latest=entry
        self.last_reason='Accepted '+('closed' if bin_id==0 else 'open')+' source mouth'
        return entry
    def compatible(self,entry,seq,light,target,*,exit_gate=False):
        o=entry['observation'];d=o.descriptor
        if o.identity!=self.identity or o.seq>=seq:return False
        if abs(d['yaw']-target['yaw'])>.12 or light_distance(light,o.light)>(.34 if exit_gate else .25):return False
        # Native donors must supply most of the current mouth's source detail.
        if o.native_width<target.get('native_width',o.native_width)*.8:return False
        if (d['gap']<.045)!=(target['gap']<.045):return False
        if target['gap']>=.045:
            ratio=target['gap']/max(.001,d['gap'])
            if not .8<=ratio<=1.25:return False
        return abs(d['roundness']-target['roundness'])<.12
    def candidates(self,target,seq,light):
        rows=[e for e in self.entries if self.compatible(e,seq,light,target)]
        return sorted(rows,key=lambda e:((e['observation'].descriptor['gap']-target['gap'])/.10)**2+((e['observation'].descriptor['roundness']-target['roundness'])/.12)**2-.02*np.log1p(e['score']))
    def coverage(self,seq,light,target):
        rows=[e for e in self.entries if e['observation'].seq<seq and light_distance(light,e['observation'].light)<.25 and abs(e['observation'].descriptor['yaw']-target['yaw'])<.12]
        bins={e['bin'] for e in rows}
        ready=len(rows)>=6 and 0 in bins and len(bins)>=3 and any(e['bin']>=2 for e in rows)
        return dict(ready=ready,matching=len(rows),bins=sorted(bins),required='6 observations; closed and at least two open ranges in current light/view')
    def palette(self,seq,light,mode='best'):
        result={}
        for name in ('lip','teeth','cavity','tissue'):
            rows=[e for e in self.entries if e['observation'].seq<seq and name in e['observation'].regions and light_distance(light,e['observation'].light)<.25]
            if len(rows)<(2 if name=='lip' else 3):continue
            if mode=='best':rows=sorted(rows,key=lambda e:e['score'],reverse=True)[:3]
            result[name]=np.median([e['observation'].regions[name]['bgr'] for e in rows],axis=0)
        return result
    def report(self):
        return dict(stored=len(self.entries),accepted=self.accepted,frozen=self.frozen,freeze_id=self.freeze_id,
            active=sorted(self.active),reason=self.last_reason,rejected=dict(self.rejected),
            bins=[sum(e['bin']==b for e in self.entries) for b in range(5)],entries=[dict(id=e['id'],seq=e['observation'].seq,source_ms=e['observation'].source_ms,gap=e['observation'].descriptor['gap'],native_width=e['observation'].native_width,regions={k:dict(rgb=[round(float(v),1) for v in r['bgr'][::-1]],pixels=r['pixels']) for k,r in e['observation'].regions.items()}) for e in self.entries])
