"""Compare V19 and V21 skirt/ribbon deformation in high-twist poses."""
from pathlib import Path
import argparse
import json
import math
import statistics
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--blender',default='blender')
parser.add_argument('--before',type=Path,default=root/'assets'/'V19'/'Core'/'Iris-Production-V19.blend')
parser.add_argument('--after',type=Path,default=root/'assets'/'V21'/'Core'/'Iris-Production-V21.blend')
parser.add_argument('--output',type=Path,default=root/'build'/'weight-pruning-twist-v21')
args=parser.parse_args()
before,after,out=args.before.resolve(),args.after.resolve(),args.output.resolve()
if out.exists():raise SystemExit(f'Refusing to overwrite audit output: {out}')
if not before.is_file() or not after.is_file():raise SystemExit('Before and after Blender files are required.')
out.mkdir(parents=True)
worker=out/'_pose_capture.py'
worker.write_text(r'''import bpy,json,sys,math
from pathlib import Path
from mathutils import Vector
source=Path(sys.argv[sys.argv.index('--')+1]);out=Path(sys.argv[sys.argv.index('--')+2]);tag=sys.argv[sys.argv.index('--')+3]
scenarios=[
 {'name':'twist-left','angles':{'Hips':(0,0,42),'Spine':(0,0,-24),'Chest':(0,0,-12),'UpperLeg.L':(24,0,0),'UpperLeg.R':(-18,0,0)}},
 {'name':'twist-right','angles':{'Hips':(0,0,-42),'Spine':(0,0,24),'Chest':(0,0,12),'UpperLeg.L':(-18,0,0),'UpperLeg.R':(24,0,0)}}]
targets=('Module_Skirt_Skirt','Module_Ruffle_Skirt','Module_Ribbons_Ribbon')
bpy.ops.wm.open_mainfile(filepath=str(source));scene=bpy.context.scene
rig=bpy.data.objects['Iris']
if rig.animation_data:rig.animation_data_clear()
for scenario in scenarios:
    for b in rig.pose.bones:
        b.rotation_mode='XYZ';b.rotation_euler=(0,0,0)
    for name,angles in scenario['angles'].items():
        b=rig.pose.bones.get(name)
        if not b:raise RuntimeError('Required pose bone missing: '+name)
        b.rotation_euler=tuple(math.radians(a) for a in angles)
    bpy.context.view_layer.update();deps=bpy.context.evaluated_depsgraph_get()
    data={'pose':scenario,'objects':{}}
    for name in targets:
        obj=bpy.data.objects[name];evaluated=obj.evaluated_get(deps);mesh=evaluated.to_mesh()
        coords=[tuple((obj.matrix_world @ v.co)) for v in mesh.vertices]
        affected=[i for i,v in enumerate(obj.data.vertices) if len(v.groups)>4]
        data['objects'][name]={'coords':coords,'affected':affected,
                               'vertex_count':len(coords),'mesh_data_count':len(obj.data.vertices)}
        evaluated.to_mesh_clear()
    (out/(tag+'-'+scenario['name']+'.json')).write_text(json.dumps(data,separators=(',',':')),encoding='utf-8')

    # Use identical workbench crop to inspect the posed skirt and ribbon layers.
    for c in bpy.data.collections:
        if c.name.startswith('Module_'):
            c.hide_render=c.name not in {'Module_Body','Module_Hoodie','Module_Lining','Module_Ruffle','Module_Skirt','Module_Ribbons','Module_Tights'}
    scene.render.engine='BLENDER_WORKBENCH';scene.display.shading.light='STUDIO'
    scene.display.shading.color_type='MATERIAL';scene.display.shading.show_shadows=True
    scene.display.shading.show_cavity=True;scene.display.shading.cavity_type='BOTH'
    scene.render.resolution_x=scene.render.resolution_y=900;scene.render.resolution_percentage=100
    cam=bpy.data.objects.get('Camera')
    target=Vector((0,0,.83));cam.data.type='ORTHO';cam.data.ortho_scale=1.18
    cam.location=(0,-4,.83);cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();scene.camera=cam
    scene.render.image_settings.file_format='PNG';scene.render.filepath=str(out/(tag+'-'+scenario['name']+'.png'))
    bpy.ops.render.render(write_still=True)
''',encoding='utf-8')

for tag,source in (('V19',before),('V21',after)):
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
        '-P',str(worker),'--',str(source),str(out),tag],cwd=root.parent,check=True)
worker.unlink()

def stats(a,b,affected):
    deltas=[math.dist(a[i],b[i]) for i in affected]
    all_deltas=[math.dist(x,y) for x,y in zip(a,b)]
    ordered=sorted(deltas)
    return {'affected_vertices':len(deltas),'max_displacement_m':max(deltas,default=0),
            'mean_displacement_m':statistics.fmean(deltas) if deltas else 0,
            'rms_displacement_m':math.sqrt(statistics.fmean(d*d for d in deltas)) if deltas else 0,
            'p95_displacement_m':ordered[min(len(ordered)-1,round(.95*(len(ordered)-1)))] if ordered else 0,
            'affected_vertices_over_1mm':sum(d>.001 for d in deltas),
            'affected_vertices_over_5mm':sum(d>.005 for d in deltas),
            'all_vertices_max_displacement_m':max(all_deltas,default=0)}

report={'before':str(before),'after':str(after),'poses':{}}
for pose in ('twist-left','twist-right'):
    old=json.loads((out/f'V19-{pose}.json').read_text(encoding='utf-8'))
    new=json.loads((out/f'V21-{pose}.json').read_text(encoding='utf-8'))
    scenario={'angles_degrees':old['pose']['angles'],'objects':{}}
    for name,a in old['objects'].items():
        b=new['objects'][name]
        if len(a['coords'])!=len(b['coords']):raise SystemExit(f'Topology mismatch: {name}')
        scenario['objects'][name]=stats(a['coords'],b['coords'],a['affected'])
    report['poses'][pose]=scenario
(out/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
