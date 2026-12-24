import bpy,json,math,os
from pathlib import Path
from collections import Counter
from mathutils import Vector
p=Path('outputs/Iris-V15/Iris-Production.blend')
bpy.ops.wm.open_mainfile(filepath=str(p))
scene=bpy.context.scene
out={'objects':[],'materials':[],'images':[],'bones':0,'weights':{'zero':0,'bad':0,'max_influences':0}}
for img in bpy.data.images:
 out['images'].append({'name':img.name,'size':list(img.size),'channels':img.channels,'packed':bool(img.packed_file)})
for m in bpy.data.materials:
 out['materials'].append({'name':m.name,'nodes':len(m.node_tree.nodes) if m.use_nodes else 0,'images':[n.image.name for n in m.node_tree.nodes if n.type=='TEX_IMAGE' and n.image] if m.use_nodes else []})
for o in scene.objects:
 if o.type!='MESH':continue
 o.data.calc_loop_triangles()
 uv=next(iter(o.data.uv_layers),None)
 uv_area=0
 if uv:
  for poly in o.data.polygons:
   coords=[uv.data[l].uv for l in poly.loop_indices]
   if len(coords)>=3:
    area=0
    for i in range(len(coords)):area+=coords[i].x*coords[(i+1)%len(coords)].y-coords[(i+1)%len(coords)].x*coords[i].y
    uv_area+=abs(area)/2
 weights=[]
 for v in o.data.vertices:
  groups=[g.weight for g in v.groups]
  if not groups:out['weights']['zero']+=1
  if groups and abs(sum(groups)-1)>.01:out['weights']['bad']+=1
  out['weights']['max_influences']=max(out['weights']['max_influences'],len(groups))
 out['objects'].append({'name':o.name,'verts':len(o.data.vertices),'tris':len(o.data.loop_triangles),'uv_layers':len(o.data.uv_layers),'uv_area':uv_area,'materials':len(o.data.materials)})
out['bones']=sum(len(o.data.bones) for o in scene.objects if o.type=='ARMATURE')
print(json.dumps(out,ensure_ascii=False,indent=2))
Path('outputs/Iris-V15/production_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
