"""Compare native/WebGL replay PNGs; no perceptual or live-performance claim."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np


def compare(root,*,verbose=True):
    cv2.setNumThreads(1);rows=[]
    for frame in (0,166,443):
        a=cv2.imread(str(root/f'parity-{frame}.png'));b=cv2.imread(str(root/f'browser-{frame}.png'))
        if a is None or b is None or a.shape!=b.shape:raise ValueError('Missing/mismatched parity images')
        d=np.abs(a.astype('f4')-b);large=d.max(2)>10
        foreground=(a.max(2)>3)|(b.max(2)>3)
        rows.append(dict(frame=frame,mean_abs_rgb=float(d.mean()),p99=float(np.percentile(d,99)),
                         foreground_pixels=int(foreground.sum()),
                         foreground_mean_abs_rgb=float(d[foreground].mean()) if foreground.any() else None,foreground_p99=float(np.percentile(d[foreground],99)) if foreground.any() else None,
                         max=float(d.max()),large_error_pixels=int(large.sum()),exact_pixel_fraction=float((d==0).all(2).mean())))
    passed=all(r['foreground_pixels']>0 and r['mean_abs_rgb']<.1 and r['p99']<=1 and r['large_error_pixels']<=20 and r['exact_pixel_fraction']>.9 for r in rows)
    bundle_hash=json.loads((root/'bundle-sha256.json').read_text())['sha256']
    browser_hash=json.loads((root/'browser-check.json').read_text())['bundle_sha256']
    if bundle_hash!=browser_hash:raise ValueError('Parity PNG exports belong to another bundle')
    report=dict(kind='bounded whole-frame parity including black background; not bitwise identity or visual-quality approval',bundle_sha256=bundle_hash,
                gate='Whole frame: mean <0.1/255; p99 <=1/255; <=20 pixels above10/255; >90% exact pixels',passed=passed,rows=rows)
    (root/'parity-check.json').write_text(json.dumps(report,indent=2)+'\n')
    if verbose:print(json.dumps(report,indent=2))
    if not passed:raise SystemExit('Parity diagnostic exceeded its declared bounds')


if __name__=='__main__':
    if 'mouth-live.slice' not in Path('/proc/self/cgroup').read_text():raise SystemExit('Use mouth-live.slice')
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True)
    compare(parser.parse_args().root)
