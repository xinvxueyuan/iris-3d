"""Read the GLB back, then compare FK joints and morph weights against solved frames."""
from pathlib import Path
import sys
motion = sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'Check'
assert motion in ('Check','Reach','Hands')

import bpy, json, math, os
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collision import prepare_collision, hand_intersections
folder = Path("outputs/Iris-V12").resolve()
samples = json.loads(Path(f"work/{motion}-pose.json").read_text(encoding="utf8"))
labels = json.loads(Path("work/expressions.json").read_text(encoding="utf8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps=30
assert bpy.ops.import_scene.gltf(filepath=str(folder/f"Universal/Iris-{motion}.glb"))=={"FINISHED"}
rig=next(o for o in scene.objects if o.type=='ARMATURE')
face=next(o for o in scene.objects if o.type=='MESH' and o.data.shape_keys)
shapes=face.data.shape_keys.key_blocks
print("Actions",[(a.name,tuple(a.frame_range)) for a in bpy.data.actions],flush=True)
start=int(rig.animation_data.action.frame_range[0]) if rig.animation_data.action else 0
check=prepare_collision(bpy.data.objects['Body'],bpy.data.objects['Skirt'])
errors={}
overlaps=[]
finger_test=hand_intersections(bpy.data.objects['Body'])
hits=[]
worst=0
for f,(pose,expected) in enumerate(samples):
    scene.frame_set(start+f)
    overlaps.append(check())
    hits.append(finger_test())
    for name in pose:
        bone=rig.pose.bones[name]
        target=Matrix(pose[name]) @ bone.bone.head_local
        error=(bone.head-target).length
        errors[name]=max(errors.get(name,0),error)
    for name,key in labels.items():
        worst=max(worst,abs(shapes[name].value-expected[key]))
print('Max joint error (m)',sorted(errors.items(),key=lambda kv:-kv[1])[:8],flush=True)
print('Max morph error',worst,flush=True)
print('GLB intersecting frames',sum(n>0 for n in overlaps))
print('GLB HAND HITS',sum(n>0 for n in hits),max(hits))
assert not any(hits), hits
assert not any(overlaps), overlaps
assert max(errors.values())<.0001 and worst<.001
# Render the imported animation itself, without the MMD plug-in.
scene.frame_set(start+(83 if motion=='Check' else 30))
scene.world=bpy.data.worlds.new('Sky')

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


scene.cycles.samples=5
if motion=='Reach':
 cam.location.z=.92
 cam.data.ortho_scale=2.05
if motion=='Hands':
    scene.frame_set(start+21)
    cam.location=(.528,-.7,1.008);cam.data.ortho_scale=.19
    render(str(folder/'Portable-Hands'),740,560)
else:
    render(str(folder/("Portable-Motion" if motion=="Check" else "Portable-Reach")),800,1000)

if os.getenv("IRIS_FRAMES") and motion in ("Reach","Hands"):
    prefix="hands" if motion=="Hands" else "portable"
    os.makedirs('work/frames',exist_ok=True)
    scene.cycles.samples=1
    scene.render.use_persistent_data=True
    for f in range(0,len(samples),3):
        scene.frame_set(start+f)
        render('work/frames/'+prefix+'-%03d'%(f//3),*( (576,432) if motion=='Hands' else (432,540)))
