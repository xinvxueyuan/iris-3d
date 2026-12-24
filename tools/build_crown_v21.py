"""Create a reviewable rounded-crown candidate from the versioned V20 core."""
from pathlib import Path
import argparse
import json
import math
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--blender', default='blender')
parser.add_argument('--source', type=Path, default=root/'assets'/'V20'/'Core'/'Iris-Production-V20.blend')
parser.add_argument('--output', type=Path, default=root/'build'/'crown-v21-release')
parser.add_argument('--new-peak', type=float, default=.04)
parser.add_argument('--new-radius-x', type=float, default=.16)
parser.add_argument('--new-radius-y', type=float, default=.16)
parser.add_argument('--version',default='V21')
args = parser.parse_args()
source, output = args.source.resolve(), args.output.resolve()
if output.exists():
    raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not source.is_file():
    raise SystemExit(f'Source missing: {source}')
if not (.020 < args.new_peak <= .06 and .05 <= args.new_radius_x <= .22 and
        .05 <= args.new_radius_y <= .22):
    raise SystemExit('V21 peak or crown radii are outside supported review bounds.')
output.mkdir(parents=True)
worker = output/'_build_in_blender.py'
worker.write_text(r'''import bpy, json, math, sys
from pathlib import Path
from mathutils import Vector

argv = sys.argv[sys.argv.index('--')+1:]
out = Path(argv[0])
new_peak = float(argv[1])
new_radius_x = float(argv[2])
new_radius_y = float(argv[3])
version = argv[4]
hair = bpy.data.objects.get('Module_Hair_Hair.002')
hair_layers = [bpy.data.objects.get(n) for n in
               ('Module_Hair_Hair','Module_Hair_Hair.001','Module_Wisps_Hair')]
hair_layers = [o for o in hair_layers if o and o.type=='MESH']
face = bpy.data.objects.get('Module_Face_Expressions')
arm = bpy.data.objects.get('Iris')
if not hair or not face or not arm:
    raise RuntimeError('V20 head meshes or Iris armature are missing')
hg = hair.vertex_groups.get('Head')
fg = face.vertex_groups.get('Head')
if not hg or not fg or not face.data.shape_keys:
    raise RuntimeError('Head weights or facial expressions are missing')
rest = arm.data.bones['Head'].matrix_local
pose = arm.pose.bones['Head'].matrix
arm_to_world = arm.matrix_world
world_to_local = rest @ pose.inverted() @ arm_to_world.inverted()
local_to_world = arm_to_world @ pose @ rest.inverted()

def lift(p, sx, sy, peak):
    if abs(p.x) > .20 or not (.32 < p.y < .62) or p.z < 1.16:
        return 0.0
    t = max(0.0, min(1.0, (p.z-1.16)/.10))
    fade = t*t*(3.0-2.0*t)
    r2 = (p.x/sx)**2 + ((p.y-.50)/sy)**2
    return peak*fade*math.exp(-.5*r2)

# V20 inherited the V18 20 mm, 220 mm-radius crown lift. Remove it and apply
# a more concentrated dome so the center rises above the crown shoulders.
old_peak = .020
old_sx = old_sy = .22
new_sx, new_sy = new_radius_x, new_radius_y
counts = {'hair_head_vertices': 0, 'hair_changed': 0, 'face_vertices': 0}
max_net = 0.0
counts['hair_layers'] = {}
for obj in [hair,*hair_layers]:
    group = obj.vertex_groups.get('Head')
    if not group:
        continue
    changed = 0
    for v in obj.data.vertices:
        if not any(g.group == group.index and g.weight >= .999 for g in v.groups):
            continue
        p = local_to_world @ v.co
        old = lift(p, old_sx, old_sy, old_peak)
        base = p.copy(); base.z -= old
        new = lift(base, new_sx, new_sy, new_peak)
        dz = new-old
        if abs(dz) < .00005:
            continue
        q = base.copy(); q.z += new
        v.co = world_to_local @ q
        changed += 1
        max_net = max(max_net, abs(dz))
    obj.data.update()
    counts['hair_layers'][obj.name] = changed
    counts['hair_changed'] += changed
    counts['hair_head_vertices'] += changed

# Restore the scalp first, then apply the identical final displacement to all
# expression keys. Relative expression deltas remain unchanged.
basis = face.data.shape_keys.key_blocks.get('Basis')
for index in range(len(face.data.vertices)):
    if not any(g.group == fg.index and g.weight >= .999 for g in face.data.vertices[index].groups):
        continue
    p = local_to_world @ basis.data[index].co
    # The expression mesh contains eye and mouth geometry as well as scalp.
    # Restrict the crown transfer to the scalp band used by the V18 baseline.
    if abs(p.x) > .13 or not (.39 < p.y < .59) or p.z < 1.235:
        continue
    old = lift(p, old_sx, old_sy, old_peak)
    base = p.copy(); base.z -= old
    new = lift(base, new_sx, new_sy, new_peak)
    dz = new-old
    if abs(dz) < .00005:
        continue
    delta = world_to_local.to_3x3() @ Vector((0,0,dz))
    for key in face.data.shape_keys.key_blocks:
        key.data[index].co += delta
    counts['face_vertices'] += 1
face.data.update()
hair['crown_refinement'] = version+' rounded crown; legacy V18 lift removed first'
face['crown_refinement'] = version+' scalp follows crown; expression deltas preserved'
bpy.context.scene['quality_stage'] = version+' rounded crown review candidate'

# Render same orthographic crop for a clean silhouette review.
scene = bpy.context.scene
# Keep the render engine stored in the V20 project; Blender build variants
# differ in the enum name even when rendering the same material setup.
scene.render.resolution_x = scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False
cam = bpy.data.objects.get('Camera')
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.09
target = Vector((0, 0, 1.18))
collections = {c.name:c.hide_render for c in bpy.data.collections}
head_collections = {'Module_Face','Module_Hair','Module_Wisps','Module_Flowers'}
for c in bpy.data.collections:
    if c.name.startswith('Module_'):
        c.hide_render = c.name not in head_collections
for label, loc in [('head-front', (0, -4.0, 1.50)), ('head-quarter', (2.828, -2.828, 1.50))]:
    cam.location = loc
    cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.camera = cam
    scene.render.filepath = str(out/(label+'.png'))
    bpy.ops.render.render(write_still=True)
for c in bpy.data.collections:
    if c.name in collections:
        c.hide_render = collections[c.name]

blend = out/('Iris-Crown-'+version+'-review.blend')
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
glb = out/('Iris-Crown-'+version+'-review.glb')
bpy.ops.object.select_all(action='DESELECT')
for obj in scene.objects:
    if obj.type in {'MESH','ARMATURE'} and not obj.hide_render:
        obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(glb), export_format='GLB',
    export_skins=True, export_morph=True, export_animations=False,
    export_yup=True, export_cameras=False, export_lights=False,
    use_selection=True)
report = {'version':version+'-review','source':'assets/V20/Core/Iris-Production-V20.blend',
          'old_lift_m':old_peak,'old_radius_xy_m':[old_sx,old_sy],
          'new_lift_m':new_peak,'new_radius_xy_m':[new_sx,new_sy],
          'maximum_absolute_net_displacement_m':max_net,**counts,
          'topology_preserved':True,'uv_preserved':True,
          'expression_keys':len(face.data.shape_keys.key_blocks)-1,
          'renders':['head-front.png','head-quarter.png'],
          'glb':glb.name}
(out/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(version+'_REVIEW',json.dumps(report))
''', encoding='utf-8')
subprocess.run([args.blender, '-b', str(source), '--python-exit-code', '1',
                '-P', str(worker), '--', str(output),str(args.new_peak),
                str(args.new_radius_x),str(args.new_radius_y),args.version], cwd=root.parent, check=True)
worker.unlink()
print(f'{args.version} crown review candidate: {output}')
