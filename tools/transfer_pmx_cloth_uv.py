"""Transfer Core garment UVs to a new PMX pair, splitting vertices at UV seams.

The original positions, skin weights and morph offsets are retained. Source
triangles are selected by distance and normal agreement in the rest pose.
"""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

parser = argparse.ArgumentParser()
for name in ('core', 'standard', 'physics', 'parser', 'textures', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--region', choices=('cloth', 'skin'), default='cloth')
parser.add_argument('--version', default='V37')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.core, args.standard, args.physics, args.parser)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
texture_files = ({'cloth-fleece': 'fleece-weave.png', 'cloth-voile': 'voile-weave.png'}
    if args.region == 'cloth' else {n: f'skin-{n}.png' for n in ('face', 'hands', 'neck')})
if not all((args.textures / f).is_file() for f in texture_files.values()):
    raise SystemExit('Missing surface textures')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
models = {k: pmx.load(str(p.resolve())) for k, p in
          [('standard', args.standard), ('physics', args.physics)]}
base = models['physics']
if base.faces != models['standard'].faces or any(a.co != b.co for a, b in
        zip(base.vertices, models['standard'].vertices)):
    raise SystemExit('Source geometry differs')
names = ({'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
         if args.region == 'cloth' else {'Skin_3', 'Skin_8'})
bpy.ops.wm.open_mainfile(filepath=str(args.core.resolve()))
geometry = {n: {'points': [], 'faces': [], 'uv': [], 'parent': [], 'corners': {}} for n in names}
def root(parent, i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]; i = parent[i]
    return i
def union(parent, a, b):
    a, b = root(parent, a), root(parent, b)
    if a != b:
        parent[max(a, b)] = min(a, b)
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i: m.name for i, m in enumerate(mesh.materials) if m and m.name in names}
    if not slots:
        continue
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers['UVMap'].data
    for tri in mesh.loop_triangles:
        name = slots.get(tri.material_index)
        if not name:
            continue
        g = geometry[name]; start = len(g['points'])
        face_id = len(g['faces']); g['parent'].append(face_id)
        g['points'].extend((obj.matrix_world @ mesh.vertices[i].co) for i in tri.vertices)
        g['faces'].append((start, start + 1, start + 2))
        g['uv'].append([Vector((uv[i].uv.x, 1 - uv[i].uv.y, 0)) for i in tri.loops])
        for vertex, coordinate in zip(tri.vertices, g['uv'][-1]):
            key = (obj.name, vertex, coordinate.x, coordinate.y)
            if key in g['corners']:
                union(g['parent'], face_id, g['corners'][key])
            else:
                g['corners'][key] = face_id
trees = {n: BVHTree.FromPolygons(g['points'], g['faces'], all_triangles=True)
         for n, g in geometry.items()}
islands = {}; island_trees = {}
for name, g in geometry.items():
    island = [root(g['parent'], i) for i in range(len(g['faces']))]
    groups = {}
    for i, group in enumerate(island):
        groups.setdefault(group, []).append(i)
    islands[name] = (island, groups)
    del g['parent'], g['corners']

def island_tree(name, group):
    key = (name, group)
    if key not in island_trees:
        g = geometry[name]; faces = islands[name][1][group]
        # Each source triangle owns three consecutive points.
        points = [g['points'][v] for i in faces for v in g['faces'][i]]
        triangles = [(i, i + 1, i + 2) for i in range(0, len(points), 3)]
        island_trees[key] = (BVHTree.FromPolygons(points, triangles, all_triangles=True), faces)
    return island_trees[key]

def position(vertex):
    x, y, z = vertex.co
    return Vector((x, z, y)) * .1
def normal(vertex):
    x, y, z = vertex.normal
    return Vector((x, z, y)).normalized()
def select(name, point, direction):
    tree = trees[name]
    nearest = tree.find_nearest(point)
    if nearest[3] is None:
        raise RuntimeError(f'No surface for {name}')
    # Compare nearby sheets, especially at thin hems and overlapping folds.
    candidates = tree.find_nearest_range(point, nearest[3] + .0005)
    return min(candidates, key=lambda h: h[3] ** 2 +
               max(0., 1 - direction.dot(h[1])) * .00035 ** 2)
def project(name, point, hit, face):
    g = geometry[name]; ids = g['faces'][face]
    a, b, c = (g['points'][i] for i in ids)
    return barycentric_transform(point, a, b, c, *g['uv'][face])[:2]

