"""Render-owned server appearance experiments with bounded asynchronous evidence."""
from collections import Counter,deque
from concurrent.futures import ThreadPoolExecutor
import time
import cv2
import numpy as np
from .appearance_settings import AppearanceOptions,parse_options
from .mouth_evidence import EvidenceBank,LIPS,describe,skin_light,prepare_observation,light_distance
from .mouth_material import linear,display


class RigContours:
    """Neutral vertex bindings; the translated rig alone owns contour movement."""
    def __init__(self,worker):
        self.worker=worker;self.rotation=cv2.Rodrigues(worker.renderer.rvec)[0]
        self.candidates=[];self.bindings=[];self.lip_centers=[];self.valid=False
        for primitive in worker.renderer.face_prims:
            if primitive['role']!='opaque':continue
            ids=np.arange(len(primitive['V']))
            neutral=self.project(primitive,ids,np.zeros(len(worker.cfg['resultOrder'])),1.)
            self.candidates.extend((primitive,int(i),q) for i,q in zip(ids,neutral))
        if not self.candidates:return
        projected=np.asarray([c[2] for c in self.candidates])
        for point in worker.reference[LIPS]:
            distance=np.linalg.norm(projected-point,axis=1);ids=np.argsort(distance)[:3]
            self.bindings.append([(self.candidates[i],float(distance[i])) for i in ids])
        used=set()
        for landmark in (13,14):
            distances=np.linalg.norm(projected-worker.reference[landmark],axis=1)
            for idx in np.argsort(distances):
                if int(idx) not in used:
                    used.add(int(idx));self.lip_centers.append((self.candidates[idx],float(distances[idx])));break
        self.valid=all(min(d for _,d in b)<8 for b in self.bindings) and len(self.lip_centers)==2 and max(d for _,d in self.lip_centers)<8
    def project(self,primitive,ids,values,scale):
        vertices=self.worker.posed_vertices(primitive,ids,values,scale)
        camera=vertices@self.rotation.T+self.worker.renderer.tvec
        return camera[:,:2]/camera[:,2:]*self.worker.renderer.focal+[256,256]
    def reference_rings(self,values,scale=1.):
        if not self.valid:return None
        projected={};groups={}
        for binding in self.bindings:
            for (primitive,idx,neutral),distance in binding:
                group=groups.setdefault(id(primitive),(primitive,set()));group[1].add(idx)
        for primitive,ids in groups.values():
            ids=np.array(sorted(ids),dtype='i4')
            projected.update(((id(primitive),int(idx)),point) for idx,point in zip(ids,self.project(primitive,ids,values,scale)))
        rings=[]
        for landmark,binding in zip(LIPS,self.bindings):
            weights=np.array([1/max(.2,d)**2 for _,d in binding]);weights/=weights.sum()
            delta=np.zeros(2,np.float32)
            for (primitive,idx,neutral),weight in zip((v[0] for v in binding),weights):
                delta+=weight*(projected[id(primitive),idx]-neutral)
            rings.append(self.worker.reference[landmark]+delta)
        rings=np.asarray(rings,np.float32)
        center_delta=[]
        for (primitive,idx,neutral),distance in self.lip_centers:
            center_delta.append(float(self.project(primitive,np.array([idx]),values,scale)[0,1]-neutral[1]))
        existing_centers=(rings[5,1]-self.worker.reference[LIPS[5],1],rings[15,1]-self.worker.reference[LIPS[15],1])
        # Independent upper/lower centres, while retaining rig-driven corner motion.
        for i in range(40):
            j=i%20;t=j/10 if j<=10 else (20-j)/10;side=0 if j<=10 else 1
            existing=existing_centers[side]
            rings[i,1]+=np.sin(np.pi*t)*(center_delta[side]-existing)
        return rings
    def frame_rings(self,values,transform,scale=1.):
        rings=self.reference_rings(values,scale)
        if rings is None:return None
        target=self.worker.patch.frame_points(rings,transform)
        # Skin vertices beside the lip can move far more than the lip itself.
        # Preserve calibrated human lip thickness instead of stretching that
        # opaque-skin displacement into an oversized photographed lip ring.
        shape=self.worker.shape
        offsets=(shape[LIPS[20:]]-shape[LIPS[:20]])@transform[:,:2].T
        neutral_width=np.linalg.norm((shape[308]-shape[78])@transform[:,:2].T)
        width=np.linalg.norm(target[10]-target[0])
        target[20:]=target[:20]+offsets*np.clip(width/max(neutral_width,1.),.8,1.25)
        return target
    def gap(self,values,transform,scale=1.):
        points=[]
        for landmark,((primitive,idx,neutral),distance) in zip((13,14),self.lip_centers):
            points.append(self.worker.reference[landmark]+self.project(primitive,np.array([idx]),values,scale)[0]-neutral)
        projected=self.worker.patch.frame_points(np.asarray(points),transform)
        axis=transform[:,:2]@(self.worker.shape[291]-self.worker.shape[61]);width=max(1,float(np.linalg.norm(axis)))
        return max(0,float((projected[1]-projected[0])@np.array([-axis[1],axis[0]])/(width*width)))


