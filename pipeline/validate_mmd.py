import os,sys,importlib.util,math,json
def module(name):
 spec=importlib.util.spec_from_file_location(name,'work/mmd/mmd_tools/core/'+name+'/__init__.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
pm=module('pmx');vm=module('vmd')
base='outputs/Iris-V11/MMD/'

for file in ['Iris.pmx','Iris_Physics.pmx']:
 m=pm.load(base+file);nv=len(m.vertices);nb=len(m.bones)
 assert sum(a.vertex_count for a in m.materials)==len(m.faces)*3
 assert all(len(set(f))==3 and min(f)>=0 and max(f)<nv for f in m.faces)
 used=set(i for f in m.faces for i in f)
 assert all(os.path.isfile(tex.path) for tex in m.textures)
 assert all(b.parent is None or b.parent<j for j,b in enumerate(m.bones))
 assert all(math.isfinite(x) for a in m.vertices for x in (*a.co,*a.normal,*a.uv))
 for a in m.vertices:
  w=a.weight
  assert all(0<=i<nb for i in w.bones)
  if w.type==3:
   assert 0<=w.weights.weight<=1 and all(math.isfinite(v) for v in (*w.weights.c,*w.weights.r0,*w.weights.r1))
  if w.type==2:assert abs(sum(w.weights)-1)<.0001
  if w.type in (1,2):assert min(w.weights)>=0 and max(w.weights)<=1
 for f in m.morphs:
  assert len(f.offsets) and all(0<=a.index<nv for a in f.offsets)
 assert len(m.textures)==11 and m.materials[-1].texture==7
 assert os.path.basename(m.textures[7].path)=='wisps.png'
 assert nv<65536 and len(m.faces)<100000
 for motion in ('Check','Reach','Hands'):
  v=vm.File();v.load(filepath=base+motion+'.vmd')
  assert set(v.boneAnimation.keys())<=set(b.name for b in m.bones)
  assert set(v.shapeKeyAnimation.keys())<=set(b.name for b in m.morphs)
  print(motion,len(v.boneAnimation),len(v.shapeKeyAnimation))
 assert all(0<=j.src_rigid<len(m.rigids) and 0<=j.dest_rigid<len(m.rigids) for j in m.joints)
 assert nv==len(used)
 assert len(m.morphs)==22
 assert any(a.weight.type==3 for a in m.vertices)
 print(file,nv,len(m.faces),nb,len(m.morphs),len(m.rigids),len(m.joints),len(m.materials),len(m.textures),'unused',nv-len(used))
