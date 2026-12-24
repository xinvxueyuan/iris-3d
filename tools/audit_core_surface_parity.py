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
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.baseline, args.candidate)):
    raise SystemExit('Missing input')

uv_checks = {}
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
different = sorted(k for k in baseline.keys() | candidate.keys() if baseline.get(k) != candidate.get(k))
print('CORE_SURFACE_PARITY', json.dumps({'objects_compared': len(baseline), 'different': different,
      'hair_fiber_uv': uv_checks, 'hair_materials': material_check,
      'scope': 'positions, topology, material slots, UV layers, vertex weights, shape keys and armature rest matrices'}))
if different or (args.hair_fiber_uv and (not uv_checks or any(x['max_error'] > 1e-6 for x in uv_checks.values()))):
    raise SystemExit(1)
