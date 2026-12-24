"""Build a matched V21 MMD candidate from V20 PMX and Core geometry."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
workspace = root.parent.parent
parser = argparse.ArgumentParser()
parser.add_argument('--blender', default='blender')
parser.add_argument('--mmd-tools', type=Path, default=workspace/'work'/'mmd'/'mmd_tools')
parser.add_argument('--deps', type=Path, default=workspace/'work'/'deps')
parser.add_argument('--template', type=Path,
                    default=root/'assets'/'V21'/'Core'/'Iris-Production-V21.blend')
parser.add_argument('--source', type=Path, default=root/'assets'/'V20'/'MMD')
parser.add_argument('--output', type=Path, default=root/'build'/'mmd-v21-release')
parser.add_argument('--new-peak', type=float, default=.04)
parser.add_argument('--new-radius-x', type=float, default=.16)
parser.add_argument('--new-radius-y', type=float, default=.16)
parser.add_argument('--version',default='V21')
args = parser.parse_args()
addon, deps = args.mmd_tools.resolve(), args.deps.resolve()
template, source, out = args.template.resolve(), args.source.resolve(), args.output.resolve()
module = addon/'core'/'pmx'/'__init__.py'
if out.exists():
    raise SystemExit(f'Refusing to overwrite existing output: {out}')
if not template.is_file() or not module.is_file() or not deps.is_dir():
    raise SystemExit('V21 Core template, MMD Tools PMX parser, or dependency directory missing.')
out.mkdir(parents=True)
for kind in ('standard','physics'):
    target = out/kind
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
        '-P',str(root/'pipeline'/'crown_mmd_v21.py'),'--',
        '--template',str(template),'--pmx-module',str(module),
        '--source',str(source/kind/'Iris-V20.pmx'),'--output',str(target),
        '--new-peak',str(args.new_peak),'--new-radius-x',str(args.new_radius_x),
        '--new-radius-y',str(args.new_radius_y),'--version',args.version],
        cwd=root.parent,check=True)
    shutil.copytree(source/kind/'tex',target/'tex')
for name in ('Check.vmd','Reach.vmd'):
    shutil.copy2(source/name,out/name)
for name in ('Check','Reach'):
    report = out/'physics-check'/f'{args.version}-{name}.json'
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
        '-P',str(root/'tools'/'verify_mmd_physics_v18.py'),'--',
        '--mmd-tools',str(addon),'--deps',str(deps),
        '--model',str(out/'physics'/f'Iris-{args.version}.pmx'),
        '--motion',str(out/f'{name}.vmd'),'--output',str(report)],
        cwd=root.parent,check=True)
    data = json.loads(report.read_text(encoding='utf-8'))
    data['version'] = args.version
    data['model'] = f'physics/Iris-{args.version}.pmx'
    data['motion'] = f'{name}.vmd'
    report.write_text(json.dumps(data,indent=2),encoding='utf-8')
shutil.copy2(out/'physics'/f'Iris-{args.version}.pmx',out/f'Iris-{args.version}.pmx')
shutil.copy2(out/'physics'/'quality-report.json',out/'quality-report.json')
shutil.copytree(out/'physics'/'tex',out/'tex')
preview = out/'preview'
subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
    '-P',str(root/'tools'/'render_mmd_v19_pbr.py'),'--',
    '--mmd-tools',str(addon),'--deps',str(deps),
    '--pmx',str(out/'standard'/f'Iris-{args.version}.pmx'),'--out-dir',str(preview)],
    cwd=root.parent,check=True)
head_preview=out/'preview-head'
subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
    '-P',str(root/'tools'/'render_mmd_v19_pbr.py'),'--',
    '--mmd-tools',str(addon),'--deps',str(deps),
    '--pmx',str(out/'standard'/f'Iris-{args.version}.pmx'),
    '--out-dir',str(head_preview),'--head-crop'],cwd=root.parent,check=True)
(out/'README.txt').write_text(
    f'Iris {args.version} MMD crown refinement candidate\n\n'
    f'Standard and physics PMX carry matching {args.version} crown geometry, 22 morphs, four-weight skinning, and V20 materials, rigids, joints and Check/Reach motions.\n',
    encoding='utf-8')
rows = [hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(out).as_posix()
        for p in sorted(x for x in out.rglob('*') if x.is_file())]
(out/'SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii')
print('MMD '+args.version+' crown candidate',out)
