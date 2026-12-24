"""Check candidate body intersections against the original clothing modules."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

parser = argparse.ArgumentParser()
for name in ('source', 'body', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or not args.body.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
with np.load(args.body, allow_pickle=False) as data:
    coords = data['vertices']; triangles = data['triangles']
    counts = data['polygon_counts']; loops = data['loop_vertices']
mesh = bpy.data.meshes.new('Body review')
faces = []; offset = 0
for count in counts:
    faces.append(tuple(int(i) for i in loops[offset:offset+count])); offset += count
mesh.from_pydata(coords.tolist(), [], faces); mesh.update()
body = bpy.data.objects.new('Body review', mesh); bpy.context.collection.objects.link(body)
for poly in mesh.polygons:
    poly.use_smooth = True
body_tree = BVHTree.FromPolygons(coords.tolist(), triangles.tolist(), all_triangles=True)
names = ('Module_Hoodie_Blouse', 'Module_Sleeves_Sleeves', 'Module_Sleeves_Sleeves.001',
         'Module_Tights_Tights', 'Module_Shoes_Shoes', 'Module_Skirt_Skirt',
         'Module_Lining_Lining', 'Module_Body_Skin', 'Module_Hands_Skin')
report = {'scope': 'Rest-pose triangle surface intersections; containment is not detected.',
          'modules': {}}
for name in names:
    obj = bpy.data.objects[name]; obj.data.calc_loop_triangles()
    points = [(obj.matrix_world @ v.co)[:] for v in obj.data.vertices]
    tris = [t.vertices[:] for t in obj.data.loop_triangles]
    tree = BVHTree.FromPolygons(points, tris, all_triangles=True)
    pairs = body_tree.overlap(tree)
    hit_faces = sorted({a for a,b in pairs})
    centers = coords[np.asarray(triangles)[hit_faces]].mean(axis=1) if hit_faces else np.empty((0,3))
    bins = np.histogram(centers[:,2], bins=np.arange(0,1.41,.05))[0]
    report['modules'][name] = {'intersecting_triangle_pairs': len(pairs),
        'body_triangles': len(hit_faces), 'module_triangles': len({b for a,b in pairs}),
        'body_triangle_counts_by_5cm_z_bin': bins.tolist()}
print('BODY_FIT', json.dumps(report), flush=True)
if not args.execute:
    raise SystemExit(0)
args.output.mkdir(parents=True)
(args.output/'fit-report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')

scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.studio_light = 'paint.sl'
scene.display.shading.color_type = 'MATERIAL'
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = 'BOTH'
scene.render.resolution_x = 720; scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
skin = bpy.data.materials.new('Body review skin'); skin.diffuse_color = (.65,.42,.32,1)
body.data.materials.append(skin)
for name in ('Module_Body_Skin','Module_Face_Expressions','Module_Hands_Skin'):
    for slot in bpy.data.objects[name].material_slots:
        if slot.material and slot.material.name in {'Skin_3','Skin_8','Complexion_0'}:
            slot.material.diffuse_color = skin.diffuse_color
camera_data = bpy.data.cameras.new('Body review camera')
camera = bpy.data.objects.new('Body review camera', camera_data)
scene.collection.objects.link(camera); scene.camera = camera
camera_data.type = 'ORTHO'; camera_data.ortho_scale = 1.85
for collection in bpy.data.collections:
    if collection.name.startswith('Module_'):
        collection.hide_render = False
for mode in ('body', 'dressed'):
    visible = {'Module_Body_Skin','Module_Face_Expressions','Module_Hands_Skin'}
    if mode == 'dressed':
        visible.update(names[:7])
    for obj in scene.objects:
        if obj.type == 'MESH' and obj != body:
            obj.hide_render = obj.name not in visible
    for view, direction in [('front',(0,-3,.05)), ('quarter',(1.5,-3,.15)), ('rear',(0,3,.05))]:
        target = Vector((0,0,.83)); camera.location = target + Vector(direction)
        camera.rotation_euler = (target-camera.location).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath = str((args.output/f'{mode}-{view}.png').resolve())
        bpy.ops.render.render(write_still=True)
