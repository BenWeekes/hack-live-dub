"""Build one portable HTML presentation with the reviewed team demo embedded."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--out', type=Path, default=root / '.build/submission/live-dub.html')
args = p.parse_args()
name = 'submission/yi-demo.mp4'
manifest = json.loads((root / 'submission/media-manifest.json').read_text())
video = (root / name).read_bytes()
if hashlib.sha256(video).hexdigest() != manifest[name]['sha256']:
    raise SystemExit('Demo changed; review it and update the media manifest before exporting.')
html = (root / 'live_dub/web/pitch.html').read_text()
sources = '<source src="data:video/mp4;base64,' + base64.b64encode(video).decode() + '" type="video/mp4">'
html, count = re.subn(r'<source\b[^>]*>(?:<source\b[^>]*>)*', lambda _: sources, html, count=1)
if count != 1:
    raise SystemExit('Expected exactly one demo video element.')
args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(html)
print(f'Portable pitch: {args.out}; {args.out.stat().st_size:,} bytes; embedded reviewed demo.')
