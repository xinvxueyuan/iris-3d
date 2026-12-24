"""Apply a head UV atlas to a new standard/physics PMX pair."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil

import numpy as np

parser = argparse.ArgumentParser()
for name in ('standard', 'physics', 'parser', 'unwrap', 'atlas', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not all(p.is_file() for p in (args.standard, args.physics, args.parser, args.unwrap, args.atlas)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
models = {k: pmx.load(str(p.resolve())) for k, p in
          [('standard', args.standard), ('physics', args.physics)]}
base = models['physics']; standard = models['standard']
if base.faces != standard.faces or len(base.vertices) != len(standard.vertices):
    raise SystemExit('Source topology differs')
if any(a.co != b.co or a.uv != b.uv for a, b in zip(base.vertices, standard.vertices)):
    raise SystemExit('Source geometry or UV differs')
with np.load(args.unwrap, allow_pickle=False) as data:
    uv = data['uv']; target_faces = data['faces']; offset = int(data['face_offset'])
if not np.array_equal(target_faces, base.faces[offset:offset + len(target_faces)]):
    raise SystemExit('Unwrap faces do not match source')
if not np.isfinite(uv).all() or np.any((uv < 0) | (uv > 1)):
    raise SystemExit('Invalid atlas coordinates')
material_offset = 0
for mat in base.materials:
    if mat.name_e == 'Complexion_0':
        if material_offset != offset or mat.vertex_count // 3 != len(target_faces):
            raise SystemExit('Material range differs')
        break
    material_offset += mat.vertex_count // 3
else:
    raise SystemExit('Complexion material missing')
untouched = {i for j, face in enumerate(base.faces)
             if not offset <= j < offset + len(target_faces) for i in face}
assigned = {}; used = set(); duplicates = []; coordinates = {}; faces = list(base.faces)
for j, (face, corners) in enumerate(zip(target_faces, uv), start=offset):
    result = []
    for index, coordinate in zip(face, corners):
        index = int(index); key = (index, *np.round(coordinate, 7))
        if key not in assigned:
            if index not in untouched and index not in used:
                new = index; used.add(index)
            else:
                new = len(base.vertices) + len(duplicates); duplicates.append(index)
            assigned[key] = new; coordinates[new] = tuple(float(x) for x in coordinate)
        result.append(assigned[key])
    faces[j] = tuple(result)
report = {'source_vertices': len(base.vertices), 'added_vertices': len(duplicates),
          'candidate_vertices': len(base.vertices) + len(duplicates), 'head_triangles': len(target_faces),
          'method': 'Rear-seam angle-based atlas with original complexion rebaked'}
print('HEAD_PMX_PLAN', json.dumps(report))
if not args.execute:
    raise SystemExit(0)
args.output.mkdir(parents=True)
for kind, source in [('standard', args.standard), ('physics', args.physics)]:
    model = models[kind]; dest = args.output / kind; dest.mkdir()
    shutil.copytree(source.parent / 'tex', dest / 'tex')
    with (dest / 'tex' / 'skin-face-unwrapped.png').open('xb') as stream:
        stream.write(args.atlas.read_bytes())
    originals = model.vertices
    model.vertices = list(originals) + [copy.deepcopy(originals[i]) for i in duplicates]
    for index, coordinate in coordinates.items():
        model.vertices[index].uv = coordinate
    model.faces = faces
    by_source = {}
    for index, original in enumerate(duplicates, len(originals)):
        by_source.setdefault(original, []).append(index)
    for morph in model.morphs:
        if isinstance(morph, pmx.VertexMorph):
            extra = []
            for item in morph.offsets:
                for index in by_source.get(item.index, []):
                    clone = copy.deepcopy(item); clone.index = index; extra.append(clone)
            morph.offsets.extend(extra)
    for texture in model.textures:
        texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
    texture = pmx.Texture(); texture.path = 'tex/skin-face-unwrapped.png'
    texture_index = len(model.textures); model.textures.append(texture)
    next(m for m in model.materials if m.name_e == 'Complexion_0').texture = texture_index
    pmx.save(str(dest / 'Iris-V39.pmx'), model)
(args.output / 'vertex-source-map.json').write_text(json.dumps(duplicates) + '\n', encoding='utf-8')
(args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
