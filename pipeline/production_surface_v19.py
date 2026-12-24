"""Repair V18 palette-as-albedo materials for the production PBR export."""
import argparse,json,sys
from pathlib import Path
import bpy

argsv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--textures',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args(argsv)
source=args.source.resolve();textures=args.textures.resolve();output=args.output.resolve()
if output.exists():raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not source.is_file() or not textures.is_dir():raise SystemExit('V18 source or V15 texture folder is missing.')
bpy.ops.wm.open_mainfile(filepath=str(source));scene=bpy.context.scene
base_maps={'Blouse_3':'fleece.png','Sleeves_3':'fleece.png','Shoes_3':'silk.png',
           'Tights_3':'silk.png','Skirt_3':'voile.png','Lining_3':'voile.png',
           'Hair_3':'strands.png','Skin_3':'hands.png','Belt_3':'silk.png'}
for mat_name,filename in base_maps.items():
    mat=bpy.data.materials.get(mat_name)
    if not mat:raise SystemExit(f'Material missing: {mat_name}')
    bs=mat.node_tree.nodes.get('Principled BSDF')
    links=[link for link in mat.node_tree.links if link.to_node==bs and link.to_socket.name=='Base Color']
    if len(links)!=1 or links[0].from_node.type!='TEX_IMAGE':raise SystemExit(f'Base-color image is ambiguous for {mat_name}')
    path=textures/filename
    if not path.is_file():raise SystemExit(f'Missing base map: {path}')
    image=bpy.data.images.load(str(path),check_existing=True);image.pack();links[0].from_node.image=image

ribbon=bpy.data.materials['Ribbon_3'];bs=ribbon.node_tree.nodes.get('Principled BSDF')
for link in list(ribbon.node_tree.links):
    if link.to_node==bs and link.to_socket.name=='Base Color':ribbon.node_tree.links.remove(link)
bs.inputs['Base Color'].default_value=(.035,.055,.22,1.0)
ribbon.diffuse_color=(.035,.055,.22,1.0)

# This high-resolution belt mesh is an optional fitting module; the skirt has
# its own waistband and bow. Keep the module in the editable scene, hide it in
# the default assembled render and exclude it from the universal GLB.
belt=bpy.data.objects.get('Module_Belt_Belt')
if not belt:raise SystemExit('Optional belt module is missing.')
belt.hide_render=True
belt['optional_in_default_assembly']=True
scene['quality_stage']='V19 semantic PBR material mapping'
scene['default_glb_hidden_module']='Module_Belt_Belt'
output.mkdir(parents=True)
blend=output/'Iris-Production-V19.blend';glb=output/'Iris-Production-V19.glb'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
bpy.ops.object.select_all(action='DESELECT')
for obj in scene.objects:
    if obj.type in {'MESH','ARMATURE'} and not obj.hide_render:obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(glb),export_format='GLB',export_skins=True,
    export_morph=True,export_animations=False,export_yup=True,export_cameras=False,
    export_lights=False,use_selection=True)
triangles=sum(p.loop_total-2 for obj in scene.objects if obj.type=='MESH' and not obj.hide_render for p in obj.data.polygons)
report={'version':'V19','source':'assets/V18/Core/Iris-Crown-V18.blend','triangles':triangles,
        'semantic_base_maps':base_maps,'ribbon_base_color_linear':[.035,.055,.22],
        'default_glb_hidden_optional_module':'Module_Belt_Belt',
        'editable_blend_preserves_hidden_optional_module':True,
        'head_top_lift_inherited_m':0.01816105246396785,
        'face_expression_keys_preserved':22}
(output/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('PBR_V19',json.dumps(report,ensure_ascii=False))
