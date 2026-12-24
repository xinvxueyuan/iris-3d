"""Prepare V33 MMD files with the selected hair collision proxies."""
import argparse
from pathlib import Path
import shutil

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--baseline',type=Path,default=root/'assets'/'V32'/'MMD')
parser.add_argument('--physics',type=Path,default=root/'build'/'hair-proxy-085'/'Iris-hair-physics.pmx')
parser.add_argument('--output',type=Path,default=root/'build'/'mmd-v33-hair')
parser.add_argument('--execute',action='store_true')
args=parser.parse_args()
if not args.physics.is_file() or not (args.baseline/'standard'/'Iris-V32.pmx').is_file() or args.output.exists():
    raise SystemExit('Missing input or output exists')
if not args.execute:
    print(f'Preview only: create {args.output} from {args.baseline} and {args.physics}. Pass --execute.')
    raise SystemExit(0)
args.output.mkdir(parents=True)
for kind,source in (('standard',args.baseline/'standard'/'Iris-V32.pmx'),('physics',args.physics)):
    dest=args.output/kind; dest.mkdir()
    shutil.copy2(source,dest/'Iris-V33.pmx')
    shutil.copytree(source.parent/'tex',dest/'tex')
for name in ('Check','Reach'):
    shutil.copy2(args.baseline/f'{name}.vmd',args.output/f'{name}.vmd')
shutil.copytree(args.baseline/'preview'/'head',args.output/'preview-head')
print('Created',args.output)
