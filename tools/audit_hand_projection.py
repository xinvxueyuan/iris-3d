"""Sample hand UVs in the skin review camera for texture diagnostics."""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import barycentric_transform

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
bpy.context.view_layer.update(); depsgraph = bpy.context.evaluated_depsgraph_get()
target = Vector((.48, 0, 1.)); offset = Vector((.6, -2, .3)).normalized()
rotation = (-offset).to_track_quat('-Z', 'Y')
right = rotation @ Vector((1, 0, 0)); up = rotation @ Vector((0, 1, 0)); direction = -offset
samples = []
for y in range(48):
    for x in range(48):
        origin = target + offset*2 + right*((x/47-.5)*.18) + up*((.5-y/47)*.18)
        hit, point, _, face, obj, matrix = scene.ray_cast(depsgraph, origin, direction)
        if not hit or obj.type != 'MESH':
            continue
        mesh = obj.evaluated_get(depsgraph).data; tri = mesh.polygons[face]
        if mesh.materials[tri.material_index].name != 'Skin_8' or len(tri.loop_indices) < 3:
            continue
        loops = list(tri.loop_indices)[:3]
        co = [matrix @ mesh.vertices[mesh.loops[i].vertex_index].co for i in loops]
        uv = [Vector((*mesh.uv_layers['UVMap'].data[i].uv, 0)) for i in loops]
        mapped = barycentric_transform(point, *co, *uv)
        samples.append({'pixel': [x, y], 'position': list(point), 'uv': [mapped.x, 1-mapped.y]})
print('HAND_PROJECTION', json.dumps({'samples': len(samples)}))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(samples, stream, separators=(',', ':')); stream.write('\n')
