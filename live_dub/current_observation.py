"""Recover current-frame registration from bounded, full-detection references."""
import cv2
from .passive_mouth import track_observation


def current_landmarks(image, direct, references, admit=lambda points: True):
    """Prefer an admitted exact detection, otherwise independently track references.

    References are full detections, never flow-derived observations. Every candidate
    is verified against this image and the compositor's normal registration gates.
    No neighbour image pixels are returned or used as replacement colour.
    """
    if direct is not None and admit(direct):return direct,False,0
    gray=None;attempts=0
    for before,points in references[:3]:
        if points is None:continue
        if gray is None:gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        attempts+=1
        candidate=track_observation(cv2.cvtColor(before,cv2.COLOR_BGR2GRAY),gray,points)
        if candidate is not None and admit(candidate):return candidate,True,attempts
    return None,False,attempts
