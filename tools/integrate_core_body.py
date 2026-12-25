"""Save a new Blender project containing the independent body module."""
import argparse
import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from body_mesh import create_body

parser = argparse.ArgumentParser()
for name in ('source','body','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
parser.add_argument('--replace-neck',action='store_true')
parser.add_argument('--version',default='V40')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.body.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
obj = create_body(args.body)
if args.replace_neck:
    old = bpy.data.objects['Module_Body_Skin']
    old.hide_render = True; old.hide_viewport = True
    old['archived_replaced_by'] = obj.name
report = {'vertices':len(obj.data.vertices),'polygons':len(obj.data.polygons),
          'uv_layers':[layer.name for layer in obj.data.uv_layers],
          'vertex_groups':len(obj.vertex_groups),'module':obj.name,
          'neck_replaced':args.replace_neck,
          'limitations':'An inferred body surface. Wrist boundaries overlap existing hand modules.'}
print('CORE_BODY_INTEGRATION',json.dumps(report),flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str((args.output/f'Iris-Production-{args.version}.blend').resolve()),compress=True)
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
