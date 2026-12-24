"""Generate a subtle periodic skin microrelief and packed roughness maps."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--seed', type=int, default=20261226)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if args.output.exists():
    raise SystemExit('Output already exists')
n, cells = 1024, 64
rng = np.random.default_rng(args.seed)
cell = n / cells
x = np.arange(n, dtype=np.float32)[None, :] / cell
y = np.arange(n, dtype=np.float32)[:, None] / cell
ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
jx = rng.uniform(.12, .88, (cells, cells)).astype(np.float32)
jy = rng.uniform(.12, .88, (cells, cells)).astype(np.float32)
sx = rng.uniform(.075, .16, (cells, cells)).astype(np.float32)
sy = sx * rng.uniform(.65, 1.4, (cells, cells)).astype(np.float32)
angle = rng.uniform(0, 2 * np.pi, (cells, cells)).astype(np.float32)
amplitude = rng.uniform(.5, 1.2, (cells, cells)).astype(np.float32)
amplitude[rng.random((cells, cells)) < .18] = 0
height = np.zeros((n, n), np.float32)
for oy in (-1, 0, 1):
    for ox in (-1, 0, 1):
        cx, cy = (ix + ox) % cells, (iy + oy) % cells
        dx, dy = x - (ix + ox + jx[cy, cx]), y - (iy + oy + jy[cy, cx])
        ca, sa = np.cos(angle[cy, cx]), np.sin(angle[cy, cx])
        u = (dx * ca + dy * sa) / sx[cy, cx]
        v = (-dx * sa + dy * ca) / sy[cy, cx]
        height -= amplitude[cy, cx] * np.exp(-.5 * (u*u + v*v))
dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * .5
dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * .5
gain = np.tan(np.radians(1.0)) / np.sqrt(np.mean(dx*dx + dy*dy))
dx *= gain; dy *= gain
limit = np.minimum(1, np.tan(np.radians(5)) / np.maximum(np.hypot(dx, dy), 1e-9))
dx *= limit; dy *= limit
normal = np.stack((-dx, dy, np.ones_like(dx)), axis=2)
normal /= np.linalg.norm(normal, axis=2)[:, :, None]
images = {'skin-normal.png': np.rint((normal * .5 + .5) * 255).astype(np.uint8)}
variation = np.clip(-(height - height.mean()) / height.std(), -2.5, 2.5)
for base in (46, 48):
    rough = np.rint(np.clip(base / 100 + .009 * variation, 0, 1) * 255).astype(np.uint8)
    packed = np.zeros((n, n, 3), np.uint8); packed[:, :, 0] = 255; packed[:, :, 1] = rough
    images[f'skin-roughness-{base}.png'] = packed
tilt = np.degrees(np.arctan(np.hypot(dx, dy)))
report = {'size': [n, n], 'cells_per_tile': cells, 'seed': args.seed,
    'tilt_degrees_p50_p95_p99_max': [float(x) for x in (*np.quantile(tilt, [.5, .95, .99]), tilt.max())],
    'slope_rms': float(np.sqrt(np.mean(dx*dx + dy*dy))),
    'method': 'Periodic jittered elliptical pore depressions with bounded normal slopes',
    'limitations': 'Procedural stylized microrelief, not measured skin or a subsurface scattering model.'}
print('SKIN_MAP_PLAN', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    report['sha256'] = {}
    for name, pixels in images.items():
        path = args.output / name; Image.fromarray(pixels).save(path, compress_level=6)
        with path.open('rb') as stream:
            report['sha256'][name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
