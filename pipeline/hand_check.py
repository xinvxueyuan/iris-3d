"""Exercise the actual exported Blender skin without an external motion."""
import math
from pathlib import Path
import bpy
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree

folder=Path('outputs/Iris-V11').resolve()
bpy.ops.wm.open_mainfile(filepath=str(folder/'Universal/Iris.blend'))
scene=bpy.context.scene
rig=bpy.data.objects['Iris']
body=bpy.data.objects['Body']
for o in scene.objects:
    if o.type=='MESH' and o!=body:o.hide_render=True
scene.render.resolution_x=720
scene.render.resolution_y=530
scene.render.use_persistent_data=True
scene.cycles.samples=4
cam=scene.camera
cam.data.ortho_scale=.167
arm=Vector((.8,0,-.6))
axis=Vector((-.6,0,-.8))
front=Vector((0,-1,0))

def show(label,angle,center):
    target=Vector((.4912,-.0054,1.0237))+arm*center
    cam.location=target+front*math.cos(angle)+axis*math.sin(angle)
    cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath=str(folder/(label+'.png'))
    bpy.ops.render.render(write_still=True)

def pose(curl,side):
    for finger,n in enumerate(('Index','Middle','Ring','Little','Thumb')):
        for j in range(3):
            b=rig.pose.bones[n+str(j+1)+side]
            s=1 if side=='.L' else -1
            bend=Vector((-.6,0,-.8*s))
            if finger==4:bend=Vector((.07,0,-s))
            local=b.bone.matrix_local.to_3x3().inverted()@bend
            degrees=([56+finger*3,81,54] if finger!=4 else [29,34,26])[j]
            b.rotation_mode='QUATERNION'
            b.rotation_quaternion=Quaternion(local,math.radians(degrees)*curl)

def intersections(side):
    ob=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    vertices=ob.data.vertices
    sign=1 if side=='.L' else -1
    tri=[tuple(p.vertices) for p in ob.data.polygons if vertices[p.vertices[0]].co.x*sign>.39]
    tree=BVHTree.FromPolygons([v.co for v in vertices],tri,all_triangles=True)
    return [(i,j) for i,j in tree.overlap(tree) if i<j and not set(tri[i]).intersection(tri[j])]

show('Palm',.12,.05)
show('Nails',3.25,.05)
for i in range(11):
    for side in ['.L','.R']:pose(i/10,side)
    bpy.context.view_layer.update()
    counts=[len(intersections(s)) for s in ('.L','.R')]
    print('HAND',i,*counts,flush=True)
    assert not any(counts), (i,counts)
    if i==5:show('Bend',-.7,.05)
    if i==10:show('Grip',-1.06,.04)
