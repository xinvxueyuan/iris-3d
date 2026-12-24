"""Add bone-following sleeve capsules to a new PMX physics candidate.

Run with Blender for the rotation conversion. The default mode only reports
the proposed capsules. Existing model files are never modified.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import sys

from mathutils import Vector

parser = argparse.ArgumentParser()
for name in ('standard', 'physics', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--radius-scale', type=float, default=1.)
parser.add_argument('--min-hair-segment', type=int, choices=(1, 2, 3), default=1,
                    help='Keep proximal hair capsules excluded from sleeve collisions')
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.standard, args.physics, args.parser)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not .7 <= args.radius_scale <= 1.2:
    raise SystemExit('Radius scale outside supported range')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.physics.resolve()))
standard = pmx.load(str(args.standard.resolve()))
if model.faces != standard.faces or any(a.co != b.co for a, b in zip(model.vertices, standard.vertices)):
    raise SystemExit('Standard and physics geometry differ')
if any(r.collision_group_number == 4 for r in model.rigids):
    raise SystemExit('Collision group 4 is already in use')
bone_ids = {bone.name_e: i for i, bone in enumerate(model.bones)}
capsules = []
for side, suffix in [('R', '右'), ('L', '左')]:
    for start, end, radius, part in [('Arm', 'Elbow', .62, '上'), ('Elbow', 'Wrist', .79, '下')]:
        a, b = bone_ids[f'{start}.{side}'], bone_ids[f'{end}.{side}']
        p, q = Vector(model.bones[a].location), Vector(model.bones[b].location)
        center = (p + q) * .5
        # PMX Y is height. Blender's capsule axis is local Z.
        direction = (q - p).xzy.normalized()
        rotation = Vector((0, 0, 1)).rotation_difference(direction).to_euler('YXZ')
        pmx_rotation = Vector(rotation).xzy * -1
        radius *= args.radius_scale
        length = max(0., (q - p).length - 2 * radius)
        capsules.append((f'{suffix}袖{part}', f'Sleeve.{side}.{part}', a, center,
                         pmx_rotation, radius, length))
print('SLEEVE_COLLIDER_PLAN', json.dumps([
    {'name': name, 'bone': model.bones[bone].name_e, 'center': list(center),
     'radius': radius, 'cylinder_length': length}
    for name, _, bone, center, _, radius, length in capsules], ensure_ascii=False))
if not args.execute:
    raise SystemExit(0)
for rigid in model.rigids:
    if '髪' in rigid.name and rigid.name[-1:].isdigit() and int(rigid.name[-1]) >= args.min_hair_segment:
        rigid.collision_group_mask &= ~(1 << 4) & 0xffff
for name, english, bone, center, rotation, radius, length in capsules:
    rigid = pmx.Rigid()
    rigid.name = name; rigid.name_e = english; rigid.bone = bone
    rigid.collision_group_number = 4; rigid.collision_group_mask = 0xffff & ~(1 << 1)
    rigid.type = pmx.Rigid.TYPE_CAPSULE; rigid.size = (radius, length, 0.)
    rigid.location = tuple(center); rigid.rotation = tuple(rotation)
    rigid.mass = 1.; rigid.velocity_attenuation = .73; rigid.rotation_attenuation = .84
    rigid.bounce = 0.; rigid.friction = .5; rigid.mode = pmx.Rigid.MODE_STATIC
    model.rigids.append(rigid)
args.output.mkdir(parents=True)
for kind, source in [('standard', args.standard), ('physics', args.physics)]:
    dest = args.output / kind; dest.mkdir()
    shutil.copytree(source.parent / 'tex', dest / 'tex')
    if kind == 'standard':
        shutil.copy2(source, dest / 'Iris-V35.pmx')
    else:
        pmx.save(str(dest / 'Iris-V35.pmx'), model)
