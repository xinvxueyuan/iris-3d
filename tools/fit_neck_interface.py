"""Fit the compact head patch to the shared anatomical body surface."""
import argparse
import heapq
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

p = argparse.ArgumentParser()
for name in ('source', 'patch', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
p.add_argument('--match-weights', action='store_true', help='Transfer body skin weights at the neck rim')
p.add_argument('--smooth-contact', action='store_true', help='Make the visible surface tangent at contact')
p.add_argument('--match-contact', action='store_true', help='Also transfer weights at the upper contact surface')
p.add_argument('--seal-rim', action='store_true', help='Keep sampled rim edges inside the body')
p.add_argument('--split-uv', action='store_true', help='Split triangles across the cylindrical UV seam')
p.add_argument('--compact-vertices', action='store_true', help='Remove vertices unused by any triangle')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
with np.load(a.patch, allow_pickle=False) as data:
    patch = {k: data[k] for k in data.files}
if 'neck_interface_version' in patch:
    raise SystemExit('Patch already has a fitted neck')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
body = bpy.data.objects['Module_Body_Anatomy']
if not np.allclose(np.array(body.matrix_world), np.eye(4)):
    raise ValueError('Expected identity body transform')
mesh = body.data
mesh.calc_loop_triangles()
body_points = np.array([v.co[:] for v in mesh.vertices])
body_normals = np.array([v.normal[:] for v in mesh.vertices])
body_faces = np.array([t.vertices[:] for t in mesh.loop_triangles])
surface = BVHTree.FromPolygons(body_points.tolist(), body_faces.tolist(), all_triangles=True)
original_points = patch['vertices'].copy()
points = original_points.copy()
faces = patch['triangles'][patch['slots'] == 2]
edges = np.sort(np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])), axis=1)
edges, count = np.unique(edges, axis=0, return_counts=True)
rim_edges = edges[(count == 1) & (points[edges, 2].mean(axis=1) < 1.36)]
rim = np.unique(rim_edges)
if len(rim) != 124:
    raise ValueError(f'Unexpected neck boundary: {len(rim)}')
adj = [[] for _ in points]
for i, j in edges:
    d = float(np.linalg.norm(points[i]-points[j]))
    adj[i].append((int(j), d))
    adj[j].append((int(i), d))
limit = .05 if a.smooth_contact else .035
distance = np.full(len(points), np.inf)
distance[rim] = 0.
queue = [(0., int(i)) for i in rim]
heapq.heapify(queue)
while queue:
    d, i = heapq.heappop(queue)
    if d != distance[i] or d >= limit:
        continue
    for j, length in adj[i]:
        nd = d+length
        if nd < distance[j] and nd < limit:
            distance[j] = nd
            heapq.heappush(queue, (nd, j))

