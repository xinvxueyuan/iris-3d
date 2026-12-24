"""Apply the PMX clearance field to Core hair without changing UVs or weights."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

parser=argparse.ArgumentParser()
for name in ('source','field','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.field.is_file() or args.output.exists():
    raise SystemExit('Missing input or output exists')
data=json.loads(args.field.read_text(encoding='utf-8'))
seeds=np.array(data['seeds'],np.float64); sigma=np.array(data['sigma'],np.float64)
if not args.execute:
    print('CORE_CLEARANCE_PLAN',{'seeds':len(seeds),'output':str(args.output)})
    raise SystemExit(0)
def field(points):
    result=np.zeros(len(points),np.float64)
    for start in range(0,len(points),2048):
        p=points[start:start+2048]
        delta=(p[:,None,:]-seeds[None,:,:3])/sigma
        val=np.max(seeds[None,:,3]*np.exp(-.5*np.sum(delta*delta,axis=2)),axis=1)
        t=np.clip((p[:,2]-.3)/.4,0,1); side=t*t*(3-2*t)
        t=np.clip((p[:,1]-13.4)/.4,0,1); top=1-t*t*(3-2*t)
        result[start:start+len(p)]=val*side*top
    return result
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
counts={}; maximum=0.
for obj in bpy.data.objects:
    if obj.type!='MESH': continue
    mesh=obj.data
    slots={i for i,m in enumerate(mesh.materials) if m and m.name in ('Hair_4','Hair_7')}
    if not slots: continue
    mats=np.empty(len(mesh.polygons),np.int32); sizes=np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get('material_index',mats); mesh.polygons.foreach_get('loop_total',sizes)
    selected=np.isin(mats,list(slots))
    if not np.any(selected): continue
    loops=np.empty(len(mesh.loops),np.int32); mesh.loops.foreach_get('vertex_index',loops)
    ids=np.unique(loops[np.repeat(selected,sizes)])
    co=np.empty(len(mesh.vertices)*3,np.float32); mesh.vertices.foreach_get('co',co)
    co=co.reshape((-1,3))
    ids=ids[(co[ids,2]<1.38)&(co[ids,1]>.03)]
    if not len(ids): continue
    # Core local X/Y/Z corresponds to PMX X/depth/height at 10 units per metre.
    points=co[ids][:,[0,2,1]].astype(np.float64)*10
    shift=field(points)*.1
    co[ids,1]+=shift.astype(np.float32)
    mesh.vertices.foreach_set('co',co.ravel()); mesh.update()
    counts[obj.name]=int(np.sum(shift>1e-6)); maximum=max(maximum,float(shift.max()))
if not counts: raise SystemExit('No hair geometry changed')
args.output.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version=0
bpy.context.scene['quality_stage']='V34 rear hair clearance candidate'
bpy.ops.wm.save_as_mainfile(filepath=str((args.output/'Iris-Production-V34.blend').resolve()),
                           compress=True,relative_remap=False)
bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.context.scene.objects:
    if obj.type in {'MESH','ARMATURE'} and not obj.hide_render: obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str((args.output/'Iris-Production-V34.glb').resolve()),
    export_format='GLB',export_skins=True,export_morph=True,export_animations=False,
    export_yup=True,export_cameras=False,export_lights=False,use_selection=True)
(args.output/'quality-report.json').write_text(json.dumps({'source':str(args.source),
    'operation':'rear hair clearance field','vertices_above_1um':counts,'maximum_shift_m':maximum,
    'uv_and_weights_preserved':True},indent=2),encoding='utf-8')
