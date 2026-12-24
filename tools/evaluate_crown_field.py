"""Read-only silhouette estimates for smooth additive crown fields."""
import argparse
import importlib.util
import json
import math
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('--pmx',type=Path,required=True)
parser.add_argument('--parser',type=Path,required=True)
args=parser.parse_args()
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.pmx))
ids=set(); offset=0
for mat in model.materials:
    count=mat.vertex_count//3
    if mat.name_e in ('Hair_2','Hair_3','Hair_4','Hair_7','Complexion_0'):
        ids.update(i for f in model.faces[offset:offset+count] for i in f)
    offset+=count
points={tuple(model.vertices[i].co) for i in ids if model.vertices[i].co[1]>15.3}
front_material,side_material={},{}
offset=0
for mat in model.materials:
    count=mat.vertex_count//3
    if mat.name_e in ('Hair_2','Hair_3','Hair_4','Hair_7','Complexion_0'):
        for i in {i for f in model.faces[offset:offset+count] for i in f}:
            x,h,d=model.vertices[i].co
            if h<=15.3: continue
            for bins,k in ((front_material,round(x/.1)),(side_material,round(d/.1))):
                if k not in bins or h>bins[k][0]: bins[k]=(h,mat.name_e)
    offset+=count
for label,bins in (('front',front_material),('side',side_material)):
    print(json.dumps({'baseline_envelope':label,'samples':[
        [round(k*.1,2),round(h,3),mat] for k,(h,mat) in sorted(bins.items()) if h>16.3]}))
def field(x,h,d,peak,sx,sd):
    t=max(0.,min(1.,(h-15.5)/.8))
    return peak*t*t*(3-2*t)*math.exp(-.5*((x/sx)**2+((d+.25)/sd)**2))
def envelope(peak,sx,sd):
    front,side={},{}
    for x,h,d in points:
        z=h+field(x,h,d,peak,sx,sd)
        for bins,key in ((front,round(x/.05)),(side,round(d/.05))):
            bins[key]=max(bins.get(key,-100),z)
    def stats(bins):
        high=max(bins.values())
        return {'peak':round(high,4),**{f'width_{t}':round((max(k for k,v in bins.items() if v>=high-t)-
              min(k for k,v in bins.items() if v>=high-t))*.05,3) for t in (.05,.1)}}
    return {'front':stats(front),'side':stats(side)}
for params in ((0,1.5,.65),(.10,1.4,.65),(.15,1.4,.65),(.20,1.4,.65),
               (.15,1.8,.85),(.15,1.1,.55)):
    print(json.dumps({'peak_sx_sd':params,**envelope(*params)}))
