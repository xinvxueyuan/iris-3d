"""Experimental nearest-shell body fitting.

The V40 candidate uses the smoother profile and leg-section tools instead.
Nearest-shell corrections produced visible dents near the pelvis and feet.
Inspect generated candidates before using them in a model.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

parser = argparse.ArgumentParser()
for name in ('source', 'body', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--clearance', type=float, default=.003)
parser.add_argument('--max-inset', type=float, default=.008)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or not args.body.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not .001 <= args.clearance <= .008:
    raise SystemExit('Clearance must be between 1 and 8 mm')
if not .001 <= args.max_inset <= .02:
    raise SystemExit('Maximum inset must be between 1 and 20 mm')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
rig = bpy.data.objects['Iris']
heads = {b.name: np.array(rig.matrix_world @ b.head_local) for b in rig.data.bones}
with np.load(args.body, allow_pickle=False) as data:
    arrays = {name: data[name] for name in data.files}
original = arrays['vertices'].astype(np.float64)
names = {'blouse': ['Module_Hoodie_Blouse'],
         'sleeves': ['Module_Sleeves_Sleeves','Module_Sleeves_Sleeves.001'],
         'tights': ['Module_Tights_Tights'], 'shoes': ['Module_Shoes_Shoes']}
trees = {}
for group, objects in names.items():
    points = []; faces = []
    for name in objects:
        obj = bpy.data.objects[name]; obj.data.calc_loop_triangles(); start = len(points)
        points.extend((obj.matrix_world @ v.co)[:] for v in obj.data.vertices)
        faces.extend(tuple(start+i for i in t.vertices) for t in obj.data.loop_triangles)
    trees[group] = BVHTree.FromPolygons(points, faces, all_triangles=True)
normals = arrays['normals'].astype(np.float64)
target = np.zeros_like(original); reductions = {}
for i, p in enumerate(original):
    x,y,z = p; side = 'L' if x >= 0 else 'R'
    if z > 1.335:
        continue
    if z < .14:
        center = np.array((heads['Foot.'+side][0], np.clip(y,-.12,0), z))
        groups = ['shoes','tights'] if z >= .06 else ['shoes']; region = 'foot'
    elif z < .925:
        hip,knee,ankle = (heads[n+'.'+side] for n in ('UpperLeg','LowerLeg','Foot'))
        cx = np.interp(z,[ankle[2],knee[2],hip[2]],[ankle[0],knee[0],hip[0]])
        cy = np.interp(z,[ankle[2],knee[2],hip[2]],[ankle[1],knee[1],hip[1]])
        blend = np.clip((.92-z)/.06,0,1)
        center = np.array((cx*blend,cy*blend,z)); groups = ['tights']; region = 'leg'
    else:
        start,end = heads['UpperArm.'+side],heads['Hand.'+side]
        axis = end-start; length = np.linalg.norm(axis); axis /= length
        arm_center = start + axis*np.clip(np.dot(p-start,axis),0,length)
        blend = np.clip((abs(x)-.10)/.07,0,1) if z > .97 else 0.
        center = (1-blend)*np.array((0.,0.,z)) + blend*arm_center
        groups = ['blouse','sleeves'] if abs(x) > .085 and z > .97 else ['blouse']
        region = 'arm' if blend > .5 else 'torso'
    choices = []
    for group in groups:
        for hit, normal, _, distance in trees[group].find_nearest_range(p, .025):
            n = np.array(normal); h = np.array(hit)
            # Match outward-facing shell surfaces to the candidate surface.
            if np.dot(n, h-center) <= .0001 or np.dot(n, normals[i]) < .25:
                continue
            choices.append((distance, h, n))
    if not choices:
        continue
    _, hit, normal = min(choices, key=lambda item: item[0])
    depth = max(0., float(np.dot(p-hit,normal)) + args.clearance)
    target[i] = -normal * min(depth,args.max_inset)
    reductions.setdefault(region, []).append(depth)

# Regularize the correction over adjacent vertices to avoid isolated dents.
counts, loops = arrays['polygon_counts'], arrays['loop_vertices']
edges = set(); offset = 0
for count in counts:
    face = loops[offset:offset+count]; offset += count
    edges.update(tuple(sorted((int(a),int(b)))) for a,b in zip(face,np.roll(face,-1)))
edges = np.array(sorted(edges), np.int32)
delta = target.copy()
for _ in range(8):
    summed = np.zeros_like(delta); degree = np.zeros(len(delta))
    for a,b in (edges.T, edges[:,::-1].T):
        np.add.at(summed, a, delta[b]); np.add.at(degree, a, 1)
    delta = .35*target + .25*delta + .40*summed/np.maximum(degree[:,None],1)
length = np.linalg.norm(delta, axis=1)
fitted = original + delta * np.minimum(1., args.max_inset/np.maximum(length, 1e-12))[:,None]

mesh = bpy.data.meshes.new('Fitted body')
faces = []; offset = 0
for count in counts:
    faces.append(tuple(int(i) for i in loops[offset:offset+count])); offset += count
mesh.from_pydata(fitted.tolist(), [], faces); mesh.update()
normals = np.array([v.normal[:] for v in mesh.vertices], np.float32)
tri = arrays['triangles']; q = arrays['triangle_uv'].astype(np.float64); p = fitted[tri]
du = np.transpose(q[:,1:]-q[:,:1], (0,2,1)); dp = np.transpose(p[:,1:]-p[:,:1], (0,2,1))
valid = abs(np.linalg.det(du)) > 1e-12
sv = np.linalg.svd(dp[valid] @ np.linalg.inv(du[valid]), compute_uv=False)
ratio = sv[:,0] / np.maximum(sv[:,1], 1e-12)
delta = np.linalg.norm(fitted-original, axis=1)
report = {'clearance_m': args.clearance, 'max_inset_m': args.max_inset,
          'vertices_moved': int((delta > 1e-5).sum()),
          'displacement_m_p50_p95_p99_max': np.quantile(delta,[.5,.95,.99,1]).tolist(),
          'largest_displacements': [{'source': original[i].tolist(), 'fitted': fitted[i].tolist(),
                                     'distance_m': float(delta[i])} for i in np.argsort(delta)[-10:][::-1]],
          'requested_inset_m_p95_max_by_region':
              {k: np.quantile(v,[.95,1]).tolist() for k,v in reductions.items()},
          'uv_anisotropy_p50_p95_p99': np.quantile(ratio,[.5,.95,.99]).tolist(),
          'limitations': 'Nearest aligned shell surfaces and smoothed corrections approximate fit. Check intersections and poses separately.'}
print('BODY_FIT_PLAN', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    arrays['vertices'] = fitted.astype(np.float32); arrays['normals'] = normals
    with (args.output/'body.npz').open('xb') as stream:
        np.savez_compressed(stream, **arrays)
    (args.output/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
