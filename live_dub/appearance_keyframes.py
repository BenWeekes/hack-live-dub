"""Explicit offline exterior-material keyframes; no rig or audio ownership."""
from collections import deque
import numpy as np
from .mouth_evidence import describe,skin_light,light_distance


def checked_state(state):
    if state is None:return None
    try:
        scalars=[state[k] for k in ('yaw','pitch','roll','gap','width')]
        face=np.asarray(state['face'],'f4');bg=state['background']
        if not np.isfinite(scalars).all() or face.shape!=(2,3) or not np.isfinite(face).all():return None
        if bg is not None:
            bg=np.asarray(bg,'f4')
            if bg.shape!=(3,) or not np.isfinite(bg).all():return None
        return dict(state,face=face.copy(),background=None if bg is None else bg.copy())
    except (KeyError,TypeError,ValueError):return None


def appearance_state(image,points):
    p=np.asarray(points,np.float32);d=describe(p)
    if d is None:return None
    eye=p[263]-p[33];span=max(float(np.linalg.norm(eye)),1.)
    vertical=np.array([-eye[1],eye[0]])/span
    pitch=float((p[2]-(p[33]+p[263])/2)@vertical/span)
    face=skin_light(image,p)
    h,w=image.shape[:2];tiles=[]
    # Fixed upper-wall tiles, excluding an expanded current head rectangle.
    low=p.min(0)-span*.5;high=p.max(0)+span*.5
    for fraction in (.12,.48,.84):
        x0,x1=round(w*fraction),round(w*(fraction+.08));y0,y1=round(h*.02),round(h*.08)
        if not (x1<low[0] or x0>high[0] or y1<low[1] or y0>high[1]):continue
        q=image[y0:y1,x0:x1].reshape(-1,3)
        q=q[(q.min(1)>12)&(q.max(1)<248)]
        if len(q)>=16:tiles.append(np.median(q,axis=0))
    if face is None:return None
    return dict(yaw=d['yaw'],pitch=pitch,roll=float(np.arctan2(eye[1],eye[0])),gap=d['gap'],width=d['width'],
                face=face.astype('f4'),background=np.median(tiles,axis=0).astype('f4') if len(tiles)>=2 else None)


def colour_distance(a,b):
    if a is None or b is None:return None
    return float(np.max(abs(np.log(np.maximum(a,12)/np.maximum(b,12)))))


def state_distance(a,b):
    face=light_distance(a['face'],b['face']);background=colour_distance(a['background'],b['background'])
    return max(face,background or 0.)


class SceneLightWatch:
    """Corroborate face colour changes with fixed background tiles, not head pose."""
    def __init__(self):
        self.reference=None;self.last_ms=None;self.pending_since=None;self.pending_background=None;self.events=deque(maxlen=16);self.state='Waiting for face/background evidence'
    def observe(self,state,source_ms):
        if self.last_ms is not None and source_ms<self.last_ms:raise ValueError('Lighting clock moved backwards')
        if self.last_ms is not None and source_ms-self.last_ms>250:self.pending_since=None;self.pending_background=None
        self.last_ms=source_ms
        if state is None:self.pending_since=None;self.state='Lighting unknown';return dict(state=self.state,events=list(self.events))
        if self.reference is None or (self.reference['background'] is None and state['background'] is not None):
            self.reference=state;self.state='Reference lighting';return dict(state=self.state,face_change=0.,background_change=0.)
        face=light_distance(state['face'],self.reference['face']);bg=colour_distance(state['background'],self.reference['background'])
        if bg is None:
            self.pending_since=None;self.state='Background unavailable; scene change unconfirmed'
        elif bg>.12 and face>.10:
            if self.pending_since is None or colour_distance(state['background'],self.pending_background)>.05:
                self.pending_since=source_ms;self.pending_background=state['background'].copy()
            self.state='Scene/camera illumination change pending'
            if source_ms-self.pending_since>=500:
                self.events.append(dict(source_ms=source_ms,face_change=face,background_change=bg))
                self.reference=state;self.pending_since=None;self.state='Scene/camera illumination change detected'
        else:
            self.pending_since=None;self.state=('Background changed; face illumination change unconfirmed' if bg>.12 else 'Face/shadow or pose change; background stable' if face>.10 else 'Lighting steady')
        return dict(state=self.state,face_change=face,background_change=bg,events=list(self.events))


