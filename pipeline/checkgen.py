import bpy,sys,os,math
from mathutils import Vector
folder=os.path.abspath('outputs/Iris-V11/Universal')
for ext in ['glb','fbx','blend']:
 bpy.ops.wm.read_factory_settings(use_empty=True)
 p=folder+'/Iris.'+ext
 if ext=='glb':bpy.ops.import_scene.gltf(filepath=p)
 if ext=='fbx':bpy.ops.import_scene.fbx(filepath=p,use_image_search=False)
 if ext=='blend':bpy.ops.wm.open_mainfile(filepath=p)
 scene=bpy.context.scene
 rig=next(o for o in scene.objects if o.type=='ARMATURE')
 mesh=[o for o in scene.objects if o.type=='MESH' and o.find_armature()]
 keys=[o for o in mesh if o.data.shape_keys]
 print('CHECK',ext,len(rig.data.bones),len(mesh),len(keys),[(o.name,len(o.data.shape_keys.key_blocks)) for o in keys],flush=True)
 print([(i.name,bool(i.packed_file),i.filepath,i.size[:]) for i in bpy.data.images if i.type=='IMAGE'],flush=True)
 print('HEAD',rig.pose.bones['Head'].head,'NECK',rig.pose.bones['Neck'].head)
 # FBX may create several image datablocks for the same colour/alpha map.
 images={i.name.split('.')[0] for i in bpy.data.images if i.type=='IMAGE' and i.packed_file and i.size[0]}
 assert images=={'face','fleece','iris','pearl','strands','swatches','voile','wisps','hands'},images
 assert len(rig.data.bones)==76 and len(mesh)==5
 face=max(keys,key=lambda o:len(o.data.vertices))
 ks=face.data.shape_keys.key_blocks
 print('KEYS',list(ks.keys()),flush=True)
 assert len(ks)==23
 def points(o):
  bpy.context.view_layer.update()
  e=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
  return [e.matrix_world @ v.co for v in e.data.vertices]
 before=points(face)
 r=rig.pose.bones['Head'];r.rotation_mode='XYZ';r.rotation_euler.x=math.radians(8)
 moved=points(face);jump=max((v-w).length for v,w in zip(before,moved))
 r.rotation_euler.x=0
 next(k for k in ks if k.name.endswith("Blink")).value=1
 blink=points(face);shift=max((v-w).length for v,w in zip(before,blink))
 print('DRIVE',ext,jump,shift,flush=True)
 assert jump>.002 and shift>.002
