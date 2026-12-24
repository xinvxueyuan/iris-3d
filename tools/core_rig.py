import bpy, os, json, math
from pathlib import Path
from mathutils import Vector

root=Path('outputs/Iris-V12').resolve()
src=root/'Modular/Iris-Modular.blend'
out=root/'Core'
out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(src))
scene=bpy.context.scene
rig=bpy.data.objects['Iris']
arm=rig.data
# collections
ctrl_col=bpy.data.collections.get('CTRL') or bpy.data.collections.new('CTRL')
if ctrl_col.name not in [c.name for c in scene.collection.children]:scene.collection.children.link(ctrl_col)
def add_bone(name,head,tail,parent='Root',deform=False):
    if name in arm.bones:return arm.bones[name]
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode='EDIT')
    b=arm.edit_bones.new(name)
    b.head=Vector(head);b.tail=Vector(tail)
    if parent and parent in arm.edit_bones:b.parent=arm.edit_bones[parent]
    b.use_deform=deform
    bpy.ops.object.mode_set(mode='OBJECT')
    return b
# Root and space controls
for name,head,tail in [
 ('CTRL_Root',(0,0,0),(0,0,.12)),
 ('CTRL_Hips',(0,0,.92),(0,0,1.02)),
 ('CTRL_Chest',(0,0,1.19),(0,0,1.30)),
 ('CTRL_Head',(0,0,1.38),(0,0,1.50)),
 ('CTRL_Spine',(0,0,1.01),(0,0,1.19)),
]:
 add_bone(name,head,tail,'CTRL_Root',False)
# limb controls
for side,s in [('L',1),('R',-1)]:
 for name,head,tail in [
  (f'CTRL_Hand.{side}',(s*.64,-.03,1.01),(s*.76,-.03,1.01)),
  (f'CTRL_ElbowPole.{side}',(s*.30,.18,1.10),(s*.30,.18,1.16)),
  (f'CTRL_Foot.{side}',(s*.08,.04,.06),(s*.08,.04,-.06)),
  (f'CTRL_KneePole.{side}',(s*.08,.18,.52),(s*.08,.18,.58)),
  (f'CTRL_Clavicle.{side}',(s*.045,-.03,1.32),(s*.14,-.03,1.32)),
  (f'CTRL_Toe.{side}',(s*.08,-.13,.02),(s*.08,-.22,.02)),
 ]:
  add_bone(name,head,tail,'CTRL_Root',False)
# Add constraints in pose mode
bpy.context.view_layer.objects.active=rig
bpy.ops.object.mode_set(mode='POSE')
def constraint(pose_name,typ,target,sub=None):
    pb=rig.pose.bones[pose_name]
    c=pb.constraints.new(typ);c.target=rig
    if sub:c.subtarget=sub
    return c
for side in ['L','R']:
  ik=constraint(f'LowerArm.{side}','IK',rig,f'CTRL_Hand.{side}')
  ik.chain_count=2
  ik.pole_target=rig;ik.pole_subtarget=f'CTRL_ElbowPole.{side}';ik.pole_angle=0
  ik=constraint(f'LowerLeg.{side}','IK',rig,f'CTRL_Foot.{side}')
  ik.chain_count=2
  ik.pole_target=rig;ik.pole_subtarget=f'CTRL_KneePole.{side}';ik.pole_angle=0
  c=rig.pose.bones[f'Shoulder.{side}'].constraints.new('COPY_ROTATION');c.target=rig;c.subtarget=f'CTRL_Clavicle.{side}';c.influence=.75;c.use_x=True;c.use_y=True;c.use_z=True
  c=rig.pose.bones[f'Toes.{side}'].constraints.new('COPY_ROTATION');c.target=rig;c.subtarget=f'CTRL_Toe.{side}';c.influence=.85;c.use_x=True;c.use_y=True;c.use_z=True
  for bone in [f'LowerLeg.{side}',f'Foot.{side}']:
   c=rig.pose.bones[bone].constraints.new('LIMIT_ROTATION')
   c.use_limit_x=True;c.min_x=-math.pi*.98;c.max_x=math.pi*.98
   c.use_limit_y=True;c.min_y=-math.pi*.3;c.max_y=math.pi*.3
