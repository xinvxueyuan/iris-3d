"""Compare Core topology, UVs, vertex weights and rig between two Blender files."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
for name in ('baseline', 'candidate'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--hair-fiber-uv', action='store_true',
                    help='Verify and exclude the added UV_Hair_Fiber layer')
parser.add_argument('--cloth-weave-uv', action='store_true',
                    help='Verify and exclude the added UV_Cloth_Weave layer')
parser.add_argument('--skin-micro-uv', action='store_true',
                    help='Verify and exclude the added UV_Skin_Micro layer')
parser.add_argument('--allow-body-module', action='store_true',
                    help='Allow the separately audited Module_Body_Anatomy addition')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.baseline, args.candidate)):
    raise SystemExit('Missing input')

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from cloth_materials import CLOTH
from skin_materials import SKIN
uv_checks = {}; cloth_checks = {}; skin_checks = {}
def fingerprint(check_fiber=False):
    result = {}
    for obj in bpy.data.objects:
        if obj.type == 'ARMATURE':
            result[obj.name] = hashlib.sha256(json.dumps([
                (b.name, b.parent.name if b.parent else None,
                 [list(row) for row in b.matrix_local]) for b in obj.data.bones
            ], ensure_ascii=False).encode()).hexdigest()
        if obj.type != 'MESH':
            continue
        mesh = obj.data
        digest = hashlib.sha256()
        coords = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get('co', coords)
        digest.update(coords.tobytes())
        for collection, attribute, dtype, width in (
            (mesh.loops, 'vertex_index', np.int32, 1),
            (mesh.polygons, 'loop_total', np.int32, 1),
            (mesh.polygons, 'material_index', np.int32, 1),
        ):
            values = np.empty(len(collection) * width, dtype)
            collection.foreach_get(attribute, values)
            digest.update(values.tobytes())
        digest.update(json.dumps([m.name if m else None for m in mesh.materials]).encode())
        for layer in mesh.uv_layers:
            if args.skin_micro_uv and layer.name == 'UV_Skin_Micro':
                if check_fiber and not (args.allow_body_module and obj.name == 'Module_Body_Anatomy'):
                    original = np.empty(len(mesh.loops) * 2, np.float32); actual = np.empty_like(original)
                    mesh.uv_layers['UVMap'].data.foreach_get('uv', original); layer.data.foreach_get('uv', actual)
                    mats = np.empty(len(mesh.polygons), np.int32); sizes = np.empty_like(mats)
                    mesh.polygons.foreach_get('material_index', mats); mesh.polygons.foreach_get('loop_total', sizes)
                    scales = np.ones((len(mesh.materials), 2), np.float32)
                    for i, mat in enumerate(mesh.materials):
                        if mat and mat.name in SKIN:
                            scales[i] = SKIN[mat.name][:2]
                    expected = original.reshape(-1, 2) * scales[np.repeat(mats, sizes)]
                    skin_checks[obj.name] = {'loops': len(mesh.loops),
                        'max_error': float(np.max(abs(actual.reshape(-1, 2) - expected), initial=0))}
                continue
            if args.cloth_weave_uv and layer.name == 'UV_Cloth_Weave':
                if check_fiber:
                    original = np.empty(len(mesh.loops) * 2, np.float32)
                    actual = np.empty_like(original)
                    mesh.uv_layers['UVMap'].data.foreach_get('uv', original)
                    layer.data.foreach_get('uv', actual)
                    mats = np.empty(len(mesh.polygons), np.int32); sizes = np.empty_like(mats)
                    mesh.polygons.foreach_get('material_index', mats); mesh.polygons.foreach_get('loop_total', sizes)
                    loop_mats = np.repeat(mats, sizes)
                    scales = np.ones((len(mesh.materials), 2), np.float32)
                    for i, mat in enumerate(mesh.materials):
                        if mat and mat.name in CLOTH:
                            scales[i] = CLOTH[mat.name][2:]
                    expected = original.reshape(-1, 2) * scales[loop_mats]
                    error = float(np.max(abs(actual.reshape(-1, 2) - expected), initial=0))
                    cloth_checks[obj.name] = {'loops': len(mesh.loops), 'max_error': error}
                continue
            if args.hair_fiber_uv and layer.name == 'UV_Hair_Fiber':
                if check_fiber:
                    original = np.empty(len(mesh.loops) * 2, np.float32)
                    actual = np.empty_like(original)
                    mesh.uv_layers['UVMap'].data.foreach_get('uv', original)
                    layer.data.foreach_get('uv', actual)
                    expected = original.reshape(-1, 2) * np.array((64, 16), np.float32)
                    error = float(np.max(abs(actual.reshape(-1, 2) - expected), initial=0))
                    uv_checks[obj.name] = {'loops': len(mesh.loops), 'max_error': error}
                continue
            digest.update(layer.name.encode())
            values = np.empty(len(mesh.loops) * 2, np.float32)
            layer.data.foreach_get('uv', values)
            digest.update(values.tobytes())
        digest.update(json.dumps([g.name for g in obj.vertex_groups], ensure_ascii=False).encode())
        # Include the group index and weight for every vertex, in stored order.
        buffer = bytearray()
        for vertex in mesh.vertices:
            buffer.extend(struct.pack('<I', len(vertex.groups)))
            for group in vertex.groups:
                buffer.extend(struct.pack('<If', group.group, group.weight))
            if len(buffer) >= 1024 * 1024:
                digest.update(buffer); buffer.clear()
        digest.update(buffer)
        if mesh.shape_keys:
            for key in mesh.shape_keys.key_blocks:
                digest.update(key.name.encode())
                values = np.empty(len(key.data) * 3, np.float32)
                key.data.foreach_get('co', values)
                digest.update(values.tobytes())
        result[obj.name] = digest.hexdigest()
    return result

bpy.ops.wm.open_mainfile(filepath=str(args.baseline.resolve()))
baseline = fingerprint()
bpy.ops.wm.open_mainfile(filepath=str(args.candidate.resolve()))
candidate = fingerprint(check_fiber=True)
material_check = {}
if args.hair_fiber_uv:
    for name in ('Hair_3', 'Hair_4'):
        tree = bpy.data.materials[name].node_tree
        texture = tree.nodes['NormalMap']
        normal = tree.nodes['Normal Map']
        links = texture.inputs['Vector'].links
        image = texture.image
        material_check[name] = {
            'color_space': image.colorspace_settings.name,
            'packed': bool(image.packed_file),
            'uv_map': links[0].from_node.uv_map if links and links[0].from_node.type == 'UVMAP' else None,
            'normal_uv_map': normal.uv_map,
            'strength': normal.inputs['Strength'].default_value}
    if any(v['color_space'] != 'Non-Color' or not v['packed'] or
           v['uv_map'] != 'UV_Hair_Fiber' or v['normal_uv_map'] != 'UV_Hair_Fiber' or
           abs(v['strength'] - 1) > 1e-6 for v in material_check.values()):
        raise SystemExit('Hair material configuration differs')
cloth_materials = {}
if args.cloth_weave_uv:
    for name in CLOTH:
        tree = bpy.data.materials[name].node_tree
        shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
        normal = shader.inputs['Normal'].links[0].from_node
        normal_image = normal.inputs['Color'].links[0].from_node.image
        rough_split = shader.inputs['Roughness'].links[0].from_node
        rough_image = rough_split.inputs['Color'].links[0].from_node.image
        cloth_materials[name] = {
            'normal_uv': normal.uv_map, 'normal_scale': normal.inputs['Strength'].default_value,
            'normal_sha256': hashlib.sha256(normal_image.packed_file.data).hexdigest()
                if normal_image.packed_file else None,
            'roughness_sha256': hashlib.sha256(rough_image.packed_file.data).hexdigest()
                if rough_image.packed_file else None,
            'color_spaces': [normal_image.colorspace_settings.name, rough_image.colorspace_settings.name],
            'roughness_channel': shader.inputs['Roughness'].links[0].from_socket.name}
    if any(v['normal_uv'] != 'UV_Cloth_Weave' or abs(v['normal_scale'] - 1) > 1e-6 or
           not v['normal_sha256'] or not v['roughness_sha256'] or
           v['color_spaces'] != ['Non-Color', 'Non-Color'] or v['roughness_channel'] != 'Green'
           for v in cloth_materials.values()):
        raise SystemExit('Cloth material configuration differs')
skin_materials = {}
if args.skin_micro_uv:
    for name, (_, _, strength, _) in SKIN.items():
        tree = bpy.data.materials[name].node_tree
        shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
        normal = shader.inputs['Normal'].links[0].from_node
        normal_image = normal.inputs['Color'].links[0].from_node.image
        rough_split = shader.inputs['Roughness'].links[0].from_node
        rough_image = rough_split.inputs['Color'].links[0].from_node.image
        skin_materials[name] = {'normal_uv': normal.uv_map,
            'normal_scale': normal.inputs['Strength'].default_value,
            'normal_sha256': hashlib.sha256(normal_image.packed_file.data).hexdigest() if normal_image.packed_file else None,
            'roughness_sha256': hashlib.sha256(rough_image.packed_file.data).hexdigest() if rough_image.packed_file else None,
            'color_spaces': [normal_image.colorspace_settings.name, rough_image.colorspace_settings.name],
            'roughness_channel': shader.inputs['Roughness'].links[0].from_socket.name}
        if name == 'Skin_8':
            color_image = shader.inputs['Base Color'].links[0].from_node.image
            skin_materials[name]['hand_albedo_sha256'] = (
                hashlib.sha256(color_image.packed_file.data).hexdigest() if color_image.packed_file else None)
        v = skin_materials[name]
        if (v['normal_uv'] != 'UV_Skin_Micro' or abs(v['normal_scale'] - strength) > 1e-6 or
            not v['normal_sha256'] or not v['roughness_sha256'] or
            v['color_spaces'] != ['Non-Color', 'Non-Color'] or v['roughness_channel'] != 'Green'):
            raise SystemExit('Skin material configuration differs')
if args.allow_body_module and ('Module_Body_Anatomy' in baseline or 'Module_Body_Anatomy' not in candidate):
    raise SystemExit('Expected a newly added body module')
different = sorted(k for k in baseline.keys() | candidate.keys() if baseline.get(k) != candidate.get(k)
                   and not (args.allow_body_module and k == 'Module_Body_Anatomy'))
print('CORE_SURFACE_PARITY', json.dumps({'objects_compared': len(baseline), 'different': different,
      'hair_fiber_uv': uv_checks, 'hair_materials': material_check, 'cloth_weave_uv': cloth_checks,
      'cloth_materials': cloth_materials, 'skin_micro_uv': skin_checks, 'skin_materials': skin_materials,
      'scope': 'positions, topology, material slots, UV layers, vertex weights, shape keys and armature rest matrices'}))
if different or (args.hair_fiber_uv and (not uv_checks or any(x['max_error'] > 1e-6 for x in uv_checks.values()))) \
        or (args.cloth_weave_uv and (not cloth_checks or any(x['max_error'] > 1e-6 for x in cloth_checks.values()))) \
        or (args.skin_micro_uv and (not skin_checks or any(x['max_error'] > 1e-6 for x in skin_checks.values()))):
    raise SystemExit(1)
