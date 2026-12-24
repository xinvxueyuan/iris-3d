from pathlib import Path
import bpy,json
root=Path('outputs/Iris-V13/Core').resolve()
bpy.ops.wm.open_mainfile(filepath=str(root/'Iris-HighDetail.blend'))
keep={'Module_Body','Module_Hands','Module_Tights','Module_Face'}
for o in bpy.context.scene.objects:
 if o.type=='MESH':
  role=o.name.split('_')[1] if o.name.startswith('Module_') else ''
  o.hide_viewport=not o.name.startswith(tuple(x+'_' for x in keep))
  o.hide_render=o.hide_viewport
face=bpy.data.objects['Module_Face_Expressions']
if not face.modifiers.get('V13_FaceDetail'):
 m=face.modifiers.new('V13_FaceDetail','SUBSURF');m.levels=2;m.render_levels=2;m.subdivision_type='CATMULL_CLARK'
deps=bpy.context.evaluated_depsgraph_get();total=0;objs=[]
for o in bpy.context.scene.objects:
 if o.type!='MESH' or o.hide_viewport:continue
 ev=o.evaluated_get(deps);ev.data.calc_loop_triangles();total+=len(ev.data.loop_triangles);objs.append(o.name)
bpy.ops.wm.save_as_mainfile(filepath=str(root/'Iris-CoreBody-HighDetail.blend'),compress=True)
bpy.ops.export_scene.gltf(filepath=str(root/'Iris-CoreBody-HighDetail.glb'),export_format='GLB',export_skins=True,export_morph=True,export_animations=False,export_yup=True,export_cameras=False,export_lights=False)
(root/'core_body_stats.json').write_text(json.dumps({'triangles':total,'floor':300000,'objects':objs},indent=2),encoding='utf8')
print(total,objs)
