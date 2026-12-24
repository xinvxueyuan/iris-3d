"""Append woven UVs and PBR maps to a new GLB without altering its source buffer."""
import argparse
import json
import mmap
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from cloth_materials import CLOTH, map_names

parser = argparse.ArgumentParser()
for name in ('source', 'maps', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
files = sorted({f for name in CLOTH for f in map_names(name)})
if not args.source.is_file() or not all((args.maps / f).is_file() for f in files) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
with args.source.open('rb') as source:
    magic, version, total, length, kind = struct.unpack('<4sIII4s', source.read(20))
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0')
    data = json.loads(source.read(length))
    binary_length, kind = struct.unpack('<I4s', source.read(8))
    start = source.tell()
    if kind != b'BIN\0' or start + binary_length != total:
        raise SystemExit('Expected one binary chunk')
    primitives = [(data['materials'][p['material']]['name'], p) for m in data['meshes']
                  for p in m['primitives'] if p.get('material') is not None
                  and data['materials'][p['material']]['name'] in CLOTH]
    if len(primitives) != len(CLOTH) or {n for n, _ in primitives} != set(CLOTH):
        raise SystemExit('Expected one primitive per cloth material')
    if any({k for k in p['attributes'] if k.startswith('TEXCOORD_')} != {'TEXCOORD_0', 'TEXCOORD_1'}
           for _, p in primitives):
        raise SystemExit('Expected two existing UV sets')
    print('CLOTH_GLB_PLAN', json.dumps({'materials': [n for n, _ in primitives], 'maps': files}))
    if not args.execute:
        raise SystemExit(0)
    extra = bytearray()
    def append(data_bytes, target=None):
        view = {'buffer': 0, 'byteOffset': binary_length + len(extra), 'byteLength': len(data_bytes)}
        if target:
            view['target'] = target
        index = len(data['bufferViews']); data['bufferViews'].append(view)
        extra.extend(data_bytes); extra.extend(b'\0' * (-len(extra) % 4))
        return index
    with args.source.open('rb') as mapping_file, mmap.mmap(mapping_file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        for name, primitive in primitives:
            accessor = data['accessors'][primitive['attributes']['TEXCOORD_0']]
            if accessor['componentType'] != 5126 or accessor['type'] != 'VEC2' or 'sparse' in accessor:
                raise ValueError('Expected dense float UV0')
            view = data['bufferViews'][accessor['bufferView']]
            uv = np.ndarray((accessor['count'], 2), dtype='<f4', buffer=mapping,
                offset=start + view.get('byteOffset', 0) + accessor.get('byteOffset', 0),
                strides=(view.get('byteStride', 8), 4))
            scaled = np.ascontiguousarray(uv * np.array(CLOTH[name][2:], dtype='<f4'))
            del uv
            view_id = append(scaled.tobytes(), 34962)
            index = len(data['accessors'])
            data['accessors'].append({'bufferView': view_id, 'componentType': 5126,
                                      'count': len(scaled), 'type': 'VEC2'})
            primitive['attributes']['TEXCOORD_2'] = index
    images = {}
    for file in files:
        view_id = append((args.maps / file).read_bytes())
        image = len(data['images'])
        data['images'].append({'name': file.removesuffix('.png'), 'bufferView': view_id, 'mimeType': 'image/png'})
        images[file] = image
    for name, _ in primitives:
        material = next(m for m in data['materials'] if m['name'] == name)
        normal_file, rough_file = map_names(name)
        normal = material.get('normalTexture')
        original_index = normal['index'] if normal else material['pbrMetallicRoughness']['baseColorTexture']['index']
        sampler = data['textures'][original_index].get('sampler')
        def texture(file):
            item = {'source': images[file]}
            if sampler is not None:
                item['sampler'] = sampler
            index = len(data['textures']); data['textures'].append(item)
            return index
        material['normalTexture'] = {'index': texture(normal_file), 'texCoord': 2, 'scale': 1.}
        pbr = material['pbrMetallicRoughness']
        if pbr.get('metallicFactor', 1) != 0:
            raise ValueError('Expected nonmetal cloth')
        pbr['roughnessFactor'] = 1.
        pbr['metallicRoughnessTexture'] = {'index': texture(rough_file), 'texCoord': 2}
    size = binary_length + len(extra)
    data['buffers'][0]['byteLength'] = size
    raw = json.dumps(data, separators=(',', ':')).encode(); raw += b' ' * (-len(raw) % 4)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as output, args.source.open('rb') as binary_source:
        output.write(struct.pack('<4sIII4s', b'glTF', 2, 28 + len(raw) + size, len(raw), b'JSON'))
        output.write(raw); output.write(struct.pack('<I4s', size, b'BIN\0'))
        binary_source.seek(start)
        remaining = binary_length
        while remaining:
            chunk = binary_source.read(min(1024 * 1024, remaining))
            if not chunk:
                raise ValueError('Truncated binary')
            output.write(chunk); remaining -= len(chunk)
        output.write(extra)
