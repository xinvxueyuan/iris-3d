"""Verify PMX UV transfer preserves source geometry, weights, morphs and physics."""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser()
for name in ('baseline', 'candidate', 'mapping', 'parser'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--region', choices=('cloth', 'skin', 'head'), default='cloth')
args = parser.parse_args()
if not all(p.is_file() for p in (args.baseline, args.candidate, args.mapping, args.parser)):
    raise SystemExit('Missing input')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
a = pmx.load(str(args.baseline.resolve())); b = pmx.load(str(args.candidate.resolve()))
duplicates = json.loads(args.mapping.read_text(encoding='utf-8'))
source = list(range(len(a.vertices))) + duplicates
def encode(value):
    return json.dumps(value, default=vars, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
def digest(values):
    h = hashlib.sha256()
    for value in values:
        data = encode(value); h.update(len(data).to_bytes(8, 'little')); h.update(data)
    return h.hexdigest()
if len(b.vertices) != len(source) or any(i < 0 or i >= len(a.vertices) for i in duplicates):
    raise SystemExit('Invalid vertex mapping')
vertex_errors = 0
for i, vertex in enumerate(b.vertices):
    left, right = dict(vars(a.vertices[source[i]])), dict(vars(vertex))
    left.pop('uv'); right.pop('uv')
    vertex_errors += encode(left) != encode(right)
face_errors = sum(tuple(source[i] for i in fb) != fa for fa, fb in zip(a.faces, b.faces))
sections = {n: len(getattr(a, n)) == len(getattr(b, n)) and
            digest(getattr(a, n)) == digest(getattr(b, n)) for n in ('bones', 'display', 'rigids', 'joints')}
duplicates_by_source = {}
for i, original in enumerate(duplicates, len(a.vertices)):
    duplicates_by_source.setdefault(original, []).append(i)
morph_errors = 0
for x, y in zip(a.morphs, b.morphs):
    expected = copy.deepcopy(x)
    if isinstance(expected, pmx.VertexMorph):
        for item in list(expected.offsets):
            for index in duplicates_by_source.get(item.index, []):
                clone = copy.deepcopy(item); clone.index = index; expected.offsets.append(clone)
    morph_errors += encode(expected) != encode(y)
targets = ({'Blouse_3', 'Sleeves_3', 'Sleeves_5', 'Skirt_3', 'Skirt_6', 'Lining_3'}
           if args.region == 'cloth' else {'Complexion_0'} if args.region == 'head'
           else {'Complexion_0', 'Skin_3', 'Skin_8'})
material_errors = 0
for left, right in zip(a.materials, b.materials):
    x, y = dict(vars(left)), dict(vars(right))
    if left.name_e in targets:
        x.pop('texture'); y.pop('texture')
    material_errors += encode(x) != encode(y)
material_count_equal = len(a.materials) == len(b.materials)
non_target_uv_errors = 0; offset = 0
for mat in b.materials:
    count = mat.vertex_count // 3
    if mat.name_e not in targets:
        for face in b.faces[offset:offset + count]:
            non_target_uv_errors += sum(b.vertices[i].uv != a.vertices[source[i]].uv for i in face)
    offset += count
uv = np.array([v.uv for v in b.vertices], np.float64)
co = np.array([v.co for v in b.vertices], np.float64) * .1
offset = 0; materials = {}
for mat in b.materials:
    count = mat.vertex_count // 3; faces = b.faces[offset:offset + count]; offset += count
    if mat.name_e not in targets:
        continue
    ids = np.asarray(faces, np.int32); q, p = uv[ids], co[ids]
    du = np.transpose(q[:, 1:] - q[:, :1], (0, 2, 1))
    dp = np.transpose(p[:, 1:] - p[:, :1], (0, 2, 1))
    uv_area = abs(np.linalg.det(du)) * .5
    geometry_area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) * .5
    good = uv_area > 1e-12
    derivative = dp[good] @ np.linalg.inv(du[good])
    singular = np.linalg.svd(derivative, compute_uv=False)
    valid = singular[:, 1] > 1e-9
    materials[mat.name_e] = {'triangles': count, 'uv_degenerate': int((~good).sum()),
        'geometry_area_below_1e_12_m2': int((geometry_area < 1e-12).sum()),
        'uv_degenerate_with_nonzero_geometry': int(((~good) & (geometry_area >= 1e-12)).sum()),
        'valid_derivatives': int(valid.sum()),
        'anisotropy_p50_p95_p99': np.quantile(singular[valid, 0] / singular[valid, 1],
            [.5, .95, .99]).tolist() if valid.any() else None,
        'uv_outside_unit_square': int(np.any((q < 0) | (q > 1), axis=2).sum())}
report = {'source_vertices': len(a.vertices), 'candidate_vertices': len(b.vertices),
          'vertex_attribute_errors': vertex_errors, 'face_errors': face_errors,
          'face_count_equal': len(a.faces) == len(b.faces), 'sections_equal': sections,
          'material_field_errors': material_errors, 'material_count_equal': material_count_equal,
          'non_target_uv_errors': non_target_uv_errors,
          'morph_errors': morph_errors, 'morph_count_equal': len(a.morphs) == len(b.morphs),
          'materials': materials}
print('PMX_UV_PARITY', json.dumps(report))
if vertex_errors or face_errors or material_errors or non_target_uv_errors or not material_count_equal or not report['face_count_equal'] or morph_errors or not report['morph_count_equal'] \
        or not all(sections.values()):
    raise SystemExit(1)
