"""Transfer the V21 crown profile from Blender space to a V20 PMX model."""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument('--template', type=Path, required=True)
parser.add_argument('--pmx-module', type=Path, required=True)
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--new-peak', type=float, default=.04)
parser.add_argument('--new-radius-x', type=float, default=.16)
parser.add_argument('--new-radius-y', type=float, default=.16)
parser.add_argument('--version',default='V21')
args = parser.parse_args(argv)
template, module_path = args.template.resolve(), args.pmx_module.resolve()
source, output = args.source.resolve(), args.output.resolve()
if output.exists():
    raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not all(p.is_file() for p in (template, module_path, source)):
    raise SystemExit('Template, PMX parser, and PMX source must exist.')
if not (0.020 < args.new_peak <= .06 and .05 <= args.new_radius_x <= .22 and
        .05 <= args.new_radius_y <= .22):
    raise SystemExit('V21 peak or crown radii are outside supported review bounds.')

bpy.ops.wm.open_mainfile(filepath=str(template))
arm = bpy.data.objects.get('Iris')
if not arm or arm.type != 'ARMATURE':
    raise SystemExit('Matching Iris armature is missing.')
rest = arm.data.bones['Head'].matrix_local
pose = arm.pose.bones['Head'].matrix
arm_world = arm.matrix_world
local_to_world = arm_world @ pose @ rest.inverted()
world_to_local = rest @ pose.inverted() @ arm_world.inverted()

spec = importlib.util.spec_from_file_location('pmx', str(module_path))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(source))
head = next((i for i,b in enumerate(model.bones) if b.name_e == 'Head'), None)
if head is None:
    raise SystemExit('PMX Head bone is missing.')

hair_ids, scalp_ids = set(), set()
offset = 0
for material in model.materials:
    count = material.vertex_count // 3
    target = hair_ids if material.name_e in {'Hair_2','Hair_3','Hair_4','Hair_7'} else \
             scalp_ids if material.name_e == 'Complexion_0' else None
    if target is not None:
        for face in model.faces[offset:offset+count]:
            target.update(face)
    offset += count

def old_lift(p):
    if abs(p.x) > .20 or not (.32 < p.y < .62) or p.z < 1.16:
        return 0.0
    t = max(0.0, min(1.0, (p.z-1.16)/.10))
    fade = t*t*(3.0-2.0*t)
    r2 = (p.x/.22)**2 + ((p.y-.50)/.22)**2
    return .020*fade*math.exp(-.5*r2)

def new_lift(p):
    if abs(p.x) > .20 or not (.32 < p.y < .62) or p.z < 1.16:
        return 0.0
    t = max(0.0, min(1.0, (p.z-1.16)/.10))
    fade = t*t*(3.0-2.0*t)
    r2 = (p.x/args.new_radius_x)**2 + ((p.y-.50)/args.new_radius_y)**2
    return args.new_peak*fade*math.exp(-.5*r2)

def head_weight(weight):
    if weight.type == 0:
        return 1.0 if weight.bones[0] == head else 0.0
    if weight.type in (1,2):
        return weight.weights[weight.bones.index(head)] if head in weight.bones else 0.0
    if weight.type == 3:
        if weight.bones[0] == head:
            return weight.weights.weight
        if weight.bones[1] == head:
            return 1.0-weight.weights.weight
    return 0.0

eligible = moved = hair_moved = scalp_moved = 0
maximum_net = maximum_abs = 0.0
for index, vert in enumerate(model.vertices):
    is_hair, is_scalp = index in hair_ids, index in scalp_ids
    if not (is_hair or is_scalp) or head_weight(vert.weight) < .999:
        continue
    x, height, depth = vert.co
    p = local_to_world @ Vector((x*.1, depth*.1, height*.1))
    if is_scalp and (abs(p.x) > .13 or not (.39 < p.y < .59) or p.z < 1.235):
        continue
    eligible += 1
    old = old_lift(p)
    base = p.copy()
    base.z -= old
    new = new_lift(base)
    dz = new-old
    if abs(dz) < .00005:
        continue
    q = base.copy()
    q.z += new
    new_local = world_to_local @ q
    vert.co = (new_local.x*10.0, new_local.z*10.0, new_local.y*10.0)
    moved += 1
    maximum_abs = max(maximum_abs, abs(dz))
    maximum_net = max(maximum_net, dz)
    if is_hair:
        hair_moved += 1
    else:
        scalp_moved += 1
if moved < 100:
    raise SystemExit(f'Only {moved} PMX vertices moved; refusing a weak transfer.')

# Rebuild normals for the transferred base surface while preserving all PMX
# weights, UVs, morph deltas, rigids, joints, and material indices.
normals = [Vector((0,0,0)) for _ in model.vertices]
for face in model.faces:
    a,b,c = (Vector(model.vertices[i].co) for i in face)
    n = (b-a).cross(c-a)
    if n.length_squared > 1e-20:
        normals[face[0]] += n
        normals[face[1]] += n
        normals[face[2]] += n
alignment = []
for vert,n in zip(model.vertices,normals):
    source_normal = Vector(vert.normal)
    if n.length_squared > 1e-20 and source_normal.length_squared > 1e-20:
        alignment.append(n.normalized().dot(source_normal.normalized()))
mean_alignment = sum(alignment)/len(alignment) if alignment else 0.0
normals_flipped = mean_alignment < 0.0
if normals_flipped:
    normals = [-n for n in normals]
for vert,n in zip(model.vertices,normals):
    if n.length_squared > 1e-20:
        n.normalize()
        vert.normal = tuple(n)

model.comment = 'イリス / '+args.version+' / 冠部形状調整候補'
model.comment_e = 'Iris '+args.version+' crown profile candidate; matching Core geometry.'
texture_names = []
for tex in model.textures:
    name = Path(tex.path.replace('\\','/')).name
    tex.path = 'tex/'+name
    texture_names.append(name)

output.mkdir(parents=True)
target = output/('Iris-'+args.version+'.pmx')
pmx.save(str(target), model)
check = pmx.load(str(target))
counts_before = (len(model.vertices),len(model.faces),len(model.bones),len(model.morphs),
                 len(model.materials),len(model.rigids),len(model.joints))
counts_after = (len(check.vertices),len(check.faces),len(check.bones),len(check.morphs),
                len(check.materials),len(check.rigids),len(check.joints))
if counts_before != counts_after:
    raise SystemExit('PMX round-trip changed structural counts.')
report = {'version':args.version+'-MMD','source':str(source),'template':str(template),
          'operation':f'remove the V18 broad lift and apply the {args.version} crown profile',
          'old_peak_m':.020,'old_radius_xy_m':[.22,.22],
          'new_peak_m':args.new_peak,'new_radius_xy_m':[args.new_radius_x,args.new_radius_y],
          'maximum_abs_net_displacement_m':maximum_abs,
          'eligible_head_vertices':eligible,'moved_head_vertices':moved,
          'hair_vertices_moved':hair_moved,'scalp_vertices_moved':scalp_moved,
          'vertex_count':counts_after[0],'triangle_count':counts_after[1],
          'bone_count':counts_after[2],'morph_count':counts_after[3],
          'material_count':counts_after[4],'rigid_count':counts_after[5],
          'joint_count':counts_after[6],'roundtrip_counts_preserved':True,
          'textures_remapped':len(texture_names),'texture_files':texture_names,
          'all_vertex_normals_recomputed':True,
          'normals_flipped_to_match_source':normals_flipped,
          'mean_normal_alignment_before_flip':mean_alignment}
(output/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('CROWN_MMD_'+args.version,json.dumps(report,ensure_ascii=False))