class AppearanceKeyframes:
    """At most six packed skin materials; current/future source never teaches its output."""
    def __init__(self,values,state,seq,source_ms,identity=0,limit=6):
        values=np.asarray(values,'f4')
        if values.ndim!=2 or values.shape[1]!=3 or not 0<len(values)<=1024**2 or not np.isfinite(values).all():raise ValueError('Invalid packed material')
        if not 2<=limit<=8:raise ValueError('Invalid keyframe bound')
        state=checked_state(state)
        if state is None:raise ValueError('Invalid keyframe state')
        self.last_capture_seq=int(seq);self.frame_seq=int(seq);self.frame_ms=float(source_ms)
        self.shape=values.shape;self.identity=identity;self.limit=limit;self.serial=1
        self.entries=[dict(id=1,values=values.copy(),state=state,seq=seq,source_ms=source_ms,quality=0.)]
        self.active=1;self.target=1;self.from_id=1;self.switch_ms=None;self.pending=None;self.pending_ms=None;self.last_switch=-1e9
        self.last_step_ms=None;self.last_commit=-1e9;self.applied={1:1.};self.events=deque(maxlen=64);self.rejected={}
    def reject(self,reason):self.rejected[reason]=self.rejected.get(reason,0)+1;return None
    def note_rendered_source(self,seq,source_ms):
        if seq<self.frame_seq or source_ms<self.frame_ms:raise ValueError('Source clock moved backwards')
        self.frame_seq=int(seq);self.frame_ms=float(source_ms)
    def capture(self,values,state,seq,source_ms,quality,identity=0):
        if identity!=self.identity:return self.reject('identity mismatch')
        if seq>self.frame_seq or source_ms>self.frame_ms:return self.reject('source not yet rendered')
        state=checked_state(state)
        if int(seq)<=self.last_capture_seq:return self.reject('non-monotonic capture')
        self.last_capture_seq=int(seq)
        values=np.asarray(values,'f4')
        if values.shape!=self.shape or not np.isfinite(values).all() or state is None or not np.isfinite(quality):return self.reject('invalid material')
        if state['gap']>=.045 or abs(state['yaw'])>.2:return self.reject('closed frontal sample required')
        near=[e for e in self.entries if abs(e['state']['yaw']-state['yaw'])<.04 and abs(e['state']['pitch']-state['pitch'])<.06 and state_distance(state,e['state'])<.12]
        if near and quality<=max(e['quality'] for e in near)*1.05:return self.reject('no stronger same-view sample')
        protected={1,self.active,self.target,self.from_id,self.pending};available=[e for e in near if e['id'] not in protected]
        remove=min(available,key=lambda e:e['quality']) if available else None
        if len(self.entries)>=self.limit and remove is None:
            available=[e for e in self.entries if e['id'] not in protected]
            if not available:return self.reject('active materials protected')
            remove=min(available,key=lambda e:e['source_ms'])
        if remove:self.entries.remove(remove)
        self.serial+=1;entry=dict(id=self.serial,values=values.copy(),state=state,seq=int(seq),source_ms=float(source_ms),quality=float(quality))
        self.entries.append(entry);self.events.append(dict(kind='capture',id=entry['id'],source_ms=source_ms,seq=int(seq)));return entry
    @staticmethod
    def score(state,entry):
        d=entry['state']
        return ((state['yaw']-d['yaw'])/.06)**2+((state['pitch']-d['pitch'])/.10)**2+((state['roll']-d['roll'])/.30)**2+(state_distance(state,d)/.20)**2
    def step(self,state,seq,source_ms):
        state=checked_state(state)
        if self.last_step_ms is not None and source_ms<self.last_step_ms:raise ValueError('Selection clock moved backwards')
        if state is None or (self.last_step_ms is not None and source_ms-self.last_step_ms>250):self.pending=None;self.pending_ms=None
        self.last_step_ms=source_ms
        self.last_reason='Holding applied material'
        if self.switch_ms is not None and source_ms-self.switch_ms>=600:self.active=self.target;self.from_id=self.active;self.switch_ms=None
        rows=[e for e in self.entries if e['seq']<seq]
        if state is not None and rows and self.switch_ms is None:
            best=min(rows,key=lambda e:self.score(state,e));current=next(e for e in self.entries if e['id']==self.active)
            compatible=abs(best['state']['yaw']-state['yaw'])<.12 and abs(best['state']['pitch']-state['pitch'])<.18 and state_distance(state,best['state'])<.30
            if compatible and best['id']!=self.active and self.score(state,current)-self.score(state,best)>.30:
                if self.pending!=best['id']:self.pending=best['id'];self.pending_ms=source_ms
                self.last_reason='Better view/light match settling'
                if source_ms-self.pending_ms>=400 and source_ms-self.last_switch>=1000:
                    self.from_id=self.active;self.target=best['id'];self.switch_ms=source_ms;self.last_switch=source_ms;self.pending=None
                    self.events.append(dict(kind='select',id=self.target,source_ms=source_ms,seq=int(seq),reason='persistent better view/light match'))
            else:self.pending=None;self.pending_ms=None
        if source_ms-self.last_commit<100:return None
        desired={self.active:1.}
        if self.switch_ms is not None:
            t=float(np.clip((source_ms-self.switch_ms)/600,0,1));t=t*t*(3-2*t);desired={self.from_id:1-t,self.target:t}
        desired={k:v for k,v in desired.items() if v>1e-6}
        if desired==self.applied:return None
        self.applied=desired;self.last_commit=source_ms
        values=sum(next(e for e in self.entries if e['id']==key)['values']*weight for key,weight in desired.items())
        return values
    def report(self):
        return dict(stored=len(self.entries),active=self.active,target=self.target,applied_weights=dict(self.applied),reason=getattr(self,'last_reason','Seed material'),rejected=dict(self.rejected),events=list(self.events))


