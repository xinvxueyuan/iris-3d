"""Copy the unchanged V31 MMD geometry and UVs into a V32 candidate."""
import argparse
from pathlib import Path
import shutil

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,default=root/'assets'/'V31'/'MMD')
parser.add_argument('--output',type=Path,default=root/'build'/'mmd-v32-uv')
parser.add_argument('--execute',action='store_true')
args=parser.parse_args()
for kind in ('standard','physics'):
    if not (args.source/kind/'Iris-V31.pmx').is_file() or not (args.source/kind/'tex').is_dir():
        raise SystemExit(f'Missing {kind} input')
if args.output.exists(): raise SystemExit('Output exists')
if not args.execute:
    print(f'Preview only: copy {args.source} into {args.output}. Pass --execute.')
    raise SystemExit(0)
args.output.mkdir(parents=True)
for kind in ('standard','physics'):
    dest=args.output/kind
    dest.mkdir()
    shutil.copy2(args.source/kind/'Iris-V31.pmx',dest/'Iris-V32.pmx')
    shutil.copytree(args.source/kind/'tex',dest/'tex')
for name in ('Check.vmd','Reach.vmd'):
    shutil.copy2(args.source/name,args.output/name)
shutil.copytree(args.source/'preview'/'head',args.output/'preview-head')
print('Created',args.output)