face_materials = []; offset = 0
for mat in base.materials:
    face_materials.extend([mat.name_e] * (mat.vertex_count // 3))
if len(face_materials) != len(base.faces):
    raise SystemExit('Material face ranges differ')
cache = {}; distances = []; new_uvs = []; seam_faces = 0
for face, name in zip(base.faces, face_materials):
    if name not in names:
        new_uvs.append(None); continue
    co = np.array([position(base.vertices[i])[:] for i in face])
    center = Vector(co.mean(axis=0))
    direction = sum((normal(base.vertices[i]) for i in face), Vector((0, 0, 0))).normalized()
    _, _, source_face, _ = select(name, center, direction)
    group = islands[name][0][source_face]
    tree, source_faces = island_tree(name, group)
    uv = []
    for i in face:
        key = (name, i, group)
        if key not in cache:
            vertex = base.vertices[i]; point = position(vertex)
            hit, _, local_face, distance = tree.find_nearest(point)
            if distance is None:
                raise RuntimeError('No source island surface')
            cache[key] = np.asarray(project(name, point, hit, source_faces[local_face]), np.float64)
            distances.append(distance)
        uv.append(cache[key])
    uv = np.asarray(uv)
    if abs(np.linalg.det((uv[1:] - uv[0]).T)) < 2e-12:
        seam_faces += 1
        # Align the target face's tangent plane with the source before projection.
        anchor, source_normal, source_face, _ = select(name, center, direction)
        rotate = direction.rotation_difference(source_normal)
        uv = np.array([project(name, anchor + rotate @ (Vector(p) - center), anchor, source_face)
                       for p in co])
    # The source color atlases use their border pixels, so avoid wrapping a
    # locally extrapolated seam across the opposite side of the atlas.
    uv = np.clip(uv, 0.000001, 0.999999)
    new_uvs.append(uv)

untouched = {i for face, name in zip(base.faces, face_materials) if name not in names for i in face}
assigned = {}; used_original = set(); duplicates = []; faces = []; assignments = {}
for face, uvs in zip(base.faces, new_uvs):
    if uvs is None:
        faces.append(face); continue
    out_face = []
    for i, uv in zip(face, uvs):
        key = (i, *np.round(uv, 7))
        if key not in assigned:
            if i not in untouched and i not in used_original:
                index = i; used_original.add(i)
            else:
                index = len(base.vertices) + len(duplicates); duplicates.append(i)
            assigned[key] = index; assignments[index] = tuple(float(x) for x in uv)
        out_face.append(assigned[key])
    faces.append(tuple(out_face))
areas = []; stretch = []; bounds = []
for old_face, face, name in zip(base.faces, faces, face_materials):
    if name not in names:
        continue
    uv = np.array([assignments[i] for i in face]); bounds.extend(uv)
    co = np.array([position(base.vertices[i])[:] for i in old_face])
    area_uv = abs(np.linalg.det((uv[1:] - uv[0]).T)) * .5
    area_m = np.linalg.norm(np.cross(co[1] - co[0], co[2] - co[0])) * .5
    areas.append(area_uv)
    if area_uv > 1e-14 and area_m > 1e-14:
        stretch.append(np.sqrt(area_uv / area_m))
report = {'source_vertices': len(base.vertices), 'added_vertices': len(duplicates),
          'degenerate_faces_reprojected': seam_faces, 'mapped_vertices': len(cache),
          'source_uv_islands': {n: len(groups) for n, (_, groups) in islands.items()},
          'nearest_distance_m_p50_p90_p99': np.quantile(distances, [.5, .9, .99]).tolist(),
          'uv_area_degenerate_faces': int(np.sum(np.asarray(areas) < 1e-12)),
          'uv_per_m_p10_p50_p90': np.quantile(stretch, [.1, .5, .9]).tolist(),
          'uv_bounds': [np.min(bounds, axis=0).tolist(), np.max(bounds, axis=0).tolist()],
          'method': 'Core UV projection with normal-aware nearest surface and local seam extrapolation',
          'limitations': 'Nearest-surface correspondence is approximate; UV seam placement follows PMX faces.'}
print('PMX_CLOTH_TRANSFER', json.dumps(report), flush=True)
if not args.execute:
    raise SystemExit(0)
args.output.mkdir(parents=True)
for kind, source in [('standard', args.standard), ('physics', args.physics)]:
    model = models[kind]; dest = args.output / kind; dest.mkdir()
    shutil.copytree(source.parent / 'tex', dest / 'tex')
    for filename in texture_files.values():
        shutil.copy2(args.textures / filename, dest / 'tex')
    originals = model.vertices
    model.vertices = list(originals) + [copy.deepcopy(originals[i]) for i in duplicates]
    for i, uv in assignments.items():
        model.vertices[i].uv = uv
    model.faces = faces
    duplicate_by_source = {}
    for j, i in enumerate(duplicates, start=len(originals)):
        duplicate_by_source.setdefault(i, []).append(j)
    for morph in model.morphs:
        if isinstance(morph, pmx.VertexMorph):
            extra = []
            for item in morph.offsets:
                for index in duplicate_by_source.get(item.index, []):
                    cloned = copy.deepcopy(item); cloned.index = index; extra.append(cloned)
            morph.offsets.extend(extra)
    for texture in model.textures:
        texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
    indices = {}
    for key, filename in texture_files.items():
        texture = pmx.Texture(); texture.path = f'tex/{filename}'
        indices[key] = len(model.textures); model.textures.append(texture)
    for mat in model.materials:
        if args.region == 'cloth' and mat.name_e in names:
            mat.texture = indices['cloth-fleece' if mat.name_e.startswith(('Blouse', 'Sleeves')) else 'cloth-voile']
        elif args.region == 'skin' and mat.name_e in ('Complexion_0', 'Skin_3', 'Skin_8'):
            key = {'Complexion_0': 'face', 'Skin_3': 'neck', 'Skin_8': 'hands'}[mat.name_e]
            mat.texture = indices[key]
    pmx.save(str(dest / f'Iris-{args.version}.pmx'), model)
(args.output / 'uv-transfer-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
(args.output / 'vertex-source-map.json').write_text(json.dumps(duplicates, separators=(',', ':')) + '\n',
                                                   encoding='utf-8')
