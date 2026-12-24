"""Package V33 hair physics and the two baked Core motion GLBs."""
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
core_src=root/'build'/'core-v33-hair'
mmd_src=root/'build'/'mmd-v33-hair'
motion_src=root/'build'/'core-v33-motion'
out=root/'assets'/'V33'
pmx_parser=root.parent.parent/'work'/'mmd'/'mmd_tools'/'core'/'pmx'/'__init__.py'
required=[core_src/n for n in ('Iris-Production-V33.blend','Iris-Production-V33.glb',
                                'quality-report.json','gltf-validation.json')]
required += [mmd_src/k/'Iris-V33.pmx' for k in ('standard','physics')]
required += [mmd_src/n for n in ('pmx-audit.json','expression-parity.json','hair-check.json','hair-reach.json')]
required += [motion_src/f'Iris-{n}.glb' for n in ('Check','Reach')]
required += [root/'build'/f'v33-{n.lower()}-gltf-validation.json' for n in ('Check','Reach')]
required += [root/'build'/f'v33-{n.lower()}-glb-audit.log' for n in ('Check','Reach')]
required += [root/'source'/'core-bone-map.json',pmx_parser]
for p in required:
    if not p.is_file(): raise SystemExit(f'Missing input {p}')
if not args.execute:
    print(f'Preview only: read {len(required)} inputs, create {out}. Pass --execute.')
    raise SystemExit(0)
if out.exists(): raise SystemExit(f'Refusing to overwrite {out}')
core=out/'Core'; core.mkdir(parents=True)
for p in required[:4]: shutil.copy2(p,core/p.name)
shutil.copy2(mmd_src/'expression-parity.json',core/'expression-parity.json')
for n in ('rig-weight-audit.json','crown-uv-audit.json','crown-uv-overlap.json'):
    shutil.copy2(root/'assets'/'V32'/'Core'/n,core/n)
motion=core/'motion'; motion.mkdir()
for n in ('Check','Reach'):
    shutil.copy2(motion_src/f'Iris-{n}.glb',motion/f'Iris-{n}.glb')
    shutil.copy2(root/'build'/f'v33-{n.lower()}-gltf-validation.json',motion/f'{n}-gltf-validation.json')
    log=(root/'build'/f'v33-{n.lower()}-glb-audit.log').read_text(encoding='utf-8-sig')
    line=next(x for x in log.splitlines() if x.startswith('CORE_MOTION_AUDIT '))
    (motion/f'{n}-audit.json').write_text(json.dumps(json.loads(line.split(' ',1)[1]),indent=2),encoding='utf-8')
profile=subprocess.check_output([sys.executable,str(root/'tools'/'export_hair_physics_profile.py'),
    '--pmx',str(mmd_src/'physics'/'Iris-V33.pmx'),'--parser',str(pmx_parser)],text=True,encoding='utf-8')
(core/'hair-physics-profile.json').write_text(profile,encoding='utf-8')
mmd=out/'MMD'; mmd.mkdir()
for kind in ('standard','physics'): shutil.copytree(mmd_src/kind,mmd/kind)
shutil.copy2(mmd_src/'physics'/'Iris-V33.pmx',mmd/'Iris-V33.pmx')
shutil.copytree(mmd_src/'physics'/'tex',mmd/'tex')
for n in ('Check','Reach'): shutil.copy2(mmd_src/f'{n}.vmd',mmd/f'{n}.vmd')
for n in ('pmx-audit.json','expression-parity.json'): shutil.copy2(mmd_src/n,mmd/n)
shutil.copytree(mmd_src/'preview-head',mmd/'preview'/'head')
comparison={}
for n in ('Check','Reach'):
    key=n.lower()
    variants={'V32':root/'build'/f'hair-full-baseline-{key}.json',
              'radius_0.85':mmd_src/f'hair-{key}.json',
              'radius_1.0':root/'build'/f'hair-full-100-{key}.json'}
    comparison[n]={}
    for label,path in variants.items():
        d=json.loads(path.read_text(encoding='utf-8'))
        comparison[n][label]={'frames':d['frames'],'rest_crossing_pairs':d['rest_crossing_pairs'],
          'distinct_pairs_absent_at_rest':d['distinct_pairs_absent_at_rest'],
          'worst_frame_by_new_pairs':d['worst_frame'],
          'skirt_overlap_sample_count':d['skirt_overlap_sample_count'],
          'max_hair_rigid_speed_mps':d['max_hair_rigid_speed_mps'],
          'max_hair_angular_speed_radps':d['max_hair_angular_speed_radps']}
    d=json.loads((mmd_src/f'hair-{key}.json').read_text(encoding='utf-8'))
    d['model']='physics/Iris-V33.pmx'; d['motion']=f'{n}.vmd'
    (mmd/'physics-check').mkdir(exist_ok=True)
    (mmd/'physics-check'/f'{n}-hair.json').write_text(json.dumps(d,indent=2),encoding='utf-8')
    shutil.copytree(root/'build'/f'hair-preview-085-{key}',mmd/'preview'/'motion'/n)
(mmd/'hair-motion-comparison.json').write_text(json.dumps({
    'method':'MMD Tools with PMX non-collision mask compatibility mapping, 133 frames at 30 fps',
    'mmd_tools_commit':'b0ba6ae12fcf4e827f679f2a858875f0a0a4905a',
    'scope':'Hair_4/Hair_7 below rest height 13.4 PMX units vs body and clothing surfaces',
    'comparison':comparison,
    'limitations':'Surface crossings only. Rest intersections remain. Native MMD unverified.'
},indent=2),encoding='utf-8')
(core/'README.txt').write_text('Iris V33 Core. Static geometry and UVs are unchanged from V32. '
    'Motion GLBs contain Check and Reach baked from the V33 MMD Tools simulation. '
    'The hair physics profile is in PMX units for runtime integration.\n',encoding='utf-8')
(mmd/'README.txt').write_text('Iris V33 MMD. The physics PMX opens hair collision groups and uses '
    '0.85 by 1.5 PMX unit hair capsules. See hair-motion-comparison.json. '
    'Native MMD playback remains unverified.\n',encoding='utf-8')
(out/'README.txt').write_text('Iris V33 Core and MMD hair physics candidate. V32 remains the baseline.\n',encoding='utf-8')
def manifest(folder):
    target=folder/'SHA256SUMS'; rows=[]
    for p in sorted(p for p in folder.rglob('*') if p.is_file() and p!=target):
        with p.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {p.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows)+'\n',encoding='ascii')
for folder in (core,mmd,out): manifest(folder)
print('Packaged',out)
