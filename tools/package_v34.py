"""Create a new V34 asset package from reviewed build outputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
build = root / 'build'
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
out = root / 'assets' / 'V34'
core = build / 'core-v34-ready'
mmd = build / 'mmd-v34-clearance'
motion = build / 'core-v34-motion'
required = [core / f'Iris-Production-V34.{ext}' for ext in ('blend', 'glb')]
required += [mmd / kind / 'Iris-V34.pmx' for kind in ('standard', 'physics')]
required += [motion / f'Iris-{name}.glb' for name in ('Check', 'Reach')]
required += [build / f'v34-{name}-gltf-validation.json' for name in ('static', 'check', 'reach')]
required += [build / f'v34-{name}.log' for name in
             ('core-rest-audit', 'final-surface-parity', 'expression-parity', 'crown-uv', 'check-glb-audit', 'reach-glb-audit')]
required += [build / 'v34-pmx-audit.json']
required += [build / f'v34-{name}-pose-audit.json' for name in ('Check', 'Reach')]
required += [build / 'core-v34-smooth2' / 'core-clearance-report.json']
required += [build / 'core-v34-ready-review' / f'{name}.png' for name in ('quarter', 'side')]
required += [root / 'assets' / 'V33' / 'MMD' / f'{name}.vmd' for name in ('Check', 'Reach')]
required += [root / 'assets' / 'V33' / 'MMD' / 'physics-check' / f'{name}-hair.json'
             for name in ('Check', 'Reach')]
for path in required:
    if not path.is_file():
        raise SystemExit(f'Missing input: {path}')
if out.exists():
    raise SystemExit(f'Output already exists: {out}')
if not args.execute:
    print(f'Preview only: {len(required)} inputs, create {out}. Pass --execute.')
    raise SystemExit(0)

def log_json(path, prefix):
    raw = path.read_bytes()
    text = raw.decode('utf-16') if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else raw.decode('utf-8-sig')
    line = next(line for line in text.splitlines() if line.startswith(prefix + ' '))
    return json.loads(line[len(prefix) + 1:])

def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

def manifest(folder):
    target = folder / 'SHA256SUMS'
    rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p != target):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    target.write_text('\n'.join(rows) + '\n', encoding='ascii')

dest = out / 'Core'; dest.mkdir(parents=True)
for ext in ('blend', 'glb'):
    shutil.copy2(core / f'Iris-Production-V34.{ext}', dest)
shutil.copy2(build / 'v34-static-gltf-validation.json', dest / 'gltf-validation.json')
write_json(dest / 'hair-rest-audit.json', log_json(build / 'v34-core-rest-audit.log', 'CORE_HAIR_REST'))
write_json(dest / 'surface-parity.json', log_json(build / 'v34-final-surface-parity.log', 'CORE_SURFACE_PARITY'))
write_json(dest / 'expression-parity.json', log_json(build / 'v34-expression-parity.log', 'CORE_EXPRESSION_PARITY'))
write_json(dest / 'crown-uv-audit.json', log_json(build / 'v34-crown-uv.log', 'CORE_CROWN_UV'))
shutil.copy2(build / 'core-v34-smooth2' / 'core-clearance-report.json', dest / 'clearance-report.json')
shutil.copytree(build / 'core-v34-ready-review', dest / 'preview')
clips = dest / 'motion'; clips.mkdir()
for name in ('Check', 'Reach'):
    key = name.lower()
    shutil.copy2(motion / f'Iris-{name}.glb', clips)
    shutil.copy2(build / f'v34-{key}-gltf-validation.json', clips / f'{name}-gltf-validation.json')
    write_json(clips / f'{name}-audit.json',
               log_json(build / f'v34-{key}-glb-audit.log', 'CORE_MOTION_AUDIT'))
dest = out / 'MMD'; dest.mkdir()
for kind in ('standard', 'physics'):
    shutil.copytree(mmd / kind, dest / kind)
shutil.copy2(mmd / 'physics' / 'Iris-V34.pmx', dest)
shutil.copytree(mmd / 'physics' / 'tex', dest / 'tex')
shutil.copy2(build / 'v34-pmx-audit.json', dest / 'pmx-audit.json')
checks = dest / 'physics-check'; checks.mkdir()
comparison = {}
for name in ('Check', 'Reach'):
    shutil.copy2(root / 'assets' / 'V33' / 'MMD' / f'{name}.vmd', dest)
    report = json.loads((build / f'v34-{name}-pose-audit.json').read_text(encoding='utf-8-sig'))
    report['model'] = 'physics/Iris-V34.pmx'; report['motion'] = f'{name}.vmd'
    write_json(checks / f'{name}-hair.json', report)
    baseline = json.loads((root / 'assets' / 'V33' / 'MMD' / 'physics-check' /
                           f'{name}-hair.json').read_text(encoding='utf-8-sig'))
    fields = ('frames', 'rest_crossing_pairs', 'distinct_pairs_absent_at_rest',
              'worst_frame', 'skirt_overlap_sample_count', 'max_hair_rigid_speed_mps',
              'max_hair_angular_speed_radps')
    comparison[name] = {version: {k: data[k] for k in fields}
                        for version, data in (('V33', baseline), ('V34', report))}
write_json(dest / 'hair-motion-comparison.json', {
    'method': 'MMD Tools with PMX non-collision mask compatibility mapping',
    'comparison': comparison,
    'limitations': 'Surface crossings only. Native MMD playback remains unverified.'})
(out / 'Core' / 'README.txt').write_text(
    'Iris V34 Core. Rear hair is refined against clothing surfaces. FK is the default. '
    'Existing constraints are muted and their configuration is recorded on the Iris armature. '
    'Check and Reach are baked from the V34 MMD Tools simulation.\n', encoding='utf-8')
(out / 'MMD' / 'README.txt').write_text(
    'Iris V34 MMD. Standard and physics models share geometry. Physics checks use MMD Tools '
    'with PMX collision-mask compatibility mapping. Native MMD playback remains unverified. '
    'Surface intersections do not detect containment or minimum clearance.\n', encoding='utf-8')
(out / 'README.txt').write_text(
    'Iris V34 Core and MMD. V33 remains available as a baseline.\n', encoding='utf-8')
for folder in (out / 'Core', out / 'MMD', out):
    manifest(folder)
print(f'Created {out}')
