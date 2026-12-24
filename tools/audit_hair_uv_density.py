"""Measure local UV derivatives in a reproducible rear-hair review view."""
import argparse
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
bpy.context.view_layer.update()
depsgraph = bpy.context.evaluated_depsgraph_get()
target = Vector((.11, .075, 1.12)); offset = Vector((1, 1.7, .35))
rotation = (-offset).to_track_quat('-Z', 'Y')
right = rotation @ Vector((1, 0, 0)); up = rotation @ Vector((0, 1, 0))
direction = rotation @ Vector((0, 0, -1))
derivatives = []; alignment = []
for y in range(10):
    for x in range(10):
        origin = target + offset + right * ((x / 9 - .5) * .13) + up * ((y / 9 - .5) * .13)
        hit, _, _, face, obj, matrix = scene.ray_cast(depsgraph, origin, direction)
        if not hit or obj.type != 'MESH':
            continue
        mesh = obj.data; polygon = mesh.polygons[face]
        if mesh.materials[polygon.material_index].name != 'Hair_4':
            continue
        loops = list(polygon.loop_indices)[:3]
        if len(loops) != 3:
            continue
        uv = mesh.uv_layers.active.data
        coordinates = np.array([uv[i].uv[:] for i in loops])
        positions = np.array([(matrix @ mesh.vertices[mesh.loops[i].vertex_index].co)[:] for i in loops])
        du = (coordinates[1:] - coordinates[0]).T
        dp = (positions[1:] - positions[0]).T
        if abs(np.linalg.det(du)) < 1e-12:
            continue
        derivative = dp @ np.linalg.inv(du)
        lengths = np.linalg.norm(derivative, axis=0)
        if np.any(lengths < 1e-9):
            continue
        derivatives.append(lengths)
        alignment.append(abs(derivative[2] / lengths))
if not derivatives:
    raise SystemExit('No valid Hair_4 UV samples')
report = {'material': 'Hair_4', 'sample_rays': 100, 'valid_samples': len(derivatives),
          'meters_per_uv_u_v_p10_p50_p90': np.quantile(derivatives, [.1, .5, .9], axis=0).tolist(),
          'absolute_world_z_alignment_u_v_p10_p50_p90': np.quantile(alignment, [.1, .5, .9], axis=0).tolist(),
          'view': {'target_m': list(target), 'offset_m': list(offset), 'width_m': .13},
          'limitations': 'Local surface derivatives at a single rear-hair view.'}
print('HAIR_UV_DENSITY', json.dumps(report))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
