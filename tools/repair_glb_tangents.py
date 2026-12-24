"""Repair non-unit tangents in a new GLB using its vertex normals.

Degenerate UVs can produce zero tangents during export. The fallback uses a
deterministic axis least aligned with the normal. Other attributes are retained.
"""
import argparse
import json
import mmap
from pathlib import Path
import shutil
import struct

import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')

def process(mapping, write):
    magic, version, total, length, kind = struct.unpack_from('<4sIII4s', mapping)
    if (magic, version, kind) != (b'glTF', 2, b'JSON') or total != len(mapping):
        raise ValueError('Invalid GLB')
    data = json.loads(mapping[20:20 + length])
    bin_length, bin_kind = struct.unpack_from('<I4s', mapping, 20 + length)
    base = 28 + length
    if bin_kind != b'BIN\0' or base + bin_length != total:
        raise ValueError('Expected one binary chunk')
    def view(index, width):
        accessor = data['accessors'][index]
        if accessor['componentType'] != 5126 or accessor['type'] != f'VEC{width}' or 'sparse' in accessor:
            raise ValueError('Expected a float vector accessor')
        buf = data['bufferViews'][accessor['bufferView']]
        if buf.get('buffer', 0) != 0:
            raise ValueError('Unexpected buffer')
        offset = buf.get('byteOffset', 0) + accessor.get('byteOffset', 0)
        stride = buf.get('byteStride', width * 4)
        count = accessor['count']
        if count and offset + (count - 1) * stride + width * 4 > bin_length:
            raise ValueError('Accessor exceeds binary chunk')
        return np.ndarray((count, width), dtype='<f4', buffer=mapping,
                          offset=base + offset, strides=(stride, 4))
    pairs = {}
    for mesh in data['meshes']:
        for primitive in mesh['primitives']:
            attrs = primitive['attributes']
            if 'TANGENT' not in attrs:
                continue
            tangent, normal = attrs['TANGENT'], attrs['NORMAL']
            if tangent in pairs and pairs[tangent] != normal:
                raise ValueError('A tangent accessor has multiple normal accessors')
            pairs[tangent] = normal
    repaired = 0
    for ti, ni in pairs.items():
        tangent, normal = view(ti, 4), view(ni, 3)
        if len(tangent) != len(normal):
            raise ValueError('Tangent and normal counts differ')
        for start in range(0, len(tangent), 200000):
            t = tangent[start:start + 200000]; n = normal[start:start + 200000]
            lengths = np.linalg.norm(t[:, :3], axis=1)
            invalid = ~np.isfinite(lengths) | (abs(lengths - 1) > 1e-4)
            count = int(invalid.sum())
            if not count:
                continue
            repaired += count
            if not write:
                continue
            normals = n[invalid].astype(np.float64)
            norms = np.linalg.norm(normals, axis=1)
            if not np.isfinite(norms).all() or np.any(norms < 1e-8):
                raise ValueError('Cannot construct tangent from invalid normal')
            normals /= norms[:, None]
            axes = np.eye(3)[np.argmin(abs(normals), axis=1)]
            fallback = np.cross(axes, normals)
            fallback /= np.linalg.norm(fallback, axis=1)[:, None]
            t[invalid, :3] = fallback
            signs = t[invalid, 3]
            t[invalid, 3] = np.where(signs == -1, -1, 1)
    return {'tangent_accessors': len(pairs), 'repaired_vertices': repaired}

with args.source.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
    plan = process(mapping, False)
print('GLB_TANGENT_PLAN', json.dumps(plan))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.source.open('rb') as source, args.output.open('xb') as output:
        shutil.copyfileobj(source, output, length=1024 * 1024)
    with args.output.open('r+b') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_WRITE) as mapping:
        actual = process(mapping, True)
        mapping.flush()
    if actual != plan:
        raise RuntimeError('Repair count changed')
