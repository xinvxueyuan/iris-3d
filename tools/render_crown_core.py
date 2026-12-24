"""Render the Core Hair_3 surface in rest coordinates for UV review."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output exists')
if not args.execute:
    print(f'Preview only: render {args.source} into {args.output}. Pass --execute.')
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
material = bpy.data.materials['Hair_3']
vertices, faces, uv_faces, normal_uv_faces = [], [], [], []
for obj in list(bpy.data.objects):
    if obj.type != 'MESH':
        continue
    slots = {i for i,m in enumerate(obj.data.materials) if m == material}
    if not slots:
        continue
    mesh = obj.data
    uv = mesh.uv_layers['UVMap'].data
    normal_uv = mesh.uv_layers['UV_PBR'].data
    mapping = {}
    for poly in mesh.polygons:
        if poly.material_index not in slots:
            continue
        face = []
        for loop in poly.loop_indices:
            index = mesh.loops[loop].vertex_index
            if index not in mapping:
                mapping[index] = len(vertices)
                vertices.append(tuple(mesh.vertices[index].co))
            face.append(mapping[index])
        faces.append(face)
        uv_faces.append([tuple(uv[loop].uv) for loop in poly.loop_indices])
        normal_uv_faces.append([tuple(normal_uv[loop].uv) for loop in poly.loop_indices])
for obj in bpy.data.objects:
    obj.hide_render = True
mesh = bpy.data.meshes.new('Crown review')
mesh.from_pydata(vertices, [], faces)
mesh.update()
obj = bpy.data.objects.new('Crown review', mesh)
bpy.context.scene.collection.objects.link(obj)
mesh.materials.append(material)
layer = mesh.uv_layers.new(name='UVMap')
normal_layer = mesh.uv_layers.new(name='UV_PBR')
for poly, coords, normal_coords in zip(mesh.polygons, uv_faces, normal_uv_faces):
    poly.use_smooth = True
    for loop, uv in zip(poly.loop_indices, coords):
        layer.data[loop].uv = uv
    for loop, uv in zip(poly.loop_indices, normal_coords):
        normal_layer.data[loop].uv = uv
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 8
scene.cycles.use_denoising = True
scene.render.resolution_x = 700
scene.render.resolution_y = 600
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = 'Standard'
scene.view_settings.exposure = -.6
scene.world = bpy.data.worlds.new('Review world')
scene.world.color = (.3,.34,.45)
center = sum((Vector(v) for v in vertices), Vector()) / len(vertices)
for loc, energy, size in [((1,-2,3), 100, 2), ((-2,1,2), 120, 2)]:
    bpy.ops.object.light_add(type='AREA', location=center + Vector(loc))
    light = bpy.context.object
    light.data.energy = energy
    light.data.size = size
    light.rotation_euler = (center-light.location).to_track_quat('-Z','Y').to_euler()
cam_data = bpy.data.cameras.new('Crown camera')
cam = bpy.data.objects.new('Crown camera', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.type = 'ORTHO'
cam_data.ortho_scale = .42
args.output.mkdir(parents=True)
for name, direction in [('front',(0,-3,1)), ('side',(3,0,1))]:
    cam.location = center + Vector(direction)
    cam.rotation_euler = (center-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath = str((args.output/f'{name}.png').resolve())
    bpy.ops.render.render(write_still=True)
