"""Render small, matched views of an optional complexion patch."""
import argparse
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

p = argparse.ArgumentParser()
for name in ('source', 'patch', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
if not a.execute:
    raise SystemExit('Preview only')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
obj = bpy.data.objects['Module_Face_Expressions']
mesh = obj.data
keys = mesh.shape_keys.key_blocks
basis = np.array([v.co[:] for v in keys[0].data], np.float32)
with np.load(a.patch, allow_pickle=False) as p:
    pos, delta, nd = p['positions'], p['delta'], p['normal_delta']
lookup = {tuple(v.round(6)): i for i, v in enumerate(pos)}
changes = {i: lookup[tuple(v.round(6))] for i, v in enumerate(basis)
           if tuple(v.round(6)) in lookup}
if len(set(changes.values())) != len(pos):
    raise RuntimeError('Patch does not match the source')
for ob in bpy.context.scene.objects:
    if ob.type == 'MESH':
        ob.hide_render = ob != obj
scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = 'BOTH'
scene.render.resolution_x, scene.render.resolution_y = 640, 400
scene.render.resolution_percentage = 100
cam = bpy.data.objects.new('Orbit review', bpy.data.cameras.new('Orbit review'))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = 'ORTHO'
cam.data.ortho_scale = .19
target = Vector((0, -.10, 1.483))
a.output.mkdir(parents=True)
for mode in ('before', 'after'):
    if mode == 'after':
        corners = np.empty(len(mesh.loops)*3, np.float32)
        mesh.corner_normals.foreach_get('vector', corners)
        corners = corners.reshape(-1,3)
        for loop in mesh.loops:
            j = changes.get(loop.vertex_index)
            if j is not None:
                n = corners[loop.index] + nd[j]
                corners[loop.index] = n/max(np.linalg.norm(n), 1e-15)
        for key in keys:
            co = np.empty(len(key.data)*3, np.float32)
            key.data.foreach_get('co', co)
            co = co.reshape(-1,3)
            for i, j in changes.items():
                co[i] += delta[j]
            key.data.foreach_set('co', co.ravel())
        mesh.update()
        mesh.normals_split_custom_set(corners.tolist())
    for view, direction in [('front', (0,-2,0)), ('quarter', (.7,-2,.15))]:
        cam.location = target + Vector(direction)
        cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath = str((a.output/f'{mode}-{view}.png').resolve())
        bpy.ops.render.render(write_still=True)