def smooth(lo, hi, x):
    t = np.clip((x-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)

def nearest(point):
    hit, normal, face, d = surface.find_nearest(point)
    if hit is None:
        raise ValueError('No body surface')
    tri = body_faces[face]
    q = body_points[tri]
    # Interpolate smooth vertex normals at the nearest point.
    mat = np.column_stack((q[1]-q[0], q[2]-q[0]))
    uv = np.linalg.lstsq(mat, np.array(hit)-q[0], rcond=None)[0]
    n = (np.array([1-uv.sum(), *uv])[:, None]*body_normals[tri]).sum(axis=0)
    n /= max(np.linalg.norm(n), 1e-12)
    return np.array(hit), n

active = np.flatnonzero(np.isfinite(distance) & (distance < limit))
for i in active:
    hit, normal = nearest(points[i])
    signed = float(np.dot(points[i]-hit, normal))
    if a.smooth_contact:
        gate = 1-smooth(.018, limit, distance[i])
        # Flatten the signed-distance derivative at the visible crossing.
        flat = signed*abs(signed)/(abs(signed)+.004)
        points[i] += normal*(flat-signed)*gate
        excess = flat+.0012
        excess = .5*(excess+np.sqrt(excess*excess+.0003**2))
        points[i] -= normal*excess*(1-smooth(.003, .012, distance[i]))
    else:
        # Smooth positive part prevents a hard crease at the body surface.
        excess = signed+.0012
        excess = .5*(excess+np.sqrt(excess*excess+.0003**2))
        gate = 1-smooth(0, limit, distance[i])
        points[i] -= normal*excess*gate

if a.seal_rim:
    before_seal = points.copy()
    for _ in range(24):
        corrections = {}
        for i, j in rim_edges:
            for t in np.linspace(0, 1, 9):
                point = (1-t)*points[i]+t*points[j]
                hit, normal, _, _ = surface.find_nearest(point)
                signed = float(np.dot(point-np.array(hit), normal))
                if signed > -.0012:
                    for vertex in (int(i), int(j)):
                        if vertex not in corrections or signed > corrections[vertex][0]:
                            corrections[vertex] = (signed, np.array(normal))
        if not corrections:
            break
        for i, (signed, normal) in corrections.items():
            points[i] -= .9*(signed+.0012)*normal
    # Extend the rim correction smoothly into the adjacent surface.
    delta = points-before_seal
    fixed = delta[rim].copy()
    nearby = np.flatnonzero(np.isfinite(distance) & (distance < .012))
    for _ in range(32):
        previous = delta.copy()
        for i in nearby:
            if distance[i] == 0 or not adj[i]:
                continue
            neighbors, lengths = zip(*adj[i])
            w = 1/np.maximum(lengths, 1e-6)
            delta[i] = np.average(previous[list(neighbors)], axis=0, weights=w)
        delta[distance >= .012] = 0
        delta[rim] = fixed
    points = before_seal+delta
    samples = []
    for i, j in rim_edges:
        for t in np.linspace(0, 1, 17):
            point = (1-t)*points[i]+t*points[j]
            hit, normal, _, _ = surface.find_nearest(point)
            samples.append(float(np.dot(point-np.array(hit), normal)))
    if max(samples) > -.0004:
        raise ValueError(f'Exposed rim edge: {max(samples)}')
    print('NECK_EDGE_SEAL', json.dumps({'samples': len(samples),
          'maximum_signed_mm': max(samples)*1000}), flush=True)

def normals(vertices):
    q = vertices[faces]
    cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
    n = np.zeros_like(vertices)
    for j in range(3):
        np.add.at(n, faces[:, j], cross)
    return n/np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)

old_n, new_n = normals(patch['vertices']), normals(points)
n = patch['normals']+new_n-old_n
for i in active:
    hit, normal = nearest(points[i])
    signed = abs(float(np.dot(points[i]-hit, normal)))
    blend = (1-smooth(0, limit, distance[i]))*(1-smooth(.0005, .004, signed))
    # A neck surface and the underside of the jaw can be close while
    # facing in opposite directions. Do not blend their normals there.
    blend *= smooth(0., .65, float(np.dot(new_n[i], normal)))
    n[i] = (1-blend)*n[i]+blend*normal
    alignment = float(np.dot(n[i], new_n[i]))
    if alignment < .25:
        n[i] += (.25-alignment)*new_n[i]
n /= np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)
signed_rim = []
for i in rim:
    hit, normal = nearest(points[i])
    signed_rim.append(float(np.dot(points[i]-hit, normal)))
if max(signed_rim) > -.0004:
    raise ValueError(f'Neck rim remains exposed: {max(signed_rim)}')

# The body albedo is sRGB 255/223/215 in the neck texture. Fade the face
# texture into that value below the jaw, extending the fade around the nape.
rgb = patch['skin_rgb'].astype(np.float32)
if a.smooth_contact:
    # Match the body's base albedo across the entire face, preserving the
    # existing blush and lip variations without a colored band under the jaw.
    rgb = np.clip(rgb-np.array((0., 21., 24.)), 0, 255)
