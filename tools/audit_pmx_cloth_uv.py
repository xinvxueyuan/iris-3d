"""Measure garment UV derivatives in a PMX using native vertex coordinates."""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser()
for name in ('source', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--region', choices=('cloth', 'skin'), default='cloth')
args = parser.parse_args()
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.source.resolve()))
positions = np.array([v.co for v in model.vertices], np.float64) * .1
uv = np.array([v.uv for v in model.vertices], np.float64)
targets = ({'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
           if args.region == 'cloth' else {'Complexion_0', 'Skin_3', 'Skin_8'})
report = {'coordinate_scale_m_per_pmx_unit': .1, 'materials': {},
          'limitations': 'Per-triangle derivatives over all material faces. Island overlap is not measured.'}
offset = 0
for material in model.materials:
    count = material.vertex_count // 3
    faces = model.faces[offset:offset + count]; offset += count
    if material.name_e not in targets:
        continue
    indices = np.asarray(faces, np.int32)
    p, q = positions[indices], uv[indices]
    dp = np.transpose(p[:, 1:] - p[:, :1], (0, 2, 1))
    du = np.transpose(q[:, 1:] - q[:, :1], (0, 2, 1))
    valid = abs(np.linalg.det(du)) > 1e-12
    derivative = dp[valid] @ np.linalg.inv(du[valid])
    lengths = np.linalg.norm(derivative, axis=1)
    singular = np.linalg.svd(derivative, compute_uv=False)
    nonzero = singular[:, 1] > 1e-9
    values = np.column_stack((lengths[nonzero], singular[nonzero, 0] / singular[nonzero, 1]))
    report['materials'][material.name_e] = {'triangles': count, 'valid_triangles': len(values),
        'meters_per_uv_u_v_and_anisotropy_p10_p50_p90':
            np.quantile(values, [.1, .5, .9], axis=0).tolist() if len(values) else None,
        'anisotropy_p50_p95_p99': np.quantile(values[:, 2], [.5, .95, .99]).tolist()
            if len(values) else None}
print('PMX_CLOTH_UV', json.dumps({n: v['valid_triangles'] for n, v in report['materials'].items()}))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
