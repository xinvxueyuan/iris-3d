"""Open hair collisions with torso, skirt and thighs in a new PMX candidate."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil

parser=argparse.ArgumentParser()
for name in ('source','parser','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
parser.add_argument('--radius',type=float,help='Optional hair capsule radius in PMX units')
parser.add_argument('--length',type=float,help='Optional hair capsule cylinder length in PMX units')
args=parser.parse_args()
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output exists')
spec=importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model=pmx.load(str(args.source))
changes=[]
for rigid in model.rigids:
    old=rigid.collision_group_mask
    if '髪' in rigid.name:
        rigid.collision_group_mask &= ~((1<<0)|(1<<2)|(1<<3)) & 0xffff
        if args.radius is not None or args.length is not None:
            size=list(rigid.size)
            if args.radius is not None: size[0]=args.radius
            if args.length is not None: size[1]=args.length
            rigid.size=size
    elif 'スカート' in rigid.name or '太腿' in rigid.name or rigid.name in ('腰','胸'):
        rigid.collision_group_mask &= ~(1<<1) & 0xffff
    if old!=rigid.collision_group_mask:
        changes.append({'body':rigid.name,'old':hex(old),'new':hex(rigid.collision_group_mask)})
print('HAIR_COLLISION_PLAN',json.dumps({'masks':changes,'hair_radius':args.radius,
                                        'hair_length':args.length},ensure_ascii=False))
if not args.execute: raise SystemExit(0)
for tex in model.textures:
    tex.path='tex/'+Path(tex.path.replace('\\','/')).name
model.comment_e='Iris hair collision candidate'
args.output.mkdir(parents=True)
shutil.copytree(args.source.parent/'tex',args.output/'tex')
pmx.save(str(args.output/'Iris-hair-physics.pmx'),model)
(args.output/'collision-plan.json').write_text(json.dumps(changes,indent=2,ensure_ascii=False),encoding='utf-8')
