import bpy
p='outputs/Iris-V15/Iris-Production.blend'
bpy.ops.wm.open_mainfile(filepath=p)
for name in ['Module_Face_Expressions','Module_Sleeves_Sleeves.001']:
 o=bpy.data.objects[name];bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.context.view_layer.objects.active=o
 bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
 bpy.ops.uv.smart_project(angle_limit=1.1519,island_margin=.006,area_weight=.5)
 bpy.ops.object.mode_set(mode='OBJECT')
 if o.data.uv_layers.get('UV_PBR'):o.data.uv_layers.remove(o.data.uv_layers.get('UV_PBR'))
 base=o.data.uv_layers.active;uv=o.data.uv_layers.new(name='UV_PBR')
 for a,b in zip(uv.data,base.data):a.uv=b.uv
bpy.ops.wm.save_as_mainfile(filepath=p,compress=True)
bpy.ops.export_scene.gltf(filepath='outputs/Iris-V15/Iris-Production.glb',export_format='GLB',export_skins=True,export_morph=True,export_animations=False,export_yup=True,export_cameras=False,export_lights=False)
