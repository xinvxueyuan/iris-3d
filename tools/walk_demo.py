import bpy, math, os, sys
from pathlib import Path
from mathutils import Vector

argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ['full']
mode=argv[0] if argv else 'full'
def option(name,default):
    return Path(argv[argv.index(name)+1]) if name in argv else default
preview_frame=int(argv[argv.index('--frame')+1]) if '--frame' in argv else None
root=Path(__file__).resolve().parents[1]
if mode=='full':
    source=option('--source',root/'assets/V33/Core/Iris-Production-V33.blend')
    out=option('--out',root/'build/Iris-Walk-Full')
    title='Iris Full Walk'
else:
    source=option('--source',root/'assets/V33/Core/Iris-Production-V33.blend')
    out=option('--out',root/'build/Iris-Walk-Core')
    title='Iris Core Walk'
if '--execute' not in argv:
    print('Preview only',source,out,'Pass --execute to render.')
    raise SystemExit(0)
if out.exists(): raise SystemExit(f'Output exists: {out}')
out.mkdir(parents=True)
bpy.ops.wm.open_mainfile(filepath=str(source))
scene=bpy.context.scene
rig=bpy.data.objects.get('Iris') or next(o for o in scene.objects if o.type=='ARMATURE')
# Body only: keep the core collections visible and hide optional modules.
if mode=='core':
    for o in scene.objects:
        if o.type == 'MESH':
            o.hide_render = o.name in ('Costume','Skirt')
    for c in scene.collection.children:
        if c.name.startswith('Module_') and c.name not in ('Module_Body','Module_Hands','Module_Tights','Module_Face','Module_Hair','Module_Wisps'):
            c.hide_render=True
# Camera
if scene.camera:
    cam=scene.camera
else:
    bpy.ops.object.camera_add(location=(0,-4,1.0));cam=bpy.context.object;scene.camera=cam
cam.data.type='ORTHO';cam.data.ortho_scale=1.88
cam.location=(0,-4.2,0.92)
cam.rotation_euler=(Vector((0,0,.88))-cam.location).to_track_quat('-Z','Y').to_euler()
# clean previous actions
if rig.animation_data:rig.animation_data_clear()
scene.frame_start=preview_frame or 1;scene.frame_end=preview_frame or 48;scene.render.fps=24
scene.render.engine='BLENDER_WORKBENCH'
scene.display.shading.light='STUDIO'
scene.display.shading.color_type='MATERIAL'
scene.display.shading.show_shadows=True
scene.display.shading.show_cavity=True
scene.display.shading.cavity_type='BOTH'
scene.render.resolution_x=480;scene.render.resolution_y=720;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';(out/'frames').mkdir(exist_ok=True);scene.render.filepath=str(out/'frames'/'frame_')
scene.world=bpy.data.worlds.new(title)
scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.47,.55,.72,1)
scene.world.node_tree.nodes['Background'].inputs[1].default_value=.55
for loc,energy,color,size in [((-2,-3,3),900,(1,.9,.86),4),((2,-1,2),650,(.78,.84,1),3),((0,2,3),700,(1,.86,.8),3)]:
    bpy.ops.object.light_add(type='AREA',location=loc)
    l=bpy.context.object;l.data.energy=energy;l.data.color=color;l.data.shape='DISK';l.data.size=size
    l.rotation_euler=(Vector((0,0,.8))-l.location).to_track_quat('-Z','Y').to_euler()
# walk pose helpers
def pb(name):return rig.pose.bones.get(name)
def key(name,frame,rot=(0,0,0),loc=None):
    b=pb(name)
    if not b:return
    b.rotation_mode='XYZ';b.rotation_euler=rot
    b.keyframe_insert('rotation_euler',frame=frame,group=name)
    if loc is not None:
        b.location=loc;b.keyframe_insert('location',frame=frame,group=name)
def walk(frame):
    # two steps per 48 frames, loop seamless
    a=2*math.pi*(frame-1)/48
    bob=.018*(1-math.cos(2*a))
    sway=.045*math.sin(a)
    key('Hips',frame,rot=(0,sway,0),loc=(0,0,bob))
    key('Spine',frame,rot=(0,-sway*.38,0))
    key('Chest',frame,rot=(0,-sway*.26,0))
    key('Head',frame,rot=(0,sway*.18,0))
    # opposite leg swing around local X with knee flexion
    for side,sg in [('L',1),('R',-1)]:
        phase=a if side=='L' else a+math.pi
        swing=.38*math.sin(phase)
        knee=.34*max(0,-math.sin(phase))
        ankle=-.22*math.sin(phase)-.12*knee
        key('UpperLeg.'+side,frame,rot=(swing,0,0))
        key('LowerLeg.'+side,frame,rot=(knee,0,0))
        key('Foot.'+side,frame,rot=(ankle,0,0))
        key('Toes.'+side,frame,rot=(-ankle*.45,0,0))
        # arm swing opposite the leg
        arm=-.30*math.sin(phase)
        elbow=.12*max(0,-math.sin(phase))
        key('UpperArm.'+side,frame,rot=(0,arm,0))
        key('LowerArm.'+side,frame,rot=(0,arm*.38+elbow,0))
        key('Hand.'+side,frame,rot=(0,0,arm*.18))
    # light head tilt and breathing
    key('Neck',frame,rot=(0,sway*.18,.016*math.sin(2*a)))
for f in range(scene.frame_start,scene.frame_end+1):
    walk(f)
scene.frame_set(preview_frame or 1)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(out/(('Iris-Walk-Full' if mode=='full' else 'Iris-Walk-Core')+'.blend')),compress=True)
bpy.ops.render.render(animation=True)
print('WALK',mode,out,flush=True)
