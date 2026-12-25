"""Append the independent body to the V39 MMD pair with mapped bone weights."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil

import numpy as np

parser = argparse.ArgumentParser()
for name in ('standard','physics','parser','body','bone-map','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
parser.add_argument('--replace-neck',action='store_true')
parser.add_argument('--version',default='V40')
args = parser.parse_args()
if not all(p.is_file() for p in (args.standard,args.physics,args.parser,args.body,args.bone_map)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
spec = importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
models = {k:pmx.load(str(p.resolve())) for k,p in [('standard',args.standard),('physics',args.physics)]}
mapping = json.loads(args.bone_map.read_text(encoding='utf-8'))
with np.load(args.body,allow_pickle=False) as data:
    arrays = {k:data[k] for k in data.files}
co = arrays['vertices'][:,[0,2,1]]*10
normal = arrays['normals'][:,[0,2,1]]
tri = arrays['triangles']; uv = arrays['triangle_uv'].astype(np.float64); uv[...,1] = 1-uv[...,1]
names = arrays['joint_names']; joints = arrays['joint_ids']; weights = arrays['joint_weights']
lookup = {}; source_ids = []; coords = []; faces = []
for face, corners in zip(tri,uv):
    result = []
    for index, q in zip(face,corners):
        key = (int(index),*np.round(q,7))
        if key not in lookup:
            lookup[key] = len(source_ids); source_ids.append(int(index)); coords.append(tuple(float(v) for v in q))
        result.append(lookup[key])
    faces.append(tuple(result))
bone_maps = {}
for kind,model in models.items():
    bones = {mapping[b.name]:i for i,b in enumerate(model.bones) if b.name in mapping}
    used = set(str(names[i]) for i in joints[weights > 1e-7])
    if not used <= bones.keys():
        raise SystemExit('Missing PMX bones: '+str(sorted(used-bones.keys())))
    bone_maps[kind] = bones
report = {'body_vertices':len(co),'pmx_added_vertices':len(source_ids),'added_triangles':len(faces),
          'max_influences':int((weights>1e-7).sum(axis=1).max()),
          'max_weight_sum_error':float(abs(weights.sum(axis=1)-1).max()),
          'limitations':'Body is inferred from the rig and clothing. PMX uses diffuse skin texture.'}
print('PMX_BODY',json.dumps(report),flush=True)
if not args.execute: raise SystemExit(0)
args.output.mkdir(parents=True)
for kind,source in [('standard',args.standard),('physics',args.physics)]:
    model = models[kind]; dest = args.output/kind; dest.mkdir()
    shutil.copytree(source.parent/'tex',dest/'tex')
    material = copy.deepcopy(next(m for m in model.materials if m.name_e=='Skin_3'))
    if args.replace_neck:
        kept = []; offset = 0
        for mat in model.materials:
            count = mat.vertex_count//3
            if mat.name_e != 'Skin_3': kept.extend(model.faces[offset:offset+count])
            offset += count
        model.faces = kept
        model.materials = [m for m in model.materials if m.name_e != 'Skin_3']
    bone_map = bone_maps[kind]; start = len(model.vertices)
    template = model.vertices[0]
    for index,q in zip(source_ids,coords):
        vertex = copy.deepcopy(template)
        vertex.co = tuple(float(v) for v in co[index]); vertex.normal = tuple(float(v) for v in normal[index])
        vertex.uv = q
        active = [(bone_map[str(names[j])],float(w)) for j,w in zip(joints[index],weights[index]) if w > 1e-7]
        total = sum(w for _,w in active); active = [(b,w/total) for b,w in active]
        weight = pmx.BoneWeight()
        if len(active)==1:
            weight.type = weight.BDEF1; weight.bones = [active[0][0]]
        elif len(active)==2:
            weight.type = weight.BDEF2; weight.bones = [b for b,w in active]; weight.weights = [active[0][1]]
        else:
            weight.type = weight.BDEF4
            active += [(active[0][0],0.)]*(4-len(active))
            weight.bones = [b for b,w in active]; weight.weights = [w for b,w in active]
        vertex.weight = weight; model.vertices.append(vertex)
    model.faces.extend(tuple(start+i for i in face) for face in faces)
    material.name = 'Iris_Body_Skin'; material.name_e = 'Iris_Body_Skin'
    material.vertex_count = len(faces)*3
    model.materials.append(material)
    pmx.save(str(dest/f'Iris-{args.version}.pmx'),model)
(args.output/'body-source-map.json').write_text(json.dumps(source_ids,separators=(',',':'))+'\n',encoding='utf-8')
(args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
