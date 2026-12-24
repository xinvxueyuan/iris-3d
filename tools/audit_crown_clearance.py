"""Read-only clearance between the PMX crown and adjacent hair layers."""
import argparse
import importlib.util
from pathlib import Path
import sys
import json

from mathutils import Vector
from mathutils.bvhtree import BVHTree

parser=argparse.ArgumentParser()
parser.add_argument('--pmx',type=Path,required=True)
parser.add_argument('--parser',type=Path,required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.pmx))
cap,adjacent=[],[]
offset=0
for mat in model.materials:
    count=mat.vertex_count//3
    faces=model.faces[offset:offset+count]
    if mat.name_e=='Hair_3': cap.extend(faces)
    if mat.name_e in ('Hair_2','Hair_4','Hair_7'): adjacent.extend(faces)
    offset+=count
coords=[Vector(v.co) for v in model.vertices]
tree=BVHTree.FromPolygons(coords,adjacent,all_triangles=True)
points={tuple(coords[i]) for f in cap for i in f}
rows=[]
for p in points:
    x,h,d=p
    if h<15.8: continue
    _,_,_,distance=tree.find_nearest(Vector(p))
    rows.append((x,h,d,distance))
def quantiles(values):
    values=sorted(values)
    return [round(values[min(len(values)-1,int(q*(len(values)-1)))],5) for q in (0,.1,.5,.9,1)]
bins={}
for x,h,d,dist in rows:
    key=round(d*2)/2
    bins.setdefault(key,[]).append(dist)
print('CROWN_CLEARANCE',json.dumps({'upper_unique_vertices':len(rows),
      'distance_pmx_units_quantiles':quantiles([r[3] for r in rows]),
      'depth_bins':{str(k):{'count':len(v),'distance_quantiles':quantiles(v)} for k,v in sorted(bins.items())}}))
