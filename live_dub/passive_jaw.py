"""Opt-in CPU lower-face flow, following the original jaw-warp design.

Rasterize source-minus-generated control displacements on the target lower face,
softly extend them into the neck, and backward sample the source. This frontal
2D approximation is separate from the original calibrated Triton mesh rasterizer.
"""
import cv2
import numpy as np

# No inner lip pixels supply the generated pose. Mouth pixels are covered later.
CONTROLS = np.array([234,93,132,58,172,136,150,149,176,148,152,
                     377,400,378,379,365,397,288,361,323,454,50,280,98,2,327])


def correct_jaw(frame, source, target):
    """Return frame, diagnostics and warped mouth mask; target follows French rig motion."""
    h,w = frame.shape[:2]
    lip_ids=[61,40,37,0,267,270,291,321,314,17,84,91,78,82,13,312,308,317,14,87]
    mouth_mask=np.zeros((h,w),np.uint8)
    cv2.fillConvexPoly(mouth_mask,cv2.convexHull(np.rint(source[lip_ids]).astype(np.int32)),255)
    margin=max(2,round(float(np.linalg.norm(source[61]-source[291]))*.025))
    mouth_mask=cv2.dilate(mouth_mask,np.ones((2*margin+1,2*margin+1),np.uint8))
    a,b = source[CONTROLS].astype('f4'),target[CONTROLS].astype('f4')
    span = np.ptp(b,axis=0)
    motion = a-b
    maximum = float(np.linalg.norm(motion,axis=1).max())
    # Large motion indicates a bad registration; never apply an unbounded flow.
    if not np.isfinite(motion).all() or maximum > max(span[0]*.25,1):
        return frame,dict(jaw_corrected=False,jaw_reason='motion_out_of_bounds'),mouth_mask
    if maximum < .05:
        return frame,dict(jaw_corrected=True,jaw_max_displacement_px=maximum),mouth_mask
    low=np.floor(b.min(0)-span*.3).astype(int)
    high=np.ceil(b.max(0)+span*.3).astype(int)
    if (low < 0).any() or (high > [w,h]).any() or (a < 0).any() or (a >= [w,h]).any():
        return frame,dict(jaw_corrected=False,jaw_reason='frame_edge'),mouth_mask
    size=high-low
    if (size < 2).any():
        return frame,dict(jaw_corrected=False,jaw_reason='empty_region'),mouth_mask
    grid=96
    scale=(grid-1)/size
    points=(b-low)*scale
    subdiv=cv2.Subdiv2D((0,0,grid,grid))
    lookup={}
    for i,p in enumerate(points):
        key=tuple(p)
        if key not in lookup:
            subdiv.insert(key);lookup[key]=i
    field=np.zeros((grid,grid,2),np.float32)
    coverage=np.zeros((grid,grid),np.float32)
    for triangle in subdiv.getTriangleList().reshape(-1,3,2):
        ids=np.array([np.argmin(((points-p)**2).sum(1)) for p in triangle])
        if np.max(np.linalg.norm(points[ids]-triangle,axis=1)) > .01:
            continue
        x,y,rw,rh=cv2.boundingRect(triangle)
        x,y=max(x,0),max(y,0)
        rw,rh=min(rw,grid-x),min(rh,grid-y)
        if rw<=0 or rh<=0:continue
        yy,xx=np.mgrid[y:y+rh,x:x+rw]
        basis=np.column_stack((triangle,np.ones(3)))
        if abs(np.linalg.det(basis)) < 1e-5:continue
        weights=np.dstack((xx,yy,np.ones_like(xx)))@np.linalg.inv(basis)
        mask=(weights>=-1e-5).all(2)
        roi=np.s_[y:y+rh,x:x+rw]
        field[roi][mask]=(weights@motion[ids])[mask]
        coverage[roi][mask]=1
    # Nearest supported values extend continuously from the hull, then fade
    # smoothly into the neck. Unlike a normalized blur, this retains edge flow.
    distance,labels=cv2.distanceTransformWithLabels((coverage==0).astype('u1'),
        cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    supported=field[coverage>0]
    if not len(supported):
        return frame,dict(jaw_corrected=False,jaw_reason='empty_raster'),mouth_mask
    nearest=supported[np.maximum(labels-1,0)]
    t=np.clip(distance/12,0,1)
    fade=1-t*t*(3-2*t)
    field=np.where(coverage[:,:,None]>0,field,nearest*fade[:,:,None])
    field[[0,-1]]=0;field[:,[0,-1]]=0
    # Reject inverse maps that fold or nearly collapse the neck/face. Derivatives
    # are in destination-pixel units, accounting for the raster scale.
    dx0=(field[:-1,1:]-field[:-1,:-1])*scale[0]
    dx1=(field[1:,1:]-field[1:,:-1])*scale[0]
    dy0=(field[1:,:-1]-field[:-1,:-1])*scale[1]
    dy1=(field[1:,1:]-field[:-1,1:])*scale[1]
    # Check all four bilinear-cell corners; central differences can cancel a
    # one-cell reversal. Bound both contraction and excessive expansion.
    determinants=[(1+dx[:,:,0])*(1+dy[:,:,1])-dx[:,:,1]*dy[:,:,0]
                  for dx in [dx0,dx1] for dy in [dy0,dy1]]
    minimum=min(float(j.min()) for j in determinants)
    maximum_jacobian=max(float(j.max()) for j in determinants)
    if minimum < .25 or maximum_jacobian > 4:
        return frame,dict(jaw_corrected=False,jaw_reason='flow_fold',jaw_min_jacobian=minimum),mouth_mask
    yy,xx=np.mgrid[low[1]:high[1],low[0]:high[0]]
    mapx=((xx-low[0])*scale[0]).astype('f4')
    mapy=((yy-low[1])*scale[1]).astype('f4')
    field=cv2.remap(field,mapx,mapy,cv2.INTER_LINEAR)
    warped=cv2.remap(frame,(xx+field[:,:,0]).astype('f4'),(yy+field[:,:,1]).astype('f4'),
                     cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    out=frame.copy();out[low[1]:high[1],low[0]:high[0]]=warped
    mouth_mask[low[1]:high[1],low[0]:high[0]]=cv2.remap(mouth_mask,
        (xx+field[:,:,0]).astype('f4'),(yy+field[:,:,1]).astype('f4'),cv2.INTER_LINEAR)
    mouth_mask=cv2.dilate(mouth_mask,np.ones((3,3),np.uint8))
    return out,dict(jaw_corrected=True,jaw_max_displacement_px=maximum,jaw_min_jacobian=minimum),mouth_mask
