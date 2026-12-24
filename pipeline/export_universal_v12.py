import os,sys,importlib.util,math,json
def module(name):
 spec=importlib.util.spec_from_file_location(name,'work/mmd/mmd_tools/core/'+name+'/__init__.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
pm=module('pmx')
import bpy,numpy as np
from mathutils import Vector
from collections import defaultdict
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
folder=os.path.abspath('outputs/Iris-V12')
dst=folder+'/Universal/'
os.makedirs(dst,exist_ok=True)
M=pm.load(folder+'/MMD/Iris.pmx')
def v(p):return Vector((p[0],p[2],p[1]))*.1
def a(p):return np.array(p,dtype=np.float32)[:,[0,2,1]]*.1
arm=bpy.data.armatures.new('Iris Skeleton')
rig=bpy.data.objects.new('Iris',arm);scene.collection.objects.link(rig);rig.show_in_front=True;arm.display_type='STICK'
rig.select_set(True);bpy.context.view_layer.objects.active=rig;bpy.ops.object.mode_set(mode='EDIT')
names={};rename={'Lower body':'Hips','Upper body':'Spine','Arm':'UpperArm','Elbow':'LowerArm','Twist':'UpperArmTwist','Wrist twist':'LowerArmTwist','Wrist':'Hand','Leg':'UpperLeg','Knee':'LowerLeg','Ankle':'Foot','Toe':'Toes'}
for i,b in enumerate(M.bones):
 en=b.name_e
 if en in ['Center','Groove','Waist','Eyes'] or 'IK' in en:continue
 s=en[-2:] if en.endswith(('.L','.R')) else ''
 base=en[:-2] if s else en
 name=rename.get(base,base.replace(' ',''))+s
 names[i]=name
 edit=arm.edit_bones.new(name);edit.head=v(b.location)
 j=b.displayConnection
 edit.tail=v(M.bones[j].location) if isinstance(j,int) and j>=0 else edit.head+v(j)
 if name=='Hips':edit.tail=v(M.bones[5].location)
 if name!='Root':
  pn=names.get(b.parent)
  if name=='Hips':pn='Root'
  if name=='Spine':pn='Hips'
  assert pn is not None,name
  edit.parent=arm.edit_bones[pn]
  if name.startswith(('UpperArm.','LowerArm.')):edit.parent.tail=edit.head
  if name.startswith(('UpperArmTwist','LowerArmTwist','LowerArm.','Hand.')):edit.parent.tail=edit.head
  if (edit.parent.tail-edit.head).length<1e-5:edit.use_connect=True
bpy.ops.object.mode_set(mode='OBJECT')
with open('work/bone-map.json','w',encoding='utf8') as fp:
 json.dump({M.bones[i].name:n for i,n in names.items()},fp,ensure_ascii=False)
# Geometric base, UVs and texture images are shared across targets.
tex=[]
for t in M.textures[:9]:
 img=bpy.data.images.load(t.path,check_existing=True);img.pack();tex.append(img)
mats=[];clusters=defaultdict(list);offset=0
for mi,m in enumerate(M.materials):
 tag=m.name_e.split('_')[0]
 mat=bpy.data.materials.new(m.name_e);mat.use_nodes=True
 sh=mat.node_tree.nodes['Principled BSDF'];nt=mat.node_tree
 im=nt.nodes.new('ShaderNodeTexImage');im.image=tex[m.texture];im.extension='EXTEND';im.location=(-500,280)
 nt.links.new(im.outputs['Color'],sh.inputs['Base Color'])
 sh.inputs['Roughness'].default_value={'Iris':.32,'Hair':.56,'Ribbon':.48}.get(tag,.71)
 sh.inputs['Specular IOR Level'].default_value=.17
 if m.texture==7:
  mat.surface_render_method='BLENDED'
  nt.links.new(im.outputs['Alpha'],sh.inputs['Alpha'])
 if tag=='Iris':
  nt.links.new(im.outputs['Color'],sh.inputs['Emission Color']);sh.inputs['Emission Strength'].default_value=.28
 mats.append(mat)
 group='Expressions' if tag in ['Iris','Eyes','Face','Mouth','Complexion'] else ('Hair' if tag=='Hair' else ('Skirt' if tag in ['Skirt','Belt','Lining'] else ('Body' if tag in ['Skin','Tights'] else 'Costume')))
 # keep all vertices of a morph on one mesh
 count=m.vertex_count//3
 clusters[group].append((mi,np.array(M.faces[offset:offset+count],dtype=np.int32)))
 offset+=count
verts=a([p.co for p in M.vertices]);uv=np.array([p.uv for p in M.vertices],dtype='f');uv[:,1]=1-uv[:,1]
normal=np.array([p.normal for p in M.vertices],dtype='f')[:,[0,2,1]]
moved={o.index for m in M.morphs for o in m.offsets}
assert sum(len(x) for x in clusters.values())==len(M.materials)
for group,ls in clusters.items():
 idx,rev=np.unique(np.concatenate([t.ravel() for _,t in ls]),return_inverse=True)
 faces=rev.reshape(-1,3)
 mesh=bpy.data.meshes.new(group);mesh.from_pydata(verts[idx].tolist(),[],faces.tolist());mesh.update()
 obj=bpy.data.objects.new(group,mesh);scene.collection.objects.link(obj)
 obj.parent=rig
 for i,t in ls:mesh.materials.append(mats[i])
 mesh.polygons.foreach_set('material_index',np.repeat(np.arange(len(ls),dtype='i'),[len(t) for _,t in ls]))
 mesh.polygons.foreach_set('use_smooth',np.ones(len(faces),dtype=bool))
 mesh.uv_layers.new(name='UVMap').data.foreach_set('uv',uv[idx][faces.ravel()].ravel())
 mesh.normals_split_custom_set_from_vertices(normal[idx].tolist())
 weights=defaultdict(list)
 for ii,j in enumerate(idx):
  w=M.vertices[j].weight
  if w.type==0:values=[1.]
  elif w.type==2:values=w.weights
  else:
   first=w.weights.weight if w.type==3 else w.weights[0]
   values=[first,1-first]
  for bi,wgt in zip(w.bones,values):
   if wgt>0:weights[names[bi],round(wgt,6)].append(ii)
 for (nm,w),ids in weights.items():
  g=obj.vertex_groups.get(nm) or obj.vertex_groups.new(name=nm);g.add(ids,w,'REPLACE')
 skin=obj.modifiers.new('Skin','ARMATURE');skin.object=rig;skin.use_deform_preserve_volume=True
 if group=='Expressions':
  assert moved.issubset(set(idx))
  obj.shape_key_add(name='Basis')
  for mo in M.morphs:
   key=obj.shape_key_add(name=mo.name_e.replace(' ','_'),from_mix=False)
   key.value=0.
   pos=verts[idx].copy()
   pos[np.searchsorted(idx,[o.index for o in mo.offsets])]+=a([o.offset for o in mo.offsets])
   key.data.foreach_set('co',pos.ravel())
  obj.active_shape_key_index=1
 print(group,len(mesh.vertices),len(mesh.polygons),flush=True)
print('BONES',len(names),flush=True)
scene.unit_settings.system='METRIC'
bpy.context.view_layer.update()
bpy.ops.export_scene.gltf(filepath=dst+'Iris.glb',export_format='GLB',export_animations=False,export_morph=True,export_skins=True,export_yup=True,export_cameras=False,export_lights=False)
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from glb_io import promote_skinned_meshes
promote_skinned_meshes(Path(dst)/"Iris.glb")
if hasattr(bpy.ops.export_scene,'fbx'):
 bpy.ops.export_scene.fbx(filepath=dst+'Iris.fbx',object_types={'ARMATURE','MESH'},add_leaf_bones=False,path_mode='COPY',embed_textures=True,bake_anim=False,use_mesh_modifiers=False,axis_forward='-Z',axis_up='Y')
scene.world=bpy.data.worlds.new('Studio')
bpy.ops.object.camera_add(location=(0,-4,.83))
cam=bpy.context.object;scene.camera=cam;cam.rotation_euler=(math.pi/2,0,0);cam.data.type='ORTHO';cam.data.ortho_scale=1.8
scene.render.engine='CYCLES';scene.cycles.samples=3;scene.cycles.use_denoising=True;scene.cycles.max_bounces=2
scene.view_settings.view_transform='Standard'
scene.world.color=(.32,.36,.46)
scene.world.use_nodes=True
bg=scene.world.node_tree.nodes.get('Background');bg.inputs[0].default_value=(.46,.53,.68,1);bg.inputs[1].default_value=.66
for xyz,energy in [((1,-2,3),25),((-1,-1,1),12),((0,2,3),16)]:
 bpy.ops.object.light_add(type='AREA',location=xyz)
 light=bpy.context.object;light.data.energy=energy;light.data.size=2;light.rotation_euler=(Vector((0,0,.8))-light.location).to_track_quat('-Z','Y').to_euler()
def render(name,w=650,h=800):
 scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100;scene.render.filepath=os.path.abspath(name+'.png')
 bpy.ops.render.render(write_still=True)

scene.render.resolution_x=880;scene.render.resolution_y=1100;scene.render.resolution_percentage=100
scene.cycles.samples=6;scene.render.filepath='//Iris-Studio.png'
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  sp=area.spaces.active;sp.overlay.show_overlays=False;sp.region_3d.view_perspective='CAMERA';sp.shading.type='MATERIAL'
bpy.ops.object.select_all(action='DESELECT')
e=bpy.data.objects['Expressions'];e.select_set(True);bpy.context.view_layer.objects.active=e
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=dst+'Iris.blend',compress=True)
render(folder+'/Universal-A',880,1100)
cam.location=(1.85,-3.55,1.407)
cam.rotation_euler=(Vector((0,0,1.407))-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.ortho_scale=.58
render(folder+'/Neck',740,740)
cam.location=(-1.4,3.8,.845)
cam.rotation_euler=(Vector((0,0,.845))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.ortho_scale=1.84
render(folder+'/Back',720,900)
cam.location=(0,-4,1.451)
cam.rotation_euler=(math.pi/2,0,0);cam.data.ortho_scale=.447
for key in ['Grin','Half_lids','Frown']:
 k=e.data.shape_keys.key_blocks[key];k.value=1
 render(folder+'/'+key,540,540)
 k.value=0
