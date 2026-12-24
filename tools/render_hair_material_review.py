"""Render comparable Cycles views of the source and hair normal candidates."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
for name in ('source', 'normal-3', 'normal-6', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--closeup', action='store_true')
parser.add_argument('--prepared', action='store_true', help='Render the saved material without overrides')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.source, args.normal_3, args.normal_6)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print('HAIR_REVIEW_PLAN', str(args.output))
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
scene = bpy.context.scene
for obj in scene.objects:
    if obj.type in {'LIGHT', 'CAMERA'}:
        obj.hide_render = True
    if obj.type == 'ARMATURE':
        obj.data.pose_position = 'REST'
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 12
scene.cycles.use_denoising = True
scene.render.threads_mode = 'FIXED'
scene.render.threads = 12
scene.render.resolution_x = 640; scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False
scene.use_nodes = False
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'None'
scene.view_settings.exposure = 0
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.24, .24, .24, 1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .35
target = Vector((0, .14, 1.12))
if args.closeup:
    target += Vector((.11, -.065, 0))
    scene.render.resolution_x = 768; scene.render.resolution_y = 768
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
camera_data = bpy.data.cameras.new('Material review')
camera = bpy.data.objects.new('Material review', camera_data)
scene.collection.objects.link(camera)
camera.location = target + Vector((1.0, 1.7, .35))
camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
camera_data.type = 'ORTHO'; camera_data.ortho_scale = .55
if args.closeup:
    camera_data.ortho_scale = .13
scene.camera = camera
def area(name, offset, energy, size, size_y):
    data = bpy.data.lights.new(name, 'AREA')
    data.shape = 'RECTANGLE'; data.size = size; data.size_y = size_y; data.energy = energy
    obj = bpy.data.objects.new(name, data); scene.collection.objects.link(obj)
    obj.location = target + Vector(offset)
    obj.rotation_euler = (target - obj.location).to_track_quat('-Z', 'Y').to_euler()
area('Key strip', (.6, .8, .6), 5, .22, .85)
area('Rim strip', (-.5, .4, .45), 3, .16, .65)
area('Fill', (.1, 1., .1), 1, .75, .75)
args.output.mkdir(parents=True)
def render(name):
    scene.render.filepath = str((args.output / (name + '.png')).resolve())
    bpy.ops.render.render(write_still=True)
if args.prepared:
    render('prepared')
    raise SystemExit(0)
render('source-srgb')
for image in bpy.data.images:
    if image.name.startswith('normal_'):
        image.colorspace_settings.name = 'Non-Color'
render('linear-normal')
for name, path in [('micro-3deg', args.normal_3), ('micro-6deg', args.normal_6)]:
    image = bpy.data.images.load(str(path.resolve()), check_existing=False)
    image.colorspace_settings.name = 'Non-Color'
    for material_name in ('Hair_3', 'Hair_4'):
        tree = bpy.data.materials[material_name].node_tree
        texture = tree.nodes['NormalMap']
        texture.image = image
        if not texture.inputs['Vector'].is_linked:
            uv = tree.nodes.new('ShaderNodeTexCoord')
            scale = tree.nodes.new('ShaderNodeVectorMath'); scale.operation = 'MULTIPLY'
            scale.inputs[1].default_value = (64, 16, 1)
            tree.links.new(uv.outputs['UV'], scale.inputs[0])
            tree.links.new(scale.outputs['Vector'], texture.inputs['Vector'])
        tree.nodes['Normal Map'].inputs['Strength'].default_value = 1.
    render(name)
