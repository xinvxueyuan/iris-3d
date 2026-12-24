"""Compare PMX diffuse hair textures under a fixed Blender review light."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
for name in ('model', 'normal-texture', 'mmd-tools', 'deps', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.exists() for p in (args.model, args.normal_texture, args.mmd_tools / '__init__.py', args.deps)) \
        or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print('MMD_HAIR_REVIEW_PLAN', str(args.output))
    raise SystemExit(0)
sys.path[:0] = [str(args.mmd_tools.resolve().parent), str(args.deps.resolve())]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module='mmd_tools')
bpy.ops.mmd_tools.import_model(filepath=str(args.model.resolve()), scale=.1,
    types={'MESH', 'ARMATURE'}, clean_model=False, remove_doubles=False, rename_bones=False)
scene = bpy.context.scene
for obj in scene.objects:
    if obj.type == 'ARMATURE':
        obj.data.pose_position = 'REST'
hair = next(m for m in bpy.data.materials
            if getattr(getattr(m, 'mmd_material', None), 'name_e', '') == 'Hair_4')
source_texture = next((n.image for n in hair.node_tree.nodes
                       if n.type == 'TEX_IMAGE' and n.image and 'strands' in n.image.name.lower()), None)
if source_texture is None:
    raise SystemExit('Could not identify source hair texture')
candidate = bpy.data.images.load(str(args.normal_texture.resolve()), check_existing=False)
candidate.colorspace_settings.name = 'sRGB'
for mat in bpy.data.materials:
    mat.use_nodes = True
    tree = mat.node_tree; tree.nodes.clear()
    out = tree.nodes.new('ShaderNodeOutputMaterial')
    bsdf = tree.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (.45, .45, .45, 1)
    bsdf.inputs['Roughness'].default_value = .6
    tree.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    if mat == hair:
        image = tree.nodes.new('ShaderNodeTexImage')
        image.image = source_texture
        tree.links.new(image.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = .38
        hair_image_node = image
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'; scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.render.threads_mode = 'FIXED'; scene.render.threads = 12
scene.render.resolution_x = 768; scene.render.resolution_y = 768
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'None'
scene.world = bpy.data.worlds.new('Review world')
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.24, .24, .24, 1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .35
target = Vector((.11, .075, 1.12))
camera_data = bpy.data.cameras.new('Review camera')
camera = bpy.data.objects.new('Review camera', camera_data); scene.collection.objects.link(camera)
camera.location = target + Vector((1, 1.7, .35))
camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
camera_data.type = 'ORTHO'; camera_data.ortho_scale = .13; scene.camera = camera
for name, offset, energy, sx, sy in [
        ('Key', (.6, .8, .6), 5, .22, .85), ('Rim', (-.5, .4, .45), 3, .16, .65),
        ('Fill', (.1, 1, .1), 1, .75, .75)]:
    light = bpy.data.lights.new(name, 'AREA'); light.shape = 'RECTANGLE'
    light.size = sx; light.size_y = sy; light.energy = energy
    obj = bpy.data.objects.new(name, light); scene.collection.objects.link(obj)
    obj.location = target + Vector(offset)
    obj.rotation_euler = (target - obj.location).to_track_quat('-Z', 'Y').to_euler()
args.output.mkdir(parents=True)
for name, image in [('source', source_texture), ('candidate', candidate)]:
    hair_image_node.image = image
    scene.render.filepath = str((args.output / (name + '.png')).resolve())
    bpy.ops.render.render(write_still=True)
