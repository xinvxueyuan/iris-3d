"""Remove unused vertices, textures and hair physics from a hairless PMX."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil

p=argparse.ArgumentParser()
for n in ('source','parser','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not a.source.is_file() or not a.parser.is_file() or a.output.exists():raise SystemExit('Invalid paths')
spec=importlib.util.spec_from_file_location('pmx',str(a.parser.resolve()))
pmx=importlib.util.module_from_spec(spec);spec.loader.exec_module(pmx)
m=pmx.load(str(a.source.resolve()))
used=sorted({i for f in m.faces for i in f}); vi={old:new for new,old in enumerate(used)}
m.vertices=[m.vertices[i] for i in used];m.faces=[tuple(vi[i] for i in f) for f in m.faces]
for morph in m.morphs:
    if isinstance(morph,pmx.VertexMorph):
        morph.offsets=[v for v in morph.offsets if v.index in vi]
        for v in morph.offsets:v.index=vi[v.index]
hair=[i for i,r in enumerate(m.rigids) if '髪' in r.name or 'hair' in r.name_e.lower()]
ri={old:new for new,old in enumerate(i for i in range(len(m.rigids)) if i not in hair)}
m.rigids=[r for i,r in enumerate(m.rigids) if i in ri]
m.joints=[j for j in m.joints if j.src_rigid in ri and j.dest_rigid in ri]
for j in m.joints:j.src_rigid=ri[j.src_rigid];j.dest_rigid=ri[j.dest_rigid]
textures=set()
for mat in m.materials:
    textures.update(i for i in (mat.texture,mat.sphere_texture) if i>=0)
    if not mat.is_shared_toon_texture and mat.toon_texture>=0:textures.add(mat.toon_texture)
ti={old:new for new,old in enumerate(sorted(textures))}
m.textures=[m.textures[i] for i in sorted(textures)]
for tex in m.textures:
    tex.path='tex/'+Path(tex.path.replace('\\','/')).name
for mat in m.materials:
    if mat.texture>=0:mat.texture=ti[mat.texture]
    if mat.sphere_texture>=0:mat.sphere_texture=ti[mat.sphere_texture]
    if not mat.is_shared_toon_texture and mat.toon_texture>=0:mat.toon_texture=ti[mat.toon_texture]
report={'vertices':len(m.vertices),'faces':len(m.faces),'hair_rigids_removed':len(hair),
        'rigids':len(m.rigids),'joints':len(m.joints),'textures':len(m.textures),'morphs':len(m.morphs)}
print('BARE_PMX_CLEAN',json.dumps(report))
if a.execute:
    a.output.mkdir(parents=True)
    for tex in m.textures:
        rel=Path(tex.path.replace('\\','/'))
        if rel.is_absolute() or '..' in rel.parts:raise RuntimeError('Unsafe texture path')
        dest=a.output/rel;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(a.source.parent/rel,dest)
    pmx.save(str(a.output/a.source.name),m)
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
