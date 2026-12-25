"""Check triangle orientation and deformation changes for a complexion patch."""
import argparse
import json
from pathlib import Path

import numpy as np

p = argparse.ArgumentParser()
p.add_argument('--head', type=Path, required=True)
p.add_argument('--patch', type=Path, required=True)
a = p.parse_args()
with np.load(a.head, allow_pickle=False) as d:
    points, triangles, materials = d['vertices'], d['triangles'], d['materials']
    names, morphs = d['morph_names'], d['morph_delta']
with np.load(a.patch, allow_pickle=False) as d:
    positions, delta = d['positions'], d['delta']
lookup = {tuple(v.round(6)): i for i, v in enumerate(positions)}
shift = np.zeros_like(points)
matched = set()
for i, v in enumerate(points):
    j = lookup.get(tuple(v.round(6)))
    if j is not None:
        shift[i] = delta[j]
        matched.add(j)
if len(matched) != len(positions):
    raise SystemExit('Incomplete source match')
faces = triangles[(materials == 0) & np.any(np.linalg.norm(shift[triangles],axis=2)>1e-8,axis=1)]
def normals(co):
    q = co[faces]
    return np.cross(q[:,1]-q[:,0], q[:,2]-q[:,0])
report = {}
for name, morph in zip(['Basis', *names], [np.zeros_like(points), *morphs]):
    before = normals(points+morph)
    after = normals(points+morph+shift)
    lengths = np.linalg.norm(before,axis=1)*np.linalg.norm(after,axis=1)
    valid = lengths > 1e-14
    cosine = np.sum(before*after,axis=1)/np.maximum(lengths,1e-30)
    angles = np.degrees(np.arccos(np.clip(cosine[valid],-1,1)))
    report[str(name)] = {'reversed': int(np.sum(valid & (cosine<0))),
                         'angle_p95_deg': float(np.quantile(angles,.95)),
                         'angle_max_deg': float(angles.max())}
print('ORBIT_AUDIT', json.dumps({'affected_faces': len(faces), 'poses': report}))
if any(v['reversed'] for v in report.values()):
    raise SystemExit(1)
