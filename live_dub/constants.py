"""Paths, material names and engine constants shared by every module."""
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent   # the repo: config.json, assets/
BUNDLE_ROOT = HERE / 'assets'    # one folder per avatar; the folder name is the avatar
FACE_MATS = {'Std_Skin_Head', 'OpaqueMat'}
SKIN_MATS = {'Std_Skin_Head'}
OPAQUE_MATS = {'OpaqueMat'}
BLUR_MAT = 'BlurMat'
MOUTH_MATS = {'MouthMat'}
BAG_MATS = {'MouthBagMat'}
OCCLUDER_MAT = 'MouthBagOccluder'
# the webgl-3d-assets clone: avatar-config paths such as Face.Mask (/assets/...) resolve here
ASSETS_REPO = HERE.parent / 'webgl-3d-assets'
# --live-track's face detector: the LivePortrait checkout in auto-vba-pipeline
DETECTOR_ROOT = HERE.parent / 'auto-vba-pipeline/image-preprocess/image-editing'
# OpenCV camera <-> engine (three.js) camera: a rotation of -pi about X; its own inverse.
# The tracking's `trans` is the engine head pose, V_T @ [R | t].
V_T = np.diag([1.0, -1.0, -1.0, 1.0])
ENGINE_FRAME_MS = 16.67          # MaxVelocity is quoted per this interval
DISPATCH_UPDATE_LAG_MS = 1.2     # Animator advances its tweens ~1.1 ms after BSMixer ticks
