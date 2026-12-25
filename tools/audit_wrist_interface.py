"""Measure wrist overlap and relative motion on the actual Blender rig."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wrist_patch_common import apply_blender_wrist

p = argparse.ArgumentParser()
for name in ('source', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
p.add_argument('--wrist-patch', type=Path)
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
if a.wrist_patch:
    if not a.wrist_patch.is_file():
        raise ValueError('Missing wrist patch')
    print('WRIST_BLEND_MATCHED', apply_blender_wrist(a.wrist_patch), flush=True)
rig = bpy.data.objects['Iris']
body = bpy.data.objects['Module_Body_Anatomy']
hands = bpy.data.objects['Module_Hands_Skin']
if any(not np.allclose(np.array(o.matrix_world), np.eye(4)) for o in (rig, body, hands)):
    raise ValueError('Expected identity object transforms')

def geometry(obj):
    m = obj.data
    m.calc_loop_triangles()
    v = np.array([x.co[:] for x in m.vertices])
    f = np.array([x.vertices[:] for x in m.loop_triangles])
    return v, f, BVHTree.FromPolygons(v.tolist(), f.tolist(), all_triangles=True)

bv, bf, bt = geometry(body)
hv, hf, ht = geometry(hands)
report = {'hand_preserve_volume': any(getattr(m, 'use_deform_preserve_volume', False)
                                       for m in hands.modifiers if m.type == 'ARMATURE'),
          'body_preserve_volume': any(getattr(m, 'use_deform_preserve_volume', False)
                                       for m in body.modifiers if m.type == 'ARMATURE'),
          'sides': {}}
samples = {}
def quant(values):
    return np.quantile(values, [0, .5, .95, 1]).tolist() if len(values) else None
for side in ('L', 'R'):
    c = np.array(rig.data.bones['Hand.'+side].head_local)
    axis = c-np.array(rig.data.bones['LowerArm.'+side].head_local)
    axis /= np.linalg.norm(axis)
    u = np.cross(axis, [0., 0., 1.]); u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    sections = []
    for t in np.linspace(-.05, .02, 71):
        center = c+axis*t
        body_r, hand_r = [], []
        for theta in np.linspace(0, 2*np.pi, 72, endpoint=False):
            direction = u*np.cos(theta)+v*np.sin(theta)
            origin = center+direction*.07
            for tree, radii in ((bt, body_r), (ht, hand_r)):
                hit, _, _, _ = tree.ray_cast(origin, -direction, .07)
                radii.append(float(np.dot(np.array(hit)-center, direction)) if hit else None)
        diff = [1000*(h-b) for h, b in zip(hand_r, body_r) if h is not None and b is not None]
        sections.append({'t_mm': float(t*1000), 'body_hits': sum(x is not None for x in body_r),
                         'hand_hits': sum(x is not None for x in hand_r), 'hand_minus_body_mm': quant(diff)})
    # Pair visible, similarly oriented surfaces near the wrist for pose tests.
    t = (bv-c)@axis
    radial = bv-(c+t[:, None]*axis)
    ids = np.flatnonzero((t > -.035) & (t < .005) & (np.linalg.norm(radial, axis=1) > .008))
    pairs = []
    for i in ids:
        hit, normal, face, distance = ht.find_nearest(bv[i])
        if hit is None or distance > .004:
            continue
        tri = hf[face]
        q = hv[tri]
        uv = np.linalg.lstsq(np.column_stack((q[1]-q[0], q[2]-q[0])),
                             np.array(hit)-q[0], rcond=None)[0]
        bary = np.maximum([1-uv.sum(), *uv], 0); bary /= bary.sum()
        body_normal = np.array(body.data.vertices[int(i)].normal)
        if np.dot(body_normal, normal) < .25:
            continue
        pairs.append((i, tri, bary, distance*1000))
    samples[side] = pairs
    report['sides'][side] = {'sections': sections, 'contact_pairs': len(pairs),
                              'rest_distance_mm': quant([x[3] for x in pairs])}

rig.animation_data_clear()
for bone in rig.pose.bones:
    bone.matrix_basis.identity()
bpy.context.view_layer.update()
def evaluated(obj):
    return np.array([v.co[:] for v in obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices])
def gaps():
    b, h = evaluated(body), evaluated(hands)
    return {side: np.array([b[i]-(h[tri]*w[:, None]).sum(0) for i, tri, w, _ in pairs])
            for side, pairs in samples.items()}
rest = gaps()
poses = {'flex': [('Hand.', (0, 1, 0), 35)],
         'deviation': [('Hand.', (0, 0, 1), 25)],
         'twist': [('LowerArmTwist.', 'forearm', 60)],
         'combined': [('Hand.', (0, 1, 0), 25), ('LowerArmTwist.', 'forearm', 45)]}
for name, rotations in poses.items():
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()
    for prefix, axis, angle in rotations:
        for side in ('L', 'R'):
            bone = rig.pose.bones[prefix+side]
            direction = (rig.data.bones['Hand.'+side].head_local-
                         rig.data.bones['LowerArm.'+side].head_local) if axis == 'forearm' else Vector(axis)
            local = rig.data.bones[prefix+side].matrix_local.to_3x3().inverted() @ direction
            bone.rotation_mode = 'QUATERNION'
            bone.rotation_quaternion = Quaternion(local.normalized(), np.deg2rad(angle))
    bpy.context.view_layer.update()
    posed = gaps()
    for side in ('L', 'R'):
        error = np.linalg.norm(posed[side]-rest[side], axis=1)*1000
        report['sides'][side].setdefault('motion_mm', {})[name] = quant(error)
with a.source.open('rb') as f:
    report['source_sha256'] = hashlib.file_digest(f, 'sha256').hexdigest()
if a.wrist_patch:
    with a.wrist_patch.open('rb') as f:
        report['patch_sha256'] = hashlib.file_digest(f, 'sha256').hexdigest()
print('WRIST_AUDIT', json.dumps({s: {k: v for k, v in r.items() if k != 'sections'}
                                for s, r in report['sides'].items()}), flush=True)
if a.execute:
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2)
        f.write('\n')
