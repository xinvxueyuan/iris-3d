from pathlib import Path
import sys, bpy, addon_utils, math
sys.path.insert(0,str(Path('work/vrm-addon').resolve()))
assert addon_utils.enable('VRM_Addon_for_Blender-release',default_set=True,persistent=False)

out=Path('outputs/Iris-V12/VRM').resolve()
res=bpy.ops.import_scene.vrm(filepath=str(out/'Iris.vrm'),use_addon_preferences=False,enable_mtoon_outline_preview=False)
assert res=={'FINISHED'},res
scene=bpy.context.scene
for ob in list(scene.objects):
    if ob.name in ('Cube','Camera','Light') and not ob.parent:bpy.data.objects.remove(ob,do_unlink=True)
assert len([o for o in scene.objects if o.type=='MESH'])==6
arm=next(o for o in scene.objects if o.type=='ARMATURE')
ext=arm.data.vrm_addon_extension
vrm=ext.vrm1
print('META',vrm.meta.vrm_name,[a.value for a in vrm.meta.authors])
mapped=[b.node.bone_name for b in vrm.humanoid.human_bones.human_bone_name_to_human_bone().values() if b.node.bone_name]
errors=vrm.humanoid.human_bones.error_messages()
print('VRM 1 mappings',len(mapped),len(set(mapped)),list(errors))
assert len(set(mapped))==len(mapped)==53 and not errors
print('HUMAN',vrm.humanoid.human_bones.hips.node.bone_name,vrm.humanoid.human_bones.head.node.bone_name)
print('SPRINGS',len(ext.spring_bone1.springs),len(ext.spring_bone1.colliders))
print('EXP',len(vrm.expressions.custom),len(vrm.expressions.preset.blink.morph_target_binds))
print('MESHES',[(o.name,len(o.data.vertices)) for o in scene.objects if o.type=='MESH'])
print('MTOON',sum(m.vrm_addon_extension.mtoon1.enabled for m in bpy.data.materials))
assert len(ext.spring_bone1.springs)==14 and len(ext.spring_bone1.colliders)==9
assert len(vrm.expressions.custom)==7
assert len(vrm.expressions.preset.blink.morph_target_binds)==1
assert len(vrm.expressions.preset.aa.morph_target_binds)==1
assert sum(m.vrm_addon_extension.mtoon1.enabled for m in bpy.data.materials)==22
bpy.context.preferences.filepaths.save_version=0
assert vrm.meta.authors[0].value.strip()
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        space=area.spaces.active
        space.overlay.show_overlays=False
        space.region_3d.view_location=(0,0,.84)
        space.region_3d.view_distance=2.85
        space.region_3d.view_rotation=(.70710678,.70710678,0,0)
        space.region_3d.view_perspective='ORTHO'
        space.shading.type='MATERIAL'
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(out/'Iris-VRM.blend'),compress=True)
