import bpy
from pathlib import Path
p=Path('outputs/Iris-V15/Iris-Production.blend')
bpy.ops.wm.open_mainfile(filepath=str(p))
for o in bpy.context.scene.objects:
 if o.type!='MESH' or not o.data.uv_layers:continue
 try:o.data.calc_tangents(uvmap=o.data.uv_layers.active.name)
 except RuntimeError as e:print('TANGENT',o.name,e)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(p),compress=True)
bpy.ops.export_scene.gltf(filepath=str(p.with_suffix('.glb')),export_format='GLB',export_skins=True,export_morph=True,export_animations=False,export_yup=True,export_cameras=False,export_lights=False)
