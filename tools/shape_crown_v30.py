"""Apply a smooth additive crown field to a PMX candidate in head coordinates."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys
from mathutils import Vector

parser=argparse.ArgumentParser()
for name in ('source','parser','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--peak',type=float,default=.10)
parser.add_argument('--sigma-x',type=float,default=.65)
parser.add_argument('--sigma-depth',type=float,default=.5)
parser.add_argument('--depth-center',type=float,default=-.65)
parser.add_argument('--mode',choices=('lift','shoulders'),default='shoulders')
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output exists')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute.')
    raise SystemExit(0)
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.source))
head=next(i for i,b in enumerate(model.bones) if b.name_e=='Head')
ids=set(); offset=0
for mat in model.materials:
    count=mat.vertex_count//3
    if mat.name_e in ('Hair_2','Hair_3','Hair_4','Hair_7','Complexion_0'):
        ids.update(i for f in model.faces[offset:offset+count] for i in f)
    offset+=count
def weight(w):
    if w.type==0: return float(w.bones[0]==head)
    if w.type in (1,2): return w.weights[w.bones.index(head)] if head in w.bones else 0
    if w.type==3:
        if w.bones[0]==head: return w.weights.weight
        if w.bones[1]==head: return 1-w.weights.weight
    return 0
def field(x,h,d):
    if args.mode=='shoulders':
        t=max(0.,min(1.,(h-16.0)/.65))
        return -args.peak*t*t*(3-2*t)*(1-math.exp(-.5*((x/args.sigma_x)**2+((d-args.depth_center)/args.sigma_depth)**2)))
    t=max(0.,min(1.,(h-15.5)/.8))
    return args.peak*t*t*(3-2*t)*math.exp(-.5*((x/args.sigma_x)**2+((d-args.depth_center)/args.sigma_depth)**2))
moved=0; maximum=0
for i in ids:
    v=model.vertices[i]
    if weight(v.weight)<.999: continue
    x,h,d=v.co
    change=field(x,h,d)
    if abs(change)<.00001: continue
    e=.0001
    dx=(field(x+e,h,d)-field(x-e,h,d))/(2*e)
    dh=(field(x,h+e,d)-field(x,h-e,d))/(2*e)
    dd=(field(x,h,d+e)-field(x,h,d-e))/(2*e)
    nx,nh,nd=v.normal
    n=Vector((nx-dx*nh/(1+dh),nh/(1+dh),nd-dd*nh/(1+dh)))
    if n.length_squared: v.normal=tuple(n.normalized())
    v.co=(x,h+change,d)
    moved+=1; maximum=max(maximum,abs(change))
for tex in model.textures:
    tex.path='tex/'+Path(tex.path.replace('\\','/')).name
model.comment_e='Iris V30 crown field candidate'
args.output.parent.mkdir(parents=True)
pmx.save(str(args.output),model)
print('V30_CROWN',json.dumps({'moved':moved,'maximum_pmx_units':maximum,'mode':args.mode,'peak':args.peak,'sigma_x':args.sigma_x,'sigma_depth':args.sigma_depth,'depth_center':args.depth_center}))
