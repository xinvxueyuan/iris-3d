"""Transfer the baked PMX crown UV atlas to the high resolution Core.

Run with Blender Python. The default mode only checks inputs.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

parser = argparse.ArgumentParser()
for name in ('source', 'pmx', 'parser', 'atlas', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.source, args.pmx, args.parser, args.atlas)) or args.output.exists():
    raise SystemExit('Missing input or output exists')
if not args.execute:
    print(f'Preview only: transfer {args.pmx} UVs to {args.source}, create {args.output}. Pass --execute.')
    raise SystemExit(0)
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(args.pmx))
offset = 0
for mat in model.materials:
    count = mat.vertex_count // 3
    if mat.name_e == 'Hair_3':
        break
    offset += count
else:
    raise SystemExit('Hair_3 missing')
faces = model.faces[offset:offset+count]
coords = [Vector((v.co[0]*.1, v.co[2]*.1, v.co[1]*.1)) for v in model.vertices]
tree = BVHTree.FromPolygons(coords, faces, all_triangles=True)
tri_uv = [[Vector((model.vertices[i].uv[0], 1-model.vertices[i].uv[1], 0)) for i in f] for f in faces]
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
changed = 0
max_distance = 0
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    slots = {i for i,m in enumerate(obj.data.materials) if m and m.name == 'Hair_3'}
    if not slots:
        continue
    mesh = obj.data
    layer = mesh.uv_layers.get('UVMap') or mesh.uv_layers.active
    for poly in mesh.polygons:
        if poly.material_index not in slots:
            continue
        hit, normal, face, distance = tree.find_nearest(poly.center)
        if face is None:
            raise RuntimeError('No nearest crown triangle')
        max_distance = max(max_distance, distance)
        a,b,c = (coords[i] for i in faces[face])
        u,v,w = tri_uv[face]
        for loop in poly.loop_indices:
            point = mesh.vertices[mesh.loops[loop].vertex_index].co
            uv = barycentric_transform(point, a,b,c,u,v,w)
            layer.data[loop].uv = (uv.x, uv.y)
        changed += 1
    mesh.update()
if not changed:
    raise SystemExit('No Core Hair_3 polygons found')
mat = bpy.data.materials['Hair_3']
atlas = bpy.data.images.load(str(args.atlas.resolve()), check_existing=False)
atlas.pack()
nodes = mat.node_tree.nodes
nodes['Image Texture'].image = atlas
# Keep the original directional UV for the tangent normal texture.
uvnode = nodes.new('ShaderNodeUVMap')
uvnode.uv_map = 'UV_PBR'
mat.node_tree.links.new(uvnode.outputs['UV'], nodes['NormalMap'].inputs['Vector'])
args.output.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str((args.output/'Iris-Production-V28.blend').resolve()), compress=True)
bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.context.scene.objects:
    if obj.type in {'MESH','ARMATURE'} and not obj.hide_render:
        obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str((args.output/'Iris-Production-V28.glb').resolve()),
    export_format='GLB', export_skins=True, export_morph=True, export_animations=False,
    export_yup=True, export_cameras=False, export_lights=False, use_selection=True)
(args.output/'quality-report.json').write_text(json.dumps(
    {'source':str(args.source), 'atlas_source':str(args.pmx), 'polygons':changed,
     'maximum_nearest_distance_m':max_distance, 'normal_uv':'UV_PBR'}, indent=2), encoding='utf-8')
