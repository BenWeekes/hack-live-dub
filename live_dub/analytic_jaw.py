"""Opt-in analytic inverse of the passive compositor's central jaw displacement.

The existing path rasterizes sparse controls. This path uses the same head-frame
vertical direction and central chin target, with an explicit smooth neck taper.
The monotonic transform is inverted directly above the chin, and by bounded
Newton iteration below it. No triangle raster or learned-person asset is needed.
"""
import cv2
import numpy as np

LIPS=[61,40,37,0,267,270,291,321,314,17,84,91,78,82,13,312,308,317,14,87]


def influence(y,height,extent):
    t=np.clip((y-height)/extent,0,1)
    return np.clip(y/height,0,1)*(1-t*t*(3-2*t))


def inverse_y(y,displacement,height,extent):
    """Invert y_out=y_source+D*f(y_source), with a positive analytic Jacobian."""
    split=height+displacement
    source=y/(1+displacement/height)
    lower=(y>split)&(y<height+extent)
    estimate=np.clip(y-displacement,height,height+extent)
    for _ in range(5):
        t=np.clip((estimate-height)/extent,0,1)
        f=1-t*t*(3-2*t)
        derivative=1+displacement*(-6*t+6*t*t)/extent
        estimate=np.clip(estimate-(estimate+displacement*f-y)/np.maximum(derivative,.25),height,height+extent)
    source=np.where(lower,estimate,source)
    active=(y>0)&(y<height+extent)
    source=np.where(active,source,y)
    residual=abs(source+displacement*influence(source,height,extent)-y)
    return source,residual


def correct_jaw(frame,landmarks,vertical,mouth_width,chin_delta,support=None):
    h,w=frame.shape[:2]
    if support is not None:
        if support.shape!=(h,w):raise ValueError('Jaw support dimensions differ from frame')
        support.fill(0)
    mask=np.zeros((h,w),np.uint8)
    if not np.isfinite(landmarks).all():
        return frame,dict(jaw_corrected=False,jaw_reason='invalid_analytic_geometry'),mask
    cv2.fillConvexPoly(mask,cv2.convexHull(np.rint(landmarks[LIPS]).astype(np.int32)),255)
    margin=max(2,round(mouth_width*.025))
    mask=cv2.dilate(mask,np.ones((2*margin+1,2*margin+1),np.uint8))
    vertical=np.asarray(vertical,np.float64)
    origin=landmarks[2].astype(np.float64)
    height=float((landmarks[152]-origin)@vertical)
    if not np.isfinite([*vertical,mouth_width,chin_delta,height]).all() or height<=1 or mouth_width<1 or abs(np.linalg.norm(vertical)-1)>.01:
        return frame,dict(jaw_corrected=False,jaw_reason='invalid_analytic_geometry'),mask
    extent=max(mouth_width*.75,abs(chin_delta)*2.5,2)
    minimum=min(1.,1+min(chin_delta,0)/height,1-max(chin_delta,0)*1.5/extent)
    maximum=max(1.,1+max(chin_delta,0)/height,1-min(chin_delta,0)*1.5/extent)
    if minimum<.25 or maximum>4 or abs(chin_delta)>mouth_width*.35:
        return frame,dict(jaw_corrected=False,jaw_reason='analytic_motion_bounds'),mask
    if abs(chin_delta)<.05:
        return frame,dict(jaw_corrected=True,jaw_max_displacement_px=abs(chin_delta),jaw_min_jacobian=minimum,analytic_jaw=True),mask
    horizontal=np.array([vertical[1],-vertical[0]])
    centre_x=float((landmarks[152]-origin)@horizontal)
    corners=np.array([[centre_x-mouth_width,0],[centre_x+mouth_width,0],
                      [centre_x-mouth_width,height+extent],[centre_x+mouth_width,height+extent]])
    pixels=origin+corners[:,0,None]*horizontal+corners[:,1,None]*vertical
    low=np.floor(pixels.min(0)).astype(int);high=np.ceil(pixels.max(0)).astype(int)+1
    if (low<0).any() or (high>[w,h]).any():
        return frame,dict(jaw_corrected=False,jaw_reason='frame_edge'),mask
    yy,xx=np.mgrid[low[1]:high[1],low[0]:high[0]]
    dx,dy=xx-origin[0],yy-origin[1]
    x=dx*horizontal[0]+dy*horizontal[1]-centre_x
    y=dx*vertical[0]+dy*vertical[1]
    displacement=chin_delta*np.clip(1-(x/mouth_width)**2,0,1)
    source_y,residual=inverse_y(y,displacement,height,extent)
    if residual.max()>.05:
        return frame,dict(jaw_corrected=False,jaw_reason='analytic_inverse_residual'),mask
    offset=source_y-y
    mx=(xx+offset*vertical[0]).astype('f4');my=(yy+offset*vertical[1]).astype('f4')
    out=frame.copy();region=np.s_[low[1]:high[1],low[0]:high[0]]
    out[region]=cv2.remap(frame,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    if support is not None:
        # INTER_LINEAR quantizes remap positions to 1/32px. Preserve every
        # potentially changed pixel without a full-frame RGB comparison.
        support[region]=((abs(mx-xx)>=1/64)|(abs(my-yy)>=1/64)).astype('f4')
    mask[region]=cv2.remap(mask,mx,my,cv2.INTER_LINEAR)
    mask=cv2.dilate(mask,np.ones((3,3),np.uint8))
    return out,dict(jaw_corrected=True,jaw_max_displacement_px=abs(chin_delta),
                   jaw_min_jacobian=minimum,analytic_jaw=True,analytic_inverse_error_px=float(residual.max())),mask
