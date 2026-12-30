"""Bounded, local neutral material previews; metadata stays separate from images."""
from pathlib import Path
import cv2
import numpy as np


class AppearanceHistory:
    def __init__(self,directory,limit=48):
        self.directory=Path(directory);self.limit=limit
        self.entries=[];self.seen=set();self.keys={};self.error=None;self.generation=0;self.next_index=0;self.protected=set()

    def path(self,index):return self.directory/(f'{self.generation}-{index}.jpg' if self.generation else f'{index}.jpg')

    def clear(self):
        for entry in self.entries:self.path(entry['index']).unlink(missing_ok=True)
        self.entries.clear();self.seen.clear();self.keys.clear();self.protected.clear();self.error=None;self.generation+=1;self.next_index=0

    def add(self,image,metadata,key):
        if key in self.seen:return
        success,encoded=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,92])
        if not success:return
        self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        if len(self.entries)>=self.limit:
            available=[e for e in self.entries if e.get('donor_id') not in self.protected and not (e.get('kind')=='neutral canonical material preview' and e.get('revision')==0)]
            old=(available or self.entries)[0];self.entries.remove(old);self.path(old['index']).unlink(missing_ok=True)
            self.seen.discard(self.keys.pop(old['index'],None))
        index=self.next_index;self.next_index+=1;path=self.path(index)
        path.write_bytes(encoded.tobytes());path.chmod(0o600)
        self.entries.append(dict(index=index,**metadata));self.seen.add(key);self.keys[index]=key

    def observe(self,worker,source_ms):
        lab=getattr(worker,'mouth_lab',None)
        self.protected=set(lab.bank.active) if lab is not None and hasattr(lab,'bank') else set()
        if lab is not None:
            while lab.history_pending:
                entry=lab.history_pending.popleft();o=entry['observation']
                if o.identity!=worker.identity_revision:continue
                self.add(o.image,dict(identity=o.identity,revision=entry['id'],source_ms=round(o.source_ms,1),
                    seq=o.seq,donor_id=entry['id'],label=('Closed' if entry['bin']==0 else 'Open')+' source mouth',
                    kind='source observation',mouth_state='closed' if entry['bin']==0 else 'open',
                    native_width=round(o.native_width,1),gap=round(o.descriptor['gap'],3),
                    regions={k:dict(rgb=[round(float(v),1) for v in r['bgr'][::-1]],pixels=r['pixels']) for k,r in o.regions.items()}),
                    ('source',o.identity,entry['id']))
        if getattr(worker,'samples',0)<8:return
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
        self.add(crop,dict(identity=identity,revision=revision,source_ms=round(source_ms,1),
            label='Initial calibrated appearance' if revision==0 else f'{getattr(worker,"appearance_revision_kind","Accepted skin update")} {revision}',
            kind='neutral canonical material preview'),key)

    def capture(self,worker,source_ms):
        if self.error:return
        try:self.observe(worker,source_ms)
        except Exception as error:self.error=type(error).__name__

    def report(self):
        return dict(entries=list(self.entries),limit=self.limit,error=self.error,generation=self.generation,
            meaning='Source observations and rendered material revisions are distinct; images are not proof of improvement')
