"""Generate a periodic, directional hair normal from the embedded source normal.

The generated fibers follow the texture's long V direction. The target RMS
normal tilt controls the strength of the added relief. No external images are used.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--tilt-rms', type=float, default=3.)
parser.add_argument('--seed', type=int, default=20261225)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
if not .5 <= args.tilt_rms <= 8:
    raise SystemExit('RMS tilt must be between 0.5 and 8 degrees')
with args.source.open('rb') as stream:
    magic, version, total, size, kind = struct.unpack('<4sIII4s', stream.read(20))
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0')
    data = json.loads(stream.read(size))
    length, kind = struct.unpack('<I4s', stream.read(8))
    base = stream.tell()
    if kind != b'BIN\0' or base + length != total:
        raise SystemExit('Expected one binary chunk')
    mats = {m['name']: m for m in data['materials']}
    normal = mats['Hair_3']['normalTexture']
    other = mats['Hair_4']['normalTexture']
    if (data['textures'][other['index']]['source'] != data['textures'][normal['index']]['source']
            or other.get('scale', 1.) != normal.get('scale', 1.)
            or other.get('texCoord', 0) != normal.get('texCoord', 0)):
        raise SystemExit('Hair_3 and Hair_4 must share the source normal')
    image = data['images'][data['textures'][normal['index']]['source']]
    view = data['bufferViews'][image['bufferView']]
    stream.seek(base + view.get('byteOffset', 0))
    with Image.open(io.BytesIO(stream.read(view['byteLength']))) as im:
        source = np.asarray(im.convert('RGB'), dtype=np.float32) / 127.5 - 1
h, w = source.shape[:2]
rng = np.random.default_rng(args.seed)
x = np.arange(w, dtype=np.float32)[None, :]
y = np.arange(h, dtype=np.float32)[:, None]
# Smooth periodic drift keeps fibers from forming straight, repeated lines.
warp = (2.3 * np.sin(2 * np.pi * (3 * y / h) + .7)
        + 1.1 * np.sin(2 * np.pi * (7 * y / h + 5 * x / w)))
height = np.zeros((h, w), np.float32)
for nx, ny, weight in [(384, 12, .45), (900, 28, .35), (1450, 56, .20)]:
    grid = rng.standard_normal((ny, nx), dtype=np.float32)
    u = ((x + warp) * (nx / w) + rng.random() * nx) % nx
    v = (y * (ny / h) + rng.random() * ny) % ny
    ui = np.floor(u).astype(np.int32); vi = np.floor(v).astype(np.int32)
    fu = u - ui; fv = v - vi
    fu = fu * fu * (3 - 2 * fu); fv = fv * fv * (3 - 2 * fv)
    lower = grid[vi % ny, ui % nx] * (1 - fu) + grid[vi % ny, (ui + 1) % nx] * fu
    upper = grid[(vi + 1) % ny, ui % nx] * (1 - fu) + grid[(vi + 1) % ny, (ui + 1) % nx] * fu
    height += weight * (lower * (1 - fv) + upper * fv)
gx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * .5
gy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * .5
gain = np.tan(np.radians(args.tilt_rms)) / np.sqrt(np.mean(gx * gx + gy * gy))
gx *= gain; gy *= gain
limit = np.minimum(1, np.tan(np.radians(14)) / np.maximum(np.hypot(gx, gy), 1e-9))
gx *= limit; gy *= limit
tilt = np.arctan(np.sqrt(gx * gx + gy * gy))
z = np.maximum(source[:, :, 2], 1e-4)
sx = source[:, :, 0] * normal.get('scale', 1.) / z - gx
sy = source[:, :, 1] * normal.get('scale', 1.) / z + gy
vectors = np.stack((sx, sy, np.ones_like(sx)), axis=2)
vectors /= np.linalg.norm(vectors, axis=2)[:, :, None]
encoded = np.rint(np.clip(vectors * .5 + .5, 0, 1) * 255).astype(np.uint8)
report = {'width': w, 'height': h, 'seed': args.seed, 'target_rms_degrees': args.tilt_rms,
          'added_tilt_degrees_p50_p95_p99': [float(x) for x in
              np.degrees(np.quantile(tilt, [.5, .95, .99]))],
          'actual_slope_rms': float(np.sqrt(np.mean(gx * gx + gy * gy))),
          'maximum_added_tilt_degrees': float(np.degrees(tilt.max())),
          'gradient_rms_u': float(np.sqrt(np.mean(gx * gx))),
          'gradient_rms_v': float(np.sqrt(np.mean(gy * gy))),
          'materials': ['Hair_3', 'Hair_4'], 'normal_scale': 1.,
          'method': 'Periodic multiscale directional noise derivatives combined with source normal slopes',
          'limitations': 'Procedural relief is an artistic estimate in UV space.'}
print('HAIR_MICRO_NORMAL_PLAN', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    path = args.output / 'hair-fiber-normal.png'
    Image.fromarray(encoded).save(path, compress_level=6)
    with path.open('rb') as stream:
        report['sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    (args.output / 'normal-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
