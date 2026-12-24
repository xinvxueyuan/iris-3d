"""Package the V25 crown UV candidate. Defaults to a read-only plan."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
workspace = root.parent.parent
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
core_src = root / 'build' / 'core-v25-uv-review'
mmd_src = root / 'build' / 'mmd-v25-final'
review = root / 'build' / 'mmd-v25-final'
preview = root / 'build' / 'mmd-v25-uv-review' / 'preview-head'
out = root / 'assets' / 'V25'
pmx_parser = workspace / 'work' / 'mmd' / 'mmd_tools' / 'core' / 'pmx' / '__init__.py'
required = [core_src / n for n in ('Iris-Production-V25.blend', 'Iris-Production-V25.glb',
                                    'quality-report.json', 'gltf-validation.json')]
required += [mmd_src / kind / 'Iris-V25.pmx' for kind in ('standard', 'physics')]
required += [review / n for n in ('pmx-audit.json', 'expression-parity.json', 'Check.json', 'Reach.json')]
required += [preview / n for n in ('front.png', 'side.png')]
required += [pmx_parser]
for path in required:
    if not path.is_file():
        raise SystemExit(f'Missing input {path}')
if not args.execute:
    print(f'Preview only: read {len(required)} inputs and create {out}. Pass --execute to package.')
    raise SystemExit(0)
if out.exists():
    raise SystemExit(f'Refusing to overwrite {out}')
core = out / 'Core'
core.mkdir(parents=True)
for path in required[:4]:
    shutil.copy2(path, core / path.name)
shutil.copy2(review / 'expression-parity.json', core / 'expression-parity.json')
shutil.copy2(root / 'assets' / 'V24' / 'Core' / 'rig-weight-audit.json', core / 'rig-weight-audit.json')
mmd = out / 'MMD'
mmd.mkdir()
for kind in ('standard', 'physics'):
    shutil.copytree(mmd_src / kind, mmd / kind)
shutil.copy2(mmd_src / 'physics' / 'Iris-V25.pmx', mmd / 'Iris-V25.pmx')
shutil.copytree(mmd_src / 'physics' / 'tex', mmd / 'tex')
for name in ('Check', 'Reach'):
    shutil.copy2(root / 'assets' / 'V24' / 'MMD' / f'{name}.vmd', mmd / f'{name}.vmd')
    data = json.loads((review / f'{name}.json').read_text(encoding='utf-8'))
    data['model'] = 'physics/Iris-V25.pmx'
    data['motion'] = f'{name}.vmd'
    (mmd / 'physics-check').mkdir(exist_ok=True)
    (mmd / 'physics-check' / f'{name}.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
for name in ('pmx-audit.json', 'expression-parity.json'):
    shutil.copy2(review / name, mmd / name)
shutil.copytree(preview, mmd / 'preview' / 'head')
audits = {}
for version, path in (('V24', root / 'assets' / 'V24' / 'MMD' / 'standard' / 'Iris-V24.pmx'),
                      ('V25', mmd_src / 'standard' / 'Iris-V25.pmx')):
    result = subprocess.check_output([sys.executable, str(root / 'tools' / 'audit_crown_uv.py'),
                                      '--pmx', str(path), '--parser', str(pmx_parser)], text=True)
    audits[version] = ast.literal_eval(result.strip())
(core / 'crown-uv-audit.json').write_text(json.dumps(audits, indent=2), encoding='utf-8')
(core / 'README.txt').write_text(
    'Iris V25 Core candidate. Hair_3 UVs follow the crown from front to back. '
    'See crown-uv-audit.json for the PMX UV area comparison.\n', encoding='utf-8')
(mmd / 'README.txt').write_text(
    'Iris V25 MMD candidate. Standard and physics PMX carry the Hair_3 UV projection. '
    'Check and Reach were simulated with MMD Tools. Native MMD playback remains unverified.\n', encoding='utf-8')
(out / 'README.txt').write_text('Iris V25 Core and MMD crown UV candidate. V24 remains the geometry baseline.\n', encoding='utf-8')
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
