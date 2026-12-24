"""Package the V28 crown UV candidates. Defaults to a read-only plan."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
core_src = root/'build'/'core-v28-bake-uv'
mmd_src = root/'build'/'mmd-v28-atlas'
out = root/'assets'/'V28'
required = [core_src/n for n in ('Iris-Production-V28.blend','Iris-Production-V28.glb',
                                  'quality-report.json','gltf-validation.json')]
required += [mmd_src/n for n in ('pmx-audit.json','expression-parity.json','Check.json','Reach.json')]
required += [mmd_src/k/'Iris-V28.pmx' for k in ('standard','physics')]
required += [mmd_src/'preview-head'/n for n in ('front.png','side.png')]
required += [root/'build'/'v28-core-uv-audit.log']
for path in required:
    if not path.is_file():
        raise SystemExit(f'Missing input {path}')
if not args.execute:
    print(f'Preview only: read {len(required)} inputs and create {out}. Pass --execute.')
    raise SystemExit(0)
if out.exists():
    raise SystemExit(f'Refusing to overwrite {out}')
core = out/'Core'
core.mkdir(parents=True)
for path in required[:4]:
    shutil.copy2(path,core/path.name)
shutil.copy2(mmd_src/'expression-parity.json',core/'expression-parity.json')
shutil.copy2(root/'assets'/'V25'/'Core'/'rig-weight-audit.json',core/'rig-weight-audit.json')
mmd = out/'MMD'
mmd.mkdir()
for kind in ('standard','physics'):
    shutil.copytree(mmd_src/kind,mmd/kind)
shutil.copy2(mmd_src/'physics'/'Iris-V28.pmx',mmd/'Iris-V28.pmx')
shutil.copytree(mmd_src/'physics'/'tex',mmd/'tex')
for name in ('Check','Reach'):
    shutil.copy2(root/'assets'/'V25'/'MMD'/f'{name}.vmd',mmd/f'{name}.vmd')
    data=json.loads((mmd_src/f'{name}.json').read_text(encoding='utf-8'))
    data['model']='physics/Iris-V28.pmx'; data['motion']=f'{name}.vmd'
    (mmd/'physics-check').mkdir(exist_ok=True)
    (mmd/'physics-check'/f'{name}.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
shutil.copy2(mmd_src/'pmx-audit.json',mmd/'pmx-audit.json')
shutil.copytree(mmd_src/'preview-head',mmd/'preview'/'head')
line = next(line for line in (root/'build'/'v28-core-uv-audit.log').read_text(encoding='utf-8-sig').splitlines()
            if 'CORE_CROWN_UV ' in line)
core_audit = json.loads(line.split('CORE_CROWN_UV ',1)[1])
(core/'crown-uv-audit.json').write_text(json.dumps(core_audit,indent=2),encoding='utf-8')
result = subprocess.check_output([sys.executable,str(root/'tools'/'audit_crown_uv.py'),
    '--pmx',str(mmd_src/'standard'/'Iris-V28.pmx'),'--parser',
    str(root.parent.parent/'work'/'mmd'/'mmd_tools'/'core'/'pmx'/'__init__.py'),'--overlaps'],text=True)
(mmd/'crown-uv-audit.json').write_text(json.dumps([ast.literal_eval(x) for x in result.splitlines()],indent=2),encoding='utf-8')
(core/'README.txt').write_text(
    'Iris V28 Core candidate. UVMap remains the display UV. Hair_3 has a separate '
    'UV_Crown_Bake layer for texture baking. The layer has two near-zero area faces '
    'at the audit threshold.\n',encoding='utf-8')
(mmd/'README.txt').write_text(
    'Iris V28 MMD candidate. Hair_3 uses a baked 1024 square crown atlas. '
    'Standard and physics PMX share geometry. Check and Reach were simulated in MMD Tools. '
    'Native MMD playback remains unverified.\n',encoding='utf-8')
(out/'README.txt').write_text('Iris V28 crown UV candidate. V25 remains the display baseline.\n',encoding='utf-8')
def manifest(folder):
    target=folder/'SHA256SUMS'
    rows=[]
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p != target):
        with path.open('rb') as stream:
            digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows)+'\n',encoding='ascii')
for folder in (core,mmd,out):
    manifest(folder)
print('Packaged',out)
