"""Opt-in frontal-face feasibility experiment: learned texture + real mesh mouth.

The generated mesh, not source mouth pixels, supplies each output mouth pose.
Only causal closed-mouth frames supply identity texture/shape. This is a new CPU
registration path, not a reproduction of the original CUDA live-dubbing branch.
"""
import json
from pathlib import Path
import threading

import cv2
import numpy as np

from .face_reference import LandmarkMap, uv_screen_table
from .continuity import SilencePose, minimum_mouth_width

# Rigid registration excludes all source lip/jaw landmarks.
ANCHORS = np.array([33, 133, 362, 263, 168, 6, 197, 195, 5, 4, 1, 98, 327])


def balanced_similarity(reference, observed):
    """Fit eyes and nose with equal total weight; reject outliers after fitting.

    The dense nose subset otherwise dominates LMedS and can leave both eyes
    displaced despite a stable face. This fit does not consume lips or jaw.
    """
    a,b=np.asarray(reference)[ANCHORS],np.asarray(observed)[ANCHORS]
    weights=np.array([.125]*4+[.5/9]*9)
    ac=(a*weights[:,None]).sum(0);bc=(b*weights[:,None]).sum(0)
    x,y=a-ac,b-bc
    u,_,vt=np.linalg.svd(x.T@(y*weights[:,None]))
    rotation=vt.T@u.T
    if np.linalg.det(rotation)<0:
        vt[-1]*=-1;rotation=vt.T@u.T
    scale=float((weights[:,None]*y*(x@rotation.T)).sum()/max((weights[:,None]*x*x).sum(),1e-9))
    matrix=scale*rotation
    return np.column_stack((matrix,bc-matrix@ac))


def compact_capture(frame,projected):
    """Sample identical atlas coordinates in a bounded packed remap, not a full atlas.

    OpenCV limits each remap dimension to SHRT_MAX. Packing256 queries per row
    handles even a2048² atlas without a tall N×1 map or full-atlas colour buffer.
    """
    projected=np.asarray(projected,np.float32)
    if projected.ndim!=2 or projected.shape[1]!=2:
        raise ValueError('Invalid capture coordinates')
    count=len(projected)
    if count>2048**2:raise ValueError('Capture exceeds bounded atlas')
    finite=np.isfinite(projected).all(1)
    if not finite.all():
        projected=projected.copy();projected[~finite]=-1
    if not count:return np.empty((0,3),frame.dtype)
    width=min(256,count);height=(count+width-1)//width
    points=np.full((height*width,2),-1,np.float32);points[:count]=projected
    points=points.reshape(height,width,2)
    return cv2.remap(frame,points[:,:,0],points[:,:,1],cv2.INTER_LINEAR).reshape(-1,3)[:count]


def native_calibration_source(frame,projected,native,scale):
    """Explicit experiment: sample earlier neutral skin before processing resize.

    The source must be this same current frame/region. Pixel-centre conversion
    agrees with OpenCV resize, and never changes identity or rig coordinates.
    """
    if native is None or native.dtype!=np.uint8 or native.ndim!=3 or native.shape[2]!=3:
        raise ValueError('Native calibration needs a current BGR source')
    if type(scale) not in (int,float) or not np.isfinite(scale) or not .1<=scale<=4:
        raise ValueError('Invalid native calibration scale')
    if max(abs(native.shape[i]*scale-frame.shape[i]) for i in (0,1))>1:
        raise ValueError('Native calibration source/processing region mismatch')
    return native,(np.asarray(projected,np.float32)+.5)/scale-.5


def landmark_base_options(model,delegate):
    import mediapipe as mp
    class BoundedCpuOptions(mp.tasks.BaseOptions):
        def to_pb2(self):
            options=super().to_pb2()
            options.acceleration.Clear()
            options.acceleration.xnnpack.num_threads=1
            return options
    cls=BoundedCpuOptions if delegate=='cpu' else mp.tasks.BaseOptions
    return cls(model_asset_path=str(model),delegate=getattr(mp.tasks.BaseOptions.Delegate,delegate.upper()))


def track_observation(previous,current,points):
    """Track the current image for one interleaved frame; reject uncertain anchors.

    Optical flow estimates registration only. Generated mouth pixels still come
    from the rig; jaw/neck deformation is recomputed from this CURRENT image.
    """
    points=np.asarray(points,np.float32)
    ids=np.unique(np.r_[ANCHORS,[61,291,13,14,0,17,152,150,379,172,397,234,454]])
    selected=points[ids]
    tracked,status,error=cv2.calcOpticalFlowPyrLK(previous,current,selected[:,None],None,winSize=(15,15),maxLevel=2)
    if tracked is None or status is None or error is None:return None
    back,back_status,_=cv2.calcOpticalFlowPyrLK(current,previous,tracked,None,winSize=(15,15),maxLevel=2)
    if back is None or back_status is None:return None
    good=(status[:,0]>0)&(back_status[:,0]>0)&(error[:,0]<20)&(np.linalg.norm(back[:,0]-selected,axis=1)<1.)
    locations=np.searchsorted(ids,ANCHORS)
    anchors=good[locations]
    if anchors.sum()<8 or not anchors[:2].any() or not anchors[2:4].any():return None
    matrix,_=cv2.estimateAffinePartial2D(selected[locations][anchors],tracked[:,0][locations][anchors],method=cv2.LMEDS)
    if matrix is None or not np.isfinite(matrix).all():return None
    scale=np.linalg.norm(matrix[:,0])
    if not .9<scale<1.1:return None
    aligned=cv2.transform(points[None],matrix)[0]
    residual=np.linalg.norm(tracked[:,0]-aligned[ids],axis=1)
    if np.median(residual[locations][anchors])>1.5:return None
    use=good&(residual<4)
    aligned[ids[use]]=tracked[:,0][use]
    return aligned



