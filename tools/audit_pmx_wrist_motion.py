"""Measure PMX wrist skinning with the mapped rig, without native MMD playback."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

p = argparse.ArgumentParser()
for name in ('source', 'pmx', 'parser', 'bone-map', 'patch', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(x.is_file() for x in (a.source, a.pmx, a.parser, a.bone_map, a.patch)) or a.output.exists():
    raise SystemExit('Invalid paths')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from wrist_patch_common import WristPatch
from pmx_wrist_subdivide import subdivide_wrist

mapping = json.loads(a.bone_map.read_text(encoding='utf-8'))
spec = importlib.util.spec_from_file_location('pmx', str(a.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(a.pmx.resolve()))
wrist = WristPatch(a.patch, 'pmx')
if wrist.subdivision_levels:
    subdivide_wrist(model, pmx, mapping, wrist.subdivision_levels)
pos = np.array([v.co for v in model.vertices])[:, [0, 2, 1]]*.1
bone_names = {i: mapping[b.name] for i, b in enumerate(model.bones) if b.name in mapping}

def weights(w):
    if w.type == pmx.BoneWeight.BDEF1:
        pairs = [(w.bones[0], 1.)]
    elif w.type == pmx.BoneWeight.BDEF2:
        pairs = zip(w.bones, (w.weights[0], 1-w.weights[0]))
    elif w.type == pmx.BoneWeight.BDEF4:
        pairs = zip(w.bones, w.weights)
    else:
        raise ValueError('Unsupported PMX deformation type')
    return [(bone_names[b], float(v)) for b,v in pairs if v > 1e-7]

def material(name):
    offset = 0
    for mat in model.materials:
        n = mat.vertex_count//3
        if mat.name_e == name:
            return np.array(model.faces[offset:offset+n])
        offset += n
    raise ValueError('Missing '+name)

body_faces, hand_faces = material('Iris_Body_Skin'), material('Skin_8')
hand_ids = np.unique(hand_faces)
base = pos.copy()
candidate = pos.copy()
original_weights = {int(i): weights(model.vertices[int(i)].weight)
                    for i in np.unique(np.concatenate((body_faces.ravel(), hand_faces.ravel())))}
candidate_weights = dict(original_weights)
for i in hand_ids:
    j = wrist.match(pos[i])
    if j is not None:
        candidate[i] += wrist.data['delta'][j]
        candidate_weights[int(i)] = wrist.weights(j)
wrist.verify()
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
rig = bpy.data.objects['Iris']
rig.animation_data_clear()
for b in rig.pose.bones:
    b.matrix_basis.identity()
names = sorted({n for row in original_weights.values() for n, _ in row} |
               {n for row in candidate_weights.values() for n, _ in row})
if any(n not in rig.data.bones for n in names):
    raise ValueError('Missing rig bone')
pmx_heads = {mapping[b.name]: np.array(b.location)[[0,2,1]]*.1
             for b in model.bones if b.name in mapping}
pivot_error = max(np.linalg.norm(pmx_heads[n]-np.array(rig.data.bones[n].head_local)) for n in names)

def nearest_pairs(hand_points):
    tree = BVHTree.FromPolygons(hand_points.tolist(), hand_faces.tolist(), all_triangles=True)
    return tree

pairs = {}
for side in ('L', 'R'):
    center = np.array(rig.data.bones['Hand.'+side].head_local)
    axis = center-np.array(rig.data.bones['LowerArm.'+side].head_local)
    axis /= np.linalg.norm(axis)
    ids = np.unique(body_faces)
    t = (base[ids]-center)@axis
    rad = np.linalg.norm(base[ids]-center-t[:,None]*axis, axis=1)
    ids = ids[(t > -.035) & (t < -.008) & (rad > .008)]
    trees = [nearest_pairs(v) for v in (base, candidate)]
    rows = []
    for i in ids:
        matches = []
        for v, tree in zip((base, candidate), trees):
            hit, _, face, distance = tree.find_nearest(base[i])
            tri = hand_faces[face]
            q = v[tri]
            uv = np.linalg.lstsq(np.column_stack((q[1]-q[0],q[2]-q[0])),
                                 np.array(hit)-q[0],rcond=None)[0]
            bary = np.maximum([1-uv.sum(),*uv],0); bary /= bary.sum()
            matches.append((tri,bary,float(distance)))
        if matches[1][2] < .004:
            rows.append((int(i), *matches))
    if not rows:
        raise ValueError('No wrist contact samples')
    pairs[side] = rows

def deform(points, rows, transforms, ids):
    out = {}
    for i in ids:
        x = np.append(points[i], 1.)
        out[i] = sum((transforms[n]@x)[:3]*w for n,w in rows[i])
    return out

def measure():
    transforms = {n: np.array(rig.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted())
                  for n in names}
    ids = set(i for rows in pairs.values() for i,_,_ in rows)
    for rows in pairs.values():
        for _, left, right in rows:
            ids.update(map(int,left[0])); ids.update(map(int,right[0]))
    b = deform(base, original_weights, transforms, ids)
    hands = [deform(v, w, transforms, ids) for v,w in ((base,original_weights),(candidate,candidate_weights))]
    result = {}
    for side, rows in pairs.items():
        result[side] = []
        for k in range(2):
            result[side].append(np.array([b[i]-sum(hands[k][int(j)]*w for j,w in
                zip(row[k][0],row[k][1])) for i,*row in rows]))
    return result

bpy.context.view_layer.update()
rest = measure()
poses = {'flex':[('Hand.', 'flex',35)], 'deviation':[('Hand.', 'deviation',25)],
         'twist':[('LowerArmTwist.', 'twist',60)],
         'combined':[('Hand.','flex',25),('LowerArmTwist.','twist',45)]}
report = {'pivot_error_mm':float(pivot_error*1000), 'poses':{}, 'samples':{}}
for side, rows in pairs.items():
    report['samples'][side] = {'count':len(rows), 'rest_distance_mm':{
        label:np.quantile([r[k+1][2]*1000 for r in rows],[.5,.95,1]).tolist()
        for k,label in enumerate(('baseline','candidate'))}}
for label, rotations in poses.items():
    for b in rig.pose.bones:
        b.matrix_basis.identity()
    for prefix, kind, angle in rotations:
        for side in ('L','R'):
            name = prefix+side
            axis = ((rig.data.bones['Hand.'+side].head_local-rig.data.bones['LowerArm.'+side].head_local)
                    if kind=='twist' else Vector((0,1,0) if kind=='flex' else (0,0,1)))
            local = rig.data.bones[name].matrix_local.to_3x3().inverted() @ axis
            b = rig.pose.bones[name]; b.rotation_mode='QUATERNION'
            b.rotation_quaternion = Quaternion(local.normalized(), np.deg2rad(angle))
    bpy.context.view_layer.update()
    posed = measure()
    report['poses'][label] = {}
    for side in pairs:
        report['poses'][label][side] = {}
        for k, variant in enumerate(('baseline','candidate')):
            error = np.linalg.norm(posed[side][k]-rest[side][k], axis=1)*1000
            report['poses'][label][side][variant] = np.quantile(error,[.5,.95,1]).tolist()
with a.patch.open('rb') as f:
    report['patch_sha256'] = hashlib.file_digest(f,'sha256').hexdigest()
with a.pmx.open('rb') as f:
    report['source_pmx_sha256'] = hashlib.file_digest(f,'sha256').hexdigest()
report['method'] = 'PMX BDEF linear skinning with mapped Blender bone transforms; native MMD unverified'
print('PMX_WRIST_MOTION', json.dumps(report), flush=True)
if a.execute:
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(report,f,indent=2); f.write('\n')
