"""Apply the compact scalp patch to a new PMX without changing morph offsets."""
import argparse
import importlib.util
import json
from pathlib import Path
import numpy as np

p=argparse.ArgumentParser()
for n in ('source','parser','patch','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not all(x.is_file() for x in (a.source,a.parser,a.patch)) or a.output.exists():
    raise SystemExit('Invalid paths')
spec=importlib.util.spec_from_file_location('pmx',str(a.parser.resolve()))
pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
m=pmx.load(str(a.source.resolve()))
with np.load(a.patch,allow_pickle=False) as d:
    points=d['positions'];delta=d['delta'];nd=d['normal_delta']
lookup={tuple(v.round(6)):i for i,v in enumerate(points)}
offset=0;ids=set()
for mat in m.materials:
    count=mat.vertex_count//3
    if mat.name_e=='Complexion_0':
        ids.update(i for f in m.faces[offset:offset+count] for i in f)
    offset+=count
if not ids:raise SystemExit('Missing complexion')
changed=0;matched_keys=set()
for i in ids:
    v=m.vertices[i]
    pos=np.array(v.co)[[0,2,1]]*.1
    j=lookup.get(tuple(pos.astype(np.float32).round(6)))
    if j is None:continue
    matched_keys.add(j)
    if np.linalg.norm(pos-points[j])>2e-6:raise ValueError('Position mismatch')
    v.co=tuple((pos+delta[j])[[0,2,1]]*10)
    n=np.array(v.normal)[[0,2,1]]+nd[j]
    n/=max(np.linalg.norm(n),1e-15)
    v.normal=tuple(n[[0,2,1]])
    changed+=1
if len(matched_keys)!=len(set(lookup.values())):
    raise SystemExit('Incomplete patch coverage; expected the matching V68 source')
print('SCALP_PMX_PATCH',json.dumps({'changed_vertices':changed,'morphs':len(m.morphs)}))
if a.execute:
    a.output.parent.mkdir(parents=True,exist_ok=True)
    # The PMX writer opens its destination for writing. Reserve it exclusively.
    with a.output.open('xb'):pass
    pmx.save(str(a.output.resolve()),m)