class Landmarks:
    def __init__(self, model, video=True, delegate="cpu"):
        import mediapipe as mp
        self.mp = mp
        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=landmark_base_options(model,delegate),
            running_mode=mp.tasks.vision.RunningMode.VIDEO if video else mp.tasks.vision.RunningMode.IMAGE,
            num_faces=2, min_face_detection_confidence=.7, min_face_presence_confidence=.7,
            min_tracking_confidence=.7)
        self.detector = mp.tasks.vision.FaceLandmarker.create_from_options(options)
        self.video = video
        self.flow_period_ms=0;self.flow_bucket=None;self.flow_image=None;self.flow_points=None
        self.flow_frames=0;self.full_frames=0;self.cached_frames=0;self.cached_image=None;self.cached_points=None

    def detect(self, bgr, timestamp_ms=0):
        if self.cached_image is not None and np.array_equal(bgr,self.cached_image):
            self.cached_frames+=1
            return self.cached_points
        self.cached_image=bgr.copy();self.cached_points=None
        gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
        bucket=int(timestamp_ms//self.flow_period_ms) if self.flow_period_ms else None
        if bucket is not None and bucket==self.flow_bucket and self.flow_points is not None:
            points=track_observation(self.flow_image,gray,self.flow_points)
            if points is not None:
                self.flow_image=gray;self.flow_points=points;self.cached_points=points;self.flow_frames+=1
                return points
        self.full_frames+=1
        self.flow_bucket=bucket;self.flow_image=gray;self.flow_points=None
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB,
                              data=np.ascontiguousarray(bgr[:, :, ::-1]))
        result = self.detector.detect_for_video(image, int(timestamp_ms)) if self.video else self.detector.detect(image)
        if len(result.face_landmarks) != 1:
            return None
        h, w = bgr.shape[:2]
        self.flow_points=np.array([[p.x*w,p.y*h] for p in result.face_landmarks[0][:468]],np.float32)
        self.cached_points=self.flow_points
        return self.flow_points

    def close(self):
        self.detector.close()


