"""Create PMX candidates with subtle directional diffuse hair detail.

PMX has no standard tangent-space normal slot. This creates an explicitly
artistic diffuse detail for Hair_4 from the existing texture and seeded noise.
"""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
for name in ('standard', 'physics', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--seed', type=int, default=20261225)
parser.add_argument('--strength', type=float, default=.012)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not all(p.is_file() for p in (args.standard, args.physics, args.parser)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not 0 < args.strength <= .03:
    raise SystemExit('Strength outside supported range')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
models = {kind: pmx.load(str(path.resolve())) for kind, path in
          [('standard', args.standard), ('physics', args.physics)]}
if models['standard'].faces != models['physics'].faces or any(
        a.co != b.co for a, b in zip(models['standard'].vertices, models['physics'].vertices)):
    raise SystemExit('Standard and physics geometry differ')
for model in models.values():
    hair = [m for m in model.materials if m.name_e == 'Hair_4']
    if len(hair) != 1 or Path(model.textures[hair[0].texture].path).name != 'strands.png':
        raise SystemExit('Unexpected Hair_4 texture')
source = args.physics.parent / 'tex' / 'strands.png'
with Image.open(source) as image:
    if image.size != (512, 1024) or image.mode != 'RGB':
        raise SystemExit('Expected the 512x1024 RGB strands texture')
    base = np.asarray(image.resize((2048, 4096), Image.Resampling.LANCZOS), dtype=np.float32)
h, w = base.shape[:2]
rng = np.random.default_rng(args.seed)
x = np.arange(w, dtype=np.float32)[None, :]
y = np.arange(h, dtype=np.float32)[:, None]
warp = 1.8 * np.sin(2 * np.pi * (3 * y / h) + .7) + .8 * np.sin(2 * np.pi * (7 * y / h + 5 * x / w))
field = np.zeros((h, w), np.float32)
for nx, ny, weight in [(28, 6, .45), (60, 14, .35), (100, 32, .20)]:
    grid = rng.standard_normal((ny, nx), dtype=np.float32)
    u = ((x + warp) * (nx / w) + rng.random() * nx) % nx
    v = (y * (ny / h) + rng.random() * ny) % ny
    ui = np.floor(u).astype(np.int32); vi = np.floor(v).astype(np.int32)
    fu = u - ui; fv = v - vi
    fu = fu * fu * (3 - 2 * fu); fv = fv * fv * (3 - 2 * fv)
    a = grid[vi % ny, ui % nx] * (1 - fu) + grid[vi % ny, (ui + 1) % nx] * fu
    b = grid[(vi + 1) % ny, ui % nx] * (1 - fu) + grid[(vi + 1) % ny, (ui + 1) % nx] * fu
    field += weight * (a * (1 - fv) + b * fv)
field -= field.mean()
field /= field.std()
field = np.clip(field, -2.5, 2.5)
result = np.rint(np.clip(base * (1 + args.strength * field[:, :, None]), 0, 255)).astype(np.uint8)
buffer = io.BytesIO()
Image.fromarray(result).save(buffer, format='PNG', compress_level=6)
png = buffer.getvalue()
report = {'source_size': [512, 1024], 'output_size': [w, h], 'seed': args.seed,
          'strength': args.strength, 'encoded_bytes': len(png),
          'sha256': hashlib.sha256(png).hexdigest(),
          'mean_rgb_delta': (result.mean((0, 1), dtype=np.float64) -
                             base.mean((0, 1), dtype=np.float64)).tolist(),
          'material': 'Hair_4',
          'method': 'Lanczos source resampling with periodic directional diffuse variation',
          'limitations': 'Added detail is an artistic approximation for PMX diffuse shading.'}
print('MMD_HAIR_DETAIL_PLAN', json.dumps(report), flush=True)
if not args.execute:
    raise SystemExit(0)
args.output.mkdir(parents=True)
for kind, path in [('standard', args.standard), ('physics', args.physics)]:
    model = models[kind]
    dest = args.output / kind; dest.mkdir()
    shutil.copytree(path.parent / 'tex', dest / 'tex')
    (dest / 'tex' / 'hair-fiber-diffuse.png').write_bytes(png)
    for texture in model.textures:
        texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
    texture = pmx.Texture(); texture.path = 'tex/hair-fiber-diffuse.png'
    index = len(model.textures); model.textures.append(texture)
    next(m for m in model.materials if m.name_e == 'Hair_4').texture = index
    pmx.save(str(dest / 'Iris-V36.pmx'), model)
(args.output / 'hair-diffuse-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
