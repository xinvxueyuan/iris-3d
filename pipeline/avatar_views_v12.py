"""Render orthographic views from the real T-pose, with the same scale per part."""
from pathlib import Path
import bpy, math
from mathutils import Vector
base=Path("outputs/Iris-V12/VRM").resolve()
out=base/'Views'
out.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(base/'Iris-T.blend'))
scene=bpy.context.scene
scene.render.use_persistent_data=True
scene.cycles.samples=4
scene.render.film_transparent=False
scene.render.image_settings.color_mode='RGB'
scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.82,.855,.94,1)
scene.world.node_tree.nodes['Background'].inputs[1].default_value=.49
for o in scene.objects:
    if o.type=='LIGHT':o.data.energy*=.83
cam=scene.camera
for label,centre,size in [('all',.825,1.82),('head',1.18,1.09),('body',.716,1.59)]:
    for ob in scene.objects:
        if ob.type!='MESH':continue
        part='head' if ob.name in ('Hair','Expressions','Ornaments') else 'body'
        ob.hide_render=label!='all' and label!=part
    cam.data.ortho_scale=size
    scene.render.resolution_x=scene.render.resolution_y=1080
    for view,a in [('front',0),('right',-math.pi/2),('back',math.pi),('left',math.pi/2)]:
        if label=='all' and view=='left':continue
        cam.location=(math.sin(a)*4,-4*math.cos(a),centre)
        cam.rotation_euler=(Vector((0,0,centre))-cam.location).to_track_quat('-Z','Y').to_euler()
        name=('view-'+('side' if view=='right' else view)) if label=='all' else label+'-'+view
        scene.render.filepath=str(out/(name+'.png'))
        bpy.ops.render.render(write_still=True)
