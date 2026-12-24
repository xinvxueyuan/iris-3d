"""Export a Core GLB or render fixed-view previews into new paths with Blender."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--glb', type=Path)
parser.add_argument('--previews', type=Path)
parser.add_argument('--tangents', action='store_true', help='Include explicit glTF tangent attributes')
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
outputs = [p for p in (args.glb, args.previews) if p]
if not args.source.is_file() or not outputs or any(p.exists() for p in outputs):
    raise SystemExit('Missing source or output already exists')
if not args.execute:
    print('CORE_EXPORT_PLAN', [str(p) for p in outputs])
    raise SystemExit(0)
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
# Inspect the same bind pose used for a static asset export.
for obj in bpy.data.objects:
    if obj.type == 'ARMATURE':
        obj.data.pose_position = 'REST'
if args.glb:
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.context.scene.objects:
        if obj.type in {'MESH', 'ARMATURE'} and not obj.hide_render:
            obj.select_set(True)
    args.glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(args.glb.resolve()), export_format='GLB',
        export_skins=True, export_morph=True, export_animations=False,
        export_yup=True, export_cameras=False, export_lights=False, use_selection=True,
        export_tangents=args.tangents)
if args.previews:
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = 'BOTH'
    scene.render.resolution_x = 700
    scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    data = bpy.data.cameras.new('Review camera')
    cam = bpy.data.objects.new('Review camera', data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    data.type = 'ORTHO'
    data.ortho_scale = 1.35
    args.previews.mkdir(parents=True)
    target = Vector((0, 0, 1.1))
    for name, offset in [('quarter', (2.6, 3.2, .3)), ('side', (4, 0, 0))]:
        cam.location = target + Vector(offset)
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = str((args.previews / (name + '.png')).resolve())
        bpy.ops.render.render(write_still=True)
