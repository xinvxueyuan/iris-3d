"""Audit V21 standard/physics PMX equivalence, influences, and textures."""
from pathlib import Path
import argparse
import importlib.util
import json
import math

root=Path(__file__).resolve().parents[1]
workspace=root.parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--mmd-tools',type=Path,default=workspace/'work'/'mmd'/'mmd_tools')
parser.add_argument('--source',type=Path,default=root/'assets'/'V21'/'MMD')
parser.add_argument('--output',type=Path,default=root/'assets'/'V21'/'MMD'/'pmx-audit.json')
parser.add_argument('--version',default='V21')
args=parser.parse_args()
source,out=args.source.resolve(),args.output.resolve()
module=args.mmd_tools.resolve()/'core'/'pmx'/'__init__.py'
if not module.is_file():raise SystemExit(f'MMD Tools PMX parser missing: {module}')
spec=importlib.util.spec_from_file_location('pmx',str(module))
pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
models={kind:pmx.load(str(source/kind/f'Iris-{args.version}.pmx')) for kind in ('standard','physics')}

def weight_sum(w):
    if w.type==0:return 1.0
    if w.type==1:return 1.0
    if w.type==2:return sum(float(x) for x in w.weights)
    if w.type==3:return 1.0
    return 0.0

def summarize(kind,model):
    sums=[weight_sum(v.weight) for v in model.vertices]
    texture_paths=[]
    for t in model.textures:
        path=Path(t.path.replace('\\','/'))
        if not path.is_file():path=source/kind/path
        texture_paths.append({'path':t.path,'exists':path.is_file()})
    return {'pmx_version':model.header.version,'vertices':len(model.vertices),
        'triangles':len(model.faces),'bones':len(model.bones),'morphs':len(model.morphs),
        'rigid_bodies':len(model.rigids),'joints':len(model.joints),
        'max_vertex_influences':max(len(v.weight.bones) for v in model.vertices),
        'unweighted_vertices':sum(not v.weight.bones for v in model.vertices),
        'weight_sum_error_max':max(abs(x-1.0) for x in sums),
        'texture_count':len(texture_paths),'missing_textures':[t['path'] for t in texture_paths if not t['exists']]}

standard,physics=models['standard'],models['physics']
if len(standard.vertices)!=len(physics.vertices) or len(standard.faces)!=len(physics.faces):
    raise SystemExit('Standard and physics PMX topology counts differ.')
max_position=max((math.dist(a.co,b.co) for a,b in zip(standard.vertices,physics.vertices)),default=0.0)
max_normal=max((math.dist(a.normal,b.normal) for a,b in zip(standard.vertices,physics.vertices)),default=0.0)
face_mismatches=sum(a!=b for a,b in zip(standard.faces,physics.faces))
report={'version':args.version,'standard':summarize('standard',standard),'physics':summarize('physics',physics),
        'standard_physics_geometry':{'vertex_position_max_delta':max_position,
            'vertex_normal_max_delta':max_normal,'face_index_mismatches':face_mismatches,
            'vertex_counts_equal':len(standard.vertices)==len(physics.vertices),
            'face_counts_equal':len(standard.faces)==len(physics.faces)}}
for kind,data in report.items():
    if kind in ('standard','physics') and (data['max_vertex_influences']>4 or data['unweighted_vertices'] or
            data['weight_sum_error_max']>1e-5 or data['missing_textures']):
        raise SystemExit(f'{kind} PMX audit failed: {data}')
if max_position>1e-6 or max_normal>1e-4 or face_mismatches:
    raise SystemExit(f'Standard/physics PMX geometry differs: {report["standard_physics_geometry"]}')
out.write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
