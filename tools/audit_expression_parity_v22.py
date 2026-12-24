"""Compare V22 Core shape-key geometry with its MMD PMX vertex morphs."""
from pathlib import Path
import argparse
import importlib.util
import json
import math
import statistics
import subprocess

root=Path(__file__).resolve().parents[1];workspace=root.parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--blender',default='blender')
parser.add_argument('--mmd-tools',type=Path,default=workspace/'work'/'mmd'/'mmd_tools')
parser.add_argument('--core',type=Path,default=root/'assets'/'V22'/'Core'/'Iris-Production-V22.blend')
parser.add_argument('--pmx',type=Path,default=root/'assets'/'V22'/'MMD'/'standard'/'Iris-V22.pmx')
parser.add_argument('--output',type=Path,default=root/'assets'/'V22'/'Core'/'expression-parity-audit.json')
args=parser.parse_args();core,pmxpath,out=args.core.resolve(),args.pmx.resolve(),args.output.resolve()
worker=out.parent/'_expression_core.py'
worker.write_text(r'''import bpy,json,sys
from pathlib import Path
path=Path(sys.argv[sys.argv.index('--')+1]);out=Path(sys.argv[sys.argv.index('--')+2])
bpy.ops.wm.open_mainfile(filepath=str(path));obj=bpy.data.objects['Module_Face_Expressions'];keys=obj.data.shape_keys.key_blocks;basis=keys['Basis'];result={}
for key in keys:
    if key.name=='Basis':continue
    ds=[(key.data[i].co-basis.data[i].co).length for i in range(len(basis.data))]
    changed=[d for d in ds if d>1e-6]
    result[key.name]={'vertices_changed':len(changed),'max_delta_m':max(changed,default=0.0),'mean_delta_m':sum(changed)/len(changed) if changed else 0.0}
out.write_text(json.dumps(result,indent=2),encoding='utf-8')
''',encoding='utf-8')
core_report=out.parent/'_expression_core.json'
subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1','-P',str(worker),'--',str(core),str(core_report)],cwd=root.parent,check=True)
worker.unlink()
core_keys=json.loads(core_report.read_text(encoding='utf-8'))
module=args.mmd_tools.resolve()/'core'/'pmx'/'__init__.py'
spec=importlib.util.spec_from_file_location('pmx',str(module));pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
model=pmx.load(str(pmxpath));mmd={}
for morph in model.morphs:
    name=morph.name_e.replace(' ','_')
    lens=[math.sqrt(sum(float(c)*float(c) for c in off.offset))*.1 for off in morph.offsets]
    mmd[name]={'vertices_changed':len(morph.offsets),'max_delta_m':max(lens,default=0.0),'mean_delta_m':statistics.fmean(lens) if lens else 0.0}
rows={};missing=[];extra=[]
for name,c in core_keys.items():
    m=mmd.get(name)
    if m is None:missing.append(name);continue
    rows[name]={'core':c,'mmd':m,'vertex_count_equal':c['vertices_changed']==m['vertices_changed'],
        'max_delta_difference_m':abs(c['max_delta_m']-m['max_delta_m']),
        'mean_delta_difference_m':abs(c['mean_delta_m']-m['mean_delta_m'])}
extra=sorted(set(mmd)-set(core_keys))
report={'core':str(core),'pmx':str(pmxpath),'shape_key_count':len(core_keys),
        'morph_count':len(mmd),'name_missing_in_pmx':missing,'name_extra_in_pmx':extra,
        'vertex_count_equal_all':all(x['vertex_count_equal'] for x in rows.values()),
        'max_abs_delta_difference_m':max((x['max_delta_difference_m'] for x in rows.values()),default=0.0),
        'morphs':rows}
out.write_text(json.dumps(report,indent=2),encoding='utf-8')
core_report.unlink();print(json.dumps({k:v for k,v in report.items() if k!='morphs'},indent=2))
