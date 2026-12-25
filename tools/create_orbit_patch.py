"""Plan a bounded, seam-aware smoothing pass above the V68 eye sockets."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'pipeline'))
from scalp_normals import complexion_normals

p = argparse.ArgumentParser()
p.add_argument('--head', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
if not a.head.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
with np.load(a.head, allow_pickle=False) as d:
    points = d['vertices'].astype(np.float64)
    faces = d['triangles'][d['materials'] == 0]

unique, inverse = np.unique(points.round(6), axis=0, return_inverse=True)
inverse = inverse.reshape(-1)
triangles = inverse[faces]
edges = np.concatenate([triangles[:, [0,1]], triangles[:, [1,2]], triangles[:, [2,0]]])
edges = np.unique(np.sort(edges, axis=1), axis=0)
edges = edges[edges[:,0] != edges[:,1]]
ea, eb = edges.T
weight = 1/np.maximum(np.linalg.norm(unique[ea]-unique[eb], axis=1), .00015)
degree = np.zeros(len(unique))
np.add.at(degree, ea, weight)
np.add.at(degree, eb, weight)
def smooth(lo, hi, x):
    t = np.clip((x-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)
x, y, z = unique.T
gate = smooth(1.470, 1.481, z)*(1-smooth(1.499, 1.514, z))
gate *= 1-smooth(-.080, -.060, y)
gate *= smooth(.008, .019, abs(x))*(1-smooth(.075, .090, abs(x)))
q = unique[triangles]
reference = np.cross(q[:,1]-q[:,0], q[:,2]-q[:,0])
area2 = np.sum(reference*reference, axis=1)
result = unique.copy()
for _ in range(45):
    summed = np.zeros_like(result)
    np.add.at(summed, ea, result[eb]*weight[:,None])
    np.add.at(summed, eb, result[ea]*weight[:,None])
    trial = result + .45*gate[:,None]*(summed/np.maximum(degree[:,None],1e-15)-result)
    delta = trial-unique
    length = np.linalg.norm(delta, axis=1)
    delta *= np.minimum(1., .003/np.maximum(length,1e-15))[:,None]
    for _ in range(12):
        r = (unique+delta)[triangles]
        current = np.cross(r[:,1]-r[:,0], r[:,2]-r[:,0])
        oriented = np.sum(current*reference, axis=1)
        lengths = np.linalg.norm(current,axis=1)*np.sqrt(area2)
        bad = (area2>1e-20) & ((oriented<.2*area2) |
              ((lengths>1e-14) & (oriented<np.cos(np.deg2rad(30))*lengths)))
        if not bad.any():
            break
        delta[np.unique(triangles[bad])] *= .5
    result = unique+delta
delta = (result-unique)[inverse]
before, valid = complexion_normals(points, faces.tolist())
after, valid2 = complexion_normals(points+delta, faces.tolist())
nd = (after-before)*((valid & valid2)[:,None])
used = np.zeros(len(points), bool)
used[np.unique(faces)] = True
delta[~used] = 0
nd[~used] = 0
changed = used & ((np.linalg.norm(delta,axis=1)>1e-8) | (np.linalg.norm(nd,axis=1)>1e-6))
q, r = points[faces], (points+delta)[faces]
n = np.cross(q[:,1]-q[:,0], q[:,2]-q[:,0])
nn = np.cross(r[:,1]-r[:,0], r[:,2]-r[:,0])
inverted = int(np.sum(np.sum(n*nn,axis=1)<0))
report = {'source_sha256': hashlib.sha256(a.head.read_bytes()).hexdigest(),
          'changed_vertices': int(changed.sum()), 'inverted_triangles': inverted,
          'max_displacement_m': float(np.linalg.norm(delta,axis=1).max())}
print('ORBIT_PATCH', json.dumps(report))
if inverted:
    raise SystemExit(1)
if a.execute:
    with a.output.open('xb') as f:
        np.savez_compressed(f, positions=points[changed].astype('f4'),
                            delta=delta[changed].astype('f4'),
                            normal_delta=nd[changed].astype('f4'), report=json.dumps(report))
