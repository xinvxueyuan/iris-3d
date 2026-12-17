import os,sys,importlib.util,math,json
def module(name):
 spec=importlib.util.spec_from_file_location(name,'work/mmd/mmd_tools/core/'+name+'/__init__.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
pm=module('pmx')
pm=module('pmx');vm=module('vmd')
base='outputs/Iris-V6/MMD/'
v=vm.File();v.load(filepath=base+'Check.vmd')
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
  if w.type==2:assert abs(sum(w.weights)-1)<.0001
  if w.type in (1,2):assert min(w.weights)>=0 and max(w.weights)<=1
 for f in m.morphs:
  assert len(f.offsets) and all(0<=a.index<nv for a in f.offsets)
 assert set(v.boneAnimation.keys())<=set(b.name for b in m.bones)
 assert set(v.shapeKeyAnimation.keys())<=set(b.name for b in m.morphs)
 assert all(0<=j.src_rigid<len(m.rigids) and 0<=j.dest_rigid<len(m.rigids) for j in m.joints)
 print(file,nv,len(m.faces),nb,len(m.morphs),len(m.rigids),len(m.joints),len(m.materials),len(m.textures),'unused',nv-len(used))
 print('VMD',len(v.boneAnimation),len(v.shapeKeyAnimation))
