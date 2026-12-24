"""Repair UVs on small nonzero-area garment faces in a new PMX pair."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil

import numpy as np

parser = argparse.ArgumentParser()
for name in ('standard', 'physics', 'mapping', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--region', choices=('cloth', 'skin'), default='cloth')
parser.add_argument('--version', default='V37')
args = parser.parse_args()
if not all(p.is_file() for p in (args.standard, args.physics, args.mapping, args.parser)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
models = {k: pmx.load(str(p.resolve())) for k, p in [('standard', args.standard), ('physics', args.physics)]}
base = models['physics']
if base.faces != models['standard'].faces:
    raise SystemExit('Model faces differ')
mapping = json.loads(args.mapping.read_text(encoding='utf-8'))
original_source_count = len(base.vertices) - len(mapping)
source_indices = list(range(original_source_count)) + mapping
if len(source_indices) != len(base.vertices):
    raise SystemExit('Invalid source mapping')
targets = ({'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
           if args.region == 'cloth' else {'Skin_3', 'Skin_8'})
repairs = {}; skipped = 0; offset = 0
for mat in base.materials:
    count = mat.vertex_count // 3
    for face_id in range(offset, offset + count):
        if mat.name_e not in targets:
            continue
        face = base.faces[face_id]
        uv = np.array([base.vertices[i].uv for i in face], np.float64)
        p = np.array([base.vertices[i].co for i in face], np.float64) * .1
        uv_area = abs(np.linalg.det((uv[1:] - uv[0]).T)) * .5
        area = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) * .5
        if uv_area >= 1e-12:
            continue
        if area < 1e-12:
            skipped += 1; continue
        e1 = p[1] - p[0]; e1 /= np.linalg.norm(e1)
        normal = np.cross(p[1] - p[0], p[2] - p[0]); normal /= np.linalg.norm(normal)
        e2 = np.cross(normal, e1)
        axis = uv[1] - uv[0]
        axis = axis / np.linalg.norm(axis) if np.linalg.norm(axis) > 1e-12 else np.array([1., 0.])
        sign = -1 if np.linalg.det((uv[1:] - uv[0]).T) < 0 else 1
        side = sign * np.array([-axis[1], axis[0]])
        center = np.clip(uv.mean(axis=0), .001, .999)
        delta = p - p.mean(axis=0)
        mapped = center + 2 * ((delta @ e1)[:, None] * axis + (delta @ e2)[:, None] * side)
        repairs[face_id] = np.clip(mapped, 1e-6, 1 - 1e-6).tolist()
    offset += count
print('PMX_SMALL_UV_PLAN', json.dumps({'faces_repaired': len(repairs), 'geometric_slivers_skipped': skipped}))
if not args.execute:
    raise SystemExit(0)
args.output.mkdir(parents=True)
for kind, path in [('standard', args.standard), ('physics', args.physics)]:
    model = models[kind]; dest = args.output / kind; dest.mkdir()
    shutil.copytree(path.parent / 'tex', dest / 'tex')
    duplicates = []
    for face_id, uvs in repairs.items():
        old = model.faces[face_id]; new = []
        for index, uv in zip(old, uvs):
            vertex = copy.deepcopy(model.vertices[index]); vertex.uv = tuple(uv)
            new.append(len(model.vertices)); model.vertices.append(vertex)
            duplicates.append(index)
        model.faces[face_id] = tuple(new)
    for morph in model.morphs:
        if isinstance(morph, pmx.VertexMorph):
            extra = []
            for item in morph.offsets:
                for index, old in enumerate(duplicates, start=len(model.vertices) - len(duplicates)):
                    if item.index == old:
                        clone = copy.deepcopy(item); clone.index = index; extra.append(clone)
            morph.offsets.extend(extra)
    for texture in model.textures:
        texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
    pmx.save(str(dest / f'Iris-{args.version}.pmx'), model)
    if kind == 'physics':
        source_indices.extend(source_indices[i] for i in duplicates)
(args.output / 'vertex-source-map.json').write_text(
    json.dumps(source_indices[original_source_count:], separators=(',', ':')) + '\n', encoding='utf-8')
(args.output / 'uv-repair-report.json').write_text(json.dumps({
    'faces_repaired': len(repairs), 'geometric_slivers_skipped': skipped,
    'method': 'Local tangent-plane UVs for small nonzero-area triangles'
}, indent=2) + '\n', encoding='utf-8')
