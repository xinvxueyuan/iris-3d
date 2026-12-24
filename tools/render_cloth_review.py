"""Render fixed garment views for comparing Core material revisions."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
for name in ('source', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--region', choices=('cloth', 'skin'), default='cloth')
parser.add_argument('--view', default='all', help='Render one named view or all views')
parser.add_argument('--flat-skin', action='store_true', help='Diagnostic flat skin albedo')
parser.add_argument('--hand-albedo', type=Path, help='Review a replacement hand color texture')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
if not args.execute:
    print('CLOTH_REVIEW_PLAN', str(args.output))
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
scene = bpy.context.scene
if args.hand_albedo:
    if not args.hand_albedo.is_file():
        raise SystemExit('Hand albedo missing')
    tree = bpy.data.materials['Skin_8'].node_tree
    shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    texture = shader.inputs['Base Color'].links[0].from_node
    texture.image = bpy.data.images.load(str(args.hand_albedo.resolve()), check_existing=False)
    texture.image.colorspace_settings.name = 'sRGB'
if args.flat_skin:
    for name in ('Complexion_0', 'Skin_3', 'Skin_8'):
        tree = bpy.data.materials[name].node_tree
        shader = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
        for link in list(shader.inputs['Base Color'].links):
            tree.links.remove(link)
        shader.inputs['Base Color'].default_value = (.72, .53, .48, 1)
for obj in scene.objects:
    if obj.type in {'LIGHT', 'CAMERA'}:
        obj.hide_render = True
    if obj.type == 'ARMATURE':
        obj.data.pose_position = 'REST'
    if obj.type == 'MESH' and all(m and m.name.startswith('Hair_') for m in obj.data.materials):
        obj.hide_render = True
scene.render.engine = 'CYCLES'; scene.cycles.device = 'CPU'
scene.render.threads_mode = 'FIXED'; scene.render.threads = 12
scene.render.resolution_x = 768; scene.render.resolution_y = 768
scene.render.resolution_percentage = 100; scene.render.image_settings.file_format = 'PNG'
scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'None'
scene.view_settings.exposure = 0
scene.world = bpy.data.worlds.new('Cloth review world'); scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.24, .24, .24, 1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .35
data = bpy.data.cameras.new('Cloth review'); camera = bpy.data.objects.new('Cloth review', data)
scene.collection.objects.link(camera); data.type = 'ORTHO'; scene.camera = camera
lights = []
for name, energy, sx, sy in [('Key', 5, .22, .85), ('Rim', 3, .16, .65), ('Fill', 1, .75, .75)]:
    light = bpy.data.lights.new(name, 'AREA'); light.shape = 'RECTANGLE'
    light.size = sx; light.size_y = sy; light.energy = energy
    obj = bpy.data.objects.new(name, light); scene.collection.objects.link(obj); lights.append(obj)
args.output.mkdir(parents=True)
views = [
        ('blouse', (0, -.06, 1.16), (1, -2, .3), .30),
        ('skirt', (0, .08, .85), (1, 2, .3), .42),
        ('wide', (0, 0, 1.0), (1, -2, .3), 1.15)]
if args.region == 'skin':
    views = [('face', (0, -.085, 1.48), (.3, -2, .2), .23),
             ('neck', (0, -.05, 1.36), (.6, -2, .3), .17),
             ('hand', (.48, 0, 1.0), (.6, -2, .3), .18),
             ('wide', (0, -.03, 1.32), (.6, -2, .3), .65)]
for name, target, offset, scale in views:
    if args.view != 'all' and name != args.view:
        continue
    target = Vector(target); offset = Vector(offset).normalized()
    camera.location = target + offset * 2
    camera.rotation_euler = (-offset).to_track_quat('-Z', 'Y').to_euler()
    data.ortho_scale = scale
    for obj, delta in zip(lights, [( .6, -.8 if offset.y < 0 else .8, .6),
                                  (-.5, -.4 if offset.y < 0 else .4, .45),
                                  (.1, -1 if offset.y < 0 else 1, .1)]):
        obj.location = target + Vector(delta)
        obj.rotation_euler = (target - obj.location).to_track_quat('-Z', 'Y').to_euler()
    scene.cycles.samples = 32 if name != 'wide' else 12
    scene.cycles.use_denoising = name == 'wide'
    scene.render.filepath = str((args.output / (name + '.png')).resolve())
    bpy.ops.render.render(write_still=True)
