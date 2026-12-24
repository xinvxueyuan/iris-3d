import bpy,sys,os,math
from mathutils import Vector
sys.path[:0]=[os.path.abspath('work/mmd'),os.path.abspath('work/deps')]
import mmd_tools
mmd_tools.register()
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
path=os.path.abspath('outputs/Iris-V11/MMD/')
assert bpy.ops.mmd_tools.import_model(filepath=path+'/Iris.pmx',scale=.08,rename_bones=False,clean_model=False,remove_doubles=False,log_level='WARNING')=={'FINISHED'}
rig=next(o for o in scene.objects if o.type=='ARMATURE')
mesh=max((o for o in scene.objects if o.type=='MESH'),key=lambda o:len(o.data.vertices))
print('MODEL',len(rig.data.bones),len(mesh.data.vertices),list(mesh.data.shape_keys.key_blocks.keys()),flush=True)
print([(b.name,b.mmd_bone.name_j) for b in list(rig.pose.bones)[:10]])
bpy.ops.object.camera_add(location=(0,-4,.68))
cam=bpy.context.object;scene.camera=cam;cam.rotation_euler=(math.pi/2,0,0);cam.data.type='ORTHO';cam.data.ortho_scale=1.44
scene.render.engine='CYCLES';scene.cycles.samples=3;scene.cycles.use_denoising=True;scene.cycles.max_bounces=2
scene.view_settings.view_transform='Standard'
scene.world.color=(.32,.36,.46)
scene.world.use_nodes=True
bg=scene.world.node_tree.nodes.get('Background');bg.inputs[0].default_value=(.46,.53,.68,1);bg.inputs[1].default_value=.66
for xyz,energy in [((1,-2,3),18),((-1,-1,1),9),((0,2,3),16)]:
 bpy.ops.object.light_add(type='AREA',location=xyz)
 light=bpy.context.object;light.data.energy=energy;light.data.size=2;light.rotation_euler=(Vector((0,0,.8))-light.location).to_track_quat('-Z','Y').to_euler()
def render(name,w=650,h=800):
 scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100;scene.render.filepath=os.path.abspath(name+'.png')
 bpy.ops.render.render(write_still=True)
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True);mesh.select_set(True);bpy.context.view_layer.objects.active=rig
assert bpy.ops.mmd_tools.import_vmd(filepath=path+'/Check.vmd',scale=.08,bone_mapper='PMX',use_nla=False,log_level='WARNING')=={'FINISHED'}
def pose(f):
 scene.frame_set(f);bpy.context.view_layer.update()
 print('FRAME',f,[(n,tuple(round(v,4) for v in rig.pose.bones[n].head)) for n in ('右手首','右足首','右足ＩＫ','左足首')],[(k.name,round(k.value,2)) for k in mesh.data.shape_keys.key_blocks if k.value>.01],flush=True)
scene.frame_start=1;scene.frame_end=133;scene.render.fps=30
pose(1);scene.cycles.samples=8
scene.render.resolution_x=944;scene.render.resolution_y=1180;scene.render.resolution_percentage=100
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  s=area.spaces.active;s.overlay.show_overlays=False;s.region_3d.view_perspective='CAMERA';s.shading.type='MATERIAL'
bpy.ops.file.pack_all()
scene.render.filepath='//Iris-Check.png'
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('outputs/Iris-V11/MMD/Iris-Motion.blend'),compress=True)
pose(84);assert mesh.data.shape_keys.key_blocks['ウィンク'].value>.95
