"""Package the V38 skin material and PMX UV revision from verified outputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.png_metadata import strip_png_text

root = Path(__file__).resolve().parents[1]
build = root / 'build'; baseline = root / 'assets' / 'V37'; out = root / 'assets' / 'V38'
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
core = build / 'core-v38-release'; motion = build / 'core-v38-release-motion'
mmd = build / 'mmd-v38-reprojected'; maps = build / 'skin-maps-v38'
hand = build / 'hand-albedo-v38-safe'
required = [core / 'Iris-Production-V38.blend', core / 'Iris-Production-V38.glb',
    maps / 'report.json', hand / 'hand-albedo.png', hand / 'report.json',
    build / 'v38-hand-color-audit.json', build / 'v38-skin-core-audit.json',
    build / 'v38-skin-correspondence.json', build / 'v38-release-core-surface.log',
    build / 'v38-release-glb-surface.log', build / 'v38-release-pbr.json',
    build / 'v38-reprojected-pmx-package.json', build / 'v38-uv-coverage-baseline.json',
    build / 'v38-reprojected-uv-coverage.json', mmd / 'vertex-source-map.json',
    mmd / 'uv-repair-report.json', build / 'mmd-v38-uv-reprojected/uv-transfer-report.json',
    build / 'mmd-skin-textures-v38-release/report.json']
required += list(maps.glob('*.png'))
required += [mmd / k / 'Iris-V38.pmx' for k in ('standard', 'physics')]
required += [build / f'v38-release-{n}-gltf-validation.json' for n in ('static', 'check', 'reach')]
required += [build / f'v38-release-{n}-motion.log' for n in ('check', 'reach')]
required += [build / f'v38-reprojected-pmx-{n}.log' for n in ('standard', 'physics')]
required += [build / f'v38-reprojected-mmd-{n}.json' for n in ('check', 'reach')]
required += [build / f'v38-reach-repeat-{n}.json' for n in ('baseline', 'candidate-a', 'candidate-b')]
required += [motion / f'Iris-{n}.glb' for n in ('Check', 'Reach')]
for view in ('face', 'neck', 'hand', 'wide'):
    for folder in ('skin-review-v38-baseline', 'skin-review-v38-release',
                   'mmd-skin-review-v38-baseline', 'mmd-skin-review-v38-reprojected'):
        required.append(build / folder / f'{view}.png')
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

def copy_preview(source, destination):
    with destination.open('xb') as stream:
        stream.write(strip_png_text(source.read_bytes()))

def manifest(folder):
    target = folder / 'SHA256SUMS'; rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p != target):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    with target.open('x', encoding='ascii') as stream:
        stream.write('\n'.join(rows) + '\n')

dest = out / 'Core'; dest.mkdir(parents=True)
for name in ('Iris-Production-V38.blend', 'Iris-Production-V38.glb'):
    shutil.copy2(core / name, dest)
textures = dest / 'textures'; textures.mkdir()
for path in sorted(maps.glob('*.png')):
    shutil.copy2(path, textures)
shutil.copy2(hand / 'hand-albedo.png', textures / 'skin-hands-albedo.png')
for source, name in [(maps/'report.json','skin-map-report.json'), (hand/'report.json','hand-albedo-report.json'),
    (build/'v38-hand-color-audit.json','hand-color-audit.json'), (build/'v38-skin-core-audit.json','source-uv-audit.json'),
    (build/'v38-release-pbr.json','pbr-audit.json'), (build/'v38-release-static-gltf-validation.json','gltf-validation.json')]:
    shutil.copy2(source, dest / name)
write_json(dest / 'surface-parity.json', read_log(build/'v38-release-core-surface.log','CORE_SURFACE_PARITY'))
write_json(dest / 'glb-surface-parity.json', read_log(build/'v38-release-glb-surface.log','GLB_SURFACE_PARITY'))
preview = dest / 'preview'; preview.mkdir()
for label, folder in [('baseline','skin-review-v38-baseline'), ('candidate','skin-review-v38-release')]:
    for view in ('face','neck','hand','wide'):
        copy_preview(build/folder/f'{view}.png', preview/f'{label}-{view}.png')
clips = dest / 'motion'; clips.mkdir()
for name in ('Check','Reach'):
    key = name.lower()
    shutil.copy2(motion/f'Iris-{name}.glb', clips)
    shutil.copy2(build/f'v38-release-{key}-gltf-validation.json', clips/f'{name}-gltf-validation.json')
    write_json(clips/f'{name}-audit.json', read_log(build/f'v38-release-{key}-motion.log','CORE_MOTION_AUDIT'))
(dest/'README.txt').write_text('Iris V38 Core. Skin normal and roughness maps use UV_Skin_Micro. '
    'The hand albedo has a localized palm correction. Pores and roughness are artistic estimates.\n',
    encoding='utf-8')

dest = out / 'MMD'; dest.mkdir()
for kind in ('standard','physics'):
    shutil.copytree(mmd/kind, dest/kind)
shutil.copy2(mmd/'physics/Iris-V38.pmx', dest)
shutil.copytree(mmd/'physics/tex', dest/'tex')
shutil.copy2(mmd/'vertex-source-map.json', dest)
shutil.copy2(mmd/'uv-repair-report.json', dest)
shutil.copy2(build/'mmd-v38-uv-reprojected/uv-transfer-report.json', dest)
shutil.copy2(build/'mmd-skin-textures-v38-release/report.json', dest/'skin-texture-report.json')
shutil.copy2(build/'v38-reprojected-pmx-package.json', dest/'pmx-audit.json')
shutil.copy2(build/'v38-skin-correspondence.json', dest/'core-correspondence.json')
shutil.copy2(build/'v38-uv-coverage-baseline.json', dest/'uv-coverage-baseline.json')
shutil.copy2(build/'v38-reprojected-uv-coverage.json', dest/'uv-coverage-candidate.json')
for kind in ('standard','physics'):
    write_json(dest/f'{kind}-uv-parity.json', read_log(build/f'v38-reprojected-pmx-{kind}.log','PMX_UV_PARITY'))
checks = dest/'physics-check'; checks.mkdir()
for name in ('Check','Reach'):
    key = name.lower()
    shutil.copy2(baseline/'MMD'/f'{name}.vmd', dest)
    data = json.loads((build/f'v38-reprojected-mmd-{key}.json').read_text(encoding='utf-8-sig'))
    data['model'] = 'physics/Iris-V38.pmx'; data['motion'] = f'{name}.vmd'
    write_json(checks/f'{name}-hair.json', data)
repeats = {}
for label, path in [('initial',build/'v38-reprojected-mmd-reach.json')] + [
        (n,build/f'v38-reach-repeat-{n}.json') for n in ('baseline','candidate-a','candidate-b')]:
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    repeats[label] = {k: data[k] for k in ('distinct_pairs_absent_at_rest',
        'max_hair_rigid_speed_mps','skirt_overlap_sample_count')}
write_json(dest/'reach-repeat-summary.json', {'runs': repeats,
    'limitations': 'MMD Tools simulation varied across runs. Native MMD playback is unverified.'})
preview = dest/'preview'; preview.mkdir()
for label, folder in [('baseline','mmd-skin-review-v38-baseline'),
                      ('candidate','mmd-skin-review-v38-reprojected')]:
    for view in ('face','neck','hand','wide'):
        copy_preview(build/folder/f'{view}.png', preview/f'{label}-{view}.png')
(dest/'README.txt').write_text('Iris V38 MMD. Neck and hand UVs are projected from Core; '
    'the face UV is retained. Skin color textures are derived from Core and the neck swatch. '
    'Previews use simplified Blender shading. Native MMD playback remains unverified.\n', encoding='utf-8')
(out/'README.txt').write_text('Iris V38 Core and MMD. Skin microrelief, hand color correction '
    'and PMX skin UV transfer. V37 remains the baseline.\n', encoding='utf-8')
for folder in (out/'Core', out/'MMD', out):
    manifest(folder)
print('Created', out)
