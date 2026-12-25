"""Export the hairless Blender candidate as a skinned, morph-capable GLB."""
import argparse
from pathlib import Path
import sys
import bpy

p=argparse.ArgumentParser()
for n in ('source','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or a.output.exists():raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
bpy.ops.object.select_all(action='DESELECT')
selected=[]
for obj in bpy.context.scene.objects:
    if obj.type=='ARMATURE' or (obj.type=='MESH' and not obj.hide_viewport and not obj.hide_render):
        obj.select_set(True);selected.append(obj.name)
if any(n.startswith(('Module_Hair_Hair','Module_Wisps_Hair','Module_Flowers_Flowers',
                     'Module_Ribbons_Ribbon')) for n in selected):
    raise SystemExit('Hair or accessories remain in export')
print('BARE_EXPORT',selected,flush=True)
if a.execute:
    bpy.ops.export_scene.gltf(filepath=str(a.output.resolve()),export_format='GLB',
        use_selection=True,export_skins=True,export_morph=True,export_animations=False,
        export_tangents=True,export_yup=True)
