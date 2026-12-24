"""Add a separate Smart UV Project layer for Core crown baking.

The display UVs remain active. Run with Blender and --execute to create output.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output exists')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute.')
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
material = bpy.data.materials['Hair_3']
vertices, faces, destinations = [], [], []
for obj in list(bpy.data.objects):
    if obj.type != 'MESH':
        continue
    slots = {i for i,m in enumerate(obj.data.materials) if m == material}
    if not slots:
        continue
    mesh = obj.data
    mapping = {}
    layer = mesh.uv_layers.new(name='UV_Crown_Bake')
    for poly in mesh.polygons:
        if poly.material_index not in slots:
            continue
        face = []
        for loop in poly.loop_indices:
            index = mesh.loops[loop].vertex_index
            if index not in mapping:
                mapping[index] = len(vertices)
                vertices.append(tuple(mesh.vertices[index].co))
            face.append(mapping[index])
            destinations.append((mesh, layer.name, loop))
        faces.append(face)
    mesh.uv_layers.active = mesh.uv_layers['UVMap']
    mesh.uv_layers['UVMap'].active_render = True
if not faces:
    raise SystemExit('No crown faces found')
temp_mesh = bpy.data.meshes.new('Crown unwrap work')
temp_mesh.from_pydata(vertices, [], faces)
temp_mesh.update()
temp = bpy.data.objects.new('Crown unwrap work', temp_mesh)
bpy.context.scene.collection.objects.link(temp)
bpy.ops.object.select_all(action='DESELECT')
temp.select_set(True)
bpy.context.view_layer.objects.active = temp
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=0.959931, island_margin=.004)
bpy.ops.object.mode_set(mode='OBJECT')
uv = temp_mesh.uv_layers.active.data
if len(uv) != len(destinations):
    raise SystemExit('Loop count changed during unwrap')
for entry, (mesh, layer_name, loop) in zip(uv, destinations):
    mesh.uv_layers[layer_name].data[loop].uv = entry.uv
bpy.data.objects.remove(temp, do_unlink=True)
bpy.data.meshes.remove(temp_mesh)
args.output.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str((args.output/'Iris-Production-V28.blend').resolve()), compress=True)
bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.context.scene.objects:
    if obj.type in {'MESH','ARMATURE'} and not obj.hide_render:
        obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str((args.output/'Iris-Production-V28.glb').resolve()),
    export_format='GLB', export_skins=True, export_morph=True, export_animations=False,
    export_yup=True, export_cameras=False, export_lights=False, use_selection=True)
(args.output/'quality-report.json').write_text(json.dumps(
    {'source':str(args.source), 'bake_uv':'UV_Crown_Bake', 'display_uv':'UVMap',
     'material':'Hair_3', 'polygons':len(faces), 'loops':len(destinations)}, indent=2), encoding='utf-8')
