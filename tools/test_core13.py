import bpy, json, math
from pathlib import Path
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath='outputs/Iris-V12/Core/Iris-CoreRig.blend')
scene=bpy.context.scene;rig=bpy.data.objects['Iris']
meshes=[o for o in scene.objects if o.type=='MESH']
assert rig['module_independent'] is True
assert len([b for b in rig.data.bones if b.use_deform])==76
assert len([b for b in rig.data.bones if not b.use_deform])==17
assert all(o.get('skeleton_contract')=='Iris' for o in meshes)
# inspect core only
for c in scene.collection.children:
 if c.name.startswith('Module_') and c.name not in ('Module_Body','Module_Hands','Module_Tights','Module_Face'):
  assert c.hide_viewport
# pose hand and foot controls, evaluate constraints
bpy.context.view_layer.objects.active=rig
rig.pose.bones['CTRL_Hand.L'].location=(.08,0,.03)
rig.pose.bones['CTRL_Foot.L'].location=(.02,0,.02)
bpy.context.view_layer.update()
assert (rig.pose.bones['Hand.L'].head-rig.pose.bones['Hand.L'].tail).length>0
assert rig.pose.bones['LowerArm.L'].matrix != rig.data.bones['LowerArm.L'].matrix_local
print('CORE MODULES',[(c.name,c.hide_viewport)for c in scene.collection.children if c.name.startswith('Module_')])
print('POSE',tuple(round(x,5) for x in rig.pose.bones['Hand.L'].head),tuple(round(x,5) for x in rig.pose.bones['Foot.L'].head))
print('CONSTRAINTS',[(b.name,len(b.constraints))for b in rig.pose.bones if b.constraints])
