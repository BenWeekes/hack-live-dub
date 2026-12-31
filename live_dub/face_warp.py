"""Neutral identity registration of generated mesh pixels, not live mouth motion."""
import cv2
import numpy as np

from .face_reference import LandmarkMap


LOWER_FACE = [234,93,132,58,172,136,150,149,176,148,152,377,400,378,379,365,397,288,361,323,454]


def neck_controls(points):
    """Three neutral upper-neck controls keep the blend boundary below the chin."""
    points=np.asarray(points,np.float32)
    width=np.linalg.norm(points[61]-points[291])
    horizontal=points[263]-points[33]
    vertical=np.array([-horizontal[1],horizontal[0]])/max(np.linalg.norm(horizontal),1e-6)
    if np.dot(points[152]-points[168],vertical)<0:vertical=-vertical
    neck=points[[150,152,379]]+width*np.array([.45,.55,.45])[:,None]*vertical
    return np.vstack((points,neck)).astype('f4')


def lower_outline(points):
    extended=neck_controls(points)
    return extended[[234,93,132,58,172,136,468,469,470,365,397,288,361,323,454]]


def current_lower_support(points, frame_shape):
    """Inward-feathered current cheek/jaw/upper-neck boundary for an opt-in trial.

    Source lips never move generated landmarks. This mask only limits where the
    calibrated material may paint; ordinary opaque-mouth guards still decide use.
    """
    points=np.asarray(points,np.float32)
    if points.shape!=(468,2) or not np.isfinite(points).all():
        raise ValueError('Current boundary needs finite face landmarks')
    h,w=frame_shape[:2]
    mask=np.zeros((h,w),np.uint8)
    cv2.fillPoly(mask,[np.rint(lower_outline(points)).astype(np.int32)],1)
    distance=cv2.distanceTransform(cv2.copyMakeBorder(mask,1,1,1,1,cv2.BORDER_CONSTANT,value=0),cv2.DIST_L2,5)[1:-1,1:-1]
    feather=max(3.,float(np.linalg.norm(points[61]-points[291]))*.04)
    inset=max(2.,float(np.linalg.norm(points[61]-points[291]))*.025)
    return np.clip((distance-inset)/feather,0,1).astype('f4')


def warp_mask(mask, transform, width, height):
    """Warp only the transformed patch rectangle, preserving zero alpha elsewhere."""
    mh,mw=mask.shape
    corners=np.array([[[0.,0.],[mw,0.],[mw,mh],[0.,mh]]],np.float32)
    projected=cv2.transform(corners,transform)[0]
    low=np.maximum(np.floor(projected.min(0)).astype(int)-2,0)
    high=np.minimum(np.ceil(projected.max(0)).astype(int)+3,[width,height])
    out=np.zeros((height,width),np.float32)
    if (high<=low).any():return out
    local=transform.copy();local[:,2]-=low
    x,y=low;rw,rh=high-low
    out[y:y+rh,x:x+rw]=cv2.warpAffine(mask,local,(int(rw),int(rh)))
    return out


class ReferenceDomain:
    """Immutable reference-only mapping, shared by all captured shape updates."""

    def __init__(self, reference, lower_face=False):
        self.reference = np.array(reference, copy=True)
        self.reference.setflags(write=False)
        width = np.linalg.norm(reference[61]-reference[291])
        centre = (reference[0]+reference[17])/2
        low = np.maximum(np.floor(centre-width*1.3), 0).astype(int)
        high = np.minimum(np.ceil(centre+width*1.3), 512).astype(int)
        if lower_face:
            extended=neck_controls(reference)
            low = np.maximum(np.floor(extended.min(0)-8), 0).astype(int)
            high = np.minimum(np.ceil(extended.max(0)+8), 512).astype(int)
        self.origin = low
        self.origin.setflags(write=False)
        ry, rx = np.mgrid[low[1]:high[1], low[0]:high[0]]
        self.shape = rx.shape
        self.mapping = LandmarkMap(neck_controls(self.reference) if lower_face else self.reference, np.column_stack((rx.ravel(), ry.ravel())))
        for array in [self.mapping.points, self.mapping.ids, self.mapping.weights, self.mapping.valid]:
            array.setflags(write=False)