height, width = rgb.shape[:2]
z = 1.35+.26*(1-(np.arange(height)+.5)/height)
angle = ((np.arange(width)+.5)/width-.5)*2*np.pi
blend = np.maximum(1-smooth(1.36, 1.382, z[:, None]),
                   (1-smooth(1.375, 1.413, z[:, None]))*
                   smooth(.6, 1.4, abs(angle[None, :])))
rgb = rgb*(1-blend[:, :, None])+np.array((255., 223., 215.))*blend[:, :, None]
patch.update(vertices=points, normals=n.astype(np.float32),
             skin_rgb=np.rint(rgb).astype(np.uint8), neck_interface_version=np.array(1))
if a.match_weights:
    group_names = {g.index: g.name for g in body.vertex_groups}
    rig_names = {b.name for b in bpy.data.objects['Iris'].data.bones}
    rows = {}
    discarded = []
    weight_candidates = set(map(int, active))
    if a.match_contact:
        for i in np.unique(faces):
            if 1.32 < points[i, 2] < 1.415 and surface.find_nearest(points[i])[3] < .015:
                weight_candidates.add(int(i))
    for i in sorted(weight_candidates):
        hit, _, face, separation = surface.find_nearest(points[i])
        tri = body_faces[face]
        q = body_points[tri]
        uv = np.linalg.lstsq(np.column_stack((q[1]-q[0], q[2]-q[0])),
                             np.array(hit)-q[0], rcond=None)[0]
        bary = np.maximum([1-uv.sum(), *uv], 0)
        bary /= bary.sum()
        target = {}
        for vertex, share in zip(tri, bary):
            for g in mesh.vertices[int(vertex)].groups:
                name = group_names[g.group]
                if name in rig_names:
                    target[name] = target.get(name, 0.)+share*g.weight
        total = sum(target.values())
        if total <= 0:
            raise ValueError('Unweighted body surface')
        target = {k: v/total for k, v in target.items()}
        blend_weight = 1-smooth(0, limit, distance[i])
        if a.match_contact:
            contact = (1-smooth(.003, .015, separation))*(1-smooth(1.395, 1.415, points[i, 2]))
            blend_weight = max(blend_weight, contact)
        head_weight = float(patch['head_weights'][i])
        row = {k: v*blend_weight for k, v in target.items()}
        row['Head'] = row.get('Head', 0.)+(1-blend_weight)*head_weight
        row['Neck'] = row.get('Neck', 0.)+(1-blend_weight)*(1-head_weight)
        ranked = sorted(((k, v) for k, v in row.items() if v > 1e-7), key=lambda x: -x[1])
        discarded.append(sum(v for _, v in ranked[4:]))
        rows[int(i)] = ranked[:4]
    names = ['Head', 'Neck']+sorted({k for row in rows.values() for k, _ in row}-{'Head', 'Neck'})
    lookup = {name: i for i, name in enumerate(names)}
    ids = np.zeros((len(points), 4), np.int32)
    weights = np.zeros((len(points), 4), np.float32)
    weights[:, 0] = patch['head_weights']
    ids[:, 1] = 1
    weights[:, 1] = 1-weights[:, 0]
    ids[weights == 0] = 0
    for i, row in rows.items():
        ids[i], weights[i] = 0, 0
        total = sum(v for _, v in row)
        for j, (name, value) in enumerate(row):
            ids[i, j], weights[i, j] = lookup[name], value/total
    patch.update(skin_joint_names=np.array(names), skin_joint_ids=ids,
                 skin_joint_weights=weights, neck_interface_version=np.array(2))
    print('NECK_WEIGHTS', json.dumps({'joints': names, 'max_discarded': max(discarded),
          'max_sum_error': float(abs(weights.sum(axis=1)-1).max())}), flush=True)
