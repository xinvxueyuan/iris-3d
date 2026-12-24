"""Read-only intersection audit of the Core crown bake UVs.

Polygons are triangulated as a fan in UV space. Run with Blender Python.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import bpy
import numpy as np

parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
parser.add_argument('--details',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file(): raise SystemExit('Source missing')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
triangles=[]; owners=[]
for obj in bpy.data.objects:
    if obj.type!='MESH' or not obj.data.uv_layers.get('UV_Crown_Bake'): continue
    mesh=obj.data
    slots=[i for i,m in enumerate(mesh.materials) if m and m.name=='Hair_3']
    n=len(mesh.polygons)
    mats=np.empty(n,np.int32); starts=np.empty(n,np.int32); sizes=np.empty(n,np.int32)
    mesh.polygons.foreach_get('material_index',mats)
    mesh.polygons.foreach_get('loop_start',starts)
    mesh.polygons.foreach_get('loop_total',sizes)
    uv=np.empty(len(mesh.loops)*2,np.float32)
    mesh.uv_layers['UV_Crown_Bake'].data.foreach_get('uv',uv)
    uv=uv.reshape((-1,2)).astype(np.float64)
    selected=np.flatnonzero(np.isin(mats,slots))
    for poly,start,size in zip(selected,starts[selected],sizes[selected]):
        points=uv[start:start+size]
        for k in range(1,len(points)-1):
            triangles.append(tuple(tuple(p) for p in (points[0],points[k],points[k+1])))
            owners.append((obj.name,int(poly)))

def cross(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
def intersection(subject, clip):
    if cross(*clip)<0: clip=tuple(reversed(clip))
    for a,b in zip(clip,clip[1:]+clip[:1]):
        out=[]
        for s,e in zip(subject,subject[1:]+subject[:1]):
            ds,de=cross(a,b,s),cross(a,b,e)
            if ds>=0: out.append(s)
            if (ds>=0)!=(de>=0):
                t=ds/(ds-de)
                out.append((s[0]+t*(e[0]-s[0]),s[1]+t*(e[1]-s[1])))
        subject=out
        if not subject: return 0.
    if len(subject)<3: return 0.
    return abs(sum(cross(subject[0],subject[i],subject[i+1])
                   for i in range(1,len(subject)-1)))*.5

bins=defaultdict(list); bounds=[]; pairs=0; total=0.; largest=0.; examples=[]; face_pairs=set()
for i,tri in enumerate(triangles):
    box=(min(p[0] for p in tri),min(p[1] for p in tri),
         max(p[0] for p in tri),max(p[1] for p in tri))
    cells=[(x,y) for x in range(int(box[0]*256),int(box[2]*256)+1)
           for y in range(int(box[1]*256),int(box[3]*256)+1)]
    candidates={j for cell in cells for j in bins[cell]}
    for j in candidates:
        b=bounds[j]
        if min(box[2],b[2])-max(box[0],b[0])<=1e-12 or min(box[3],b[3])-max(box[1],b[1])<=1e-12:
            continue
        area=intersection(tri,triangles[j])
        if area>1e-12:
            pairs+=1; total+=area; largest=max(largest,area)
            face_pairs.add(tuple(sorted((owners[i],owners[j]))))
            if len(examples)<12: examples.append([j,i,area])
    bounds.append(box)
    for cell in cells: bins[cell].append(i)
print('CORE_CROWN_OVERLAP',json.dumps({'triangles':len(triangles),'threshold':1e-12,
      'overlap_pairs':pairs,'pairwise_area':total,'largest_intersection':largest,'examples':examples}))
if args.details:
    print('CORE_CROWN_FACE_PAIRS',json.dumps(sorted(face_pairs)))
