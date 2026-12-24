"""Render rear views of a PMX in its rest pose for clearance review."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser=argparse.ArgumentParser()
for name in ('model','mmd-tools','deps','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(p.exists() for p in (args.model,args.mmd_tools/'__init__.py',args.deps)) or args.output.exists():
    raise SystemExit('Missing input or output exists')
if not args.execute:
    print('Preview only',args.model,args.output)
    raise SystemExit(0)
sys.path[:0]=[str(args.mmd_tools.resolve().parent),str(args.deps.resolve())]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module='mmd_tools')
bpy.ops.mmd_tools.import_model(filepath=str(args.model.resolve()),types={'MESH','ARMATURE'},
    scale=.08,clean_model=False,remove_doubles=False,rename_bones=False)
mesh=max((o for o in bpy.context.scene.objects if o.type=='MESH'),key=lambda o:len(o.data.vertices))
for mat in mesh.data.materials:
    name=getattr(getattr(mat,'mmd_material',None),'name_e','') or mat.name
    if name.startswith('Hair'): mat.diffuse_color=(.77,.78,.86,1)
    elif name.startswith(('Skirt','Blouse','Sleeves','Belt','Lining')): mat.diffuse_color=(.26,.38,.62,1)
    else: mat.diffuse_color=(.72,.57,.50,1)
scene=bpy.context.scene
scene.render.engine='BLENDER_WORKBENCH'
scene.display.shading.light='STUDIO'; scene.display.shading.color_type='MATERIAL'
scene.display.shading.show_shadows=True; scene.display.shading.show_cavity=True
scene.display.shading.cavity_type='BOTH'
scene.render.resolution_x=700; scene.render.resolution_y=800; scene.render.resolution_percentage=100
data=bpy.data.cameras.new('Review camera'); cam=bpy.data.objects.new('Review camera',data)
scene.collection.objects.link(cam); scene.camera=cam; data.type='ORTHO'; data.ortho_scale=1.1
args.output.mkdir(parents=True)
target=Vector((0,0,.91))
for name,offset in [('back',(0,4,0)),('quarter',(2.6,3.2,.3)),('side',(4,0,0))]:
    cam.location=target+Vector(offset)
    cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath=str((args.output/f'{name}.png').resolve())
    bpy.ops.render.render(write_still=True)
