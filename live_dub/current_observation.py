"""Recover current-frame registration from bounded, full-detection references."""
import cv2
import itertools
import numpy as np
from .passive_mouth import ANCHORS,track_observation


def observations_agree(direct,candidate):
    """A rejected visible pose may not be replaced by a frontal neighbour's pose."""
    width=np.linalg.norm(direct[61]-direct[291])
    tolerance=max(2,min(4,width*.08))
    return bool(np.percentile(np.linalg.norm(direct[ANCHORS]-candidate[ANCHORS],axis=1),90)<=tolerance
        and abs(np.linalg.norm(candidate[61]-candidate[291])-width)<=max(2,width*.15))


def current_landmarks(image, direct, references, admit=lambda points: True):
    """Prefer an admitted exact detection, otherwise independently track references.

    References are full detections, never flow-derived observations. Every candidate
    is verified against this image and the compositor's normal registration gates.
    No neighbour image pixels are returned or used as replacement colour.
    """
    if direct is not None and (np.shape(direct)!=(468,2) or not np.isfinite(direct).all()):direct=None
    if direct is not None and admit(direct):return direct,False,0
    gray=None;attempts=0
    for before,points in itertools.islice(references,3):
        if points is None:continue
        if gray is None:gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        attempts+=1
        candidate=track_observation(cv2.cvtColor(before,cv2.COLOR_BGR2GRAY),gray,points)
        if candidate is not None and admit(candidate) and (direct is None or observations_agree(direct,candidate)):
            return candidate,True,attempts
    return None,False,attempts
