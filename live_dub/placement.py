"""Physical face-size evidence independent of current lip articulation."""
import numpy as np


def registration_width(landmarks, neutral, transform, samples, *, rigid=False):
    measured=float(np.linalg.norm(landmarks[61]-landmarks[291]))
    if not np.isfinite(measured):return 0.
    if not rigid or samples<8:
        return measured
    if neutral is None or transform is None:return 0.
    # The caller supplies the same admitted rigid similarity used for placement.
    scale=float(np.linalg.norm(np.asarray(transform)[:,0]))
    width=float(np.linalg.norm(neutral[61]-neutral[291]))*scale
    # Provisional corruption guard, distinct from physical face-size admission.
    # Do not let an implausibly collapsed contour bypass current-image checks.
    return width if np.isfinite(width) and measured>=23 and measured>=width*.70 else 0.
