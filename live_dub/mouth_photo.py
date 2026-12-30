"""One final 2D photo placement: rigid interior, separately warped lip ring."""
import cv2
import numpy as np
from .mouth_evidence import polygon
from .mouth_material import linear,display

RING_TRIANGLES=np.array([ids for ring in range(3) for i in range(20)
    for ids in ((ring*20+i,(ring+1)*20+i,ring*20+(i+1)%20),
                (ring*20+(i+1)%20,(ring+1)*20+i,(ring+1)*20+(i+1)%20))],np.int32)


def ring_points(rings):
    inner,outer=np.asarray(rings[:20]),np.asarray(rings[20:])
    center=(inner[5]+inner[15])/2;size=np.linalg.norm(outer[0]-outer[10])
    direction=outer-center;direction/=np.maximum(np.linalg.norm(direction,axis=1)[:,None],.001)
    return np.vstack((inner,outer,outer+direction*size*.08,outer+direction*size*.20))


def ring_triangles(source,target):
    s=np.asarray(source)[RING_TRIANGLES];t=np.asarray(target)[RING_TRIANGLES]
    def cross(p):
        a=p[:,1]-p[:,0];b=p[:,2]-p[:,0]
        return a[:,0]*b[:,1]-a[:,1]*b[:,0]
    sa,ta=cross(s),cross(t);areas=abs(ta)
    edge=np.maximum(np.max(np.sum((t-np.roll(t,1,axis=1))**2,axis=2),axis=1),.001)
    valid=np.isfinite(sa+ta)&(sa*ta>0)&(abs(sa)>=.01)&(areas/edge>=.002)
    total=areas.sum()
    return RING_TRIANGLES[valid].tolist() if total>1 and areas[~valid].sum()/total<.025 else []


def photo_layer(entry,target,frame_shape,lighting=None):
    """Native crop -> final frame ROI, with a uniform similarity for dentition.

    Never use a deforming triangle fan inside the mouth. No source geometry
    replaces target articulation. Invalid/support pixels retain the existing mesh.
    """
    o=entry['observation'];source=ring_points(o.rings);dest=ring_points(target)
    low=np.maximum(np.floor(dest.min(0)).astype(int)-1,0)
    high=np.minimum(np.ceil(dest.max(0)).astype(int)+2,frame_shape[1::-1])
    if (high<=low).any():return None
    width,height=map(int,high-low);local=dest-low
    if width*height>256*256:return None
    triangles=ring_triangles(source,local)
    if not triangles:return None
    if (source<0).any() or (source>=o.image.shape[1::-1]).any():return None
    maps=np.full((height,width,2),-1,np.float32);alpha=np.zeros((height,width),np.float32)
    vertex_alpha=np.r_[np.ones(60),np.zeros(20)].astype('f4')
    # Each small triangle writes an inverse map. The source crop is sampled once.
    for ids in triangles:
        ids=list(ids);s=source[ids].astype('f4');t=local[ids].astype('f4')
        x,y,w,h=cv2.boundingRect(t);x0,y0=max(0,x),max(0,y);x1,y1=min(width,x+w),min(height,y+h)
        if x1<=x0 or y1<=y0:continue
        yy,xx=np.mgrid[y0:y1,x0:x1].astype('f4');q=np.stack((xx,yy),axis=-1)
        transform=cv2.getAffineTransform(t,s);mapped=cv2.transform(q,transform)
        mask=polygon((y1-y0,x1-x0),t-[x0,y0])
        bary=cv2.getAffineTransform(t,np.array([[0,0],[1,0],[0,1]],'f4'))
        uv=cv2.transform(q,bary);weights=np.stack((1-uv.sum(2),uv[:,:,0],uv[:,:,1]),2)
        a=np.clip(weights@vertex_alpha[ids],0,1)
        maps[y0:y1,x0:x1][mask]=mapped[mask];alpha[y0:y1,x0:x1][mask]=a[mask]
    lips=cv2.remap(o.image,maps[:,:,0],maps[:,:,1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
    # The interior gets translation/rotation/uniform width scale only, then target clipping.
    sa=o.rings[30]-o.rings[20];ta=target[30]-target[20]
    den=max(float(sa@sa),.01);a=float(sa@ta/den);b=float((sa[0]*ta[1]-sa[1]*ta[0])/den)
    rotation=np.array([[a,-b],[b,a]],np.float32)
    center_s=(o.rings[5]+o.rings[15])/2;center_t=(target[5]+target[15])/2-low
    affine=np.column_stack((rotation,center_t-rotation@center_s)).astype('f4')
    interior=cv2.warpAffine(o.image,affine,(width,height),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
    inner=polygon((height,width),local[:20]);outer=polygon((height,width),local[20:40])
    inv=cv2.invertAffineTransform(affine)
    sample=cv2.transform(local[:20][None].astype('f4'),inv)[0]
    if (sample<0).any() or (sample>=o.image.shape[1::-1]).any():return None
    alpha[inner]=0
    inner_alpha=np.clip(cv2.distanceTransform(inner.astype('u1'),cv2.DIST_L2,3),0,1)
    if lighting is not None:
        gain=np.asarray(lighting,np.float32).clip(.85,1.15)
        lips=np.uint8(np.clip(display(linear(lips)*gain),0,255))
        interior=np.uint8(np.clip(display(linear(interior)*gain),0,255))
    return dict(low=low,high=high,lip=lips,lip_alpha=np.minimum(alpha,1-inner_alpha),
                interior=interior,inner_alpha=inner_alpha,outer=outer)
