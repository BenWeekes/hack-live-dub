"""Bounded, local neutral material previews; metadata stays separate from images."""
from pathlib import Path
import cv2
import numpy as np


class AppearanceHistory:
    def __init__(self,directory,limit=24):
        self.directory=Path(directory);self.limit=limit
        self.entries=[];self.seen=set();self.error=None

    def observe(self,worker,source_ms):
        if len(self.entries)>=self.limit or getattr(worker,'samples',0)<8:return
        cached=getattr(worker,'pose_cache',None)
        if not cached or not cached[3]:return
        identity=int(worker.identity_revision);revision=int(getattr(worker,'appearance_applied_revision',0))
        key=(identity,revision)
        if key in self.seen:return
        image=cached[2];points=worker.reference
        # A consistent canonical lower-face crop, never source body/head movement.
        width=max(1,float(np.linalg.norm(points[61]-points[291])))
        center=(points[61]+points[291])/2
        x0=max(0,round(center[0]-width*1.1));x1=min(image.shape[1],round(center[0]+width*1.1))
        y0=max(0,round(points[2][1]-width*.2));y1=min(image.shape[0],round(points[152][1]+width*.25))
        if x1<=x0 or y1<=y0:return
        crop=cv2.resize(image[y0:y1,x0:x1],(256,256),interpolation=cv2.INTER_AREA)
        success,encoded=cv2.imencode('.jpg',crop,[cv2.IMWRITE_JPEG_QUALITY,92])
        if not success:return
        self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        index=len(self.entries);path=self.directory/f'{index}.jpg'
        path.write_bytes(encoded.tobytes());path.chmod(0o600)
        self.entries.append(dict(index=index,identity=identity,revision=revision,source_ms=round(source_ms,1),
            label='Initial calibrated appearance' if revision==0 else f'Accepted skin update {revision}',
            kind='neutral canonical material preview'))
        self.seen.add(key)

    def capture(self,worker,source_ms):
        if self.error:return
        try:self.observe(worker,source_ms)
        except Exception as error:self.error=type(error).__name__

    def report(self):
        return dict(entries=list(self.entries),limit=self.limit,error=self.error,
            meaning='Neutral rendered material previews; snapshots are not proof of improvement')
