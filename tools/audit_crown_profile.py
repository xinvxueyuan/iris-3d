"""Sample the evaluated head/hair side silhouette by depth for crown profile review."""
from pathlib import Path
import argparse
import json
import subprocess

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--blender',default='blender')
parser.add_argument('--sources',nargs='*',default=[])
parser.add_argument('--output',type=Path,default=root/'build'/'crown-profile-audit-v21')
args=parser.parse_args()
out=args.output.resolve()
if out.exists():raise SystemExit(f'Refusing to overwrite existing output: {out}')
out.mkdir(parents=True)
worker=out/'_profile.py'
worker.write_text(r'''import bpy,json,sys
from pathlib import Path
from mathutils import Vector
source=Path(sys.argv[sys.argv.index('--')+1]);out=Path(sys.argv[sys.argv.index('--')+2]);tag=sys.argv[sys.argv.index('--')+3]
bpy.ops.wm.open_mainfile(filepath=str(source));bpy.context.view_layer.update();deps=bpy.context.evaluated_depsgraph_get()
names=('Module_Hair_Hair','Module_Hair_Hair.001','Module_Hair_Hair.002','Module_Wisps_Hair','Module_Face_Expressions')
bins=120;ymin,ymax=.32,.62;rows=[{'count':0,'max_z':None,'object':None} for _ in range(bins)]
for name in names:
    obj=bpy.data.objects.get(name)
    if not obj or obj.type!='MESH':continue
    ev=obj.evaluated_get(deps);mesh=ev.to_mesh();mat=ev.matrix_world
    for v in mesh.vertices:
        p=mat.__matmul__(v.co)
        if abs(p.x)>.25 or not(ymin<=p.y<=ymax) or p.z<1.14:continue
        i=min(bins-1,int((p.y-ymin)/(ymax-ymin)*bins));r=rows[i];r['count']+=1
        if r['max_z'] is None or p.z>r['max_z']:r['max_z']=p.z;r['object']=name
    ev.to_mesh_clear()
samples=[]
for i,r in enumerate(rows):
    y=ymin+(i+.5)*(ymax-ymin)/bins
    if r['max_z'] is not None:samples.append({'y':round(y,6),'z':round(r['max_z'],6),'object':r['object'],'points':r['count']})
outdata={'source':str(source),'y_range_m':[ymin,ymax],'bins':bins,'samples':samples}
(out/f'{tag}.json').write_text(json.dumps(outdata,indent=2),encoding='utf-8')
''',encoding='utf-8')
sources=[('V20',root/'assets'/'V20'/'Core'/'Iris-Production-V20.blend'),
         ('V21',root/'assets'/'V21'/'Core'/'Iris-Production-V21.blend'),
         ('V22-candidate',root/'build'/'crown-v21-review19'/'Iris-Crown-V21-review.blend')]
if args.sources:
    sources=[]
    for value in args.sources:
        if '=' not in value:raise SystemExit('Each --sources item must be LABEL=BLEND_PATH')
        label,path=value.split('=',1);sources.append((label,Path(path).resolve()))
for tag,source in sources:
    subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
        '-P',str(worker),'--',str(source),str(out),tag],cwd=root.parent,check=True)
worker.unlink()
summary={}
for tag,_ in sources:
    data=json.loads((out/f'{tag}.json').read_text(encoding='utf-8'))
    ss=data['samples'];zs=[x['z'] for x in ss]
    peak=max(zs);peak_samples=[x for x in ss if x['z']>=peak-.001]
    top_band=[x for x in ss if x['z']>=peak-.01]
    summary[tag]={'peak_z_m':peak,'peak_y_center_m':sum(x['y'] for x in peak_samples)/len(peak_samples),
        'depth_span_within_1cm_m':(max(x['y'] for x in top_band)-min(x['y'] for x in top_band)) if top_band else 0,
        'depth_span_within_1mm_m':(max(x['y'] for x in peak_samples)-min(x['y'] for x in peak_samples)) if peak_samples else 0}
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))
