"""Package a reviewed neck-interface candidate without full model copies."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

from public_png import copy_public_png

p = argparse.ArgumentParser()
for name in ('patch', 'surface', 'validation', 'motion', 'boundary', 'glb', 'pmx-standard', 'pmx-physics',
             'core-review', 'pmx-review', 'baseline-core', 'baseline-pmx', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--version', required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
reports = {'surface-audit.json': a.surface, 'validation.json': a.validation,
           'neck-motion.json': a.motion, 'neck-boundary.json': a.boundary, 'glb-orientation.json': a.glb,
           'pmx-standard-skin.json': a.pmx_standard, 'pmx-physics-skin.json': a.pmx_physics}
images = {f'core-{v}.png': a.core_review/(v+'.png')
          for v in ('neck-front', 'neck-side', 'neck-rear', 'neck-quarter', 'body-quarter')}
images.update({f'pmx-{v}.png': a.pmx_review/(v+'.png')
               for v in ('neck-front', 'neck-side', 'neck-rear', 'neck-quarter')})
images.update({'baseline-core-quarter.png': a.baseline_core/'neck-quarter.png',
               'baseline-pmx-quarter.png': a.baseline_pmx/'neck-quarter.png'})
if not a.version.isalnum() or a.output.exists() or not all(
        f.is_file() for f in (a.patch, *reports.values(), *images.values())):
    raise SystemExit('Invalid paths')
with a.patch.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
data = {name: json.loads(path.read_text(encoding='utf-8-sig')) for name, path in reports.items()}
for name, report in data.items():
    key = ('candidate' + '_sha256') if name == 'neck-motion.json' else 'patch_sha256'
    if report[key] != digest:
        raise ValueError(f'Mismatched evidence: {name}')
surface = data['surface-audit.json']
if any(s['reversed'] for pose in surface['poses'].values() for s in pose.values()):
    raise ValueError('Source surface reversal')
if any(s['reversed'] for s in surface['added']['poses'].values()):
    raise ValueError('Added surface reversal')
validation = data['validation.json']
if validation['glb']['errors'] or validation['glb']['warnings'] or validation['blender']['verified_expression_drivers'] != 4:
    raise ValueError('Format validation failed')
for name in ('glb-orientation.json', 'pmx-standard-skin.json', 'pmx-physics-skin.json'):
    if data[name]['orientation' if name.startswith('pmx') else 'materials']['Iris_1']['opposed_normals']:
        raise ValueError('Inverted iris')
for name in ('pmx-standard-skin.json', 'pmx-physics-skin.json'):
    if data[name]['max_influences'] > 4 or data[name]['max_weight_error'] > 1e-6:
        raise ValueError('Invalid PMX weights')
if any(w['max_weight_error'] > 1e-6 or w['max_influences'] > 4
       for w in data['glb-orientation.json']['weights'].values()):
    raise ValueError('Invalid GLB weights')
motion = data['neck-motion.json']['poses']
rim = data['neck-boundary.json']['rim_edges']
if rim['outside'] or rim['signed_m'][-1] > -.0004:
    raise ValueError('Exposed neck boundary')
uv = data['neck-boundary.json']['uv']
if uv['wrap_crossings'] or uv['degenerate']:
    raise ValueError('Invalid cylindrical UV triangles')
for pose in motion.values():
    if pose['candidate']['contact']['p95_mm'] > pose['baseline']['contact']['p95_mm']:
        raise ValueError('Contact motion regressed')
print(json.dumps({'version': a.version, 'patch_sha256': digest,
                  'files': 1+len(reports)+len(images)+2, 'output': str(a.output)}))
if a.execute:
    a.output.mkdir(parents=True, exist_ok=False)
    for src, name in [(a.patch, 'head-patch.npz'), *((p, n) for n, p in reports.items())]:
        with src.open('rb') as inp, (a.output/name).open('xb') as out:
            shutil.copyfileobj(inp, out)
    for name, src in images.items():
        copy_public_png(src, a.output/name)
    (a.output/'README.txt').write_text(
        f'{a.version} Iris 头颈连接实验候选，直接应用于 V68。\n'
        '包含 V73 解剖头部、身体表面拟合、接触区蒙皮转移和肤色匹配。\n'
        '使用 tools/apply_eye_patch_blend.py、apply_eye_patch_glb.py 或 apply_eye_patch_pmx.py。'
        '默认仅检查，--execute 写入新文件。PMX 需要 MMD Tools 解析器。\n'
        '生成方法见 tools/fit_neck_interface.py。预览使用 Blender 光照。'
        '原生 MMD 回放与极端动作仍需验证。\n', encoding='utf-8')
    rows = []
    for file in sorted(a.output.iterdir()):
        with file.open('rb') as f:
            rows.append(f'{hashlib.file_digest(f, "sha256").hexdigest()}  {file.name}')
    (a.output/'SHA256SUMS').write_text('\n'.join(rows)+'\n', encoding='ascii')
