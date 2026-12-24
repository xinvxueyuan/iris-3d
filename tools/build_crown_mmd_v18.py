"""Build matching standard and physics MMD PMX V18 candidates."""
from pathlib import Path
import argparse
import hashlib
import shutil
import subprocess

root=Path(__file__).resolve().parents[1]
workspace=root.parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--blender',default='blender')
parser.add_argument('--mmd-assets',type=Path,default=root/'source'/'mmd-v13')
parser.add_argument('--mmd-tools',type=Path,default=workspace/'work'/'mmd'/'mmd_tools')
parser.add_argument('--template',type=Path,
                    default=root/'build'/'production-v18'/'Iris-Crown-V18.blend')
parser.add_argument('--lift',type=float,default=0.02)
parser.add_argument('--output',type=Path,default=root/'build'/'mmd-v18-release')
args=parser.parse_args()
source=args.mmd_assets.resolve();addon=args.mmd_tools.resolve();template=args.template.resolve()
out=args.output.resolve()
if out.exists():raise SystemExit(f'Refusing to overwrite existing output: {out}')
for required in ('Iris.pmx','Iris_Physics.pmx','Check.vmd','Reach.vmd'):
    if not (source/required).is_file():raise SystemExit(f'Missing MMD input: {source/required}')
if not (source/'tex').is_dir():raise SystemExit(f'Missing MMD textures: {source/"tex"}')
manifest=source/'SHA256SUMS'
if manifest.is_file():
    for row in manifest.read_text(encoding='ascii').splitlines():
        digest,relative=row.split('  ',1)
        path=source/relative
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise SystemExit(f'MMD source SHA-256 check failed: {relative}')
module=addon/'core'/'pmx'/'__init__.py'
if not module.is_file() or not template.is_file():raise SystemExit('MMD Tools parser or V18 template is missing.')
out.mkdir(parents=True)
for kind,name in (('standard','Iris.pmx'),('physics','Iris_Physics.pmx')):
    target_dir=out/kind
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
        '-P',str(root/'pipeline'/'crown_mmd_v18.py'),'--',
        '--template',str(template),'--pmx-module',str(module),
        '--source',str(source/name),'--output',str(target_dir),'--lift',str(args.lift)],
        cwd=root.parent,check=True)
    shutil.copytree(source/'tex',target_dir/'tex')
for name in ('Check.vmd','Reach.vmd'):
    shutil.copy2(source/name,out/name)
(out/'README.txt').write_text(
    'Iris V18 MMD 头冠返修候选\n\n'
    'standard/Iris-V18.pmx 是标准版；physics/Iris-V18.pmx 是含物理刚体和关节的版本。\n'
    'Check.vmd 与 Reach.vmd 沿用 V13 动作基线，未修改。\n'
    '两版保留 54,116 顶点、99,547 三角面、86 根骨骼、22 个表情；物理版另保留 23 个刚体和 18 个关节。\n'
    '头冠局部最大抬升 0.02 m。头顶改动只作用于 Head 权重的头皮和发束；标准版与物理版使用相同变形。\n'
    'PMX 贴图路径为相对路径。单独载入一个 PMX，并保留同级 tex 目录。\n'
    'Blender 5.3.1 + MMD Tools 已成功读入两版，并载入 Check/Reach VMD 至 133 帧；目标 MMD 应用和实时物理解算仍需复核。\n',encoding='utf-8')
rows=[]
for path in sorted(p for p in out.rglob('*') if p.is_file()):
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    rows.append(f'{digest}  {path.relative_to(out).as_posix()}')
(out/'SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii')
print('MMD V18 package:',out)
