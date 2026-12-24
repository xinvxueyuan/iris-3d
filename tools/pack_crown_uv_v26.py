"""Separate the two sides of the Hair_3 UV projection into texture regions.

Run with Blender Python. Without --execute the script only checks inputs.
"""
import argparse
import copy
import importlib.util
import json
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
is_pmx = args.source.suffix.lower() == '.pmx'
if not args.source.is_file() or (is_pmx and (not args.parser or not args.parser.is_file())):
    raise SystemExit('Source or PMX parser missing')
if args.output.exists():
    raise SystemExit(f'Refusing to overwrite {args.output}')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute to pack UVs.')
    raise SystemExit(0)

def area(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

def packed(uv, positive):
    return ((.02 if positive else .52) + .46 * uv[0], .02 + .96 * uv[1])

if is_pmx:
    spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
    pmx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pmx)
    model = pmx.load(str(args.source))
    offset = 0
    for material in model.materials:
        count = material.vertex_count // 3
        if material.name_e == 'Hair_3':
            break
        offset += count
    else:
        raise SystemExit('Hair_3 missing')
    selected = range(offset, offset + count)
    selected_ids = {i for f in model.faces[offset:offset+count] for i in f}
    other_ids = {i for j, f in enumerate(model.faces) if j not in selected for i in f}
    if selected_ids & other_ids:
        raise SystemExit('Hair_3 shares vertices with another material')
    original_uv = {i: tuple(model.vertices[i].uv) for i in selected_ids}
    mapping = {}
    first_side = {}
    counts = [0, 0]
    for face_index in selected:
        face = model.faces[face_index]
        sign = area(*(original_uv[i] for i in face)) > 0
        counts[int(sign)] += 1
        new_face = []
        for i in face:
            key = (i, sign)
            if key not in mapping:
                if i not in first_side:
                    first_side[i] = sign
                    j = i
                else:
                    j = len(model.vertices)
                    model.vertices.append(copy.deepcopy(model.vertices[i]))
                model.vertices[j].uv = packed(original_uv[i], sign)
                mapping[key] = j
            new_face.append(mapping[key])
        model.faces[face_index] = tuple(new_face)
    duplicates = [(i, j) for (i, _), j in mapping.items() if i != j]
    for morph in model.morphs:
        if morph.type_index() not in (1, 3, 4, 5, 6, 7):
            continue
        original = {o.index: o for o in morph.offsets}
        for i, j in duplicates:
            if i in original:
                item = copy.deepcopy(original[i])
                item.index = j
                morph.offsets.append(item)
    for texture in model.textures:
        texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
    model.comment_e = 'Iris V26 crown UV islands'
    args.output.parent.mkdir(parents=True)
    pmx.save(str(args.output), model)
    print('V26_PMX', {'faces_by_sign': counts, 'duplicated_vertices': len(duplicates)})
else:
    bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
    changed = 0
    for obj in bpy.data.objects:
        if obj.type != 'MESH':
            continue
        mesh = obj.data
        slots = [i for i, mat in enumerate(mesh.materials) if mat and mat.name == 'Hair_3']
        if not slots:
            continue
        n = len(mesh.polygons)
        mats = np.empty(n, np.int32); starts = np.empty(n, np.int32); sizes = np.empty(n, np.int32)
        mesh.polygons.foreach_get('material_index', mats)
        mesh.polygons.foreach_get('loop_start', starts)
        mesh.polygons.foreach_get('loop_total', sizes)
        selected = np.isin(mats, slots)
        if not np.any(selected):
            continue
        face_starts, face_sizes = starts[selected], sizes[selected]
        loops = np.concatenate([np.arange(s, s+k, dtype=np.int32) for s,k in zip(face_starts, face_sizes)])
        base = np.cumsum(np.r_[0, face_sizes[:-1]])
        next_loop = np.repeat(base, face_sizes) + (np.arange(len(loops)) - np.repeat(base, face_sizes) + 1) % np.repeat(face_sizes, face_sizes)
        uv = np.empty(len(mesh.loops)*2, np.float32)
        mesh.uv_layers[0].data.foreach_get('uv', uv)
        selected_uv = uv.reshape((-1,2))[loops]
        following = selected_uv[next_loop]
        signed = np.add.reduceat(selected_uv[:,0]*following[:,1] - following[:,0]*selected_uv[:,1], base)
        # Blender V coordinates are reversed relative to PMX.
        positive = np.repeat(signed < 0, face_sizes)
        for layer in mesh.uv_layers:
            values = np.empty(len(mesh.loops)*2, np.float32)
            layer.data.foreach_get('uv', values)
            arr = values.reshape((-1,2))
            arr[loops,0] = np.where(positive, .02, .52) + .46 * arr[loops,0]
            arr[loops,1] = .02 + .96 * arr[loops,1]
            layer.data.foreach_set('uv', values)
        changed += len(loops)
        mesh.update()
    if not changed:
        raise SystemExit('No Hair_3 faces found')
    args.output.mkdir(parents=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str((args.output/'Iris-Production-V26.blend').resolve()), compress=True)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.context.scene.objects:
        if obj.type in {'MESH', 'ARMATURE'} and not obj.hide_render:
            obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str((args.output/'Iris-Production-V26.glb').resolve()),
        export_format='GLB', export_skins=True, export_morph=True, export_animations=False,
        export_yup=True, export_cameras=False, export_lights=False, use_selection=True)
    (args.output/'quality-report.json').write_text(json.dumps(
        {'source': str(args.source), 'material': 'Hair_3', 'packed_loops': changed,
         'regions_u': [[.02,.48],[.52,.98]], 'regions_v': [.02,.98]}, indent=2), encoding='utf-8')
