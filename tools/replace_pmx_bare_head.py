"""Replace PMX head surfaces with the hairless Core head and transfer UVs."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

p=argparse.ArgumentParser()
for n in ('source','parser','head','bone-map','expression-map','output'):
    p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(v.is_file() for v in (a.source,a.parser,a.head,a.bone_map,a.expression_map)) or a.output.exists():
    raise SystemExit('Invalid paths')
spec=importlib.util.spec_from_file_location('pmx',str(a.parser.resolve()))
pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
model=pmx.load(str(a.source.resolve()))
with np.load(a.head,allow_pickle=False) as d:h={k:d[k] for k in d.files}
bones=json.loads(a.bone_map.read_text(encoding='utf-8'))
expressions=json.loads(a.expression_map.read_text(encoding='utf-8'))
bone_ids={bones[b.name]:i for i,b in enumerate(model.bones) if b.name in bones}
names=list(h['material_names']); old_mats={m.name_e:copy.deepcopy(m) for m in model.materials}
remove=set(names)|{'Hair_3','Hair_2','Hair_4','Hair_7','Flowers_3','Ribbon_3'}
offset=0; kept=[]; kept_mats=[]; trees={}; source_uv={}; source_points={}
for mat in model.materials:
    count=mat.vertex_count//3; faces=model.faces[offset:offset+count];offset+=count
    if mat.name_e in names:
        points=[];tri=[];uv=[]
        for face in faces:
            k=len(points)
            points.extend(Vector(np.array(model.vertices[i].co)[[0,2,1]]*.1) for i in face)
            uv.append([Vector((*model.vertices[i].uv,0)) for i in face])
            tri.append((k,k+1,k+2))
        trees[mat.name_e]=BVHTree.FromPolygons(points,tri,all_triangles=True)
        source_uv[mat.name_e]=uv;source_points[mat.name_e]=points
    if mat.name_e not in remove:kept.extend(faces);kept_mats.append(mat)
model.faces=kept;model.materials=kept_mats
verts=h['vertices'];normal=h['normals'];tri=h['triangles'];material=h['materials']
joint_names=h['joint_names'];joint_ids=h['joint_ids'];weights=h['joint_weights']
head_map={};new_sources=[];new_faces=[];counts={};distance=[]
for mi,name in enumerate(names):
    tree=trees[str(name)];points=source_points[str(name)];uvs=source_uv[str(name)]
    material_faces=[]
    for face in tri[material==mi]:
        out=[]
        for index in face:
            hit,_,f,dist=tree.find_nearest(Vector(verts[index]))
            if hit is None:raise RuntimeError('Missing source UV')
            source=points[f*3:f*3+3]; tex=uvs[f]
            q=barycentric_transform(hit,*source,*tex)
            key=(int(index),round(q.x,7),round(q.y,7))
            if key not in head_map:
                head_map[key]=len(new_sources);new_sources.append((int(index),(q.x,q.y)))
            out.append(head_map[key]);distance.append(dist)
        material_faces.append(tuple(out))
    new_faces.extend(material_faces);counts[str(name)]=len(material_faces)
start=len(model.vertices);template=model.vertices[0]
for index,uv in new_sources:
    v=copy.deepcopy(template)
    v.co=tuple(float(x) for x in verts[index][[0,2,1]]*10)
    v.normal=tuple(float(x) for x in normal[index][[0,2,1]])
    v.uv=uv
    active=[(bone_ids[str(joint_names[j])],float(w)) for j,w in zip(joint_ids[index],weights[index]) if w>1e-7]
    total=sum(w for _,w in active);active=[(b,w/total) for b,w in active]
    w=pmx.BoneWeight()
    if len(active)==1:w.type=w.BDEF1;w.bones=[active[0][0]]
    elif len(active)==2:w.type=w.BDEF2;w.bones=[b for b,_ in active];w.weights=[active[0][1]]
    else:
        w.type=w.BDEF4;active += [(active[0][0],0.)]*(4-len(active))
        w.bones=[b for b,_ in active];w.weights=[v for _,v in active]
    v.weight=w;model.vertices.append(v)
model.faces.extend(tuple(start+i for i in f) for f in new_faces)
for name in names:
    mat=old_mats[str(name)];mat.vertex_count=counts[str(name)]*3;model.materials.append(mat)
morph_by_name={m.name: m for m in model.morphs if isinstance(m,pmx.VertexMorph)}
for name,delta in zip(h['morph_names'],h['morph_delta']):
    target=morph_by_name[expressions[str(name)]]
    for j,(index,_) in enumerate(new_sources):
        d=delta[index]
        if np.linalg.norm(d)<1e-8:continue
        item=pmx.VertexMorphOffset();item.index=start+j
        item.offset=tuple(float(x) for x in d[[0,2,1]]*10);target.offsets.append(item)
report={'head_vertices':len(new_sources),'head_triangles':len(new_faces),'morphs':len(h['morph_names']),
        'uv_projection_distance_m_p50_p95_max':np.quantile(distance,[.5,.95,1]).tolist(),
        'removed_materials':sorted(remove-set(names))}
print('PMX_BARE_HEAD',json.dumps(report),flush=True)
if a.execute:
    a.output.mkdir(parents=True);shutil.copytree(a.source.parent/'tex',a.output/'tex')
    pmx.save(str(a.output/a.source.name),model)
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
