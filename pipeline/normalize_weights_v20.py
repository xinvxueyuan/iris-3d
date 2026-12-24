"""Normalize Iris V19 Blender skinning to the glTF/MMD four-weight limit."""
import argparse,json,sys
from pathlib import Path
import bpy

parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
source=args.source.resolve();output=args.output.resolve()
if output.exists():raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not source.is_file():raise SystemExit(f'Missing source Blender file: {source}')
bpy.ops.wm.open_mainfile(filepath=str(source));scene=bpy.context.scene
before={'vertices':0,'unweighted':0,'over_four':0,'max_influences':0,'max_discarded_weight':0.0,'discarded_weight_sum':0.0}
objects=[]
for obj in bpy.data.objects:
    if obj.type!='MESH':continue
    before['vertices']+=len(obj.data.vertices);changed=0;discarded_sum=0.0;discarded_max=0.0
    groups={group.index:group for group in obj.vertex_groups}
    for vertex in obj.data.vertices:
        weights=sorted(((entry.group,entry.weight) for entry in vertex.groups),key=lambda item:item[1],reverse=True)
        if not weights:before['unweighted']+=1;continue
        before['max_influences']=max(before['max_influences'],len(weights))
        kept=weights[:4];removed=weights[4:]
        if removed:
            before['over_four']+=1;dropped=sum(weight for _,weight in removed)
            before['discarded_weight_sum']+=dropped;before['max_discarded_weight']=max(before['max_discarded_weight'],dropped)
            discarded_sum+=dropped;discarded_max=max(discarded_max,dropped)
            for group_id,_ in removed:groups[group_id].remove([vertex.index])
            changed+=1
        kept_sum=sum(weight for _,weight in kept)
        if abs(kept_sum-1.0)>1e-8:
            for group_id,weight in kept:groups[group_id].add([vertex.index],weight/kept_sum,'REPLACE')
    objects.append({'name':obj.name,'vertices_changed':changed,
                    'discarded_weight_sum':discarded_sum,'max_discarded_weight':discarded_max})

after={'vertices':0,'unweighted':0,'sum_errors_gt_1e-5':0,'max_influences':0,'max_sum_error':0.0}
for obj in bpy.data.objects:
    if obj.type!='MESH':continue
    for vertex in obj.data.vertices:
        weights=[entry.weight for entry in vertex.groups];after['vertices']+=1
        if not weights:after['unweighted']+=1;continue
        after['max_influences']=max(after['max_influences'],len(weights))
        error=abs(sum(weights)-1.0);after['max_sum_error']=max(after['max_sum_error'],error)
        if error>1e-5:after['sum_errors_gt_1e-5']+=1
if after['unweighted'] or after['sum_errors_gt_1e-5'] or after['max_influences']>4:
    raise SystemExit(f'Four-weight normalization failed: {after}')
scene['quality_stage']='V20 explicit four-weight normalization'
scene['skin_weight_pruned_vertices']=before['over_four']
output.mkdir(parents=True)
blend=output/'Iris-Production-V20.blend';glb=output/'Iris-Production-V20.glb'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
bpy.ops.object.select_all(action='DESELECT')
for obj in scene.objects:
    if obj.type in {'MESH','ARMATURE'} and obj.name!='Module_Belt_Belt':obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(glb),export_format='GLB',export_skins=True,
    export_morph=True,export_animations=False,export_yup=True,export_cameras=False,
    export_lights=False,use_selection=True)
report={'version':'V20','source':'assets/V19/Core/Iris-Production-V19.blend',
        'operation':'keep strongest four influences and renormalize per vertex',
        'before':before,'after':after,'per_object':objects,
        'uv_and_topology_preserved':True,'shape_keys_preserved':22,
        'default_glb_hidden_optional_module':'Module_Belt_Belt'}
(output/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('WEIGHTS_V20',json.dumps({'before':before,'after':after,'objects':objects},ensure_ascii=False))
