"""Apply the V30 shoulder field to Core, retaining all shape-key deltas."""
import argparse
import json
import math
from pathlib import Path
import sys
import bpy

parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output exists')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute.')
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
def displacement(co):
    x,d,h=(v*10 for v in co)
    t=max(0.,min(1.,(h-16.0)/.65))
    return -.10*.1*t*t*(3-2*t)*(1-math.exp(-.5*((x/.65)**2+((d+.65)/.5)**2)))
counts={}
for name in ('Module_Hair_Hair','Module_Hair_Hair.001','Module_Hair_Hair.002','Module_Wisps_Hair'):
    obj=bpy.data.objects[name]; group=obj.vertex_groups.get('Head'); count=0
    if not group: continue
    for v in obj.data.vertices:
        if not any(g.group==group.index and g.weight>=.999 for g in v.groups): continue
        dz=displacement(v.co)
        if abs(dz)<.000001: continue
        v.co.z+=dz; count+=1
    obj.data.update(); counts[name]=count
face=bpy.data.objects['Module_Face_Expressions']
group=face.vertex_groups.get('Head'); basis=face.data.shape_keys.key_blocks['Basis']; count=0
for v in face.data.vertices:
    if not any(g.group==group.index and g.weight>=.999 for g in v.groups): continue
    dz=displacement(basis.data[v.index].co)
    if abs(dz)<.000001: continue
    for key in face.data.shape_keys.key_blocks: key.data[v.index].co.z+=dz
    count+=1
face.data.update()
args.output.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version=0
bpy.context.scene['quality_stage']='V30 crown shoulder candidate'
bpy.ops.wm.save_as_mainfile(filepath=str((args.output/'Iris-Production-V30.blend').resolve()),compress=True)
bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.context.scene.objects:
    if obj.type in {'MESH','ARMATURE'} and not obj.hide_render: obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str((args.output/'Iris-Production-V30.glb').resolve()),
    export_format='GLB',export_skins=True,export_morph=True,export_animations=False,
    export_yup=True,export_cameras=False,export_lights=False,use_selection=True)
(args.output/'quality-report.json').write_text(json.dumps(
    {'source':str(args.source),'hair_vertices':counts,'scalp_vertices':count,
     'shape_keys':len(face.data.shape_keys.key_blocks)-1,'field':'upper shoulder falloff'},indent=2),encoding='utf-8')
