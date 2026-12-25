"""Measure scalp seam dihedrals before and after bounded smoothing."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from scalp_smoothing import smooth_scalp

p=argparse.ArgumentParser()
p.add_argument('--head',type=Path,required=True)
a=p.parse_args()
with np.load(a.head,allow_pickle=False) as d:
    points=d['vertices'];faces=d['triangles'][d['materials']==0]
delta=smooth_scalp(points,faces.tolist())
baseline_q=points[faces]
edges=defaultdict(list)
for i,t in enumerate(baseline_q):
    v=[tuple(x.round(6)) for x in t]
    for a,b in zip(v,v[1:]+v[:1]):
        if a!=b:edges[tuple(sorted((a,b)))].append(i)
def measure(points):
    q=points[faces];n=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
    lengths=np.linalg.norm(n,axis=1)
    n/=np.maximum(lengths[:,None],1e-20)
    angles=[]
    for (a,b),adj in edges.items():
        z=(a[2]+b[2])/2
        if 1.49<=z<=1.505 and len(adj)==2 and min(lengths[adj])>1e-12:
            angles.append(np.degrees(np.arccos(np.clip(n[adj[0]]@n[adj[1]],-1,1))))
    return {'edges':len(angles),'dihedral_p50_p95_max_deg':np.quantile(angles,[.5,.95,1]).tolist(),
            'edges_over_30_deg':int(np.sum(np.array(angles)>30)),
            'degenerate_triangles':int((lengths<1e-12).sum())}
report={'baseline':measure(points.copy()),'smoothed':measure(points+delta),
        'max_displacement_m':float(np.linalg.norm(delta,axis=1).max())}
def cross(p):
    q=p[faces]
    return np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
original=cross(points); adjusted=cross(points+delta)
area2=np.sum(original*original,axis=1)
orientation=np.sum(original*adjusted,axis=1)/np.maximum(area2,1e-30)
report['inverted_triangles']=int(np.sum((area2>1e-20)&(orientation<0)))
report['minimum_oriented_area_ratio']=float(orientation[area2>1e-20].min())
print('SCALP_SEAM_AUDIT',json.dumps(report))
if report['inverted_triangles']:raise SystemExit(1)
