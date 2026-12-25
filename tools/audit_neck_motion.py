"""Measure relative skin motion at the head/body interface using Blender's rig."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

p = argparse.ArgumentParser()
for name in ('source', 'baseline', 'candidate', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(x.is_file() for x in (a.source, a.baseline, a.candidate)) or a.output.exists():
    raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
rig = bpy.data.objects['Iris']
body = bpy.data.objects['Module_Body_Anatomy']
if not np.allclose(np.array(body.matrix_world), np.eye(4)) or not np.allclose(np.array(rig.matrix_world), np.eye(4)):
    raise ValueError('Expected identity transforms')
mesh = body.data
mesh.calc_loop_triangles()
points = np.array([v.co[:] for v in mesh.vertices])
triangles = np.array([t.vertices[:] for t in mesh.loop_triangles])
tree = BVHTree.FromPolygons(points.tolist(), triangles.tolist(), all_triangles=True)
rig.animation_data_clear()
for bone in rig.pose.bones:
    bone.matrix_basis.identity()

def prepare(path, label):
    with np.load(path, allow_pickle=False) as f:
        d = {k: f[k] for k in f.files}
    f = d['triangles'][d['slots'] == 2]
    _, first, weld = np.unique(d['vertices'].round(6), axis=0, return_index=True, return_inverse=True)
    welded = weld[f]
    e = np.sort(np.concatenate((welded[:, [0, 1]], welded[:, [1, 2]], welded[:, [2, 0]])), axis=1)
    e, counts = np.unique(e, axis=0, return_counts=True)
    e = first[e]
    rim = np.unique(e[(counts == 1) & (d['vertices'][e, 2].mean(axis=1) < 1.36)])
    candidates = np.unique(f)
    candidates = candidates[(d['vertices'][candidates, 2] > 1.32) &
                            (d['vertices'][candidates, 2] < 1.395)]
    contact = [i for i in candidates if tree.find_nearest(d['vertices'][i])[3] < .004]
    selected = np.union1d(rim, contact)
    xyz = d['vertices'][selected]
    body_ids, bary = [], []
    for point in xyz:
        hit, _, face, _ = tree.find_nearest(point)
        if hit is None:
            raise ValueError('Missing body surface')
        ids = triangles[face]
        q = points[ids]
        uv = np.linalg.lstsq(np.column_stack((q[1]-q[0], q[2]-q[0])),
                             np.array(hit)-q[0], rcond=None)[0]
        w = np.maximum([1-uv.sum(), *uv], 0)
        body_ids.append(ids)
        bary.append(w/w.sum())
    data = bpy.data.meshes.new(label)
    data.from_pydata(xyz.tolist(), [], [])
    obj = bpy.data.objects.new(label, data)
    bpy.context.scene.collection.objects.link(obj)
    if 'skin_joint_weights' in d:
        names = list(map(str, d['skin_joint_names']))
        ids, weights = d['skin_joint_ids'][selected], d['skin_joint_weights'][selected]
    else:
        names = ['Head', 'Neck']
        ids = np.tile([0, 1], (len(selected), 1))
        weights = np.column_stack((d['head_weights'][selected], 1-d['head_weights'][selected]))
    groups = [obj.vertex_groups.new(name=n) for n in names]
    for i, (js, ws) in enumerate(zip(ids, weights)):
        for j, w in zip(js, ws):
            if w > 1e-7:
                groups[j].add([i], float(w), 'REPLACE')
    obj.modifiers.new('Skin', 'ARMATURE').object = rig
    masks = {'rim': np.isin(selected, rim), 'contact': np.isin(selected, contact)}
    return obj, np.array(body_ids), np.array(bary), masks

models = {'baseline': prepare(a.baseline, 'Baseline rim'),
          'candidate': prepare(a.candidate, 'Candidate rim')}
def evaluated(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    return np.array([v.co[:] for v in obj.evaluated_get(dg).data.vertices])

def gaps():
    b = evaluated(body)
    return {label: evaluated(obj)-(b[ids]*weights[:, :, None]).sum(axis=1)
            for label, (obj, ids, weights, _) in models.items()}

bpy.context.view_layer.update()
rest = gaps()
poses = {'head_turn': [('Head', (0, 0, 1), 30)],
         'neck_bend': [('Neck', (1, 0, 0), 20)],
         'shoulder_raise': [('Shoulder.L', (0, 1, 0), 35)],
         'combined': [('Neck', (1, 0, 0), 15), ('Head', (0, 0, 1), 25),
                      ('Shoulder.L', (0, 1, 0), 30)]}
report = {'samples': {k: {region: int(mask.sum()) for region, mask in model[3].items()}
                      for k, model in models.items()}, 'poses': {}}
for label, path in (('baseline', a.baseline), ('candidate', a.candidate)):
    with path.open('rb') as stream:
        report[label+'_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
for name, rotations in poses.items():
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()
    for bone, axis, degrees in rotations:
        rig.pose.bones[bone].rotation_mode = 'QUATERNION'
        local_axis = rig.data.bones[bone].matrix_local.to_3x3().inverted() @ Vector(axis)
        rig.pose.bones[bone].rotation_quaternion = Quaternion(local_axis.normalized(), np.deg2rad(degrees))
    bpy.context.view_layer.update()
    posed = gaps()
    report['poses'][name] = {}
    for label in models:
        error = np.linalg.norm(posed[label]-rest[label], axis=1)*1000
        report['poses'][name][label] = {
            region: dict(zip(('p50_mm', 'p95_mm', 'max_mm'),
                        map(float, np.quantile(error[mask], [.5, .95, 1]))))
            for region, mask in models[label][3].items() if mask.any()}
print('NECK_MOTION', json.dumps(report), flush=True)
if a.execute:
    with a.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