def contour_support(points,queries):
    """Inward jaw-contour feather, including lateral under-jaw protection."""
    import cv2
    from .face_warp import LOWER_FACE
    p=np.asarray(points,'f4');q=np.asarray(queries,'f4')
    if p.shape!=(468,2) or q.ndim!=2 or q.shape[1]!=2 or not np.isfinite(p).all() or not np.isfinite(q).all():raise ValueError('Invalid contour geometry')
    width=float(np.linalg.norm(p[61]-p[291]))
    if width<1:raise ValueError('Degenerate mouth reference')
    outline=p[LOWER_FACE];lo=np.floor(outline.min(0)-4).astype(int);hi=np.ceil(outline.max(0)+4).astype(int)
    size=hi-lo
    if (size<=0).any() or np.prod(size)>4096**2:raise ValueError('Contour domain too large')
    mask=np.zeros((int(size[1]),int(size[0])),'u1');cv2.fillPoly(mask,[np.rint(outline-lo).astype('i4')],1)
    distance=cv2.distanceTransform(mask,cv2.DIST_L2,5)
    n=len(q);packed=np.full((max(1,(n+255)//256)*256,2),-1,'f4');packed[:n]=q-lo
    packed=packed.reshape(-1,256,2)
    sampled=cv2.remap(distance,packed[:,:,0],packed[:,:,1],cv2.INTER_LINEAR).ravel()[:n]
    t=np.clip((sampled-max(1.5,width*.025))/(width*.18),0,1)
    return np.asarray(t*t*(3-2*t),'f4')


def refinement_weights(reference,screen):
    """Contour-bounded cheeks; lip/central-column protection follows head roll."""
    p=np.asarray(reference,'f4');q=np.asarray(screen,'f4');support=contour_support(p,q)
    width=float(np.linalg.norm(p[61]-p[291]));center=(p[0]+p[17])/2
    eye=p[263]-p[33];horizontal=eye/max(float(np.linalg.norm(eye)),1.)
    vertical=np.array([-horizontal[1],horizontal[0]])
    delta=q-center;x=delta@horizontal;y=delta@vertical
    def smooth(value):
        t=np.clip(value,0,1);return t*t*(3-2*t)
    radius=np.sqrt((x/(width*.65))**2+(y/(width*.42))**2)
    cheek=smooth((abs(x)-width*.35)/(width*.25))
    return np.asarray(support*smooth((radius-1)/.5)*cheek,'f4')


def eligibility_feather(valid):
    import cv2
    valid=np.asarray(valid,'u1')
    padded=cv2.copyMakeBorder(valid,1,1,1,1,cv2.BORDER_CONSTANT,value=0)
    distance=cv2.distanceTransform(padded,cv2.DIST_L2,5)[1:-1,1:-1]
    t=np.clip(distance/8.,0,1)
    return np.asarray(t*t*(3-2*t),'f4')


def bounded_refinement(seed,candidate,weights,maximum_delta=20.):
    seed=np.asarray(seed,'f4');candidate=np.asarray(candidate,'f4');weights=np.asarray(weights,'f4')
    if (seed.shape!=candidate.shape or seed.ndim!=2 or seed.shape[1]!=3 or weights.shape!=(len(seed),)
            or not np.isfinite(seed).all() or not np.isfinite(candidate).all() or not np.isfinite(weights).all()
            or (weights<0).any() or (weights>1).any() or not 0<maximum_delta<=24):raise ValueError('Invalid bounded refinement')
    return np.clip(seed+np.clip(candidate-seed,-maximum_delta,maximum_delta)*weights[:,None],0,255).astype('f4')
