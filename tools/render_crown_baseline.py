"""Render the V20 head from the exact orthographic camera used for V21 review."""
from pathlib import Path
import argparse
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--blender', default='blender')
parser.add_argument('--source', type=Path, default=root/'assets'/'V20'/'Core'/'Iris-Production-V20.blend')
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=True)
worker = out/'_render_baseline.py'
worker.write_text(r'''import bpy, sys
from pathlib import Path
from mathutils import Vector
out=Path(sys.argv[sys.argv.index('--')+1])
scene=bpy.context.scene
scene.render.resolution_x=scene.render.resolution_y=800
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
cam=bpy.data.objects['Camera']; cam.data.type='ORTHO'; cam.data.ortho_scale=1.09
for c in bpy.data.collections:
    if c.name.startswith('Module_'):
        c.hide_render=c.name not in {'Module_Face','Module_Hair','Module_Wisps','Module_Flowers'}
target=Vector((0,0,1.18))
cam.location=(0,-4.0,1.50)
cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
scene.camera=cam
scene.render.filepath=str(out/'head-front-v20.png')
bpy.ops.render.render(write_still=True)
''', encoding='utf-8')
subprocess.run([args.blender, '-b', str(args.source.resolve()), '--python-exit-code', '1',
                '-P', str(worker), '--', str(out)], cwd=root.parent, check=True)
worker.unlink()
print(out/'head-front-v20.png')
