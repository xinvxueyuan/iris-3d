"""Package V20 four-weight universal and matching V20 standard/physics MMD."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess
root=Path(__file__).resolve().parents[1];workspace=root.parent.parent
parser=argparse.ArgumentParser();parser.add_argument('--blender',default='blender');parser.add_argument('--mmd-tools',type=Path,default=workspace/'work'/'mmd'/'mmd_tools');parser.add_argument('--deps',type=Path,default=workspace/'work'/'deps');parser.add_argument('--source',type=Path,default=root/'assets'/'V19'/'MMD');parser.add_argument('--output',type=Path,default=root/'build'/'mmd-v20-release');args=parser.parse_args()
source=args.source.resolve();addon=args.mmd_tools.resolve();deps=args.deps.resolve();module=addon/'core'/'pmx'/'__init__.py';out=args.output.resolve()
if out.exists():raise SystemExit(f'Refusing to overwrite existing output: {out}')
if not module.is_file() or not deps.is_dir():raise SystemExit('MMD Tools checkout or dependency directory missing.')
out.mkdir(parents=True)
for kind in ('standard','physics'):
 target=out/kind
 subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1','-P',str(root/'pipeline'/'mmd_rebrand_v20.py'),'--','--source',str(source/kind/'Iris-V19.pmx'),'--pmx-module',str(module),'--output',str(target)],cwd=root.parent,check=True)
 shutil.copytree(source/kind/'tex',target/'tex')
for name in ('Check.vmd','Reach.vmd'):shutil.copy2(source/name,out/name)
for name in ('Check','Reach'):
 report=out/'physics-check'/f'V20-{name}.json'
 subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1','-P',str(root/'tools'/'verify_mmd_physics_v18.py'),'--','--mmd-tools',str(addon),'--deps',str(deps),'--model',str(out/'physics'/'Iris-V20.pmx'),'--motion',str(out/f'{name}.vmd'),'--output',str(report)],cwd=root.parent,check=True)
 data=json.loads(report.read_text(encoding='utf-8'));data['model']='physics/Iris-V20.pmx';data['motion']=f'{name}.vmd';report.write_text(json.dumps(data,indent=2),encoding='utf-8')
shutil.copy2(out/'physics'/'Iris-V20.pmx',out/'Iris-V20.pmx');shutil.copy2(out/'physics'/'quality-report.json',out/'quality-report.json');shutil.copytree(out/'physics'/'tex',out/'tex')
preview=out/'preview';subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1','-P',str(root/'tools'/'render_mmd_v19_pbr.py'),'--','--mmd-tools',str(addon),'--deps',str(deps),'--pmx',str(out/'standard'/'Iris-V20.pmx'),'--out-dir',str(preview)],cwd=root.parent,check=True)
(out/'README.txt').write_text('Iris V20 MMD input\n\nThe V20 Core uses the same top-four influence rule. This standard/physics MMD pair carries the V19 semantic material maps, 86 bones, 22 morphs, 23 rigid bodies and 18 joints. The root Iris-V20.pmx and tex/ are physics aliases. Check/Reach PBR previews and 133-frame physics reports are bundled.\n',encoding='utf-8')
rows=[]
for p in sorted(x for x in out.rglob('*') if x.is_file()):rows.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(out).as_posix())
(out/'SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii');print('MMD V20 package',out)
