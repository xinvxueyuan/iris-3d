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
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.baseline, args.candidate)):
    raise SystemExit('Missing input')

def fingerprint():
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
        result[obj.name] = digest.hexdigest()
    return result

bpy.ops.wm.open_mainfile(filepath=str(args.baseline.resolve()))
baseline = fingerprint()
bpy.ops.wm.open_mainfile(filepath=str(args.candidate.resolve()))
candidate = fingerprint()
different = sorted(k for k in baseline.keys() | candidate.keys() if baseline.get(k) != candidate.get(k))
print('CORE_SURFACE_PARITY', json.dumps({'objects_compared': len(baseline), 'different': different,
      'scope': 'topology, material slots, UV layers, vertex groups and weights, shape-key names, armature rest matrices'}))
if different:
    raise SystemExit(1)
