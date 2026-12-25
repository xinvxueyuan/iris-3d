"""Match wrist albedo to the body while protecting the rest of the hand UVs."""
import argparse
import importlib.util
import io
import json
import mmap
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

p = argparse.ArgumentParser()
for name in ('glb', 'pmx', 'parser', 'bone-map', 'pmx-texture', 'patch', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
if not all(x.is_file() for x in (a.glb, a.pmx, a.parser, a.bone_map, a.pmx_texture, a.patch)) or a.output.exists():
    raise SystemExit('Invalid paths')
mapping = json.loads(a.bone_map.read_text(encoding='utf-8'))
spec = importlib.util.spec_from_file_location('pmx', str(a.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(a.pmx.resolve()))
bones = {mapping[b.name]: np.array(b.location)[[0, 2, 1]]*.1 for b in model.bones if b.name in mapping}
frames = []
for side in ('L', 'R'):
    center = bones['Hand.'+side]
    axis = center-bones['LowerArm.'+side]
    frames.append((center, axis/np.linalg.norm(axis)))

def smooth(lo, hi, x):
    t = np.clip((x-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)

def raster(rgb, positions, uv, faces):
    height, width = rgb.shape[:2]
    t = np.full(len(positions), np.inf)
    for center, axis in frames:
        along = (positions-center)@axis
        radius = np.linalg.norm(positions-center-along[:,None]*axis, axis=1)
        t = np.minimum(t, np.where(radius < .065, along, np.inf))
    strength = smooth(-.04, -.026, t)*(1-smooth(.004, .022, t))
    strength[~np.isfinite(t)] = 0
    mask = np.zeros((height, width), np.float32)
    protect = Image.new('L', (width, height))
    draw = ImageDraw.Draw(protect)
    pixels = uv*np.array([width, height])
    for face in faces:
        q = pixels[face]
        w = strength[face]
        if w.max() <= 1e-6:
            draw.polygon([tuple(v) for v in q], fill=255)
            continue
        lo = np.maximum(np.floor(q.min(0)).astype(int), 0)
        hi = np.minimum(np.ceil(q.max(0)).astype(int)+1, [width, height])
        if np.any(hi <= lo):
            continue
        e1, e2 = q[1]-q[0], q[2]-q[0]
        det = e1[0]*e2[1]-e1[1]*e2[0]
        if abs(det) < 1e-10:
            continue
        yy, xx = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]]
        dx, dy = xx+.5-q[0,0], yy+.5-q[0,1]
        s, z = (dx*e2[1]-dy*e2[0])/det, (e1[0]*dy-e1[1]*dx)/det
        inside = (s >= 0) & (z >= 0) & (s+z <= 1)
        val = np.where(inside, (1-s-z)*w[0]+s*w[1]+z*w[2], 0)
        area = mask[lo[1]:hi[1], lo[0]:hi[0]]
        np.maximum(area, val, out=area)
    protected = np.asarray(protect.filter(ImageFilter.MaxFilter(3)), np.float32)/255
    overlap = int(((mask > .01) & (protected > 0)).sum())
    mask *= 1-protected
    mask = np.asarray(Image.fromarray(np.rint(mask*255).astype(np.uint8))
                      .filter(ImageFilter.GaussianBlur(1)), np.float32)/255
    mask *= 1-protected
    target = np.array([255., 223., 215.])
    out = np.rint(rgb*(1-mask[:,:,None])+target*mask[:,:,None]).clip(0,255).astype(np.uint8)
    return out, np.rint(mask*255).astype(np.uint8), {'active_pixels': int((mask > .01).sum()), 'protected_overlap': overlap,
                 'max_change': int(abs(out.astype(int)-rgb).max()),
                 'changed_pixels': int(np.any(out != rgb, axis=2).sum())}

with a.glb.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as raw:
    magic, version, _, length, kind = struct.unpack_from('<4sIIII', raw)
    if (magic, version, kind) != (b'glTF', 2, 0x4e4f534a):
        raise ValueError('Invalid GLB')
    doc = json.loads(raw[20:20+length]); base = 28+length
    def read(index):
        ac = doc['accessors'][index]; view = doc['bufferViews'][ac['bufferView']]
        dt = np.dtype({5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[ac['componentType']])
        width = {'SCALAR':1,'VEC2':2,'VEC3':3}[ac['type']]
        return np.ndarray((ac['count'],width),dt,buffer=raw,
            offset=base+view.get('byteOffset',0)+ac.get('byteOffset',0),
            strides=(view.get('byteStride',dt.itemsize*width),dt.itemsize)).copy()
    node = next(n for n in doc['nodes'] if n.get('name') == 'Module_Hands_Skin')
    prim = doc['meshes'][node['mesh']]['primitives'][0]
    mat = doc['materials'][prim['material']]['pbrMetallicRoughness']
    image = doc['images'][doc['textures'][mat['baseColorTexture']['index']]['source']]
    view = doc['bufferViews'][image['bufferView']]
    start = base+view.get('byteOffset',0)
    core_rgb = np.array(Image.open(io.BytesIO(raw[start:start+view['byteLength']])).convert('RGB'))
    positions = read(prim['attributes']['POSITION'])[:,[0,2,1]]*np.array([1,-1,1])
    uv = read(prim['attributes']['TEXCOORD_0'])
    faces = read(prim['indices']).reshape(-1,3)
    core_rgb, core_mask, core_report = raster(core_rgb, positions, uv, faces)

offset = 0
for mat in model.materials:
    count = mat.vertex_count//3
    if mat.name_e == 'Skin_8':
        faces = np.array(model.faces[offset:offset+count])
        ids, inverse = np.unique(faces, return_inverse=True)
        positions = np.array([model.vertices[i].co for i in ids])[:,[0,2,1]]*.1
        uv = np.array([model.vertices[i].uv for i in ids])
        pmx_rgb = np.array(Image.open(a.pmx_texture).convert('RGB'))
        pmx_rgb, _, pmx_report = raster(pmx_rgb, positions, uv, inverse.reshape(-1,3))
        break
    offset += count
else:
    raise ValueError('Missing PMX hand material')
with np.load(a.patch, allow_pickle=False) as data:
    patch = {k:data[k] for k in data.files}
print('WRIST_ALBEDO', json.dumps({'core':core_report, 'pmx':pmx_report}), flush=True)
if a.execute:
    patch.update(core_rgb=core_rgb, core_mask=core_mask, pmx_rgb=pmx_rgb)
    with a.output.open('xb') as f:
        np.savez_compressed(f, **patch)
