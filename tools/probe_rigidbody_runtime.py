"""Check whether sequential background frame_set advances Blender rigid bodies.

Run in a disposable Blender process. No files are written.
"""
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_uv_sphere_add(radius=.1, location=(0,0,5))
body=bpy.context.object
bpy.ops.rigidbody.object_add()
body.rigid_body.type='ACTIVE'
scene=bpy.context.scene
scene.frame_start=1; scene.frame_end=30
positions=[]
for frame in range(1,21):
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    evaluated=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    positions.append(round(evaluated.matrix_world.translation.z,6))
print('RIGID_RUNTIME_PROBE',{'first':positions[0],'last':positions[-1],
                             'gravity':list(scene.gravity),'positions':positions})
