"""Package the V24 crown candidate. Defaults to a read-only plan."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
core_src = root / 'build' / 'core-v24-crown-c'
mmd_src = root / 'build' / 'mmd-v24-crown-c'
out = root / 'assets' / 'V24'
required = [core_src / n for n in ('Iris-Production-V24.blend', 'Iris-Production-V24.glb',
                                    'quality-report.json', 'gltf-validation.json')]
required += [mmd_src / kind / 'Iris-V24.pmx' for kind in ('standard', 'physics')]
required += [mmd_src / n for n in ('pmx-audit.json', 'expression-parity.json', 'Check.json', 'Reach.json')]
required += [mmd_src / 'preview-head' / n for n in ('front.png', 'side.png')]
required += [root / 'build' / 'crown-v24-c-core-profile' / 'summary.json']
for path in required:
    if not path.is_file():
        raise SystemExit(f'Missing input {path}')
if not args.execute:
    print(f'Preview only: read {len(required)} required files from {core_src} and {mmd_src}, create {out}. Pass --execute to package.')
    raise SystemExit(0)
if out.exists():
    raise SystemExit(f'Refusing to overwrite {out}')
core = out / 'Core'
core.mkdir(parents=True)
for path in required[:4]:
    shutil.copy2(path, core / path.name)
shutil.copy2(mmd_src / 'expression-parity.json', core / 'expression-parity.json')
shutil.copy2(root / 'build' / 'crown-v24-c-core-profile' / 'summary.json', core / 'crown-profile-side-audit.json')
shutil.copy2(root / 'assets' / 'V23' / 'Core' / 'rig-weight-audit.json', core / 'rig-weight-audit.json')
mmd = out / 'MMD'
mmd.mkdir()
for kind in ('standard', 'physics'):
    dest = mmd / kind
    dest.mkdir()
    shutil.copy2(mmd_src / kind / 'Iris-V24.pmx', dest / 'Iris-V24.pmx')
    shutil.copytree(mmd_src / kind / 'tex', dest / 'tex')
shutil.copy2(mmd_src / 'physics' / 'Iris-V24.pmx', mmd / 'Iris-V24.pmx')
shutil.copytree(mmd_src / 'physics' / 'tex', mmd / 'tex')
for name in ('Check', 'Reach'):
    shutil.copy2(root / 'assets' / 'V23' / 'MMD' / f'{name}.vmd', mmd / f'{name}.vmd')
    data = json.loads((mmd_src / f'{name}.json').read_text(encoding='utf-8'))
    data['model'] = 'physics/Iris-V24.pmx'
    data['motion'] = f'{name}.vmd'
    (mmd / 'physics-check').mkdir(exist_ok=True)
    (mmd / 'physics-check' / f'{name}.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
for name in ('pmx-audit.json', 'expression-parity.json'):
    shutil.copy2(mmd_src / name, mmd / name)
shutil.copytree(mmd_src / 'preview-head', mmd / 'preview' / 'head')
(core / 'README.txt').write_text(
    'Iris V24 Core crown surface candidate. The crown adjustment is centered over the Hair_3 cap. '
    'The source retains topology, UVs, weights and 22 expressions.\n', encoding='utf-8')
(mmd / 'README.txt').write_text(
    'Iris V24 MMD crown surface candidate. Standard and physics PMX share geometry. '
    'Check and Reach were simulated in MMD Tools. Native MMD playback remains unverified.\n', encoding='utf-8')
(out / 'README.txt').write_text(
    'Iris V24 Core and MMD crown surface candidate. V23 remains the baseline.\n', encoding='utf-8')
def manifest(folder):
    target = folder / 'SHA256SUMS'
    rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p != target):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows) + '\n', encoding='ascii')
for folder in (core, mmd, out):
    manifest(folder)
print(f'Packaged {out}')
