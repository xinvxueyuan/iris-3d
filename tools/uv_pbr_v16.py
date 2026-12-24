from pathlib import Path
import bpy,json,os
bpy.ops.wm.open_mainfile(filepath=os.path.abspath('outputs/Iris-V14/Core/Iris-UltraDetail.blend'))
scene=bpy.context.scene
for o in scene.objects:
 if o.type=='MESH':
  o.hide_viewport=False
  o.hide_render=False
textures=Path('outputs/Iris-V15/Textures').resolve()
# Modules with collapsed or color-swatch-only UVs receive a real projection.
unwrap_prefix=('Module_Body','Module_Tights','Module_Belt','Module_Ruffle','Module_Hoodie','Module_Shoes','Module_Flowers','Module_Lining')
for o in scene.objects:
 if o.type!='MESH' or not o.name.startswith(unwrap_prefix):continue
 bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.context.view_layer.objects.active=o
 bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
 bpy.ops.uv.smart_project(angle_limit=1.1519,island_margin=.008,area_weight=0.4)
 bpy.ops.object.mode_set(mode='OBJECT')
 # Duplicate the resolved UV as the explicit production UV set.
 if o.data.uv_layers:
  base=o.data.uv_layers.active
  if o.data.uv_layers.get('UV_PBR'):o.data.uv_layers.remove(o.data.uv_layers['UV_PBR'])
  cp=o.data.uv_layers.new(name='UV_PBR')
  for a,b in zip(cp.data,base.data):a.uv=b.uv
# Upgrade textures and PBR channels.
rough={'Complexion':.48,'Skin':.46,'Iris':.22,'Hair':.38,'Blouse':.62,'Sleeves':.66,'Skirt':.58,'Shoes':.42,'Ribbon':.36,'Flowers':.50,'Tights':.72}
normal_map={'Sleeves':'normal_fleece.png','Blouse':'normal_fleece.png','Skirt':'normal_voile.png','Hair':'normal_strands.png','Skin':'normal_hands.png','Iris':'normal_hands.png'}
for mat in bpy.data.materials:
 if not mat.use_nodes:continue
 bs=mat.node_tree.nodes.get('Principled BSDF')
 if not bs:continue
 tag=mat.name.split('_')[0]
 bs.inputs['Roughness'].default_value=rough.get(tag,.62)
 bs.inputs['Metallic'].default_value=.0
 if 'Specular IOR Level' in bs.inputs:bs.inputs['Specular IOR Level'].default_value=.28 if tag not in ('Hair','Iris') else .38
 if 'Coat Weight' in bs.inputs:bs.inputs['Coat Weight'].default_value=.12 if tag in ('Hair','Shoes','Iris') else .04
 if tag in ('Complexion','Skin') and 'Subsurface Weight' in bs:bs.inputs['Subsurface Weight'].default_value=.035
 for node in mat.node_tree.nodes:
  if node.type=='TEX_IMAGE' and node.image:
   p=textures/node.image.name
   if p.exists():
    img=bpy.data.images.load(str(p),check_existing=True);img.pack();node.image=img
 nm=normal_map.get(tag)
 if nm and (textures/nm).exists():
  img=bpy.data.images.load(str(textures/nm),check_existing=True);img.pack()
  tex=mat.node_tree.nodes.new('ShaderNodeTexImage');tex.image=img;tex.name='NormalMap'
  normal=mat.node_tree.nodes.new('ShaderNodeNormalMap');normal.inputs['Strength'].default_value=.26 if tag=='Hair' else .14
  mat.node_tree.links.new(tex.outputs['Color'],normal.inputs['Color'])
  mat.node_tree.links.new(normal.outputs['Normal'],bs.inputs['Normal'])
bpy.context.preferences.filepaths.save_version=0
out=Path('outputs/Iris-V15')
out.mkdir(exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out/'Iris-Production.blend'),compress=True)
bpy.ops.export_scene.gltf(filepath=str(out/'Iris-Production.glb'),export_format='GLB',export_skins=True,export_morph=True,export_animations=False,export_yup=True,export_cameras=False,export_lights=False)
# UV and material audit
report={'objects':[],'materials':[]}
for o in scene.objects:
 if o.type!='MESH':continue
 uv=o.data.uv_layers.get('UV_PBR') or o.data.uv_layers.active
 area=0;zero=0
 for p in o.data.polygons:
  pts=[uv.data[i].uv for i in p.loop_indices]
  a=sum(pts[i].x*pts[(i+1)%len(pts)].y-pts[(i+1)%len(pts)].x*pts[i].y for i in range(len(pts)))/2
  area+=abs(a)
  if abs(a)<1e-10:zero+=1
 report['objects'].append({'name':o.name,'triangles':len(o.data.loop_triangles),'uv_area':area,'zero_uv_faces':zero,'uv_layers':len(o.data.uv_layers)})
for m in bpy.data.materials:
 report['materials'].append({'name':m.name,'roughness':m.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value if m.node_tree.nodes.get('Principled BSDF') else None,'normal':any(n.name=='NormalMap' for n in m.node_tree.nodes)})
Path('outputs/Iris-V15-uv-pbr.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print('UV/PBR',sum(x['zero_uv_faces'] for x in report['objects']),len(report['materials']))
