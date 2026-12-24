"""Create a Core blend with separate woven normal and roughness UVs."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from cloth_materials import CLOTH, map_names
parser = argparse.ArgumentParser()
for name in ('source', 'maps', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
files = {n for material in CLOTH for n in map_names(material)}
if not args.source.is_file() or not all((args.maps / n).is_file() for n in files) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
meshes = []
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i: m.name for i, m in enumerate(mesh.materials) if m and m.name in CLOTH}
    if not slots:
        continue
    material_indices = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get('material_index', material_indices)
    if np.isin(material_indices, list(slots)).any():
        if mesh.uv_layers.active.name != 'UVMap' or 'UV_Cloth_Weave' in mesh.uv_layers:
            raise SystemExit(f'Unexpected UV layers in {obj.name}')
        meshes.append((mesh, slots, material_indices))
print('CLOTH_BLEND_PLAN', json.dumps({'meshes': len(meshes), 'materials': list(CLOTH),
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
        uv[mask] *= np.array(CLOTH[name][2:], np.float32)
    layer = mesh.uv_layers.new(name='UV_Cloth_Weave', do_init=False)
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
for name in CLOTH:
    tree = bpy.data.materials[name].node_tree
    normal_file, rough_file = map_names(name)
    uv = tree.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UV_Cloth_Weave'; uv.label = 'Cloth weave UV'
    texture = tree.nodes.get('NormalMap') or tree.nodes.new('ShaderNodeTexImage')
    texture.image = images[normal_file]
    tree.links.new(uv.outputs['UV'], texture.inputs['Vector'])
    normal = tree.nodes.get('Normal Map') or tree.nodes.new('ShaderNodeNormalMap')
    normal.uv_map = 'UV_Cloth_Weave'; normal.inputs['Strength'].default_value = 1.
    tree.links.new(texture.outputs['Color'], normal.inputs['Color'])
    bsdf = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    tree.links.new(normal.outputs['Normal'], bsdf.inputs['Normal'])
    rough = tree.nodes.new('ShaderNodeTexImage'); rough.image = images[rough_file]
    tree.links.new(uv.outputs['UV'], rough.inputs['Vector'])
    split = tree.nodes.new('ShaderNodeSeparateColor'); split.mode = 'RGB'
    tree.links.new(rough.outputs['Color'], split.inputs['Color'])
    tree.links.new(split.outputs['Green'], bsdf.inputs['Roughness'])
bpy.context.scene['cloth_revision'] = 'V37 woven normals and spatial roughness'
args.output.parent.mkdir(parents=True, exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True, relative_remap=False)
