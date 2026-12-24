"""Package the V32 crown UV repair. Defaults to a read-only plan."""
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
core_src=root/'build'/'core-v32-uv'
mmd_src=root/'build'/'mmd-v32-uv'
out=root/'assets'/'V32'
pmx_parser=root.parent.parent/'work'/'mmd'/'mmd_tools'/'core'/'pmx'/'__init__.py'
required=[core_src/n for n in ('Iris-Production-V32.blend','Iris-Production-V32.glb',
                                'gltf-validation.json','repair-plan.json')]
required += [mmd_src/k/'Iris-V32.pmx' for k in ('standard','physics')]
required += [mmd_src/n for n in ('pmx-audit.json','expression-parity.json','Check.json','Reach.json')]
required += [mmd_src/'preview-head'/n for n in ('front.png','side.png')]
required += [root/'build'/'v32-core-overlap.log',root/'build'/'v32-core-uv.log',pmx_parser]
for p in required:
    if not p.is_file(): raise SystemExit(f'Missing input {p}')
if not args.execute:
    print(f'Preview only: read {len(required)} inputs, create {out}. Pass --execute.')
    raise SystemExit(0)
if out.exists(): raise SystemExit(f'Refusing to overwrite {out}')
core=out/'Core'; core.mkdir(parents=True)
for p in required[:3]: shutil.copy2(p,core/p.name)
shutil.copy2(core_src/'repair-plan.json',core/'repair-plan.json')
shutil.copy2(mmd_src/'expression-parity.json',core/'expression-parity.json')
shutil.copy2(root/'assets'/'V31'/'Core'/'rig-weight-audit.json',core/'rig-weight-audit.json')
for logfile,marker,name in (
    ('v32-core-overlap.log','CORE_CROWN_OVERLAP ','crown-uv-overlap.json'),
    ('v32-core-uv.log','CORE_CROWN_UV ','crown-uv-audit.json')):
    line=next(x for x in (root/'build'/logfile).read_text(encoding='utf-8-sig').splitlines() if x.startswith(marker))
    (core/name).write_text(json.dumps(json.loads(line[len(marker):]),indent=2),encoding='utf-8')
(core/'quality-report.json').write_text(json.dumps({
    'version':'V32','source':'V31','geometry_changed':False,'display_uv_changed':False,
    'operation':'repair intersecting Hair_3 bake UV polygons','repair_plan':'repair-plan.json'},indent=2),encoding='utf-8')
mmd=out/'MMD'; mmd.mkdir()
for kind in ('standard','physics'): shutil.copytree(mmd_src/kind,mmd/kind)
shutil.copy2(mmd_src/'physics'/'Iris-V32.pmx',mmd/'Iris-V32.pmx')
shutil.copytree(mmd_src/'physics'/'tex',mmd/'tex')
for name in ('Check','Reach'):
    shutil.copy2(mmd_src/f'{name}.vmd',mmd/f'{name}.vmd')
    data=json.loads((mmd_src/f'{name}.json').read_text(encoding='utf-8'))
    data['model']='physics/Iris-V32.pmx'; data['motion']=f'{name}.vmd'
    (mmd/'physics-check').mkdir(exist_ok=True)
    (mmd/'physics-check'/f'{name}.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
for name in ('pmx-audit.json','expression-parity.json'): shutil.copy2(mmd_src/name,mmd/name)
lines=subprocess.check_output([sys.executable,str(root/'tools'/'audit_crown_uv.py'),
    '--pmx',str(mmd_src/'standard'/'Iris-V32.pmx'),'--parser',str(pmx_parser),
    '--overlaps','--details'],text=True).splitlines()
(mmd/'crown-uv-audit.json').write_text(json.dumps([ast.literal_eval(x) for x in lines],indent=2),encoding='utf-8')
shutil.copytree(mmd_src/'preview-head',mmd/'preview'/'head')
shutil.copy2(root/'assets'/'V30'/'MMD'/'crown-silhouette-audit.json',mmd/'crown-silhouette-audit.json')
(core/'README.txt').write_text('Iris V32 Core. The bake UV layer repairs intersecting crown polygons. '
    'Geometry and display UVs are unchanged from V31.\n',encoding='utf-8')
(mmd/'README.txt').write_text('Iris V32 MMD. PMX geometry and atlas are unchanged from V31. '
    'Check and Reach were simulated in MMD Tools. Native MMD remains unverified.\n',encoding='utf-8')
(out/'README.txt').write_text('Iris V32 Core and MMD crown UV candidate. V31 remains the baseline.\n',encoding='utf-8')
def manifest(folder):
    target=folder/'SHA256SUMS'; rows=[]
    for p in sorted(p for p in folder.rglob('*') if p.is_file() and p!=target):
        with p.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {p.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows)+'\n',encoding='ascii')
for folder in (core,mmd,out): manifest(folder)
print('Packaged',out)
