"""Package the hairless Core and MMD review candidates."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from pipeline.png_metadata import strip_png_text
p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');a=p.parse_args()
b=root/'build';out=root/'assets/V68'
sources=[b/'v68-bare/Iris-Bare-Head.blend',b/'v68-static.glb',b/'v68-check.glb',
         b/'v68-reach.glb',b/'v68-validation.json',b/'v68-check-validation.json',
         b/'v68-reach-validation.json',b/'v68-pmx-check.json',b/'v68-pmx-reach.json',
         b/'v68-bare/report.json',b/'v49-silhouette/report.json',b/'v49-silhouette/body.npz',
         root/'source/makehuman-reference.json']
for k in ('standard','physics'):
    sources.append(b/f'v68-clean-{k}/Iris-V64.pmx')
for v in ('quarter','front','side'):sources.append(b/f'v68-full/{v}.png')
if out.exists() or not all(x.is_file() for x in sources):raise SystemExit('Missing inputs or output exists')
if not a.execute:
    print('Preview only:',out,len(sources),'inputs');raise SystemExit(0)
def manifest(folder):
    rows=[]
    for path in sorted(x for x in folder.rglob('*') if x.is_file()):
        with path.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        rows.append(f'{h}  {path.relative_to(folder).as_posix()}')
    with (folder/'SHA256SUMS').open('x',encoding='ascii') as f:f.write('\n'.join(rows)+'\n')
out.mkdir();core=out/'Core';core.mkdir()
for src,name in [(sources[0],'Iris-Bare-Head-V68.blend'),(sources[1],'Iris-Bare-Head-V68.glb'),
    (sources[4],'gltf-validation.json'),(b/'v68-bare/report.json','head-report.json'),
    (b/'v49-silhouette/report.json','body-report.json'),(b/'v49-silhouette/body.npz','body-source.npz'),
    (root/'source/makehuman-reference.json','makehuman-reference.json')]:
    shutil.copy2(src,core/name)
motion=core/'motion';motion.mkdir()
for name,src,report in [('Check',b/'v68-check.glb',b/'v68-check-validation.json'),
                        ('Reach',b/'v68-reach.glb',b/'v68-reach-validation.json')]:
    shutil.copy2(src,motion/f'Iris-{name}.glb');shutil.copy2(report,motion/f'{name}-validation.json')
preview=core/'preview';preview.mkdir()
for v in ('quarter','front','side'):
    with (preview/f'{v}.png').open('xb') as f:f.write(strip_png_text((b/f'v68-full/{v}.png').read_bytes()))
mmd=out/'MMD';mmd.mkdir()
for k in ('standard','physics'):
    dest=mmd/k;dest.mkdir();src=b/f'v68-clean-{k}'
    shutil.copy2(src/'Iris-V64.pmx',dest/'Iris-V68.pmx')
    shutil.copytree(src/'tex',dest/'tex');shutil.copy2(src/'report.json',mmd/f'{k}-report.json')
for name in ('Check','Reach'):
    shutil.copy2(root/f'assets/V38/MMD/{name}.vmd',mmd/f'{name}.vmd')
    shutil.copy2(b/f'v68-pmx-{name.lower()}.json',mmd/f'{name}-audit.json')
(out/'README.txt').write_text('Iris V68 hairless review candidate. The cranial vault is rebuilt '
    'and the hair and hair accessories are removed. Core and PMX retain 22 expressions. '
    'The body is derived in part from the CC0 MakeHuman base mesh. See '
    'Core/makehuman-reference.json for provenance. Native MMD playback is unverified.\n',encoding='utf-8')
for folder in (core,mmd,out):manifest(folder)
print('Created',out)
