"""Carry V19 semantic MMD materials into the V20 four-weight release."""
import argparse,importlib.util,json,sys
from pathlib import Path
import bpy
parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--pmx-module',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
source=args.source.resolve();module=args.pmx_module.resolve();output=args.output.resolve()
if output.exists():raise SystemExit(f'Refusing to overwrite existing output: {output}')
spec=importlib.util.spec_from_file_location('pmx',str(module));pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
model=pmx.load(str(source));model.comment='イリス / V20 / 4ウェイト / V19 PBR素材'
model.comment_e='Iris V20 four-weight MMD input, semantic V19 material maps.'
for texture in model.textures:
    name=Path(texture.path.replace('\\','/')).name;texture.path='tex/'+name
output.mkdir(parents=True);target=output/'Iris-V20.pmx';pmx.save(str(target),model)
check=pmx.load(str(target));counts=lambda m:(len(m.vertices),len(m.faces),len(m.bones),len(m.morphs),len(m.materials),len(m.rigids),len(m.joints))
if counts(check)!=counts(model):raise SystemExit('PMX round-trip changed structural counts.')
max_influences=max(len(v.weight.bones) for v in check.vertices)
if max_influences>4:raise SystemExit(f'MMD PMX contains {max_influences} influences.')
report={'version':'V20-MMD','source':'assets/V19/MMD/Iris-V19.pmx','topology_preserved':True,
        'vertices':len(check.vertices),'triangles':len(check.faces),'bones':len(check.bones),
        'morphs':len(check.morphs),'rigids':len(check.rigids),'joints':len(check.joints),
        'max_vertex_influences':max_influences,'textures_relative':True,
        'material_maps':'V19 semantic base maps'}
(output/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('MMD_REBRAND_V20',json.dumps(report,ensure_ascii=False))
