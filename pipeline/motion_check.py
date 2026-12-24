import sys, pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from collision import prepare_collision, hand_intersections
motion = sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'Check'
assert motion in ('Check','Reach','Hands')
import bpy,os,math
from mathutils import Vector
sys.path[:0]=[os.path.abspath('work/mmd'),os.path.abspath('work/deps')]
import mmd_tools
mmd_tools.register()
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
path=os.path.abspath('outputs/Iris-V11/MMD/')
assert bpy.ops.mmd_tools.import_model(filepath=path+'/Iris_Physics.pmx',scale=.08,rename_bones=False,clean_model=False,remove_doubles=False,log_level='WARNING')=={'FINISHED'}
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
assert bpy.ops.mmd_tools.import_vmd(filepath=path+'/'+motion+'.vmd',scale=.08,bone_mapper='PMX',use_nla=False,log_level='WARNING')=={'FINISHED'}
def pose(f):
 scene.frame_set(f);bpy.context.view_layer.update()
 print('FRAME',f,[(n,tuple(round(v,4) for v in rig.pose.bones[n].head)) for n in ('右手首','右足首','右足ＩＫ','左足首')],[(k.name,round(k.value,2)) for k in mesh.data.shape_keys.key_blocks if k.value>.01],flush=True)

for t in ['model','bones','morphs','textures']:
 result=getattr(bpy.ops.mmd_tools,'validate_'+t)()
 print("VALIDATE",t,result,scene.mmd_validation_results,flush=True)
assert bpy.ops.mmd_tools.sdef_bind(mode='2')=={'FINISHED'}
assert bpy.ops.mmd_tools.build_rig()=={'FINISHED'}
scene.frame_start=1;scene.frame_end=133;scene.render.fps=30;scene.render.use_persistent_data=True
scene.cycles.samples=1
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGB'
scene.render.image_settings.compression=10
os.makedirs('work/frames',exist_ok=True)
# Sample the evaluated pose after VMD, IK and rigid bodies, in armature space.
import json
with open('work/bone-map.json',encoding='utf8') as f:
 bone_map=json.load(f)
samples=[]
overlaps=[]
finger_check=hand_intersections(mesh)
finger_hits=[]
check=prepare_collision(mesh)
if motion=='Reach':
 cam.data.ortho_scale=1.64
 cam.location.z=.735
D=[];peaks={}
for f in range(1,134):
 scene.frame_set(f);bpy.context.view_layer.update()
 for side in '左右':
  D.append((rig.pose.bones[side+'足首'].head-rig.pose.bones[side+'足ＩＫ'].head).length/.08)
 for k in mesh.data.shape_keys.key_blocks:peaks[k.name]=max(peaks.get(k.name,0),k.value)
 for b in rig.pose.bones:
  assert math.isfinite(b.head.length) and b.head.length<4,(f,b.name)
 overlaps.append(check())
 finger_hits.append(finger_check())
 evaluated=rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
 bones={}
 for source,dest in bone_map.items():
  joint=evaluated.pose.bones[source]
  delta=joint.matrix @ joint.bone.matrix_local.inverted()
  # VMD import uses 0.08 Blender units per MMD unit; the generic rig uses 0.1.
  delta.translation*=1.25
  bones[dest]=[list(row) for row in delta]
 facial={k.name:k.value for k in mesh.data.shape_keys.key_blocks if k.name!='Basis' and not k.name.startswith('mmd_')}
 samples.append([bones,facial])
 if motion=='Check' and os.getenv('IRIS_FRAMES') and (f-1)%3==0:
  scene.cycles.samples=1
  render('work/frames/v11-%03d'%((f-1)//3),432,540)
 if motion=='Hands':
  if f==22:
   cam.location=(.426,-.5,.806);cam.data.ortho_scale=.16
   scene.cycles.samples=4
   render('outputs/Iris-V11/Hands',680,540)
 elif f==(84 if motion=='Check' else 31):
  scene.cycles.samples=5
  render('outputs/Iris-V11/'+('Motion' if motion=='Check' else motion),800,1000)
 if f==1 and motion=='Check':
  scene.cycles.samples=5
  render('outputs/Iris-V11/MMD-A',800,1000)
assert max(D)<.01, max(D)
if motion=='Check':assert all(peaks[n]>.9 for n in ['まばたき','ウィンク','あ','い','う','え','お'])
elif motion=='Reach':assert all(peaks[n]>.7 for n in ['まばたき','にっこり','じと目','なごみ'])
assert len(samples)==133 and len(bones)==76 and len(facial)==22
with open(f'work/{motion}-pose.json','w',encoding='utf8') as f:
 json.dump(samples,f,ensure_ascii=False,allow_nan=False)
print('COLLISIONS',sum(n>0 for n in overlaps),max(overlaps),overlaps.index(max(overlaps)),flush=True)
print('HAND HITS',sum(n>0 for n in finger_hits),max(finger_hits),flush=True)
assert not any(finger_hits), (motion, 'hand intersections', finger_hits)
assert not any(overlaps), (motion, 'skirt intersections', overlaps)
print('COMPLETE',max(D),peaks,flush=True)
