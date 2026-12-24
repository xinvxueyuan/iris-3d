"""Collect reproducible topology, weight, rig, texture and PBR metrics."""
import argparse,json,sys
from pathlib import Path
import bpy

parser=argparse.ArgumentParser();parser.add_argument('--blend',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--version',default='V19');parser.add_argument('--source-label')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
blend=args.blend.resolve();output=args.output.resolve()
bpy.ops.wm.open_mainfile(filepath=str(blend));scene=bpy.context.scene
meshes=[o for o in scene.objects if o.type=='MESH']
total_vertices=total_faces=total_triangles=unweighted=bad_sums=max_influences=over_four=0
pruned_weight_total=0.0;pruned_weight_max=0.0
max_weight_sum_error=0.0;uv={};per_object=[]
for obj in meshes:
    mesh=obj.data;total_vertices+=len(mesh.vertices);total_faces+=len(mesh.polygons)
    tris=sum(p.loop_total-2 for p in mesh.polygons);total_triangles+=tris
    object_unweighted=object_bad=object_max_inf=object_over_four=0
    object_pruned_sum=object_pruned_max=0.0
    for vert in mesh.vertices:
        groups=[g.weight for g in vert.groups]
        if not groups:unweighted+=1;object_unweighted+=1;continue
        max_influences=max(max_influences,len(groups));object_max_inf=max(object_max_inf,len(groups))
        if len(groups)>4:
            over_four+=1;object_over_four+=1
            dropped=sum(sorted(groups,reverse=True)[4:])
            pruned_weight_total+=dropped;pruned_weight_max=max(pruned_weight_max,dropped)
            object_pruned_sum+=dropped;object_pruned_max=max(object_pruned_max,dropped)
        error=abs(sum(groups)-1.0);max_weight_sum_error=max(max_weight_sum_error,error)
        if error>0.001:bad_sums+=1;object_bad+=1
    per_object.append({'name':obj.name,'vertices':len(mesh.vertices),'faces':len(mesh.polygons),
                       'triangles':tris,'unweighted_vertices':object_unweighted,
                       'weight_sum_errors_gt_0_001':object_bad,'max_influences':object_max_inf,
                       'vertices_over_four_influences':object_over_four,
                       'dropped_weight_if_top4_normalized_sum':object_pruned_sum,
                       'max_dropped_weight_if_top4_normalized':object_pruned_max,
                       'uv_layers':[layer.name for layer in mesh.uv_layers],
                       'shape_keys':max(0,len(mesh.shape_keys.key_blocks)-1) if mesh.shape_keys else 0,
                       'hide_render':obj.hide_render})
arm=bpy.data.objects.get('Iris')
if not arm or arm.type!='ARMATURE':raise SystemExit('Iris armature missing')
bones=list(arm.data.bones);deform=[b for b in bones if b.use_deform]
zero_length=[b.name for b in bones if b.length<1e-6]
neck=arm.data.bones.get('Neck')
head=arm.data.bones.get('Head')
materials=[];images={}
for mat in bpy.data.materials:
    bs=mat.node_tree.nodes.get('Principled BSDF') if mat.use_nodes else None
    if not bs:continue
    connected={}
    for target in ('Base Color','Roughness','Metallic','Normal'):
        links=[l for l in mat.node_tree.links if l.to_node==bs and l.to_socket.name==target]
        connected[target]=links[0].from_node.name if links else None
    for node in mat.node_tree.nodes:
        if node.type=='TEX_IMAGE' and node.image:
            image=node.image
            images[image.name]={'size':list(image.size),'channels':image.channels,
                                'packed':bool(image.packed_file),'colorspace':image.colorspace_settings.name}
    materials.append({'name':mat.name,'roughness':float(bs.inputs['Roughness'].default_value),
                      'metallic':float(bs.inputs['Metallic'].default_value),
                      'base_color_link':connected['Base Color'],'normal_link':connected['Normal']})
output.parent.mkdir(parents=True,exist_ok=True)
report={'version':args.version,'source':args.source_label or blend.name,
        'topology':{'mesh_objects':len(meshes),'vertices':total_vertices,'faces':total_faces,'triangles':total_triangles},
        'per_object':per_object,
        'weights':{'vertices':total_vertices,'unweighted_vertices':unweighted,
                   'weight_sum_errors_gt_0_001':bad_sums,'max_influences':max_influences,
                   'vertices_over_four_influences':over_four,'maximum_weight_sum_error':max_weight_sum_error},
        'top4_pruning':{'dropped_weight_total_over_affected_vertices':pruned_weight_total,
                        'max_dropped_weight_per_vertex':pruned_weight_max,
                        'mean_dropped_weight_per_affected_vertex':pruned_weight_total/over_four if over_four else 0.0},
        'skeleton':{'bones':len(bones),'deform_bones':len(deform),'zero_length_bones':zero_length,
                    'neck_length_m':neck.length if neck else None,'head_length_m':head.length if head else None},
        'shape_keys':{'objects':{o.name:len(o.data.shape_keys.key_blocks)-1 for o in meshes if o.data.shape_keys},
                      'face_key_count':len(bpy.data.objects['Module_Face_Expressions'].data.shape_keys.key_blocks)-1},
        'materials':{'count':len(materials),'records':materials,'textures':images},
        'assembly':{'optional_belt_hidden_in_render':bpy.data.objects['Module_Belt_Belt'].hide_render,
                    'default_camera':scene.camera.name if scene.camera else None}}
output.write_text(json.dumps(report,indent=2),encoding='utf-8')
print('V19_QUALITY_AUDIT',json.dumps({'topology':report['topology'],'weights':report['weights'],
      'skeleton':report['skeleton'],'face_key_count':report['shape_keys']['face_key_count'],
      'materials':len(materials),'textures':len(images)},ensure_ascii=False))
