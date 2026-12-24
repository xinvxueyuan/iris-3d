"""Measure local garment UV density on fixed Core review views."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

parser = argparse.ArgumentParser()
for name in ('source', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
scene = bpy.context.scene
for obj in scene.objects:
    if obj.type == 'ARMATURE':
        obj.data.pose_position = 'REST'
    if obj.type == 'MESH' and all(m and m.name.startswith('Hair_') for m in obj.data.materials):
        obj.hide_set(True)
bpy.context.view_layer.update()
depsgraph = bpy.context.evaluated_depsgraph_get()
targets = {'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
all_triangles = defaultdict(list)
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i: m.name for i, m in enumerate(mesh.materials) if m and m.name in targets}
    if not slots:
        continue
    mesh.calc_loop_triangles()
    n = len(mesh.loop_triangles)
    materials = np.empty(n, np.int32); vertices = np.empty(n * 3, np.int32); loops = np.empty(n * 3, np.int32)
    mesh.loop_triangles.foreach_get('material_index', materials)
    mesh.loop_triangles.foreach_get('vertices', vertices); mesh.loop_triangles.foreach_get('loops', loops)
    co = np.empty(len(mesh.vertices) * 3, np.float32); mesh.vertices.foreach_get('co', co)
    matrix = np.asarray(obj.matrix_world, np.float64)
    co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    uv = np.empty(len(mesh.loops) * 2, np.float32); mesh.uv_layers['UVMap'].data.foreach_get('uv', uv)
    for slot, name in slots.items():
        mask = materials == slot
        if not mask.any():
            continue
        p = co[vertices.reshape(-1, 3)[mask]]; q = uv.reshape(-1, 2)[loops.reshape(-1, 3)[mask]]
        dp = np.transpose(p[:, 1:] - p[:, :1], (0, 2, 1))
        du = np.transpose(q[:, 1:] - q[:, :1], (0, 2, 1)).astype(np.float64)
        valid = abs(np.linalg.det(du)) > 1e-12
        derivative = dp[valid] @ np.linalg.inv(du[valid])
        singular = np.linalg.svd(derivative, compute_uv=False)
        good = singular[:, 1] > 1e-9
        values = np.column_stack((np.linalg.norm(derivative[good], axis=1),
                                  singular[good, 0] / singular[good, 1]))
        all_triangles[name].append((len(p), values))
views = {'front': ((0, 0, 1.02), (1, -2, .3), 1.15),
         'back': ((0, 0, 1.02), (1, 2, .3), 1.15),
         'skirt': ((0, 0, .83), (1, 2, .2), .65)}
samples = defaultdict(lambda: defaultdict(list))
for view, (target, offset, width) in views.items():
    target, offset = Vector(target), Vector(offset)
    rotation = (-offset).to_track_quat('-Z', 'Y')
    right = rotation @ Vector((1, 0, 0)); up = rotation @ Vector((0, 1, 0))
    direction = rotation @ Vector((0, 0, -1))
    for y in range(32):
        for x in range(32):
            origin = target + offset + right * ((x / 31 - .5) * width) + up * ((y / 31 - .5) * width)
            hit, _, _, face, obj, matrix = scene.ray_cast(depsgraph, origin, direction)
            if not hit or obj.type != 'MESH':
                continue
            # Ray indices refer to the evaluated mesh, including modifiers.
            mesh = obj.evaluated_get(depsgraph).data
            if face < 0 or face >= len(mesh.polygons):
                continue
            polygon = mesh.polygons[face]
            name = mesh.materials[polygon.material_index].name
            if name not in targets:
                continue
            loops = list(polygon.loop_indices)[:3]
            if len(loops) != 3:
                continue
            co = np.array([(matrix @ mesh.vertices[mesh.loops[i].vertex_index].co)[:] for i in loops])
            dp = (co[1:] - co[0]).T
            for layer in mesh.uv_layers:
                uv = np.array([layer.data[i].uv[:] for i in loops])
                du = (uv[1:] - uv[0]).T
                if abs(np.linalg.det(du)) < 1e-12:
                    continue
                derivative = dp @ np.linalg.inv(du)
                singular = np.linalg.svd(derivative, compute_uv=False)
                if singular[1] < 1e-9:
                    continue
                samples[name][layer.name].append([*np.linalg.norm(derivative, axis=0),
                    singular[0] / singular[1]])
if not samples:
    raise SystemExit('No garment samples')
report = {'views': views, 'rays_per_view': 1024, 'materials': {}, 'all_triangles_uvmap': {},
          'limitations': 'Visible sampled triangles in three views; local derivatives do not measure island overlap.'}
for name, chunks in sorted(all_triangles.items()):
    values = np.concatenate([v for _, v in chunks])
    report['all_triangles_uvmap'][name] = {'triangles': sum(n for n, _ in chunks), 'valid': len(values),
        'meters_per_uv_u_v_and_anisotropy_p10_p50_p90':
            np.quantile(values, [.1, .5, .9], axis=0).tolist() if len(values) else None}
for name, layers in sorted(samples.items()):
    report['materials'][name] = {layer: {'samples': len(values),
        'meters_per_uv_u_v_and_anisotropy_p10_p50_p90': np.quantile(values, [.1, .5, .9], axis=0).tolist()}
        for layer, values in sorted(layers.items())}
print('CLOTH_UV_DENSITY', json.dumps({'samples': {n: max(len(v) for v in layers.values())
                                                  for n, layers in samples.items()}}))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