bpy.ops.object.mode_set(mode='OBJECT')
for name in ['Spine','Chest','Neck']:
 c=rig.pose.bones[name].constraints.new('LIMIT_ROTATION');c.use_limit_x=True;c.min_x=-0.35;c.max_x=0.35;c.use_limit_y=True;c.min_y=-0.45;c.max_y=0.45;c.use_limit_z=True;c.min_z=-0.35;c.max_z=0.35
# Contract metadata
rig['core_skeleton']='Iris'
rig['core_version']='13.0'
rig['module_independent']=True
rig['module_slots']=['Body','Hands','Tights','Face','Hoodie','Sleeves','Skirt','Ruffle','Shoes','Ribbons','Flowers','Hair','Wisps']
rig['deform_layer']='existing Iris FK bones'
rig['control_layer']='CTRL_* bones, IK, poles, clavicles and toe controls'
rig['pose_contract']='VRM T-pose compatible source is Iris-T.blend'
for obj in scene.objects:
 if obj.type=='MESH':
  obj['skeleton_contract']='Iris'
  obj['module_independent']=True
# Core layer collections
for obj in scene.objects:
 if obj.name.startswith('Module_'):
  obj['module_role']=obj.get('module_role',obj.name.split('_')[1])
# Hide replaceable modules for a core body preview
for c in scene.collection.children:
 if c.name.startswith('Module_') and c.name not in ('Module_Body','Module_Hands','Module_Tights','Module_Face'):
  c.hide_viewport=True;c.hide_render=True
scene.frame_set(1)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(out/'Iris-CoreRig.blend'),compress=True)
for c in scene.collection.children:
 if c.name.startswith('Module_') and c.name not in ('Module_Body','Module_Hands','Module_Tights','Module_Face'):
  c.hide_viewport=True;c.hide_render=True
bpy.ops.wm.save_as_mainfile(filepath=str(out/'Iris-CoreBody.blend'),compress=True)
bpy.ops.export_scene.gltf(filepath=str(out/'Iris-CoreRig.glb'),export_format='GLB',export_skins=True,export_morph=True,export_animations=False,export_yup=True,export_cameras=False)
manifest={
 'skeleton':'Iris','version':'13.0','deform_bones':[b.name for b in arm.bones if b.use_deform],
 'control_bones':[b.name for b in arm.bones if not b.use_deform],
 'ik':{'hands':['CTRL_Hand.L','CTRL_Hand.R'],'feet':['CTRL_Foot.L','CTRL_Foot.R'],
       'elbow_poles':['CTRL_ElbowPole.L','CTRL_ElbowPole.R'],'knee_poles':['CTRL_KneePole.L','CTRL_KneePole.R']},
 'module_slots':rig['module_slots'],
 'controller_bones':['CTRL_Root','CTRL_Hips','CTRL_Spine','CTRL_Chest','CTRL_Head','CTRL_Clavicle.L','CTRL_Clavicle.R','CTRL_Hand.L','CTRL_Hand.R','CTRL_Foot.L','CTRL_Foot.R','CTRL_Toe.L','CTRL_Toe.R'],
 'constraints':['arm_ik','leg_ik','clavicle_copy_rotation','toe_copy_rotation','spine_limits']
}
(out/'skeleton.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
(out/'README.txt').write_text('Iris CoreRig\n\nThe existing Iris FK bones are the deform layer. CTRL_* bones are non-deforming controls. IK targets and pole targets drive arms and legs. Replaceable modules use the same deform layer and do not own or modify the core skeleton. Hide all Module_* collections except Body, Hands, Tights and Face to inspect the core body.\n',encoding='utf8')
print('CORE',len(manifest['deform_bones']),len(manifest['control_bones']),len(scene.objects))
