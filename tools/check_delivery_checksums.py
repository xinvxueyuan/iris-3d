"""Verify the delivery's asset bytes or committed Git LFS pointers.

The default mode reads the manifest. --create writes a new manifest exclusively.
"""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'DELIVERY-SHA256SUMS'
POINTER=re.compile(rb'version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize [0-9]+\n')
parser=argparse.ArgumentParser()
parser.add_argument('--create',action='store_true',help='Create a new manifest, refusing overwrite')
parser.add_argument('--tracked-only',action='store_true',help='Verify only files included in the Git index')
args=parser.parse_args()
def digest(path):
    with path.open('rb') as stream:
        match=POINTER.fullmatch(stream.read(200))
        if match: return match[1].decode()
        stream.seek(0)
        return hashlib.file_digest(stream,'sha256').hexdigest()
if args.tracked_only:
    names=subprocess.check_output(['git','ls-files','-z','--','assets','source'],cwd=ROOT)
    paths=[ROOT/name.decode('utf-8') for name in names.split(b'\0') if name]
    if any(not p.is_file() for p in paths):
        raise SystemExit('Tracked delivery file missing')
    paths.sort(key=lambda p:p.relative_to(ROOT).as_posix())
else:
    paths=sorted((p for folder in ('assets','source') for p in (ROOT/folder).rglob('*') if p.is_file()),
                 key=lambda p:p.relative_to(ROOT).as_posix())
if not paths: raise SystemExit('No assets found')
rows=[]
for p in paths:
    if p.is_symlink(): raise SystemExit(f'Symlink not allowed: {p}')
    rows.append(f'{digest(p)}  {p.relative_to(ROOT).as_posix()}')
data='\n'.join(rows)+'\n'
if args.create:
    with MANIFEST.open('x',encoding='utf-8',newline='\n') as stream: stream.write(data)
    print(f'Created {MANIFEST.name} for {len(rows)} files')
elif not MANIFEST.is_file() or sorted(MANIFEST.read_text(encoding='utf-8').splitlines())!=sorted(rows):
    raise SystemExit('Delivery manifest missing or mismatched')
else:
    print(f'Delivery SHA-256 verified for {len(rows)} files')
