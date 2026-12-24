"""Prepare MMD skin color maps from the Core images and the neck swatch."""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
for name in ('source', 'pmx', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--hand-albedo', type=Path)
args = parser.parse_args()
if not all(p.is_file() for p in (args.source, args.pmx, args.parser)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if args.hand_albedo and not args.hand_albedo.is_file():
    raise SystemExit('Hand albedo missing')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.pmx.resolve()))
neck = next(m for m in model.materials if m.name_e == 'Skin_3')
offset = 0
for mat in model.materials:
    if mat is neck:
        break
    offset += mat.vertex_count // 3
uv = model.vertices[model.faces[offset][0]].uv
with Image.open(model.textures[neck.texture].path) as im:
    pixels = np.asarray(im.convert('RGB'), np.float64); h, w = pixels.shape[:2]
    x, y = np.clip(np.array(uv) * [w, h] - .5, [0, 0], [w - 1, h - 1])
    x0, y0 = int(x), int(y); x1, y1 = min(w-1, x0+1), min(h-1, y0+1)
    fx, fy = x-x0, y-y0
    swatch = ((pixels[y0,x0]*(1-fx)+pixels[y0,x1]*fx)*(1-fy) +
              (pixels[y1,x0]*(1-fx)+pixels[y1,x1]*fx)*fy)
with args.source.open('rb') as stream:
    magic, version, _, length, kind = struct.unpack('<4sIII4s', stream.read(20))
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0')
    data = json.loads(stream.read(length)); start = 28 + length
    sources = {}
    for name, material in [('face', 'Complexion_0'), ('hands', 'Skin_8')]:
        mat = next(m for m in data['materials'] if m['name'] == material)
        texture = data['textures'][mat['pbrMetallicRoughness']['baseColorTexture']['index']]
        view = data['bufferViews'][data['images'][texture['source']]['bufferView']]
        stream.seek(start + view.get('byteOffset', 0))
        sources[name] = Image.open(io.BytesIO(stream.read(view['byteLength']))).convert('RGB')
sources['neck'] = Image.new('RGB', (2048, 2048), tuple(np.rint(swatch).astype(int)))
if args.hand_albedo:
    with Image.open(args.hand_albedo) as image:
        if image.size != (2048, 2048):
            raise SystemExit('Expected a 2048x2048 hand texture')
        sources['hands'] = image.convert('RGB')
rng = np.random.default_rng(20261226)
grid = rng.standard_normal((256, 256)).astype(np.float32)
axis = np.arange(2048, dtype=np.float32) / 8
i = np.floor(axis).astype(int); f = axis - i; f = f*f*(3-2*f)
field = ((grid[i[:,None] % 256, i[None,:] % 256]*(1-f[None,:]) +
          grid[i[:,None] % 256, (i[None,:]+1) % 256]*f[None,:])*(1-f[:,None]) +
         (grid[(i[:,None]+1) % 256, i[None,:] % 256]*(1-f[None,:]) +
          grid[(i[:,None]+1) % 256, (i[None,:]+1) % 256]*f[None,:])*f[:,None])
field = np.clip((field-field.mean()) / field.std(), -2.5, 2.5)
payloads = {}; report = {}
for name, image in sources.items():
    base = np.asarray(image, np.float32)
    result = np.rint(np.clip(base * (1 + .0015 * field[:,:,None]), 0, 255)).astype(np.uint8)
    buffer = io.BytesIO(); Image.fromarray(result).save(buffer, format='PNG', compress_level=6)
    payload = buffer.getvalue(); payloads[name] = payload
    report[name] = {'size': [2048, 2048], 'sha256': hashlib.sha256(payload).hexdigest(),
        'mean_rgb_delta': (result.mean((0,1), dtype=np.float64)-base.mean((0,1), dtype=np.float64)).tolist()}
print('MMD_SKIN_TEXTURE_PLAN', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    for name, payload in payloads.items():
        (args.output / f'skin-{name}.png').write_bytes(payload)
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
