"""Verify the Blender body module against its source mesh and weights."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
for name in ('source','body'):
    parser.add_argument('--'+name,type=Path,required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.body.is_file(): raise SystemExit('Missing input')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
obj = bpy.data.objects['Module_Body_Anatomy']; mesh = obj.data
with np.load(args.body,allow_pickle=False) as data: a = {k:data[k] for k in data.files}
co = np.empty(len(mesh.vertices)*3,np.float32); mesh.vertices.foreach_get('co',co)
co = co.reshape(-1,3)
loops = np.empty(len(mesh.loops),np.int32); mesh.loops.foreach_get('vertex_index',loops)
uv = np.empty(len(mesh.loops)*2,np.float32); mesh.uv_layers['UVMap'].data.foreach_get('uv',uv)
micro = np.empty_like(uv); mesh.uv_layers['UV_Skin_Micro'].data.foreach_get('uv',micro)
groups = {g.index:g.name for g in obj.vertex_groups}
weight_error = 0.; max_influences = 0
for v,ids,weights in zip(mesh.vertices,a['joint_ids'],a['joint_weights']):
    expected = {str(a['joint_names'][i]):float(w) for i,w in zip(ids,weights) if w>1e-7}
    actual = {groups[g.group]:g.weight for g in v.groups if g.weight>1e-7}
    weight_error = max(weight_error,max((abs(expected.get(k,0)-actual.get(k,0))
                                        for k in expected.keys()|actual.keys()),default=0))
    max_influences = max(max_influences,len(actual))
report = {'vertices':len(mesh.vertices),'polygons':len(mesh.polygons),
          'position_max_error_m':float(abs(co-a['vertices']).max()),
          'loop_index_errors':int(np.sum(loops!=a['loop_vertices'])),
          'uv_max_error':float(abs(uv.reshape(-1,2)-a['loop_uv']).max()),
          'micro_uv_max_error':float(abs(micro.reshape(-1,2)-a['loop_uv']*8).max()),
          'weight_max_error':weight_error,'max_influences':max_influences,
          'armature_modifier':any(m.type=='ARMATURE' and m.object==bpy.data.objects['Iris'] for m in obj.modifiers),
          'parent_is_rig':obj.parent==bpy.data.objects['Iris']}
print('CORE_BODY_AUDIT',json.dumps(report),flush=True)
if report['position_max_error_m']>1e-6 or report['loop_index_errors'] or report['uv_max_error']>1e-6 \
        or report['micro_uv_max_error']>1e-6 or weight_error>1e-6 or max_influences>4 \
        or not report['armature_modifier'] or not report['parent_is_rig']:
    raise SystemExit(1)
