"""Compare MMD crown side envelopes in Blender coordinates by depth."""
from pathlib import Path
import argparse,json,subprocess

root=Path(__file__).resolve().parents[1];workspace=root.parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--blender',default='blender')
parser.add_argument('--mmd-tools',type=Path,default=workspace/'work'/'mmd'/'mmd_tools')
parser.add_argument('--template',type=Path,default=root/'assets'/'V21'/'Core'/'Iris-Production-V21.blend')
parser.add_argument('--sources',nargs='*',type=Path,default=[
    root/'assets'/'V20'/'MMD'/'standard'/'Iris-V20.pmx',
    root/'assets'/'V21'/'MMD'/'standard'/'Iris-V21.pmx',
    root/'build'/'mmd-v22-review'/'standard'/'Iris-V21.pmx'])
parser.add_argument('--output',type=Path,default=root/'build'/'mmd-crown-profile-audit')
args=parser.parse_args()
out=args.output.resolve()
if out.exists():raise SystemExit(f'Refusing to overwrite {out}')
out.mkdir(parents=True)
worker=out/'_audit.py'
worker.write_text(r'''import bpy,sys,json,importlib.util
from pathlib import Path
from mathutils import Vector
argv=sys.argv[sys.argv.index('--')+1:];template=Path(argv[0]);module=Path(argv[1]);sources=[Path(x) for x in argv[2:-1]];out=Path(argv[-1])
bpy.ops.wm.open_mainfile(filepath=str(template));arm=bpy.data.objects['Iris'];rest=arm.data.bones['Head'].matrix_local;pose=arm.pose.bones['Head'].matrix;world=arm.matrix_world
local_to_world=world@pose@rest.inverted()
spec=importlib.util.spec_from_file_location('pmx',str(module));pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
bins=120;ymin,ymax=.32,.62;results={}
for source in sources:
 model=pmx.load(str(source));head=next(i for i,b in enumerate(model.bones) if b.name_e=='Head')
 hair_ids=set();scalp_ids=set();offset=0
 for mat in model.materials:
  count=mat.vertex_count//3;target=hair_ids if mat.name_e in {'Hair_2','Hair_3','Hair_4','Hair_7'} else scalp_ids if mat.name_e=='Complexion_0' else None
  if target is not None:
   for face in model.faces[offset:offset+count]:target.update(face)
  offset+=count
 rows=[None]*bins;total=0
 for i,v in enumerate(model.vertices):
  if i not in hair_ids and i not in scalp_ids:continue
  x,height,depth=v.co;p=local_to_world@Vector((x*.1,depth*.1,height*.1))
  if abs(p.x)>.20 or not(ymin<=p.y<=ymax) or p.z<1.14:continue
  b=min(bins-1,int((p.y-ymin)/(ymax-ymin)*bins));total+=1
  if rows[b] is None or p.z>rows[b]['z']:
   rows[b]={'y':round(ymin+(b+.5)*(ymax-ymin)/bins,6),'z':round(p.z,6),'object':'scalp' if i in scalp_ids else 'hair'}
 samples=[x for x in rows if x]
 peak=max(x['z'] for x in samples);near=[x for x in samples if x['z']>=peak-.001];band=[x for x in samples if x['z']>=peak-.01]
 results[source.stem]={'source':str(source),'total_vertices_in_band':total,'peak_z_m':peak,
  'peak_y_center_m':sum(x['y'] for x in near)/len(near),
  'depth_span_within_1mm_m':max(x['y'] for x in near)-min(x['y'] for x in near),
  'depth_span_within_1cm_m':max(x['y'] for x in band)-min(x['y'] for x in band),'samples':samples}
(out/'mmd-crown-profile.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
''',encoding='utf-8')
module=args.mmd_tools.resolve()/'core'/'pmx'/'__init__.py'
subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1','-P',str(worker),'--',
    str(args.template.resolve()),str(module),*[str(p.resolve()) for p in args.sources],str(out)],cwd=root.parent,check=True)
worker.unlink()
data=json.loads((out/'mmd-crown-profile.json').read_text(encoding='utf-8'))
summary={k:{x:v for x,v in rec.items() if x!='samples'} for k,rec in data.items()}
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))
