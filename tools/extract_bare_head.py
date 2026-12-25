"""Extract the edited head surface and its expression deltas for PMX."""
import argparse
from pathlib import Path
import sys
import bpy
import numpy as np

p=argparse.ArgumentParser()
for n in ('source','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or a.output.exists():raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
o=bpy.data.objects['Module_Face_Expressions'];m=o.data;m.calc_loop_triangles()
keys=list(m.shape_keys.key_blocks);basis=np.array([v.co[:] for v in keys[0].data],np.float32)
delta=np.array([np.array([v.co[:] for v in k.data],np.float32)-basis for k in keys[1:]])
tri=np.array([t.vertices[:] for t in m.loop_triangles],np.int32)
mat=np.array([t.material_index for t in m.loop_triangles],np.int32)
uv=m.uv_layers['UVMap'].data
tri_uv=np.array([[uv[i].uv[:] for i in t.loops] for t in m.loop_triangles],np.float32)
normal=np.array([v.normal[:] for v in m.vertices],np.float32)
ids=np.zeros((len(basis),4),np.int32);w=np.zeros((len(basis),4),np.float32)
for v in m.vertices:
    g=sorted([(q.group,q.weight) for q in v.groups if q.weight>1e-7],key=lambda q:-q[1])[:4]
    total=sum(x[1] for x in g)
    if not total:raise RuntimeError('Unweighted head vertex')
    for j,(idx,value) in enumerate(g):ids[v.index,j]=idx;w[v.index,j]=value/total
print('HEAD_EXTRACT',len(basis),len(tri),len(keys)-1,flush=True)
if a.execute:
    with a.output.open('xb') as f:
        np.savez_compressed(f,vertices=basis,normals=normal,triangles=tri,triangle_uv=tri_uv,
            materials=mat,material_names=np.array([m.name for m in m.materials]),
            joint_ids=ids,joint_weights=w,joint_names=np.array([g.name for g in o.vertex_groups]),
            morph_names=np.array([k.name for k in keys[1:]]),morph_delta=delta)
