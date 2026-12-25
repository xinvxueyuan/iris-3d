"""Check a hairless PMX in MMD Tools with VMD and individual expressions."""
import argparse
import json
from pathlib import Path
import sys
import bpy
import numpy as np

p=argparse.ArgumentParser()
for n in ('model','motion','mmd-tools','deps','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(x.exists() for x in (a.model,a.motion,a.mmd_tools/'__init__.py',a.deps)) or a.output.exists():
    raise SystemExit('Invalid paths')
if not a.execute:raise SystemExit('Preview only')
sys.path[:0]=[str(a.mmd_tools.resolve().parent),str(a.deps.resolve())]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module='mmd_tools')
bpy.ops.mmd_tools.import_model(filepath=str(a.model.resolve()),scale=.08,
    types={'MESH','ARMATURE','PHYSICS','DISPLAY','MORPHS'},clean_model=False,remove_doubles=False)
rig=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
mesh=max((o for o in bpy.context.scene.objects if o.type=='MESH'),key=lambda o:len(o.data.vertices))
bpy.ops.object.select_all(action='DESELECT');rig.select_set(True);mesh.select_set(True)
bpy.context.view_layer.objects.active=rig
bpy.ops.mmd_tools.import_vmd(filepath=str(a.motion.resolve()),scale=.08,bone_mapper='PMX',
    rename_bones=False,use_pose_mode=False,create_new_action=True,use_nla=False)
bpy.ops.mmd_tools.sdef_bind(mode='2');bpy.ops.mmd_tools.build_rig()
scene=bpy.context.scene;scene.rigidbody_world.enabled=True
maximum=0.;prior=None
for frame in range(1,134):
    scene.frame_set(frame);bpy.context.view_layer.update()
    graph=bpy.context.evaluated_depsgraph_get();ev=mesh.evaluated_get(graph).data
    co=np.empty(len(ev.vertices)*3,np.float32);ev.vertices.foreach_get('co',co)
    if not np.isfinite(co).all():raise RuntimeError('Non-finite vertices')
    if prior is not None:maximum=max(maximum,float(np.linalg.norm((co-prior).reshape(-1,3),axis=1).max()))
    prior=co
scene.frame_set(1)
keys=mesh.data.shape_keys
if keys and keys.animation_data:keys.animation_data_clear()
expressions={}
if keys:
    blocks=keys.key_blocks
    for k in blocks:
        if k.name!='Basis' and not k.name.startswith('mmd_'):k.value=0
    for k in blocks:
        if k.name=='Basis' or k.name.startswith('mmd_'):continue
        expressions[k.name]=max((v.co-w.co).length for v,w in zip(k.data,blocks[0].data))
report={'frames':133,'vertices':len(mesh.data.vertices),'max_frame_displacement_m':maximum,
        'expression_max_displacement':expressions,'limitations':'MMD Tools evaluation, native MMD unverified.'}
print('BARE_PMX_MOTION',json.dumps(report,ensure_ascii=True),flush=True)
with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
