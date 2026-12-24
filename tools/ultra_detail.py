from pathlib import Path
import bpy,json
root=Path('outputs/Iris-V14/Core').resolve();root.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(Path('outputs/Iris-V13/Core/Iris-HighDetail.blend').resolve()))
scene=bpy.context.scene
for c in scene.collection.children:
 if c.name.startswith('Module_'):c.hide_viewport=False;c.hide_render=False
for o in list(scene.objects):
 if o.type!='MESH':continue
 if o.data.shape_keys is None:
  bpy.context.view_layer.objects.active=o;o.select_set(True)
  m=o.modifiers.new('V14_UltraDetail','SUBSURF');m.subdivision_type='CATMULL_CLARK';m.levels=1;m.render_levels=1
  bpy.ops.object.modifier_apply(modifier=m.name);o.select_set(False)
 else:
  m=o.modifiers.get('V14_FaceDetail') or o.modifiers.new('V14_FaceDetail','SUBSURF')
  m.subdivision_type='CATMULL_CLARK';m.levels=3;m.render_levels=3
deps=bpy.context.evaluated_depsgraph_get();total=0;per=[]
for o in scene.objects:
 if o.type!='MESH':continue
 ev=o.evaluated_get(deps);ev.data.calc_loop_triangles();n=len(ev.data.loop_triangles);total+=n;per.append((o.name,n))
assert total>=5000000,total
rig=bpy.data.objects['Iris'];rig['quality_stage']='V14 ultra detail';rig['triangle_floor']=5000000;rig['triangle_count']=total
scene['quality_stage']='V14 ultra detail';scene['triangle_floor']=5000000;scene['triangle_count']=total
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(root/'Iris-UltraDetail.blend'),compress=True)
bpy.ops.export_scene.gltf(filepath=str(root/'Iris-UltraDetail.glb'),export_format='GLB',export_skins=True,export_morph=True,export_animations=False,export_yup=True,export_cameras=False,export_lights=False)
(root/'ultra_stats.json').write_text(json.dumps({'stage':'V14','triangles':total,'floor':5000000,'objects':sorted(per,key=lambda x:-x[1])},indent=2),encoding='utf8')
(root/'README.txt').write_text('Iris V14 Ultra Detail\n\nSecond detail stage. Applied subdivision and evaluated geometry exceed the 5,000,000 triangle floor. This is a high-resolution sculpt and rendering asset. Use V13 CoreRig for animation setup and V12 modular assets for routine assembly.\n',encoding='utf8')
print('ULTRA TRIANGLES',total);print(sorted(per,key=lambda x:-x[1])[:12])
