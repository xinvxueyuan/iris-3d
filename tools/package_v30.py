"""Package the V30 crown shoulder candidate. Defaults to a read-only plan."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--execute',action='store_true')
args=parser.parse_args()
core_src=root/'build'/'core-v30-shoulders'
mmd_src=root/'build'/'mmd-v30-shoulders'
out=root/'assets'/'V30'
required=[core_src/n for n in ('Iris-Production-V30.blend','Iris-Production-V30.glb',
                                'quality-report.json','gltf-validation.json')]
required += [mmd_src/k/'Iris-V30.pmx' for k in ('standard','physics')]
required += [mmd_src/n for n in ('pmx-audit.json','expression-parity.json','Check.json','Reach.json')]
required += [mmd_src/'preview-head'/n for n in ('front.png','side.png')]
for p in required:
    if not p.is_file(): raise SystemExit(f'Missing input {p}')
if not args.execute:
    print(f'Preview only: read {len(required)} inputs, create {out}. Pass --execute.')
    raise SystemExit(0)
if out.exists(): raise SystemExit(f'Refusing to overwrite {out}')
core=out/'Core'; core.mkdir(parents=True)
for p in required[:4]: shutil.copy2(p,core/p.name)
shutil.copy2(mmd_src/'expression-parity.json',core/'expression-parity.json')
for name in ('rig-weight-audit.json','crown-uv-audit.json'):
    shutil.copy2(root/'assets'/'V28'/'Core'/name,core/name)
mmd=out/'MMD'; mmd.mkdir()
for kind in ('standard','physics'): shutil.copytree(mmd_src/kind,mmd/kind)
shutil.copy2(mmd_src/'physics'/'Iris-V30.pmx',mmd/'Iris-V30.pmx')
shutil.copytree(mmd_src/'physics'/'tex',mmd/'tex')
for name in ('Check','Reach'):
    shutil.copy2(root/'assets'/'V28'/'MMD'/f'{name}.vmd',mmd/f'{name}.vmd')
    data=json.loads((mmd_src/f'{name}.json').read_text(encoding='utf-8'))
    data['model']='physics/Iris-V30.pmx'; data['motion']=f'{name}.vmd'
    (mmd/'physics-check').mkdir(exist_ok=True)
    (mmd/'physics-check'/f'{name}.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
shutil.copy2(mmd_src/'pmx-audit.json',mmd/'pmx-audit.json')
shutil.copy2(root/'assets'/'V28'/'MMD'/'crown-uv-audit.json',mmd/'crown-uv-audit.json')
shutil.copytree(mmd_src/'preview-head',mmd/'preview'/'head')
cmd=[sys.executable,str(root/'tools'/'audit_crown_render.py')]
paths=[root/'assets'/'V28'/'MMD'/'preview'/'head'/n for n in ('front.png','side.png')]
paths += [mmd_src/'preview-head'/n for n in ('front.png','side.png')]
lines=subprocess.check_output(cmd+[str(p) for p in paths],text=True).splitlines()
metrics=[ast.literal_eval(line[line.index('{'):]) for line in lines]
(mmd/'crown-silhouette-audit.json').write_text(json.dumps(
    dict(zip(('V28_front','V28_side','V30_front','V30_side'),metrics)),indent=2),encoding='utf-8')
(core/'README.txt').write_text(
    'Iris V30 Core candidate. The upper crown shoulders are lowered smoothly while '
    'the center height is retained. The V28 UV layers and topology are preserved.\n',encoding='utf-8')
(mmd/'README.txt').write_text(
    'Iris V30 MMD candidate. Standard and physics PMX share the crown geometry. '
    'Check and Reach were simulated in MMD Tools. Native MMD playback remains unverified.\n',encoding='utf-8')
(out/'README.txt').write_text('Iris V30 Core and MMD crown shoulder candidate. V28 remains the baseline.\n',encoding='utf-8')
def manifest(folder):
    target=folder/'SHA256SUMS'; rows=[]
    for p in sorted(p for p in folder.rglob('*') if p.is_file() and p!=target):
        with p.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {p.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows)+'\n',encoding='ascii')
for folder in (core,mmd,out): manifest(folder)
print('Packaged',out)
