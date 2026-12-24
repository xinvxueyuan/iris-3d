"""Read-only PMX weight distribution for the long hair and its rigid chains."""
import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('--pmx',type=Path,required=True)
parser.add_argument('--parser',type=Path,required=True)
args=parser.parse_args()
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.pmx))
def influences(w):
    if w.type==0: return [(w.bones[0],1.)]
    if w.type in (1,2): return list(zip(w.bones,w.weights))
    if w.type==3: return [(w.bones[0],w.weights.weight),(w.bones[1],1-w.weights.weight)]
    return []
offset=0; result={}
for mat in model.materials:
    count=mat.vertex_count//3
    if mat.name_e in ('Hair_4','Hair_7'):
        ids={i for f in model.faces[offset:offset+count] for i in f}
        bands={}
        for i in ids:
            v=model.vertices[i]
            band=str(int(v.co[1]))
            mass=bands.setdefault(band,Counter())
            for bone,weight in influences(v.weight):
                if weight>0: mass[model.bones[bone].name_e]+=weight
        result[mat.name_e]={k:dict(v.most_common(8)) for k,v in sorted(bands.items(),key=lambda p:int(p[0]))}
    offset+=count
print(json.dumps(result,indent=2))
