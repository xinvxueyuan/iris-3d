"""Bake the directional crown texture into the Smart UV islands of a PMX.

Run in Blender. Without --execute this only checks inputs.
"""
import argparse
import importlib.util
from pathlib import Path
import sys
import math

import bpy
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--parser', type=Path, required=True)
parser.add_argument('--texture', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.source, args.parser, args.texture)) or args.output.exists():
    raise SystemExit('Missing input or output exists')
if not args.execute:
    print(f'Preview only: read {args.source} and {args.texture}, create {args.output}. Pass --execute to bake.')
    raise SystemExit(0)
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(args.source))
offset = 0
for material in model.materials:
    count = material.vertex_count // 3
    if material.name_e == 'Hair_3':
        break
    offset += count
else:
    raise SystemExit('Hair_3 missing')
source = bpy.data.images.load(str(args.texture.resolve()), check_existing=False)
sw, sh = source.size
pixels = np.empty(sw*sh*4, dtype=np.float32)
source.pixels.foreach_get(pixels)
pixels = pixels.reshape((sh,sw,4))
size = 1024
atlas = np.zeros((size,size,4), np.float32)
covered = np.zeros((size,size), bool)
for face in model.faces[offset:offset+count]:
    vertices = [model.vertices[i] for i in face]
    uv = np.array([(v.uv[0]*(size-1), (1-v.uv[1])*(size-1)) for v in vertices])
    x0,x1 = max(0,int(np.floor(uv[:,0].min()))), min(size-1,int(np.ceil(uv[:,0].max())))
    y0,y1 = max(0,int(np.floor(uv[:,1].min()))), min(size-1,int(np.ceil(uv[:,1].max())))
    if x0 > x1 or y0 > y1:
        continue
    xx,yy = np.meshgrid(np.arange(x0,x1+1),np.arange(y0,y1+1))
    a,b,c = uv
    den = (b[1]-c[1])*(a[0]-c[0]) + (c[0]-b[0])*(a[1]-c[1])
    if abs(den) < 1e-12:
        continue
    wa = ((b[1]-c[1])*(xx-c[0]) + (c[0]-b[0])*(yy-c[1])) / den
    wb = ((c[1]-a[1])*(xx-c[0]) + (a[0]-c[0])*(yy-c[1])) / den
    wc = 1-wa-wb
    inside = (wa >= -1e-6) & (wb >= -1e-6) & (wc >= -1e-6)
    if not np.any(inside):
        continue
    pos = np.stack([np.array(v.co) for v in vertices])
    coords = wa[inside,None]*pos[0] + wb[inside,None]*pos[1] + wc[inside,None]*pos[2]
    u = np.clip(.5 + np.arctan2(coords[:,0], coords[:,1]-13.2)/math.pi, 0, 1)
    v = np.clip(.5 + np.arctan2(coords[:,2], coords[:,1]-13.2)/math.pi, 0, 1)
    sx = u*(sw-1); sy = (1-v)*(sh-1)
    ix = np.minimum(sx.astype(int), sw-2); iy = np.minimum(sy.astype(int), sh-2)
    fx = (sx-ix)[:,None]; fy = (sy-iy)[:,None]
    color = ((1-fx)*(1-fy)*pixels[iy,ix] + fx*(1-fy)*pixels[iy,ix+1] +
             (1-fx)*fy*pixels[iy+1,ix] + fx*fy*pixels[iy+1,ix+1])
    atlas[yy[inside],xx[inside]] = color
    covered[yy[inside],xx[inside]] = True
# Extend edge colors into the island margins for texture filtering.
for _ in range(4):
    previous = covered.copy()
    for dy,dx in ((1,0),(-1,0),(0,1),(0,-1)):
        valid = np.roll(previous, (dy,dx), axis=(0,1)) & ~covered
        atlas[valid] = np.roll(atlas, (dy,dx), axis=(0,1))[valid]
        covered[valid] = True
args.output.mkdir(parents=True)
texdir = args.output/'tex'
texdir.mkdir()
image = bpy.data.images.new('Crown atlas', width=size, height=size, alpha=True, float_buffer=True)
image.pixels.foreach_set(atlas.ravel())
image.filepath_raw = str((texdir/'crown-atlas.png').resolve())
image.file_format = 'PNG'
image.save()
for texture in model.textures:
    texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
texture = pmx.Texture()
texture.path = 'tex/crown-atlas.png'
model.textures.append(texture)
material.texture = len(model.textures)-1
model.comment_e = 'Iris crown UV atlas candidate'
pmx.save(str(args.output/'Iris-atlas.pmx'), model)
print('CROWN_ATLAS', {'pixels': size*size, 'covered_with_margin': int(covered.sum()),
                       'texture_index': material.texture})
