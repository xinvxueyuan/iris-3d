"""Evaluate experimental eyelid corrections for hairless facial expression keys.

The front-ray method can increase crossings with the eye shell. Its output
is a diagnostic proposal and requires visual review before any application.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

p=argparse.ArgumentParser()
for n in ('source','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
p.add_argument('--iris-only',action='store_true')
p.add_argument('--max-shift',type=float,default=.004)
p.add_argument('--spread',type=int,default=40)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or a.output.exists():raise SystemExit('Invalid paths')
if not 0<a.max_shift<=.01 or not 0<=a.spread<=100:raise SystemExit('Invalid correction limits')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
obj=bpy.data.objects['Module_Face_Expressions'];mesh=obj.data
keys=mesh.shape_keys.key_blocks;mesh.calc_loop_triangles()
groups={}
for t in mesh.loop_triangles:
    name=mesh.materials[t.material_index].name
    groups.setdefault(name,[]).append(t.vertices[:])
groups={k:np.array(v,np.int32) for k,v in groups.items()}
required=('Complexion_0','Face_3','Iris_1','Eyes_3')
if not all(n in groups for n in required):raise SystemExit('Missing material')
def tree(co,faces):
    return BVHTree.FromPolygons(co.tolist(),faces.tolist(),all_triangles=True)
def crossings(co):
    iris=tree(co,groups['Iris_1']);eye=tree(co,groups['Eyes_3'])
    skin=tree(co,groups['Complexion_0']);lashes=tree(co,groups['Face_3'])
    return {'skin_iris':len(skin.overlap(iris)),'skin_eye':len(skin.overlap(eye)),
            'lashes_iris':len(lashes.overlap(iris))}
def smooth(lo,hi,x):
    t=np.clip((x-lo)/(hi-lo),0,1);return t*t*(3-2*t)
skin_ids=np.unique(groups['Complexion_0'])
lash_ids=np.unique(groups['Face_3'])
ids=np.unique(np.concatenate((skin_ids,lash_ids)))
poses=('Blink','Wink_L','Wink_R','Half_lids')
if not all(n in keys for n in poses):raise SystemExit('Missing expression')
basis=np.array([v.co[:] for v in keys[0].data],np.float32)
# Build a welded graph separately for skin and lash surfaces.
inverse=np.full(len(basis),-1,np.int32);unique={};representatives=[]
for material in ('Complexion_0','Face_3'):
    for i in np.unique(groups[material]):
        key=(material,*basis[i].round(6))
        if key not in unique:unique[key]=len(representatives);representatives.append(i)
        inverse[i]=unique[key]
edges=set()
for material in ('Complexion_0','Face_3'):
    for f in inverse[groups[material]]:
        edges.update(tuple(sorted((int(x),int(y)))) for x,y in zip(f,np.roll(f,-1)) if x!=y)
edges=np.array(sorted(edges),np.int32);ea,eb=edges.T
rp=basis[representatives]
ew=1/np.maximum(np.linalg.norm(rp[ea]-rp[eb],axis=1),.0002)
degree=np.zeros(len(rp));np.add.at(degree,ea,ew);np.add.at(degree,eb,ew)
corrections=[];report={}
for name in poses:
    co=np.array([v.co[:] for v in keys[name].data],np.float64)
    eye=tree(co,groups['Iris_1'] if a.iris_only else np.concatenate((groups['Iris_1'],groups['Eyes_3'])))
    delta=np.zeros_like(co)
    for i in ids:
        x,y,z=co[i]
        if not 1.421<z<1.483 or y>-.07:continue
        if name=='Wink_L' and x<0 or name=='Wink_R' and x>0:continue
        hit,_,_,_=eye.ray_cast((x,-.4,z),(0,1,0),.5)
        if hit is None:continue
        depth=y-hit.y+.00035
        if depth<=0 or depth>.014:continue
        # Taper corrections near the back of the eye shell.
        weight=1-smooth(.007,.014,depth)
        delta[i,1]=-min(a.max_shift,depth)*weight
    # Share corrections across coincident UV seam vertices.
    coincident={}
    for i in ids:coincident.setdefault(tuple(co[i].round(6)),[]).append(i)
    for indices in coincident.values():
        value=delta[indices,1].min()
        delta[indices,1]=value
    # Spread the constraint over neighboring surface vertices so the eye
    # silhouette does not introduce a hard displacement boundary.
    target=np.zeros(len(rp))
    np.maximum.at(target,inverse[ids],-delta[ids,1])
    amount=target.copy()
    for _ in range(a.spread):
        summed=np.zeros(len(rp))
        np.add.at(summed,ea,amount[eb]*ew);np.add.at(summed,eb,amount[ea]*ew)
        amount=np.maximum(target,.98*summed/np.maximum(degree,1e-15))
    delta[ids,1]=-amount[inverse[ids]]
    before=crossings(co);after=crossings(co+delta)
    report[name]={'before':before,'after':after,'moved_vertices':int((delta[:,1]!=0).sum()),
                  'max_displacement_m':float(abs(delta).max())}
    corrections.append(delta.astype(np.float32))
result={'poses':report,'limitations':'Front-ray clearance can change eyelid contact. Review intermediate poses and shading.'}
print('EYELID_PLAN',json.dumps(result),flush=True)
if a.execute:
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('xb') as f:
        np.savez_compressed(f,basis=basis,poses=np.array(poses),delta=np.array(corrections),
                            report=json.dumps(result))
