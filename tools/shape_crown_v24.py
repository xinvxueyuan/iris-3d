"""Shape the crown around the visible Hair_3 surface in PMX coordinates.

Run with Blender Python. The default mode only reports inputs.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys

from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument('--pmx', type=Path, required=True)
parser.add_argument('--parser', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--peak', type=float, default=.18)
parser.add_argument('--sigma-x', type=float, default=3.0)
parser.add_argument('--sigma-depth', type=float, default=.7)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
for path in (args.pmx, args.parser):
    if not path.is_file():
        raise SystemExit(f'Missing input {path}')
if args.output.exists():
    raise SystemExit(f'Refusing to overwrite {args.output}')
if not args.execute:
    print(f'Preview only: read {args.pmx}, create {args.output}. Pass --execute to shape the crown.')
    raise SystemExit(0)
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(args.pmx))
head = next(i for i, bone in enumerate(model.bones) if bone.name_e == 'Head')
ids = set()
offset = 0
for material in model.materials:
    count = material.vertex_count // 3
    if material.name_e in {'Hair_2', 'Hair_3', 'Hair_4', 'Hair_7', 'Complexion_0'}:
        for face in model.faces[offset:offset + count]:
            ids.update(face)
    offset += count

def head_weight(weight):
    if weight.type == 0:
        return float(weight.bones[0] == head)
    if weight.type in (1, 2):
        return weight.weights[weight.bones.index(head)] if head in weight.bones else 0
    if weight.type == 3:
        if weight.bones[0] == head:
            return weight.weights.weight
        if weight.bones[1] == head:
            return 1 - weight.weights.weight
    return 0

def displacement(x, height, depth):
    # The depth center lies over the flat Hair_3 cap in the side projection.
    t = max(0.0, min(1.0, (height - 14.7) / 1.0))
    fade = t * t * (3 - 2 * t)
    return args.peak * fade * math.exp(-.5 * ((x / args.sigma_x)**2 + (depth / args.sigma_depth)**2))

moved = 0
for i in ids:
    vertex = model.vertices[i]
    if head_weight(vertex.weight) < .999:
        continue
    x, height, depth = vertex.co
    delta = displacement(x, height, depth)
    if delta < .0005:
        continue
    vertex.co = (x, height + delta, depth)
    moved += 1
# Recompute normals from the changed surface using the source winding convention.
normals = [Vector((0, 0, 0)) for _ in model.vertices]
for face in model.faces:
    a, b, c = (Vector(model.vertices[i].co) for i in face)
    normal = (b - a).cross(c - a)
    for i in face:
        normals[i] += normal
alignment = [n.normalized().dot(Vector(v.normal).normalized())
             for v, n in zip(model.vertices, normals) if n.length_squared > 1e-20 and Vector(v.normal).length_squared > 1e-20]
flip = sum(alignment) < 0
for vertex, normal in zip(model.vertices, normals):
    if normal.length_squared > 1e-20:
        vertex.normal = tuple((-normal if flip else normal).normalized())
model.comment_e = 'Iris V24 crown surface candidate'
for texture in model.textures:
    texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
args.output.parent.mkdir(parents=True, exist_ok=True)
pmx.save(str(args.output), model)
check = pmx.load(str(args.output))
report = {'source': str(args.pmx), 'moved_vertices': moved, 'peak_pmx_units': args.peak,
          'depth_center_pmx_units': 0, 'depth_sigma_pmx_units': args.sigma_depth, 'x_sigma_pmx_units': args.sigma_x,
          'vertices': len(check.vertices), 'faces': len(check.faces),
          'bones': len(check.bones), 'morphs': len(check.morphs)}
args.output.with_suffix('.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print('V24_CROWN', report)
