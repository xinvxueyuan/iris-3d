"""Evaluate UV-safe edge flips on the smoothed scalp without writing a model."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from scalp_smoothing import smooth_scalp
from scalp_retriangulate import improve_scalp

p=argparse.ArgumentParser()
p.add_argument('--head',type=Path,required=True)
a=p.parse_args()
with np.load(a.head,allow_pickle=False) as d:
    points=d['vertices'].astype(float);mask=d['materials']==0
    faces=d['triangles'][mask];uv=d['triangle_uv'][mask]
points+=smooth_scalp(points,faces.tolist())
def metrics(f):
    from collections import defaultdict
    q=points[f];n=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
    area=np.linalg.norm(n,axis=1);n/=np.maximum(area[:,None],1e-20)
    e=defaultdict(list)
    for i,t in enumerate(f):
        for x,y in zip(t,np.roll(t,-1)):e[tuple(sorted((x,y)))].append(i)
    angles=[np.degrees(np.arccos(np.clip(n[v[0]]@n[v[1]],-1,1)))
            for (x,y),v in e.items() if len(v)==2 and 1.49<=(points[x,2]+points[y,2])/2<=1.515]
    return {'p95_max_deg':np.quantile(angles,[.95,1]).tolist(),
            'over_30_deg':int(np.sum(np.array(angles)>30)),'degenerate':int((area<1e-12).sum())}
new,new_uv,count=improve_scalp(points,faces,uv)
print('RETRIANGULATION',json.dumps({'flips':count,'before':metrics(faces),'after':metrics(new)}))
