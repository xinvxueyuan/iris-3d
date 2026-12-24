"""Transfer the V23 broad crown addition into V22 standard and physics PMX."""
from pathlib import Path
import argparse
import importlib.util
import json
import math
import subprocess
import shutil

root=Path(__file__).resolve().parents[1]
workspace=root.parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--blender',default='blender')
parser.add_argument('--mmd-tools',type=Path,default=workspace/'work'/'mmd'/'mmd_tools')
parser.add_argument('--deps',type=Path,default=workspace/'work'/'deps')
parser.add_argument('--template',type=Path,default=root/'build'/'crown-v23-curve-review'/'Iris-Crown-V23-review.blend')
parser.add_argument('--source',type=Path,default=root/'assets'/'V22'/'MMD')
parser.add_argument('--output',type=Path,default=root/'build'/'mmd-v23-curve-final')
parser.add_argument('--lift',type=float,default=.014)
parser.add_argument('--radius-x',type=float,default=.085)
parser.add_argument('--radius-y',type=float,default=.065)
parser.add_argument('--execute',action='store_true',help='Create the PMX candidates after reviewing the plan')
args=parser.parse_args()
addon=args.mmd_tools.resolve(); deps=args.deps.resolve(); template=args.template.resolve(); source=args.source.resolve(); out=args.output.resolve()
module=addon/'core'/'pmx'/'__init__.py'
if out.exists(): raise SystemExit(f'Refusing to overwrite existing output: {out}')
if not template.is_file() or not module.is_file() or not deps.is_dir(): raise SystemExit('V23 Core, PMX parser, or dependency directory missing')
for kind in ('standard','physics'):
    if not (source/kind/'Iris-V22.pmx').is_file() or not (source/kind/'tex').is_dir():
        raise SystemExit(f'Missing source files for {kind}')
if not args.execute:
    print(f'Preview only: read {source}, create {out}; lift={args.lift} m, radii={args.radius_x},{args.radius_y} m. Pass --execute to build.')
    raise SystemExit(0)
worker=out/'_transfer_v23.py'; out.mkdir(parents=True)
worker.write_text(r'''import bpy,importlib.util,json,math,sys
from pathlib import Path
from mathutils import Vector
argv=sys.argv[sys.argv.index('--')+1:]; template=Path(argv[0]); pmx_path=Path(argv[1]); out=Path(argv[2]); module=Path(argv[3]); kind=argv[4]; peak=float(argv[5]); sx=float(argv[6]); sy=float(argv[7])
bpy.ops.wm.open_mainfile(filepath=str(template)); arm=bpy.data.objects.get('Iris')
rest=arm.data.bones['Head'].matrix_local; pose=arm.pose.bones['Head'].matrix; aw=arm.matrix_world
to_world=aw@pose@rest.inverted(); to_local=rest@pose.inverted()@aw.inverted()
spec=importlib.util.spec_from_file_location('pmx',str(module)); pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(pmx_path)); head=next((i for i,b in enumerate(model.bones) if b.name_e=='Head'),None)
hair_ids=set(); scalp_ids=set(); offset=0
for mat in model.materials:
    count=mat.vertex_count//3; dst=hair_ids if mat.name_e in {'Hair_2','Hair_3','Hair_4','Hair_7'} else scalp_ids if mat.name_e=='Complexion_0' else None
    if dst is not None:
        for face in model.faces[offset:offset+count]: dst.update(face)
    offset+=count
def weight(w):
    if w.type==0:return 1.0 if w.bones[0]==head else 0.0
    if w.type in (1,2):return w.weights[w.bones.index(head)] if head in w.bones else 0.0
    if w.type==3:
        if w.bones[0]==head:return w.weights.weight
        if w.bones[1]==head:return 1.0-w.weights.weight
    return 0.0
def lift(p):
    if abs(p.x)>.20 or not(.32<p.y<.62) or p.z<1.16:return 0.0
    t=max(0.0,min(1.0,(p.z-1.16)/.10)); fade=t*t*(3-2*t)
    return peak*fade*math.exp(-.5*((p.x/sx)**2+((p.y-.50)/sy)**2))
moved=hair=skin=0; max_dz=0.0
for i,v in enumerate(model.vertices):
    is_hair=i in hair_ids; is_skin=i in scalp_ids
    if not(is_hair or is_skin) or weight(v.weight)<.999:continue
    x,h,d=v.co; p=to_world@Vector((x*.1,d*.1,h*.1))
    if is_skin and (abs(p.x)>.13 or not(.39<p.y<.59) or p.z<1.235):continue
    dz=lift(p)
    if dz<.00005:continue
    p.z+=dz; q=to_local@p; v.co=(q.x*10,q.z*10,q.y*10)
    moved+=1; max_dz=max(max_dz,dz); hair+=int(is_hair); skin+=int(is_skin)
normals=[Vector((0,0,0)) for _ in model.vertices]
for f in model.faces:
    a,b,c=(Vector(model.vertices[j].co) for j in f); n=(b-a).cross(c-a)
    for j in f:normals[j]+=n
align=[]
for v,n in zip(model.vertices,normals):
    if n.length_squared>1e-20 and Vector(v.normal).length_squared>1e-20:align.append(n.normalized().dot(Vector(v.normal).normalized()))
flip=bool(align and sum(align)/len(align)<0)
for v,n in zip(model.vertices,normals):
    if n.length_squared>1e-20:v.normal=tuple((-n if flip else n).normalized())
model.comment='イリス / V23 / 冠部ボリューム調整候補'; model.comment_e='Iris V23 broad crown volume candidate; matching Core geometry.'
for tex in model.textures:tex.path='tex/'+Path(tex.path.replace('\\','/')).name
out.mkdir(parents=True,exist_ok=True); target=out/'Iris-V23.pmx'; pmx.save(str(target),model); check=pmx.load(str(target))
counts={'vertices':len(model.vertices),'triangles':len(model.faces),'bones':len(model.bones),'morphs':len(model.morphs),'materials':len(model.materials),'rigids':len(model.rigids),'joints':len(model.joints)}
report={'version':'V23-MMD-'+kind,'source':str(pmx_path),'operation':'add crown volume over V22','lift_m':peak,'radii_xy_m':[sx,sy],'moved_vertices':moved,'hair_vertices':hair,'scalp_vertices':skin,'maximum_displacement_m':max_dz,'normals_flipped':flip,'counts':counts,'roundtrip_counts_preserved':counts=={'vertices':len(check.vertices),'triangles':len(check.faces),'bones':len(check.bones),'morphs':len(check.morphs),'materials':len(check.materials),'rigids':len(check.rigids),'joints':len(check.joints)}}
(out/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print('V23_MMD',json.dumps(report))
''',encoding='utf-8')
for kind in ('standard','physics'):
    src=source/kind/'Iris-V22.pmx'; dest=out/kind
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1','-P',str(worker),'--',str(template),str(src),str(dest),str(module),kind,str(args.lift),str(args.radius_x),str(args.radius_y)],cwd=root.parent,check=True)
    shutil.copytree(source/kind/'tex',dest/'tex')
for motion in ('Check.vmd','Reach.vmd'):
    shutil.copy2(source/motion,out/motion)
print('V23 MMD candidate:',out)
