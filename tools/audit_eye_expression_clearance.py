"""Measure eye and complexion surface crossings across facial shape keys."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

p=argparse.ArgumentParser()
p.add_argument('--source',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or a.output.exists():raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
obj=bpy.data.objects['Module_Face_Expressions']
rig=bpy.data.objects['Iris'];rig.data.pose_position='REST'
keys=obj.data.shape_keys.key_blocks
if obj.data.shape_keys.animation_data:obj.data.shape_keys.animation_data_clear()
obj.data.calc_loop_triangles()
groups={}
for t in obj.data.loop_triangles:
    name=obj.data.materials[t.material_index].name
    groups.setdefault(name,[]).append(t.vertices[:])
names=('Complexion_0','Face_3','Iris_1','Eyes_3')
if any(n not in groups for n in names):raise SystemExit('Missing facial material')
groups={n:np.asarray(groups[n],np.int32) for n in names}
def tree(coords,faces):
    return BVHTree.FromPolygons(coords.tolist(),faces.tolist(),all_triangles=True)
report={'method':'Triangle surface crossings in rest-armature shape-key poses',
        'limitations':'Crossings include intentional eyelid contact; containment is not detected.',
        'poses':{}}
poses=['Basis','Blink','Wink_L','Wink_R','Half_lids','Look_left','Look_right','Look_up','Look_down','Smile']
for pose in poses:
    for key in list(keys)[1:]:key.value=0
    if pose!='Basis':keys[pose].value=1
    bpy.context.view_layer.update()
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    coords=np.empty(len(evaluated.data.vertices)*3,np.float32)
    evaluated.data.vertices.foreach_get('co',coords);coords=coords.reshape(-1,3)
    if not np.isfinite(coords).all():raise RuntimeError('Non-finite geometry')
    trees={n:tree(coords,f) for n,f in groups.items()}
    crossings={}
    for left,right in [('Complexion_0','Iris_1'),('Complexion_0','Eyes_3'),
                       ('Face_3','Iris_1'),('Face_3','Eyes_3')]:
        crossings[left+' / '+right]=len(trees[left].overlap(trees[right]))
    report['poses'][pose]=crossings
print('EYE_CLEARANCE',json.dumps(report),flush=True)
if a.execute:
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
