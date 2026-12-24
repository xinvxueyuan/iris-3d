"""Bake subtle diffuse weave into copies of the Core garment color textures."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
with args.source.open('rb') as stream:
    header = stream.read(20)
    magic, version, _, length, kind = struct.unpack('<4sIII4s', header)
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0')
    data = json.loads(stream.read(length)); binary_start = 28 + length
    result = {}; report = {}
    for name, material_name, yarns, amplitude in [('fleece', 'Blouse_3', 384, .007),
                                                  ('voile', 'Skirt_3', 512, .005)]:
        material = next(m for m in data['materials'] if m['name'] == material_name)
        texture = data['textures'][material['pbrMetallicRoughness']['baseColorTexture']['index']]
        image = data['images'][texture['source']]
        view = data['bufferViews'][image['bufferView']]
        stream.seek(binary_start + view.get('byteOffset', 0))
        with Image.open(io.BytesIO(stream.read(view['byteLength']))) as source:
            original_size = source.size
            base = np.asarray(source.convert('RGB').resize((4096, 4096), Image.Resampling.LANCZOS),
                              dtype=np.float32)
        n = 4096
        u = np.arange(n, dtype=np.float32)[None, :] / n
        v = np.arange(n, dtype=np.float32)[:, None] / n
        pu = yarns * u + .07 * np.sin(2 * np.pi * (3 * v + 2 * u))
        pv = yarns * v + .07 * np.sin(2 * np.pi * (2 * u - 3 * v))
        warp = (.5 + .5 * np.cos(2 * np.pi * pu)) ** 1.5
        weft = (.5 + .5 * np.cos(2 * np.pi * pv)) ** 1.5
        over = (np.cos(.5 * np.pi * (pu - pv)) if name == 'fleece'
                else np.cos(np.pi * pu) * np.cos(np.pi * pv))
        height = ((warp * (.72 + .28 * over)) ** 4 + (weft * (.72 - .28 * over)) ** 4) ** .25
        height -= height.mean()
        height /= height.std()
        height = np.clip(height, -2.5, 2.5)
        pixels = np.rint(np.clip(base * (1 + amplitude * height[:, :, None]), 0, 255)).astype(np.uint8)
        buffer = io.BytesIO()
        Image.fromarray(pixels).save(buffer, format='PNG', compress_level=6)
        payload = buffer.getvalue(); result[name] = payload
        report[name] = {'source_size': original_size, 'output_size': [n, n], 'yarns_per_uv': yarns,
            'relative_srgb_amplitude': amplitude, 'sha256': hashlib.sha256(payload).hexdigest(),
            'mean_rgb_delta': (pixels.mean((0, 1), dtype=np.float64) -
                               base.mean((0, 1), dtype=np.float64)).tolist()}
        del base, pixels, pu, pv, warp, weft, over, height
print('MMD_CLOTH_TEXTURE_PLAN', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    for name, payload in result.items():
        (args.output / f'{name}-weave.png').write_bytes(payload)
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
