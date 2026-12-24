"""Read-only rest-surface crossings for Core hair and clothing.

Uses mesh-local rest coordinates and a triangle fan for each polygon. Run with Blender.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file(): raise SystemExit('Source missing')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
hair_names={'Hair_4','Hair_7'}
target_names={'Complexion_0','Skin_3','Skin_8','Blouse_3','Sleeves_5','Sleeves_3',
              'Skirt_6','Skirt_3','Belt_3','Lining_3','Tights_3'}

def polygons(obj,names,hair=False):
    mesh=obj.data
    slots={i for i,m in enumerate(mesh.materials) if m and m.name in names}
    if not slots: return None
    mats=np.empty(len(mesh.polygons),np.int32); sizes=np.empty(len(mesh.polygons),np.int32)
    starts=np.empty(len(mesh.polygons),np.int32); centers=np.empty(len(mesh.polygons)*3,np.float32)
    mesh.polygons.foreach_get('material_index',mats); mesh.polygons.foreach_get('loop_total',sizes)
    mesh.polygons.foreach_get('loop_start',starts); mesh.polygons.foreach_get('center',centers)
    centers=centers.reshape((-1,3))
    selected=np.isin(mats,list(slots)) & (centers[:,2]>.65) & (centers[:,2]<1.4)
    if hair: selected &= (centers[:,1]>.03)
    face_ids=np.flatnonzero(selected)
    if not len(face_ids): return None
    loops=np.empty(len(mesh.loops),np.int32); mesh.loops.foreach_get('vertex_index',loops)
    co=np.empty(len(mesh.vertices)*3,np.float32); mesh.vertices.foreach_get('co',co); co=co.reshape((-1,3))
    return mesh,face_ids,mats,starts,sizes,loops,co

target_points=[]; target_faces=[]; target_labels=[]
for obj in bpy.data.objects:
    if obj.type!='MESH': continue
    data=polygons(obj,target_names)
    if data is None: continue
    mesh,ids,mats,starts,sizes,loops,co=data
    used=np.unique(np.concatenate([loops[starts[i]:starts[i]+sizes[i]] for i in ids]))
    base=len(target_points); remap={int(v):base+j for j,v in enumerate(used)}
    target_points.extend(co[used].tolist())
    for i in ids:
        face=[remap[int(v)] for v in loops[starts[i]:starts[i]+sizes[i]]]
        for k in range(1,len(face)-1):
            target_faces.append((face[0],face[k],face[k+1]))
            target_labels.append(mesh.materials[mats[i]].name)
target=BVHTree.FromPolygons(target_points,target_faces,all_triangles=True)
counts=Counter(); total=0; tested=0
for obj in bpy.data.objects:
    if obj.type!='MESH': continue
    data=polygons(obj,hair_names,hair=True)
    if data is None: continue
    mesh,ids,mats,starts,sizes,loops,co=data
    for start in range(0,len(ids),20000):
        chunk=ids[start:start+20000]
        local_faces=[]; used=[]
        for i in chunk:
            face=loops[starts[i]:starts[i]+sizes[i]].tolist()
            used.extend(face)
            for k in range(1,len(face)-1): local_faces.append((face[0],face[k],face[k+1]))
        unique,inverse=np.unique(np.asarray(local_faces,np.int32).ravel(),return_inverse=True)
        tree=BVHTree.FromPolygons(co[unique].tolist(),inverse.reshape(-1,3).tolist(),all_triangles=True)
        hits=tree.overlap(target); tested+=len(local_faces); total+=len(hits)
        counts.update(target_labels[j] for _,j in hits)
print('CORE_HAIR_REST',json.dumps({'hair_triangles_tested':tested,'crossing_pairs':total,
    'by_target':dict(counts),'scope':'rest mesh-local Hair_4/Hair_7, rear Y > 0.03 m, Z 0.65–1.4 m',
    'method':'polygon fan triangulation and BVH surface intersections'}))
