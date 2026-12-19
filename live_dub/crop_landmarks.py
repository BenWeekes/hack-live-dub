"""Opt-in 192px crop landmarks, reusing livetrack.py's CPU geometry.

A full-frame BlazeFace check runs on EVERY new observation and requires exactly
one detection. The small legacy 468-point model then follows a tracked crop;
there is no skipped multi-face gate or per-presenter preparation.
"""
import math
from pathlib import Path
import zipfile
import cv2
import numpy as np


def crop_transform(centre, side, angle):
    if not np.isfinite([*centre,side,angle]).all() or side < 2:
        raise ValueError('Invalid crop geometry')
    matrix=cv2.getRotationMatrix2D(tuple(map(float,centre)),math.degrees(angle),192/side)
    matrix[:,2]+=[96-centre[0],96-centre[1]]
    return matrix


def crop_from_landmarks(points):
    angle=math.atan2(points[263,1]-points[33,1],points[263,0]-points[33,0])
    c,s=math.cos(-angle),math.sin(-angle)
    rotation=np.array([[c,-s],[s,c]])
    q=points@rotation.T
    low,high=q.min(0),q.max(0)
    return crop_transform(rotation.T@((low+high)/2),float(max(high-low))*1.5,angle)


class CropLandmarks:
    """Past-frame crop tracking plus a full-frame single-face check each call."""
    def __init__(self, task_model, landmark_model, video=True):
        import mediapipe as mp
        from ai_edge_litert.interpreter import Interpreter
        self.mp=mp;self.video=video;self.previous=None;self.detector=None
        self.last_faces=0;self.last_presence=0.
        try:
            with zipfile.ZipFile(task_model) as archive:
                info=archive.getinfo('face_detector.tflite')
                if info.file_size > 1024*1024:
                    raise ValueError('Oversized embedded face detector')
                model=archive.read(info)
            self.detector=mp.tasks.vision.FaceDetector.create_from_options(
                mp.tasks.vision.FaceDetectorOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_buffer=model),
                    min_detection_confidence=.7))
            if not 0 < Path(landmark_model).stat().st_size <= 4*1024*1024:
                raise ValueError('Oversized crop landmark model')
            self.interpreter=Interpreter(model_path=str(landmark_model),num_threads=1)
            self.interpreter.allocate_tensors()
            inputs=self.interpreter.get_input_details();outputs=self.interpreter.get_output_details()
            if len(inputs)!=1 or list(inputs[0]['shape'])!=[1,192,192,3] or inputs[0]['dtype']!=np.float32:
                raise ValueError('Expected legacy float32 192px landmark model')
            if sorted(int(np.prod(d['shape'])) for d in outputs)!=[1,1404] or any(d['dtype']!=np.float32 for d in outputs):
                raise ValueError('Unexpected crop model output geometry')
            self.input=inputs[0]['index'];self.outputs={d['name']:d['index'] for d in outputs}
            if not {'conv2d_21','conv2d_31'} <= self.outputs.keys():
                raise ValueError('Unexpected crop landmark model outputs')
        except BaseException:
            self.close();raise

    def _landmarks(self,rgb,matrix):
        crop=cv2.warpAffine(rgb,matrix,(192,192),borderMode=cv2.BORDER_CONSTANT)
        self.interpreter.set_tensor(self.input,crop[None].astype(np.float32)/255)
        self.interpreter.invoke()
        logit=float(self.interpreter.get_tensor(self.outputs['conv2d_31']).ravel()[0])
        presence=1/(1+math.exp(-float(np.clip(logit,-80,80))))
        points=self.interpreter.get_tensor(self.outputs['conv2d_21']).reshape(468,3)[:,:2]
        points=cv2.transform(points[None],cv2.invertAffineTransform(matrix))[0]
        return points.astype(np.float32),presence

    def detect(self,bgr,timestamp_ms=0):
        rgb=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)
        result=self.detector.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB,data=rgb))
        self.last_faces=len(result.detections);self.last_presence=0.
        if self.last_faces!=1:
            self.reset();return None
        detection=result.detections[0];box=detection.bounding_box
        centre=np.array([box.origin_x+box.width/2,box.origin_y+box.height/2])
        side=float(max(box.width,box.height))*1.5
        if self.previous is not None:
            # A detection moving far away must reacquire rather than following a
            # stale crop, even if the old model gives a high presence score.
            pc=(self.previous.min(0)+self.previous.max(0))/2
            previous_side=float(max(np.ptp(self.previous,axis=0)))*1.5
            if np.linalg.norm(pc-centre) < side*.3 and .5*side < previous_side < 2*side:
                points,presence=self._landmarks(rgb,crop_from_landmarks(self.previous))
                if presence>=.7 and np.isfinite(points).all():
                    self.previous=points;self.last_presence=presence;return points
        k=detection.keypoints
        angle=math.atan2((k[1].y-k[0].y)*bgr.shape[0],(k[1].x-k[0].x)*bgr.shape[1])
        points,presence=self._landmarks(rgb,crop_transform(centre,side,angle))
        self.last_presence=presence
        if presence < .7 or not np.isfinite(points).all():
            self.reset();return None
        self.previous=points if self.video else None
        return points

    def reset(self):
        self.previous=None

    def close(self):
        if self.detector is not None:
            self.detector.close();self.detector=None
        self.interpreter=None
