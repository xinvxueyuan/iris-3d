"""Print crown vertex distribution for selecting a visible local sculpt region."""
import argparse
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--blender', default='blender')
parser.add_argument('--source', type=Path, default=root/'assets'/'V20'/'Core'/'Iris-Production-V20.blend')
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
out = args.output.resolve()
worker = out.with_suffix('.py')
worker.write_text(r'''import bpy, json, sys
from mathutils import Vector
o=bpy.data.objects['Module_Hair_Hair.002']; a=bpy.data.objects['Iris']
hg=o.vertex_groups['Head'].index
group_names={g.index:g.name for g in o.vertex_groups}
M=a.matrix_world @ a.pose.bones['Head'].matrix @ a.data.bones['Head'].matrix_local.inverted() @ o.matrix_world
rows=[]; all_rows=[]
for v in o.data.vertices:
    p=M @ v.co
    if p.z>1.16 and abs(p.x)<.2 and .32<p.y<.62:
        weights={g.group:g.weight for g in v.groups}
        all_rows.append((p.x,p.y,p.z,weights))
    if any(g.group==hg and g.weight>=.999 for g in v.groups):
        if p.z>1.16 and abs(p.x)<.2 and .32<p.y<.62:
            rows.append((p.x,p.y,p.z))
rows.sort(key=lambda p:p[2],reverse=True)
all_rows.sort(key=lambda p:p[2],reverse=True)
def q(i):
    v=rows[min(len(rows)-1,int((len(rows)-1)*i))][2]
    return round(v,5)
out={'count':len(rows),'bounds':[[round(min(r[i] for r in rows),5),round(max(r[i] for r in rows),5)] for i in range(3)],
     'z_percentiles':{str(p):q(p/100) for p in (0,1,5,10,25,50,75,90,95,99,100)},
     'top_20_head_weight_1':[[round(c,5) for c in p] for p in rows[:20]],
     'all_vertices_in_region':len(all_rows),
     'all_top_20':[[round(x,5),round(y,5),round(z,5),
                    {group_names[g]:round(w,4) for g,w in weights.items()}]
                   for x,y,z,weights in all_rows[:20]]}
open(sys.argv[sys.argv.index('--')+1],'w').write(json.dumps(out,indent=2))
''', encoding='utf-8')
subprocess.run([args.blender, '-b', str(args.source.resolve()), '--python-exit-code', '1',
                '-P', str(worker), '--', str(out)], cwd=root.parent, check=True)
worker.unlink()
print(out.read_text(encoding='utf-8'))
