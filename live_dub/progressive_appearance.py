"""Opt-in, source-timed neutral texture refinement; geometry is never changed.

This deliberately conservative first experiment normalizes small global exposure
changes. It is not a full relighting model or a teeth/identity reconstruction.
"""
from collections import Counter,deque

import numpy as np


def to_linear(rgb):
    x=np.asarray(rgb,np.float32)/255
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def to_srgb(linear):
    x=np.clip(linear,0,1)
    return np.where(x<=.0031308,x*12.92,1.055*x**(1/2.4)-.055)*255


class NeutralMotionWindow:
    """Bounded source-time trend; derivative noise must not masquerade as motion."""
    def __init__(self):self.points=deque(maxlen=12)
    def clear(self):self.points.clear()
    def observe(self,points,source_ms,width):
        if self.points and (source_ms<=self.points[-1][0] or source_ms-self.points[-1][0]>150):self.clear()
        self.points.append((float(source_ms),np.asarray(points,np.float32).copy()))
        while len(self.points)>1 and source_ms-self.points[0][0]>300:self.points.popleft()
        if len(self.points)<3 or source_ms-self.points[0][0]<150:return float('inf')
        times=np.array([p[0] for p in self.points])/1000;times-=times.mean()
        values=np.stack([p[1] for p in self.points])
        slope=np.einsum('t,tij->ij',times,values)/max(float(times@times),1e-9)
        return float(np.percentile(np.linalg.norm(slope,axis=1),90)/max(width,1))


