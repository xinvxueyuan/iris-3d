"""Build an independent, quad-based body beneath the Iris clothing modules.

The dimensions are inferred from the existing rig and fitted clothing. The
candidate is written separately and never modifies the source project.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

parser = argparse.ArgumentParser()
for name in ('source', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--continuous-junctions', action='store_true',
                    help='Extend the body through the original neck and into the wrists')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
rig = bpy.data.objects['Iris']
heads = {b.name: np.array(rig.matrix_world @ b.head_local) for b in rig.data.bones}
def surface(name):
    obj = bpy.data.objects[name]; obj.data.calc_loop_triangles()
    return BVHTree.FromPolygons([(obj.matrix_world @ v.co)[:] for v in obj.data.vertices],
                               [t.vertices[:] for t in obj.data.loop_triangles], all_triangles=True)
if args.continuous_junctions:
    neck_surface = surface('Module_Body_Skin')
    hand_surface = surface('Module_Hands_Skin')
def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return float(t*t*(3-2*t))

vertices = []; faces = []; seams = set()
def vertex(p):
    vertices.append(tuple(float(v) for v in p)); return len(vertices)-1
def seam(a, b):
    seams.add(tuple(sorted((a, b))))
def loop_seam(loop):
    for a, b in zip(loop, loop[1:] + loop[:1]):
        seam(a, b)
def align(previous, ring):
    options = []
    for order in (ring, ring[::-1]):
        for shift in range(len(order)):
            candidate = order[shift:] + order[:shift]
            cost = sum(np.sum((np.array(vertices[a])-vertices[b])**2)
                       for a, b in zip(previous, candidate))
            options.append((cost, candidate))
    return min(options, key=lambda x: x[0])[1]
def bridge(a, b):
    if len(a) != len(b):
        raise ValueError('Ring sizes differ')
    for i in range(len(a)):
        j = (i+1) % len(a)
        faces.append((a[i], a[j], b[j], b[i]))

# z, lateral radius, depth radius, depth center, in meters.
profile = [
    (.895,.127,.067,0), (.912,.130,.068,0), (.935,.128,.066,0),
    (.965,.119,.060,0), (.995,.105,.055,0), (1.03,.092,.050,0),
    (1.07,.087,.049,0), (1.11,.090,.054,0), (1.15,.097,.059,0),
    (1.19,.103,.065,0), (1.23,.110,.066,0), (1.265,.116,.062,0),
    (1.295,.116,.052,0), (1.32,.101,.046,0), (1.338,.063,.034,0),
    (1.35,.032,.024,0), (1.36,.025,.020,0)]
segments = 32
torso = [[vertex((rx*math.cos(2*math.pi*j/segments),
                  cy+ry*math.sin(2*math.pi*j/segments), z))
          for j in range(segments)] for z, rx, ry, cy in profile]
if args.continuous_junctions:
    # Replace the upper rings with the measured source-neck section. The
    # shoulder openings remain on the first fifteen rings.
    neck_z = [1.338,1.347,1.357,1.367,1.377,1.387,1.397,1.407,1.412]
    for r, z in enumerate(neck_z, start=14):
        ring = []
        for j in range(segments):
            theta = 2*math.pi*j/segments
            direction = np.array((math.cos(theta),math.sin(theta),0.))
            hit,_,_,distance = neck_surface.ray_cast((0,0,z),direction,.2)
            if hit is None: raise RuntimeError('Missing neck section')
            ring.append(vertex(np.array((0.,0.,z))+direction*distance))
        if r < len(torso): torso[r] = ring
        else: torso.append(ring)
lo, hi = 11, 14
holes = {1: [(j % segments) for j in range(-3, 3)], -1: list(range(13, 19))}
for r in range(len(torso)-1):
    for j in range(segments):
        if lo <= r < hi and any(j in h for h in holes.values()):
            continue
        k = (j+1) % segments
        faces.append((torso[r][j], torso[r][k], torso[r+1][k], torso[r+1][j]))
    seam(torso[r][8], torso[r+1][8])
faces.append(tuple(torso[-1]))

for side, label in ((1, 'L'), (-1, 'R')):
    center = 0 if side == 1 else 16
    cols = [(center+j) % segments for j in range(-3, 4)]
    opening = ([torso[lo][j] for j in cols]
               + [torso[r][cols[-1]] for r in range(lo+1, hi+1)]
               + [torso[hi][j] for j in cols[-2::-1]]
               + [torso[r][cols[0]] for r in range(hi-1, lo, -1)])
    loop_seam(opening)
    start = heads['UpperArm.'+label]; end = heads['Hand.'+label]
    axis = end-start; length = np.linalg.norm(axis); direction = axis/length
    depth = np.array((0., 1., 0.)); width = np.cross(direction, depth)
    previous = opening; seam_index = None
    arm_rings = [
        (.045,.039,.043), (.085,.038,.041), (.13,.035,.038),
        (.18,.031,.033), (.22,.027,.029), (.245,.026,.027),
        (.275,.029,.030), (.31,.030,.031), (.35,.027,.029),
        (.39,.024,.026), (.43,.020,.023)]
    if args.continuous_junctions:
        arm_rings += [(length+t,.017,.020) for t in (-.025,-.015,-.008,0.,.008,.016)]
    else:
        arm_rings += [(length+.008,.017,.020)]
    for t, rd, rw in arm_rings:
        c = start + direction*t
        ring = []
        for j in range(len(opening)):
            theta = 2*math.pi*j/len(opening)
            radial = depth*rd*math.cos(theta) + width*rw*math.sin(theta)
            if args.continuous_junctions and t > length-.04:
                offset = t-length
                unit = radial/np.linalg.norm(radial)
                sample_t = max(-.01,offset)
                origin = start+direction*(length+sample_t)
                hit,_,_,distance = hand_surface.ray_cast(origin,unit,.08)
                if hit is None: raise RuntimeError('Missing wrist section')
                inset = np.interp(offset,[-.025,-.015,-.008,0,.008,.016],
                                  [.001,.001,.0006,-.0005,-.0012,-.002])
                target = unit*(distance+inset)
                blend = smooth(-.04,-.015,offset)
                radial = radial*(1-blend)+target*blend
            ring.append(vertex(c+radial))
        ring = align(previous, ring)
        bridge(previous, ring)
        if seam_index is None:
            seam_index = min(range(len(ring)), key=lambda j: vertices[ring[j]][2])
        seam(previous[seam_index], ring[seam_index])
        previous = ring
    faces.append(tuple(previous)); loop_seam(previous)

# Divide the pelvis opening into two leg openings with a shared crotch line.
bottom = torso[0]
back, front = bottom[8], bottom[24]
crotch = [back]
for j in range(1, 8):
    t = j/8
    p = (1-t)*np.array(vertices[back]) + t*np.array(vertices[front])
    p[2] -= .028 * math.sin(math.pi*t)
    crotch.append(vertex(p))
crotch.append(front)
for a, b in zip(crotch, crotch[1:]):
    seam(a, b)
for side, label in ((1, 'L'), (-1, 'R')):
    if side == 1:
        opening = [bottom[j % segments] for j in range(24, 41)] + crotch[1:-1]
    else:
        opening = [bottom[j] for j in range(8, 25)] + crotch[-2:0:-1]
    loop_seam(opening)
    hip = heads['UpperLeg.'+label]; knee = heads['LowerLeg.'+label]
    ankle = heads['Foot.'+label]
    previous = opening; seam_index = None
    for z, rx, ry, cy in [
        (.853,.056,.062,0), (.81,.057,.061,-.002), (.76,.055,.058,-.004),
        (.70,.052,.054,-.008), (.65,.048,.048,-.018), (.60,.043,.040,-.024),
        (.56,.039,.039,-.023), (.525,.037,.039,-.020), (.50,.037,.040,-.017),
        (.47,.040,.043,-.009), (.43,.044,.045,.003), (.39,.043,.043,.008),
        (.34,.038,.037,.009), (.29,.034,.032,.007), (.24,.030,.028,.005),
        (.19,.027,.025,.004), (.14,.023,.023,.003), (.095,.020,.022,.003)]:
        x = np.interp(z, [ankle[2], knee[2], hip[2]], [ankle[0], knee[0], hip[0]])
        ring = [vertex((x+rx*math.cos(2*math.pi*j/len(opening)),
                        cy+ry*math.sin(2*math.pi*j/len(opening)), z))
                for j in range(len(opening))]
        ring = align(previous, ring); bridge(previous, ring)
        if seam_index is None:
            seam_index = min(range(len(ring)), key=lambda j: abs(vertices[ring[j]][0]))
        seam(previous[seam_index], ring[seam_index]); previous = ring
    # Ankle to heel, ball and toe. The shoe remains a separate module.
    for cy, z, rx, rz, tilt in [
        (-.008,.058,.027,.028,.65), (-.034,.040,.031,.025,.9),
        (-.067,.032,.035,.021,1), (-.10,.026,.036,.017,1),
        (-.126,.024,.030,.014,1), (-.14,.023,.018,.010,1)]:
        c = np.array((ankle[0], cy, z))
        vertical = np.array((0., -math.sqrt(max(0., 1-tilt*tilt)), tilt))
        ring = [vertex(c + np.array((rx*math.cos(2*math.pi*j/len(opening)), 0, 0))
                       + vertical*rz*math.sin(2*math.pi*j/len(opening)))
                for j in range(len(opening))]
        ring = align(previous, ring); bridge(previous, ring)
        seam(previous[seam_index], ring[seam_index]); previous = ring
    faces.append(tuple(previous)); loop_seam(previous)

used = sorted({i for face in faces for i in face})
remap = {old: new for new, old in enumerate(used)}
vertices = [vertices[i] for i in used]
faces = [tuple(remap[i] for i in face) for face in faces]
seams = {tuple(sorted((remap[a], remap[b]))) for a, b in seams if a in remap and b in remap}
mesh = bpy.data.meshes.new('Iris independent body')
mesh.from_pydata(vertices, [], faces); mesh.update()
for edge in mesh.edges:
    edge.use_seam = tuple(sorted(edge.vertices)) in seams
bm = bmesh.new(); bm.from_mesh(mesh)
bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
bm.to_mesh(mesh); bm.free(); mesh.update()
obj = bpy.data.objects.new('Iris body candidate', mesh)
bpy.context.collection.objects.link(obj)
bpy.ops.object.select_all(action='DESELECT'); obj.select_set(True)
bpy.context.view_layer.objects.active = obj
sub = obj.modifiers.new('Body smoothing', 'SUBSURF'); sub.levels = 2
bpy.ops.object.modifier_apply(modifier=sub.name)
mesh = obj.data
mesh.update()
# Broad anatomical landmarks keep the surface continuous across joint loops.
co = np.array([v.co[:] for v in mesh.vertices], np.float64)
normal = np.array([v.normal[:] for v in mesh.vertices], np.float64)
offset = np.zeros(len(co))
def landmark(center, radii, amount, facing=None):
    global offset
    d = (co-np.array(center))/np.array(radii)
    strength = np.exp(-.5*np.sum(d*d, axis=1))
    if facing is not None:
        strength *= np.maximum(0., normal @ np.array(facing))**2
    offset += amount*strength
landmark((0,-.052,1.315), (.075,.035,.008), .0025, (0,-1,0))
landmark((0,.050,1.19), (.012,.035,.15), -.002, (0,1,0))
for side in (1,-1):
    landmark((side*.067,.050,1.255), (.035,.03,.045), .003, (0,1,0))
    landmark((side*.115,0,1.304), (.035,.04,.032), .003)
    landmark((side*.070,-.055,1.10), (.035,.025,.10), .0015, (0,-1,0))
    elbow = heads['LowerArm.'+('L' if side == 1 else 'R')]
    landmark(elbow + np.array((0,.018,0)), (.025,.025,.025), .003, (0,1,0))
    knee = heads['LowerLeg.'+('L' if side == 1 else 'R')]
    landmark(knee + np.array((0,-.032,0)), (.025,.02,.035), .004, (0,-1,0))
    landmark((side*.071,.035,.39), (.033,.025,.075), .004, (0,1,0))
    landmark((side*.071,-.033,.29), (.012,.025,.11), .002, (0,-1,0))
    landmark((side*.094,.003,.095), (.012,.018,.016), .003)
for vertex_item, point in zip(mesh.vertices, co + normal*offset[:,None]):
    vertex_item.co = point
mesh.update()
for polygon in mesh.polygons:
    polygon.use_smooth = True
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=.008)
bpy.ops.uv.pack_islands(rotate=True, margin=.008)
bpy.ops.object.mode_set(mode='OBJECT')

def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return float(t*t*(3-2*t))
def blend_chain(names, boundaries, widths, t):
    result = {names[0]: 1.}
    for name, boundary, width in zip(names[1:], boundaries, widths):
        alpha = smooth(boundary-width, boundary+width, t)
        result = {k: v*(1-alpha) for k, v in result.items()}
        result[name] = alpha
    return result
def weights(p):
    x, y, z = p; side = 'L' if x >= 0 else 'R'; ax = abs(x)
    torso_w = blend_chain(['Hips','Spine','Chest'], [1.025,1.19], [.065,.07], z)
    neck = smooth(1.30,1.36,z)
    torso_w = {k:v*(1-neck) for k,v in torso_w.items()}
    torso_w['Neck'] = neck
    hip = heads['UpperLeg.'+side]; knee = heads['LowerLeg.'+side]; ankle = heads['Foot.'+side]
    leg_alpha = 1-smooth(.86, .975, z)
    if leg_alpha > 0:
        down = -z
        leg = {}
        width = .0005 + .035*smooth(.78,.87,z)
        left = smooth(-width,width,x)
        for leg_side, share in (('L',left),('R',1-left)):
            chain = blend_chain(['UpperLeg.'+leg_side,'LowerLeg.'+leg_side,'Foot.'+leg_side],
                                [-knee[2],-ankle[2]], [.075,.045], down)
            toe = smooth(.075,.125,-y) * (1-smooth(.045,.09,z))
            chain = {k:v*(1-toe)*share for k,v in chain.items()}
            chain['Toes.'+leg_side] = toe*share
            leg.update(chain)
        torso_w = {k: v*(1-leg_alpha) for k,v in torso_w.items()}
        for k,v in leg.items(): torso_w[k] = torso_w.get(k,0) + leg_alpha*v
    start = heads['UpperArm.'+side]; end = heads['Hand.'+side]
    axis = end-start; length = np.linalg.norm(axis); axis /= length
    t = float(np.dot(p-start, axis))
    distance = np.linalg.norm(p-(start+axis*np.clip(t,0,length)))
    arm_alpha = smooth(-.045,.06,t) * smooth(.065,.15,ax) * (1-smooth(.065,.14,distance))
    shoulder = smooth(.045,.115,ax) * smooth(1.24,1.32,z) * (1-arm_alpha)
    torso_w = {k: v*(1-shoulder) for k,v in torso_w.items()}
    torso_w['Shoulder.'+side] = shoulder
    arm = blend_chain(['UpperArm.'+side,'UpperArmTwist.'+side,'LowerArm.'+side,
                       'LowerArmTwist.'+side,'Hand.'+side],
                      [.16,.238,.385,length], [.055,.065,.06,.045], t)
    result = {k: v*(1-arm_alpha) for k,v in torso_w.items()}
    for k,v in arm.items(): result[k] = result.get(k,0) + arm_alpha*v
    return result

bone_names = [b.name for b in rig.data.bones]
name_to_index = {n:i for i,n in enumerate(bone_names)}
coords = np.array([v.co[:] for v in mesh.vertices], np.float32)
normals = np.array([v.normal[:] for v in mesh.vertices], np.float32)
joint_ids = np.zeros((len(coords),4), np.int32); joint_weights = np.zeros((len(coords),4), np.float32)
for i, p in enumerate(coords.astype(np.float64)):
    values = sorted(((k,v) for k,v in weights(p).items() if v > 1e-7),
                    key=lambda x: -x[1])[:4]
    if any(k not in name_to_index for k,v in values):
        raise ValueError('Missing rig bone')
    total = sum(v for k,v in values)
    for j,(name,value) in enumerate(values):
        joint_ids[i,j] = name_to_index[name]; joint_weights[i,j] = value/total
mesh.calc_loop_triangles()
tri = np.array([t.vertices[:] for t in mesh.loop_triangles], np.int32)
poly_counts = np.array([p.loop_total for p in mesh.polygons], np.int32)
loop_vertices = np.array([l.vertex_index for l in mesh.loops], np.int32)
uv = np.array([l.uv[:] for l in mesh.uv_layers.active.data], np.float32)
tri_uv = np.array([[mesh.uv_layers.active.data[i].uv[:] for i in t.loops]
                   for t in mesh.loop_triangles], np.float32)
q = tri_uv.astype(np.float64)
du = np.transpose(q[:,1:] - q[:,:1], (0,2,1))
p = coords[tri].astype(np.float64)
dp = np.transpose(p[:,1:] - p[:,:1], (0,2,1))
valid = abs(np.linalg.det(du)) > 1e-12
singular = np.linalg.svd(dp[valid] @ np.linalg.inv(du[valid]), compute_uv=False)
ratio = singular[:,0] / np.maximum(singular[:,1], 1e-12)
report = {'vertices': len(coords), 'polygons': len(poly_counts), 'triangles': len(tri),
          'quad_fraction': float(np.mean(poly_counts == 4)), 'uv_degenerate': int((~valid).sum()),
          'uv_anisotropy_p50_p95_p99': np.quantile(ratio,[.5,.95,.99]).tolist(),
          'max_weight_sum_error': float(abs(joint_weights.sum(axis=1)-1).max()),
          'bounds_m': [coords.min(axis=0).tolist(),coords.max(axis=0).tolist()],
          'limitations': 'Inferred anatomical surface. Fit and deformation require review.'}
print('BODY_CANDIDATE', json.dumps(report), flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    with (args.output/'body.npz').open('xb') as stream:
        np.savez_compressed(stream, vertices=coords, normals=normals, triangles=tri,
            triangle_uv=tri_uv, polygon_counts=poly_counts, loop_vertices=loop_vertices,
            loop_uv=uv, joint_ids=joint_ids, joint_weights=joint_weights,
            joint_names=np.array(bone_names),
            joint_heads=np.array([heads[n] for n in bone_names], np.float32))
    (args.output/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
