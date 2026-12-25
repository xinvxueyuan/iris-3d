"""Check face winding against normals in the generated GLB, entirely in memory."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import runpy
import struct
import sys

import numpy as np

p = argparse.ArgumentParser()
for name in ('source', 'patch', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
argv = sys.argv
try:
    sys.argv = [str(tools/'apply_eye_patch_glb.py'), '--source', str(a.source.resolve()),
                '--patch', str(a.patch.resolve()), '--output', str((a.output/'unused.glb').resolve())]
    result = runpy.run_path(sys.argv[0], run_name='__main__')
finally:
    sys.argv = argv
buffer = io.BytesIO()
result['write_glb'](buffer)
raw = buffer.getbuffer()
magic, version, _, length, kind = struct.unpack_from('<4sIIII', raw)
if (magic, version, kind) != (b'glTF', 2, 0x4e4f534a):
    raise ValueError('Invalid GLB')
doc = json.loads(bytes(raw[20:20+length]))
base = 28+length
types = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}
widths = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
def view(index, dtype, count, width, offset=0):
    v = doc['bufferViews'][index]
    dt = np.dtype(dtype)
    return np.ndarray((count, width), dt, buffer=raw, offset=base+v.get('byteOffset', 0)+offset,
                      strides=(v.get('byteStride', dt.itemsize*width), dt.itemsize))
def read(index):
    ac = doc['accessors'][index]
    dt, width = types[ac['componentType']], widths[ac['type']]
    arr = (view(ac['bufferView'], dt, ac['count'], width, ac.get('byteOffset', 0)).copy()
           if 'bufferView' in ac else np.zeros((ac['count'], width), dt))
    if 'sparse' in ac:
        s = ac['sparse']
        ix, val = s['indices'], s['values']
        ids = view(ix['bufferView'], types[ix['componentType']], s['count'], 1, ix.get('byteOffset', 0))[:, 0]
        arr[ids] = view(val['bufferView'], dt, s['count'], width, val.get('byteOffset', 0))
    return arr

node = next(n for n in doc['nodes'] if n.get('name') == 'Module_Face_Expressions')
selected = {'Iris_1', 'Iris_Face_Skin', 'EyePatch_Sclera', 'EyePatch_Lash'}
report = {}
patch = result['patch']
skin = doc['skins'][node['skin']]
joint_lookup = {doc['nodes'][n]['name']: i for i, n in enumerate(skin['joints'])}
expected_joints = np.array([joint_lookup[str(n)] for n in patch['skin_joint_names']])
weight_report = {}
slots = {'EyePatch_Sclera': 0, 'EyePatch_Lash': 1, 'Iris_Face_Skin': 2}
for prim in doc['meshes'][node['mesh']]['primitives']:
    name = doc['materials'][prim['material']]['name']
    if name not in selected:
        continue
    attrs = prim['attributes']
    pos, normal = read(attrs['POSITION']), read(attrs['NORMAL'])
    faces = read(prim['indices']).reshape(-1, 3).astype(int)
    q = pos[faces]
    cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
    area = np.linalg.norm(cross, axis=1)
    dot = (cross*normal[faces].mean(axis=1)).sum(axis=1)/np.maximum(area, 1e-20)
    report[name] = {'triangles': len(faces), 'degenerate': int((area < 1e-12).sum()),
                    'opposed_normals': int(((dot < 0) & (area >= 1e-12)).sum()),
                    'minimum_dot': float(dot.min())}
    normal_error = 0.
    for target in prim.get('targets', []):
        if 'NORMAL' not in target:
            raise ValueError('Missing normal morph')
        posed = normal+read(target['NORMAL'])
        normal_error = max(normal_error, float(abs(np.linalg.norm(posed, axis=1)-1).max()))
    report[name]['morph_normal_length_error'] = normal_error
    if normal_error > 1e-4:
        raise ValueError('Invalid morph normal length')
    if name in slots:
        ids = np.unique(patch['triangles'][patch['slots'] == slots[name]])
        if len(ids) != len(pos) or not np.allclose(pos, result['gltf'](patch['vertices'][ids]), atol=1e-7):
            raise ValueError('Patch vertex ordering differs')
        weights, joints = read(attrs['WEIGHTS_0']), read(attrs['JOINTS_0'])
        expected_weights = patch['skin_joint_weights'][ids]
        expected_indices = expected_joints[patch['skin_joint_ids'][ids]]
        if np.any(joints[weights > 1e-7] != expected_indices[weights > 1e-7]):
            raise ValueError('GLB joint mapping differs')
        error = float(abs(weights-expected_weights).max())
        if error > 1e-6 or abs(weights.sum(axis=1)-1).max() > 1e-6:
            raise ValueError('GLB weights differ')
        weight_report[name] = {'vertices': len(ids), 'max_weight_error': error,
                               'max_influences': int((weights > 1e-7).sum(axis=1).max())}
if set(report) != selected:
    raise ValueError('Missing review material')
if any(report[n]['opposed_normals'] for n in ('Iris_1', 'EyePatch_Sclera', 'EyePatch_Lash')):
    raise ValueError('Eye winding disagrees with normals')
raw.release()
buffer.close()
with a.patch.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
result = {'patch_sha256': digest, 'materials': report, 'weights': weight_report}
print('GLB_ORIENTATION', json.dumps(result), flush=True)
if a.execute:
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
