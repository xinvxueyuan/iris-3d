"""Simulate one V18 MMD VMD through MMD Tools and report physics contacts."""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy


root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--mmd-tools',type=Path,required=True,help='MMD Tools package directory')
parser.add_argument('--deps',type=Path,required=True,help='Directory containing the pinned OpenCC wheel extraction')
parser.add_argument('--model',type=Path,required=True)
parser.add_argument('--motion',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
addon=args.mmd_tools.resolve();deps=args.deps.resolve();model_path=args.model.resolve();motion_path=args.motion.resolve();output=args.output.resolve()
if output.exists():raise SystemExit(f'Refusing to overwrite existing report: {output}')
for path in (addon/'__init__.py',deps,model_path,motion_path):
    if not path.exists():raise SystemExit(f'Missing input: {path}')

sys.path.insert(0,str(addon.parent));sys.path.insert(0,str(deps));sys.path.insert(0,str(root/'pipeline'))
from collision import prepare_collision
bpy.ops.preferences.addon_enable(module='mmd_tools')
for obj in list(bpy.context.scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
bpy.ops.mmd_tools.import_model(filepath=str(model_path),types={'MESH','ARMATURE','PHYSICS','DISPLAY','MORPHS'},
                               scale=.08,clean_model=False,remove_doubles=False,rename_bones=False)
rig=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
mesh=max(meshes,key=lambda o:len(o.data.vertices))
bpy.ops.object.select_all(action='DESELECT');rig.select_set(True);mesh.select_set(True);bpy.context.view_layer.objects.active=rig
bpy.ops.mmd_tools.import_vmd(filepath=str(motion_path),scale=.08,bone_mapper='PMX',rename_bones=False,
                             use_pose_mode=False,create_new_action=True,use_nla=False)
bpy.ops.mmd_tools.sdef_bind(mode='2')
bpy.ops.mmd_tools.build_rig()
scene=bpy.context.scene;scene.frame_start=1;scene.frame_end=133;scene.render.fps=30
scene.rigidbody_world.enabled=True
collision=prepare_collision(mesh)
overlaps=[];max_hair_speed=0.0;previous={};sampled_hair_bodies=0;finite=True
for frame in range(1,134):
    scene.frame_set(frame);bpy.context.view_layer.update()
    if frame%3==1 or frame==133:overlaps.append((frame,collision()))
    bodies=[o for o in scene.objects if o.rigid_body]
    finite=finite and all(math.isfinite(c) and abs(c)<100 for o in bodies for c in o.matrix_world.translation)
    if not finite:raise RuntimeError(f'Non-finite or runaway rigid body at frame {frame}')
    hair={o.name:o.matrix_world.translation.copy() for o in bodies if '髪' in o.name or 'Hair' in o.name}
    sampled_hair_bodies=max(sampled_hair_bodies,len(hair))
    for name,point in hair.items():
        if name in previous:max_hair_speed=max(max_hair_speed,(point-previous[name]).length*30)
    previous=hair

report={'model':str(model_path),'motion':str(motion_path),'frames':133,'fps':30,
        'rigid_bodies':len(bodies),'hair_rigid_bodies':sampled_hair_bodies,
        'finite_rigid_transforms':finite,'max_sampled_hair_rigid_speed_mps':max_hair_speed,
        'skirt_overlap_samples':overlaps,'skirt_overlap_sample_count':sum(n>0 for _,n in overlaps),
        'sample_frames':list(range(1,134))}
output.parent.mkdir(parents=True,exist_ok=True)
output.write_text(json.dumps(report,indent=2),encoding='utf-8')
print('MMD_PHYSICS_RESULT',json.dumps(report,ensure_ascii=False))
