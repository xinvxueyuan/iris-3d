"""Smooth the narrow Iris hair crown while preserving its topology and rig."""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def cli_args():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--lift', type=float, default=0.035)
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    return parser.parse_args(args)


args = cli_args()
source = args.source.resolve()
output = args.output.resolve()
if output.exists():
    raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not source.is_file() or not (0.0 < args.lift <= 0.06):
    raise SystemExit('Source must exist and lift must be in (0, 0.06].')

bpy.ops.wm.open_mainfile(filepath=str(source))
obj = bpy.data.objects.get('Module_Hair_Hair.002')
face = bpy.data.objects.get('Module_Face_Expressions')
arm = bpy.data.objects.get('Iris')
if not obj or obj.type != 'MESH' or not face or face.type != 'MESH' or not arm or arm.type != 'ARMATURE':
    raise SystemExit('Expected the V17 face, main hair mesh and Iris armature.')
head_group = obj.vertex_groups.get('Head')
if not head_group:
    raise SystemExit('Main hair has no Head vertex group.')

rest = arm.data.bones['Head'].matrix_local
pose = arm.pose.bones['Head'].matrix
arm_to_world = arm.matrix_world
world_to_local = rest @ pose.inverted() @ arm_to_world.inverted()
local_to_world = arm_to_world @ pose @ rest.inverted()
counts = {'eligible': 0, 'moved': 0}
max_lift = 0.0
for vert in obj.data.vertices:
    weights = {g.group: g.weight for g in vert.groups}
    if weights.get(head_group.index, 0.0) < 0.999:
        continue
    p = local_to_world @ vert.co
    if abs(p.x) > 0.20 or not (0.32 < p.y < 0.62) or p.z < 1.16:
        continue
    counts['eligible'] += 1
    # A broad, smooth proportional lift rounds the crown without introducing a
    # local bump or a new seam. It fades below the top and across the side walls.
    t = max(0.0, min(1.0, (p.z - 1.16) / 0.10))
    z_fade = t * t * (3.0 - 2.0 * t)
    r2 = (p.x / 0.22) ** 2 + ((p.y - 0.50) / 0.22) ** 2
    dz = args.lift * z_fade * math.exp(-0.5 * r2)
    if dz < 0.0005:
        continue
    q = p.copy()
    q.z += dz
    vert.co = world_to_local @ q
    counts['moved'] += 1
    max_lift = max(max_lift, dz)

if counts['moved'] < 1000:
    raise SystemExit(f'Only {counts["moved"]} crown vertices moved; refusing weak patch.')
obj.data.update()
obj['crown_refinement'] = 'V18 Gaussian crown lift, Head-weight-only, non-destructive topology'

# Keep the skull roof and hair crown in step. Reuse the exact same spatial
# displacement for every facial expression key so expression deltas stay intact.
face_head = face.vertex_groups.get('Head')
if not face_head or not face.data.shape_keys:
    raise SystemExit('Expected shape keys and Head weights on the face mesh.')
basis = face.data.shape_keys.key_blocks.get('Basis')
if not basis:
    raise SystemExit('Face mesh has no Basis shape key.')
face_counts = 0
for index, vert in enumerate(face.data.vertices):
    if not any(g.group == face_head.index and g.weight >= 0.999 for g in vert.groups):
        continue
    p = local_to_world @ basis.data[index].co
    if abs(p.x) > 0.13 or not (0.39 < p.y < 0.59) or p.z < 1.235:
        continue
    t = max(0.0, min(1.0, (p.z - 1.16) / 0.10))
    z_fade = t * t * (3.0 - 2.0 * t)
    r2 = (p.x / 0.22) ** 2 + ((p.y - 0.50) / 0.22) ** 2
    dz = args.lift * z_fade * math.exp(-0.5 * r2)
    if dz < 0.0005:
        continue
    delta = world_to_local.to_3x3() @ Vector((0.0, 0.0, dz))
    for key in face.data.shape_keys.key_blocks:
        key.data[index].co += delta
    face_counts += 1
face.data.update()
face['crown_refinement'] = 'V18 matching smooth scalp lift; all expression keys adjusted equally'
scene = bpy.context.scene
scene['quality_stage'] = 'V18 crown volume refinement'
scene['crown_lift_max_m'] = max_lift
scene['crown_vertices_moved'] = counts['moved']

output.mkdir(parents=True)
blend = output / 'Iris-Crown-V18.blend'
glb = output / 'Iris-Crown-V18.glb'
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
bpy.ops.export_scene.gltf(
    filepath=str(glb), export_format='GLB', export_skins=True,
    export_morph=True, export_animations=False, export_yup=True,
    export_cameras=False, export_lights=False,
)
report = {
    'version': 'V18', 'source': str(source), 'mesh': obj.name,
    'operation': 'Gaussian smooth lift in Head-weight-only crown region',
    'max_lift_m': max_lift, **counts,
    'face_vertices_adjusted': face_counts,
    'expression_keys': len(face.data.shape_keys.key_blocks) - 1,
    'vertices': len(obj.data.vertices), 'polygons': len(obj.data.polygons),
    'triangles': sum(p.loop_total - 2 for p in obj.data.polygons),
    'shape_keys_preserved': True,
    'uv_layers': [layer.name for layer in obj.data.uv_layers],
    'rig_group_preserved': head_group.name,
}
(output / 'quality-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print('CROWN_V18', json.dumps(report, ensure_ascii=False))
