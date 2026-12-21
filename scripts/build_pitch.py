"""Build one portable HTML presentation with all five selected videos embedded."""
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
def embed(match):
    attribute, name = match.groups()
    if not re.fullmatch(r'review/ben2-20261219/(?:source|freeze-v1-palabra-de-6s|buffer6-fit15-palabra-fr|stable-v1-palabra-es)\.(?:jpg|mp4)', name):
        raise SystemExit('Unexpected pitch media reference: ' + name)
    path = root / '.run/reviews' / name.removeprefix('review/')
    mime = 'video/mp4' if path.suffix == '.mp4' else 'image/jpeg'
    return attribute + '="data:' + mime + ';base64,' + base64.b64encode(path.read_bytes()).decode() + '"'
html, count = re.subn(r'(src|poster)="(review/[^\"]+)"', embed, html)
if count != 12:
    raise SystemExit('Expected four comparison videos, four posters and four product stills.')
script = (root / 'live_dub/web/review-player.js').read_text()
html = html.replace('<script src="review-player.js" defer></script>', '<script>' + script + '</script>')
args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(html)
print(f'Portable pitch: {args.out}; {args.out.stat().st_size:,} bytes; five videos embedded.')