class ProgressiveAtlas:
    """Bounded per-texel statistics, fixed identity and strictly causal updates."""
    def __init__(self,baseline,anchors,identity_revision,*,learnable=None,dwell_ms=250,interval_ms=500):
        baseline=np.asarray(baseline,np.float32)
        anchors=np.asarray(anchors,bool)
        if baseline.ndim!=2 or baseline.shape[1]!=3 or anchors.shape!=(len(baseline),):
            raise ValueError('Invalid appearance arrays')
        if len(baseline)>2048**2 or len(baseline)<8 or anchors.sum()<4 or not np.isfinite(baseline).all():
            raise ValueError('Appearance requires bounded valid samples and skin anchors')
        self.identity_revision=identity_revision
        self.linear=to_linear(baseline);self.baseline=self.linear.copy()
        self.srgb=baseline.copy();self.baseline_srgb=baseline.copy()
        self.learnable=np.ones(len(baseline),bool) if learnable is None else np.asarray(learnable,bool).copy()
        if self.learnable.shape!=(len(baseline),):raise ValueError('Invalid learnable mask')
        self.anchors=anchors.copy() & self.learnable
        if self.anchors.sum()<4:raise ValueError('Insufficient calibrated skin anchors')
        self.count=np.zeros(len(baseline),np.uint16)
        self.dwell_ms=dwell_ms;self.interval_ms=interval_ms
        self.last_time=None;self.eligible_since=None;self.last_update=-1e9
        self.last_attempt=-1e9;self.admitted_time=None;self.observed_texels=0
        self.max_drift_srgb=0.;self.max_drift_linear=0.
        self.revision=0;self.stats=Counter();self.last_gain=np.ones(3,np.float32)
        self.last_changed_ids=np.empty(0,np.int32)
        self.drift_srgb=np.zeros(len(baseline),np.float32);self.drift_linear=np.zeros(len(baseline),np.float32)

    def admit(self,source_ms,*,identity_revision,source_quiet,
              gap,velocity,registration_p90,sharpness,expression_error):
        self.stats['observations']+=1;self.admitted_time=None
        def reject(reason):
            self.stats[reason]+=1
            return False
        if identity_revision!=self.identity_revision:
            self.eligible_since=None
            return reject('identity_mismatch')
        if not np.isfinite(source_ms):raise ValueError('Non-finite source timestamp')
        if self.last_time is not None and source_ms<=self.last_time:return reject('noncausal_or_repeated')
        if self.last_time is not None and source_ms-self.last_time>150:self.eligible_since=None
        self.last_time=source_ms
        measures=np.asarray([gap,velocity,registration_p90,sharpness,expression_error],float)
        reason=None
        if source_quiet is not True:reason='source_speech_or_unknown'
        elif not np.isfinite(measures).all():reason='incomplete_motion_evidence'
        elif gap>=.06:reason='mouth_open'
        elif velocity>=.20:reason='motion_gate'
        elif registration_p90>=3:reason='registration_gate'
        elif sharpness<20:reason='blur_gate'
        elif expression_error>=.04:reason='nonneutral_expression'
        if reason:
            self.eligible_since=None
            return reject(reason)
        if self.eligible_since is None:self.eligible_since=source_ms
        if source_ms-self.eligible_since<self.dwell_ms:return reject('closure_dwell')
        if source_ms-self.last_attempt<self.interval_ms:return reject('rate_limited')
        self.last_attempt=source_ms;self.admitted_time=source_ms
        return True

    def update(self,samples,valid,source_ms,*,identity_revision,source_quiet,
               gap,velocity,registration_p90,sharpness,expression_error):
        if self.admitted_time!=source_ms and not self.admit(source_ms,identity_revision=identity_revision,
            source_quiet=source_quiet,gap=gap,velocity=velocity,registration_p90=registration_p90,
            sharpness=sharpness,expression_error=expression_error):return None
        self.admitted_time=None
        def reject(reason):
            self.stats[reason]+=1
            return None
        observed=np.asarray(samples,np.float32);valid=np.asarray(valid,bool)
        if observed.shape!=self.linear.shape or valid.shape!=self.count.shape:raise ValueError('Appearance sample dimensions changed')
        valid=valid & self.learnable & np.isfinite(observed).all(1) & (observed>8).all(1) & (observed<247).all(1)
        anchors=self.anchors & valid
        self.stats['last_valid_skin_anchors']=int(anchors.sum())
        self.stats['skin_anchor_count']=int(self.anchors.sum())
        if anchors.sum()<max(4,int(self.anchors.sum()*.50)):return reject('insufficient_skin_anchors')
        active=np.flatnonzero(valid)
        observed=to_linear(observed[active])
        anchor_local=self.anchors[active]
        ratio=observed[anchor_local]/np.maximum(self.baseline[active[anchor_local]],.015)
        gain=np.median(ratio,axis=0)
        if (gain<.75).any() or (gain>1.33).any():return reject('exposure_jump')
        spread=np.median(np.max(abs(ratio-gain),axis=1))
        if spread>.20:return reject('incoherent_skin_colour')
        normalized=observed/np.maximum(gain,.01)
        delta=normalized-self.linear[active]
        good=(np.max(abs(delta),axis=1)<.10)&(np.max(abs(normalized-self.baseline[active]),axis=1)<.10)
        if len(active)<4 or good.sum()<len(active)*.60:return reject('sample_outliers')
        ids=active[good];delta=delta[good]
        rate=np.maximum(.035,1/(self.count[ids].astype('f4')+9))
        candidate=np.clip(self.linear[ids]+delta*rate[:,None],self.baseline[ids]-.035,self.baseline[ids]+.035)
        previous=self.srgb[ids];initial=self.baseline_srgb[ids]
        bounded=np.clip(to_srgb(candidate),previous-2,previous+2)
        bounded=np.clip(bounded,initial-12,initial+12)
        changed=np.max(abs(bounded-previous),axis=1)>.01
        if not changed.any():return reject('no_material_change')
        changed_ids=ids[changed];colours=bounded[changed]
        self.linear[changed_ids]=to_linear(colours);self.srgb[changed_ids]=colours
        self.last_changed_ids=changed_ids
        self.count[ids]=np.minimum(self.count[ids].astype('u4')+1,65535)
        self.last_update=source_ms;self.revision+=1;self.last_gain=gain
        self.observed_texels=int(np.count_nonzero(self.count))
        self.drift_srgb[changed_ids]=np.max(abs(colours-self.baseline_srgb[changed_ids]),axis=1)
        self.drift_linear[changed_ids]=np.max(abs(self.linear[changed_ids]-self.baseline[changed_ids]),axis=1)
        self.max_drift_srgb=float(self.drift_srgb.max());self.max_drift_linear=float(self.drift_linear.max())
        self.stats['accepted_updates']+=1;self.stats['texel_updates']+=len(changed_ids)
        return self.srgb

    def report(self):
        return dict(revision=self.revision,identity_revision=self.identity_revision,
                    observed_texels=self.observed_texels,gain=self.last_gain.tolist(),
                    max_drift_srgb=self.max_drift_srgb,max_drift_linear=self.max_drift_linear,
                    counters=dict(self.stats))
