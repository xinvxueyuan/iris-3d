"""Smoothly adjust reference torso projection without axial banding."""
import argparse
import json
from pathlib import Path
import numpy as np

p=argparse.ArgumentParser()
for n in ('body','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not a.body.is_file() or a.output.exists():raise SystemExit('Invalid paths')
with np.load(a.body,allow_pickle=False) as d:data={k:d[k] for k in d.files}
v=data['vertices'].astype(float);x,y,z=v.T
def smooth(l,h,q):
    t=np.clip((q-l)/(h-l),0,1);return t*t*(3-2*t)
gate=(1-smooth(.085,.15,abs(x)))*(1-smooth(1.29,1.335,z))*smooth(.93,1.02,z)
front=smooth(.005,.065,-y)
shift=(.031*np.exp(-.5*((z-1.125)/.085)**2)
       +.012*np.exp(-.5*((z-1.225)/.045)**2))*gate*front
out=v.copy();out[:,1]+=shift
tri=data['triangles'];p0,p1,p2=(out[tri[:,i]] for i in range(3))
fn=np.cross(p1-p0,p2-p0);n=np.zeros_like(out)
for i in range(3):np.add.at(n,tri[:,i],fn)
n/=np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-15)
report={'max_displacement_m':float(shift.max()),'method':'Continuous Gaussian torso depth correction'}
print('SILHOUETTE',json.dumps(report))
if a.execute:
    a.output.mkdir(parents=True);data['vertices']=out.astype(np.float32);data['normals']=n.astype(np.float32)
    with (a.output/'body.npz').open('xb') as f:np.savez_compressed(f,**data)
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
