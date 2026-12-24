"""Animate the Cycles toon rig with three solved PMX clips and check the saved poses."""
import json
import os
import sys
from pathlib import Path
import bpy
from mathutils import Matrix

sys.path.insert(0,str(Path(__file__).resolve().parent))
from collision import prepare_collision, hand_intersections

root=Path('outputs/Iris-V11').resolve()
target=root/'Universal/Iris-Toon-Motion.blend'
bpy.ops.wm.open_mainfile(filepath=str(root/'Universal/Iris-Toon.blend'))
scene=bpy.context.scene
scene.render.fps=30
scene.frame_start=1
scene.frame_end=399
scene.camera.data.ortho_scale=2.04
scene.camera.location.z=.92
scene.render.filepath='//Toon-Motion.png'
bpy.context.preferences.filepaths.save_version=0
rig=bpy.data.objects['Iris']
keys=bpy.data.objects['Expressions'].data.shape_keys.key_blocks
names=json.loads(Path('work/expressions.json').read_text(encoding='utf8'))
samples=[]
for label in ('Check','Reach','Hands'):
    scene.timeline_markers.new(label,frame=1+len(samples))
    samples.extend(json.loads(Path('work/'+label+'-pose.json').read_text(encoding='utf8')))
assert len(samples)==scene.frame_end
previous={}
for f,(matrices,face) in enumerate(samples,1):
    transforms={k:Matrix(v) for k,v in matrices.items()}
    for b in rig.pose.bones:
        # Transformations are deformation matrices in rig space, not local rotations.
        rest=b.bone.matrix_local
        delta=transforms[b.name]
        if b.parent:
            delta=transforms[b.parent.name].inverted() @ delta
        local=rest.inverted() @ delta @ rest
        pos,rot,scale=local.decompose()
        assert all(abs(s-1)<.0001 for s in scale)
        if b.name in previous and previous[b.name].dot(rot)<0:
            rot.negate()
        previous[b.name]=rot
        b.rotation_mode='QUATERNION'
        b.rotation_quaternion=rot
        b.location=pos
        b.keyframe_insert('location',frame=f,group=b.name)
        b.keyframe_insert('rotation_quaternion',frame=f,group=b.name)
    for name,src in names.items():
        key=keys[name]
        key.value=face[src]
        key.keyframe_insert('value',frame=f)
scene.frame_set(84)
bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True)
bpy.ops.wm.open_mainfile(filepath=str(target))
scene=bpy.context.scene
rig=bpy.data.objects['Iris']
keys=bpy.data.objects['Expressions'].data.shape_keys.key_blocks
collision=prepare_collision(bpy.data.objects['Body'],bpy.data.objects['Skirt'])
hand_check=hand_intersections(bpy.data.objects['Body'])
worst=0
hits=[]
for f,(pose,face) in enumerate(samples,1):
    scene.frame_set(f)
    for name,delta in pose.items():
        b=rig.pose.bones[name]
        worst=max(worst,(b.head-Matrix(delta)@b.bone.head_local).length)
    assert all(abs(keys[name].value-face[src])<1e-5 for name,src in names.items())
    if collision() or hand_check():
        hits.append(f)
print('Toon timeline: max joint error',worst,'intersections',hits,flush=True)
assert worst<.0001 and not hits
scene.render.use_persistent_data=True
def render(f,w,h,name):
    scene.frame_set(f)
    scene.render.resolution_x=w; scene.render.resolution_y=h
    scene.render.filepath=str(name)
    bpy.ops.render.render(write_still=True)

render(84,960,1200,root/'Toon-Wink.png')
render(164,960,1200,root/'Toon-Reach.png')
if os.getenv('IRIS_FRAMES'):
    scene.cycles.samples=2
    Path('work/frames').mkdir(parents=True,exist_ok=True)
    for i in range(0,399,3):
        render(i+1,480,600,Path('work/frames/toon-%03d.png'%(i//3)).resolve())
