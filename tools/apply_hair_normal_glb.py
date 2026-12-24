"""Append a hair normal PNG to a new GLB without modifying geometry or animation."""
import argparse
import json
import mmap
from pathlib import Path
import shutil
import struct

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
for name in ('source', 'normal', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--scale-u', type=int, default=64)
parser.add_argument('--scale-v', type=int, default=16)
args = parser.parse_args()
if not args.source.is_file() or not args.normal.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not (1 <= args.scale_u <= 128 and 1 <= args.scale_v <= 128):
    raise SystemExit('UV scale outside supported range')
with Image.open(args.normal) as image:
    if image.format != 'PNG' or image.size != (4096, 2048) or image.mode != 'RGB':
        raise SystemExit('Expected a 4096x2048 RGB normal PNG')
with args.source.open('rb') as source:
    magic, version, total, length, kind = struct.unpack('<4sIII4s', source.read(20))
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0')
    data = json.loads(source.read(length))
    binary_length, kind = struct.unpack('<I4s', source.read(8))
    start = source.tell()
    if kind != b'BIN\0' or start + binary_length != total:
        raise SystemExit('Expected one binary chunk')
    mats = {m['name']: m for m in data['materials']}
    selected = [mats[n] for n in ('Hair_3', 'Hair_4')]
    if any(m['normalTexture'].get('texCoord', 0) != 0 for m in selected):
        raise SystemExit('Expected UV0')
    selected_ids = {i for i, m in enumerate(data['materials']) if m in selected}
    primitives = [p for m in data['meshes'] for p in m['primitives'] if p.get('material') in selected_ids]
    if len(primitives) != 2 or any(set(k for k in p['attributes'] if k.startswith('TEXCOORD_'))
            != {'TEXCOORD_0', 'TEXCOORD_1', 'TEXCOORD_2'} for p in primitives):
        raise SystemExit('Expected two hair primitives with UV sets 0, 1 and 2')
    print('HAIR_GLB_PLAN', json.dumps({'materials': [m['name'] for m in selected],
          'normal_bytes': args.normal.stat().st_size, 'uv_scale': [args.scale_u, args.scale_v],
          'output': str(args.output)}))
    if not args.execute:
        raise SystemExit(0)
    extra = bytearray()
    with mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        for primitive in primitives:
            accessor = data['accessors'][primitive['attributes']['TEXCOORD_0']]
            if accessor['componentType'] != 5126 or accessor['type'] != 'VEC2' or 'sparse' in accessor:
                raise SystemExit('Expected dense float UV0')
            view = data['bufferViews'][accessor['bufferView']]
            offset = start + view.get('byteOffset', 0) + accessor.get('byteOffset', 0)
            uv = np.ndarray((accessor['count'], 2), dtype='<f4', buffer=mapping, offset=offset,
                            strides=(view.get('byteStride', 8), 4))
            scaled = np.ascontiguousarray(uv * np.array([args.scale_u, args.scale_v], dtype='<f4'))
            del uv
            view_id = len(data['bufferViews'])
            data['bufferViews'].append({'buffer': 0, 'byteOffset': binary_length + len(extra),
                                       'byteLength': scaled.nbytes, 'target': 34962})
            accessor_id = len(data['accessors'])
            data['accessors'].append({'bufferView': view_id, 'componentType': 5126,
                                      'count': len(scaled), 'type': 'VEC2'})
            primitive['attributes']['TEXCOORD_3'] = accessor_id
            extra.extend(scaled.tobytes())
    png = args.normal.read_bytes()
    view_id = len(data['bufferViews'])
    data['bufferViews'].append({'buffer': 0, 'byteOffset': binary_length + len(extra), 'byteLength': len(png)})
    image_id = len(data['images'])
    data['images'].append({'name': 'hair-fiber-normal', 'bufferView': view_id, 'mimeType': 'image/png'})
    for material in selected:
        normal = material['normalTexture']
        original = data['textures'][normal['index']]
        texture = {'source': image_id}
        if 'sampler' in original:
            texture['sampler'] = original['sampler']
        normal['index'] = len(data['textures']); normal['scale'] = 1.; normal['texCoord'] = 3
        data['textures'].append(texture)
    extra.extend(png); extra.extend(b'\0' * (-len(extra) % 4))
    new_length = binary_length + len(extra)
    data['buffers'][0]['byteLength'] = new_length
    raw = json.dumps(data, separators=(',', ':')).encode()
    raw += b' ' * (-len(raw) % 4)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as output:
        output.write(struct.pack('<4sIII4s', b'glTF', 2, 28 + len(raw) + new_length, len(raw), b'JSON'))
        output.write(raw); output.write(struct.pack('<I4s', new_length, b'BIN\0'))
        # Use a separate handle after mmap. On Windows, mapping can change the
        # underlying file position independently of BufferedReader's cache.
        with args.source.open('rb') as binary_source:
            binary_source.seek(start)
            remaining = binary_length
            while remaining:
                chunk = binary_source.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ValueError('Truncated binary')
                output.write(chunk); remaining -= len(chunk)
        output.write(extra)
