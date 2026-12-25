"""Subdivide a reference body with UVs and interpolated skin weights."""
import argparse
from pathlib import Path
import sys
import bpy
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from body_mesh import create_body

p=argparse.ArgumentParser()
for n in ('source','body','output'): p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.body.is_file() or a.output.exists(): raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
with np.load(a.body,allow_pickle=False) as d: names=d['joint_names']; heads=d['joint_heads']
obj=create_body(a.body)
obj.modifiers.clear()
bpy.ops.object.select_all(action='DESELECT');obj.select_set(True);bpy.context.view_layer.objects.active=obj
mod=obj.modifiers.new('Reference subdivision','SUBSURF');mod.levels=2;mod.uv_smooth='PRESERVE_BOUNDARIES'
bpy.ops.object.modifier_apply(modifier=mod.name)
m=obj.data;m.calc_loop_triangles()
vertices=np.array([v.co[:] for v in m.vertices],np.float32)
normals=np.array([v.normal[:] for v in m.vertices],np.float32)
counts=np.array([p.loop_total for p in m.polygons],np.int32)
loops=np.array([l.vertex_index for l in m.loops],np.int32)
uv=np.array([x.uv[:] for x in m.uv_layers['UVMap'].data],np.float32)
tri=np.array([t.vertices[:] for t in m.loop_triangles],np.int32)
tri_uv=np.array([[uv[i] for i in t.loops] for t in m.loop_triangles],np.float32)
ids=np.zeros((len(vertices),4),np.int32);weights=np.zeros((len(vertices),4),np.float32)
for v in m.vertices:
    g=sorted([(q.group,q.weight) for q in v.groups if q.weight>1e-7],key=lambda x:-x[1])[:4]
    total=sum(w for _,w in g)
    if not total: raise RuntimeError('Unweighted vertex')
    for i,(j,w) in enumerate(g): ids[v.index,i]=j;weights[v.index,i]=w/total
print('SUBDIVIDED_BODY',len(vertices),len(counts),flush=True)
if a.execute:
    a.output.mkdir(parents=True)
    with (a.output/'body.npz').open('xb') as f:
        np.savez_compressed(f,vertices=vertices,normals=normals,polygon_counts=counts,loop_vertices=loops,
            loop_uv=uv,triangles=tri,triangle_uv=tri_uv,joint_ids=ids,joint_weights=weights,
            joint_names=names,joint_heads=heads)
