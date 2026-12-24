"""Package the V35 GLB compatibility revision and its unchanged V34 assets."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
build = root / 'build'
baseline = root / 'assets' / 'V34'
output = root / 'assets' / 'V35'
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
static = build / 'core-v35-tangents' / 'Iris-Production-V35-repaired.glb'
motion = build / 'core-v35-motion'
required = [static, build / 'v35-repaired-validation.json', build / 'v35-glb-surface-parity.log']
required += [motion / f'Iris-{n}.glb' for n in ('Check', 'Reach')]
required += [build / f'v35-{n.lower()}-{suffix}' for n in ('Check', 'Reach')
             for suffix in ('gltf-validation.json', 'glb-audit.log')]
required += [baseline / 'Core' / 'Iris-Production-V34.blend', baseline / 'MMD' / 'SHA256SUMS']
if output.exists() or any(not p.is_file() for p in required):
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print(f'Preview only: create {output} from {len(required)} required inputs and V34 assets.')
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

core = output / 'Core'; core.mkdir(parents=True)
shutil.copy2(baseline / 'Core' / 'Iris-Production-V34.blend', core)
shutil.copy2(static, core / 'Iris-Production-V35.glb')
for name in ('clearance-report.json', 'crown-uv-audit.json', 'expression-parity.json',
             'hair-rest-audit.json', 'surface-parity.json'):
    shutil.copy2(baseline / 'Core' / name, core)
shutil.copytree(baseline / 'Core' / 'preview', core / 'preview')
validation = json.loads((build / 'v35-repaired-validation.json').read_text(encoding='utf-8-sig'))
validation['uri'] = 'Iris-Production-V35.glb'
if validation['issues']['numErrors'] or validation['issues']['numWarnings']:
    raise SystemExit('Static validation has errors or warnings')
write_json(core / 'gltf-validation.json', validation)
write_json(core / 'glb-surface-parity.json',
           read_log(build / 'v35-glb-surface-parity.log', 'GLB_SURFACE_PARITY'))
clips = core / 'motion'; clips.mkdir()
for name in ('Check', 'Reach'):
    key = name.lower()
    shutil.copy2(motion / f'Iris-{name}.glb', clips)
    shutil.copy2(build / f'v35-{key}-gltf-validation.json', clips / f'{name}-gltf-validation.json')
    write_json(clips / f'{name}-audit.json',
               read_log(build / f'v35-{key}-glb-audit.log', 'CORE_MOTION_AUDIT'))
shutil.copytree(baseline / 'MMD', output / 'MMD')
(core / 'README.txt').write_text(
    'Iris V35 GLB. Explicit tangents and root-level skinned meshes improve glTF portability. '
    'The Blender source and geometry are inherited from V34. Check and Reach use V34 motion. '
    'The MMD package is unchanged from V34.\n', encoding='utf-8')
(output / 'README.txt').write_text(
    'Iris V35 delivery. Core GLB compatibility is revised. The Blender source and MMD files '
    'retain their V34 filenames and content.\n', encoding='utf-8')
for folder in (core, output):
    manifest(folder)
print('Created', output)
