"""Apply the V18 crown lift in the corresponding PMX bind space."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def arguments():
    parser=argparse.ArgumentParser()
    parser.add_argument('--template',type=Path,required=True,
                        help='Blender file carrying the matching Iris Head rest/pose matrices')
    parser.add_argument('--pmx-module',type=Path,required=True,
                        help='MMD Tools pmx/__init__.py from the pinned local checkout')
    parser.add_argument('--source',type=Path,required=True,
                        help='PMX file to refine')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--lift',type=float,default=0.02)
    return parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])


args=arguments()
template=args.template.resolve();module_path=args.pmx_module.resolve()
source=args.source.resolve();output=args.output.resolve()
if output.exists():raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not template.is_file() or not module_path.is_file() or not source.is_file():
    raise SystemExit('Template, PMX parser and source PMX must all exist.')
if not 0.0 < args.lift <= 0.06:raise SystemExit('lift must be in (0, 0.06].')

bpy.ops.wm.open_mainfile(filepath=str(template))
arm=bpy.data.objects.get('Iris')
if not arm or arm.type!='ARMATURE':raise SystemExit('Matching Iris armature was not found.')
rest=arm.data.bones['Head'].matrix_local
pose=arm.pose.bones['Head'].matrix
arm_world=arm.matrix_world
# PMX (x,height,depth) -> Iris Blender mesh-local (x,depth,height), metres.
local_to_world=arm_world@pose@rest.inverted()
world_to_local=rest@pose.inverted()@arm_world.inverted()
spec=importlib.util.spec_from_file_location('pmx',str(module_path))
pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
model=pmx.load(str(source))
model.comment='イリス / V18 / 冠部形状調整 / 動作確認候補'
model.comment_e='Iris V18 crown refinement candidate. Validate in target MMD runtime.'
texture_names=[]
for texture in model.textures:
    name=Path(texture.path.replace('\\','/')).name
    if not (source.parent/'tex'/name).is_file():
        raise SystemExit(f'Input texture missing: {name}')
    texture.path='tex/'+name
    texture_names.append(name)
head=next((i for i,b in enumerate(model.bones) if b.name=='頭'),None)
if head is None:raise SystemExit('PMX Head bone not found.')

eligible=moved=0;max_lift=0.0
hair_materials={'Hair_2','Hair_3','Hair_4','Hair_7'}
scalp_materials={'Complexion_0'}
hair_ids=set();scalp_ids=set();offset=0
for material in model.materials:
    count=material.vertex_count//3
    target=hair_ids if material.name_e in hair_materials else scalp_ids if material.name_e in scalp_materials else None
    if target is not None:
        for face in model.faces[offset:offset+count]:target.update(face)
    offset+=count
hair_moved=scalp_moved=0
for index,vert in enumerate(model.vertices):
    weight=vert.weight
    if head not in weight.bones:continue
    if weight.type==0:
        head_weight=1.0
    elif weight.type in (1,2):
        head_weight=weight.weights[weight.bones.index(head)]
    elif weight.type==3:
        head_weight=weight.weights.weight if weight.bones[0]==head else 1.0-weight.weights.weight
    else:
        continue
    if head_weight<0.999:continue
    x,y,z=vert.co
    local=Vector((x*.1,z*.1,y*.1))
    p=local_to_world@local
    is_hair=index in hair_ids
    if is_hair:
        if abs(p.x)>0.20 or not (0.32<p.y<0.62) or p.z<1.16:continue
    elif index in scalp_ids:
        if abs(p.x)>0.13 or not (0.39<p.y<0.59) or p.z<1.235:continue
    else:
        continue
    eligible+=1
    z0=1.16 if is_hair else 1.16
    t=max(0.0,min(1.0,(p.z-z0)/.10));fade=t*t*(3.0-2.0*t)
    r2=(p.x/.22)**2+((p.y-.50)/.22)**2
    dz=args.lift*fade*__import__('math').exp(-.5*r2)
    if dz<.0005:continue
    p.z+=dz;new_local=world_to_local@p
    vert.co=(new_local.x*10.0,new_local.z*10.0,new_local.y*10.0)
    moved+=1;max_lift=max(max_lift,dz)
    if is_hair:hair_moved+=1
    else:scalp_moved+=1
if moved<100:raise SystemExit(f'Only {moved} PMX vertices moved; refusing weak transfer.')

# Rebuild vertex normals from the resulting triangle surface.
acc=[Vector((0.0,0.0,0.0)) for _ in model.vertices]
for face in model.faces:
    a,b,c=(Vector(model.vertices[i].co) for i in face)
    n=(b-a).cross(c-a)
    if n.length_squared>1e-20:
        acc[face[0]]+=n;acc[face[1]]+=n;acc[face[2]]+=n
normal_alignment=[]
for vert,n in zip(model.vertices,acc):
    if n.length_squared>1e-20 and Vector(vert.normal).length_squared>1e-20:
        normal_alignment.append(n.normalized().dot(Vector(vert.normal).normalized()))
alignment=sum(normal_alignment)/len(normal_alignment) if normal_alignment else 0.0
normals_flipped=alignment<0
if normals_flipped:
    acc=[-n for n in acc]
for vert,n in zip(model.vertices,acc):
    if n.length_squared>1e-20:
        n.normalize();vert.normal=tuple(n)

output.mkdir(parents=True)
target=output/'Iris-V18.pmx'
pmx.save(str(target),model)
roundtrip=pmx.load(str(target))
if (len(roundtrip.vertices),len(roundtrip.faces),len(roundtrip.bones),
    len(roundtrip.morphs),len(roundtrip.materials),len(roundtrip.rigids),len(roundtrip.joints))!=(
    len(model.vertices),len(model.faces),len(model.bones),len(model.morphs),len(model.materials),
    len(model.rigids),len(model.joints)):
    raise SystemExit('PMX round-trip changed structural counts.')
report={'version':'V18-MMD','source':str(source),'template':str(template),
        'lift_m':args.lift,'max_lift_m':max_lift,'eligible_head_vertices':eligible,
        'moved_head_vertices':moved,'hair_vertices_moved':hair_moved,
        'scalp_vertices_moved':scalp_moved,'vertex_count':len(model.vertices),
        'triangle_count':len(model.faces),'bone_count':len(model.bones),
        'morph_count':len(model.morphs),'material_count':len(model.materials),
        'rigid_count':len(model.rigids),'joint_count':len(model.joints),
        'roundtrip_counts_preserved':True,
        'textures_remapped':len(texture_names),'texture_files':texture_names,
        'head_bone':'頭','topology_preserved':True,'all_vertex_normals_recomputed':True,
        'normals_flipped_to_match_source':normals_flipped,
        'mean_normal_alignment_before_flip':alignment}
(output/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('CROWN_MMD_V18',json.dumps(report,ensure_ascii=False))
