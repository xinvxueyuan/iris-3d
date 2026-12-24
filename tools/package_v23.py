"""Package the V23 curve candidate with its measured reports and SHA-256 manifests."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil

root = Path(__file__).resolve().parents[1]
core_src = root / 'build' / 'crown-v23-curve-review'
mmd_src = root / 'build' / 'mmd-v23-curve-final'
out = root / 'assets' / 'V23'
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true', help='Create the package after reviewing the plan')
args = parser.parse_args()
if not args.execute:
    print(f'Preview only: package {core_src} and {mmd_src} into {out}. Pass --execute to create it.')
    raise SystemExit(0)
if out.exists():
    raise SystemExit(f'Refusing to overwrite {out}')
required = [
    core_src / 'Iris-Crown-V23-review.blend',
    core_src / 'Iris-Crown-V23-review.glb',
    core_src / 'gltf-validation.json',
    core_src / 'quality-report.json',
    root / 'build' / 'crown-profile-v23-curve-audit' / 'summary.json',
    mmd_src / 'pmx-audit.json', mmd_src / 'expression-parity-audit.json',
    *(mmd_src / kind / 'Iris-V23.pmx' for kind in ('standard', 'physics')),
    *(mmd_src / name for name in ('Check.vmd', 'Reach.vmd', 'Check.json', 'Reach.json')),
    *(mmd_src / 'preview-head' / name for name in ('front.png', 'side.png')),
]
for path in required:
    if not path.is_file():
        raise SystemExit(f'Missing input {path}')
core = out / 'Core'
core.mkdir(parents=True)
for ext in ('blend', 'glb'):
    shutil.copy2(core_src / f'Iris-Crown-V23-review.{ext}', core / f'Iris-Production-V23.{ext}')
for name in ('gltf-validation.json', 'quality-report.json'):
    shutil.copy2(core_src / name, core / name)
shutil.copy2(root / 'assets' / 'V22' / 'Core' / 'rig-weight-audit.json', core / 'rig-weight-audit.json')
shutil.copy2(mmd_src / 'expression-parity-audit.json', core / 'expression-parity-audit.json')
shutil.copy2(root / 'build' / 'crown-profile-v23-curve-audit' / 'summary.json', core / 'crown-profile-side-audit.json')
mmd = out / 'MMD'
mmd.mkdir()
for kind in ('standard', 'physics'):
    shutil.copytree(mmd_src / kind, mmd / kind)
shutil.copy2(mmd_src / 'physics' / 'Iris-V23.pmx', mmd / 'Iris-V23.pmx')
shutil.copytree(mmd_src / 'physics' / 'tex', mmd / 'tex')
for name in ('Check.vmd', 'Reach.vmd', 'pmx-audit.json', 'expression-parity-audit.json'):
    shutil.copy2(mmd_src / name, mmd / name)
shutil.copytree(mmd_src / 'preview-head', mmd / 'preview' / 'head')
(mmd / 'physics-check').mkdir()
for name in ('Check', 'Reach'):
    data = json.loads((mmd_src / f'{name}.json').read_text(encoding='utf-8'))
    data['model'] = 'physics/Iris-V23.pmx'
    data['motion'] = f'{name}.vmd'
    (mmd / 'physics-check' / f'{name}.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
(core / 'README.txt').write_text(
    'Iris V23 Core candidate. The crown uses a 14 mm smooth lift over V22, '
    'with X/Y radii of 85/65 mm. Topology, UVs and weights are preserved.\n'
    'The side profile is a geometric measurement. The single illustration does not establish a true side view.\n',
    encoding='utf-8')
(mmd / 'README.txt').write_text(
    'Iris V23 MMD candidate. Standard and physics PMX share geometry. '
    'Check and Reach were simulated in MMD Tools for 133 frames each.\n'
    'Head previews are in preview/head. Native MMD playback remains unverified.\n', encoding='utf-8')
(out / 'README.txt').write_text('Iris V23 Core and MMD crown candidate. See the subdirectories for reports.\n', encoding='utf-8')
def manifest(folder):
    target = folder / 'SHA256SUMS'
    rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p != target):
        digest = hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows) + '\n', encoding='ascii')
for folder in (core, mmd, out):
    manifest(folder)
print(f'Packaged {out}')
