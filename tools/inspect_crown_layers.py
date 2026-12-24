"""Measure which PMX materials form the visible side of the crown.

Run with Blender's Python. Without --execute this only checks input paths.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
from collections import Counter

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

parser = argparse.ArgumentParser()
parser.add_argument('--pmx', type=Path, required=True)
parser.add_argument('--parser', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
for path in (args.pmx, args.parser):
    if not path.is_file():
        raise SystemExit(f'Missing input {path}')
if args.output.exists():
    raise SystemExit(f'Refusing to overwrite {args.output}')
if not args.execute:
    print(f'Preview only: read {args.pmx} and {args.parser}, create {args.output}. Pass --execute to sample.')
    raise SystemExit(0)
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(args.pmx))
vertices = [Vector(v.co) for v in model.vertices]
faces = [tuple(f) for f in model.faces]
face_material = []
for material in model.materials:
    face_material.extend([material.name_e] * (material.vertex_count // 3))
if len(face_material) != len(faces):
    raise SystemExit('Material face ranges do not cover the mesh')
tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
# PMX axes are X, height, depth. Restrict to the upper head.
head_materials = {'Hair_2', 'Hair_3', 'Hair_4', 'Hair_7', 'Complexion_0'}
ids = {i for f, mat in zip(faces, face_material) if mat in head_materials for i in f}
height = max(vertices[i].y for i in ids)
low = height - 2.0
depths = [vertices[i].z for i in ids if vertices[i].y >= low]
zmin, zmax = min(depths), max(depths)
width, rows = 240, 160
counts = Counter()
grid = []
for row in range(rows):
    y = height + .1 - (row + .5) * (height + .1 - low) / rows
    line = []
    for col in range(width):
        z = zmin + (col + .5) * (zmax - zmin) / width
        hit, normal, face, distance = tree.ray_cast(Vector((20, y, z)), Vector((-1, 0, 0)), 40)
        mat = face_material[face] if face is not None else None
        if mat:
            counts[mat] += 1
        line.append(mat)
    grid.append(line)
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps({
    'source': str(args.pmx.resolve()), 'height_range': [low, height + .1],
    'depth_range': [zmin, zmax], 'visible_samples': counts, 'grid': grid
}), encoding='utf-8')
print('CROWN_VISIBLE_MATERIALS', dict(counts))
