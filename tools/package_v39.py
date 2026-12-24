"""Package the V39 MMD head atlas and reference the unchanged V38 Core."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from pipeline.png_metadata import strip_png_text

parser = argparse.ArgumentParser()
parser.add_argument('--parser', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
build = root / 'build'; out = root / 'assets' / 'V39'
baseline = root / 'assets' / 'V38'
required = [args.parser, build/'v39-head-unwrap.npz',
            build/'v39-head-atlas/report.json', build/'v39-mmd-head/vertex-source-map.json',
            build/'v39-head-render-comparison.json', baseline/'Core/SHA256SUMS']
required += [build/f'v39-head-motion-{n}.json' for n in ('Check','Reach')]
required += [build/f'v39-mmd-head/{k}/Iris-V39.pmx' for k in ('standard','physics')]
required += [build/f'v39-head-review-{k}/{v}.png'
             for k in ('baseline','candidate') for v in ('front','quarter','profile','rear')]
if out.exists() or not all(p.is_file() for p in required):
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print('Preview only: create', out, 'from', len(required), 'inputs')
    raise SystemExit(0)

def write_json(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write('\n')

def manifest(folder):
    rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file()):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    with (folder/'SHA256SUMS').open('x', encoding='ascii') as stream:
        stream.write('\n'.join(rows) + '\n')

out.mkdir()
core = out/'Core'; core.mkdir()
refs = {}
for line in (baseline/'Core/SHA256SUMS').read_text(encoding='ascii').splitlines():
    digest, name = line.split('  ', 1)
    if name in ('Iris-Production-V38.blend', 'Iris-Production-V38.glb',
                'motion/Iris-Check.glb', 'motion/Iris-Reach.glb'):
        refs['assets/V38/Core/' + name] = digest
write_json(core/'reference.json', {'version': 'V38', 'unchanged': True, 'sha256': refs,
    'reason': 'Core head UV is retained; its V38 complexion has low measured distortion.'})
write_json(core/'source-uv-audit.json',
           json.loads((baseline/'Core/source-uv-audit.json').read_text(encoding='utf-8')))
mmd = out/'MMD'; mmd.mkdir()
for kind in ('standard','physics'):
    shutil.copytree(build/'v39-mmd-head'/kind, mmd/kind)
    result = subprocess.run([sys.executable, str(root/'tools/audit_pmx_uv_transfer.py'),
        '--region','head','--baseline',str(baseline/f'MMD/{kind}/Iris-V38.pmx'),
        '--candidate',str(mmd/kind/'Iris-V39.pmx'),
        '--mapping',str(build/'v39-mmd-head/vertex-source-map.json'),
        '--parser',str(args.parser.resolve())], capture_output=True, text=True, check=True)
    line = next(s for s in result.stdout.splitlines() if s.startswith('PMX_UV_PARITY '))
    write_json(mmd/f'{kind}-uv-parity.json', json.loads(line.split(' ', 1)[1]))
shutil.copy2(build/'v39-mmd-head/vertex-source-map.json', mmd)
shutil.copy2(build/'v39-mmd-head/report.json', mmd/'pmx-plan.json')
shutil.copy2(build/'v39-head-unwrap.npz', mmd/'head-unwrap.npz')
with np.load(build/'v39-head-unwrap.npz', allow_pickle=False) as data:
    write_json(mmd/'head-unwrap-report.json', json.loads(str(data['report'])))
shutil.copy2(build/'v39-head-atlas/report.json', mmd/'head-atlas-report.json')
shutil.copy2(build/'v39-head-render-comparison.json', mmd/'render-comparison.json')
for name in ('Check','Reach'):
    shutil.copy2(baseline/'MMD'/f'{name}.vmd', mmd)
    data = json.loads((build/f'v39-head-motion-{name}.json').read_text(encoding='utf-8-sig'))
    data['model'] = 'physics/Iris-V39.pmx'; data['motion'] = f'{name}.vmd'
    write_json(mmd/f'{name}-motion-audit.json', data)
preview = mmd/'preview'; preview.mkdir()
for kind in ('baseline','candidate'):
    for view in ('front','quarter','profile','rear'):
        with (preview/f'{kind}-{view}.png').open('xb') as stream:
            stream.write(strip_png_text((build/f'v39-head-review-{kind}/{view}.png').read_bytes()))
(mmd/'README.txt').write_text('V39 re-unwraps the complexion with a rear seam and rebakes '
    'the V38 color texture. Previews use simplified Blender shading. Native MMD playback '
    'is unverified. Check and Reach use MMD Tools simulation.\n', encoding='utf-8')
(out/'README.txt').write_text('Iris V39 pairs the unchanged V38 Core with the V39 MMD '
    'head atlas. See Core/reference.json for paths and hashes.\n', encoding='utf-8')
for folder in (core, mmd, out):
    manifest(folder)
print('Created', out)
