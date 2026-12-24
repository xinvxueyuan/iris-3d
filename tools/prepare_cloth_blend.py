"""Create a Core blend with separate woven normal and roughness UVs."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from cloth_materials import CLOTH, map_names
from skin_materials import SKIN, map_names as skin_map_names
parser = argparse.ArgumentParser()
for name in ('source', 'maps', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--region', choices=('cloth', 'skin'), default='cloth')
parser.add_argument('--hand-albedo', type=Path)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
settings = ({n: (*CLOTH[n][2:], *map_names(n), 1.) for n in CLOTH} if args.region == 'cloth'
            else {n: (*SKIN[n][:2], *skin_map_names(n), SKIN[n][2]) for n in SKIN})
layer_name = 'UV_Cloth_Weave' if args.region == 'cloth' else 'UV_Skin_Micro'
files = {f for _, _, normal, rough, _ in settings.values() for f in (normal, rough)}
if not args.source.is_file() or not all((args.maps / n).is_file() for n in files) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if args.hand_albedo and (args.region != 'skin' or not args.hand_albedo.is_file()):
    raise SystemExit('Hand albedo requires the skin region and an existing file')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
meshes = []
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i: m.name for i, m in enumerate(mesh.materials) if m and m.name in settings}
    if not slots:
        continue
    material_indices = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get('material_index', material_indices)
    if np.isin(material_indices, list(slots)).any():
        if mesh.uv_layers.active.name != 'UVMap' or layer_name in mesh.uv_layers:
            raise SystemExit(f'Unexpected UV layers in {obj.name}')
        meshes.append((mesh, slots, material_indices))
print('SURFACE_BLEND_PLAN', json.dumps({'meshes': len(meshes), 'materials': list(settings), 'region': args.region,
      'output': str(args.output)}))
if not args.execute:
    raise SystemExit(0)
for mesh, slots, materials in meshes:
    active = mesh.uv_layers.active_index
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    sizes = np.empty(len(mesh.polygons), np.int32); mesh.polygons.foreach_get('loop_total', sizes)
    loop_materials = np.repeat(materials, sizes)
    for slot, name in slots.items():
        mask = loop_materials == slot
        uv[mask] *= np.array(settings[name][:2], np.float32)
    layer = mesh.uv_layers.new(name=layer_name, do_init=False)
    layer.data.foreach_set('uv', uv.ravel())
    mesh.uv_layers.active_index = active; mesh.uv_layers[active].active_render = True
    mesh.update()
images = {}
for name in sorted(files):
    image = bpy.data.images.load(str((args.maps / name).resolve()), check_existing=False)
    image.name = name.removesuffix('.png')
    image.colorspace_settings.name = 'Non-Color'; image.pack()
    image.filepath = '//textures/' + name
    for packed in image.packed_files:
        packed.filepath = image.filepath
    images[name] = image
for name in settings:
    tree = bpy.data.materials[name].node_tree
    _, _, normal_file, rough_file, strength = settings[name]
    uv = tree.nodes.new('ShaderNodeUVMap'); uv.uv_map = layer_name; uv.label = layer_name
    texture = tree.nodes.get('NormalMap') or tree.nodes.new('ShaderNodeTexImage')
    texture.image = images[normal_file]
    tree.links.new(uv.outputs['UV'], texture.inputs['Vector'])
    normal = tree.nodes.get('Normal Map') or tree.nodes.new('ShaderNodeNormalMap')
    normal.uv_map = layer_name; normal.inputs['Strength'].default_value = strength
    tree.links.new(texture.outputs['Color'], normal.inputs['Color'])
    bsdf = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    tree.links.new(normal.outputs['Normal'], bsdf.inputs['Normal'])
    rough = tree.nodes.new('ShaderNodeTexImage'); rough.image = images[rough_file]
    tree.links.new(uv.outputs['UV'], rough.inputs['Vector'])
    split = tree.nodes.new('ShaderNodeSeparateColor'); split.mode = 'RGB'
    tree.links.new(rough.outputs['Color'], split.inputs['Color'])
    tree.links.new(split.outputs['Green'], bsdf.inputs['Roughness'])
if args.hand_albedo:
    image = bpy.data.images.load(str(args.hand_albedo.resolve()), check_existing=False)
    image.name = 'skin-hands-albedo'; image.colorspace_settings.name = 'sRGB'; image.pack()
    image.filepath = '//textures/skin-hands-albedo.png'
    for packed in image.packed_files:
        packed.filepath = image.filepath
    shader = next(n for n in bpy.data.materials['Skin_8'].node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].links[0].from_node.image = image
bpy.context.scene['surface_revision'] = f'{args.region} normals and spatial roughness'
args.output.parent.mkdir(parents=True, exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True, relative_remap=False)
