"""Render PMX garment color/UV review views with simplified Blender shading."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
for name in ('model', 'mmd-tools', 'deps', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--region', choices=('cloth', 'skin', 'head'), default='cloth')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.exists() for p in (args.model, args.mmd_tools / '__init__.py', args.deps)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print('MMD_CLOTH_REVIEW_PLAN', str(args.output))
    raise SystemExit(0)
sys.path[:0] = [str(args.mmd_tools.resolve().parent), str(args.deps.resolve())]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module='mmd_tools')
bpy.ops.mmd_tools.import_model(filepath=str(args.model.resolve()), scale=.1,
    types={'MESH', 'ARMATURE'}, clean_model=False, remove_doubles=False, rename_bones=False)
scene = bpy.context.scene
names = ({'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
         if args.region == 'cloth' else {'Complexion_0', 'Skin_3', 'Skin_8'})
texture_terms = ('fleece', 'voile') if args.region == 'cloth' else ('face', 'hands', 'skin-')
for obj in scene.objects:
    if obj.type == 'ARMATURE':
        obj.data.pose_position = 'REST'
for mat in bpy.data.materials:
    name = getattr(getattr(mat, 'mmd_material', None), 'name_e', '')
    image = None
    if name in names:
        image = next((n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image
                      and any(term in n.image.name.lower() for term in texture_terms)), None)
        if image is None:
            raise SystemExit(f'Missing color texture for {name}')
    mat.use_nodes = True; tree = mat.node_tree; tree.nodes.clear()
    out = tree.nodes.new('ShaderNodeOutputMaterial')
    if name.startswith('Hair'):
        transparent = tree.nodes.new('ShaderNodeBsdfTransparent')
        tree.links.new(transparent.outputs[0], out.inputs['Surface'])
    else:
        shader = tree.nodes.new('ShaderNodeBsdfPrincipled')
        shader.inputs['Base Color'].default_value = (.45, .45, .45, 1)
        shader.inputs['Roughness'].default_value = .62
        tree.links.new(shader.outputs['BSDF'], out.inputs['Surface'])
        if image:
            texture = tree.nodes.new('ShaderNodeTexImage'); texture.image = image
            tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
scene.render.engine = 'CYCLES'; scene.cycles.device = 'CPU'
scene.cycles.transparent_max_bounces = 128
scene.render.threads_mode = 'FIXED'; scene.render.threads = 12
scene.render.resolution_x = 768; scene.render.resolution_y = 768
scene.render.resolution_percentage = 100; scene.render.image_settings.file_format = 'PNG'
scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'None'
scene.world = bpy.data.worlds.new('Review world'); scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.24, .24, .24, 1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .35
data = bpy.data.cameras.new('Review'); cam = bpy.data.objects.new('Review', data)
scene.collection.objects.link(cam); data.type = 'ORTHO'; scene.camera = cam
lights = []
for name, energy, sx, sy in [('Key', 5, .22, .85), ('Rim', 3, .16, .65), ('Fill', 1, .75, .75)]:
    light = bpy.data.lights.new(name, 'AREA'); light.shape = 'RECTANGLE'
    light.size = sx; light.size_y = sy; light.energy = energy
    obj = bpy.data.objects.new(name, light); scene.collection.objects.link(obj); lights.append(obj)
args.output.mkdir(parents=True)
views = [
        ('blouse', (0, -.06, 1.16), (1, -2, .3), .30),
        ('skirt', (0, .08, .85), (1, 2, .3), .42),
        ('wide', (0, 0, 1.), (1, -2, .3), 1.15)]
if args.region == 'skin':
    views = [('face', (0, -.085, 1.48), (.3, -2, .2), .23),
             ('neck', (0, -.05, 1.36), (.6, -2, .3), .17),
             ('hand', (.48, 0, 1.), (.6, -2, .3), .18),
             ('wide', (0, -.03, 1.32), (.6, -2, .3), .65)]
elif args.region == 'head':
    views = [('front', (0, -.075, 1.51), (0, -2, .1), .32),
             ('quarter', (0, -.075, 1.51), (1, -2, .2), .32),
             ('profile', (0, -.075, 1.51), (2, 0, .1), .32),
             ('rear', (0, -.075, 1.51), (.2, 2, .3), .32)]
for name, target, offset, scale in views:
    target = Vector(target); offset = Vector(offset).normalized()
    cam.location = target + offset * 2
    cam.rotation_euler = (-offset).to_track_quat('-Z', 'Y').to_euler(); data.ortho_scale = scale
    for obj, delta in zip(lights, [(.6, -.8 if offset.y < 0 else .8, .6),
                                  (-.5, -.4 if offset.y < 0 else .4, .45),
                                  (.1, -1 if offset.y < 0 else 1, .1)]):
        obj.location = target + Vector(delta)
        obj.rotation_euler = (target - obj.location).to_track_quat('-Z', 'Y').to_euler()
    scene.cycles.samples = 24 if name != 'wide' else 12
    scene.cycles.use_denoising = name == 'wide'
    scene.render.filepath = str((args.output / (name + '.png')).resolve())
    bpy.ops.render.render(write_still=True)
