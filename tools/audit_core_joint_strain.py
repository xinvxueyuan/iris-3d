"""Measure posed Core surface strain around anatomical joints in Blender.

The reported singular values describe triangle stretch under the actual
armature modifier. They are area-weighted over a spherical joint neighborhood.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

parser = argparse.ArgumentParser()
for name in ('source', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--angle-scale', type=float, default=1.)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
if not 0 < args.angle_scale <= 1.5:
    raise SystemExit('Angle scale outside supported range')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
rig = bpy.data.objects['Iris']
if rig.animation_data:
    rig.animation_data_clear()
objects = [bpy.data.objects[n] for n in ('Module_Body_Skin', 'Module_Hands_Skin')]
if 'Module_Body_Anatomy' in bpy.data.objects:
    objects.append(bpy.data.objects['Module_Body_Anatomy'])
for obj in objects:
    if obj.data.shape_keys:
        for key in obj.data.shape_keys.key_blocks:
            if key.name != 'Basis':
                key.value = 0
for bone in rig.pose.bones:
    bone.matrix_basis = Matrix.Identity(4)
bpy.context.view_layer.update()

def coordinates(obj, graph):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3).astype(np.float64)
    transform = np.array(evaluated.matrix_world, np.float64)
    co = co @ transform[:3, :3].T + transform[:3, 3]
    evaluated.to_mesh_clear()
    return co

graph = bpy.context.evaluated_depsgraph_get()
meshes = {}
for obj in objects:
    obj.data.calc_loop_triangles()
    indices = np.empty(len(obj.data.loop_triangles) * 3, np.int32)
    obj.data.loop_triangles.foreach_get('vertices', indices)
    meshes[obj.name] = (coordinates(obj, graph), indices.reshape(-1, 3))

def weighted_quantiles(values, weights, quantiles):
    order = np.argsort(values)
    cumulative = np.cumsum(weights[order])
    return np.interp(np.array(quantiles) * cumulative[-1], cumulative, values[order]).tolist()

def strain(rest, posed, faces, center, radius):
    p = rest[faces]
    centroid = p.mean(axis=1)
    selected = np.linalg.norm(centroid - center, axis=1) < radius
    p = p[selected]; q = posed[faces[selected]]
    displacement = np.linalg.norm(q-p, axis=2)
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    length = np.linalg.norm(e1, axis=1)
    cross = np.linalg.norm(np.cross(e1, e2), axis=1)
    valid = (length > 1e-8) & (cross > 2e-12)
    e1, e2, length, cross, q = e1[valid], e2[valid], length[valid], cross[valid], q[valid]
    if not len(q):
        return None
    tangent = e1 / length[:, None]
    along = np.sum(e2 * tangent, axis=1)
    across = cross / length
    # Inverse of the two-dimensional rest-edge matrix in its tangent basis.
    inverse = np.zeros((len(q), 2, 2))
    inverse[:, 0, 0] = 1 / length
    inverse[:, 0, 1] = -along / (length * across)
    inverse[:, 1, 1] = 1 / across
    posed_edges = np.transpose(q[:, 1:] - q[:, :1], (0, 2, 1))
    singular = np.linalg.svd(posed_edges @ inverse, compute_uv=False)
    area = cross * .5
    return {'triangles': len(q), 'rest_area_m2': float(area.sum()),
            'max_vertex_displacement_m': float(displacement.max()),
            'min_stretch_p01_p05_p50': weighted_quantiles(singular[:, 1], area, [.01,.05,.5]),
            'max_stretch_p50_p95_p99': weighted_quantiles(singular[:, 0], area, [.5,.95,.99]),
            'area_fraction_min_stretch_below_0_5': float(area[singular[:, 1] < .5].sum()/area.sum()),
            'area_fraction_max_stretch_above_1_5': float(area[singular[:, 0] > 1.5].sum()/area.sum())}

def bone_head(name):
    return np.array(rig.matrix_world @ rig.data.bones[name].head_local, np.float64)

def direction(name):
    bone = rig.data.bones[name]
    return (rig.matrix_world.to_3x3() @ (bone.tail_local - bone.head_local)).normalized()

def rotate(name, world_axis, degrees):
    bone = rig.pose.bones[name]
    world = rig.matrix_world @ bone.bone.matrix_local
    axis = (world.to_3x3().inverted() @ Vector(world_axis)).normalized()
    bone.rotation_mode = 'QUATERNION'
    bone.rotation_quaternion = Quaternion(axis, math.radians(degrees))

scenarios = []
for side in ('L', 'R'):
    for joint, degrees, radius, toward in [
        ('UpperArm', 120, .13, (0,0,1)),
        ('LowerArm', 125, .095, (0,-1,0)),
        ('Hand', 65, .055, (0,0,1)),
        ('UpperLeg', 95, .15, (0,-1,0)),
        ('LowerLeg', 125, .12, (0,1,0)),
        ('Foot', 40, .075, (0,0,1))]:
        name = joint + '.' + side
        axis = direction(name).cross(Vector(toward)).normalized()
        scenarios.append((name, degrees, radius, axis))
scenarios.extend([('Neck', 45, .09, Vector((0,0,1))),
                  ('Chest', 40, .16, Vector((0,0,1)))])
report = {'source': args.source.name, 'method': 'Area-weighted triangle singular values after isolated joint rotations',
          'limitations': 'Synthetic single-axis poses measure surface strain. They do not measure self-collision or anatomical correctness.',
          'scenarios': {}}
for name, degrees, radius, axis in scenarios:
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    rotate(name, axis, degrees*args.angle_scale)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    center = bone_head(name)
    result = {}
    for obj in objects:
        rest, faces = meshes[obj.name]
        posed = coordinates(obj, graph)
        if posed.shape != rest.shape:
            raise SystemExit('Evaluated topology changed')
        stats = strain(rest, posed, faces, center, radius)
        if stats:
            result[obj.name] = stats
    report['scenarios'][name] = {'degrees': degrees*args.angle_scale, 'radius_m': radius, 'objects': result}
print('CORE_JOINT_STRAIN', json.dumps({n: {k: v for k, v in s['objects'].items()}
      for n, s in report['scenarios'].items()}), flush=True)
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