if a.split_uv:
    tri = patch['triangles'].copy()
    uv = patch['uv'].copy()
    # The original cylindrical V was clipped below the jaw. Give that
    # concealed neck strip a small, continuous interval in the texture.
    z = patch['vertices'][:, 2]
    low = z < 1.36
    uv[low, 1] = .005+np.clip((z[low]-1.332)/.028, 0, 1)*(.01/.26-.005)
    duplicate, extra_uv, mapping = [], [], {}
    for face in np.flatnonzero(patch['slots'] == 2):
        ids = tri[face].copy()
        q = uv[ids].copy()
        if np.ptp(q[:, 0]) > .5:
            q[:, 0] -= np.round(q[:, 0]-q[0, 0])
            if np.ptp(q[:, 0]) > .5:
                radius = np.linalg.norm(patch['vertices'][ids, :2]-[-.0045, -.01], axis=1)
                pole = int(np.argmin(radius))
                other = [j for j in range(3) if j != pole]
                q[other[1], 0] -= np.round(q[other[1], 0]-q[other[0], 0])
                q[pole, 0] = q[other, 0].mean()
        det = np.linalg.det(np.column_stack((q[1]-q[0], q[2]-q[0])))
        if abs(det) < 1e-12:
            xyz = patch['vertices'][ids]
            e1, e2 = xyz[1]-xyz[0], xyz[2]-xyz[0]
            length = np.linalg.norm(e1)
            if length < 1e-10:
                raise ValueError('Degenerate geometric edge')
            x = np.dot(e2, e1)/length
            y = np.sqrt(max(0., np.dot(e2, e2)-x*x))
            if y < 1e-10:
                raise ValueError('Degenerate geometric triangle')
            local = np.array([[0., 0.], [length, 0.], [x, y]])/[.565, .26]
            q = q.mean(axis=0)+local-local.mean(axis=0)
        for corner, (i, coord) in enumerate(zip(ids, q)):
            if np.max(abs(coord-uv[i])) < 1e-7:
                continue
            key = (int(i), *coord.round(7))
            if key not in mapping:
                mapping[key] = len(uv)+len(duplicate)
                duplicate.append(int(i))
                extra_uv.append(coord)
            tri[face, corner] = mapping[key]
    patch['uv'] = uv
    for key in ('vertices', 'normals', 'uv', 'head_weights', 'skin_joint_ids', 'skin_joint_weights'):
        if key in patch:
            extra = np.array(extra_uv, dtype=uv.dtype) if key == 'uv' else patch[key][duplicate].copy()
            patch[key] = np.concatenate((patch[key], extra), axis=0)
    patch['morphs'] = np.concatenate((patch['morphs'], patch['morphs'][:, duplicate]), axis=1)
    patch['triangles'] = tri
    # Make the texture periodic at the back of the head.
    image = patch['skin_rgb'].copy()
    for j in range(8):
        average = np.rint((image[:, j].astype(float)+image[:, -1-j].astype(float))*.5).astype(np.uint8)
        blend = (1-j/8)**2
        for col in (j, -1-j):
            image[:, col] = np.rint((1-blend)*image[:, col]+blend*average).astype(np.uint8)
    patch['skin_rgb'] = image
    print('NECK_UV_SEAM', json.dumps({'split_vertices': len(duplicate)}), flush=True)
if a.compact_vertices:
    used, inverse = np.unique(patch['triangles'], return_inverse=True)
    remap = inverse.reshape(patch['triangles'].shape)
    old_count = len(patch['vertices'])
    for key in ('vertices', 'normals', 'uv', 'head_weights', 'skin_joint_ids', 'skin_joint_weights'):
        if key in patch:
            patch[key] = patch[key][used]
    patch['morphs'] = patch['morphs'][:, used]
    patch['triangles'] = remap.astype(np.int32)
    print('NECK_COMPACT', json.dumps({'removed_vertices': old_count-len(used),
          'used_vertices': len(used)}), flush=True)
print('NECK_FIT', json.dumps({'rim_vertices': len(rim), 'affected_vertices': len(active),
      'max_displacement_mm': float(np.linalg.norm(points-original_points, axis=1).max()*1000),
      'rim_signed_mm': (np.quantile(signed_rim, [0, .5, .95, 1])*1000).tolist()}))
if a.execute:
    with a.output.open('xb') as stream:
        np.savez_compressed(stream, **patch)
