"""Measure long-hair surface crossings during an MMD Tools simulation.

This is a triangle surface intersection check. It does not detect a surface
fully contained inside another surface. Without --execute only inputs are checked.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Vector

parser=argparse.ArgumentParser()
for name in ('mmd-tools','deps','model','motion','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
parser.add_argument('--pmx-mask-compat',action='store_true',
    help='Interpret PMX non-collision bits directly before building the MMD Tools rig')
parser.add_argument('--frames',type=int,default=133,choices=range(1,134))
parser.add_argument('--segment-report',action='store_true',
    help='Count crossings by dominant hair-bone weight and target material')
parser.add_argument('--gravity',type=float,default=-9.81,help='Blender gravity Z for diagnostic runs')
parser.add_argument('--preview-dir',type=Path,help='New directory for diagnostic renders')
parser.add_argument('--preview-frames',type=int,nargs='+',default=[])
parser.add_argument('--bone-map',type=Path,help='MMD bone names to Core bone names')
parser.add_argument('--pose-output',type=Path,help='New file for evaluated poses and expressions')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(p.exists() for p in (args.mmd_tools/'__init__.py',args.deps,args.model,args.motion)) or args.output.exists():
    raise SystemExit('Missing input or output exists')
if args.preview_dir and args.preview_dir.exists(): raise SystemExit('Preview directory exists')
if bool(args.bone_map)!=bool(args.pose_output): raise SystemExit('Provide both --bone-map and --pose-output')
if args.bone_map and (not args.bone_map.is_file() or args.pose_output.exists()):
    raise SystemExit('Bone map missing or pose output exists')
if any(f<1 or f>args.frames for f in args.preview_frames): raise SystemExit('Preview frame outside range')
if not args.execute:
    print(f'Preview only: simulate {args.model} with {args.motion}, create {args.output}. Pass --execute.')
    raise SystemExit(0)
sys.path.insert(0,str(args.mmd_tools.resolve().parent))
sys.path.insert(0,str(args.deps.resolve()))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from collision import prepare_collision
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module='mmd_tools')
bpy.ops.mmd_tools.import_model(filepath=str(args.model.resolve()),
    types={'MESH','ARMATURE','PHYSICS','DISPLAY','MORPHS'},scale=.08,
    clean_model=False,remove_doubles=False,rename_bones=False)
rig=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
mesh=max((o for o in bpy.context.scene.objects if o.type=='MESH'),key=lambda o:len(o.data.vertices))
mask_samples={}
if args.pmx_mask_compat:
    import importlib.util
    spec=importlib.util.spec_from_file_location('pmx_masks',str(args.mmd_tools.resolve()/'core'/'pmx'/'__init__.py'))
    pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
    masks={r.name:r.collision_group_mask for r in pmx.load(str(args.model)).rigids}
    for obj in bpy.context.scene.objects:
        rigid=getattr(obj,'mmd_rigid',None)
        if rigid and getattr(rigid,'name_j','') in masks:
            mask=masks[rigid.name_j]
            rigid.collision_group_mask=[bool(mask & (1<<i)) for i in range(16)]
            mask_samples[rigid.name_j]=list(rigid.collision_group_mask)
def material_name(mat):
    data=getattr(mat,'mmd_material',None)
    return getattr(data,'name_e','') or mat.name
names=[material_name(m) for m in mesh.data.materials]
hair_slots={i for i,n in enumerate(names) if n in ('Hair_4','Hair_7')}
target_names={'Complexion_0','Skin_3','Skin_8','Blouse_3','Sleeves_5','Sleeves_3',
              'Skirt_6','Skirt_3','Belt_3','Lining_3','Tights_3','Iris_Body_Skin'}
target_slots={i for i,n in enumerate(names) if n in target_names}
if not hair_slots or not target_slots:
    raise SystemExit(f'Could not identify hair or target materials: {names}')
hair_faces=[]; target_faces=[]; target_labels=[]
for poly in mesh.data.polygons:
    face=tuple(poly.vertices)
    if len(face)!=3: raise SystemExit('Expected triangular PMX mesh')
    if poly.material_index in hair_slots:
        # Exclude the scalp and attachment zone near the head.
        if max(mesh.data.vertices[i].co.z for i in face)<13.4*.08:
            hair_faces.append(face)
    elif poly.material_index in target_slots:
        target_faces.append(face); target_labels.append(names[poly.material_index])
if not hair_faces or not target_faces: raise SystemExit('Empty collision surfaces')
hair_ids,hair_index=np.unique(np.array(hair_faces,np.int32).ravel(),return_inverse=True)
target_ids,target_index=np.unique(np.array(target_faces,np.int32).ravel(),return_inverse=True)
hair_index=hair_index.reshape(-1,3).tolist()
target_index=target_index.reshape(-1,3).tolist()
target_labels=list(target_labels)
segment_labels=[]
if args.segment_report:
    for face in hair_faces:
        weights={}
        for i in face:
            for group in mesh.data.vertices[i].groups:
                name=mesh.vertex_groups[group.group].name
                if '髪' in name:
                    weights[name]=weights.get(name,0.)+group.weight
        segment_labels.append(max(weights,key=weights.get) if weights else 'unassigned')
segment_crossings={}; segment_pairs={}
def crossings(coords):
    a=BVHTree.FromPolygons(coords[hair_ids].tolist(),hair_index,all_triangles=True)
    b=BVHTree.FromPolygons(coords[target_ids].tolist(),target_index,all_triangles=True)
    return set(a.overlap(b))
raw=np.empty(len(mesh.data.vertices)*3,np.float32)
mesh.data.vertices.foreach_get('co',raw)
rest=crossings(raw.reshape(-1,3))
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); mesh.select_set(True); bpy.context.view_layer.objects.active=rig
bpy.ops.mmd_tools.import_vmd(filepath=str(args.motion.resolve()),scale=.08,bone_mapper='PMX',
    rename_bones=False,use_pose_mode=False,create_new_action=True,use_nla=False)
bpy.ops.mmd_tools.sdef_bind(mode='2')
bpy.ops.mmd_tools.build_rig()
scene=bpy.context.scene; scene.frame_start=1; scene.frame_end=133; scene.render.fps=30
scene.rigidbody_world.enabled=True
scene.gravity=(0,0,args.gravity)
skirt_collision=prepare_collision(mesh)
if args.preview_dir:
    args.preview_dir.mkdir(parents=True)
    scene.render.engine='BLENDER_WORKBENCH'
    scene.display.shading.light='STUDIO'
    scene.display.shading.color_type='MATERIAL'
    scene.display.shading.show_shadows=True
    scene.display.shading.show_cavity=True
    scene.display.shading.cavity_type='BOTH'
    scene.render.resolution_x=600; scene.render.resolution_y=800
    scene.render.resolution_percentage=100
    for mat,name in zip(mesh.data.materials,names):
        if name in ('Hair_4','Hair_7','Hair_3','Hair_2'): mat.diffuse_color=(.77,.78,.86,1)
        elif name.startswith(('Skirt','Blouse','Sleeves','Belt','Lining')): mat.diffuse_color=(.26,.38,.62,1)
        else: mat.diffuse_color=(.72,.57,.50,1)
    camera_data=bpy.data.cameras.new('Hair collision review')
    camera=bpy.data.objects.new('Hair collision review',camera_data)
    scene.collection.objects.link(camera); scene.camera=camera
    target=Vector((0,0,.88)); camera.location=target+Vector((2.3,3.2,.5))
    camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
    camera_data.type='ORTHO'; camera_data.ortho_scale=1.15
constraints=sum(1 for o in scene.objects if o.rigid_body_constraint)
disabled=sum(1 for o in scene.objects if o.rigid_body_constraint and o.rigid_body_constraint.disable_collisions)
frames=[]; worst=None; all_new=set(); previous=set()
rig_samples={}; rotation_samples={}
skirt_samples=[]; last_rigid={}; max_speed=0.; max_angular_speed=0.
bone_map=json.loads(args.bone_map.read_text(encoding='utf-8')) if args.bone_map else None
poses=[]
for frame in range(1,args.frames+1):
    scene.frame_set(frame); bpy.context.view_layer.update()
    evaluated=mesh.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    if len(evaluated.vertices)!=len(mesh.data.vertices): raise RuntimeError('Evaluated topology changed')
    coords=np.empty(len(evaluated.vertices)*3,np.float32)
    evaluated.vertices.foreach_get('co',coords)
    if not np.isfinite(coords).all(): raise RuntimeError(f'Non-finite geometry at frame {frame}')
    if frame%3==1 or frame==args.frames:
        skirt_samples.append([frame,skirt_collision()])
    dg=bpy.context.evaluated_depsgraph_get()
    current={}
    for obj in scene.objects:
        if not obj.rigid_body or not hasattr(obj,'mmd_rigid') or '髪' not in obj.mmd_rigid.name_j: continue
        matrix=obj.evaluated_get(dg).matrix_world
        pos=matrix.translation.copy(); rot=matrix.to_quaternion()
        if not all(math.isfinite(v) for v in (*pos,*rot)): raise RuntimeError('Non-finite hair rigid')
        current[obj.name]=(pos,rot)
        if obj.name in last_rigid:
            old_pos,old_rot=last_rigid[obj.name]
            max_speed=max(max_speed,(pos-old_pos).length*30)
            max_angular_speed=max(max_angular_speed,rot.rotation_difference(old_rot).angle*30)
    last_rigid=current
    if bone_map:
        evaluated_rig=rig.evaluated_get(dg)
        bones={}
        for source,dest in bone_map.items():
            joint=evaluated_rig.pose.bones.get(source)
            if joint is None: raise RuntimeError(f'Missing mapped bone {source}')
            delta=joint.matrix @ joint.bone.matrix_local.inverted()
            delta.translation*=1.25
            bones[dest]=[list(row) for row in delta]
        facial={k.name:k.value for k in mesh.data.shape_keys.key_blocks
                if k.name!='Basis' and not k.name.startswith('mmd_')}
        poses.append([bones,facial])
    hits=crossings(coords.reshape(-1,3))
    new=hits-rest
    all_new.update(new)
    labels={}
    for _,target in hits:
        label=target_labels[target]; labels[label]=labels.get(label,0)+1
    if args.segment_report:
        for hair,target in hits:
            key=segment_labels[hair]+' / '+target_labels[target]
            segment_crossings[key]=segment_crossings.get(key,0)+1
            segment_pairs.setdefault(key,set()).add((hair,target))
    row={'frame':frame,'crossing_pairs':len(hits),'pairs_absent_at_rest':len(new),
         'new_since_previous_frame':len(hits-previous),'by_target':labels}
    frames.append(row)
    if worst is None or row['pairs_absent_at_rest']>worst['pairs_absent_at_rest']: worst=row
    previous=hits
    if args.preview_dir and frame in args.preview_frames:
        scene.render.image_settings.file_format='PNG'
        scene.render.filepath=str((args.preview_dir/f'frame-{frame:03d}.png').resolve())
        bpy.ops.render.render(write_still=True)
    if frame in (1,2,3,7,35,44,133):
        dg=bpy.context.evaluated_depsgraph_get()
        rig_samples[str(frame)]={o.mmd_rigid.name_j:
            [round(v,7) for v in o.evaluated_get(dg).matrix_world.translation]
            for o in scene.objects if o.rigid_body and hasattr(o,'mmd_rigid') and '髪' in o.mmd_rigid.name_j}
        rotation_samples[str(frame)]={o.mmd_rigid.name_j:
            [round(v,7) for v in o.evaluated_get(dg).matrix_world.to_quaternion()]
            for o in scene.objects if o.rigid_body and hasattr(o,'mmd_rigid') and '髪' in o.mmd_rigid.name_j}
report={'model':str(args.model),'motion':str(args.motion),'frames':args.frames,'fps':30,
        'pmx_mask_compat':args.pmx_mask_compat,
        'mask_objects':len(mask_samples),'hair_mask_samples':{k:v for k,v in mask_samples.items() if '髪' in k},
        'rigid_constraints':constraints,'disabled_collision_constraints':disabled,
        'skirt_overlap_samples':skirt_samples,'skirt_overlap_sample_count':sum(n>0 for _,n in skirt_samples),
        'max_hair_rigid_speed_mps':max_speed,'max_hair_angular_speed_radps':max_angular_speed,
        'hair_rigid_positions':rig_samples,
        'hair_rigid_rotations':rotation_samples,'gravity_z':args.gravity,
        'scope':'Hair_4/Hair_7 below rest height 13.4 PMX units against body and clothing surfaces',
        'hair_triangles':len(hair_faces),'target_triangles':len(target_faces),
        'rest_crossing_pairs':len(rest),'distinct_pairs_absent_at_rest':len(all_new),
        'worst_frame':worst,'frame_results':frames,
        'limitations':'Surface crossings only; containment and clearance without crossings are not detected.'}
if args.segment_report:
    report['hair_segment_crossings']={key:{'frame_sum':value,'distinct_pairs':len(segment_pairs[key])}
                                      for key,value in sorted(segment_crossings.items())}
args.output.parent.mkdir(parents=True,exist_ok=True)
args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
if args.pose_output:
    args.pose_output.parent.mkdir(parents=True,exist_ok=True)
    with args.pose_output.open('x',encoding='utf-8') as stream:
        json.dump(poses,stream,ensure_ascii=False,allow_nan=False)
print('HAIR_MOTION',json.dumps({k:v for k,v in report.items() if k!='frame_results'}))
