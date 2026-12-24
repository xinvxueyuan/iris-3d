"""Generate periodic woven normal and roughness maps for Core garments."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if args.output.exists():
    raise SystemExit('Output already exists')
n = 1024
u = np.arange(n, dtype=np.float32)[None, :] / n
v = np.arange(n, dtype=np.float32)[:, None] / n
threads = 64
pu = threads * u + .08 * np.sin(2 * np.pi * (3 * v + 2 * u)) + .04 * np.sin(2 * np.pi * (7 * v - 5 * u))
pv = threads * v + .08 * np.sin(2 * np.pi * (2 * u - 3 * v)) + .04 * np.sin(2 * np.pi * (6 * u + 5 * v))
warp = (.5 + .5 * np.cos(2 * np.pi * pu)) ** 1.5
weft = (.5 + .5 * np.cos(2 * np.pi * pv)) ** 1.5
maps = {}; stats = {}
for fabric, tilt in [('twill', 3.5), ('voile', 2.5)]:
    over = (np.cos(.5 * np.pi * (pu - pv)) if fabric == 'twill'
            else np.cos(np.pi * pu) * np.cos(np.pi * pv))
    a = warp * (.72 + .28 * over); b = weft * (.72 - .28 * over)
    height = (a ** 4 + b ** 4) ** .25
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * .5
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * .5
    gain = np.tan(np.radians(tilt)) / np.sqrt(np.mean(dx * dx + dy * dy))
    dx *= gain; dy *= gain
    limit = np.minimum(1, np.tan(np.radians(12)) / np.maximum(np.hypot(dx, dy), 1e-9))
    dx *= limit; dy *= limit
    normal = np.stack((-dx, dy, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2)[:, :, None]
    maps[f'{fabric}-normal.png'] = np.rint((normal * .5 + .5) * 255).astype(np.uint8)
    variation = np.clip((height - height.mean()) / height.std(), -2.5, 2.5)
    bases = [.62, .66] if fabric == 'twill' else [.58, .62]
    for base in bases:
        rough = np.clip(base + .018 * variation, 0, 1)
        packed = np.zeros((n, n, 3), np.uint8)
        packed[:, :, 0] = 255
        packed[:, :, 1] = np.rint(rough * 255).astype(np.uint8)
        maps[f'{fabric}-roughness-{round(base * 100)}.png'] = packed
    tilt_values = np.degrees(np.arctan(np.hypot(dx, dy)))
    stats[fabric] = {'target_rms_degrees': tilt,
        'tilt_degrees_p50_p95_max': [float(x) for x in
            (*np.quantile(tilt_values, [.5, .95]), tilt_values.max())],
        'roughness_variation_std_before_clip': .018}
report = {'size': [n, n], 'threads_per_tile': threads, 'fabric_statistics': stats,
          'method': 'Periodic procedural yarn height derivatives; packed roughness in G, metalness in B.',
          'limitations': 'Artistic weave estimates, not measured fabric properties.'}
print('CLOTH_MAP_PLAN', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    report['sha256'] = {}
    for name, pixels in maps.items():
        path = args.output / name
        Image.fromarray(pixels).save(path, compress_level=6)
        with path.open('rb') as stream:
            report['sha256'][name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
