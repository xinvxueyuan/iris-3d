"""Refine Core rear hair against its own high-resolution clothing surfaces.

Blender script. Preview measures constraints. Execution creates a new blend.
Coordinates are Core mesh-local metres; the model meshes must share an origin.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
targets = {'Blouse_3', 'Skirt_3', 'Skirt_6', 'Belt_3', 'Lining_3',
           'Skin_3', 'Skin_8', 'Tights_3', 'Sleeves_3', 'Sleeves_5', 'Complexion_0'}

def geometry(obj, names, rear=False):
    mesh = obj.data
    slots = {i for i, mat in enumerate(mesh.materials) if mat and mat.name in names}
    if not slots:
        return None
    if any(abs(x) > 1e-6 for row in (obj.matrix_world - __import__('mathutils').Matrix.Identity(4)) for x in row):
        raise RuntimeError('Expected identity mesh transforms')
    n = len(mesh.polygons)
    mats = np.empty(n, np.int32); sizes = np.empty(n, np.int32); starts = np.empty(n, np.int32)
    centers = np.empty(n * 3, np.float32)
    mesh.polygons.foreach_get('material_index', mats)
    mesh.polygons.foreach_get('loop_total', sizes)
    mesh.polygons.foreach_get('loop_start', starts)
    mesh.polygons.foreach_get('center', centers)
    centers = centers.reshape(-1, 3)
    mask = np.isin(mats, list(slots)) & (centers[:, 2] > .65) & (centers[:, 2] < 1.4)
    if rear:
        mask &= centers[:, 1] > .03
    ids = np.flatnonzero(mask)
    if not len(ids):
        return None
    loops = np.empty(len(mesh.loops), np.int32)
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.loops.foreach_get('vertex_index', loops)
    mesh.vertices.foreach_get('co', co)
    faces = []
    for i in ids:
        face = loops[starts[i]:starts[i] + sizes[i]]
        faces.extend((int(face[0]), int(face[k]), int(face[k + 1])) for k in range(1, len(face) - 1))
    return co.reshape(-1, 3), np.asarray(faces, np.int32)

points = []; triangles = []
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    data = geometry(obj, targets)
    if data is None:
        continue
    co, faces = data
    used, inverse = np.unique(faces, return_inverse=True)
    base = len(points)
    points.extend(co[used].tolist())
    triangles.extend((inverse.reshape(-1, 3) + base).tolist())
target = BVHTree.FromPolygons(points, triangles, all_triangles=True)
seeds = []; crossings = 0
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    data = geometry(obj, {'Hair_4', 'Hair_7'}, rear=True)
    if data is None:
        continue
    co, faces = data
    for start in range(0, len(faces), 20000):
        chunk = faces[start:start + 20000]
        used, inverse = np.unique(chunk, return_inverse=True)
        tree = BVHTree.FromPolygons(co[used].tolist(), inverse.reshape(-1, 3).tolist(), all_triangles=True)
        hits = tree.overlap(target)
        crossings += len(hits)
        if not hits:
            continue
        for i in np.unique(chunk[[a for a, _ in hits]]):
            p = co[i]
            hit, _, _, _ = target.ray_cast(Vector((float(p[0]), 2., float(p[2]))), Vector((0, -1, 0)), 4.)
            if hit is None:
                continue
            shift = hit.y + .004 - float(p[1])
            if 0 < shift < .06:
                seeds.append((*p.tolist(), shift))
if not seeds:
    raise SystemExit('No usable clearance constraints')
seeds = np.asarray(seeds, np.float64)
# Keep the largest constraint in each 12 mm cell.
cells = np.floor(seeds[:, :3] / .012).astype(np.int64)
_, inverse = np.unique(cells, axis=0, return_inverse=True)
order = np.argsort(seeds[:, 3])
chosen = np.full(int(inverse.max()) + 1, -1, np.int64)
chosen[inverse[order]] = order
seeds = seeds[chosen]
print('CORE_CLEARANCE_PLAN', json.dumps({'crossings': crossings, 'seeds': len(seeds),
      'maximum_constraint_m': float(seeds[:, 3].max()), 'output': str(args.output)}), flush=True)
if not args.execute:
    raise SystemExit(0)

counts = {}; maximum = 0.
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i for i, mat in enumerate(mesh.materials) if mat and mat.name in {'Hair_4', 'Hair_7'}}
    if not slots:
        continue
    n = len(mesh.polygons)
    mats = np.empty(n, np.int32); sizes = np.empty(n, np.int32)
    mesh.polygons.foreach_get('material_index', mats); mesh.polygons.foreach_get('loop_total', sizes)
    loops = np.empty(len(mesh.loops), np.int32); mesh.loops.foreach_get('vertex_index', loops)
    ids = np.unique(loops[np.repeat(np.isin(mats, list(slots)), sizes)])
    co = np.empty(len(mesh.vertices) * 3, np.float32); mesh.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    ids = ids[(co[ids, 1] > .03) & (co[ids, 2] < 1.46)]
    shifts = np.zeros(len(ids), np.float32)
    sigma = np.array((.035, .045, .035))
    for start in range(0, len(ids), 1024):
        p = co[ids[start:start + 1024]].astype(np.float64)
        delta = (p[:, None, :] - seeds[None, :, :3]) / sigma
        shifts[start:start + len(p)] = np.max(1.15 * seeds[None, :, 3] *
            np.exp(-.5 * np.sum(delta * delta, axis=2)), axis=1)
    # Fade corrections near the fixed scalp and front boundary. A hard
    # selection edge can create a visible line across a continuous strand.
    t = np.clip((co[ids, 1] - .03) / .06, 0, 1)
    shifts *= t * t * (3 - 2 * t)
    t = np.clip((co[ids, 2] - 1.36) / .10, 0, 1)
    shifts *= 1 - t * t * (3 - 2 * t)
    if mesh.shape_keys:
        for key in mesh.shape_keys.key_blocks:
            coords = np.empty(len(mesh.vertices) * 3, np.float32)
            key.data.foreach_get('co', coords)
            coords = coords.reshape(-1, 3); coords[ids, 1] += shifts
            key.data.foreach_set('co', coords.ravel())
    co[ids, 1] += shifts
    mesh.vertices.foreach_set('co', co.ravel()); mesh.update()
    counts[obj.name] = int(np.count_nonzero(shifts > 1e-6))
    maximum = max(maximum, float(shifts.max(initial=0)))
args.output.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str((args.output / 'Iris-Production-V34.blend').resolve()),
                           compress=True, relative_remap=False)
(args.output / 'core-clearance-report.json').write_text(json.dumps({
    'initial_crossings': crossings, 'seeds': len(seeds), 'maximum_shift_m': maximum,
    'vertices_above_1um': counts, 'method': 'rear surface ray constraints with Gaussian falloff'
}, indent=2), encoding='utf-8')
