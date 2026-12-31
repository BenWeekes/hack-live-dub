"""Quiet, closed-mouth sample selection for an explicit offline calibration trial."""
import numpy as np


def quiet_neutral_samples(points, pcm16, *, fps=30, sample_rate=16000,
                          before_frame=540, count=8, stable_ms=250, quiet_rms=160, return_report=False):
    """Select only earlier evidence; never inspect the comparison's held-out frames.

    A quiet audio window and consecutive visual closure reject speech snapshots.
    Uniform candidate quantiles avoid choosing samples for their held-out appearance.
    This is prewarmed offline selection, not a live identity-refresh policy.
    """
    points=np.asarray(points)
    audio=np.asarray(pcm16)
    if (points.ndim!=3 or points.shape[1:]!=(468,2) or audio.ndim!=1
            or not np.isfinite([fps,sample_rate,stable_ms,quiet_rms]).all()
            or not 1<=fps<=120 or sample_rate<1000 or stable_ms<=0 or quiet_rms<=0
            or type(before_frame) is not int or not 0<before_frame<=len(points)
            or type(count) is not int or count<8):
        raise ValueError('Invalid bounded neutral selection input')
    needed=round(before_frame*sample_rate/fps)
    if len(audio)<needed:raise ValueError('Missing earlier source audio')
    audio=audio[:needed].astype('f8')
    if not np.isfinite(audio).all():raise ValueError('Non-finite earlier source audio')
    energy=np.r_[0.,np.cumsum(audio*audio)];window=round(stable_ms*sample_rate/1000)
    candidates=[];start=None
    for i in range(before_frame):
        p=points[i];end=round(i*sample_rate/fps);begin=end-window
        valid=np.isfinite(p).all() and begin>=0 and end>begin
        if valid:
            width=float(np.linalg.norm(p[61]-p[291]));eye=p[263]-p[33]
            nose=float((p[1]-p[33])@eye/max(float(eye@eye),1.))
            gap=float(np.linalg.norm(p[13]-p[14])/max(width,1.))
            quiet=np.sqrt(max(0.,(energy[end]-energy[begin])/(end-begin)))<quiet_rms
            valid=width>=30 and gap<.045 and .3<nose<.7 and quiet
        if valid:
            if start is None:start=i
            if (i-start)*1000/fps>=stable_ms:candidates.append(i)
        else:start=None
    if len(candidates)<count:raise ValueError('Too few stable quiet neutral observations')
    selected=[candidates[j] for j in np.rint(np.linspace(0,len(candidates)-1,count)).astype(int)]
    if len(set(selected))!=count:raise ValueError('Neutral observations must be distinct')
    if return_report:
        return dict(frames=selected,candidate_count=len(candidates),first_candidate=candidates[0],last_candidate=candidates[-1],sample_span_ms=(selected[-1]-selected[0])*1000/fps,minimum_sample_spacing_ms=min(np.diff(selected))*1000/fps)
    return selected


def extend_capture_edges(texture, counts, skin_mask, radius=32):
    """Extend captured colour within each allowed skin UV island, never evidence.

    The caller supplies an explicit neutral-render skin mask excluding the mouth
    core. Donors and destinations belong to the same mask component.
    """
    import cv2
    texture=np.asarray(texture);counts=np.asarray(counts);skin_mask=np.asarray(skin_mask)
    if (texture.ndim!=3 or texture.shape[2]!=3 or max(texture.shape[:2])>2048
            or counts.shape!=texture.shape[:2] or skin_mask.shape!=counts.shape
            or not np.issubdtype(counts.dtype,np.integer) or (counts<0).any()
            or not np.isfinite(texture).all() or not np.isfinite(skin_mask).all()
            or not np.isfinite(radius) or not 0<radius<=64):
        raise ValueError('Invalid bounded atlas edge extension')
    known=counts>0;allowed=skin_mask.astype(bool)
    if not (known&allowed).any():raise ValueError('No captured skin colours to extend')
    total,components=cv2.connectedComponents(allowed.astype('u1'),connectivity=8)
    result=texture.copy();filled=0;used=0
    for component in range(1,total):
        part=components==component;donors=known&part
        if not donors.any():continue
        x,y,w,h=cv2.boundingRect(part.astype('u1'));area=np.s_[y:y+h,x:x+w]
        local_known=donors[area]
        distance,labels=cv2.distanceTransformWithLabels((~local_known).astype('u1'),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
        colours=np.zeros((int(labels.max())+1,3),texture.dtype);colours[labels[local_known]]=texture[area][local_known]
        fill=part[area]&~local_known&(distance<=radius)
        result[area][fill]=colours[labels[fill]];filled+=int(fill.sum());used+=bool(fill.any())
    return result,dict(filled_texels=filled,radius_texels=radius,observed_texels=int(known.sum()),skin_components=total-1,extended_components=used,extrapolated_not_observed=True)
