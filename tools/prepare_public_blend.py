"""Create a copy of a Blender file with packed image paths made relative."""
import argparse
from pathlib import Path
import re
import sys

import bpy

parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
pattern=re.compile(r'([A-Za-z]:[/\\]+Users[/\\]+|/(?:home|Users)/)',re.I)
images=[i for i in bpy.data.images if pattern.search(i.filepath or '')]
unpacked=[i.name for i in images if not i.packed_file]
if unpacked: raise SystemExit(f'Unpacked image paths need review: {unpacked}')
if any(pattern.search(x.filepath) for x in bpy.data.libraries):
    raise SystemExit('External library paths need review')
print('PUBLIC_BLEND_PLAN',{'packed_image_paths':len(images),'output':str(args.output)})
if not args.execute: raise SystemExit(0)
for image in images:
    relative='//textures/'+Path(image.filepath.replace('\\','/')).name
    image.filepath=relative
    for packed in image.packed_files:
        packed.filepath=relative
args.output.parent.mkdir(parents=True,exist_ok=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True,relative_remap=False)
