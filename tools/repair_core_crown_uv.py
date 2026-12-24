"""Repair the Core bake UV faces reported by audit_core_crown_overlap.py.

Only UV_Crown_Bake changes. Run with Blender; --execute writes a new version.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np

parser=argparse.ArgumentParser()
for name in ('source','audit','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.audit.is_file() or args.output.exists():
    raise SystemExit('Missing input or output exists')
log=args.audit.read_text(encoding='utf-8-sig')
line=next(x for x in log.splitlines() if x.startswith('CORE_CROWN_FACE_PAIRS '))
pairs=json.loads(line.split(' ',1)[1])
faces=sorted({(name,index) for pair in pairs for name,index in pair})
if not args.execute:
    print('CORE_UV_REPAIR_PLAN',json.dumps({'faces':faces,'output':str(args.output)}))
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
names={name for name,_ in faces}
if len(names)!=1: raise SystemExit('Expected one crown mesh')
mesh=bpy.data.objects[next(iter(names))].data
layer=mesh.uv_layers['UV_Crown_Bake']
selected={i for _,i in faces}
size=1024; gutter=4
occupied=np.zeros((size,size),dtype=bool)
values=np.empty(len(mesh.loops)*2,np.float32)
layer.data.foreach_get('uv',values)
values=values.reshape((-1,2))
for poly in mesh.polygons:
    if poly.material_index != 0 and mesh.materials[poly.material_index].name!='Hair_3': continue
    if mesh.materials[poly.material_index].name!='Hair_3': continue
    uv=values[list(poly.loop_indices)]
    lo=np.maximum(0,np.floor(uv.min(axis=0)*size).astype(int)-gutter)
    hi=np.minimum(size,np.ceil(uv.max(axis=0)*size).astype(int)+gutter+1)
    occupied[lo[1]:hi[1],lo[0]:hi[0]]=True
plan=[]
for index in sorted(selected):
    poly=mesh.polygons[index]
    loops=list(poly.loop_indices)
    if len(loops) not in (3,4): raise SystemExit('Expected triangles or quads')
    uv=values[loops].astype(np.float64)
    xyz=[mesh.vertices[mesh.loops[i].vertex_index].co.copy() for i in loops]
    if len(loops)==4:
        w=((xyz[1]-xyz[0]).length+(xyz[2]-xyz[3]).length)/2
        h=((xyz[3]-xyz[0]).length+(xyz[2]-xyz[1]).length)/2
    else:
        w=(xyz[1]-xyz[0]).length; h=(xyz[2]-xyz[0]).length
    box=np.ptp(uv,axis=0)
    area=max(float(box[0]*box[1])*.5,1e-8)
    scale=math.sqrt(area/max(w*h,1e-16))
    uw=max(w*scale,2/size); vh=max(h*scale,2/size)
    pw,ph=math.ceil(uw*size)+2*gutter+1,math.ceil(vh*size)+2*gutter+1
    integral=np.pad(occupied.astype(np.int32),((1,0),(1,0))).cumsum(0).cumsum(1)
    free=(integral[ph:,pw:]-integral[:-ph,pw:]-integral[ph:,:-pw]+integral[:-ph,:-pw])==0
    places=np.argwhere(free)
    if not len(places): raise SystemExit(f'No free region for polygon {index}')
    y,x=map(int,places[0])
    u0=(x+gutter)/size; v0=(y+gutter)/size
    corners=[(u0,v0),(u0+uw,v0),(u0+uw,v0+vh),(u0,v0+vh)]
    values[loops]=np.array(corners[:len(loops)],np.float32)
    occupied[y:y+ph,x:x+pw]=True
    plan.append({'polygon':index,'uv_bounds':[u0,v0,u0+uw,v0+vh]})
layer.data.foreach_set('uv',values.ravel())
mesh.update()
args.output.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version=0
bpy.context.scene['quality_stage']='V32 crown UV repair candidate'
bpy.ops.wm.save_as_mainfile(filepath=str((args.output/'Iris-Production-V32.blend').resolve()),compress=True)
bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.context.scene.objects:
    if obj.type in {'MESH','ARMATURE'} and not obj.hide_render: obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str((args.output/'Iris-Production-V32.glb').resolve()),
    export_format='GLB',export_skins=True,export_morph=True,export_animations=False,
    export_yup=True,export_cameras=False,export_lights=False,use_selection=True)
(args.output/'repair-plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8')
