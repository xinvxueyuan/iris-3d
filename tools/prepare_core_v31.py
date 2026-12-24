"""Save the unchanged V30 Core with the corrected V31 UV audit context."""
import argparse
import json
from pathlib import Path
import sys
import bpy

parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
parser.add_argument('--glb',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--version',default='V31')
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.glb.is_file() or args.output.exists():
    raise SystemExit('Missing input or output exists')
if not args.execute:
    print(f'Preview only: copy Core from {args.source} into {args.output}. Pass --execute.')
    raise SystemExit(0)
import shutil
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
args.output.mkdir(parents=True)
bpy.context.preferences.filepaths.save_version=0
bpy.context.scene['quality_stage']=args.version+' candidate'
bpy.ops.wm.save_as_mainfile(filepath=str((args.output/f'Iris-Production-{args.version}.blend').resolve()),compress=True)
# The GLB geometry, materials and UVs are identical to V30.
shutil.copy2(args.glb,args.output/f'Iris-Production-{args.version}.glb')
(args.output/'quality-report.json').write_text(json.dumps(
    {'source':str(args.source),'geometry_changed':False,'display_uv_changed':False,
     'bake_uv_changed':False,'operation':'copy unchanged Core geometry and UVs'},indent=2),encoding='utf-8')
