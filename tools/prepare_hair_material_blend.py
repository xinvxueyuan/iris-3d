"""Create a Blender source with linear normal maps and optional hair relief."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
for name in ('source', 'normal', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--scale-u', type=int, default=64)
parser.add_argument('--scale-v', type=int, default=16)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.source, args.normal)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not (1 <= args.scale_u <= 128 and 1 <= args.scale_v <= 128):
    raise SystemExit('UV scale outside supported range')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
normals = [image for image in bpy.data.images if image.name.startswith('normal_')]
for material in bpy.data.materials:
    if not material.use_nodes:
        continue
    for node in material.node_tree.nodes:
        if node.type == 'TEX_IMAGE' and node.image in normals:
            links = node.outputs['Color'].links
            if any(link.to_node.type != 'NORMAL_MAP' for link in links):
                raise SystemExit(f'Normal image also used as color in {material.name}')
for name in ('Hair_3', 'Hair_4'):
    tree = bpy.data.materials[name].node_tree
    if tree.nodes['NormalMap'].type != 'TEX_IMAGE' or tree.nodes['Normal Map'].type != 'NORMAL_MAP':
        raise SystemExit(f'Unexpected normal nodes in {name}')
meshes = []
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i for i, m in enumerate(mesh.materials) if m and m.name in ('Hair_3', 'Hair_4')}
    if not slots:
        continue
    indices = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get('material_index', indices)
    if np.isin(indices, list(slots)).any():
        if mesh.uv_layers.active.name != 'UVMap' or 'UV_Hair_Fiber' in mesh.uv_layers:
            raise SystemExit(f'Unexpected UV layers in {obj.name}')
        meshes.append(mesh)
print('HAIR_BLEND_PLAN', json.dumps({'linear_normal_images': [i.name for i in normals],
      'relief_materials': ['Hair_3', 'Hair_4'], 'uv_meshes': [m.name for m in meshes],
      'uv_scale': [args.scale_u, args.scale_v], 'output': str(args.output)}))
if not args.execute:
    raise SystemExit(0)
for image in normals:
    image.colorspace_settings.name = 'Non-Color'
for mesh in meshes:
    active = mesh.uv_layers.active_index
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    uv[:, 0] *= args.scale_u; uv[:, 1] *= args.scale_v
    layer = mesh.uv_layers.new(name='UV_Hair_Fiber', do_init=False)
    layer.data.foreach_set('uv', uv.ravel())
    mesh.uv_layers.active_index = active
    mesh.uv_layers[active].active_render = True
    mesh.update()
image = bpy.data.images.load(str(args.normal.resolve()), check_existing=False)
image.name = 'hair-fiber-normal'
image.colorspace_settings.name = 'Non-Color'
image.pack()
image.filepath = '//textures/hair-fiber-normal.png'
for packed in image.packed_files:
    packed.filepath = image.filepath
for name in ('Hair_3', 'Hair_4'):
    tree = bpy.data.materials[name].node_tree
    texture = tree.nodes['NormalMap']; texture.image = image
    uv = tree.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UV_Hair_Fiber'
    uv.label = 'Hair fiber UV'
    tree.links.new(uv.outputs['UV'], texture.inputs['Vector'])
    normal = tree.nodes['Normal Map']
    normal.inputs['Strength'].default_value = 1.
    normal.uv_map = 'UV_Hair_Fiber'
bpy.context.scene['material_revision'] = 'V36 linear normals and directional hair relief'
args.output.parent.mkdir(parents=True, exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True, relative_remap=False)
