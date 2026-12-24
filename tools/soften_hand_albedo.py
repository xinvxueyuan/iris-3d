"""Reduce unusually saturated red marks in the embedded hand color texture."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

parser = argparse.ArgumentParser()
for name in ('source', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--hand-triangles', type=Path,
                    help='Protect finger UVs and repair red marks only on palm UVs')
args = parser.parse_args()
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
with args.source.open('rb') as stream:
    magic, version, _, size, kind = struct.unpack('<4sIII4s', stream.read(20))
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0')
    data = json.loads(stream.read(size)); start = 28 + size
    material = next(m for m in data['materials'] if m['name'] == 'Skin_8')
    texture = data['textures'][material['pbrMetallicRoughness']['baseColorTexture']['index']]
    view = data['bufferViews'][data['images'][texture['source']]['bufferView']]
    stream.seek(start + view.get('byteOffset', 0))
    with Image.open(io.BytesIO(stream.read(view['byteLength']))) as image:
        rgb = np.asarray(image.convert('RGB'), np.float32)
chroma = rgb[:,:,0] - rgb[:,:,1]
if args.hand_triangles:
    if not args.hand_triangles.is_file():
        raise SystemExit('Hand triangles missing')
    with np.load(args.hand_triangles) as data:
        triangles, centers = data['uv'], data['center']
    h, w = chroma.shape
    palm = Image.new('L', (w, h)); protect = Image.new('L', (w, h))
    draw_palm, draw_protect = ImageDraw.Draw(palm), ImageDraw.Draw(protect)
    for tri, center in zip(triangles, centers):
        points = [(float(u*w), float(v*h)) for u, v in tri]
        xx = abs(float(center[0]))
        if .48 <= xx < .54:
            draw_palm.polygon(points, fill=255)
        else:
            draw_protect.polygon(points, fill=255)
    palm = np.asarray(palm.filter(ImageFilter.GaussianBlur(2)), np.float32) / 255
    protect = np.asarray(protect.filter(ImageFilter.MaxFilter(9)), np.float32) / 255
    mask = palm * (1-protect)
    t = np.clip((chroma - 37) / 16, 0, 1); red = t*t*(3-2*t)
    # Estimate the surrounding unmarked skin color without including red marks.
    good = 1-red
    weight = np.asarray(Image.fromarray(np.rint(good*255).astype(np.uint8))
                        .filter(ImageFilter.GaussianBlur(48)), np.float32) / 255
    fill = np.empty_like(rgb)
    for c in range(3):
        weighted = np.rint(rgb[:,:,c] * good).astype(np.uint8)
        blurred = np.asarray(Image.fromarray(weighted).filter(ImageFilter.GaussianBlur(48)), np.float32)
        fill[:,:,c] = blurred / np.maximum(weight, .05)
    # Broad marked regions can contain no nearby unmarked pixels. Fall back
    # smoothly to the median unmarked skin color instead of producing dark fills.
    neutral = np.median(rgb[good > .95], axis=0)
    confidence = np.clip((weight - .08) / .32, 0, 1)
    confidence = confidence * confidence * (3 - 2 * confidence)
    fill = np.clip(fill, 0, 255) * confidence[:,:,None] + neutral * (1-confidence[:,:,None])
    blend = mask * red * .95
    corrected = rgb * (1-blend[:,:,None]) + fill * blend[:,:,None]
    method = 'Palm UV mask with protected finger UVs and local unmarked-skin color fill'
else:
    excess = 4 * np.logaddexp(0, (chroma - 38) / 4) * .8
    corrected = rgb + excess[:,:,None] * np.array([-.72, .20, .13], np.float32)
    method = 'Global chroma compression'
pixels = np.rint(np.clip(corrected, 0, 255)).astype(np.uint8)
buffer = io.BytesIO(); Image.fromarray(pixels).save(buffer, format='PNG', compress_level=6)
payload = buffer.getvalue()
report = {'size': [rgb.shape[1], rgb.shape[0]], 'red_green_threshold': 37 if args.hand_triangles else 38,
    'strength': .95 if args.hand_triangles else .8,
    'method': method,
    'red_green_p50_p95_before': np.quantile(chroma, [.5,.95]).tolist(),
    'red_green_p50_p95_after': np.quantile(pixels[:,:,0].astype(float)-pixels[:,:,1], [.5,.95]).tolist(),
    'sha256': hashlib.sha256(payload).hexdigest(),
    'limitations': 'Artistic correction of saturated red marks; nail colors are also affected.'}
if args.hand_triangles:
    report['corrected_uv_fraction'] = float(np.mean(blend > .01))
    report['limitations'] = 'Palm UV mask is estimated from rest geometry. Overlapping UVs can affect nails.'
print('HAND_ALBEDO_PLAN', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    (args.output / 'hand-albedo.png').write_bytes(payload)
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
