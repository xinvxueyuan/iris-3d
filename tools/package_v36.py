"""Package the V36 hair-material revision after its audits and visual review."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
build = root / 'build'
baseline = root / 'assets' / 'V35'
out = root / 'assets' / 'V36'
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
normal = build / 'hair-normal-v36-final'
core = build / 'core-v36-material'
glb = build / 'core-v36-fixed'
motion = build / 'core-v36-motion-fixed'
mmd = build / 'mmd-v36-detail-final'
required = [core / 'Iris-Production-V36.blend', glb / 'Iris-Production-V36.glb',
            normal / 'hair-fiber-normal.png', normal / 'normal-report.json',
            mmd / 'hair-diffuse-report.json', build / 'v36-pbr-audit.json',
            build / 'v36-source-uv-density.json', build / 'v36-core-surface-parity.log',
            build / 'v36-glb-surface-parity.log', build / 'v36-final-pmx-audit.json']
required += [build / f'v36-fixed-{n}-gltf-validation.json' for n in ('static', 'check', 'reach')]
required += [build / f'v36-{n}-glb-audit.log' for n in ('check', 'reach')]
required += [build / f'v36-pmx-{n}-parity.log' for n in ('standard', 'physics')]
required += [build / f'v36-mmd-{n}-hair.json' for n in ('check', 'reach')]
required += [motion / f'Iris-{n}.glb' for n in ('Check', 'Reach')]
required += [mmd / k / 'Iris-V36.pmx' for k in ('standard', 'physics')]
required += [build / p for p in (
    'hair-material-v36-prepared-close/prepared.png', 'hair-material-v36-prepared-wide/prepared.png',
    'hair-material-review-v36-lit/linear-normal.png', 'hair-material-review-v36-uv/linear-normal.png',
    'mmd-hair-review-v36/source.png', 'mmd-hair-review-v36/candidate.png')]
if out.exists() or any(not p.is_file() for p in required):
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print(f'Preview only: create {out} from {len(required)} inputs.')
    raise SystemExit(0)

def read_log(path, prefix):
    raw = path.read_bytes()
    text = raw.decode('utf-16') if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else raw.decode('utf-8-sig')
    return json.loads(next(line[len(prefix) + 1:] for line in text.splitlines()
                           if line.startswith(prefix + ' ')))

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

def manifest(folder):
    target = folder / 'SHA256SUMS'; rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p != target):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    with target.open('x', encoding='ascii') as stream:
        stream.write('\n'.join(rows) + '\n')

dest = out / 'Core'; dest.mkdir(parents=True)
shutil.copy2(core / 'Iris-Production-V36.blend', dest)
shutil.copy2(glb / 'Iris-Production-V36.glb', dest)
textures = dest / 'textures'; textures.mkdir()
shutil.copy2(normal / 'hair-fiber-normal.png', textures)
shutil.copy2(normal / 'normal-report.json', dest / 'hair-normal-report.json')
shutil.copy2(build / 'v36-source-uv-density.json', dest / 'source-uv-density.json')
shutil.copy2(build / 'v36-pbr-audit.json', dest / 'pbr-audit.json')
shutil.copy2(build / 'v36-fixed-static-gltf-validation.json', dest / 'gltf-validation.json')
write_json(dest / 'surface-parity.json', read_log(build / 'v36-core-surface-parity.log', 'CORE_SURFACE_PARITY'))
write_json(dest / 'glb-surface-parity.json',
           read_log(build / 'v36-glb-surface-parity.log', 'GLB_SURFACE_PARITY'))
preview = dest / 'preview'; preview.mkdir()
for source, name in [('hair-material-review-v36-lit/linear-normal.png', 'linear-baseline-wide.png'),
                     ('hair-material-review-v36-uv/linear-normal.png', 'linear-baseline-close.png'),
                     ('hair-material-v36-prepared-wide/prepared.png', 'V36-wide.png'),
                     ('hair-material-v36-prepared-close/prepared.png', 'V36-close.png')]:
    shutil.copy2(build / source, preview / name)
clips = dest / 'motion'; clips.mkdir()
for name in ('Check', 'Reach'):
    key = name.lower()
    shutil.copy2(motion / f'Iris-{name}.glb', clips)
    shutil.copy2(build / f'v36-fixed-{key}-gltf-validation.json', clips / f'{name}-gltf-validation.json')
    write_json(clips / f'{name}-audit.json',
               read_log(build / f'v36-{key}-glb-audit.log', 'CORE_MOTION_AUDIT'))
(dest / 'README.txt').write_text(
    'Iris V36 Core. Hair_3/Hair_4 use a packed directional normal on UV_Hair_Fiber. '
    'The original UV layers and geometry are retained. Original normal images use Non-Color. '
    'The generated relief is an artistic estimate.\n', encoding='utf-8')

dest = out / 'MMD'; dest.mkdir()
for kind in ('standard', 'physics'):
    shutil.copytree(mmd / kind, dest / kind)
shutil.copy2(mmd / 'physics' / 'Iris-V36.pmx', dest)
shutil.copytree(mmd / 'physics' / 'tex', dest / 'tex')
shutil.copy2(mmd / 'hair-diffuse-report.json', dest)
shutil.copy2(build / 'v36-final-pmx-audit.json', dest / 'pmx-audit.json')
for kind in ('standard', 'physics'):
    write_json(dest / f'{kind}-material-parity.json',
               read_log(build / f'v36-pmx-{kind}-parity.log', 'PMX_MATERIAL_PARITY'))
checks = dest / 'physics-check'; checks.mkdir()
comparison = {}
for name in ('Check', 'Reach'):
    key = name.lower()
    shutil.copy2(baseline / 'MMD' / f'{name}.vmd', dest)
    report = json.loads((build / f'v36-mmd-{key}-hair.json').read_text(encoding='utf-8-sig'))
    report['model'] = 'physics/Iris-V36.pmx'; report['motion'] = f'{name}.vmd'
    write_json(checks / f'{name}-hair.json', report)
    comparison[name] = {k: report[k] for k in ('frames', 'rest_crossing_pairs',
        'distinct_pairs_absent_at_rest', 'worst_frame', 'skirt_overlap_sample_count')}
write_json(dest / 'hair-motion-summary.json', {'method': 'MMD Tools with PMX mask compatibility',
    'motions': comparison, 'limitations': 'Native MMD playback remains unverified.'})
preview = dest / 'preview'; preview.mkdir()
for name in ('source', 'candidate'):
    shutil.copy2(build / 'mmd-hair-review-v36' / f'{name}.png', preview / f'{name}.png')
(dest / 'README.txt').write_text(
    'Iris V36 MMD. Hair_4 uses a directional diffuse texture derived from the V34 source. '
    'PMX geometry, weights, morphs and physics are unchanged. Preview uses simplified '
    'Blender lighting. Native MMD playback remains unverified.\n', encoding='utf-8')
(out / 'README.txt').write_text(
    'Iris V36 Core and MMD. Directional hair detail and linear normal handling for Core, '
    'with a corresponding diffuse detail for MMD. V35 remains the baseline.\n', encoding='utf-8')
for folder in (out / 'Core', out / 'MMD', out):
    manifest(folder)
print('Created', out)
