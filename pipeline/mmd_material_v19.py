"""Map the V18 PMX palette materials to the corresponding V15 PBR maps."""
import argparse,importlib.util,json,sys
from pathlib import Path
import bpy

args=argparse.ArgumentParser();args.add_argument('--source',type=Path,required=True);args.add_argument('--pmx-module',type=Path,required=True);args.add_argument('--output',type=Path,required=True);cli=args.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
source=cli.source.resolve();module=cli.pmx_module.resolve();out=cli.output.resolve()
if out.exists():raise SystemExit(f'Refusing to overwrite existing output: {out}')
if not source.is_file() or not module.is_file():raise SystemExit('PMX input or MMD Tools parser is missing.')
spec=importlib.util.spec_from_file_location('pmx',str(module));pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
model=pmx.load(str(source))
model.comment='イリス / V19 / PBR 素材マップ調整 / 動作候補'
model.comment_e='Iris V19 semantic PBR material maps; V18 crown geometry and physics retained.'
texture_names=[]
for texture in model.textures:
    filename=Path(texture.path.replace('\\','/')).name
    if not (source.parent/'tex'/filename).is_file():raise SystemExit(f'MMD texture missing: {filename}')
    texture.path='tex/'+filename
    texture_names.append(filename)
texture_index={Path(t.path.replace('\\','/')).name:i for i,t in enumerate(model.textures)}
mapping={'Blouse_3':'fleece.png','Sleeves_3':'fleece.png','Skirt_3':'voile.png',
         'Lining_3':'voile.png','Hair_3':'strands.png','Skin_3':'hands.png',
         'Shoes_3':'silk.png','Tights_3':'silk.png','Belt_3':'silk.png'}
for material in model.materials:
    filename=mapping.get(material.name_e)
    if filename:
        if filename not in texture_index:raise SystemExit(f'PMX is missing semantic texture {filename}')
        material.texture=texture_index[filename]
out.mkdir(parents=True)
target=out/'Iris-V19.pmx';pmx.save(str(target),model)
roundtrip=pmx.load(str(target))
counts=lambda m:(len(m.vertices),len(m.faces),len(m.bones),len(m.morphs),len(m.materials),len(m.rigids),len(m.joints))
if counts(roundtrip)!=counts(model):raise SystemExit('PMX round-trip changed structure.')
report={'version':'V19-MMD','source':'assets/V18/MMD/Iris-V18.pmx','material_maps':mapping,
        'ribbon_color_source':'swatches.png UV palette retained','topology_preserved':True,
        'roundtrip_counts_preserved':True,'vertices':len(model.vertices),
        'triangles':len(model.faces),'bones':len(model.bones),'morphs':len(model.morphs),
        'rigids':len(model.rigids),'joints':len(model.joints),
        'textures_relative':True,'texture_files':texture_names}
(out/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('MMD_MATERIAL_V19',json.dumps(report,ensure_ascii=False))
