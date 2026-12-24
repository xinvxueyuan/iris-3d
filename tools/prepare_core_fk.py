"""Prepare a public Core blend with an undeformed, editable FK default pose.

Existing rig constraints are preserved and muted. Their original settings are
recorded on the armature for deliberate reactivation after control setup.
"""
import argparse
import json
from pathlib import Path
import re
import sys

import bpy

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
pattern = re.compile(r'([A-Za-z]:[/\\]+Users[/\\]+|/(?:home|Users)/)', re.I)
images = [i for i in bpy.data.images if pattern.search(i.filepath or '')]
if any(not i.packed_file for i in images):
    raise SystemExit('Unpacked image paths require review')
if any(pattern.search(lib.filepath) for lib in bpy.data.libraries):
    raise SystemExit('External library paths require review')
rigs = [o for o in bpy.data.objects if o.type == 'ARMATURE']
plan = {r.name: [(b.name, c.name, c.type) for b in r.pose.bones
                 for c in b.constraints if not c.mute] for r in rigs}
print('CORE_FK_PLAN', json.dumps({'constraints': {k: len(v) for k, v in plan.items()},
      'packed_paths': len(images), 'output': str(args.output)}), flush=True)
if not args.execute:
    raise SystemExit(0)
for rig in rigs:
    rig['muted_constraint_configuration'] = json.dumps([
        {'bone': b.name, 'name': c.name, 'type': c.type, 'influence': c.influence}
        for b in rig.pose.bones for c in b.constraints if not c.mute], ensure_ascii=False)
    for bone in rig.pose.bones:
        for constraint in bone.constraints:
            constraint.mute = True
    rig.data.pose_position = 'POSE'
bpy.context.view_layer.update()
error = max((abs(x) for r in rigs for b in r.pose.bones
             for row in (b.matrix - b.bone.matrix_local) for x in row), default=0.)
if error > 1e-5:
    raise SystemExit(f'FK default differs from rest by {error}')
for image in images:
    relative = '//textures/' + Path(image.filepath.replace('\\', '/')).name
    image.filepath = relative
    for packed in image.packed_files:
        packed.filepath = relative
args.output.parent.mkdir(parents=True, exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True, relative_remap=False)
print('CORE_FK_READY', json.dumps({'maximum_rest_matrix_error': error}))
