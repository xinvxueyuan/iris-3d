"""Measure correspondence from PMX garment faces to the Core surface."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import barycentric_transform
from mathutils.bvhtree import BVHTree

parser = argparse.ArgumentParser()
for name in ('core', 'pmx', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--samples-output', type=Path)
parser.add_argument('--region', choices=('cloth', 'skin'), default='cloth')
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.core, args.pmx, args.parser)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if args.samples_output and args.samples_output.exists():
    raise SystemExit('Samples output already exists')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.pmx.resolve()))
bpy.ops.wm.open_mainfile(filepath=str(args.core.resolve()))
names = ({'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
         if args.region == 'cloth' else {'Complexion_0', 'Skin_3', 'Skin_8'})
geometry = {n: {'points': [], 'faces': [], 'uv': []} for n in names}
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i: m.name for i, m in enumerate(mesh.materials) if m and m.name in names}
    if not slots:
        continue
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers['UVMap'].data
    for tri in mesh.loop_triangles:
        name = slots.get(tri.material_index)
        if not name:
            continue
        g = geometry[name]; base = len(g['points'])
        g['points'].extend((obj.matrix_world @ mesh.vertices[i].co)[:] for i in tri.vertices)
        g['faces'].append((base, base + 1, base + 2))
        g['uv'].append([uv[i].uv[:] for i in tri.loops])
trees = {}
for name, g in geometry.items():
    if not g['faces']:
        raise SystemExit(f'Missing Core material {name}')
    trees[name] = BVHTree.FromPolygons(g['points'], g['faces'], all_triangles=True)
offset = 0; report = {}; samples = {}
for mat in model.materials:
    count = mat.vertex_count // 3
    faces = model.faces[offset:offset + count]; offset += count
    if mat.name_e not in names:
        continue
    distances = []; dots = []; uv_deltas = []; core_uv = []; original_samples = []
    for face in faces[::max(1, len(faces) // 500)]:
        vertices = [model.vertices[i] for i in face]
        points = [Vector((v.co[0], v.co[2], v.co[1])) * .1 for v in vertices]
        center = sum(points, Vector((0, 0, 0))) / 3
        normal = sum((Vector((v.normal[0], v.normal[2], v.normal[1])) for v in vertices),
                     Vector((0, 0, 0))).normalized()
        hit, hit_normal, index, distance = trees[mat.name_e].find_nearest(center)
        if distance is not None:
            distances.append(distance); dots.append(normal.dot(hit_normal))
            g = geometry[mat.name_e]; triangle = g['faces'][index]
            p = [Vector(g['points'][i]) for i in triangle]
            q = [Vector((u, 1 - v, 0)) for u, v in g['uv'][index]]
            mapped = barycentric_transform(hit, *p, *q)
            core_uv.append(mapped[:2])
            original_uv = np.mean([v.uv for v in vertices], axis=0)
            original_samples.append(original_uv.tolist())
            uv_deltas.append(float(np.linalg.norm(np.asarray(mapped[:2]) - original_uv)))
    samples[mat.name_e] = {'original': original_samples, 'core': core_uv}
    report[mat.name_e] = {'samples': len(distances),
        'distance_m_p50_p90_p99': np.quantile(distances, [.5, .9, .99]).tolist(),
        'normal_dot_p01_p10_p50': np.quantile(dots, [.01, .1, .5]).tolist(),
        'original_to_core_uv_delta_p50_p90_p99': np.quantile(uv_deltas, [.5, .9, .99]).tolist(),
        'core_uv_bounds': [np.min(core_uv, axis=0).tolist(), np.max(core_uv, axis=0).tolist()]}
print('PMX_CORE_CLOTH', json.dumps(report), flush=True)
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
    if args.samples_output:
        args.samples_output.parent.mkdir(parents=True, exist_ok=True)
        with args.samples_output.open('x', encoding='utf-8') as stream:
            json.dump(samples, stream, separators=(',', ':')); stream.write('\n')
