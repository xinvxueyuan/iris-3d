"""Project Hair_3 UVs along the crown on a V24 Core or PMX.

Run with Blender Python. Inputs are read only unless --execute is supplied.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--parser', type=Path)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or (args.source.suffix.lower() == '.pmx' and
                                  (not args.parser or not args.parser.is_file())):
    raise SystemExit('Source or PMX parser missing')
if args.output.exists():
    raise SystemExit(f'Refusing to overwrite {args.output}')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute to unwrap.')
    raise SystemExit(0)

def project(x, depth, height):
    return (.5 + math.atan2(x, height - 13.2) / math.pi,
            .5 + math.atan2(depth, height - 13.2) / math.pi)

if args.source.suffix.lower() == '.pmx':
    spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
    pmx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pmx)
    model = pmx.load(str(args.source))
    selected, other, offset = set(), set(), 0
    for material in model.materials:
        count = material.vertex_count // 3
        target = selected if material.name_e == 'Hair_3' else other
        for face in model.faces[offset:offset + count]:
            target.update(face)
        offset += count
    if not selected or selected & other:
        raise SystemExit('Hair_3 vertices are missing or shared with other materials')
    for i in selected:
        x, height, depth = model.vertices[i].co
        model.vertices[i].uv = project(x, depth, height)
    for texture in model.textures:
        texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
    model.comment_e = 'Iris V25 crown UV candidate'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    pmx.save(str(args.output), model)
    print('V25_PMX_UV', len(selected))
else:
    bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
    count = 0
    for obj in bpy.data.objects:
        if obj.type != 'MESH':
            continue
        slots = {i for i, mat in enumerate(obj.data.materials) if mat and mat.name == 'Hair_3'}
        if not slots:
            continue
        mesh = obj.data
        poly_mats = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get('material_index', poly_mats)
        starts = np.empty(len(mesh.polygons), dtype=np.int32)
        totals = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get('loop_start', starts)
        mesh.polygons.foreach_get('loop_total', totals)
        chosen = np.isin(poly_mats, list(slots))
        if not np.any(chosen):
            continue
        loops = np.concatenate([np.arange(s, s + n, dtype=np.int32)
                                for s, n in zip(starts[chosen], totals[chosen])])
        indices = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get('vertex_index', indices)
        coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get('co', coords)
        xyz = coords.reshape((-1, 3))[indices[loops]] * 10
        uv = np.column_stack((.5 + np.arctan2(xyz[:, 0], xyz[:, 2] - 13.2) / np.pi,
                              .5 - np.arctan2(xyz[:, 1], xyz[:, 2] - 13.2) / np.pi))
        for layer in mesh.uv_layers:
            values = np.empty(len(mesh.loops) * 2, dtype=np.float32)
            layer.data.foreach_get('uv', values)
            values.reshape((-1, 2))[loops] = uv
            layer.data.foreach_set('uv', values)
        count += len(loops)
        mesh.update()
    if not count:
        raise SystemExit('No Hair_3 loops found')
    args.output.mkdir(parents=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str((args.output / 'Iris-Production-V25.blend').resolve()), compress=True)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.context.scene.objects:
        if obj.type in {'MESH', 'ARMATURE'} and not obj.hide_render:
            obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str((args.output / 'Iris-Production-V25.glb').resolve()),
        export_format='GLB', export_skins=True, export_morph=True, export_animations=False,
        export_yup=True, export_cameras=False, export_lights=False, use_selection=True)
    (args.output / 'quality-report.json').write_text(json.dumps(
        {'source': str(args.source), 'material': 'Hair_3', 'projected_loops': count,
         'projection': 'angular coordinates around the lateral and depth axes'}, indent=2), encoding='utf-8')
