"""Build matching standard and physics PMX files from the baked crown atlas."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil

parser = argparse.ArgumentParser()
for name in ('standard', 'physics', 'parser', 'textures', 'atlas', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not all(p.is_file() for p in (args.standard,args.physics,args.parser,args.atlas)) or not args.textures.is_dir():
    raise SystemExit('Missing input')
if args.output.exists():
    raise SystemExit('Output exists')
if not args.execute:
    print(f'Preview only: create {args.output} from {args.standard}, {args.physics}, {args.atlas}. Pass --execute.')
    raise SystemExit(0)
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
atlas = pmx.load(str(args.standard))
physics = pmx.load(str(args.physics))
if len(atlas.faces) != len(physics.faces):
    raise SystemExit('Face counts differ')
for a,b in zip(atlas.faces, physics.faces):
    for i,j in zip(a,b):
        if max(abs(x-y) for x,y in zip(atlas.vertices[i].co, physics.vertices[j].co)) > 1e-6:
            raise SystemExit('Geometry differs between atlas and physics')
physics.vertices = copy.deepcopy(atlas.vertices)
physics.faces = copy.deepcopy(atlas.faces)
physics.morphs = copy.deepcopy(atlas.morphs)
physics.textures = copy.deepcopy(atlas.textures)
next(m for m in physics.materials if m.name_e == 'Hair_3').texture = next(
    m for m in atlas.materials if m.name_e == 'Hair_3').texture
for model in (atlas, physics):
    for texture in model.textures:
        texture.path = 'tex/' + Path(texture.path.replace('\\', '/')).name
    model.comment_e = 'Iris V28 crown atlas candidate'
args.output.mkdir(parents=True)
for kind, model in (('standard', atlas), ('physics', physics)):
    dest = args.output/kind
    dest.mkdir()
    shutil.copytree(args.textures, dest/'tex')
    shutil.copy2(args.atlas, dest/'tex'/'crown-atlas.png')
    pmx.save(str(dest/'Iris-V28.pmx'), model)
print('V28 PMX', len(atlas.vertices), 'vertices', len(atlas.faces), 'faces')
