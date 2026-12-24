"""Print the PMX hair collision profile for use by other runtimes."""
import argparse
import importlib.util
import json
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('--pmx',type=Path,required=True)
parser.add_argument('--parser',type=Path,required=True)
args=parser.parse_args()
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.pmx))
rigids=[]
for i,r in enumerate(model.rigids):
    rigids.append({'index':i,'name':r.name,'bone':model.bones[r.bone].name_e if r.bone is not None else None,
        'group':r.collision_group_number,'non_collision_mask':r.collision_group_mask,
        'shape':r.type,'size':list(r.size),'position':list(r.location),'rotation':list(r.rotation),
        'mode':r.mode,'mass':r.mass,'linear_damping':r.velocity_attenuation,
        'angular_damping':r.rotation_attenuation,'friction':r.friction,'bounce':r.bounce})
joints=[]
for j in model.joints:
    if any(i is not None and '髪' in model.rigids[i].name for i in (j.src_rigid,j.dest_rigid)):
        joints.append({'name':j.name,'source':j.src_rigid,'destination':j.dest_rigid,
            'position':list(j.location),'rotation':list(j.rotation),
            'min_location':list(j.minimum_location),'max_location':list(j.maximum_location),
            'min_rotation':list(j.minimum_rotation),'max_rotation':list(j.maximum_rotation),
            'spring_linear':list(j.spring_constant),'spring_angular':list(j.spring_rotation_constant)})
print(json.dumps({'coordinate_system':'PMX X, height, depth; native PMX units',
                  'rigid_shapes':{'0':'sphere','1':'box','2':'capsule'},
                  'rigids':rigids,'hair_joints':joints},indent=2,ensure_ascii=False))
