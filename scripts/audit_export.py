"""Audit the staged/committed export without loading neural models or credentials."""
import ast
import json
import hashlib
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[1]
files=subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0')
files=[f for f in files if f];errors=[]
if not files:raise SystemExit('Stage the intended export first, then run this audit.')
assets=json.loads((root/'EXTRACTION.json').read_text())['reference_assets']
allowed={f'live_dub/assets/reference/{name}' for name in assets}
media=json.loads((root/'submission/media-manifest.json').read_text()) if (root/'submission/media-manifest.json').is_file() else {}
for name,entry in media.items():
    if name != 'submission/yi-demo.mp4' or name not in files or hashlib.sha256((root/name).read_bytes()).hexdigest()!=entry['sha256']:
        errors.append('Unreviewed submission media: '+name)
for name in files:
    p=root/name
    if p.is_symlink():
        errors.append('Symlink outside standalone export: '+name)
        continue
    if not p.is_file():continue
    if name.startswith(('.run/','.models/','.deps/','.build/','.venv/','training/','datasets/','weights/')) or (name.startswith('.env') and name!='.env.example'):
        errors.append('Private/runtime/training file: '+name)
    if p.suffix.lower() in {'.onnx','.ort','.task','.npz','.mp4','.mov','.webm','.pcm','.wav','.log'} or p.name.startswith('wtsn'):
        if name in media:continue
        errors.append('Model/data/log/media file: '+name)
    if p.read_bytes()[:8][4:8]==b'ORTM':errors.append('Trained ORT model magic: '+name)
    if p.suffix.lower() in {'.bin','.png','.jpg','.jpeg','.gltf'} and name not in allowed:
        errors.append('Unexpected binary/render asset: '+name)
    if p.suffix=='.py' and name.startswith('live_dub/'):
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node,ast.ImportFrom) and node.level==1:
                modules=[node.module.split('.')[0]] if node.module else [a.name for a in node.names]
                for module in modules:
                    if not (root/'live_dub'/f'{module}.py').is_file():errors.append('Missing local import: '+module)
        if '/home/ubuntu/' in p.read_text():errors.append('Host-specific runtime path: '+name)
for path in allowed:
    if path not in files:errors.append('Missing reference asset: '+path)
g=json.loads((root/'live_dub/assets/reference/VBA.gltf').read_text())
for kind in ['buffers','images']:
    for ref in g.get(kind,[]):
        if 'uri' in ref and not (root/'live_dub/assets/reference'/ref['uri']).is_file():errors.append('Missing glTF dependency')
if errors:raise SystemExit('\n'.join(errors))
print(f'Export audit passed: {len(files)} tracked files; {len(allowed)} declared reference assets; no trained-model/training/private-runtime files; reviewed submission media permitted.')
