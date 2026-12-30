"""Pin the previous visual browser test from this repository's own commit."""
from pathlib import Path
import subprocess
import hashlib
import json

root=Path(__file__).resolve().parents[1]
revision='9aae0fa'
target=root/'.run/browser-baselines'/revision
target.mkdir(parents=True,exist_ok=True)
names=subprocess.check_output(['git','ls-tree','--name-only',revision+':live_dub/web'],cwd=root,text=True).splitlines()
manifest={}
for name in names:
    if not name.startswith('browser-') or not name.endswith(('.js','.html')):continue
    data=subprocess.check_output(['git','show',revision+':live_dub/web/'+name],cwd=root)
    if name=='browser-test.html':
        data=data.replace(b'<body>',b'<body><p>Pinned browser baseline 9aae0fa - <a href="../../browser-test.html#appearance">Current browser test</a></p>',1)
    (target/name).write_bytes(data)
    manifest[name]=hashlib.sha256(data).hexdigest()
(target/'manifest.json').write_text(json.dumps(manifest,indent=2))
print('Prepared pinned browser baseline',revision)
