"""Verify appended body geometry and skinning against the Core body data."""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser()
for name in ('baseline','candidate','parser','body','mapping','bone-map'):
    parser.add_argument('--'+name,type=Path,required=True)
args = parser.parse_args()
if not all(p.is_file() for p in vars(args).values()): raise SystemExit('Missing input')
spec = importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
a,b = (pmx.load(str(p.resolve())) for p in (args.baseline,args.candidate))
mapping = json.loads(args.mapping.read_text(encoding='utf-8'))
bone_map = json.loads(args.bone_map.read_text(encoding='utf-8'))
with np.load(args.body,allow_pickle=False) as data:
    body = {k:data[k] for k in data.files}
start = len(a.vertices); source = np.array(mapping)
if len(b.vertices)!=start+len(source): raise SystemExit('Vertex count mismatch')
def encoded(v): return json.dumps(v,default=vars,sort_keys=True,separators=(',',':'))
old_vertex_errors = sum(encoded(x)!=encoded(y) for x,y in zip(a.vertices,b.vertices[:start]))
old_face_errors = sum(x!=y for x,y in zip(a.faces,b.faces[:len(a.faces)]))
section_errors = [n for n in ('bones','morphs','display','rigids','joints')
                  if encoded(getattr(a,n)) != encoded(getattr(b,n))]
expected_co = body['vertices'][source][:,[0,2,1]]*10
expected_n = body['normals'][source][:,[0,2,1]]
actual_co = np.array([v.co for v in b.vertices[start:]])
actual_n = np.array([v.normal for v in b.vertices[start:]])
max_position = float(abs(actual_co-expected_co).max()); max_normal = float(abs(actual_n-expected_n).max())
actual_faces = np.array(b.faces[len(a.faces):])-start
face_errors = int(np.any(source[actual_faces] != body['triangles'],axis=1).sum())
actual_uv = np.array([v.uv for v in b.vertices[start:]])[actual_faces]
expected_uv = body['triangle_uv'].astype(np.float64); expected_uv[...,1] = 1-expected_uv[...,1]
max_uv = float(abs(actual_uv-expected_uv).max())
names = body['joint_names']; ids = body['joint_ids']; weights = body['joint_weights']
weight_errors = 0; max_weight_error = 0.; max_influences = 0
for v,index in zip(b.vertices[start:],source):
    expected = {str(names[j]):float(w) for j,w in zip(ids[index],weights[index]) if w>1e-7}
    total = sum(expected.values()); expected = {k:w/total for k,w in expected.items()}
    w = v.weight
    if w.type==w.BDEF1: values = [1.]
    elif w.type==w.BDEF2: values = [w.weights[0],1-w.weights[0]]
    elif w.type==w.BDEF4: values = w.weights
    else: raise SystemExit('Unexpected body weight type')
    actual = {}
    for bone,value in zip(w.bones,values):
        if value>1e-7:
            name = bone_map.get(b.bones[bone].name,'')
            actual[name] = actual.get(name,0)+value
    error = max((abs(expected.get(k,0)-actual.get(k,0)) for k in expected.keys()|actual.keys()),default=0)
    max_weight_error = max(max_weight_error,error); weight_errors += error>1e-6
    max_influences = max(max_influences,len(actual))
report = {'source_vertices':start,'added_vertices':len(source),'added_triangles':len(actual_faces),
          'original_vertex_errors':old_vertex_errors,'original_face_errors':old_face_errors,
          'changed_sections':section_errors,'body_face_errors':face_errors,
          'max_position_component_error':max_position,'max_normal_component_error':max_normal,
          'max_uv_component_error':max_uv,'max_weight_error':max_weight_error,
          'weight_errors':weight_errors,'max_influences':max_influences}
print('PMX_BODY_AUDIT',json.dumps(report))
if old_vertex_errors or old_face_errors or section_errors or face_errors or weight_errors \
        or max_position>2e-6 or max_normal>1e-6 or max_uv>1e-6:
    raise SystemExit(1)
