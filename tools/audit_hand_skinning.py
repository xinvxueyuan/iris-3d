"""Verify the wrist's mixed skinning preserves the authored finger deformation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector

p = argparse.ArgumentParser()
for name in ('source','patch','output'):
    p.add_argument('--'+name,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
sys.path.insert(0,str(Path(__file__).resolve().parent))
from wrist_patch_common import apply_blender_wrist
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
rig = bpy.data.objects['Iris']
hand = bpy.data.objects['Module_Hands_Skin']
original = hand.copy(); original.data = hand.data.copy()
bpy.context.scene.collection.objects.link(original)
apply_blender_wrist(a.patch)
def duplicate(label, linear):
    obj = hand.copy(); obj.data = hand.data.copy(); obj.name = label
    bpy.context.scene.collection.objects.link(obj)
    for mod in list(obj.modifiers):
        obj.modifiers.remove(mod)
    mod = obj.modifiers.new('Skin','ARMATURE'); mod.object = rig
    mod.use_deform_preserve_volume = not linear
    return obj
dq, linear = duplicate('DQ reference',False), duplicate('Linear reference',True)
group = hand.vertex_groups['Wrist_LBS_Mix'].index
mask = np.array([next((g.weight for g in v.groups if g.group==group),0.) for v in hand.data.vertices])
points = np.array([v.co[:] for v in hand.data.vertices])
distal = np.ones(len(points),bool)
for side in ('L','R'):
    center = np.array(rig.data.bones['Hand.'+side].head_local)
    axis = center-np.array(rig.data.bones['LowerArm.'+side].head_local)
    axis /= np.linalg.norm(axis)
    distal &= np.linalg.norm(points-center,axis=1) > .05
def evaluated(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    return np.array([v.co[:] for v in obj.evaluated_get(dg).data.vertices])
for b in rig.pose.bones:
    b.matrix_basis.identity()
for side in ('L','R'):
    names = ['Hand.'+side,'LowerArmTwist.'+side]
    names += [finger+str(j)+'.'+side for finger in ('Index','Middle','Ring','Little','Thumb') for j in (1,2,3)]
    for name in names:
        if name not in rig.pose.bones:
            continue
        axis = (rig.data.bones['Hand.'+side].head_local-rig.data.bones['LowerArm.'+side].head_local
                if name.startswith('LowerArmTwist') else Vector((0,1,0)))
        local = rig.data.bones[name].matrix_local.to_3x3().inverted() @ axis
        b = rig.pose.bones[name]; b.rotation_mode='QUATERNION'
        b.rotation_quaternion = Quaternion(local.normalized(),np.deg2rad(55 if name.startswith('LowerArmTwist') else 35))
bpy.context.view_layer.update()
m, d, l, old = (evaluated(o) for o in (hand,dq,linear,original))
expected = d*(1-mask[:,None])+l*mask[:,None]
mix_error = np.linalg.norm(m-expected,axis=1)*1000
finger_error = np.linalg.norm(m-old,axis=1)[distal]*1000
report = {'mix_max_mm':float(mix_error.max()), 'distal_vertices':int(distal.sum()),
          'distal_p95_max_mm':np.quantile(finger_error,[.95,1]).tolist()}
if report['mix_max_mm'] > .05 or report['distal_p95_max_mm'][1] > .05:
    raise ValueError('Mixed skinning or distal finger deformation differs')
with a.patch.open('rb') as f:
    report['patch_sha256'] = hashlib.file_digest(f,'sha256').hexdigest()
print('HAND_SKIN_AUDIT',json.dumps(report),flush=True)
if a.execute:
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2);f.write('\n')
