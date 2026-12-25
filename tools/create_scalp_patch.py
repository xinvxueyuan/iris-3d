"""Create a compact position and normal patch for the V68 complexion."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from scalp_smoothing import smooth_scalp
from scalp_normals import complexion_normals

p=argparse.ArgumentParser()
p.add_argument('--head',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not a.head.is_file() or a.output.exists():raise SystemExit('Invalid paths')
with np.load(a.head,allow_pickle=False) as f:
    points=f['vertices'].astype(float);faces=f['triangles'][f['materials']==0]
delta=smooth_scalp(points,faces.tolist())
before,valid=complexion_normals(points,faces.tolist())
after,valid2=complexion_normals(points+delta,faces.tolist())
normal_delta=(after-before)*((valid & valid2)[:,None])
# Other facial materials may share positions, so retain source vertex indices.
used=np.unique(faces);mask=np.zeros(len(points),bool);mask[used]=True
delta[~mask]=0;normal_delta[~mask]=0
changed=mask & ((np.linalg.norm(delta,axis=1)>1e-8)|
                (np.linalg.norm(normal_delta,axis=1)>1e-6))
q=points[faces];r=(points+delta)[faces]
n=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
nn=np.cross(r[:,1]-r[:,0],r[:,2]-r[:,0])
inverted=int(np.sum(np.sum(n*nn,axis=1)<0))
report={'source_sha256':hashlib.sha256(a.head.read_bytes()).hexdigest(),
        'changed_vertices':int(changed.sum()),'inverted_triangles':inverted,
        'max_displacement_m':float(np.linalg.norm(delta,axis=1).max())}
print('SCALP_PATCH',json.dumps(report))
if inverted:raise SystemExit(1)
if a.execute:
    with a.output.open('xb') as f:
        np.savez_compressed(f,positions=points[changed].astype('f4'),
            delta=delta[changed].astype('f4'),normal_delta=normal_delta[changed].astype('f4'),
            report=json.dumps(report))
