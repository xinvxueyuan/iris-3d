"""Create matching PMX candidates with a smooth rear-hair clearance field.

Run in Blender. The default mode measures the field without writing files.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import sys

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

parser=argparse.ArgumentParser()
for name in ('standard','physics','parser','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(p.is_file() for p in (args.standard,args.physics,args.parser)) or args.output.exists():
    raise SystemExit('Missing input or output exists')
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.physics)); standard=pmx.load(str(args.standard))
if model.faces!=standard.faces or any(a.co!=b.co for a,b in zip(model.vertices,standard.vertices)):
    raise SystemExit('Standard and physics geometry differs')
hair=[]; targets=[]; offset=0
for mat in model.materials:
    count=mat.vertex_count//3
    faces=model.faces[offset:offset+count]
    if mat.name_e in ('Hair_4','Hair_7'): hair.extend(faces)
    if mat.name_e in ('Complexion_0','Skin_3','Skin_8','Blouse_3','Sleeves_5','Sleeves_3',
                      'Skirt_6','Skirt_3','Belt_3','Lining_3','Tights_3'): targets.extend(faces)
    offset+=count
coords=[Vector(v.co) for v in model.vertices]
tree=BVHTree.FromPolygons(coords,targets,all_triangles=True)
ids=sorted({i for f in hair for i in f})
seeds={}
for i in ids:
    p=coords[i]
    if p.y>=13.4 or p.z<.7: continue
    hit,_,_,_=tree.ray_cast(Vector((p.x,p.y,20)),Vector((0,0,-1)),40)
    if hit and hit.z+.08>p.z:
        seeds[tuple(round(v,6) for v in p)]=hit.z+.08-p.z
seed_array=np.array([(*p,d) for p,d in seeds.items()],np.float64)
if not len(seed_array): raise SystemExit('No rear-hair clearance constraints')
sigma=np.array((.9,.9,.8))
def field(points):
    result=np.zeros(len(points),np.float64)
    for start in range(0,len(points),2048):
        p=points[start:start+2048]
        d=(p[:,None,:]-seed_array[None,:,:3])/sigma
        val=np.max(seed_array[None,:,3]*np.exp(-.5*np.sum(d*d,axis=2)),axis=1)
        t=np.clip((p[:,2]-.3)/.4,0,1); side=t*t*(3-2*t)
        t=np.clip((p[:,1]-13.4)/.4,0,1); top=1-t*t*(3-2*t)
        result[start:start+len(p)]=val*side*top
    return result
points=np.array([coords[i] for i in ids],np.float64)
shift=field(points)
print('HAIR_CLEARANCE_PLAN',json.dumps({'seeds':len(seeds),'hair_vertices':len(ids),
    'moved_above_001':int(np.sum(shift>.001)),'max_shift_pmx_units':float(shift.max()),
    'sigma_pmx_units':sigma.tolist(),'output':str(args.output)}))
if not args.execute: raise SystemExit(0)
eps=.0001
gradient=np.column_stack([(field(points+np.eye(3)[k]*eps)-field(points-np.eye(3)[k]*eps))/(2*eps)
                          for k in range(3)])
if np.min(1+gradient[:,2])<.2: raise SystemExit('Field would fold geometry')
for i,p,d,g in zip(ids,points,shift,gradient):
    if d<1e-7: continue
    nx,ny,nz=model.vertices[i].normal
    normal=Vector((nx-g[0]*nz/(1+g[2]),ny-g[1]*nz/(1+g[2]),nz/(1+g[2])))
    if normal.length_squared: normal.normalize()
    for m in (model,standard):
        m.vertices[i].co=(p[0],p[1],p[2]+d)
        m.vertices[i].normal=tuple(normal)
for m in (model,standard):
    for tex in m.textures: tex.path='tex/'+Path(tex.path.replace('\\','/')).name
    m.comment_e='Iris rear hair clearance candidate'
args.output.mkdir(parents=True)
for kind,m,source in (('standard',standard,args.standard),('physics',model,args.physics)):
    dest=args.output/kind; dest.mkdir()
    shutil.copytree(source.parent/'tex',dest/'tex')
    pmx.save(str(dest/'Iris-V34.pmx'),m)
(args.output/'clearance-field.json').write_text(json.dumps(
    {'coordinates':'PMX X, height, depth','sigma':sigma.tolist(),'seeds':seed_array.tolist()},indent=2),encoding='utf-8')
