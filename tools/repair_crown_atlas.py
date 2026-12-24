"""Move intersecting Hair_3 UV triangles into free atlas space.

Copying their source texels preserves the displayed texture. Both PMX variants
receive the same split vertices and UVs. Without --execute this is read only.
"""
import argparse
import ast
import copy
import importlib.util
import itertools
import math
from pathlib import Path
import shutil
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageChops

parser=argparse.ArgumentParser()
for name in ('standard','physics','parser','textures','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args()
if not all(p.is_file() for p in (args.standard,args.physics,args.parser)) or not args.textures.is_dir() or args.output.exists():
    raise SystemExit('Missing input or output exists')
audit=Path(__file__).with_name('audit_crown_uv.py')
lines=subprocess.check_output([sys.executable,str(audit),'--pmx',str(args.standard),
    '--parser',str(args.parser),'--overlaps','--details'],text=True).splitlines()
details=ast.literal_eval(lines[-1])
edges=[tuple(hit['faces']) for hit in details['hits']]
vertices=sorted(set(itertools.chain.from_iterable(edges)))
cover=next((c for n in range(len(vertices)+1) for c in itertools.combinations(vertices,n)
            if all(a in c or b in c for a,b in edges)),())
print('UV_REPAIR_PLAN',{'overlaps':len(edges),'detach_faces':cover,'output':str(args.output)})
if not args.execute:
    raise SystemExit(0)
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
standard=pmx.load(str(args.standard))
physics=pmx.load(str(args.physics))
if len(standard.faces)!=len(physics.faces):
    raise SystemExit('PMX face counts differ')
for a,b in zip(standard.faces,physics.faces):
    if any(max(abs(x-y) for x,y in zip(standard.vertices[i].co,physics.vertices[j].co))>1e-6
           for i,j in zip(a,b)):
        raise SystemExit('PMX geometry differs')
offset=0
for mat in standard.materials:
    count=mat.vertex_count//3
    if mat.name_e=='Hair_3': break
    offset+=count
else: raise SystemExit('Hair_3 missing')
atlas_path=args.textures/'crown-atlas.png'
atlas=Image.open(atlas_path).convert('RGBA')
width,height=atlas.size
mask=Image.new('L',atlas.size,0); draw=ImageDraw.Draw(mask)
def pixel(uv): return (uv[0]*width-.5,uv[1]*height-.5)
for face in standard.faces[offset:offset+count]:
    draw.polygon([pixel(standard.vertices[i].uv) for i in face],fill=255)
occupied=mask.filter(ImageFilter.MaxFilter(13))
result=atlas.copy()
duplicates=[]
placements=[]
for face_id in cover:
    face=standard.faces[offset+face_id]
    coords=[pixel(standard.vertices[i].uv) for i in face]
    x0=max(0,math.floor(min(p[0] for p in coords))-5)
    y0=max(0,math.floor(min(p[1] for p in coords))-5)
    x1=min(width,math.ceil(max(p[0] for p in coords))+6)
    y1=min(height,math.ceil(max(p[1] for p in coords))+6)
    w,h=x1-x0,y1-y0
    dest=None
    for y in range(6,height-h-6,4):
        for x in range(6,width-w-6,4):
            if occupied.crop((x,y,x+w,y+h)).getbbox() is None:
                dest=(x,y); break
        if dest: break
    if not dest: raise SystemExit(f'No free rectangle for face {face_id}')
    x,y=dest; dx,dy=x-x0,y-y0
    result.paste(atlas.crop((x0,y0,x1,y1)),(x,y))
    d=ImageDraw.Draw(occupied)
    d.rectangle((x-6,y-6,x+w+6,y+h+6),fill=255)
    new_face=[]
    for old in face:
        new=len(standard.vertices)
        v=copy.deepcopy(standard.vertices[old])
        v.uv=(v.uv[0]+dx/width,v.uv[1]+dy/height)
        standard.vertices.append(v); duplicates.append((old,new)); new_face.append(new)
    standard.faces[offset+face_id]=tuple(new_face)
    placements.append({'face':face_id,'pixel_shift':[dx,dy]})
for morph in standard.morphs:
    if morph.type_index() not in (1,3,4,5,6,7): continue
    old_offsets={o.index:o for o in morph.offsets}
    for old,new in duplicates:
        if old in old_offsets:
            item=copy.deepcopy(old_offsets[old]); item.index=new; morph.offsets.append(item)
physics.vertices=copy.deepcopy(standard.vertices)
physics.faces=copy.deepcopy(standard.faces)
physics.morphs=copy.deepcopy(standard.morphs)
for model in (standard,physics):
    for tex in model.textures:
        tex.path='tex/'+Path(tex.path.replace('\\','/')).name
    model.comment_e='Iris crown UV repair candidate'
args.output.mkdir(parents=True)
for kind,model in (('standard',standard),('physics',physics)):
    dest=args.output/kind
    shutil.copytree(args.textures,dest/'tex',ignore=shutil.ignore_patterns('crown-atlas.png'))
    result.save(dest/'tex'/'crown-atlas.png')
    pmx.save(str(dest/'Iris-V31.pmx'),model)
import json
(args.output/'repair-plan.json').write_text(json.dumps(placements,indent=2),encoding='utf-8')
