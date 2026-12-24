"""Compare indexed GLB surfaces at triangle corners, including morph targets."""
import argparse
import json
import mmap
from pathlib import Path
import struct

import numpy as np

parser = argparse.ArgumentParser()
for name in ('baseline', 'candidate'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--hair-fiber-uv', action='store_true')
parser.add_argument('--cloth-weave-uv', action='store_true')
parser.add_argument('--skin-micro-uv', action='store_true')
args = parser.parse_args()
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from cloth_materials import CLOTH
from skin_materials import SKIN
if not all(p.is_file() for p in (args.baseline, args.candidate)):
    raise SystemExit('Missing input')

class Glb:
    types = {5120: 'i1', 5121: 'u1', 5122: '<i2', 5123: '<u2', 5125: '<u4', 5126: '<f4'}
    widths = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
    def __init__(self, mapping):
        self.mapping = mapping
        magic, version, total, size, kind = struct.unpack_from('<4sIII4s', mapping)
        if (magic, version, kind) != (b'glTF', 2, b'JSON') or total != len(mapping):
            raise ValueError('Invalid GLB')
        self.data = json.loads(mapping[20:20 + size])
        n, kind = struct.unpack_from('<I4s', mapping, 20 + size)
        self.base = 28 + size
        if kind != b'BIN\0' or self.base + n != total:
            raise ValueError('Expected one binary chunk')
    def array(self, view, offset, count, width, dtype):
        v = self.data['bufferViews'][view]
        if v.get('buffer', 0) != 0:
            raise ValueError('Unexpected buffer')
        dt = np.dtype(dtype)
        stride = v.get('byteStride', width * dt.itemsize)
        return np.ndarray((count, width), dtype=dt, buffer=self.mapping,
            offset=self.base + v.get('byteOffset', 0) + offset, strides=(stride, dt.itemsize))
    def values(self, index, ids):
        a = self.data['accessors'][index]
        width, dtype = self.widths[a['type']], self.types[a['componentType']]
        if 'bufferView' in a:
            values = self.array(a['bufferView'], a.get('byteOffset', 0), a['count'], width, dtype)[ids].copy()
        else:
            values = np.zeros((len(ids), width), dtype=dtype)
        if 'sparse' in a:
            s = a['sparse']; ix = s['indices']; val = s['values']
            positions = self.array(ix['bufferView'], ix.get('byteOffset', 0), s['count'], 1,
                                   self.types[ix['componentType']])[:, 0]
            sparse_values = self.array(val['bufferView'], val.get('byteOffset', 0), s['count'], width, dtype)
            found = np.searchsorted(positions, ids)
            valid = found < len(positions)
            valid[valid] &= positions[found[valid]] == ids[valid]
            values[valid] = sparse_values[found[valid]]
        return values
    def indices(self, primitive, start, stop):
        a = self.data['accessors'][primitive['indices']]
        return self.array(a['bufferView'], a.get('byteOffset', 0), a['count'], 1,
                          self.types[a['componentType']])[start:stop, 0].astype(np.int64)

def compare(a, b):
    ma, mb = a.data['meshes'], b.data['meshes']
    if len(ma) != len(mb):
        raise ValueError('Mesh counts differ')
    corners = 0; maximum = {}; failures = {}; fiber_primitives = 0; fiber_error = 0.
    cloth_primitives = 0; cloth_error = 0.; skin_primitives = 0; skin_error = 0.
    for mesh_a, mesh_b in zip(ma, mb):
        if len(mesh_a['primitives']) != len(mesh_b['primitives']):
            raise ValueError('Primitive counts differ')
        for pa, pb in zip(mesh_a['primitives'], mesh_b['primitives']):
            if pa.get('material') != pb.get('material'):
                raise ValueError('Material assignment differs')
            ca = a.data['accessors'][pa['indices']]['count']
            cb = b.data['accessors'][pb['indices']]['count']
            if ca != cb:
                raise ValueError('Triangle corner counts differ')
            attrs = [(key, idx, pb['attributes'][key]) for key, idx in pa['attributes'].items()]
            ta, tb = pa.get('targets', []), pb.get('targets', [])
            if len(ta) != len(tb):
                raise ValueError('Morph target counts differ')
            for target_a, target_b in zip(ta, tb):
                attrs.extend(('morph_' + key, idx, target_b[key]) for key, idx in target_a.items())
            fiber = args.hair_fiber_uv and b.data['materials'][pb['material']]['name'] in ('Hair_3', 'Hair_4')
            if fiber:
                if b.data['materials'][pb['material']]['normalTexture'].get('texCoord') != 3:
                    raise ValueError('Hair normal does not use UV3')
                fiber_primitives += 1
            material_name = b.data['materials'][pb['material']]['name']
            cloth = args.cloth_weave_uv and material_name in CLOTH
            if cloth:
                material = b.data['materials'][pb['material']]
                if material['normalTexture'].get('texCoord') != 2 or \
                   material['pbrMetallicRoughness']['metallicRoughnessTexture'].get('texCoord') != 2:
                    raise ValueError('Cloth maps do not use UV2')
                cloth_primitives += 1
            skin = args.skin_micro_uv and material_name in SKIN
            if skin:
                material = b.data['materials'][pb['material']]
                if (material['normalTexture'].get('texCoord') != 2 or
                    material['pbrMetallicRoughness']['metallicRoughnessTexture'].get('texCoord') != 2 or
                    abs(material['normalTexture'].get('scale', 1) - SKIN[material_name][2]) > 1e-6):
                    raise ValueError('Skin maps or strength differ')
                skin_primitives += 1
            for start in range(0, ca, 100000):
                ia = a.indices(pa, start, start + 100000)
                ib = b.indices(pb, start, start + 100000)
                corners += len(ia)
                if fiber:
                    original = b.values(pb['attributes']['TEXCOORD_0'], ib)
                    scaled = b.values(pb['attributes']['TEXCOORD_3'], ib)
                    fiber_error = max(fiber_error, float(np.max(abs(
                        scaled - original * np.array([64, 16], np.float32)), initial=0)))
                if cloth:
                    original = b.values(pb['attributes']['TEXCOORD_0'], ib)
                    scaled = b.values(pb['attributes']['TEXCOORD_2'], ib)
                    cloth_error = max(cloth_error, float(np.max(abs(
                        scaled - original * np.array(CLOTH[material_name][2:], np.float32)), initial=0)))
                if skin:
                    original = b.values(pb['attributes']['TEXCOORD_0'], ib)
                    scaled = b.values(pb['attributes']['TEXCOORD_2'], ib)
                    skin_error = max(skin_error, float(np.max(abs(
                        scaled - original * np.array(SKIN[material_name][:2], np.float32)), initial=0)))
                for label, xa, xb in attrs:
                    va, vb = a.values(xa, ia), b.values(xb, ib)
                    if va.shape != vb.shape:
                        raise ValueError('Attribute widths differ')
                    delta = np.max(abs(va.astype(np.float64) - vb.astype(np.float64)), initial=0)
                    maximum[label] = max(maximum.get(label, 0), float(delta))
                    if delta > 1e-6:
                        failures[label] = failures.get(label, 0) + 1
    return {'triangle_corners': corners, 'maximum_component_difference': maximum,
            'mismatched_chunks': failures, 'tolerance': 1e-6,
            'hair_fiber_primitives': fiber_primitives, 'hair_fiber_uv_max_error': fiber_error,
            'cloth_primitives': cloth_primitives, 'cloth_uv_max_error': cloth_error,
            'skin_primitives': skin_primitives, 'skin_uv_max_error': skin_error}

with args.baseline.open('rb') as fa, args.candidate.open('rb') as fb:
    with mmap.mmap(fa.fileno(), 0, access=mmap.ACCESS_READ) as am, \
         mmap.mmap(fb.fileno(), 0, access=mmap.ACCESS_READ) as bm:
        result = compare(Glb(am), Glb(bm))
print('GLB_SURFACE_PARITY', json.dumps(result))
if result['mismatched_chunks'] or (args.hair_fiber_uv and
        (result['hair_fiber_primitives'] != 2 or result['hair_fiber_uv_max_error'] > 1e-6)) or (
        args.cloth_weave_uv and (result['cloth_primitives'] != len(CLOTH) or result['cloth_uv_max_error'] > 1e-6)) or (
        args.skin_micro_uv and (result['skin_primitives'] != len(SKIN) or result['skin_uv_max_error'] > 1e-6)):
    raise SystemExit(1)
