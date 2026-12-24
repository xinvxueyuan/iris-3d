"""Create the Core counterpart of shape_crown_v24.py from V23.

Run in Blender with --source, --output and optionally --execute after preview.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file():
    raise SystemExit(f'Missing source {args.source}')
if args.output.exists():
    raise SystemExit(f'Refusing to overwrite {args.output}')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute to build.')
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))

def displacement(co):
    x, depth, height = (v * 10 for v in co)
    t = max(0.0, min(1.0, (height - 14.7)))
    fade = t * t * (3 - 2 * t)
    return .018 * fade * math.exp(-.5 * ((x / 3.0)**2 + (depth / .7)**2))

changed = {}
for name in ('Module_Hair_Hair', 'Module_Hair_Hair.001', 'Module_Hair_Hair.002', 'Module_Wisps_Hair'):
    obj = bpy.data.objects[name]
    group = obj.vertex_groups.get('Head')
    count = 0
    for vertex in obj.data.vertices:
        if not any(g.group == group.index and g.weight >= .999 for g in vertex.groups):
            continue
        delta = displacement(vertex.co)
        if delta < .00005:
            continue
        vertex.co.z += delta
        count += 1
    obj.data.update()
    changed[name] = count
face = bpy.data.objects['Module_Face_Expressions']
group = face.vertex_groups.get('Head')
basis = face.data.shape_keys.key_blocks['Basis']
scalp = 0
for vertex in face.data.vertices:
    if not any(g.group == group.index and g.weight >= .999 for g in vertex.groups):
        continue
    co = basis.data[vertex.index].co
    delta = displacement(co)
    if delta < .00005:
        continue
    for key in face.data.shape_keys.key_blocks:
        key.data[vertex.index].co.z += delta
    scalp += 1
face.data.update()
out = args.output.resolve()
out.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.context.scene['quality_stage'] = 'V24 crown surface candidate'
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'Iris-Production-V24.blend'), compress=True)
bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.context.scene.objects:
    if obj.type in {'MESH', 'ARMATURE'} and not obj.hide_render:
        obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(out / 'Iris-Production-V24.glb'), export_format='GLB',
    export_skins=True, export_morph=True, export_animations=False, export_yup=True,
    export_cameras=False, export_lights=False, use_selection=True)
report = {'source': str(args.source), 'peak_m': .018, 'depth_sigma_m': .07, 'x_sigma_m': .3,
          'hair_vertices': changed, 'scalp_vertices': scalp,
          'shape_keys': len(face.data.shape_keys.key_blocks) - 1}
(out / 'quality-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
