"""Check the hairless PMX head against the edited Core shape keys."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import numpy as np

p=argparse.ArgumentParser()
for n in ('model','parser','head','expression-map'):p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args()
if not all(x.is_file() for x in vars(a).values()):raise SystemExit('Missing input')
spec=importlib.util.spec_from_file_location('pmx',str(a.parser.resolve()))
pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
model=pmx.load(str(a.model.resolve()))
with np.load(a.head,allow_pickle=False) as d:h={k:d[k] for k in d.files}
expressions=json.loads(a.expression_map.read_text(encoding='utf-8'))
names=set(h['material_names']);offset=0;ids=set()
for mat in model.materials:
    count=mat.vertex_count//3
    if mat.name_e in names:
        ids.update(i for f in model.faces[offset:offset+count] for i in f)
    offset+=count
lookup=defaultdict(list)
for i,v in enumerate(h['vertices']):lookup[tuple(v.round(5))].append(i)
targets={m.name:{o.index:np.array(o.offset)[[0,2,1]]*.1 for o in m.offsets}
         for m in model.morphs if isinstance(m,pmx.VertexMorph)}
unmatched=0;max_error=0.;max_position=0.
for i in ids:
    v=np.array(model.vertices[i].co)[[0,2,1]]*.1
    candidates=lookup.get(tuple(v.astype(np.float32).round(5)),[])
    if not candidates:
        candidates=np.flatnonzero(np.linalg.norm(h['vertices']-v,axis=1)<2e-7).tolist()
    if not candidates:unmatched+=1;continue
    best=float('inf')
    for j in candidates:
        error=0.
        for name,delta in zip(h['morph_names'],h['morph_delta']):
            actual=targets[expressions[str(name)]].get(i,np.zeros(3))
            error=max(error,float(abs(actual-delta[j]).max()))
        best=min(best,error)
    max_error=max(max_error,best)
report={'head_vertices':len(ids),'morphs':len(targets),'unmatched_vertices':unmatched,
        'morph_max_component_error_m':max_error,
        'hair_materials':[m.name_e for m in model.materials if m.name_e.startswith('Hair')]}
print('HEAD_PMX_AUDIT',json.dumps(report))
if unmatched or max_error>2e-6 or report['hair_materials']:raise SystemExit(1)
