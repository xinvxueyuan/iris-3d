"""Unwrap the PMX complexion mesh on a rear seam in a background Blender session."""
import argparse
import heapq
import importlib.util
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
for name in ('source', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.source.resolve()))
offset = 0
for mat in model.materials:
    count = mat.vertex_count // 3
    if mat.name_e == 'Complexion_0':
        faces = model.faces[offset:offset + count]
        break
    offset += count
else:
    raise SystemExit('Complexion material missing')

positions = np.array([v.co for v in model.vertices], dtype=np.float64) * .1
original_uv = np.array([v.uv for v in model.vertices], dtype=np.float64)
lookup = {}; points = []; welded_faces = []
for face in faces:
    ids = []
    for i in face:
        key = tuple(positions[i].round(7))
        if key not in lookup:
            lookup[key] = len(points); points.append(positions[i])
        ids.append(lookup[key])
    if len(set(ids)) != 3:
        raise SystemExit('Degenerate welded triangle')
    welded_faces.append(tuple(ids))
points = np.array(points)
edges = Counter(tuple(sorted((f[k], f[(k + 1) % 3])))
                for f in welded_faces for k in range(3))
if any(n > 2 for n in edges.values()):
    raise SystemExit('Nonmanifold welded head')
adj = defaultdict(list); boundary = defaultdict(list)
for (a, b), count in edges.items():
    adj[a].append(b); adj[b].append(a)
    if count == 1:
        boundary[a].append(b); boundary[b].append(a)
loops = []; visited = set()
for start in boundary:
    if start in visited:
        continue
    stack = [start]; group = []; visited.add(start)
    while stack:
        i = stack.pop(); group.append(i)
        for j in boundary[i]:
            if j not in visited:
                visited.add(j); stack.append(j)
    loops.append(group)
if len(loops) != 2 or any(len(v) != 2 for v in boundary.values()):
    raise SystemExit('Expected two boundary loops')
bottom, top = sorted(loops, key=lambda g: points[g, 1].mean())
# Find a continuous seam near the back midline, connecting the open ends.
start = min(bottom, key=lambda i: abs(points[i, 0]) + max(0, -.02 - points[i, 2]))
end = min(top, key=lambda i: abs(points[i, 0]) + max(0, -.02 - points[i, 2]))
distance = {start: 0.}; previous = {}; queue = [(0., start)]
while queue:
    cost, i = heapq.heappop(queue)
    if cost != distance[i]:
        continue
    if i == end:
        break
    for j in adj[i]:
        mid = (points[i] + points[j]) * .5
        penalty = 1 + (abs(mid[0]) / .008) ** 2 + (max(0., -.02 - mid[2]) / .02) ** 2
        candidate = cost + np.linalg.norm(points[i] - points[j]) * penalty
        if candidate < distance.get(j, float('inf')):
            distance[j] = candidate; previous[j] = i
            heapq.heappush(queue, (candidate, j))
seam = set(); i = end
while i != start:
    j = previous[i]; seam.add(tuple(sorted((i, j)))); i = j

bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new('Head unwrap')
mesh.from_pydata([(x, -z, y) for x, y, z in points], [], welded_faces)
mesh.update()
obj = bpy.data.objects.new('Head unwrap', mesh); bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj; obj.select_set(True)
for edge in mesh.edges:
    edge.use_seam = tuple(sorted(edge.vertices)) in seam
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=.006)
bpy.ops.uv.pack_islands(rotate=True, margin=.006)
bpy.ops.object.mode_set(mode='OBJECT')
layer = mesh.uv_layers.active.data
uv = np.array([[(layer[k].uv.x, 1 - layer[k].uv.y) for k in poly.loop_indices]
               for poly in mesh.polygons], dtype=np.float64)
if uv.shape != (len(faces), 3, 2):
    raise SystemExit('Unexpected UV shape')

def metrics(q):
    p = positions[np.asarray(faces)]
    du = np.transpose(q[:, 1:] - q[:, :1], (0, 2, 1))
    dp = np.transpose(p[:, 1:] - p[:, :1], (0, 2, 1))
    valid = abs(np.linalg.det(du)) > 1e-12
    sv = np.linalg.svd(dp[valid] @ np.linalg.inv(du[valid]), compute_uv=False)
    ratio = sv[:, 0] / np.maximum(sv[:, 1], 1e-15)
    return {'degenerate_uv': int((~valid).sum()),
            'anisotropy_p50_p95_p99_max': np.quantile(ratio, [.5, .95, .99, 1]).tolist(),
            'uv_area': float(abs(np.linalg.det(du)).sum() * .5)}

report = {'triangles': len(faces), 'welded_vertices': len(points),
          'boundary_loops': len(loops), 'seam_edges': len(seam),
          'method': 'Blender angle-based unwrap, rear midline seam, packed',
          'baseline': metrics(original_uv[np.asarray(faces)]), 'candidate': metrics(uv)}
print('HEAD_UNWRAP', json.dumps(report), flush=True)
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
        np.savez_compressed(stream, uv=uv, faces=np.asarray(faces, dtype=np.int32),
                            face_offset=offset, report=json.dumps(report))