class PassiveMouth:
    def __init__(self, model, bundle=Path(__file__).resolve().parent/'assets/reference', jaw_correction=False, steady=False, local_mouth_skin=False, crop_landmark_model=None, direct_mouth_sampling=False, analytic_jaw=False, landmark_delegate="cpu", deferred_calibration=False, adaptive_mouth_mask=False, automatic_scene_reset=True, lower_face=False, progressive_appearance=False, rigid_size_gate=False, appearance_lab=False):
        if landmark_delegate not in ("cpu","gpu") or (crop_landmark_model and landmark_delegate=="gpu"):
            raise ValueError("GPU delegate requires the original task model")
        if deferred_calibration and not steady:
            raise ValueError("Deferred calibration requires steady mouth mode")
        if adaptive_mouth_mask and not (jaw_correction and steady and local_mouth_skin and direct_mouth_sampling):
            raise ValueError("Adaptive mouth mask requires jaw correction and steady localized direct mouth")
        self.progressive_appearance = progressive_appearance
        self.rigid_size_gate = rigid_size_gate
        self.appearance = None
        self.appearance_motion = None
        self.appearance_texture_u8 = None
        self.appearance_jobs = None
        self.appearance_sampler = None
        self.appearance_report = None
        self.appearance_applied_revision = 0
        self.appearance_failed = False
        self.appearance_pause_pending = False
        self.appearance_screen = None
        self.mouth_lab=None;self.appearance_lab_enabled=appearance_lab
        self.evidence_native_scale=1.;self.lab_seq=0;self.lab_source_ms=0.;self.lab_learn=True
        self.lower_face = lower_face
        self.automatic_scene_reset = automatic_scene_reset
        self.adaptive_mouth_mask=adaptive_mouth_mask
        self.deferred_calibration = deferred_calibration
        self.steady = steady
        self.local_mouth_skin = local_mouth_skin
        self.crop_landmark_model = crop_landmark_model
        self.direct_mouth_sampling = direct_mouth_sampling
        self.analytic_jaw = analytic_jaw
        self.landmark_delegate = landmark_delegate
        self.last_good = None
        self.pose_period_ms=0
        self.pose_cache=None
        self.identity_revision = 0
        self.reset_counts = {}
        self.jaw_correction = jaw_correction
        self.owner = threading.get_ident()
        self.renderer = self.detector = self.capture_detector = None
        try:
            self._initialize(model, bundle)
        except BaseException:
            self.close()
            raise

    def _initialize(self, model, bundle):
        from .renderer import Renderer
        from .lighting import apply_lighting_defaults
        from .wrinkles import apply_wm_defaults
        cv2.setNumThreads(1)
        cfg = json.loads((Path(__file__).resolve().parent/'render_config.json').read_text())
        apply_lighting_defaults(cfg)
        apply_wm_defaults(cfg)
        cfg['render'].update(width=512, height=512, supersample=1, rvec=[float(np.pi), 0, 0],
                             tvec=[0, -.15, 12.3257], background=0)
        if self.appearance_lab_enabled:cfg['render']['appearanceLab']=True
        cfg['render'].pop('frameRef', None)
        # BGR linear-light gain: reduce stark reference teeth and warm them slightly.
        # Applies only to bright mouth-interior texels; identity skin stays untouched.
        cfg['render']['mouthHighlightGain'] = [0.64, 0.69, 0.74]
        # Low warm ambient fill preserves interior detail instead of a black cavity.
        cfg['render']['mouthShadowFill'] = [0.012, 0.018, 0.035]
        self.cfg = cfg
        self.renderer = Renderer.__new__(Renderer)
        self.renderer.__init__(cfg, bundle, cfg['resultOrder'], light=False)
        self.renderer.submit(np.zeros(len(cfg['resultOrder']), np.float32))
        neutral, _, _ = self.renderer.collect()
        if self.crop_landmark_model:
            from .crop_landmarks import CropLandmarks
            make_detector=lambda video=True:CropLandmarks(model,self.crop_landmark_model,video=video)
        else:
            make_detector=lambda video=True:Landmarks(model,video=video,delegate=self.landmark_delegate)
        with_reference = make_detector(video=False)
        try:
            self.reference = with_reference.detect(neutral)
        finally:
            with_reference.close()
        if self.reference is None:
            raise ValueError('No usable neutral reference face on this mesh')
        self.detector = make_detector()
        self.capture_detector = Landmarks(model,video=False) if self.crop_landmark_model else None
        original = self.renderer.face_prims[0]['T']
        if any(not np.array_equal(p['T'], original) for p in self.renderer.face_prims):
            raise ValueError('This reference experiment requires a shared skin/lip atlas')
        self.atlas_size = original.shape[0]
        if original.shape[:2] != (self.atlas_size, self.atlas_size) or self.atlas_size > 2048:
            raise ValueError('Reference texture must be square and at most 2048 pixels')
        self.ys, self.xs, screen = uv_screen_table(self.renderer, self.atlas_size)
        # Capture only the region the mouth patch can expose, keeping all other
        # original texels at native resolution. Hidden texels were removed above.
        centre = (self.reference[0]+self.reference[17])/2
        width = np.linalg.norm(self.reference[61]-self.reference[291])
        keep = (abs(screen-centre) < width*1.4).all(1)
        if self.lower_face:
            keep = screen[:,1] >= min(self.reference[234,1],self.reference[454,1])-width*.15
        self.ys, self.xs, screen = self.ys[keep], self.xs[keep], screen[keep]
        if len(screen) < 100:
            raise ValueError('Insufficient visible reference mouth texels')
        from .face_warp import neck_controls
        self.atlas_map = LandmarkMap(neck_controls(self.reference) if self.lower_face else self.reference, screen)
        self.appearance_screen = screen.copy() if self.progressive_appearance else None
        from .face_warp import ReferenceDomain
        self.reference_domain = ReferenceDomain(self.reference,lower_face=self.lower_face)
        self.texture = original.astype(np.float32)
        self.original_texture = self.texture.copy()
        self.count = np.zeros((self.atlas_size, self.atlas_size), np.int32)
        self.jaw_identity_delta = None
        self.jaw_identity_time = None
        self.shape = None
        self.samples = 0
        self.observations = 0
        self.last_time = None
        self.last_landmarks = None
        self.lost_frames = 0
        self.patch = None
        self.thumb = None
        self.shapes = []
        self.lost_since = None
        self.ever_ready = False
        self.mouth_points = []
        rotation = cv2.Rodrigues(self.renderer.rvec)[0]
        projected_all = []
        visible_all = []
        depth = np.frombuffer(self.renderer.fbo.read(attachment=-1, components=1, dtype='f4'), np.float32).reshape(512,512)[::-1]
        depth = 200/(200-depth*199)
        for p in self.renderer.face_prims:
            cam = p['V'] @ rotation.T+self.renderer.tvec
            projected = cam[:, :2]/cam[:, 2:]*self.renderer.focal+[256, 256]
            projected_all.append(projected)
            q = np.rint(projected).astype(int)
            visible = (q >= 0).all(1) & (q < 512).all(1)
            q = q.clip(0,511)
            visible &= abs(cam[:, 2]-depth[q[:,1],q[:,0]]) < .03
            if p['N'] is not None:
                visible &= ((p['N'] @ rotation.T)*-cam).sum(1) > 0
            visible_all.append(visible)
        # Check actual lip-contour vertices, rather than a rectangular region of
        # surrounding cheek skin which deliberately extends into the feather.
        lip_ids = [61,40,37,0,267,270,291,321,314,17,84,91,78,82,13,312,308,317,14,87]
        projected_all = np.concatenate(projected_all)
        distances = ((self.reference[lip_ids, None]-projected_all[None])**2).sum(2)
        distances[:, ~np.concatenate(visible_all)] = np.inf
        if np.sqrt(distances.min(1)).max() > 8:
            raise ValueError('Reference lip-contour projection does not match its render')
        nearest = np.unique(distances.argmin(1))
        self.chin_points = []
        if self.jaw_correction:
            distance = ((projected_all-self.reference[152])**2).sum(1)
            distance[~np.concatenate(visible_all)] = np.inf
            chin_ids = np.argsort(distance)[:3]
            if np.sqrt(distance[chin_ids]).max() > 8:
                raise ValueError('Reference chin binding does not match its render')
            self.neutral_chin = projected_all[chin_ids].mean(0)
            offset = 0
            for p in self.renderer.face_prims:
                ids = chin_ids[(chin_ids >= offset) & (chin_ids < offset+len(p['V']))]-offset
                if len(ids):
                    self.chin_points.append((p, ids))
                offset += len(p['V'])
        if self.jaw_correction:
            neutral_chin = []
            for p, ids in self.chin_points:
                vertices = p['V'][ids]+np.einsum('i,ijk->jk',self.renderer.offset_cols[p['cols']],p['M'][:,ids])
                camera = vertices @ rotation.T+self.renderer.tvec
                neutral_chin.append(camera[:,:2]/camera[:,2:]*self.renderer.focal+[256,256])
            self.neutral_chin = np.concatenate(neutral_chin).mean(0)
        offset = 0
        for p in self.renderer.face_prims:
            ids = nearest[(nearest >= offset) & (nearest < offset+len(p['V']))]-offset
            if len(ids):
                self.mouth_points.append((p, ids))
            offset += len(p['V'])

    def _owner(self):
        if self.owner != threading.get_ident():
            raise RuntimeError('Passive mouth/GL used outside its owner thread')

    def configure_appearance(self,options):
        self._owner()
        if not self.appearance_lab_enabled and (options.opening_fit or options.opening_gain!=1 or options.colour):
            raise ValueError('This renderer was not started with appearance controls')
        if self.mouth_lab is None and options.enabled:
            from .mouth_lab import MouthLab
            from .appearance_settings import AppearanceOptions
            self.mouth_lab=MouthLab(self,AppearanceOptions())
        return self.mouth_lab.configure(options.report()) if self.mouth_lab else options.report()

    def posed_vertices(self,primitive,ids,values,scale=None):
        scale=getattr(self.renderer,'appearance_opening',1.) if scale is None else scale
        values=np.asarray(values)
        morphs=primitive['M'][:,ids]
        delta=np.einsum('i,ijk->jk',(values+self.renderer.offset_cols)[primitive['cols']],morphs)
        if scale!=1:
            delta[:,1]+=(scale-1)*np.einsum('i,ij->j',values[primitive['cols']],morphs[:,:,1])
        return primitive['V'][ids]+delta

    def reset(self, reason='manual'):
        self.identity_revision = getattr(self, 'identity_revision', 0)+1
        if getattr(self,'mouth_lab',None) is not None:self.mouth_lab.reset()
        if getattr(self,'appearance_jobs',None) is not None:self.appearance_jobs.invalidate()
        self.appearance = None
        self.appearance_motion = None
        self.appearance_texture_u8 = None
        self.appearance_sampler = None
        self.appearance_report = None
        self.appearance_applied_revision = 0
        self.appearance_failed = False
        self.appearance_pause_pending = False
        if hasattr(self,'reset_counts') and (self.samples or self.patch is not None or self.last_good is not None):
            self.reset_counts[reason]=self.reset_counts.get(reason,0)+1
        if getattr(self,'crop_landmark_model',None) and self.detector is not None:
            self.detector.reset()
        self.last_good = None
        self.pose_cache=None
        self.jaw_identity_delta = None
        self.jaw_identity_time = None
        self.shape = None
        self.samples = 0
        self.count.fill(0)
        self.texture[:] = self.original_texture
        self.patch = None
        self.shapes = []

    def upload_calibration_texture(self):
        """Owner-only upload shared by calibration and explicit offline colour trials."""
        self._owner()
        texture=np.uint8(np.clip(self.texture,0,255))
        for primitive in self.renderer.face_prims:
            primitive['tex'].write(np.ascontiguousarray(texture[::-1]).tobytes())

    def accepts_observation(self, landmarks):
        """Apply the same rigid/frontal gates before choosing a flow reference."""
        if landmarks is None or np.shape(landmarks)!=(468,2) or not np.isfinite(landmarks).all():return False
        anchors=self.shape if self.samples>=3 else self.reference
        transform=balanced_similarity(anchors,landmarks) if self.jaw_correction else cv2.estimateAffinePartial2D(anchors[ANCHORS],landmarks[ANCHORS],method=cv2.LMEDS)[0]
        if transform is None or not np.isfinite(transform).all():return False
        aligned=cv2.transform(landmarks[None],cv2.invertAffineTransform(transform))[0]
        residual=np.linalg.norm(aligned[ANCHORS]-anchors[ANCHORS],axis=1)
        mouth_width=np.linalg.norm(landmarks[61]-landmarks[291])
        axis=landmarks[263]-landmarks[33]
        nose_fraction=np.dot(landmarks[1]-landmarks[33],axis)/max(np.dot(axis,axis),1)
        from .placement import registration_width
        size_width=registration_width(landmarks,self.shape,transform,self.samples,rigid=getattr(self,'rigid_size_gate',False))
        return bool(size_width>=minimum_mouth_width(self.samples) and .3<nose_fraction<.7 and np.percentile(residual,90)<=(8 if self.samples>=3 else 12))

    def render(self, frame, values, source_ms, output_ms=None, allow_hold=True):
        clock = source_ms if output_ms is None else output_ms
        output, status = self._render(frame, values, source_ms, output_ms)
        if getattr(self,"deferred_calibration",False):
            status=dict(status,reset_counts=dict(getattr(self,"reset_counts",{})))
        if not self.steady or not allow_hold:
            return output, status
        if status.get('mouth_replaced'):
            if self.last_good is None or self.last_good[1] != source_ms:
                self.last_good = (clock, source_ms, frame.copy(), self.last_landmarks.copy())
            return output, dict(status, observation_held=False)
        # A short uncertain observation must not switch to the English mouth.
        # Hold the last validated source frame, but render TODAY's French pose.
        observation_failure = status.get('reason') in {'single_face_required','registration_failed','frontal_registration_required'}
        if observation_failure and self.last_good is not None and 0 <= clock-self.last_good[0] <= 200:
            _, stamp, image, landmarks = self.last_good
            previous = (self.last_time, self.last_landmarks, self.thumb,
                        self.lost_frames, self.lost_since, self.jaw_identity_delta, self.jaw_identity_time)
            try:
                self.last_time, self.last_landmarks = source_ms, landmarks
                held, held_status = self._render(image, values, source_ms)
            finally:
                (self.last_time, self.last_landmarks, self.thumb,
                 self.lost_frames, self.lost_since, self.jaw_identity_delta, self.jaw_identity_time) = previous
            if held_status.get('mouth_replaced'):
                if getattr(self,'deferred_calibration',False):
                    held_status=dict(held_status,reset_counts=dict(getattr(self,'reset_counts',{})))
                return held, dict(held_status, observation_held=True,
                    held_source_ms=stamp, observation_failure=status.get('reason'))
        return output, dict(status, observation_held=False)

    def _render(self, frame, values, source_ms, output_ms=None):
        self._owner()
        if self.last_time != source_ms:
            if self.last_time is not None and source_ms < self.last_time:
                raise ValueError('Source timestamps must be monotonic')
            thumb = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (64, 36)).astype('f4')
            if getattr(self,'automatic_scene_reset',True) and self.thumb is not None and abs(thumb-self.thumb).mean() > 22:
                self.reset('scene_cut')
            self.thumb = thumb
            prepared=getattr(self,'prepared_observation',None)
            if prepared is not None and prepared[0]==source_ms:
                self.last_landmarks=prepared[1]
                self.prepared_observation=None
            else:self.last_landmarks = self.detector.detect(frame, source_ms)
            self.last_time = source_ms
            fresh = True
        else:
            fresh = False
        landmarks = self.last_landmarks
        if landmarks is None:
            if fresh:
                self.lost_frames += 1
                if self.lost_since is None:
                    self.lost_since = source_ms
                if getattr(self,'automatic_scene_reset',True) and source_ms-self.lost_since > 500:
                    self.reset('tracking_timeout')
            return frame.copy(), {'state':'degraded' if self.ever_ready else 'warming',
                                  'reason':'single_face_required', 'samples':self.samples}
        self.lost_frames = 0
        self.lost_since = None
        anchors = self.shape if self.samples >= 3 else self.reference
        if self.jaw_correction:
            transform = balanced_similarity(anchors, landmarks)
        else:
            transform, _ = cv2.estimateAffinePartial2D(
                anchors[ANCHORS], landmarks[ANCHORS], method=cv2.LMEDS)
        if transform is None or not np.isfinite(transform).all():
            return frame.copy(), {'state':'degraded', 'reason':'registration_failed'}
        aligned = cv2.transform(landmarks[None], cv2.invertAffineTransform(transform))[0]
        residual = np.linalg.norm(aligned[ANCHORS]-anchors[ANCHORS], axis=1)
        mouth_width = np.linalg.norm(landmarks[61]-landmarks[291])
        gap = np.linalg.norm(landmarks[13]-landmarks[14])/max(mouth_width, 1)
        # Frontal-only gate; explicitly fails rather than using source lip motion.
        eye_axis = landmarks[263]-landmarks[33]
        nose_fraction = np.dot(landmarks[1]-landmarks[33], eye_axis)/max(np.dot(eye_axis, eye_axis), 1)
        from .placement import registration_width
        size_width=registration_width(landmarks,self.shape,transform,self.samples,rigid=getattr(self,'rigid_size_gate',False))
        if size_width < minimum_mouth_width(self.samples) or not .3 < nose_fraction < .7 or np.percentile(residual, 90) > (8 if self.samples >= 3 else 12):
            return frame.copy(), {'state':'degraded', 'reason':'frontal_registration_required', 'samples':self.samples,
                                  'mouth_width':float(mouth_width), 'nose_fraction':float(nose_fraction),
                                  'rigid_transform':transform.tolist(),
                                  'size_gate_width':float(size_width),
                                  'registration_p90':float(np.percentile(residual,90))}
        if fresh:
            self.observations += 1
        capture_gap = gap
        if fresh and self.capture_detector is not None and self.samples < 8:
            # Keep the established closure test during passive calibration.
            # The smaller model estimates a different inner-lip gap; raising its
            # threshold would risk learning open-mouth skin/teeth as neutral.
            precise = self.capture_detector.detect(frame,source_ms)
            capture_gap = float('inf')
            if precise is not None:
                agreement=np.linalg.norm(precise[ANCHORS].mean(0)-landmarks[ANCHORS].mean(0))
                if agreement < mouth_width*.3:
                    capture_gap=float(np.linalg.norm(precise[13]-precise[14])/max(np.linalg.norm(precise[61]-precise[291]),1))
        if fresh and capture_gap < .075 and self.samples < 8:
            from .face_warp import neck_controls
            h, w = frame.shape[:2]
            capture_points=neck_controls(landmarks) if self.lower_face else landmarks
            if self.lower_face and ((capture_points[468:]<0).any() or (capture_points[468:]>=[w-1,h-1]).any()):
                return frame.copy(),dict(state='warming',reason='chin_neck_reference_outside_frame',samples=self.samples)
            projected = self.atlas_map.apply(capture_points)
            valid = self.atlas_map.valid & (projected[:, 0] >= 0) & (projected[:, 0] < w-1) & (projected[:, 1] >= 0) & (projected[:, 1] < h-1)
            capture_frame,capture_projected=frame,projected
            if getattr(self,'native_calibration_sampling',False):
                capture_frame,capture_projected=native_calibration_source(frame,projected,
                    getattr(self,'evidence_frame',None),getattr(self,'evidence_native_scale',1.))
            # OpenCV's remap dimensions must each be below SHRT_MAX. Keep the
            # atlas two-dimensional instead of making a >32K-row point list.
            if getattr(self,'deferred_calibration',False):
                sampled = compact_capture(capture_frame,capture_projected)
            else:
                mapx = np.full(self.count.shape, -1, np.float32)
                mapy = np.full(self.count.shape, -1, np.float32)
                mapx[self.ys, self.xs] = capture_projected[:, 0]
                mapy[self.ys, self.xs] = capture_projected[:, 1]
                atlas = cv2.remap(capture_frame, mapx, mapy, cv2.INTER_LINEAR)
                sampled = atlas[self.ys, self.xs]
            y, x = self.ys[valid], self.xs[valid]
            rate = 1/np.minimum(self.count[y, x]+1, 8)
            self.texture[y, x] += (sampled[valid]-self.texture[y, x])*rate[:, None]
            self.count[y, x] += 1
            # Only natural closed-mouth observations determine neutral identity shape.
            self.shapes.append(aligned.copy())
            self.shape = np.median(self.shapes, axis=0)
            self.samples += 1
            publish_calibration = not getattr(self,"deferred_calibration",False) or self.samples==8
            if self.samples >= 3 and self.samples <= 8 and publish_calibration:
                from .face_warp import IdentityPatch
                self.patch = IdentityPatch(self.reference, self.shape, self.reference_domain, compact=self.jaw_correction, localized=self.local_mouth_skin,direct=self.direct_mouth_sampling,adaptive_mask=self.adaptive_mouth_mask,lower_face=self.lower_face)
            if publish_calibration:
                self.pose_cache=None
                self.upload_calibration_texture()
        if self.samples < (8 if self.steady else 3):
            return frame.copy(), {'state':'warming', 'reason':'need_closed_mouth_observations', 'samples':self.samples, 'gap':float(gap)}
        if self.mouth_lab is not None:
            try:self.mouth_lab.begin(frame,values,self.lab_seq,self.lab_source_ms,self.evidence_native_scale,self.lab_learn)
            except Exception as error:self.mouth_lab.fail(error)
        # The target shape contains NO current source mouth landmarks.
        pose_ms=source_ms if output_ms is None else output_ms
        cached=self.pose_cache
        quiet=not np.any(values)
        bucket=int(pose_ms//self.pose_period_ms) if self.pose_period_ms>0 else None
        if cached is not None and quiet==cached[3] and (quiet or (bucket is not None and cached[0]==bucket)):
            _,values,generated,_=cached
        else:
            values=np.asarray(values,np.float32).copy()
            self.renderer.submit(values)
            generated, _, _ = self.renderer.collect()
            self.pose_cache=(bucket,values,generated,quiet)
        if len(self.renderer.gpu_ns) > 64:
            del self.renderer.gpu_ns[:-64]
        # Rasterize the learned neutral shape back into current image coordinates.
        # Invert the piecewise map using triangles, not the source's moving lip shape.
        jaw_diagnostics = {}
        base = frame
        source_mask = None
        jaw_support = None
        boundary_landmarks = landmarks
        if self.jaw_correction:
            from .passive_jaw import correct_jaw
            rotation = cv2.Rodrigues(self.renderer.rvec)[0]
            animated = []
            for primitive, region in self.chin_points:
                weights = (np.asarray(values)+self.renderer.offset_cols)[primitive['cols']]
                vertices = self.posed_vertices(primitive,region,values)
                camera = vertices @ rotation.T+self.renderer.tvec
                animated.append(camera[:, :2]/camera[:, 2:]*self.renderer.focal+[256,256])
            animated = np.concatenate(animated).mean(0)
            # Scale reference rig displacement to the captured neutral identity.
            scale = np.ptp(self.shape,axis=0)/np.maximum(np.ptp(self.reference,axis=0),1)
            target_chin = self.shape[152]+(animated-self.neutral_chin)*scale
            target_chin = cv2.transform(target_chin[None,None].astype('f4'),transform)[0,0]
            # Preserve the observed cheek contour/head pose. Only the central
            # jaw's opening displacement is corrected; a 2D identity fit must
            # not pull the ears/cheeks toward a frontal reference silhouette.
            vertical = transform[:,1]/max(np.linalg.norm(transform[:,1]),1e-6)
            neutral_chin = cv2.transform(self.shape[152][None,None].astype('f4'),transform)[0,0]
            identity_delta = float(np.dot(neutral_chin-landmarks[152],vertical))
            identity_delta = np.sign(identity_delta)*max(abs(identity_delta)-.5,0)
            if self.jaw_identity_delta is None:
                self.jaw_identity_delta = identity_delta
            elif self.jaw_identity_time != source_ms:
                dt = max(0,source_ms-self.jaw_identity_time)
                self.jaw_identity_delta += (identity_delta-self.jaw_identity_delta)*(1-np.exp(-dt/80))
            self.jaw_identity_time = source_ms
            # Smooth only observed identity/pose residual. French rig motion keeps
            # its audio timing, including when the source frame is held.
            chin_delta = self.jaw_identity_delta+float(np.dot(target_chin-neutral_chin,vertical))
            horizontal = (landmarks-landmarks[152]) @ (transform[:,0]/max(np.linalg.norm(transform[:,0]),1e-6))
            lateral = np.clip(1-(horizontal/max(mouth_width,1))**2,0,1)
            height = (landmarks-landmarks[2]) @ vertical
            lower = np.clip(height/max(float(height[152]),1),0,1)
            target = landmarks+lower[:,None]*lateral[:,None]*chin_delta*vertical
            boundary_landmarks = target
            if self.analytic_jaw:
                from .analytic_jaw import correct_jaw as analytic_warp
                jaw_support=np.zeros(frame.shape[:2],np.float32)
                base,jaw_diagnostics,source_mask=analytic_warp(frame,landmarks,vertical,mouth_width,chin_delta,support=jaw_support)
            else:
                base,jaw_diagnostics,source_mask = correct_jaw(frame,landmarks,target)
            if not jaw_diagnostics['jaw_corrected']:
                return frame.copy(),dict(state='degraded',reason='jaw_correction_refused',samples=self.samples,**jaw_diagnostics)
        projected = []
        rotation = cv2.Rodrigues(self.renderer.rvec)[0]
        for primitive, region in self.mouth_points:
            weights = (np.asarray(values)+self.renderer.offset_cols)[primitive['cols']]
            vertices = self.posed_vertices(primitive,region,values)
            camera = vertices @ rotation.T+self.renderer.tvec
            projected.append(camera[:, :2]/camera[:, 2:]*self.renderer.focal+[256, 256])
        projected=np.concatenate(projected)
        coverage_points=np.vstack((projected,animated)) if self.lower_face and self.jaw_correction else projected
        generated_points = self.patch.frame_points(coverage_points,transform) if self.local_mouth_skin else None
        boundary_options={'boundary_landmarks':boundary_landmarks} if getattr(self,'current_face_boundary',False) else {}
        output, diagnostics = self.patch.composite(base, generated, transform, landmarks, source_mask=source_mask, generated_points=generated_points, **boundary_options)
        diagnostics.update(jaw_diagnostics)
        if not diagnostics['mouth_replaced']:
            output = frame.copy()
        coverage = self.patch.generated_coverage(coverage_points)
        diagnostics['generated_mouth_coverage'] = coverage
        if coverage < .98:
            output = frame.copy()
            diagnostics.update(mouth_replaced=False, reason='generated_mouth_exceeds_opaque_region')
        state = 'engineering_preview' if diagnostics['mouth_replaced'] else 'degraded'
        # The full-frame lift must also retain the source jaw/neck deformation,
        # which extends beyond the generated-skin matte and is identity at its edge.
        if diagnostics['mouth_replaced']:
            if jaw_support is None:
                jaw_support=np.any(base!=frame,axis=2).astype('f4') if base is not frame else 0
            self.composite_support=np.maximum(self.patch.last_alpha,jaw_support)
        else:self.composite_support=None
        self.ever_ready |= diagnostics['mouth_replaced']
        if diagnostics['mouth_replaced'] and self.mouth_lab is not None:
            try:output=self.mouth_lab.finish(output,frame,values,self.lab_seq,self.lab_source_ms,transform,self.evidence_native_scale)
            except Exception as error:self.mouth_lab.fail(error)
            diagnostics['appearance_lab']=self.mouth_lab.report()
        return output, dict(state=state, samples=self.samples, gap=float(gap),
                            rigid_transform=transform.tolist(),
                            size_gate_width=float(size_width),measured_mouth_width=float(mouth_width),
                            admitted_by_rigid_size=bool(size_width>=minimum_mouth_width(self.samples) and mouth_width<minimum_mouth_width(self.samples)),
                            registration_error=float(np.median(residual)), **diagnostics)

    def _prepare_appearance(self):
        from .progressive_appearance import ProgressiveAtlas
        from .appearance_worker import MaterialSampler,MaterialWorker
        from .face_warp import neck_controls
        center=(self.reference[0]+self.reference[17])/2
        width=np.linalg.norm(self.reference[61]-self.reference[291])
        anchors=(abs(self.appearance_screen[:,0]-center[0])>width*.70)&(self.appearance_screen[:,1]<center[1]+width*.25)
        calibrated=self.count[self.ys,self.xs]>0
        seam=np.zeros((512,512),np.uint8)
        inner=[78,95,88,178,87,14,317,402,318,324,308,415,310,311,312,13,82,81,80,191]
        cv2.fillPoly(seam,[np.rint(self.reference[inner]).astype('i4')],1)
        seam=cv2.dilate(seam,np.ones((5,5),np.uint8))
        q=np.rint(self.appearance_screen).astype(int).clip(0,511)
        learnable=calibrated & ~seam[q[:,1],q[:,0]].astype(bool)
        anchors &= learnable & self.atlas_map.valid & (self.texture[self.ys,self.xs]>20).all(1) & (self.texture[self.ys,self.xs]<235).all(1)
        if anchors.sum()<4:return False
        lip_core=(abs(self.appearance_screen[:,0]-center[0])<width*.70)&(abs(self.appearance_screen[:,1]-center[1])<width*.45)
        ids=np.flatnonzero(learnable & ~lip_core & self.atlas_map.valid)
        neutral=neck_controls(self.shape) if self.lower_face else self.shape.copy()
        self.appearance=ProgressiveAtlas(self.texture[self.ys,self.xs],anchors,self.identity_revision,learnable=learnable)
        self.appearance_texture_u8=np.uint8(np.clip(self.texture,0,255))
        self.appearance_sampler=MaterialSampler(self.atlas_map.ids,self.atlas_map.weights,ids,neutral,np.ones(len(ids),bool),max(np.linalg.norm(self.shape[61]-self.shape[291]),1))
        if self.appearance_jobs is None:self.appearance_jobs=MaterialWorker()
        self.appearance_report=self.appearance.report()
        return True

    def _apply_appearance_result(self,result,source_ms):
        if result is None:return
        self.appearance_report=dict(result.report,compute_ms=result.compute_ms,sample_source_ms=result.source_ms,activated_after_source_ms=source_ms)
        if not len(result.ids):return
        y,x=self.ys[result.ids],self.xs[result.ids]
        self.texture[y,x]=result.colours
        self.appearance_texture_u8[y,x]=np.uint8(np.clip(result.colours,0,255))
        x0,x1=int(x.min()),int(x.max())+1;y0,y1=int(y.min()),int(y.max())+1
        payload=np.ascontiguousarray(self.appearance_texture_u8[y0:y1,x0:x1][::-1]).tobytes()
        viewport=(x0,self.atlas_size-y1,x1-x0,y1-y0)
        for primitive in self.renderer.face_prims:primitive['tex'].write(payload,viewport=viewport,alignment=1)
        if self.pose_cache is not None:
            bucket,weights,_,quiet=self.pose_cache
            self.renderer.submit(weights);generated,_,_=self.renderer.collect()
            self.pose_cache=(bucket,weights,generated,quiet)
        self.appearance_applied_revision=getattr(self,'appearance_applied_revision',0)+1
        self.appearance_revision_kind='Accepted skin update'

    def pause_appearance_sampling(self):
        self.appearance_motion=None
        if self.appearance_jobs and self.appearance_jobs.busy:self.appearance_pause_pending=True
        elif self.appearance is not None:self.appearance.eligible_since=None

    def refine_appearance(self,frame,source_ms,source_quiet,state):
        self._owner()
        try:return self._refine_appearance(frame,source_ms,source_quiet,state)
        except Exception as error:
            if self.appearance_jobs is not None:self.appearance_jobs.invalidate()
            self.appearance_failed=True
            self.appearance_report=dict(self.appearance_report or {},worker_error=type(error).__name__,sampling_disabled=True)
            return self.appearance_report

    def _refine_appearance(self,frame,source_ms,source_quiet,state):
        """Only CPU snapshots leave this thread; GPU commits follow source time."""
        self._owner()
        if not self.progressive_appearance or self.samples<8:return None
        if self.appearance_failed:return self.appearance_report
        from .face_warp import neck_controls
        from .progressive_appearance import NeutralMotionWindow
        if self.appearance_jobs is not None:
            try:result=self.appearance_jobs.poll(self.identity_revision,source_ms)
            except Exception as error:
                self.appearance_report=dict(self.appearance_report or {},worker_error=type(error).__name__,sampling_disabled=True)
                self.appearance_failed=True
                return self.appearance_report
            self._apply_appearance_result(result,source_ms)
            if self.appearance_jobs.busy:
                if source_quiet is not True or not state.get('mouth_replaced'):self.pause_appearance_sampling()
                return dict(self.appearance_report or {},pending=True)
        if self.appearance is None and not self._prepare_appearance():
            self.appearance_failed=True
            self.appearance_report=dict(sampling_disabled=True,reason='insufficient_calibrated_anchors')
            return self.appearance_report
        if self.appearance_pause_pending:
            self.appearance.eligible_since=None;self.appearance_motion=None;self.appearance_pause_pending=False
        if source_quiet is not True or self.last_landmarks is None or not state.get('mouth_replaced'):
            self.pause_appearance_sampling()
            return dict(self.appearance_report or {},pending=False)
        landmarks=self.last_landmarks;transform=balanced_similarity(self.shape,landmarks)
        aligned=cv2.transform(landmarks[None],cv2.invertAffineTransform(transform))[0]
        residual=np.linalg.norm(aligned[ANCHORS]-self.shape[ANCHORS],axis=1)
        width=max(float(np.linalg.norm(landmarks[61]-landmarks[291])),1)
        gap=float(np.linalg.norm(landmarks[13]-landmarks[14])/width)
        width_ref=max(float(np.linalg.norm(self.shape[61]-self.shape[291])),1)
        if self.appearance_motion is None:self.appearance_motion=NeutralMotionWindow()
        ids=np.r_[ANCHORS,[50,101,205,280,330,425]]
        velocity=self.appearance_motion.observe(aligned[ids],source_ms,width_ref)
        expression=float(np.percentile(np.linalg.norm(aligned[[50,101,205,280,330,425]]-self.shape[[50,101,205,280,330,425]],axis=1),90)/width_ref)
        metadata=dict(identity_revision=self.identity_revision,source_quiet=source_quiet,gap=gap,velocity=velocity,
            registration_p90=float(np.percentile(residual,90)),sharpness=20,expression_error=expression)
        if not self.appearance.admit(source_ms,**metadata):
            self.appearance_report=self.appearance.report()
            return dict(self.appearance_report,pending=False)
        h,w=frame.shape[:2];lo=np.clip(np.floor(landmarks.min(0)).astype(int),[0,0],[w,h]);hi=np.maximum(lo,np.minimum(np.ceil(landmarks.max(0)).astype(int)+1,[w,h]))
        points=neck_controls(landmarks) if self.lower_face else landmarks.copy()
        neutral_aligned=neck_controls(aligned) if self.lower_face else aligned.copy()
        self.appearance_report=self.appearance.report()
        submitted=self.appearance_jobs.submit(self.identity_revision,source_ms,self.appearance_sampler.run,
            self.appearance,frame.copy(),points,neutral_aligned,(*lo,*hi),source_ms,metadata)
        if not submitted:self.appearance.admitted_time=None
        return dict(self.appearance_report,pending=submitted)

    def close(self):
        self._owner()
        if getattr(self,'mouth_lab',None) is not None:self.mouth_lab.close();self.mouth_lab=None
        if getattr(self,'appearance_jobs',None) is not None:
            self.appearance_jobs.close();self.appearance_jobs=None
        try:
            if self.detector is not None:
                self.detector.close()
        finally:
            self.detector = None
            try:
                if self.capture_detector is not None:
                    self.capture_detector.close()
            finally:
                self.capture_detector = None
                if self.renderer is not None and getattr(self.renderer, 'ctx', None) is not None:
                    self.renderer.ctx.release()
                    self.renderer = None


class PassiveCompositor:
    """Same owner-thread interface as CalibratedCompositor, engineering use only."""

    def __init__(self, model, width, height, fps=10, jaw_correction=False, steady=False, local_mouth_skin=False, crop_landmark_model=None, direct_mouth_sampling=False, analytic_jaw=False, landmark_delegate="cpu", deferred_calibration=False, adaptive_mouth_mask=False, progressive_appearance=False, rigid_size_gate=False, appearance_lab=False):
        self.worker = PassiveMouth(model, jaw_correction=jaw_correction, steady=steady, local_mouth_skin=local_mouth_skin,crop_landmark_model=crop_landmark_model,direct_mouth_sampling=direct_mouth_sampling,analytic_jaw=analytic_jaw,landmark_delegate=landmark_delegate,deferred_calibration=deferred_calibration,adaptive_mouth_mask=adaptive_mouth_mask,automatic_scene_reset=False,lower_face=True,progressive_appearance=progressive_appearance,rigid_size_gate=rigid_size_gate,appearance_lab=appearance_lab)
        try:
            self.width, self.height, self.fps = width, height, fps
            self.process, self.mixer = animation_pipeline(self.worker.cfg, fps, steady)
            self.silence_pose = SilencePose()
            self.neutral_frame = None
            self.composite_alpha = self.neutral_alpha = None
            self.neutral_revision = 0
            self.appearance_seen_revision=self.worker.appearance_applied_revision
            self.neutral_time = -1000
            self.identity_revision = self.worker.identity_revision
        except BaseException:
            self.worker.close()
            raise

    def sync_appearance_revision(self):
        revision=getattr(self.worker,'appearance_applied_revision',0)
        if revision==getattr(self,'appearance_seen_revision',revision):return False
        self.appearance_seen_revision=revision
        self.neutral_frame=None;self.neutral_alpha=None;self.neutral_time=-1000
        self.neutral_revision+=1
        return True

    def clear_scene(self):
        """Explicit operator reset; head movement and tracking loss keep calibration."""
        self.worker._owner()
        self.worker.reset('manual')
        self.identity_revision = self.worker.identity_revision
        self.neutral_frame = None
        self.composite_alpha = self.neutral_alpha = None
        self.neutral_revision += 1
        self.neutral_time = -1000
        self.silence_pose = SilencePose()
        return self.identity_revision

    def push_marks(self, marks):
        self.worker._owner()
        for mark in marks:
            self.mixer.push(mark['t_ms'], self.process.step(mark['weights']))
        newest = self.mixer.newest_ms()
        if newest is not None:
            self.mixer.discard_before(newest-2000)

    def render(self, bgr, source_frame_id, output_ms, source_time_ms=None, speech_active=True, source_quiet=None, appearance_time_ms=None, appearance_skip=False):
        self.worker._owner()
        if bgr.shape != (self.height, self.width, 3):
            raise ValueError('Resolution change requires passive compositor reset')
        self.mixer.discard_before(output_ms-1000)
        values = self.silence_pose.apply(self.mixer.tick(output_ms), output_ms, speech_active)
        if getattr(self.worker,'mouth_lab',None) is not None:
            # Selection-only lookahead from already processed translated marks;
            # never tick the articulation mixer a second time or inspect future source images.
            self.worker.lab_future_values=[row for stamp,row in zip(self.mixer.times,self.mixer.marks) if output_ms<stamp<=output_ms+200][:6]
        self.worker.lab_seq=int(source_frame_id)
        self.worker.lab_source_ms=float(appearance_time_ms if appearance_time_ms is not None else source_time_ms if source_time_ms is not None else source_frame_id*1000/self.fps)
        self.worker.lab_learn=not appearance_skip
        # This clock is only the monotonic tracking observation clock. Audio poses
        # use output_ms, not this source observation ID.
        image, status = self.worker.render(bgr, values, round(source_frame_id*1000/self.fps) if source_time_ms is None else round(source_time_ms), output_ms=output_ms, allow_hold=False)
        self.sync_appearance_revision()
        self.composite_alpha=(self.worker.composite_support.copy() if status.get('mouth_replaced') else None)
        if self.identity_revision != self.worker.identity_revision:
            self.identity_revision = self.worker.identity_revision
            self.neutral_frame = None
            self.neutral_revision += 1
            self.silence_pose = SilencePose()
        if not getattr(self,'moving_video',False) and status.get('mouth_replaced') and not status.get('observation_held'):
            if not np.any(values) and output_ms-self.neutral_time >= 500:
                self.neutral_frame = image
                self.neutral_alpha = self.composite_alpha
                self.neutral_time = output_ms
                self.neutral_revision += 1
            elif self.neutral_frame is None or output_ms-self.neutral_time >= 1000:
                stamp=round(source_frame_id*1000/self.fps) if source_time_ms is None else round(source_time_ms)
                neutral, neutral_state=self.worker.render(bgr,np.zeros_like(values),stamp,output_ms=output_ms,allow_hold=False)
                if neutral_state.get('mouth_replaced'):
                    self.neutral_frame=neutral
                    self.neutral_alpha=self.worker.composite_support.copy()
                    self.neutral_time=output_ms
                    self.neutral_revision+=1
        if getattr(self.worker,'progressive_appearance',False):
            old_revision=self.worker.appearance_applied_revision
            appearance_ms=appearance_time_ms if appearance_time_ms is not None else (round(source_frame_id*1000/self.fps) if source_time_ms is None else round(source_time_ms))
            if getattr(self.worker,'mouth_lab',None) is not None and (self.worker.mouth_lab.options.frozen or self.worker.mouth_lab.failed):
                status['appearance']=dict(self.worker.appearance_report or {},sampling_skipped='experiment_fault' if self.worker.mouth_lab.failed else 'frozen')
            elif appearance_skip and source_quiet is True and status.get('mouth_replaced'):
                status['appearance']=dict(self.worker.appearance_report or {},sampling_skipped='verified_flow_frame')
            else:status['appearance']=self.worker.refine_appearance(bgr,appearance_ms,source_quiet,status)
            if self.worker.appearance_applied_revision!=old_revision:
                if getattr(self.worker,'mouth_lab',None) is not None:self.worker.mouth_lab.skin_changed=True
                self.neutral_frame=None;self.neutral_alpha=None;self.neutral_revision+=1
                self.appearance_seen_revision=self.worker.appearance_applied_revision
        rendered_id = (round(status['held_source_ms']*self.fps/1000) if source_time_ms is None else None) if status.get('observation_held') else source_frame_id
        return image, dict(status, speech_active=bool(speech_active), face_detected=self.worker.last_landmarks is not None, rendered_source_frame_id=rendered_id,
                           animation_time_ms=output_ms, newest_mark_ms=self.mixer.newest_ms())

    def close(self):
        self.worker.close()


def animation_pipeline(cfg, fps, steady=False):
    """Opt-in interpolation without the extra One-Euro articulation lag.

    Mark times stay in French PCM coordinates. Future marks are buffered for
    interpolation; no arbitrary audio/video offset is applied.
    """
    from .mixer import ProcessStage, Mixer
    config = dict(cfg, interpolateMarks=True, oneEuro={}) if steady else cfg
    return ProcessStage(config), Mixer(config, fps, 40)
