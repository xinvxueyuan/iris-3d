"""Audit generated PMX winding and skin weights without writing a model."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys

import numpy as np

p = argparse.ArgumentParser()
for name in ('source', 'parser', 'patch', 'expressions', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
if not all(x.is_file() for x in (a.source, a.parser, a.patch, a.expressions)) or a.output.exists():
    raise SystemExit('Invalid paths')
tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
argv = sys.argv
try:
    sys.argv = [str(tools/'apply_eye_patch_pmx.py'), '--source', str(a.source.resolve()),
                '--parser', str(a.parser.resolve()), '--patch', str(a.patch.resolve()),
                '--expressions', str(a.expressions.resolve()),
                '--output', str((a.output/'unused.pmx').resolve())]
    result = runpy.run_path(sys.argv[0], run_name='__main__')
finally:
    sys.argv = argv
model, patch, start = result['model'], result['patch'], result['start']
mapping = json.loads((tools.parent/'source/core-bone-map.json').read_text(encoding='utf-8'))
bone_names = {i: mapping[b.name] for i, b in enumerate(model.bones) if b.name in mapping}
pmx = result['pmx']
max_error = max_sum = 0.
max_influences = 0
for i, vertex in enumerate(model.vertices[start:]):
    w = vertex.weight
    if w.type == pmx.BoneWeight.BDEF1:
        actual = [(w.bones[0], 1.)]
    elif w.type == pmx.BoneWeight.BDEF2:
        actual = list(zip(w.bones, (w.weights[0], 1-w.weights[0])))
    elif w.type == pmx.BoneWeight.BDEF4:
        actual = list(zip(w.bones, w.weights))
    else:
        raise ValueError('Unexpected added vertex weight type')
    actual = {bone_names[b]: float(v) for b, v in actual if v > 1e-7}
    expected = {str(patch['skin_joint_names'][j]): float(v) for j, v in
                zip(patch['skin_joint_ids'][i], patch['skin_joint_weights'][i]) if v > 1e-7}
    max_error = max(max_error, max(abs(actual.get(k, 0)-expected.get(k, 0))
                                  for k in actual.keys() | expected.keys()))
    max_sum = max(max_sum, abs(sum(actual.values())-1))
    max_influences = max(max_influences, len(actual))
if max_error > 1e-6 or max_sum > 1e-6 or max_influences > 4:
    raise ValueError('PMX skin weights differ from the patch')
pos = np.array([v.co for v in model.vertices])[:, [0, 2, 1]]*.1
norm = np.array([v.normal for v in model.vertices])[:, [0, 2, 1]]
orientation = {}
offset = 0
for mat in model.materials:
    count = mat.vertex_count//3
    if mat.name_e in ('Iris_1', 'Iris_Ears', 'EyePatch_Sclera', 'EyePatch_Lash'):
        faces = np.array(model.faces[offset:offset+count])
        if mat.name_e != 'Iris_1':
            faces = faces[:, ::-1]
        q = pos[faces]
        cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
        area = np.linalg.norm(cross, axis=1)
        dot = (cross*norm[faces].mean(axis=1)).sum(axis=1)/np.maximum(area, 1e-20)
        orientation[mat.name_e] = {'triangles': count, 'opposed_normals':
                                    int(((dot < 0) & (area >= 1e-12)).sum()),
                                    'minimum_dot': float(dot.min())}
    offset += count
if any(orientation[n]['opposed_normals'] for n in ('Iris_1', 'EyePatch_Sclera', 'EyePatch_Lash')):
    raise ValueError('PMX eye winding disagrees with normals')
with a.patch.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
report = {'patch_sha256': digest, 'vertices': len(model.vertices)-start,
          'max_weight_error': max_error, 'max_sum_error': max_sum,
          'max_influences': max_influences, 'orientation': orientation}
print('PMX_SKIN_AUDIT', json.dumps(report), flush=True)
if a.execute:
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2)
        f.write('\n')
