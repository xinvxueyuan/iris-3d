"""Package V31 UV repair and corrected area audits. Defaults to a plan."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, ImageChops, ImageStat

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--execute',action='store_true')
args=parser.parse_args()
core_src=root/'build'/'core-v31-uv'
mmd_src=root/'build'/'mmd-v31-uv-repair'
out=root/'assets'/'V31'
pmx_parser=root.parent.parent/'work'/'mmd'/'mmd_tools'/'core'/'pmx'/'__init__.py'
required=[core_src/n for n in ('Iris-Production-V31.blend','Iris-Production-V31.glb',
                               'quality-report.json','gltf-validation.json')]
required += [mmd_src/k/'Iris-V31.pmx' for k in ('standard','physics')]
required += [mmd_src/n for n in ('pmx-audit.json','expression-parity.json','Check.json','Reach.json','repair-plan.json')]
required += [mmd_src/'preview-head'/n for n in ('front.png','side.png')]
required += [root/'build'/'v31-core-uv-audit.log',pmx_parser]
for path in required:
    if not path.is_file(): raise SystemExit(f'Missing input {path}')
if not args.execute:
    print(f'Preview only: read {len(required)} inputs, create {out}. Pass --execute.')
    raise SystemExit(0)
if out.exists(): raise SystemExit(f'Refusing to overwrite {out}')
core=out/'Core'; core.mkdir(parents=True)
for path in required[:4]: shutil.copy2(path,core/path.name)
shutil.copy2(mmd_src/'expression-parity.json',core/'expression-parity.json')
shutil.copy2(root/'assets'/'V30'/'Core'/'rig-weight-audit.json',core/'rig-weight-audit.json')
log=(root/'build'/'v31-core-uv-audit.log').read_text(encoding='utf-8-sig')
line=next(x for x in log.splitlines() if 'CORE_CROWN_UV ' in x)
(core/'crown-uv-audit.json').write_text(json.dumps(json.loads(line.split('CORE_CROWN_UV ',1)[1]),indent=2),encoding='utf-8')
mmd=out/'MMD'; mmd.mkdir()
for kind in ('standard','physics'): shutil.copytree(mmd_src/kind,mmd/kind)
shutil.copy2(mmd_src/'physics'/'Iris-V31.pmx',mmd/'Iris-V31.pmx')
shutil.copytree(mmd_src/'physics'/'tex',mmd/'tex')
for name in ('Check','Reach'):
    shutil.copy2(root/'assets'/'V30'/'MMD'/f'{name}.vmd',mmd/f'{name}.vmd')
    data=json.loads((mmd_src/f'{name}.json').read_text(encoding='utf-8'))
    data['model']='physics/Iris-V31.pmx'; data['motion']=f'{name}.vmd'
    (mmd/'physics-check').mkdir(exist_ok=True)
    (mmd/'physics-check'/f'{name}.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
for name in ('pmx-audit.json','repair-plan.json','expression-parity.json'):
    shutil.copy2(mmd_src/name,mmd/name)
lines=subprocess.check_output([sys.executable,str(root/'tools'/'audit_crown_uv.py'),
    '--pmx',str(mmd_src/'standard'/'Iris-V31.pmx'),'--parser',str(pmx_parser),
    '--overlaps','--details'],text=True).splitlines()
(mmd/'crown-uv-audit.json').write_text(json.dumps([ast.literal_eval(x) for x in lines],indent=2),encoding='utf-8')
shutil.copytree(mmd_src/'preview-head',mmd/'preview'/'head')
comparison={}
for view in ('front','side'):
    a=Image.open(root/'assets'/'V30'/'MMD'/'preview'/'head'/f'{view}.png').convert('RGB')
    b=Image.open(mmd_src/'preview-head'/f'{view}.png').convert('RGB')
    diff=ImageChops.difference(a,b)
    comparison[view]={'mean_rgb_difference':ImageStat.Stat(diff).mean,
                      'pixels_max_channel_difference_above_12':sum(max(p)>12 for p in diff.getdata())}
(mmd/'preview-difference.json').write_text(json.dumps(comparison,indent=2),encoding='utf-8')
(core/'README.txt').write_text(
    'Iris V31 Core retains V30 geometry and UVs. Crown UV areas were recomputed '
    'in double precision. The GLB is byte identical to V30.\n',encoding='utf-8')
(mmd/'README.txt').write_text(
    'Iris V31 MMD repairs six crown atlas intersections by relocating five faces '
    'and copying their texels. Check and Reach were simulated in MMD Tools. '
    'Native MMD playback remains unverified.\n',encoding='utf-8')
(out/'README.txt').write_text('Iris V31 Core and MMD UV candidate. V30 remains the baseline.\n',encoding='utf-8')
def manifest(folder):
    target=folder/'SHA256SUMS'; rows=[]
    for p in sorted(p for p in folder.rglob('*') if p.is_file() and p!=target):
        with p.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {p.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows)+'\n',encoding='ascii')
for folder in (core,mmd,out): manifest(folder)
print('Packaged',out)
