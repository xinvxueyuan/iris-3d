"""Unwrap the Hair_3 PMX cap with Blender Smart UV Project.

The default mode checks inputs. Use --execute to create a new PMX.
"""
import argparse
import copy
import importlib.util
import math
from pathlib import Path
import sys

import bpy

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--parser', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute to unwrap.')
    raise SystemExit(0)
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(args.source))
offset = 0
for mat in model.materials:
    count = mat.vertex_count // 3
    if mat.name_e == 'Hair_3':
        break
    offset += count
else:
    raise SystemExit('Hair_3 missing')
faces = model.faces[offset:offset+count]
ids = sorted({i for f in faces for i in f})
local = {v:i for i,v in enumerate(ids)}
mesh = bpy.data.meshes.new('Crown UV work mesh')
mesh.from_pydata([model.vertices[i].co for i in ids], [],
                 [[local[i] for i in f] for f in faces])
mesh.update()
obj = bpy.data.objects.new('Crown UV work mesh', mesh)
bpy.context.collection.objects.link(obj)
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=.004)
bpy.ops.object.mode_set(mode='OBJECT')
uvs = mesh.uv_layers.active.data
original_ids = {i for f in model.faces for i in f}
other_ids = {i for j,f in enumerate(model.faces) if not offset <= j < offset+count for i in f}
mapping = {}
used = set(other_ids)
duplicates = []
for poly, source_face in zip(mesh.polygons, faces):
    result = []
    for loop, original in zip(poly.loop_indices, source_face):
        uv = tuple(uvs[loop].uv)
        key = (original, round(uv[0], 7), round(uv[1], 7))
        if key not in mapping:
            if original not in used:
                index = original
            else:
                index = len(model.vertices)
                model.vertices.append(copy.deepcopy(model.vertices[original]))
                duplicates.append((original,index))
            used.add(original)
            model.vertices[index].uv = uv
            mapping[key] = index
        result.append(mapping[key])
    model.faces[offset + poly.index] = tuple(result)
for morph in model.morphs:
    if morph.type_index() not in (1, 3, 4, 5, 6, 7):
        continue
    offsets = {o.index:o for o in morph.offsets}
    for old,new in duplicates:
        if old in offsets:
            item = copy.deepcopy(offsets[old]); item.index = new
            morph.offsets.append(item)
for texture in model.textures:
    texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
model.comment_e = 'Iris V27 crown UV islands'
args.output.parent.mkdir(parents=True)
pmx.save(str(args.output), model)
print('V27_CROWN_UV', {'faces':len(faces), 'source_vertices':len(ids),
                        'seam_vertices':len(duplicates), 'vertices':len(model.vertices)})