class IdentityPatch:
    def __init__(self, reference, shape, domain=None, compact=False, localized=False, direct=False, adaptive_mask=False, lower_face=False):
        if adaptive_mask and not (localized and direct):
            raise ValueError("Adaptive mouth mask requires localized direct sampling")
        self.lower_face = lower_face
        self.adaptive_mask=adaptive_mask
        width = np.linalg.norm(shape[61]-shape[291])
        centre = (shape[0]+shape[17])/2
        centre[1] += width*.08
        self.centre, self.width = centre, width
        self.compact = compact
        lower = np.floor(centre-[width*1.08, width*1.03]).astype(int)
        upper = np.ceil(centre+[width*1.08, width*1.03]).astype(int)
        if lower_face:
            outline = lower_outline(shape)
            lower = np.floor(outline.min(0)-8).astype(int)
            upper = np.ceil(outline.max(0)+8).astype(int)
        lower = np.maximum(lower, 0)
        upper = np.minimum(upper, 512)
        self.x0, self.y0 = lower
        self.x1, self.y1 = upper
        yy, xx = np.mgrid[self.y0:self.y1, self.x0:self.x1]
        queries = np.column_stack((xx.ravel(), yy.ravel()))
        mapping = LandmarkMap(neck_controls(shape) if lower_face else shape, queries)
        source = mapping.apply(neck_controls(reference) if lower_face else reference).reshape(*xx.shape, 2).astype('f4')
        self.mapx, self.mapy = source[:, :, 0], source[:, :, 1]
        radius = np.sqrt(((xx-centre[0])/(width*1.05))**2+((yy-centre[1])/(width*(.80 if compact else 1.00)))**2)
        self.localized = localized
        self.direct = direct
        self.alpha = np.clip((1-radius)/(.15 if compact else .20), 0, 1).astype('f4')
        if lower_face:
            # Keep the chin opaque; blend on captured upper-neck skin below it.
            mask = np.zeros(xx.shape, np.uint8)
            cv2.fillConvexPoly(mask, cv2.convexHull(np.rint(outline-lower).astype(np.int32)), 1)
            distance = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
            horizontal=shape[263]-shape[33]
            vertical=np.array([-horizontal[1],horizontal[0]])/max(np.linalg.norm(horizontal),1e-6)
            if np.dot(shape[152]-shape[168],vertical)<0:vertical=-vertical
            below=(xx-shape[152,0])*vertical[0]+(yy-shape[152,1])*vertical[1]
            neck_blend=np.clip((below+width*.1)/(width*.35),0,1)
            feather=np.maximum(3.,width*(.08+.06*neck_blend))
            self.alpha = np.clip(distance/feather, 0, 1).astype('f4')
        self.alpha *= mapping.valid.reshape(xx.shape)
        self.mapping_support=mapping.valid.reshape(xx.shape).astype("f4") if adaptive_mask else self.alpha
        if adaptive_mask:
            # Feather inward at every invalid cell and the patch rectangle.
            padded=cv2.copyMakeBorder(self.mapping_support.astype('u1'),1,1,1,1,cv2.BORDER_CONSTANT,value=0)
            distance=cv2.distanceTransform(padded,cv2.DIST_L2,5)[1:-1,1:-1]
            self.support_alpha=np.clip(distance/max(3.,width*.08),0,1).astype('f4')
            if lower_face:self.support_alpha=np.minimum(self.support_alpha,self.alpha)
        if direct:
            if adaptive_mask:
                self.weighted_mapx=np.where(self.mapping_support>0,self.mapx,0).astype('f4')
                self.weighted_mapy=np.where(self.mapping_support>0,self.mapy,0).astype('f4')
            else:
                self.weighted_mapx=self.mapx*self.alpha
                self.weighted_mapy=self.mapy*self.alpha
        domain = ReferenceDomain(reference,lower_face=lower_face) if domain is None else domain
        if not np.array_equal(reference, domain.reference):
            raise ValueError('Cached reference domain belongs to another mesh reference')
        self.ref_origin = domain.origin
        forward = domain.mapping
        self.forward = forward.apply(neck_controls(shape) if lower_face else shape).reshape(*domain.shape, 2).astype('f4')
        self.forward[~forward.valid.reshape(domain.shape)] = -1
        self.forward_valid = forward.valid.reshape(domain.shape).astype('f4')

    def generated_coverage(self, reference_points):
        points = (np.asarray(reference_points)-self.ref_origin).astype('f4')
        target = cv2.remap(self.forward, points[:, 0, None], points[:, 1, None],
                           cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(-1, -1))[:, 0]
        valid = cv2.remap(self.forward_valid, points[:, 0, None], points[:, 1, None], cv2.INTER_LINEAR)[:, 0] >= .999
        target[~valid] = -1000
        target -= [self.x0, self.y0]
        alpha = cv2.remap(self.support_alpha if getattr(self,"adaptive_mask",False) else self.alpha, target[:, 0, None], target[:, 1, None], cv2.INTER_LINEAR)
        return float(alpha.min())

    def frame_points(self, reference_points, transform):
        points = (np.asarray(reference_points)-self.ref_origin).astype('f4')
        mapped = cv2.remap(self.forward,points[:,0,None],points[:,1,None],cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_CONSTANT,borderValue=(-1000,-1000))[:,0]
        valid=cv2.remap(self.forward_valid,points[:,0,None],points[:,1,None],cv2.INTER_LINEAR)[:,0]>=.999
        mapped[~valid]=-1000
        return cv2.transform(mapped[None],transform)[0]

    def composite(self, frame, generated, transform, source_landmarks, source_mask=None, generated_points=None, boundary_landmarks=None):
        self.last_alpha=None
        if getattr(self,'adaptive_mask',False) and (source_mask is None or generated_points is None):
            raise ValueError('Adaptive mouth mask needs both source mask and generated contour')
        if getattr(self,'direct',False) and frame.dtype!=np.uint8:
            raise ValueError('Direct mouth sampling requires uint8 video')
        patch = None if getattr(self,'direct',False) else cv2.remap(generated, self.mapx, self.mapy, cv2.INTER_LINEAR)
        local_to_frame = transform.copy()
        local_to_frame[:, 2] += transform[:, :2] @ [self.x0, self.y0]
        h, w = frame.shape[:2]
        mask=self.support_alpha if getattr(self,'adaptive_mask',False) else self.alpha
        if getattr(self,'lower_face',False):
            original_alpha=warp_mask(mask,local_to_frame,w,h)
        else:
            original_alpha=cv2.warpAffine(mask,local_to_frame,(w,h))
        alpha=original_alpha
        if boundary_landmarks is not None:
            if not (getattr(self,'lower_face',False) and getattr(self,'direct',False)):
                raise ValueError('Current boundary requires direct lower-face compositing')
            alpha=np.minimum(alpha,current_lower_support(boundary_landmarks,frame.shape))
        if getattr(self,'localized',False) and generated_points is not None and source_mask is not None:
            if source_mask.shape != (h,w):
                raise ValueError('Source mouth mask shape mismatch')
            # The localized path limits skin to the two mouths. The lower-face
            # path retains calibrated skin across the cheeks and chin instead.
            core = (source_mask > 0).astype(np.uint8)
            # Retain the existing conservative pre-warp lip coverage guard too.
            source_ids=[61,40,37,0,267,270,291,321,314,17,84,91,13,14]
            observed=np.rint(source_landmarks[source_ids]).astype(np.int32)
            observed[:,0]=observed[:,0].clip(0,w-1);observed[:,1]=observed[:,1].clip(0,h-1)
            source_core=np.zeros((h,w),np.uint8)
            cv2.fillConvexPoly(source_core,cv2.convexHull(observed),1)
            core |= cv2.dilate(source_core,np.ones((5,5),np.uint8))
            if not np.isfinite(generated_points).all() or (generated_points < 0).any() or (generated_points >= [w-.5,h-.5]).any():
                return frame.copy(),dict(mouth_replaced=False,reason='generated_mouth_mapping_failed')
            points = np.rint(generated_points).astype(np.int32)
            if (points < 0).any() or (points >= [w,h]).any():
                return frame.copy(),dict(mouth_replaced=False,reason='generated_mouth_mapping_failed')
            target = np.zeros((h,w),np.uint8)
            cv2.fillConvexPoly(target,cv2.convexHull(points),1)
            target = cv2.dilate(target,np.ones((5,5),np.uint8))
            core |= target
            if not getattr(self,'lower_face',False):
                feather = max(3.,float(np.linalg.norm(source_landmarks[61]-source_landmarks[291]))*.08)
                x,y,rw,rh=cv2.boundingRect(core)
                pad=int(np.ceil(feather))+2
                region=np.s_[max(0,y-pad):min(h,y+rh+pad),max(0,x-pad):min(w,x+rw+pad)]
                distance=cv2.distanceTransform(1-core[region],cv2.DIST_L2,5)
                alpha=np.zeros_like(original_alpha)
                alpha[region]=np.minimum(original_alpha[region],np.clip(1-distance/feather,0,1))
            if getattr(self,'adaptive_mask',False) and float(alpha[core>0].min()) < .98:
                return frame.copy(),dict(mouth_replaced=False,reason='mouth_region_exceeds_valid_texture')
            if float(alpha[points[:,1],points[:,0]].min()) < .98:
                return frame.copy(),dict(mouth_replaced=False,reason='generated_mouth_exceeds_opaque_region')
        # An English lip outside the fully opaque part must never leak through.
        lip_ids = [61, 40, 37, 0, 267, 270, 291, 321, 314, 17, 84, 91, 13, 14]
        points = np.rint(source_landmarks[lip_ids]).astype(int)
        points[:, 0] = points[:, 0].clip(0, w-1)
        points[:, 1] = points[:, 1].clip(0, h-1)
        coverage = float(alpha[points[:, 1], points[:, 0]].min())
        if source_mask is not None:
            if source_mask.shape != alpha.shape:
                raise ValueError('Source mouth mask shape mismatch')
            moved = source_mask > 0
            if moved.any():
                coverage = min(coverage,float(alpha[moved].min()))
        if coverage < .98:
            return frame.copy(), {'coverage':coverage, 'mouth_replaced':False,
                                  'reason':'source_mouth_exceeds_opaque_region'}
        if getattr(self,'direct',False):
            output=self._direct_composite(frame,generated,local_to_frame,alpha)
            if output is None:
                return frame.copy(),dict(coverage=coverage,mouth_replaced=False,reason='direct_sampling_unsupported')
            self.last_alpha=alpha
            return output,dict(coverage=coverage,mouth_replaced=True,direct_sampling=True,
                identity_lock_validated=False,occlusion_gate_validated=False,lower_face_replaced=bool(getattr(self,'lower_face',False)))
        # Warp premultiplied colour to avoid dark fringes at the patch boundary.
        colour = cv2.warpAffine(patch.astype('f4')*self.alpha[:, :, None], local_to_frame, (w, h))
        if getattr(self,'localized',False) and generated_points is not None and source_mask is not None:
            colour *= (alpha/np.maximum(original_alpha,1e-8))[:,:,None]
        # Preserve the original warp's sampling exactly, but only convert/blend
        # pixels under nonzero alpha instead of allocating whole-frame floats.
        if frame.dtype == np.uint8:
            x, y, rw, rh = cv2.boundingRect((alpha > 0).astype(np.uint8))
            region = np.s_[y:y+rh, x:x+rw]
            output = frame.copy()
            blended = colour[region]+frame[region].astype('f4')*(1-alpha[region][:, :, None])
            output[region] = np.uint8(np.clip(np.rint(blended), 0, 255))
        else:
            # Retain the old helper's conversion semantics for non-video callers.
            output = np.uint8(np.clip(np.rint(colour+frame.astype('f4')*(1-alpha[:, :, None])), 0, 255))
        self.last_alpha=alpha
        return output, {
            'coverage':coverage, 'mouth_replaced':True,
            'identity_lock_validated':False, 'occlusion_gate_validated':False}


    def _direct_composite(self,frame,generated,local_to_frame,alpha):
        """Compose both inverse maps, then sample generated colour only once.

        Coordinates use alpha-weighted interpolation so invalid map cells cannot
        pull the feather toward black/undefined source pixels.
        """
        if abs(np.linalg.det(local_to_frame[:,:2]))<1e-10:
            return None
        x,y,w,h=cv2.boundingRect((alpha>0).astype(np.uint8))
        output=frame.copy()
        if not w or not h:return output
        inverse=cv2.invertAffineTransform(local_to_frame)
        yy,xx=np.mgrid[y:y+h,x:x+w].astype(np.float32)
        mx=(inverse[0,0]*xx+inverse[0,1]*yy+inverse[0,2]).astype('f4')
        my=(inverse[1,0]*xx+inverse[1,1]*yy+inverse[1,2]).astype('f4')
        support=cv2.remap(self.mapping_support if getattr(self,'adaptive_mask',False) else self.alpha,mx,my,cv2.INTER_LINEAR)
        region=np.s_[y:y+h,x:x+w]
        a=alpha[region]
        if ((a>=.98)&(support<1e-6)).any():return None
        a=np.where(support>1e-6,a,0)
        denominator=np.maximum(support,1e-8)
        gx=cv2.remap(self.weighted_mapx,mx,my,cv2.INTER_LINEAR)/denominator
        gy=cv2.remap(self.weighted_mapy,mx,my,cv2.INTER_LINEAR)/denominator
        patch=cv2.remap(generated,gx,gy,cv2.INTER_LINEAR).astype(np.float32)
        blended=patch*a[:,:,None]+frame[region].astype('f4')*(1-a[:,:,None])
        output[region]=np.uint8(np.clip(np.rint(blended),0,255))
        return output
