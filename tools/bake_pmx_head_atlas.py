"""Rebake the original PMX complexion onto a new per-corner UV atlas."""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
for name in ('source', 'parser', 'texture', 'unwrap', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not all(p.is_file() for p in (args.source, args.parser, args.texture, args.unwrap)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.source.resolve()))
with np.load(args.unwrap, allow_pickle=False) as data:
    target = data['uv']; faces = data['faces']; offset = int(data['face_offset'])
if not np.array_equal(faces, model.faces[offset:offset + len(faces)]):
    raise SystemExit('Unwrap faces do not match source')
source = np.array([v.uv for v in model.vertices], np.float64)[faces]
with Image.open(args.texture) as image:
    pixels = np.asarray(image.convert('RGB'), np.float64)
h, w = pixels.shape[:2]
if (w, h) != (2048, 2048):
    raise SystemExit('Expected 2048 square source texture')

def sample(image, uv):
    height, width = image.shape[:2]
    xy = np.clip(uv * [width, height] - .5, [0, 0], [width - 1, height - 1])
    x0, y0 = np.floor(xy).astype(int).T
    x1, y1 = np.minimum(x0 + 1, width - 1), np.minimum(y0 + 1, height - 1)
    fx, fy = (xy - np.floor(xy)).T
    return ((image[y0, x0] * (1-fx[:, None]) + image[y0, x1] * fx[:, None]) * (1-fy[:, None])
            + (image[y1, x0] * (1-fx[:, None]) + image[y1, x1] * fx[:, None]) * fy[:, None])

atlas = np.zeros((h, w, 3), np.uint8)
coverage = np.zeros((h, w), np.uint8)
for q, old in zip(target, source):
    matrix = (q[1:] - q[0]).T
    if abs(np.linalg.det(matrix)) < 1e-12:
        raise SystemExit('Degenerate target triangle')
    lo = np.maximum(0, np.ceil(q.min(axis=0) * [w, h] - .5).astype(int))
    hi = np.minimum([w-1, h-1], np.floor(q.max(axis=0) * [w, h] - .5).astype(int))
    if np.any(hi < lo):
        continue
    x, y = np.meshgrid((np.arange(lo[0], hi[0]+1)+.5)/w,
                       (np.arange(lo[1], hi[1]+1)+.5)/h)
    bary = (np.stack((x, y), axis=-1) - q[0]) @ np.linalg.inv(matrix).T
    inside = (bary[..., 0] >= -1e-9) & (bary[..., 1] >= -1e-9) & (bary.sum(axis=-1) <= 1+1e-9)
    iy, ix = np.nonzero(inside)
    if not len(ix):
        continue
    weights = bary[iy, ix]
    colors = sample(pixels, old[0] + weights @ (old[1:] - old[0]))
    yy, xx = iy + lo[1], ix + lo[0]
    atlas[yy, xx] = np.rint(colors).astype(np.uint8)
    coverage[yy, xx] += 1

overlap = int((coverage > 1).sum())
if overlap > 100:
    raise SystemExit(f'Unexpected atlas overlap: {overlap} texels')
valid = coverage > 0
filled = valid.copy()
# Extend edge colors into the gutter for texture filtering.
for _ in range(12):
    prior = atlas.copy(); mask = filled.copy()
    for dy, dx in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)):
        ys = slice(max(0, dy), min(h, h+dy)); xs = slice(max(0, dx), min(w, w+dx))
        src_y = slice(max(0, -dy), min(h, h-dy)); src_x = slice(max(0, -dx), min(w, w-dx))
        take = mask[src_y, src_x] & ~filled[ys, xs]
        atlas[ys, xs][take] = prior[src_y, src_x][take]
        filled[ys, xs][take] = True

# Compare samples away from triangle edges against the original texture.
weights = np.array([[.2,.3,.5], [.6,.2,.2], [.2,.6,.2], [1/3,1/3,1/3]])
old_uv = np.einsum('ki,fij->fkj', weights, source).reshape(-1, 2)
new_uv = np.einsum('ki,fij->fkj', weights, target).reshape(-1, 2)
errors = abs(sample(pixels, old_uv) - sample(atlas, new_uv))
report = {'resolution': [w, h], 'triangles': len(faces),
          'covered_texels': int(valid.sum()), 'overlap_texels': overlap,
          'gutter_texels': int(filled.sum() - valid.sum()),
          'sample_count': len(errors), 'rgb_mae_8bit': float(errors.mean()),
          'rgb_absolute_error_p50_p95_p99': np.quantile(errors, [.5,.95,.99]).tolist(),
          'limitations': 'Four interior samples per face; does not measure rendered appearance or mip levels.'}
print('HEAD_ATLAS', json.dumps(report))
if args.execute:
    args.output.mkdir(parents=True)
    Image.fromarray(atlas).save(args.output / 'skin-face-unwrapped.png')
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