class MouthLab:
    def __init__(self,worker,options):
        self.worker=worker;self.options=options;self.identity=worker.identity_revision
        self.bank=EvidenceBank();self.bank.reset(self.identity)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='mouth-evidence')
        self.future=None;self.ticket=None;self.generation=0;self.rig=None
        self.history_pending=deque(maxlen=48);self.last_attempt=-1e9;self.last_seq=-1
        self.counts=Counter();self.source_range=deque(maxlen=160);self.driver_range=deque(maxlen=160)
        self.range_seen=deque(maxlen=2048)
        self.scale=1.;self.last_ms=None;self.palette={};self.palette_weights={};self.frozen_palette=None
        self.baseline_texture=None;self.skin_changed=False;self.material_mix=0.
        self.active_id=None;self.armed=False;self.episode_failed=False;self.previous_closed=True
        self.photo_alpha=0.;self.last_photo_ms=-1e9;self.costs=deque(maxlen=90);self.cost_latch_seq=None
        self.interior_ready=False
        self.planned_gap=0.;self.episode_used=False
        self.current_light=None;self.coverage={};self.reason='Collecting mouth evidence';self.last_usage=[]
        self.closed=False
        self.previous_capture_state=None
        self.base_light=None;self.exterior_gain=np.ones(3,'f4')
        self.cost_disabled=False
        self.photo_gpu=None
        self.failed=None;self.was_photo=False;self.inner_alpha=0.
        self.photo_budget_ms=12.
    def configure(self,settings):
        previous=self.options;self.options=parse_options(settings,previous)
        self.failed=None
        options=self.options
        if options.mode!=previous.mode:
            self.armed=False;self.active_id=None;self.photo_alpha=0.;self.interior_ready=False
            self.bank.active.clear();self.cost_disabled=False;self.cost_latch_seq=None;self.costs.clear()
            self.last_photo_ms=-1e9;self.previous_closed=True;self.episode_used=False;self.inner_alpha=0.
        if previous.contrast!=options.contrast:self.worker.pose_cache=None
        if options.frozen and not previous.frozen:
            self.generation+=1;self.bank.freeze_id+=1
            self.frozen_palette={k:v.copy() for k,v in self.palette.items()}
            if self.worker.appearance_jobs is not None:self.worker.appearance_jobs.invalidate()
        if not options.frozen:self.frozen_palette=None
        self.bank.frozen=options.frozen
        if options.skin and not self.worker.progressive_appearance:
            from .face_warp import neck_controls
            p=neck_controls(self.worker.reference) if self.worker.lower_face else self.worker.reference
            mapping=self.worker.atlas_map
            self.worker.appearance_screen=np.einsum('ni,nij->nj',mapping.weights,p[mapping.ids],optimize=False)
        self.worker.progressive_appearance=options.skin
        if not options.skin:self.worker.pause_appearance_sampling()
        visual_baseline=options.mode=='mesh' and not options.colour and not options.skin and not options.lighting and not options.opening_fit and options.opening_gain==1
        if visual_baseline and self.skin_changed and self.baseline_texture is not None:
            if self.worker.appearance_jobs is not None:self.worker.appearance_jobs.invalidate()
            self.worker.texture[:]=self.baseline_texture
            payload=np.ascontiguousarray(np.uint8(np.clip(self.baseline_texture,0,255))[::-1]).tobytes()
            for p in self.worker.renderer.face_prims:p['tex'].write(payload)
            self.worker.appearance=None;self.worker.appearance_report=None;self.worker.appearance_applied_revision+=1
            self.worker.appearance_revision_kind='Baseline restored'
            self.worker.pose_cache=None;self.skin_changed=False
        if options.mode=='mesh':
            self.armed=False;self.active_id=None;self.bank.active.clear();self.photo_alpha=0.;self.interior_ready=False
        return options.report()
    def reset(self):
        self.generation+=1;self.identity=self.worker.identity_revision;self.bank.reset(self.identity)
        self.history_pending.clear();self.rig=None;self.baseline_texture=None
        self.source_range.clear();self.driver_range.clear();self.palette={};self.palette_weights={};self.scale=1.
        self.range_seen.clear();self.bank.frozen=self.options.frozen
        self.frozen_palette={} if self.options.frozen else None;self.material_mix=0.;self.skin_changed=False
        self.last_ms=None;self.last_attempt=-1e9;self.last_photo_ms=-1e9;self.last_seq=-1
        self.planned_gap=0.;self.episode_used=False
        self.active_id=None;self.armed=False;self.previous_closed=True;self.photo_alpha=0.
        self.interior_ready=False
        self.base_light=None;self.exterior_gain=np.ones(3,'f4');self.previous_capture_state=None
        self.cost_disabled=False;self.cost_latch_seq=None;self.costs.clear()
        self.reason='Collecting mouth evidence';self.coverage={};self.last_usage=[];self.counts.clear()
        self.failed=None;self.was_photo=False;self.inner_alpha=0.
        if self.photo_gpu is not None:self.photo_gpu.trim(set())
        self.worker.renderer.appearance_palette={};self.worker.renderer.appearance_weights={};self.worker.renderer.appearance_mix=0.;self.worker.renderer.appearance_opening=1.
    def poll(self,seq):
        if self.future is None or not self.future.done():return
        if self.ticket[2]>=seq:return
        generation,identity,observed=self.ticket
        future=self.future;self.future=None;self.ticket=None
        if generation!=self.generation or identity!=self.identity:return
        try:observation,reason=future.result()
        except Exception as error:self.bank.reject('evidence_'+type(error).__name__);return
        if reason:self.bank.reject(reason);return
        if self.options.frozen:return
        if observation.content not in self.range_seen:
            self.range_seen.append(observation.content);self.source_range.append(observation.descriptor['gap'])
        entry=self.bank.admit(observation)
        if entry:
            self.history_pending.append(entry)
    def begin(self,frame,values,seq,source_ms,native_scale=1.,learn=True,content_key=None):
        if self.closed or self.failed:return
        if self.worker.identity_revision!=self.identity:self.reset()
        self.poll(seq)
        self.last_seq=seq
        points=self.worker.last_landmarks;state=describe(points) if points is not None else None
        if state is None:return
        self.current_light=skin_light(frame,points)
        if self.base_light is None and self.current_light is not None:self.base_light=self.current_light.copy()
        if self.rig is None:self.rig=RigContours(self.worker)
        if self.baseline_texture is None and self.options.skin:self.baseline_texture=self.worker.texture.copy()
        motion_ok=True
        if learn and self.previous_capture_state is not None:
            stamp,gap=self.previous_capture_state;dt=max(1,source_ms-stamp)
            motion_ok=dt>300 or abs(state['gap']-gap)/(dt/1000)<1.5
        due=self.options.collect and not self.options.frozen and learn and source_ms-self.last_attempt>=500 and self.future is None
        if due and not motion_ok:self.bank.reject('mouth moving')
        if learn:self.previous_capture_state=(source_ms,state['gap'])
        if due and motion_ok:
            self.last_attempt=source_ms;self.ticket=(self.generation,self.identity,int(seq))
            native=getattr(self.worker,'evidence_frame',None)
            evidence=native.copy() if native is not None else frame.copy()
            evidence_points=points.copy()/native_scale if native is not None else points.copy()
            self.future=self.pool.submit(prepare_observation,evidence,evidence_points,seq,source_ms,self.identity,1. if native is not None else native_scale,content_key)
            self.counts['capture_attempts']+=1
        dt=0 if self.last_ms is None else max(0,min(100,source_ms-self.last_ms));self.last_ms=source_ms
        gain=np.ones(3,'f4')
        if self.options.lighting and self.current_light is not None and self.base_light is not None:
            gain=np.clip(np.median(linear(self.current_light)/np.maximum(linear(self.base_light),.005),axis=0),.85,1.15)
        self.exterior_gain+=(gain-self.exterior_gain)*(1-np.exp(-dt/350))
        desired=self.options.opening_gain
        if self.options.opening_fit and len(self.source_range)>=30 and len(self.driver_range)>=30:
            source=np.asarray(self.source_range);driver=np.asarray(self.driver_range)
            if (source>.05).sum()>=8 and (driver>.05).sum()>=8:
                desired*=np.clip((np.quantile(source,.95)-np.quantile(source,.1))/max(.03,np.quantile(driver,.95)-np.quantile(driver,.1)),.5,1.5)
        desired=float(np.clip(desired,.5,1.5))
        if self.options.frozen:desired=self.scale if self.options.opening_fit else desired
        old=self.scale;self.scale+=float((desired-self.scale)*(1-np.exp(-dt/350)))
        if not self.options.opening_fit and self.options.opening_gain==1:self.scale=1.
        if abs(old-self.scale)>.0001:self.worker.pose_cache=None
        self.worker.renderer.appearance_opening=self.scale
        if self.rig.valid and not self.options.frozen and seq%3==0:
            gap=self.rig.gap(values,np.array([[1,0,0],[0,1,0]],'f4'),1.)
            self.driver_range.append(gap)
        palette=(self.frozen_palette if self.options.frozen and self.frozen_palette is not None else self.bank.palette(seq,self.current_light,self.options.palette)) if self.options.colour else {}
        palette={k:v for k,v in palette.items() if k in ('teeth','cavity','tissue')}
        # Each region fades independently when evidence comes and goes.
        for key in set(self.palette)|set(palette):
            weight=self.palette_weights.get(key,0.)
            goal=1. if key in palette else 0.
            weight+= (goal-weight)*(1-np.exp(-dt/350))
            self.palette_weights[key]=goal if abs(goal-weight)<.002 else weight
            if key in palette:
                old=self.palette.get(key,palette[key])
                self.palette[key]=old+(palette[key]-old)*(1-np.exp(-dt/350))
            elif self.palette_weights[key]<.0001:
                self.palette.pop(key,None);self.palette_weights.pop(key,None)
        desired_mix=1. if palette else 0.
        self.material_mix+=(desired_mix-self.material_mix)*(1-np.exp(-dt/350))
        if not self.options.colour:self.material_mix=0.;self.palette={};self.palette_weights={}
        new={k:linear(v) for k,v in self.palette.items()}
        previous=self.worker.renderer.appearance_palette
        if set(new)!=set(previous) or any(np.max(abs(new[k]-previous[k]))>.0001 for k in new):self.worker.pose_cache=None
        if abs(self.worker.renderer.appearance_mix-self.material_mix)>.001:self.worker.pose_cache=None
        previous_weights=self.worker.renderer.appearance_weights
        if set(previous_weights)!=set(self.palette_weights) or any(abs(previous_weights[k]-v)>.002 for k,v in self.palette_weights.items()):
            self.worker.pose_cache=None;self.worker.renderer.appearance_weights=dict(self.palette_weights)
        self.worker.renderer.appearance_palette=new;self.worker.renderer.appearance_mix=self.material_mix
        self.worker.renderer.appearance_contrast=self.options.contrast
    def _gain(self,observation):
        if not self.options.lighting or self.current_light is None:return np.ones(3,'f4')
        return np.clip(np.median(linear(self.current_light)/np.maximum(linear(observation.light),.005),axis=0),.85,1.15)
    @staticmethod
    def fit_lips(target,upper,lower,width):
        upper_delta=float(np.clip(upper*width-(target[5,1]-target[25,1]),-width*.03,width*.03))
        lower_delta=float(np.clip(lower*width-(target[35,1]-target[15,1]),-width*.03,width*.03))
        for j in range(20):
            t=j/10 if j<=10 else (20-j)/10
            target[20+j,1]+=np.sin(np.pi*t)*(upper_delta if j<=10 else lower_delta)*(-1 if j<=10 else 1)

    def fallback(self,output,reason):
        if self.was_photo:self.counts['photo_to_mesh']+=1
        self.was_photo=False;self.photo_alpha=0.;self.inner_alpha=0.;self.last_usage=[]
        self.reason=reason
        return output

    def finish(self,output,source,values,seq,source_ms,transform,native_scale=1.):
        if self.failed:return output
        if self.rig is None or not self.rig.valid:return self.fallback(output,'Mesh: contour binding unavailable')
        points=self.worker.last_landmarks
        state=describe(points) if points is not None else None
        if state is None:return self.fallback(output,'Mesh: invalid current face')
        if self.options.lighting and np.max(abs(self.exterior_gain-1))>.0001:
            # Work only inside the generated skin's current support rectangle.
            mask=self.worker.patch.last_alpha
            x,y,w,h=cv2.boundingRect((mask>0).astype('u1'))
            if w and h:
                roi=np.s_[y:y+h,x:x+w];alpha=mask[roi][:,:,None];patch=output[roi]
                shaded=display(linear(patch)*self.exterior_gain)
                output=output.copy();output[roi]=np.uint8(np.clip(np.rint(patch*(1-alpha)+shaded*alpha),0,255))
        if self.options.mode=='mesh':
            self.coverage=self.bank.coverage(seq,self.current_light,state)
            self.reason='Colour-matched mesh' if self.options.colour else 'Baseline mesh';self.last_usage=[];self.bank.active.clear()
            return self.fallback(output,self.reason)
        if self.cost_disabled:
            self.armed=False;self.reason='Mesh: photo cost guard; change photo mode to retry';self.last_usage=[];self.bank.active.clear();return self.fallback(output,self.reason)
        target=self.rig.frame_rings(values,transform,self.scale)
        if target is None or not np.isfinite(target).all() or (target<0).any() or (target>=source.shape[1::-1]).any():
            self.armed=False;self.previous_closed=True
            return self.fallback(output,'Mesh: target contour unavailable')
        axis=target[30]-target[20];width=max(float(np.linalg.norm(axis)),1)
        gap=max(0,float(((target[15]-target[5])@np.array([-axis[1],axis[0]]))/(width*width)))
        state.update(gap=gap,roundness=width/max(1,float(np.linalg.norm(self.worker.last_landmarks[263]-self.worker.last_landmarks[33]))),native_width=width/native_scale)
        self.coverage=self.bank.coverage(seq,self.current_light,state)
        closed=gap<.045 or not np.any(values)
        if closed:state['gap']=min(gap,.044)
        photo_dt=0 if self.last_photo_ms<0 else max(0,min(100,source_ms-self.last_photo_ms));self.last_photo_ms=source_ms
        was_armed=self.armed
        if not closed and self.previous_closed:
            self.active_id=None;self.episode_used=False
            future=getattr(self.worker,'lab_future_values',())
            self.planned_gap=max([gap]+[self.rig.gap(row,transform,self.scale) for row in future[:6]])
        if closed:
            self.episode_failed=False
            if self.options.mode!='mesh':
                self.armed=self.options.mode!='auto' or self.coverage['ready']
            if not self.previous_closed:
                self.active_id=None;self.photo_alpha=0.;self.inner_alpha=0.;self.interior_ready=False;was_armed=False
        self.previous_closed=closed
        if self.armed:
            if not was_armed:self.photo_alpha=0.;self.interior_ready=False
            self.photo_alpha=min(1.,self.photo_alpha+photo_dt/100)
            if closed and self.photo_alpha>=1:self.interior_ready=True
        candidates=self.bank.candidates(state,seq,self.current_light)
        if not self.armed:self.reason='Mesh: waiting for coverage and target closure';self.bank.active.clear();self.last_usage=[];return self.fallback(output,self.reason)
        if self.episode_failed:self.reason='Mesh: unsupported opening episode';self.bank.active.clear();self.last_usage=[];return self.fallback(output,self.reason)
        active=next((e for e in self.bank.entries if e['id']==self.active_id),None)
        if active is None:
            planned=dict(state,gap=self.planned_gap) if not closed else state
            planned_candidates=self.bank.candidates(planned,seq,self.current_light)
            active=(planned_candidates or candidates or [None])[0]
            self.active_id=active['id'] if active else None
        if active is None or not self.bank.compatible(active,seq,self.current_light,state,exit_gate=True):
            if not closed and not self.episode_used and active is not None and gap<active['observation'].descriptor['gap']*.8:
                self.bank.active={active['id']};self.last_usage=[];self.reason='Mesh: waiting for compatible opening'
                return self.fallback(output,self.reason)
            self.active_id=None;self.last_usage=[];self.bank.active.clear()
            if not closed and self.episode_used:self.episode_failed=True
            self.reason='Mesh: no matching photographed state';self.counts['photo_fallbacks']+=1
            return self.fallback(output,self.reason)
        # The opening episode owns one dentition donor. Blend only lip rings.
        selected=[active]
        if self.options.mode in ('blend','personal','auto'):
            selected+=[e for e in candidates if e['id']!=active['id']][:2]
        if self.options.mode in ('personal','auto'):
            matching=[e for e in self.bank.entries if e['observation'].seq<seq and light_distance(e['observation'].light,self.current_light)<.25]
            if matching:
                upper=np.median([(e['observation'].rings[5,1]-e['observation'].rings[25,1])/e['observation'].native_width for e in matching])
                lower=np.median([(e['observation'].rings[35,1]-e['observation'].rings[15,1])/e['observation'].native_width for e in matching])
                self.fit_lips(target,upper,lower,width)
        layers=[]
        if self.photo_gpu is None:
            from .mouth_photo_gpu import PhotoGPU
            self.photo_gpu=PhotoGPU(self.worker.renderer.ctx)
        begin=time.perf_counter()
        self.photo_gpu.trim({e['id'] for e in self.bank.entries})
        for entry in selected:
            layer=self.photo_gpu.layer(entry,target,output.shape,self._gain(entry['observation']))
            if layer is not None:layers.append((entry,layer))
        if not layers or layers[0][0]['id']!=active['id']:
            self.reason='Mesh: invalid photo warp';self.counts['warp_rejections']+=1;self.episode_failed=not closed;return self.fallback(output,self.reason)
        low,high=layers[0][1]['low'],layers[0][1]['high'];x0,y0=low;x1,y1=high
        region=output[y0:y1,x0:x1];support=self.worker.patch.last_alpha[y0:y1,x0:x1]>=.98
        # Check feather-ring colour against the current generated material.
        first=layers[0][1];seam=(first['lip_alpha']>.1)&(first['lip_alpha']<.6)&support
        if seam.sum()>8 and np.mean(abs(first['lip'].astype('f4')[seam]-region.astype('f4')[seam]))>40:
            self.reason='Mesh: photo seam/light mismatch';self.counts['seam_rejections']+=1;self.episode_failed=not closed;return self.fallback(output,self.reason)
        lip=np.zeros_like(region,dtype='f4');alpha=np.zeros(region.shape[:2],'f4');used=[]
        for entry,layer in layers:
            if not np.array_equal(layer['low'],low) or not np.array_equal(layer['high'],high):continue
            weight=1/len(layers);a=layer['lip_alpha']*weight
            lip+=layer['lip'].astype('f4')*a[:,:,None];alpha+=a
            used.append(dict(id=entry['id'],source_ms=entry['observation'].source_ms,seq=entry['observation'].seq,lip_weight=weight,interior=entry['id']==active['id']))
        ratio=gap/max(active['observation'].descriptor['gap'],.001)
        aperture_fade=1. if closed else float(np.clip(min((ratio-.8)/.06,(1.25-ratio)/.06),0,1))
        opacity=self.photo_alpha*aperture_fade
        alpha*=support*opacity;lip*=support[:,:,None]*opacity
        painted=region.astype('f4')*(1-alpha[:,:,None])+lip
        self.inner_alpha=min(1.,self.inner_alpha+photo_dt/80) if not closed and self.interior_ready else 0.
        inner=first['inner_alpha']*support*self.inner_alpha*aperture_fade
        painted=painted*(1-inner[:,:,None])+first['interior']*inner[:,:,None]
        result=output.copy();result[y0:y1,x0:x1]=np.uint8(np.clip(np.rint(painted),0,255))
        for row in used:row['interior']=row['interior'] and bool(inner.any())
        self.bank.active={row['id'] for row in used};self.last_usage=used
        applied=bool(alpha.any() or inner.any())
        if not applied:return self.fallback(output,'Mesh: photo ramp starting')
        if not self.was_photo:self.counts['mesh_to_photo']+=1
        self.was_photo=True
        if not closed:self.episode_used=True
        self.counts['photo_frames']+=1;self.counts['photo_closed_frames' if closed else 'photo_open_frames']+=1
        if inner.any():self.counts['photographed_interior_frames']+=1
        self.reason='Photographed lips + single rigid interior · '+self.options.mode
        self.costs.append((time.perf_counter()-begin)*1000)
        if len(self.costs)>=15 and np.percentile(self.costs,95)>self.photo_budget_ms:
            self.cost_disabled=True;self.cost_latch_seq=int(seq);self.counts['cost_guard']+=1
        return result
    def report(self):
        return dict(options=self.options.report(),bank=self.bank.report(),coverage=self.coverage,reason=self.reason,
            usage=list(self.last_usage),counts=dict(self.counts),opening=dict(scale=self.scale,source_samples=len(self.source_range),driver_samples=len(self.driver_range)),
            palette={k:[round(float(c),1) for c in v[::-1]] for k,v in self.palette.items()},palette_weights=dict(self.palette_weights),colour_mix=self.material_mix,
            exterior_gain=self.exterior_gain.tolist(),
            photo_cost_guard=dict(latched=self.cost_disabled,source_seq=self.cost_latch_seq,budget_ms=self.photo_budget_ms),
            photo_cost_p95_ms=float(np.percentile(self.costs,95)) if self.costs else None,
            fault=self.failed,
            limitation='Photo appearance with translated rig timing; no phoneme-faithful dentition reconstruction')
    def fail(self,error):
        self.failed=type(error).__name__;self.counts['experiment_faults']+=1
        self.reason='Mesh: experiment disabled ('+self.failed+')';self.last_usage=[];self.bank.active.clear()
        self.generation+=1
        self.worker.renderer.appearance_palette={};self.worker.renderer.appearance_weights={};self.worker.renderer.appearance_mix=0.;self.worker.renderer.appearance_opening=1.
        self.worker.pose_cache=None
    def close(self):
        self.closed=True;self.generation+=1
        if self.photo_gpu is not None:self.photo_gpu.close();self.photo_gpu=None
        if self.future:self.future.cancel()
        self.pool.shutdown(wait=False,cancel_futures=True);self.bank.reset(self.identity);self.history_pending.clear()
