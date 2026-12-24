"""Package the reviewed V37 cloth materials and PMX UV transfer."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
build = root / 'build'; baseline = root / 'assets' / 'V36'; out = root / 'assets' / 'V37'
parser = argparse.ArgumentParser()
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
core = build / 'core-v37-cloth'; glb = build / 'core-v37-fixed'
motion = build / 'core-v37-motion-fixed'; maps = build / 'cloth-weave-v37-final'
mmd = build / 'mmd-v37-final'
required = [core / 'Iris-Production-V37.blend', glb / 'Iris-Production-V37.glb',
    maps / 'report.json', build / 'mmd-cloth-textures-v37/report.json',
    mmd / 'vertex-source-map.json', mmd / 'uv-repair-report.json',
    build / 'mmd-v37-refined/uv-transfer-report.json', build / 'v37-core-material-audit.log',
    build / 'v37-glb-surface-audit.log', build / 'v37-pbr-audit.json',
    build / 'v37-cloth-uv-all.json', build / 'v37-pmx-cloth-uv.json',
    build / 'v37-correspondence-color.json', build / 'v37-delivery-pmx-package.json']
required += list(maps.glob('*.png'))
required += [mmd / k / 'Iris-V37.pmx' for k in ('standard', 'physics')]
required += [build / f'v37-fixed-{n}-gltf-validation.json' for n in ('static', 'check', 'reach')]
required += [build / f'v37-{n}-motion-audit.log' for n in ('check', 'reach')]
required += [build / f'v37-verified-pmx-{n}.log' for n in ('standard', 'physics')]
required += [build / f'v37-verified-mmd-{n}.json' for n in ('check', 'reach')]
required += [motion / f'Iris-{n}.glb' for n in ('Check', 'Reach')]
for view in ('blouse', 'skirt', 'wide'):
    for variant in ('baseline', 'candidate'):
        required.append(build / f'cloth-review-v37-{variant}' / f'{view}.png')
        required.append(build / f'mmd-cloth-review-v37-final-{variant}' / f'{view}.png')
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

def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

def manifest(folder):
    target = folder / 'SHA256SUMS'; rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file() and p != target):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    with target.open('x', encoding='ascii') as stream:
        stream.write('\n'.join(rows) + '\n')

dest = out / 'Core'; dest.mkdir(parents=True)
shutil.copy2(core / 'Iris-Production-V37.blend', dest)
shutil.copy2(glb / 'Iris-Production-V37.glb', dest)
shutil.copy2(build / 'v37-fixed-static-gltf-validation.json', dest / 'gltf-validation.json')
shutil.copy2(build / 'v37-pbr-audit.json', dest / 'pbr-audit.json')
shutil.copy2(build / 'v37-cloth-uv-all.json', dest / 'source-uv-density.json')
write_json(dest / 'surface-parity.json', read_log(build / 'v37-core-material-audit.log', 'CORE_SURFACE_PARITY'))
write_json(dest / 'glb-surface-parity.json',
           read_log(build / 'v37-glb-surface-audit.log', 'GLB_SURFACE_PARITY'))
textures = dest / 'textures'; textures.mkdir()
for path in sorted(maps.glob('*.png')):
    shutil.copy2(path, textures)
shutil.copy2(maps / 'report.json', dest / 'weave-report.json')
preview = dest / 'preview'; preview.mkdir()
for variant in ('baseline', 'candidate'):
    for view in ('blouse', 'skirt', 'wide'):
        shutil.copy2(build / f'cloth-review-v37-{variant}' / f'{view}.png', preview / f'{variant}-{view}.png')
clips = dest / 'motion'; clips.mkdir()
for name in ('Check', 'Reach'):
    key = name.lower()
    shutil.copy2(motion / f'Iris-{name}.glb', clips)
    shutil.copy2(build / f'v37-fixed-{key}-gltf-validation.json', clips / f'{name}-gltf-validation.json')
    write_json(clips / f'{name}-audit.json',
               read_log(build / f'v37-{key}-motion-audit.log', 'CORE_MOTION_AUDIT'))
(dest / 'README.txt').write_text(
    'Iris V37 Core. Garments use a separate UV_Cloth_Weave layer for procedural '
    'normal and roughness maps. Original UVs, geometry and animation are retained. '
    'Weave parameters are artistic estimates.\n', encoding='utf-8')

dest = out / 'MMD'; dest.mkdir()
for kind in ('standard', 'physics'):
    shutil.copytree(mmd / kind, dest / kind)
shutil.copy2(mmd / 'physics' / 'Iris-V37.pmx', dest)
shutil.copytree(mmd / 'physics' / 'tex', dest / 'tex')
shutil.copy2(mmd / 'vertex-source-map.json', dest)
shutil.copy2(mmd / 'uv-repair-report.json', dest)
shutil.copy2(build / 'mmd-v37-refined' / 'uv-transfer-report.json', dest)
shutil.copy2(build / 'mmd-cloth-textures-v37' / 'report.json', dest / 'cloth-texture-report.json')
shutil.copy2(build / 'v37-pmx-cloth-uv.json', dest / 'source-uv-density.json')
shutil.copy2(build / 'v37-correspondence-color.json', dest / 'core-correspondence.json')
shutil.copy2(build / 'v37-delivery-pmx-package.json', dest / 'pmx-audit.json')
for variant in ('baseline', 'candidate'):
    shutil.copy2(build / f'v37-uv-coverage-{variant}.json', dest / f'uv-coverage-{variant}.json')
for kind in ('standard', 'physics'):
    write_json(dest / f'{kind}-uv-parity.json',
               read_log(build / f'v37-verified-pmx-{kind}.log', 'PMX_UV_PARITY'))
checks = dest / 'physics-check'; checks.mkdir()
summary = {}
for name in ('Check', 'Reach'):
    key = name.lower()
    shutil.copy2(baseline / 'MMD' / f'{name}.vmd', dest)
    data = json.loads((build / f'v37-verified-mmd-{key}.json').read_text(encoding='utf-8-sig'))
    data['model'] = 'physics/Iris-V37.pmx'; data['motion'] = f'{name}.vmd'
    write_json(checks / f'{name}-hair.json', data)
    summary[name] = {k: data[k] for k in ('frames', 'rest_crossing_pairs',
        'distinct_pairs_absent_at_rest', 'worst_frame', 'skirt_overlap_sample_count')}
write_json(dest / 'hair-motion-summary.json', {'method': 'MMD Tools with PMX mask compatibility',
    'motions': summary, 'limitations': 'Native MMD playback remains unverified.'})
preview = dest / 'preview'; preview.mkdir()
for variant in ('baseline', 'candidate'):
    for view in ('blouse', 'skirt', 'wide'):
        shutil.copy2(build / f'mmd-cloth-review-v37-final-{variant}' / f'{view}.png',
                     preview / f'{variant}-{view}.png')
(dest / 'README.txt').write_text(
    'Iris V37 MMD. Garment UVs are projected from Core with seam vertex splits. '
    'Vertex positions, skinning, morphs and physics are preserved. Diffuse weave is '
    'an artistic approximation for PMX. Previews use simplified Blender shading. '
    'Native MMD playback remains unverified.\n', encoding='utf-8')
(out / 'README.txt').write_text(
    'Iris V37 Core and MMD. Woven garment PBR maps and projected MMD garment UVs. '
    'V36 remains the baseline.\n', encoding='utf-8')
for folder in (out / 'Core', out / 'MMD', out):
    manifest(folder)
print('Created', out)
