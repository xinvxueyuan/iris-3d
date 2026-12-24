"""Verify that synchronized PMX modules partition the source without changes."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path

parser = argparse.ArgumentParser()
for name in ('source','modules','parser'):
    parser.add_argument('--'+name,type=Path,required=True)
args = parser.parse_args()
if not args.source.is_file() or not args.parser.is_file() or not args.modules.is_dir():
    raise SystemExit('Missing input')
spec = importlib.util.spec_from_file_location('pmx',str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
source = pmx.load(str(args.source.resolve()))
def encoded(value): return json.dumps(value,default=vars,sort_keys=True,separators=(',',':'))
offset = 0; material_faces = {}
for mat in source.materials:
    count = mat.vertex_count//3; material_faces[mat.name_e] = source.faces[offset:offset+count]; offset += count
seen = set(); results = {}; errors = 0
for kind in ('body','outfit','accessories'):
    model = pmx.load(str((args.modules/kind/f'Iris-{kind}-V40.pmx').resolve()))
    names = [m.name_e for m in model.materials]
    if seen.intersection(names): raise SystemExit('Material appears in multiple modules')
    seen.update(names); ids = []; remap = {}; expected_faces = []
    for name in names:
        for face in material_faces[name]:
            mapped = []
            for old in face:
                if old not in remap: remap[old] = len(ids); ids.append(old)
                mapped.append(remap[old])
            expected_faces.append(tuple(mapped))
    vertex_errors = sum(encoded(source.vertices[i])!=encoded(v) for i,v in zip(ids,model.vertices))
    face_errors = int(model.faces != expected_faces)
    section_errors = int(encoded(source.bones)!=encoded(model.bones) or encoded(source.display)!=encoded(model.display))
    morph_errors = 0
    for old,new in zip(source.morphs,model.morphs):
        expected = copy.deepcopy(old)
        expected.offsets = [x for x in expected.offsets if x.index in remap]
        for item in expected.offsets: item.index = remap[item.index]
        morph_errors += encoded(expected)!=encoded(new)
    count_errors = int(len(ids)!=len(model.vertices) or len(expected_faces)!=len(model.faces)
                       or len(source.morphs)!=len(model.morphs))
    total = vertex_errors+face_errors+section_errors+morph_errors+count_errors; errors += total
    results[kind] = {'vertices':len(ids),'triangles':len(expected_faces),'errors':total}
if seen != set(material_faces): errors += 1
print('PMX_MODULE_AUDIT',json.dumps({'modules':results,'errors':errors}))
if errors: raise SystemExit(1)
