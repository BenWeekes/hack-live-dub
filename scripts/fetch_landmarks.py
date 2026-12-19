"""Fetch only the public MediaPipe landmark model; never fetch an A2C model."""
from pathlib import Path
from urllib.request import urlretrieve
path=Path('.models/face_landmarker.task');path.parent.mkdir(exist_ok=True)
url='https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'
if not path.exists():urlretrieve(url,path)
print(path)
