"""Create a new PMX candidate with scaled terminal hair joint angular limits."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil

parser = argparse.ArgumentParser()
for name in ('source', 'parser', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--scale', type=float, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not .5 <= args.scale <= 1.:
    raise SystemExit('Scale outside supported range')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.source.resolve()))
selected = [j for j in model.joints if j.dest_rigid is not None
            and '髪' in model.rigids[j.dest_rigid].name
            and model.rigids[j.dest_rigid].name.endswith('3')]
if len(selected) != 2:
    raise SystemExit('Expected two terminal hair joints')
print('HAIR_JOINT_PLAN', json.dumps({'joints': [j.name for j in selected], 'scale': args.scale},
                                    ensure_ascii=False))
if not args.execute:
    raise SystemExit(0)
for joint in selected:
    joint.minimum_rotation = [v * args.scale for v in joint.minimum_rotation]
    joint.maximum_rotation = [v * args.scale for v in joint.maximum_rotation]
for texture in model.textures:
    texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
args.output.mkdir(parents=True)
shutil.copytree(args.source.parent / 'tex', args.output / 'tex')
pmx.save(str(args.output / 'Iris-hair-joints.pmx'), model)
