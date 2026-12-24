"""Render independent-body stress poses for visual review in Blender."""
import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

parser = argparse.ArgumentParser()
for name in ('source','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or args.output.exists(): raise SystemExit('Missing input or output exists')
if not args.execute:
    print('Preview only: render body poses to',args.output); raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
rig = bpy.data.objects['Iris']; rig.animation_data_clear()
scene = bpy.context.scene
visible = {'Module_Body_Anatomy','Module_Body_Skin','Module_Face_Expressions','Module_Hands_Skin'}
for collection in bpy.data.collections:
    if collection.name.startswith('Module_'): collection.hide_render = False
skin = bpy.data.materials['Iris_Body_Skin']
for obj in scene.objects:
    if obj.type == 'MESH': obj.hide_render = obj.name not in visible
for name in visible:
    for slot in bpy.data.objects[name].material_slots:
        if slot.material: slot.material.diffuse_color = skin.diffuse_color
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'; scene.display.shading.color_type = 'MATERIAL'
scene.display.shading.show_shadows = True; scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = 'BOTH'
scene.render.resolution_x = 720; scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
camera_data = bpy.data.cameras.new('Body pose review')
camera = bpy.data.objects.new('Body pose review',camera_data)
scene.collection.objects.link(camera); scene.camera = camera; camera_data.type = 'ORTHO'
def direction(name):
    b = rig.data.bones[name]
    return (rig.matrix_world.to_3x3() @ (b.tail_local-b.head_local)).normalized()
def rotate(name,axis,angle):
    b = rig.pose.bones[name]
    world = rig.matrix_world @ b.bone.matrix_local
    local = (world.to_3x3().inverted() @ Vector(axis)).normalized()
    b.rotation_mode = 'QUATERNION'; b.rotation_quaternion = Quaternion(local,math.radians(angle))
def bend(name,toward,angle):
    rotate(name,direction(name).cross(Vector(toward)).normalized(),angle)
args.output.mkdir(parents=True)
for pose in ('reach','step','crouch'):
    for bone in rig.pose.bones: bone.matrix_basis = Matrix.Identity(4)
    if pose == 'reach':
        for side in ('L','R'):
            bend('UpperArm.'+side,(0,-1,1),105)
            bend('LowerArm.'+side,(0,-1,0),105)
        rotate('Chest',(0,0,1),20)
    elif pose == 'step':
        bend('UpperLeg.L',(0,-1,0),55); bend('LowerLeg.L',(0,1,0),80)
        bend('UpperLeg.R',(0,1,0),25); bend('Foot.R',(0,0,1),25)
        bend('UpperArm.R',(0,-1,0),50); bend('LowerArm.R',(0,-1,0),85)
        bend('UpperArm.L',(0,1,0),25); rotate('Chest',(0,0,1),15)
    else:
        for side in ('L','R'):
            bend('UpperLeg.'+side,(0,-1,0),85)
            bend('LowerLeg.'+side,(0,1,0),110)
            bend('UpperArm.'+side,(0,-1,0),45)
        bend('Chest',(0,-1,0),18)
    bpy.context.view_layer.update()
    target = Vector((0,-.05,.83)); camera.location = target+Vector((1.5,-3,.35))
    camera.rotation_euler = (target-camera.location).to_track_quat('-Z','Y').to_euler()
    camera_data.ortho_scale = 1.9
    scene.render.filepath = str((args.output/(pose+'.png')).resolve())
    bpy.ops.render.render(write_still=True)
