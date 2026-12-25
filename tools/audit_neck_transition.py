"""Measure the head/body interface in horizontal cross sections."""
import argparse
from collections import defaultdict
import hashlib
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
p.add_argument('--compact', action='store_true', help='Report boundaries without horizontal sections')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
with np.load(a.patch, allow_pickle=False) as data:
    head = data['vertices']
    faces = data['triangles'][data['slots'] == 2]
    uv = data['uv'][faces]
du, dv = uv[:, 1]-uv[:, 0], uv[:, 2]-uv[:, 0]
uv_area = du[:, 0]*dv[:, 1]-du[:, 1]*dv[:, 0]
uv_report = {'triangles': len(faces), 'wrap_crossings': int((np.ptp(uv[:, :, 0], axis=1) > .50001).sum()),
             'degenerate': int((abs(uv_area) < 1e-12).sum()), 'minimum_double_area': float(abs(uv_area).min())}

def tree(points, triangles):
    return BVHTree.FromPolygons(points.tolist(), triangles.tolist(), all_triangles=True)

surfaces = {'head': tree(head, faces)}
boundaries = {}
def boundary_loops(points, triangles, reference=None):
    _, welded = np.unique(np.round(points, 6), axis=0, return_inverse=True)
    f = welded[triangles]
    edges = np.sort(np.concatenate((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]])), axis=1)
    unique, counts = np.unique(edges, axis=0, return_counts=True)
    adj = defaultdict(list)
    for i, j in unique[counts == 1]:
        adj[int(i)].append(int(j))
        adj[int(j)].append(int(i))
    coords = np.zeros((int(welded.max())+1, 3))
    coords[welded] = points
    seen, loops = set(), []
    for start in adj:
        if start in seen:
            continue
        stack, ids = [start], []
        seen.add(start)
        while stack:
            i = stack.pop()
            ids.append(i)
            for j in adj[i]:
                if j not in seen:
                    seen.add(j)
                    stack.append(j)
        q = coords[ids]
        if q[:, 2].max() > 1.28 and q[:, 2].min() < 1.43:
            record = {'vertices': len(ids), 'degree_not_two': sum(len(adj[i]) != 2 for i in ids),
                      'bounds_m': [q.min(0).tolist(), q.max(0).tolist()]}
            if reference:
                distances, signed, normal_z = [], [], []
                for point in q:
                    hit, normal, _, distance = reference.find_nearest(point)
                    if hit is None:
                        raise ValueError('Missing nearest reference surface')
                    distances.append(distance)
                    signed.append(float(np.dot(point-np.array(hit), normal)))
                    normal_z.append(float(normal.z))
                record['nearest_reference_m'] = np.quantile(distances, [0, .5, .95, 1]).tolist()
                record['signed_reference_m'] = np.quantile(signed, [0, .5, .95, 1]).tolist()
                record['reference_normal_z'] = np.quantile(normal_z, [0, .5, .95, 1]).tolist()
            loops.append(record)
    return sorted(loops, key=lambda x: -x['vertices'])
boundaries['head'] = boundary_loops(head, faces)
for name in ('Module_Body_Anatomy', 'Module_Body_Skin'):
    obj = bpy.data.objects[name]
    if not np.allclose(np.array(obj.matrix_world), np.eye(4)):
        raise ValueError('Expected identity body transform')
    mesh = obj.data
    mesh.calc_loop_triangles()
    points = np.array([v.co[:] for v in mesh.vertices])
    triangles = np.array([t.vertices[:] for t in mesh.loop_triangles])
    surfaces[name] = tree(points, triangles)
    boundaries[name] = boundary_loops(points, triangles, surfaces['head'])
boundaries['head_to_anatomy'] = boundary_loops(head, faces, surfaces['Module_Body_Anatomy'])
_, first, weld = np.unique(head.round(6), axis=0, return_index=True, return_inverse=True)
welded = weld[faces]
edges = np.sort(np.concatenate((welded[:, [0, 1]], welded[:, [1, 2]], welded[:, [2, 0]])), axis=1)
edges, counts = np.unique(edges, axis=0, return_counts=True)
edges = first[edges]
rim_edges = edges[(counts == 1) & (head[edges, 2].mean(axis=1) < 1.36)]
edge_signed = []
for edge in rim_edges:
    for t in np.linspace(0, 1, 17):
        p = (1-t)*head[edge[0]]+t*head[edge[1]]
        hit, normal, _, _ = surfaces['Module_Body_Anatomy'].find_nearest(p)
        edge_signed.append(float(np.dot(p-np.array(hit), normal)))
rim_edges_report = {'samples': len(edge_signed), 'outside': sum(x > 0 for x in edge_signed),
                    'signed_m': np.quantile(edge_signed, [0, .5, .95, 1]).tolist()}

sections = []
for z in ([] if a.compact else np.linspace(1.32, 1.415, 96)):
    hits = {name: [] for name in surfaces}
    normals = {name: [] for name in surfaces}
    for angle in np.linspace(0, 2*np.pi, 144, endpoint=False):
        d = np.array([np.cos(angle), np.sin(angle), 0.])
        center = np.array([0., -.01, z])
        origin = center + d*.105
        for name, bvh in surfaces.items():
            hit, normal, _, _ = bvh.ray_cast(origin, -d, .105)
            hits[name].append(float(np.dot(np.array(hit)-center, d)) if hit else None)
            normals[name].append(float(np.dot(normal, d)) if hit else None)
    def stats(values):
        values = [v for v in values if v is not None]
        return np.quantile(values, [0, .5, .95, 1]).tolist() if values else None
    anatomy, skin, h = (hits[n] for n in ('Module_Body_Anatomy', 'Module_Body_Skin', 'head'))
    def difference(left, right):
        return [x-y for x, y in zip(left, right) if x is not None and y is not None]
    sections.append({'z_m': float(z), 'hit_counts': {k: sum(v is not None for v in vs)
                     for k, vs in hits.items()},
                     'radius_m': {k: stats(vs) for k, vs in hits.items()},
                     'head_minus_anatomy_m': stats(difference(h, anatomy)),
                     'skin_minus_anatomy_m': stats(difference(skin, anatomy)),
                     'radial_normal_dot': {k: stats(vs) for k, vs in normals.items()}})
report = {'samples_per_section': 144, 'boundaries': boundaries, 'rim_edges': rim_edges_report, 'uv': uv_report,
          'sections': sections}
with a.patch.open('rb') as stream:
    report['patch_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
print('NECK_INTERFACE', len(sections), 'sections', flush=True)
print('NECK_BOUNDARIES', json.dumps(boundaries), flush=True)
print('NECK_RIM_EDGES', json.dumps(rim_edges_report), flush=True)
print('NECK_UV', json.dumps(uv_report), flush=True)
if a.execute:
    with a.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
