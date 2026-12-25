"""Fit the hand's proximal surface to the anatomical forearm in both formats."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pmx_wrist_subdivide import subdivide_wrist

p = argparse.ArgumentParser()
for name in ('source', 'pmx', 'parser', 'bone-map', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
p.add_argument('--subdivide-pmx', action='store_true', help='Refine the low-resolution PMX wrist locally')
p.add_argument('--verify-patch', type=Path, help='Verify an existing patch and write a geometry report')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(x.is_file() for x in (a.source, a.pmx, a.parser, a.bone_map)) or a.output.exists():
    raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
rig = bpy.data.objects['Iris']
mapping = json.loads(a.bone_map.read_text(encoding='utf-8'))
spec = importlib.util.spec_from_file_location('pmx', str(a.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(a.pmx.resolve()))
if a.subdivide_pmx:
    subdivide_wrist(model, pmx, mapping)

def smooth(lo, hi, x):
    t = np.clip((x-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)

def blender_mesh(name):
    obj = bpy.data.objects[name]
    if not np.allclose(np.array(obj.matrix_world), np.eye(4)):
        raise ValueError('Expected identity mesh transform')
    mesh = obj.data
    mesh.calc_loop_triangles()
    v = np.array([x.co[:] for x in mesh.vertices], np.float32)
    n = np.array([x.normal[:] for x in mesh.vertices], np.float32)
    f = np.array([x.vertices[:] for x in mesh.loop_triangles], np.int32)
    names = {g.index: g.name for g in obj.vertex_groups}
    def weights(i):
        return {names[g.group]: float(g.weight) for g in mesh.vertices[int(i)].groups if g.weight > 1e-7}
    return v, f, weights, n

pv = np.array([v.co for v in model.vertices], np.float32)[:, [0, 2, 1]]*.1
def pmx_material(name):
    offset = 0
    for mat in model.materials:
        count = mat.vertex_count//3
        if mat.name_e == name:
            faces = np.array(model.faces[offset:offset+count], np.int32)
            ids, inverse = np.unique(faces, return_inverse=True)
            return ids, inverse.reshape(-1, 3)
        offset += count
    raise ValueError('Missing PMX material '+name)
def pmx_weights(i):
    w = model.vertices[int(i)].weight
    if w.type == pmx.BoneWeight.BDEF1:
        pairs = [(w.bones[0], 1.)]
    elif w.type == pmx.BoneWeight.BDEF2:
        pairs = zip(w.bones, (w.weights[0], 1-w.weights[0]))
    elif w.type == pmx.BoneWeight.BDEF4:
        pairs = zip(w.bones, w.weights)
    else:
        raise ValueError(f'Unsupported PMX skinning type {w.type}')
    result = {}
    for bone, weight in pairs:
        if weight <= 1e-7:
            continue
        name = mapping.get(model.bones[bone].name)
        if name is None:
            raise ValueError('Unmapped PMX bone')
        result[name] = result.get(name, 0.)+float(weight)
    return result

def fit(body, hands, sides=('L', 'R')):
    bv, bf, bw, bn = body
    hv, hf, hw, hn = hands
    tree = BVHTree.FromPolygons(bv.tolist(), bf.tolist(), all_triangles=True)
    out = hv.copy()
    overrides = {}
    for side in sides:
        c = np.array(rig.data.bones['Hand.'+side].head_local)
        axis = c-np.array(rig.data.bones['LowerArm.'+side].head_local)
        axis /= np.linalg.norm(axis)
        t = (hv-c)@axis
        ids = np.flatnonzero((t > -.0185) & (t < .008) & ((hv[:, 0] > 0) == (side == 'L')))
        for i in ids:
            old_t = t[i]
            radial = hv[i]-(c+axis*old_t)
            radius = np.linalg.norm(radial)
            if radius < 1e-6:
                continue
            direction = radial/radius
            new_t = old_t-.018*(1-smooth(-.017, .008, old_t))
            if new_t >= .008:
                continue
            def ray(at):
                center = c+axis*at
                hit, normal, face, _ = tree.ray_cast(center+direction*.07, -direction, .07)
                if hit is None:
                    return None
                r = float(np.dot(np.array(hit)-center, direction))
                return (r, np.array(hit), face) if .005 < r < .05 else None
            anchor = min(new_t, -.020)
            sample = ray(anchor)
            if sample is None:
                continue
            r, hit, face = sample
            if new_t > anchor:
                rear = ray(anchor-.007)
                slope = np.clip((r-rear[0])/.007, -.7, .7) if rear else 0.
                r += (new_t-anchor)*slope
            gate = smooth(-.035, -.020, new_t)*(1-smooth(-.006, .008, new_t))
            inset = -.0014+.0024*smooth(-.026, -.011, new_t)
            target_r = r+inset
            fitted_r = radius+gate*(target_r-radius)
            # Keep the translated cap inside the forearm before it emerges.
            cap_gate = smooth(-.045, -.035, new_t)*(1-smooth(-.022, -.014, new_t))
            excess = fitted_r-(r-.0015)
            excess = .5*(excess+np.sqrt(excess*excess+.0002**2))
            fitted_r -= cap_gate*excess
            out[i] = c+axis*new_t+direction*fitted_r
            weight_gate = smooth(-.035, -.022, new_t)*(1-smooth(-.009, .008, new_t))
            if weight_gate <= 1e-6:
                continue
            tri = bf[face]
            q = bv[tri]
            uv = np.linalg.lstsq(np.column_stack((q[1]-q[0], q[2]-q[0])), hit-q[0], rcond=None)[0]
            bary = np.maximum([1-uv.sum(), *uv], 0); bary /= bary.sum()
            target = {}
            for j, share in zip(tri, bary):
                for name, value in bw(j).items():
                    target[name] = target.get(name, 0.)+share*value
            original = hw(i)
            total = sum(target.values())
            if total <= 0 or not original:
                raise ValueError('Unweighted wrist surface')
            row = {k: (1-weight_gate)*v for k, v in original.items()}
            for k, v in target.items():
                row[k] = row.get(k, 0.)+weight_gate*v/total
            ranked = sorted(((k, v) for k, v in row.items() if v > 1e-7), key=lambda x: -x[1])[:4]
            total = sum(v for _, v in ranked)
            overrides[int(i)] = {k: v/total for k, v in ranked}
    # Smooth normal changes across UV splits while keeping authored normals.
    _, weld = np.unique(hv.round(6), axis=0, return_inverse=True)
    wf = weld[hf]
    def geometric(v):
        q = v[hf]
        cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
        n = np.zeros((int(weld.max())+1, 3), np.float32)
        for j in range(3):
            np.add.at(n, wf[:, j], cross)
        n = n[weld]
        return n/np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)
    normal_delta = geometric(out)-geometric(hv)
    # At the visible crossing, follow the forearm's smooth normal field.
    posed_n = hn+normal_delta
    posed_n /= np.maximum(np.linalg.norm(posed_n,axis=1)[:,None],1e-12)
    for side in sides:
        c = np.array(rig.data.bones['Hand.'+side].head_local)
        axis = c-np.array(rig.data.bones['LowerArm.'+side].head_local)
        axis /= np.linalg.norm(axis)
        t = (out-c)@axis
        radial = np.linalg.norm(out-c-t[:,None]*axis,axis=1)
        for i in np.flatnonzero((t > -.025)&(t < -.008)&(radial > .008)&(radial < .045)):
            hit, _, face, distance = tree.find_nearest(out[i])
            if hit is None or distance > .003:
                continue
            tri = bf[face]; q = bv[tri]
            uv = np.linalg.lstsq(np.column_stack((q[1]-q[0],q[2]-q[0])),
                                 np.array(hit)-q[0],rcond=None)[0]
            bary = np.maximum([1-uv.sum(),*uv],0); bary /= bary.sum()
            normal = (bn[tri]*bary[:,None]).sum(axis=0)
            normal /= max(np.linalg.norm(normal),1e-12)
            agree = smooth(0,.6,float(np.dot(posed_n[i],normal)))
            blend = (1-smooth(.0005,.003,distance))*agree
            n = (1-blend)*posed_n[i]+blend*normal
            posed_n[i] = n/max(np.linalg.norm(n),1e-12)
    normal_delta = posed_n-hn
    changed = np.flatnonzero((np.linalg.norm(out-hv, axis=1) > 1e-7) |
                             (np.linalg.norm(normal_delta, axis=1) > 1e-6) |
                             np.isin(np.arange(len(hv)), list(overrides)))
    unique, first, inverse = np.unique(hv[changed].round(6), axis=0, return_index=True, return_inverse=True)
    chosen = changed[first]
    names = sorted({k for i in chosen for k in overrides.get(int(i), hw(i))})
    lookup = {n: i for i, n in enumerate(names)}
    ids = np.zeros((len(chosen), 4), np.int32)
    weights = np.zeros((len(chosen), 4), np.float32)
    for j, i in enumerate(chosen):
        row = sorted(overrides.get(int(i), hw(i)).items(), key=lambda x: -x[1])[:4]
        total = sum(v for _, v in row)
        if total <= 0:
            raise ValueError('Unweighted hand vertex')
        for k, (name, value) in enumerate(row):
            ids[j, k], weights[j, k] = lookup[name], value/total
    if not set(names) <= {b.name for b in rig.data.bones}:
        raise ValueError('Unknown rig bone')
    before, after = hv[hf], out[hf]
    n0 = np.cross(before[:, 1]-before[:, 0], before[:, 2]-before[:, 0])
    n1 = np.cross(after[:, 1]-after[:, 0], after[:, 2]-after[:, 0])
    area = np.linalg.norm(n0, axis=1)*np.linalg.norm(n1, axis=1)
    dot = (n0*n1).sum(1)/np.maximum(area, 1e-20)
    affected = np.any(np.linalg.norm(out[hf]-hv[hf], axis=2) > 1e-7, axis=1)
    edges0 = np.concatenate((before[affected,1]-before[affected,0],
                             before[affected,2]-before[affected,1],
                             before[affected,0]-before[affected,2]))
    edges1 = np.concatenate((after[affected,1]-after[affected,0],
                             after[affected,2]-after[affected,1],
                             after[affected,0]-after[affected,2]))
    lengths = np.linalg.norm(edges0, axis=1)
    ratios = np.linalg.norm(edges1[lengths > 1e-8], axis=1)/lengths[lengths > 1e-8]
    stats = {'source_vertices': len(hv), 'patch_positions': len(chosen),
             'affected_faces': int(affected.sum()), 'reversed_faces': int((affected & (dot < 0)).sum()),
             'minimum_face_dot': float(dot[affected].min()),
             'edge_length_ratio_p05_p50_p95_max': np.quantile(ratios, [.05,.5,.95,1]).tolist(),
             'max_displacement_mm': float(np.linalg.norm(out-hv, axis=1).max()*1000),
             'max_weight_sum_error': float(abs(weights.sum(1)-1).max())}
    exposure = {}
    for side in sides:
        c = np.array(rig.data.bones['Hand.'+side].head_local)
        axis = c-np.array(rig.data.bones['LowerArm.'+side].head_local)
        axis /= np.linalg.norm(axis)
        t = (out-c)@axis
        values, locations = [], []
        for i in np.flatnonzero((t > -.036) & (t < -.019) & ((out[:,0]>0) == (side=='L'))):
            radial = out[i]-c-axis*t[i]
            r = np.linalg.norm(radial)
            if r < 1e-6:
                continue
            direction = radial/r
            center = c+axis*t[i]
            hit, _, _, _ = tree.ray_cast(center+direction*.07, -direction, .07)
            if hit:
                values.append(1000*(r-np.dot(np.array(hit)-center,direction)))
                locations.append([float((hv[i]-c)@axis*1000), float(t[i]*1000)])
        exposure[side] = {'samples':len(values), 'outside':int(sum(x>0 for x in values)),
                          'radius_difference_mm':np.quantile(values,[0,.5,.95,1]).tolist() if values else None,
                          'worst_original_and_fitted_t_mm': locations[int(np.argmax(values))] if values else None}
    stats['proximal_exposure'] = exposure
    return {'positions': hv[chosen], 'delta': (out-hv)[chosen],
            'normal_delta': normal_delta[chosen], 'joint_names': np.array(names),
            'joint_ids': ids, 'joint_weights': weights}, stats

core, core_report = fit(blender_mesh('Module_Body_Anatomy'), blender_mesh('Module_Hands_Skin'))
bi, bf = pmx_material('Iris_Body_Skin')
hi, hf = pmx_material('Skin_8')
def subset_weights(ids):
    return lambda i: pmx_weights(ids[int(i)])
pn = np.array([v.normal for v in model.vertices],np.float32)[:,[0,2,1]]
pmx_data, pmx_report = fit((pv[bi], bf, subset_weights(bi),pn[bi]),
                           (pv[hi], hf, subset_weights(hi),pn[hi]))
report = {'core': core_report, 'pmx': pmx_report}
print('WRIST_FIT', json.dumps(report), flush=True)
if a.execute:
    arrays = {**{'core_'+k: v for k, v in core.items()}, **{'pmx_'+k: v for k, v in pmx_data.items()}}
    if a.subdivide_pmx:
        arrays['pmx_subdivision_levels'] = np.array(2)
    if a.verify_patch:
        with np.load(a.verify_patch, allow_pickle=False) as saved:
            for name, value in arrays.items():
                if not np.array_equal(saved[name], value):
                    raise ValueError('Geometry patch differs: '+name)
        with a.verify_patch.open('rb') as stream:
            report['patch_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        with a.output.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    else:
        with a.output.open('xb') as stream:
            np.savez_compressed(stream, **arrays)
