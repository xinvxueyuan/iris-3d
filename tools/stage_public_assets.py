"""Create public V32/V33 asset copies using sanitized Blender files.

The default mode only checks inputs. --execute creates new version directories.
"""
import argparse
import hashlib
from pathlib import Path
import shutil

parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
parser.add_argument('--blends',type=Path,required=True)
parser.add_argument('--destination',type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args()
for version in ('V32','V33'):
    if not (args.source/version/'Core'/f'Iris-Production-{version}.blend').is_file():
        raise SystemExit(f'Missing source {version}')
    if not (args.blends/f'Iris-Production-{version}.blend').is_file():
        raise SystemExit(f'Missing sanitized blend {version}')
    if (args.destination/version).exists():
        raise SystemExit(f'Destination exists: {version}')
if not args.execute:
    print(f'Preview only: create V32 and V33 under {args.destination}. Pass --execute.')
    raise SystemExit(0)
def manifest(folder):
    target=folder/'SHA256SUMS'; rows=[]
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p!=target):
        with path.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    with target.open('x',encoding='ascii',newline='\n') as stream:
        stream.write('\n'.join(rows)+'\n')
for version in ('V32','V33'):
    dest=args.destination/version
    shutil.copytree(args.source/version,dest,ignore=shutil.ignore_patterns('*.blend','SHA256SUMS'))
    shutil.copy2(args.blends/f'Iris-Production-{version}.blend',dest/'Core'/f'Iris-Production-{version}.blend')
    for folder in (dest/'Core',dest/'MMD',dest): manifest(folder)
print('Created V32 and V33 public assets')
