"""Build a conservative broad crown-volume candidate from the versioned V22 Core."""
from pathlib import Path
import argparse
import json
import math
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--blender', default='blender')
parser.add_argument('--source', type=Path, default=root/'assets'/'V22'/'Core'/'Iris-Production-V22.blend')
parser.add_argument('--output', type=Path, default=root/'build'/'crown-v23-curve-review')
parser.add_argument('--lift', type=float, default=.014)
parser.add_argument('--radius-x', type=float, default=.085)
parser.add_argument('--radius-y', type=float, default=.065)
parser.add_argument('--execute', action='store_true', help='Create the candidate after reviewing the plan')
args = parser.parse_args()
source, output = args.source.resolve(), args.output.resolve()
if output.exists():
    raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not source.is_file():
    raise SystemExit(f'Source missing: {source}')
if not (0 < args.lift <= .016 and .05 <= args.radius_x <= .22 and .05 <= args.radius_y <= .22):
    raise SystemExit('Broad crown addition is outside the conservative review bounds.')
if not args.execute:
    print(f'Preview only: read {source} ({source.stat().st_size} bytes), create {output}; lift={args.lift} m, radii={args.radius_x},{args.radius_y} m. Pass --execute to build.')
    raise SystemExit(0)
output.mkdir(parents=True)
worker = output/'_build_in_blender.py'
worker.write_text(r'''import bpy, json, math, sys
from pathlib import Path
from mathutils import Vector
argv=sys.argv[sys.argv.index('--')+1:]
out=Path(argv[0]); peak=float(argv[1]); sx=float(argv[2]); sy=float(argv[3])
hair=bpy.data.objects.get('Module_Hair_Hair.002')
layers=[bpy.data.objects.get(n) for n in ('Module_Hair_Hair','Module_Hair_Hair.001','Module_Wisps_Hair')]
layers=[o for o in layers if o and o.type=='MESH']
face=bpy.data.objects.get('Module_Face_Expressions'); arm=bpy.data.objects.get('Iris')
if not hair or not face or not arm or not face.data.shape_keys: raise RuntimeError('V22 head meshes or rig missing')
rest=arm.data.bones['Head'].matrix_local; pose=arm.pose.bones['Head'].matrix; aw=arm.matrix_world
to_world=aw@pose@rest.inverted(); to_local=rest@pose.inverted()@aw.inverted()
def lift(p):
    if abs(p.x)>.20 or not (.32<p.y<.62) or p.z<1.16: return 0.0
    t=max(0.0,min(1.0,(p.z-1.16)/.10)); fade=t*t*(3-2*t)
    return peak*fade*math.exp(-.5*((p.x/sx)**2+((p.y-.50)/sy)**2))
changed={}; max_dz=0.0
for obj in [hair,*layers]:
    group=obj.vertex_groups.get('Head')
    if not group: continue
    n=0
    for v in obj.data.vertices:
        if not any(g.group==group.index and g.weight>=.999 for g in v.groups): continue
        p=to_world.__matmul__(v.co); dz=lift(p)
        if dz<.00005: continue
        p.z+=dz; v.co=to_local@p; n+=1; max_dz=max(max_dz,dz)
    obj.data.update(); changed[obj.name]=n
fg=face.vertex_groups.get('Head'); basis=face.data.shape_keys.key_blocks['Basis']; scalp=0
if not fg: raise RuntimeError('Head group missing from face/scalp mesh')
for i in range(len(face.data.vertices)):
    if not any(g.group==fg.index and g.weight>=.999 for g in face.data.vertices[i].groups): continue
    p=to_world.__matmul__(basis.data[i].co)
    if abs(p.x)>.13 or not (.39<p.y<.59) or p.z<1.235: continue
    dz=lift(p)
    if dz<.00005: continue
    d=to_local.to_3x3()@Vector((0,0,dz))
    for key in face.data.shape_keys.key_blocks: key.data[i].co+=d
    scalp+=1; max_dz=max(max_dz,dz)
face.data.update()
version='V23'; hair['crown_refinement']=version+' broad crown volume addition over V22'; face['crown_refinement']=version+' scalp follows broad crown volume; expression deltas preserved'
scene=bpy.context.scene; scene['quality_stage']=version+' broad crown review candidate'
bpy.context.preferences.filepaths.save_version=0
blend=out/'Iris-Crown-V23-review.blend'; bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
bpy.ops.object.select_all(action='DESELECT')
for o in scene.objects:
    if o.type in {'MESH','ARMATURE'} and not o.hide_render: o.select_set(True)
glb=out/'Iris-Crown-V23-review.glb'
bpy.ops.export_scene.gltf(filepath=str(glb),export_format='GLB',export_skins=True,export_morph=True,export_animations=False,export_yup=True,export_cameras=False,export_lights=False,use_selection=True)
report={'version':'V23-review','source':'assets/V22/Core/Iris-Production-V22.blend','operation':'add broad crown volume over the V22 narrow peak','lift_m':peak,'radii_xy_m':[sx,sy],'maximum_displacement_m':max_dz,'changed_hair_vertices':changed,'changed_scalp_vertices':scalp,'shape_keys_preserved':len(face.data.shape_keys.key_blocks)-1,'topology_preserved':True,'uv_preserved':True}
(out/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print('V23_REVIEW',json.dumps(report))
''', encoding='utf-8')
subprocess.run([args.blender,'-b',str(source),'--python-exit-code','1','-P',str(worker),'--',str(output),str(args.lift),str(args.radius_x),str(args.radius_y)],cwd=root.parent,check=True)
print(f'V23 crown review candidate: {output}')
