"""Build standard and physics MMD V19 candidates with semantic base maps."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess

root=Path(__file__).resolve().parents[1]
workspace=root.parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--blender',default='blender')
parser.add_argument('--mmd-tools',type=Path,default=workspace/'work'/'mmd'/'mmd_tools')
parser.add_argument('--deps',type=Path,default=workspace/'work'/'deps')
parser.add_argument('--source',type=Path,default=root/'assets'/'V18'/'MMD')
parser.add_argument('--output',type=Path,default=root/'build'/'mmd-v19-release')
args=parser.parse_args()
source=args.source.resolve();addon=args.mmd_tools.resolve();deps=args.deps.resolve()
module=addon/'core'/'pmx'/'__init__.py';output=args.output.resolve()
if output.exists():raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not module.is_file() or not deps.is_dir():raise SystemExit('Pinned MMD Tools checkout or dependencies are missing.')
output.mkdir(parents=True)
for kind in ('standard','physics'):
    target=output/kind
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
      '-P',str(root/'pipeline'/'mmd_material_v19.py'),'--',
      '--source',str(source/kind/'Iris-V18.pmx'),'--pmx-module',str(module),'--output',str(target)],
      cwd=root.parent,check=True)
    shutil.copytree(source/kind/'tex',target/'tex')
for name in ('Check.vmd','Reach.vmd'):
    shutil.copy2(source/name,output/name)

for name in ('Check','Reach'):
    report=output/'physics-check'/f'V19-{name}.json'
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
      '-P',str(root/'tools'/'verify_mmd_physics_v18.py'),'--',
      '--mmd-tools',str(addon),'--deps',str(deps),
      '--model',str(output/'physics'/'Iris-V19.pmx'),
      '--motion',str(output/f'{name}.vmd'),'--output',str(report)],cwd=root.parent,check=True)
    data=json.loads(report.read_text(encoding='utf-8'))
    data['model']='physics/Iris-V19.pmx';data['motion']=f'{name}.vmd'
    report.write_text(json.dumps(data,indent=2),encoding='utf-8')

# Root-level model is a convenience alias for the physics-ready PMX.
shutil.copy2(output/'physics'/'Iris-V19.pmx',output/'Iris-V19.pmx')
shutil.copy2(output/'physics'/'quality-report.json',output/'quality-report.json')
shutil.copytree(output/'physics'/'tex',output/'tex')

preview=output/'preview'
subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
    '-P',str(root/'tools'/'render_mmd_v19_pbr.py'),'--',
    '--mmd-tools',str(addon),'--deps',str(deps),
    '--pmx',str(output/'standard'/'Iris-V19.pmx'),'--out-dir',str(preview)],cwd=root.parent,check=True)
(output/'README.txt').write_text(
    'Iris V19 MMD semantic material-map candidate\n\n'
    'Standard and physics PMX carry forward V18 crown geometry, UVs, expression data and physics. Blouse, sleeve, skirt, hair, skin, shoe and tights materials use the matching base maps. Ribbon keeps its original palette UV.\n'
    'The root Iris-V19.pmx and tex/ are convenience aliases of the physics PMX. Use standard/Iris-V19.pmx for a non-physics setup.\n'
    'Check and Reach each load through MMD Tools and simulate 133 frames at 30 FPS. The report checks finite rigid transforms and skirt collisions every third frame. Front/side previews use the V19 standard PMX in Cycles.\n',encoding='utf-8')
rows=[]
for path in sorted(p for p in output.rglob('*') if p.is_file()):
    rows.append(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.relative_to(output).as_posix())
(output/'SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii')
print('MMD V19 package',output)
