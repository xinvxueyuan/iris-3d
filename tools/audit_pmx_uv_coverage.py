"""Estimate PMX garment UV coverage and overlap by rasterizing texel centers."""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser()
for name in ('source', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--resolution', type=int, default=1024)
parser.add_argument('--region', choices=('cloth', 'skin'), default='cloth')
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not 128 <= args.resolution <= 2048:
    raise SystemExit('Resolution outside supported range')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.source.resolve()))
targets = ({'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
           if args.region == 'cloth' else {'Complexion_0', 'Skin_3', 'Skin_8'})
uv = np.array([v.uv for v in model.vertices], np.float64)
n = args.resolution; offset = 0; report = {}
for mat in model.materials:
    count = mat.vertex_count // 3; faces = model.faces[offset:offset + count]; offset += count
    if mat.name_e not in targets:
        continue
    coverage = np.zeros((n, n), np.uint32); signed = []; areas = []
    for face in faces:
        q = uv[list(face)]; matrix = (q[1:] - q[0]).T; det = np.linalg.det(matrix)
        if abs(det) < 2e-12:
            continue
        signed.append(det > 0); areas.append(abs(det) * .5)
        lo = np.maximum(0, np.floor(q.min(axis=0) * n).astype(int))
        hi = np.minimum(n - 1, np.ceil(q.max(axis=0) * n).astype(int))
        if np.any(hi < lo):
            continue
        x, y = np.meshgrid((np.arange(lo[0], hi[0] + 1) + .5) / n,
                           (np.arange(lo[1], hi[1] + 1) + .5) / n)
        bary = (np.stack((x, y), axis=-1) - q[0]) @ np.linalg.inv(matrix).T
        inside = (bary[:, :, 0] > 1e-8) & (bary[:, :, 1] > 1e-8) & (bary.sum(axis=2) < 1 - 1e-8)
        coverage[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1] += inside
    used = int(np.count_nonzero(coverage))
    report[mat.name_e] = {'triangles': count, 'nondegenerate_uv': len(areas),
        'uv_area_sum': float(sum(areas)), 'positive_orientation_fraction': float(np.mean(signed)) if signed else None,
        'covered_texels': used, 'overlap_fraction_of_covered': float(np.sum(coverage > 1) / used) if used else None,
        'max_texel_coverage': int(coverage.max())}
result = {'resolution': n, 'materials': report,
          'limitations': 'Texel-center raster estimate. Shared or mirrored atlas regions may be intentional.'}
print('PMX_UV_COVERAGE', json.dumps({k: v['covered_texels'] for k, v in report.items()}))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2); stream.write('\n')
