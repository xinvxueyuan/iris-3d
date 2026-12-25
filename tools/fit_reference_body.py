"""Retarget the CC0 MakeHuman body surface to Iris proportions for review."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
import bpy
import numpy as np

p=argparse.ArgumentParser()
for n in ('reference','body','output'): p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.reference.is_file() or not a.body.is_file() or a.output.exists(): raise SystemExit('Invalid paths')
v=[]; uv=[]; groups=defaultdict(set); faces=[]; fuv=[]; group=''
for line in a.reference.open(encoding='utf-8'):
    s=line.split()
    if not s: continue
    if s[0]=='v': v.append((float(s[1]),-float(s[3]),float(s[2])))
    elif s[0]=='vt': uv.append((float(s[1]),float(s[2])))
    elif s[0]=='g': group=s[1]
    elif s[0]=='f':
        ids=[int(q.split('/')[0])-1 for q in s[1:]]; groups[group].update(ids)
        if group=='body':
            tex=[int(q.split('/')[1])-1 for q in s[1:]]
            faces.append(ids); fuv.append(tex)
v=np.array(v); uv=np.array(uv)
def joint(n): return v[list(groups['joint-'+n])].mean(0)
with np.load(a.body,allow_pickle=False) as d: original={k:d[k] for k in d.files}
heads=dict(zip(original['joint_names'],original['joint_heads'].astype(float)))
segments=[(np.array((0,0,.91)),heads['Neck'],joint('pelvis'),joint('neck'),.080)]
for side,tag in [('L','l'),('R','r')]:
    for ta,tb,sa,sb,scale in [
        ('UpperArm','LowerArm','shoulder','elbow',.085),
        ('LowerArm','Hand','elbow','hand',.085),
        ('UpperLeg','LowerLeg','upper-leg','knee',.085),
        ('LowerLeg','Foot','knee','ankle',.085)]:
        segments.append((heads[ta+'.'+side],heads[tb+'.'+side],joint(tag+'-'+sa),joint(tag+'-'+sb),scale))
def basis(axis):
    axis=axis/np.linalg.norm(axis)
    front=np.array((0.,-1.,0.)); front-=axis*np.dot(front,axis); front/=np.linalg.norm(front)
    return np.column_stack((front,np.cross(axis,front),axis))
fields=[]; distances=[]
for t0,t1,s0,s1,scale in segments:
    axis=s1-s0; length=np.linalg.norm(axis)
    t=np.clip((v-s0)@axis/(length*length),0,1)
    center=s0+t[:,None]*axis; radial=v-center
    dist=np.linalg.norm(radial,axis=1)
    mapped=t0+t[:,None]*(t1-t0)+(radial@basis(axis))@basis(t1-t0).T*scale
    fields.append(mapped); distances.append(dist)
distances=np.array(distances); fields=np.array(fields)
# Smooth inverse-distance blending in source space preserves continuous joints.
weights=1/np.maximum(distances,.15)**6
weights/=weights.sum(0)
out=np.einsum('sv,svd->vd',weights,fields)
def smooth(l,h,x):
    t=np.clip((x-l)/(h-l),0,1);return t*t*(3-2*t)
# Extend the upper neck into the Iris head; remove the reference head below.
neck_height=joint('neck')[2]
central=(1-smooth(1.3,2.0,abs(v[:,0])))
out[:,2] += .045*smooth(neck_height-.45,neck_height+.35,v[:,2])*central
# Reduce the reference chest projection to fit the established stylized silhouette.
chest=np.exp(-.5*((out[:,2]-1.235)/.065)**2)*np.exp(-.5*(out[:,0]/.085)**2)
out[:,1] += .25*np.maximum(0,-out[:,1]-.035)*chest
# Keep the original Iris face and hands. Cut the reference at neck and wrists.
keep=np.ones(len(v),bool)
keep &= ~((v[:,2]>joint('neck')[2]+.35)&(abs(v[:,0])<1.8))
for tag in ('l','r'):
    elbow,hand=joint(tag+'-elbow'),joint(tag+'-hand')
    axis=hand-elbow; axis/=np.linalg.norm(axis)
    keep &= ~(((v-hand)@axis>-.10)&(np.linalg.norm(v-hand,axis=1)<2.5))
selected=[i for i,f in enumerate(faces) if all(keep[f])]
used=sorted({j for i in selected for j in faces[i]}); remap={old:i for i,old in enumerate(used)}
out=out[used]; polys=[[remap[j] for j in faces[i]] for i in selected]
counts=np.array([len(f) for f in polys],np.int32)
loops=np.array([j for f in polys for j in f],np.int32)
loop_uv=np.array([uv[j] for i in selected for j in fuv[i]],np.float32)
tri=[]; tri_uv=[]
for f,fi in zip(polys,selected):
    for j in range(1,len(f)-1):
        tri.append((f[0],f[j],f[j+1]));tri_uv.append(uv[[fuv[fi][k] for k in (0,j,j+1)]])
tri=np.array(tri,np.int32); tri_uv=np.array(tri_uv,np.float32)
v0,v1,v2=(out[tri[:,j]] for j in range(3)); fn=np.cross(v1-v0,v2-v0)
norm=np.zeros_like(out)
for j in range(3): np.add.at(norm,tri[:,j],fn)
norm/=np.maximum(np.linalg.norm(norm,axis=1)[:,None],1e-15)
# Initialize weights from the closest original body vertices.
from mathutils.kdtree import KDTree
old=original['vertices']; kd=KDTree(len(old))
for i,q in enumerate(old): kd.insert(q,i)
kd.balance()
nearest=np.array([kd.find(q)[1] for q in out])
report={'reference_vertices':len(v),'body_vertices':len(out),'polygons':len(polys),
        'limitations':'Reference topology retargeted by skeletal sections; boundaries require review.'}
print('REFERENCE_BODY',json.dumps(report),flush=True)
if a.execute:
    a.output.mkdir(parents=True)
    with (a.output/'body.npz').open('xb') as f:
        np.savez_compressed(f,vertices=out.astype(np.float32),normals=norm.astype(np.float32),
            triangles=tri,triangle_uv=tri_uv,polygon_counts=counts,loop_vertices=loops,loop_uv=loop_uv,
            joint_ids=original['joint_ids'][nearest],joint_weights=original['joint_weights'][nearest],
            joint_names=original['joint_names'],joint_heads=original['joint_heads'])
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
