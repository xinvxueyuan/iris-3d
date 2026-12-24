"""Measure skin and facial UV derivatives and material settings in a Core blend."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
for name in ('source', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
names = {'Complexion_0', 'Skin_3', 'Skin_8', 'Face_3', 'Eyes_3', 'Iris_1', 'Mouth_3'}
stats = {name: [] for name in names}
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i: m.name for i, m in enumerate(mesh.materials) if m and m.name in names}
    if not slots:
        continue
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    mats = np.empty(count, np.int32); vertices = np.empty(count * 3, np.int32)
    loops = np.empty(count * 3, np.int32)
    mesh.loop_triangles.foreach_get('material_index', mats)
    mesh.loop_triangles.foreach_get('vertices', vertices); mesh.loop_triangles.foreach_get('loops', loops)
    co = np.empty(len(mesh.vertices) * 3, np.float32); mesh.vertices.foreach_get('co', co)
    matrix = np.asarray(obj.matrix_world, np.float64)
    co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    uv = np.empty(len(mesh.loops) * 2, np.float32); mesh.uv_layers['UVMap'].data.foreach_get('uv', uv)
    for slot, name in slots.items():
        mask = mats == slot
        if not mask.any():
            continue
        p = co[vertices.reshape(-1, 3)[mask]]; q = uv.reshape(-1, 2)[loops.reshape(-1, 3)[mask]]
        dp = np.transpose(p[:, 1:] - p[:, :1], (0, 2, 1))
        du = np.transpose(q[:, 1:] - q[:, :1], (0, 2, 1)).astype(np.float64)
        valid = abs(np.linalg.det(du)) > 1e-12
        d = dp[valid] @ np.linalg.inv(du[valid])
        singular = np.linalg.svd(d, compute_uv=False)
        good = singular[:, 1] > 1e-9
        values = np.column_stack((np.linalg.norm(d[good], axis=1), singular[good, 0] / singular[good, 1]))
        stats[name].append((len(p), values, p.min(axis=(0, 1)), p.max(axis=(0, 1))))
report = {'materials': {}, 'limitations': 'Rest mesh UV derivatives. Overlap and deformation are not measured.'}
for name, chunks in sorted(stats.items()):
    if not chunks:
        continue
    values = np.concatenate([c[1] for c in chunks])
    mat = bpy.data.materials[name]
    shader = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    report['materials'][name] = {'triangles': sum(c[0] for c in chunks), 'valid_uv': len(values),
        'meters_per_uv_u_v_and_anisotropy_p10_p50_p90':
            np.quantile(values, [.1, .5, .9], axis=0).tolist() if len(values) else None,
        'bounds_m': [np.min([c[2] for c in chunks], axis=0).tolist(),
                     np.max([c[3] for c in chunks], axis=0).tolist()],
        'roughness': shader.inputs['Roughness'].default_value,
        'subsurface': shader.inputs['Subsurface Weight'].default_value,
        'normal_linked': shader.inputs['Normal'].is_linked}
print('SKIN_SURFACE_AUDIT', json.dumps({n: [v['triangles'], v['valid_uv']]
                                        for n, v in report['materials'].items()}))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
