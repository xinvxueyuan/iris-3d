"""Create a new PMX physics candidate with a selected hair capsule radius.

Use the motion audit to compare the result with the source before packaging.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil

parser = argparse.ArgumentParser()
for name in ('source', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--segment', type=int, choices=(1, 2, 3), required=True)
parser.add_argument('--radius', type=float, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not .5 <= args.radius <= 1.2:
    raise SystemExit('Radius outside supported range')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.source.resolve()))
selected = [r for r in model.rigids if '髪' in r.name and r.name.endswith(str(args.segment))]
if len(selected) != 2 or any(r.type != pmx.Rigid.TYPE_CAPSULE for r in selected):
    raise SystemExit('Expected two hair capsules')
print('HAIR_RADIUS_PLAN', json.dumps([
    {'name': r.name, 'old_radius': r.size[0], 'new_radius': args.radius} for r in selected
], ensure_ascii=False))
if not args.execute:
    raise SystemExit(0)
for rigid in selected:
    rigid.size = (args.radius, *rigid.size[1:])
for texture in model.textures:
    texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
args.output.mkdir(parents=True)
shutil.copytree(args.source.parent / 'tex', args.output / 'tex')
pmx.save(str(args.output / 'Iris-hair-radius.pmx'), model)
