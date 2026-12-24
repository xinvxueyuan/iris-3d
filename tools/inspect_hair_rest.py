"""Inspect rest-pose hair crossings and connected locks in a PMX.

Run with Blender Python. No files are changed.
"""
import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import sys

from mathutils import Vector
from mathutils.bvhtree import BVHTree

parser=argparse.ArgumentParser()
parser.add_argument('--pmx',type=Path,required=True)
parser.add_argument('--parser',type=Path,required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.pmx))
hair=[]; targets=[]; labels=[]; offset=0
for mat in model.materials:
    count=mat.vertex_count//3
    for face in model.faces[offset:offset+count]:
        if mat.name_e in ('Hair_4','Hair_7') and max(model.vertices[i].co[1] for i in face)<13.4:
            hair.append(tuple(face))
        elif mat.name_e in ('Complexion_0','Skin_3','Skin_8','Blouse_3','Sleeves_5','Sleeves_3',
                             'Skirt_6','Skirt_3','Belt_3','Lining_3','Tights_3'):
            targets.append(tuple(face)); labels.append(mat.name_e)
    offset+=count
coords=[Vector(v.co) for v in model.vertices]
a=BVHTree.FromPolygons(coords,hair,all_triangles=True)
b=BVHTree.FromPolygons(coords,targets,all_triangles=True)
hits=a.overlap(b)
parent=list(range(len(hair)))
def root(i):
    while parent[i]!=i:
        parent[i]=parent[parent[i]]; i=parent[i]
    return i
owners={}
for i,face in enumerate(hair):
    for v in face:
        key=tuple(round(c,5) for c in coords[v])
        if key in owners: parent[root(i)]=root(owners[key])
        else: owners[key]=i
groups=defaultdict(list)
for i in range(len(hair)): groups[root(i)].append(i)
hits_by_group=defaultdict(list)
for i,j in hits: hits_by_group[root(i)].append((i,j))
result=[]
for group,pairs in hits_by_group.items():
    ids={v for f in groups[group] for v in hair[f]}
    pts=[coords[i] for i in ids]
    result.append({'component':group,'faces':len(groups[group]),'crossings':len(pairs),
      'targets':dict(Counter(labels[j] for _,j in pairs)),
      'bounds':[[round(min(p[k] for p in pts),3),round(max(p[k] for p in pts),3)] for k in range(3)],
      'mean_depth':round(sum(p.z for p in pts)/len(pts),3),
      'crossing_height_bands':dict(Counter(str(int(sum(coords[v].y for v in hair[i])/3)) for i,_ in pairs))})
result.sort(key=lambda x:-x['crossings'])
needed=[]
hair_ids={v for face in hair for v in face}
for i in hair_ids:
    p=coords[i]
    if p.z<.7: continue
    hit,_,_,_=b.ray_cast(Vector((p.x,p.y,20)),Vector((0,0,-1)),40)
    if hit and hit.z+.08>p.z:
        needed.append(hit.z+.08-p.z)
needed.sort()
quantiles=[round(needed[min(len(needed)-1,int(q*(len(needed)-1)))],4) for q in (0,.5,.9,.99,1)] if needed else []
print('HAIR_REST_INSPECTION',json.dumps({'hair_faces':len(hair),'crossings':len(hits),
    'targets':dict(Counter(labels[j] for _,j in hits)),'components_with_crossings':len(result),
    'rear_projection_vertices':len(needed),'rear_projection_p0_p50_p90_p99_max':quantiles,
    'components':result},ensure_ascii=False))
