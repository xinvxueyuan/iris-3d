"""Render small before/after eyelid reviews without saving a Blender project."""
import argparse
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils import Vector

p=argparse.ArgumentParser()
for n in ('source','plan','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
p.add_argument('--material',action='store_true')
p.add_argument('--poses',nargs='+',default=['Blink','Wink_L'])
p.add_argument('--values',nargs='+',type=float,default=[.5,1.])
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.plan.is_file() or a.output.exists():raise SystemExit('Invalid paths')
if not a.execute:raise SystemExit('Preview only')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
with np.load(a.plan,allow_pickle=False) as d:
    basis=d['basis'];poses=list(d['poses']);delta=d['delta']
obj=bpy.data.objects['Module_Face_Expressions'];keys=obj.data.shape_keys.key_blocks
actual=np.array([v.co[:] for v in keys[0].data],np.float32)
if not np.allclose(actual,basis,atol=1e-6):raise SystemExit('Basis differs')
if obj.data.shape_keys.animation_data:obj.data.shape_keys.animation_data_clear()
for ob in bpy.context.scene.objects:
    if ob.type=='MESH':ob.hide_render=ob!=obj
scene=bpy.context.scene
scene.render.engine='BLENDER_WORKBENCH'
scene.display.shading.light='STUDIO'
scene.display.shading.show_cavity=True;scene.display.shading.cavity_type='BOTH'
if a.material:
    scene.render.engine='CYCLES';scene.cycles.samples=16;scene.cycles.use_denoising=True
    scene.view_settings.view_transform='AgX';scene.view_settings.exposure=-1.8
    for ob in scene.objects:
        if ob.type=='LIGHT':ob.hide_render=True
    scene.world=bpy.data.worlds.new('Review world');scene.world.use_nodes=True
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.35,.35,.35,1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.5
    for loc,power,size in [((-.8,-1.5,2.4),55,1.),((.8,-.8,1.8),25,.8)]:
        light=bpy.data.lights.new('Review light','AREA');light.energy=power;light.size=size
        ob=bpy.data.objects.new('Review light',light);scene.collection.objects.link(ob)
        ob.location=loc;ob.rotation_euler=(Vector((0,0,1.45))-ob.location).to_track_quat('-Z','Y').to_euler()
scene.render.resolution_x=480;scene.render.resolution_y=360;scene.render.resolution_percentage=100
cam=bpy.data.objects.new('Eye review',bpy.data.cameras.new('Eye review'))
scene.collection.objects.link(cam);scene.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=.21
target=Vector((0,-.10,1.454));cam.location=target+Vector((.35,-2,.08))
cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
a.output.mkdir(parents=True)
for pose in a.poses:
    idx=poses.index(pose)
    for key in list(keys)[1:]:key.value=0
    key=keys[pose];original=np.array([v.co[:] for v in key.data],np.float32)
    for mode in ('before','after'):
        coords=original if mode=='before' else original+delta[idx]
        key.data.foreach_set('co',coords.ravel())
        for value in a.values:
            key.value=value;bpy.context.view_layer.update()
            scene.render.filepath=str((a.output/f'{pose}-{mode}-{value:.1f}.png').resolve())
            bpy.ops.render.render(write_still=True)
    key.data.foreach_set('co',original.ravel());key.value=0
