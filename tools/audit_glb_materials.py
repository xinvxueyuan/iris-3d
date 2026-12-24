"""Audit embedded GLB texture dimensions and PBR normal-map strength."""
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
    magic, version, total, size, kind = struct.unpack('<4sIII4s', stream.read(20))
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0')
    data = json.loads(stream.read(size))
    length, kind = struct.unpack('<I4s', stream.read(8))
    start = stream.tell()
    if kind != b'BIN\0' or start + length != total:
        raise SystemExit('Expected one binary chunk')
    images = []
    pixels = {}
    for i, image in enumerate(data.get('images', [])):
        if 'bufferView' not in image:
            raise SystemExit('Expected embedded images')
        view = data['bufferViews'][image['bufferView']]
        stream.seek(start + view.get('byteOffset', 0))
        raw = stream.read(view['byteLength'])
        with Image.open(io.BytesIO(raw)) as im:
            images.append({'index': i, 'name': image.get('name'), 'width': im.width,
                           'height': im.height, 'encoded_bytes': len(raw)})
            pixels[i] = np.asarray(im.convert('RGB'), dtype=np.uint8)

    def texture_image(info):
        return data['textures'][info['index']]['source'] if info else None

    normal_stats = {}
    materials = []
    for material in data.get('materials', []):
        pbr = material.get('pbrMetallicRoughness', {})
        normal = material.get('normalTexture')
        normal_index = texture_image(normal)
        if normal_index is not None:
            scale = normal.get('scale', 1.)
            key = (normal_index, scale)
            if key not in normal_stats:
                rgb = pixels[normal_index].astype(np.float32) / 127.5 - 1
                tilt = np.degrees(np.arctan2(np.linalg.norm(rgb[:, :, :2], axis=2) * scale,
                                             rgb[:, :, 2]))
                flat = np.all(pixels[normal_index][:, :, :2] == 128, axis=2)
                normal_stats[key] = {'image': normal_index, 'scale': scale,
                    'xy_128_fraction': float(flat.mean()),
                    'tilt_degrees_p50_p95_p99_max': [float(x) for x in
                        (*np.quantile(tilt, [.5, .95, .99]), tilt.max())]}
        materials.append({'name': material.get('name'),
            'base_color_image': texture_image(pbr.get('baseColorTexture')),
            'normal_image': normal_index, 'normal_scale': normal.get('scale', 1.) if normal else None,
            'roughness_image': texture_image(pbr.get('metallicRoughnessTexture')),
            'roughness_factor': pbr.get('roughnessFactor', 1.),
            'metallic_factor': pbr.get('metallicFactor', 1.),
            'alpha_mode': material.get('alphaMode', 'OPAQUE')})
    stream.seek(0)
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
report = {'sha256': digest, 'images': images, 'materials': materials,
          'normal_statistics': list(normal_stats.values()),
          'method': 'Embedded RGB normals decoded to [-1,1], XY scaled by normalTexture.scale, '
                    'tilt measured from +Z. Roughness image denotes the glTF packed metallic-roughness map.',
          'limitations': 'Tilt statistics describe texture samples, not perceptual quality or measured material properties.'}
print('GLB_MATERIAL_AUDIT', json.dumps({'images': len(images), 'materials': len(materials),
    'normal_configurations': len(normal_stats), 'roughness_maps': sum(
        m['roughness_image'] is not None for m in materials)}))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(report, output, indent=2, ensure_ascii=False)
        output.write('\n')
