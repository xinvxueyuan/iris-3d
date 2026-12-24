"""Create synchronized body, outfit and accessory PMX modules from a standard model."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil

parser = argparse.ArgumentParser()
for name in ('source','parser','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args = parser.parse_args()
if not args.source.is_file() or not args.parser.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
spec = importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
source = pmx.load(str(args.source.resolve()))
if source.rigids or source.joints:
    raise SystemExit('Use the standard model without physics for synchronized modules')
groups = {
    'body': {'Complexion_0','Skin_3','Face_3','Iris_1','Mouth_3','Eyes_3','Skin_8','Iris_Body_Skin'},
    'outfit': {'Shoes_3','Blouse_3','Skirt_6','Skirt_3','Belt_3','Sleeves_5','Sleeves_3','Tights_3','Lining_3'},
    'accessories': {'Ribbon_3','Hair_3','Hair_2','Flowers_3','Hair_4','Hair_7'}}
actual = {m.name_e for m in source.materials}
if set.union(*groups.values()) != actual or sum(map(len,groups.values())) != len(actual):
    raise SystemExit('Material partition does not cover the model exactly')
plans = {}
for kind,names in groups.items():
    selected = []; offset = 0
    for material in source.materials:
        count = material.vertex_count//3
        if material.name_e in names:
            selected.append((material,source.faces[offset:offset+count]))
        offset += count
    ids = []; remap = {}; faces = []
    for material,triangles in selected:
        for face in triangles:
            result = []
            for old in face:
                if old not in remap: remap[old] = len(ids); ids.append(old)
                result.append(remap[old])
            faces.append(tuple(result))
    plans[kind] = (selected,ids,remap,faces)
report = {k:{'vertices':len(v[1]),'triangles':len(v[3]),'materials':len(v[0])} for k,v in plans.items()}
print('PMX_MODULES',json.dumps(report))
if not args.execute: raise SystemExit(0)
args.output.mkdir(parents=True)
for kind,(selected,ids,remap,faces) in plans.items():
    model = copy.deepcopy(source); dest = args.output/kind; dest.mkdir()
    shutil.copytree(args.source.parent/'tex',dest/'tex')
    model.vertices = [copy.deepcopy(source.vertices[i]) for i in ids]
    model.faces = faces; model.materials = [copy.deepcopy(m) for m,_ in selected]
    for morph in model.morphs:
        if not isinstance(morph,pmx.VertexMorph): raise SystemExit('Unexpected morph type')
        morph.offsets = [item for item in morph.offsets if item.index in remap]
        for item in morph.offsets: item.index = remap[item.index]
    model.name = 'Iris '+kind; model.name_e = 'Iris '+kind
    pmx.save(str(dest/f'Iris-{kind}-V40.pmx'),model)
(args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
