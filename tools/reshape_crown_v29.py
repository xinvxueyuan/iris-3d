"""Conform the upper crown toward a smooth dome in local head coordinates.

Run with Blender. Without --execute this only checks inputs.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys

from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--parser', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing source or output exists')
if not args.execute:
    print(f'Preview only: read {args.source}, create {args.output}. Pass --execute.')
    raise SystemExit(0)
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(args.source))
head = next(i for i,b in enumerate(model.bones) if b.name_e == 'Head')
ids, offset = set(), 0
for material in model.materials:
    count = material.vertex_count//3
    if material.name_e in {'Hair_2','Hair_3','Hair_4','Hair_7','Complexion_0'}:
        ids.update(i for f in model.faces[offset:offset+count] for i in f)
    offset += count

def head_weight(w):
    if w.type == 0: return float(w.bones[0] == head)
    if w.type in (1,2): return w.weights[w.bones.index(head)] if head in w.bones else 0
    if w.type == 3:
        if w.bones[0] == head: return w.weights.weight
        if w.bones[1] == head: return 1-w.weights.weight
    return 0

def delta(x,h,d):
    t=max(0.,min(1.,(h-15.3)/.9))
    fade=t*t*(3-2*t)
    target=16.95-1.125*((x/1.55)**2+((d+.15)/1.9)**2)
    return .32*math.tanh(.85*(target-h)/.32)*fade

moved=0
maximum=0.
for i in ids:
    v=model.vertices[i]
    if head_weight(v.weight)<.999: continue
    x,h,d=v.co
    change=delta(x,h,d)
    if abs(change)<.00001: continue
    eps=.0001
    dx=(delta(x+eps,h,d)-delta(x-eps,h,d))/(2*eps)
    dh=(delta(x,h+eps,d)-delta(x,h-eps,d))/(2*eps)
    dd=(delta(x,h,d+eps)-delta(x,h,d-eps))/(2*eps)
    nx,nh,nd=v.normal
    normal=Vector((nx-dx*nh/(1+dh),nh/(1+dh),nd-dd*nh/(1+dh)))
    if normal.length_squared: v.normal=tuple(normal.normalized())
    v.co=(x,h+change,d)
    moved+=1
    maximum=max(maximum,abs(change))
for texture in model.textures:
    texture.path='tex/'+Path(texture.path.replace('\\','/')).name
model.comment_e='Iris V29 dome candidate'
args.output.parent.mkdir(parents=True)
pmx.save(str(args.output),model)
print('V29_DOME',json.dumps({'moved':moved,'max_change_pmx_units':maximum}))
