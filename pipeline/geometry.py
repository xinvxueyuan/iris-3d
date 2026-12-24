import numpy as np, pickle
import bpy, math, os,sys,bmesh
from math import *
from mathutils import Vector

scene=bpy.context.scene
root=os.path.abspath("outputs")
scale=.0001
def xyz(v):
 x,y,d=v
 return ((x-640)*scale,-d*scale,(1900-y)*scale)
W='fffafa'; I='f9f7ff'; H='fff6f4'; P='eee7f1'; L='c1c4e6'; A='a1a6cf'; B='636da7'; D='424d86'; N='313b70'; F='ffded5'; G='edbd84'
def lin(h):return tuple((int(h[k:k+2],16)/255)**2.2 for k in (0,2,4))+(1,)
mats={}
def mat(c):
 if c in mats:return mats[c]
 m=bpy.data.materials.new(c);m.use_nodes=True
 bs=m.node_tree.nodes.get("Principled BSDF")
 bs.inputs['Base Color'].default_value=lin(c)
 bs.inputs['Roughness'].default_value=.42 if c in [D,B,G,H] else .64
 bs.inputs['Metallic'].default_value=.55 if c==G else 0
 bs.inputs['Specular IOR Level'].default_value=.22
 m.diffuse_color=lin(c)
 mats[c]=m
 return m
def obj(n,c,V,Q,uv=None):
 mesh=bpy.data.meshes.new(n)
 mesh.from_pydata([xyz(p) for p in V],[],Q)
 mesh.update()
 bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(mesh);bm.free()
 if uv:
  layer=mesh.uv_layers.new(name='Portrait')
  for l in mesh.loops: layer.data[l.index].uv=uv[l.vertex_index]
 for f in mesh.polygons:f.use_smooth=True
 ob=bpy.data.objects.new(n,mesh)
 group=n.split('.')[0]
 col=bpy.data.collections.get(group)
 if not col:
  col=bpy.data.collections.new(group);scene.collection.children.link(col)
 col.objects.link(ob)
 mesh.materials.append(mat(c))
 return ob
def rings(n,c,R,uv=None,cap=True):
 k=len(R[0]);V=sum(R,[]);Q=[]
 for i in range(0,len(V)-k,k):
  for j in range(k):
   a=i+j;b=i+(j+1)%k
   Q.append((a,b,b+k,a+k))
 if cap:Q.extend([tuple(reversed(range(k))),tuple(range(len(V)-k,len(V)))])
 return obj(n,c,V,Q,uv)
def spline(p,m):
 for i in range(len(p)-1):
  a,b,c,d=p[max(i-1,0)],p[i],p[i+1],p[min(i+2,len(p)-1)]
  for j in range(m):
   t=j/m
   yield [y+t*(z-y)+t*(1-t)*((1-t)*(.5*(z-x)-(z-y))+t*((z-y)-.5*(w-y))) for x,y,z,w in zip(a,b,c,d)]
 yield p[-1]
def stroke(n,c,p,m=5,k=12,groove=0):
 R=[]; pts=list(spline(p,m))
 for i,(x,y,d,a,b,*tw) in enumerate(pts):
  l,r=pts[max(0,i-1)],pts[min(i+1,len(pts)-1)]
  T=(Vector(r[:3])-Vector(l[:3])).normalized()
  X=Vector((T.y,-T.x,0)).normalized()
  if X.length<.01:X=Vector((1,0,0))
  Y=X.cross(T);rot=tw[0] if tw else 0
  def pt(u):
   f=cos(u)*max(.14,a);g=sin(u)*max(.14,b)*(1+groove*cos(6*u+.8*sin(i*.25)))
   return tuple(Vector((x,y,d))+X*(f*cos(rot)-g*sin(rot))+Y*(g*cos(rot)+f*sin(rot)))
  R.append([pt(j*tau/k) for j in range(k)])
 return rings(n,c,R)
def oval(n,c,x,y,d,a,b,h,theta=0):
 R=[]
 for i in range(15):
  v=pi*(.001+.998*i/14);r=sin(v)
  def pt(u):
   X=a*r*cos(u);Y=b*cos(v)
   return (x+X*cos(theta)-Y*sin(theta),y+Y*cos(theta)+X*sin(theta),d+h*r*sin(u))
  R.append([pt(tau*j/24) for j in range(24)])
 return rings(n,c,R)
def body(n,c,p,f=None,k=64,m=5):
 R=[]
 for x,y,d,a,b in spline(p,m):
  def pt(u):
   xx,yy,dd=(f(u,y) if f else (0,0,0))
   return x+(a+xx)*sin(u),y+yy,d+(b+dd)*cos(u)
  R.append([pt(tau*i/k) for i in range(k)])
 return rings(n,c,R)
def thread(n,c,pts,r):
 return stroke(n,c,[(*v,r,r) for v in pts],4,8)

def flower(x,y,d,r,c=W,rot=0):
 for j in range(5):
  u=tau*j/5+rot
  pts=[]
  for a,w,h in [(0,.1,0),(.38,.31,.07),(.75,.34,.21),(.95,.21,.25),(1,.015,.29)]:
   pts.append((x+r*a*sin(u),y-r*a*cos(u),d+h*r,w*r,w*r*.36))
  stroke('Flora.Petal',c,pts,3,10)
 oval('Flora.Pearl',G,x,y,d+.16*r,r*.17,r*.17,r*.16)
def bow(x,y,d,r,drop=1.9,c=D):
 for s in [-1,1]:
  def q(a,b,h,w,t=0):
   return (x+s*a*r,y+b*r,d+h*r,w*r,r*.04,t)
  if y<250 and ((x>650 and s<0) or (x<600 and s>0)): continue
  stroke('Ribbons.Loop',c,[q(0,0,0,.075),q(.48,-.25,.12,.28,.2),q(.89,-.32,.2,.32,-.35),q(.96,-.18,.31,.26,-.6),q(.58,-.06,.38,.18),q(0,0,.1,.06)],5,14)
  if y<250 and ((x>650 and s<0) or (x<600 and s>0)): continue
  stroke('Ribbons.Tail',c,[q(0,0,0,.1),q(.23,.38,.05,.17,.4),q(.4,.62*drop,.15,.16,-.4),q(.69,drop*(1+s*.15),.09,.2,.15)])
 oval('Ribbons.Knot',B,x,y,d+r*.19,r*.19,r*.21,r*.2)
scene=bpy.context.scene
initial=set(scene.objects)
hands={}
def arm(s,t,k=0,d=0):return (675+s*(125+t*.8-k*.6),427+t*.6+k*.8,d)
# Cloth and ribbon anchors use the same sleeve coordinates.
def tailored(s):
 profiles=list(spline([(-47,5,9),(-29,49,52),(8,64,63),(71,61,68),
                       (147,54,57),(205,58,62),(248,65,65),(282,67,72),
                       (338,71,79),(396,80,81),(453,82,82),(481,69,68),(503,42,43)],5))
 def surface(t,u,h=0):
  w,b=[np.interp(t,[p[0] for p in profiles],[p[j] for p in profiles]) for j in (1,2)]
  creases=.043*cos(7*u+.011*t)+.026*cos(12*u-.017*t)
  folds=.073*cos(3*u+.075*t)*exp(-((t-265)/45)**2)+.098*cos(6*u-.072*t)*exp(-((t-466)/35)**2)
  return arm(s,t,cos(u)*(w*(1+creases+folds)+h),5+sin(u)*(b*(1+creases+folds)+h))
 rings('V8.Sleeve',I,[[surface(t,tau*j/40) for j in range(40)] for t,_,_ in profiles])
 for t in [86,92,471]:
  thread('V8.Seam',L if t!=92 else W,[surface(t,tau*j/48,.55) for j in range(49)],1.6 if t!=92 else 1.1)
 for j in range(3):
  for sg in [-1,1]:
   R=[]
   for k in range(15):
    v=k/14
    t=191+36*(j+v)
    u=pi/2+sg*.31*(1-2*v)
    R.append([surface(t+3.7*cos(a),u+sg*.045*cos(a),2.6+1.25*sg*sin(pi*v)+1.2*sin(a)) for a in [tau*q/8 for q in range(8)]])
   rings('V8.Lacing',D if sg==1 else B,R)
 for j in range(4):
  for sg in [-1,1]:
   x,y,d=surface(191+36*j,pi/2+.31*sg,2.4)
   oval('V8.Eyelet',L,x,y,d,5.9,5.9,2.2)
   oval('V8.Stud',G,x,y,d+2,2.5,2.5,1.7)
 x,y,d=surface(310,pi/2,6)
 bow(x,y,d,36,2.35);flower(x,y,d+15,14)
 for t,w,c in [(485,46,L),(491,46.5,W),(524,46.5,W),(530,46,L)]:
  rings('V8.Cuff',c,[[arm(s,t+dt,(w+1.9*cos(24*u))*cos(u),4+(w+1.9*cos(24*u))*sin(u)) for u in [tau*j/72 for j in range(72)]] for dt in [-1.4,1.4]])

for s in [-1,1]:
 tailored(s)
 rings('V8.Cuff',L,[[arm(s,486+6*i,(45+2*cos(24*u))*cos(u),4+(45+2*cos(24*u))*sin(u)) for u in [tau*j/72 for j in range(72)]] for i in range(8)])
 body('V8.Leg','fff3f5',[(675+s*a,y,d,r,b) for a,y,d,r,b in [(76,851,0,63,70),(80,940,-3,79,82),(79,1085,5,76,80),(78,1190,12,59,66),(79,1277,20,49,55),(79,1324,21,47,51),(80,1370,9,46,50),(82,1465,-13,53,56),(83,1580,-12,40,44),(85,1727,-6,28,33),(85,1820,-2,34,39)]],None,32,4)
# underlying garment closure
body('V8.Inner',L,[(675,738,0,115,93),(675,829,0,147,105),(675,902,0,146,101),(675,936,0,125,84)],None,32,3)
bpy.context.view_layer.update()
def local(a):return np.column_stack((640+a[:,0]*10000,1900-a[:,2]*10000,-a[:,1]*10000))
def world(o,v):
 m=np.asarray(o.matrix_world)
 return local(v@m[:3,:3].T+m[:3,3])
def center(o):
 return world(o,np.asarray(o.bound_box).mean(0)[None])[0]
def classify(o):
 x,y,d=center(o);n=o.name
 if o not in initial:return n.split('.')[1]
 if y>1510:return 'Foot' if x>605 else None
 if n.startswith(('Hands','Legs','Blouse.Left','Blouse.Right','Blouse.Raised','Blouse.Ribbing','Filigree.Thread','Hair.Fine','Hair.Gloss','Hair.Silk','Flora.Stamen','Skirt.Scallop','Ribbons.Edge')):return None
 if n.startswith(('Flora','Ribbons')) and (x<521 or x>850) and 356<y<850:return None
 if n.startswith(('Hair','Filigree')):
  if n.startswith(('Hair.Fringe','Hair.Under','Hair.Crown','Hair.Baby','Filigree.Sweep')):return 'Hair'
  return None
 if n.startswith('Face.Neck'):return 'Neck'
 if n.startswith(('Face','Eyes','Expressions')) or y<340:return 'Head'
 if n.startswith('Skirt') and not n.startswith(('Skirt.Lining','Skirt.Waist','Skirt.Loop')):return 'Skirt'
 if y>654:return 'Waist'
 return 'Top'
objs=[(o,classify(o)) for o in scene.objects if o.type=='MESH']
for o,g in objs:
 if not g:continue
 o.modifiers.clear()
 if o.name.startswith('Face.Porcelain') or o.data.shape_keys or o.name.startswith('Eyes.Sclera'):continue
 # Keep joint loops and tiny silhouette changes; budget non-deforming details separately.
 ratio={'Hair':.145,'Skirt':.26,'Top':.175,'Waist':.12,'Foot':.12,
        'Leg':.68,'Sleeve':.46,'Palm':.85,'Cuff':.42,'Lacing':.36,
        'Eyelet':.09,'Stud':.06,'Seam':.095,'Petal':.21}.get(g,.16)
 if g.startswith('Digit'):ratio=.78
 if o.name.startswith('Skirt.Lace'):ratio=.105
 if o.name.startswith('Flora.Pearl'):ratio=.08
 if o.name.startswith('Eyes.Brow'):ratio=.28
 if o.name.startswith(('tread.','welt.','trim.')):ratio=.36
 if o.name.startswith(('Skirt.Petticoat','Skirt.Ruffle')):ratio=.36
 if o.name.startswith('Hair.Under'):ratio=.106
 if ratio<1:
  mod=o.modifiers.new('Budget','DECIMATE');mod.ratio=ratio
deps=bpy.context.evaluated_depsgraph_get()
def points(mesh):
 a=np.empty(len(mesh.vertices)*3,dtype='f');mesh.vertices.foreach_get('co',a);return a.reshape(-1,3)
def posed(p,g):
 x,y,d=p.T
 if g=='Foot':
  return np.column_stack((x-667+85,y,d+6))
 if g in ['Leg','Cuff','Sleeve','Palm','Inner','Lacing'] or g.startswith('Digit'):return p-[675,0,0]
 if g in ('Head','Hair','Neck'):
  a=np.ones(len(p)) if g=='Head' else np.clip((410-y)/160,0,1)
  a=a*a*(3-2*a)
  xx=.932*(x-623)-.362*(y-185)
  yy=.362*(x-623)+.932*(y-185)+185
  X=xx*a+(x-644)*(1-a)
  if g=='Neck':X=(x-(642+np.clip((y-290)/90,0,1)*40))
  if g=='Hair':
   d=d-(1-a)*np.clip((abs(X)-145)/115,0,1)*131
  return np.column_stack((X,yy*a+y*(1-a),d-23*a))
 if g=='Skirt':
  t=np.clip((y-692)/339,0,1)
  return np.column_stack((x-675+31*t,y-.108*(x-650),d))
 return p-[676,0,0]
out=[]
def reduce_patch(ids,triangles,rows,cols,stride_y,stride_x):
 # Preserve patch boundaries and the same vertex order for every morph.
 assert len(ids)%(rows*cols)==0
 grid=ids.reshape(-1,rows,cols)
 take=lambda n,stride:np.unique(np.r_[np.arange(0,n,stride),n-1])
 sample=grid[:,take(rows,stride_y)][:,:,take(cols,stride_x)]
 idx=np.arange(sample.size).reshape(sample.shape)
 a=idx[:,:-1,:-1].ravel()
 b=a+1;c=a+sample.shape[2];d=c+1
 faces=np.vstack([np.column_stack((a,b,d)),np.column_stack((a,d,c))])
 # Blender's face orientation may differ between the mirrored patches.
 original=ids[triangles.reshape(-1,3)]
 for j,patch in enumerate(grid):
  old=original[np.isin(original[:,0],patch)]
  selected=faces[:,0]//idx[j].size==j
  tri=q[old]
  prev=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]).sum(0)
  tri=q[sample.ravel()[faces[selected]]]
  new=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]).sum(0)
  if np.dot(prev,new)<0:faces[selected]=faces[selected,::-1]
 return sample.ravel(),faces

for o,g in objs:
 if not g:continue
 mesh=o.evaluated_get(deps).data if o.modifiers else o.data
 p=world(o,points(mesh))
 q=posed(p,g)
 if g=='Top' and o not in initial:q=p-[675,0,0]
 if o.name=='Face.Porcelain':
  X=q[:,0]-675
  Y=q[:,1]
  jaw=np.clip((Y-276)/92,0,1)
  jaw=jaw*jaw*(3-2*jaw)
  q[:,0]-=X*.065*jaw
  cheek=np.exp(-((X/65)**2)-((Y-267)/55)**2)
  q[:,2]+=3.7*cheek
  nose=np.exp(-((X/10.5)**2)-((Y-257)/20)**2)
  q[:,2]+=4.6*nose
  mouth=np.exp(-((X/18)**2)-((Y-301)/9)**2)
  q[:,2]+=2.1*mouth
 if o.name=='Expressions':
  # V13 eye proportion pass. Keep the eyelid and iris correspondence while
  # bringing the eye mass closer to the reference face.
  for cx in (-55,45):
   mask=np.exp(-((q[:,0]-cx)/27)**2-((q[:,1]-241)/28)**2)
   q[:,0]=q[:,0]*(1-.07*mask)+cx*.07*mask
   q[:,1]=q[:,1]*(1-.07*mask)+241*.07*mask
 mesh.calc_loop_triangles()
 tri=np.empty(len(mesh.loop_triangles)*3,dtype='i');mesh.loop_triangles.foreach_get('vertices',tri)
 tri=tri.reshape(-1,3)
 mi=np.empty(len(tri),dtype='i');mesh.loop_triangles.foreach_get('material_index',mi)
 if o.name=='Face.Porcelain':
  # preserve face surface with adaptive grid
  cols=np.unique(np.r_[np.arange(0,116,6),np.arange(116,573,23),np.arange(573,688,6)])
  rows=np.unique(np.r_[np.arange(0,110,14),np.arange(110,415,7),np.arange(415,441,8),440])
  ix=(rows[:,None]*688+cols[None,:])
  a=ix[:-1].ravel();b=np.roll(ix[:-1],-1,axis=1).ravel();c=ix[1:].ravel();e=np.roll(ix[1:],-1,axis=1).ravel()
  tri=np.vstack((np.column_stack([a,b,c]),np.column_stack([b,e,c])))
  mi=np.zeros(len(tri),int)
  if np.cross(q[tri[0,1]]-q[tri[0,0]],q[tri[0,2]]-q[tri[0,0]])[2]>0:tri=tri[:,::-1]
 keys={}
 if mesh.shape_keys:
  for key in list(mesh.shape_keys.key_blocks)[1:]:
   a=np.empty(len(p)*3,dtype='f');key.data.foreach_get('co',a)
   keys[key.name]=posed(world(o,a.reshape(-1,3)),g)-q
 for m in np.unique(mi):
  ts=tri[mi==m];ids,inds=np.unique(ts.ravel(),return_inverse=True)
  name=mesh.materials[m].name.split('.')[0] if mesh.materials else 'fffafa'
  if mesh.materials[m].name.startswith('Eyes.Iris'):name='Iris'
  if len(name)!=6 and name!='Iris':name='fffafa'
  if name in ('ffede8','ffebe8') and o.name=='Expressions':
   ids,inds=reduce_patch(ids,inds,24,85,3,2)
  if o.name.startswith('Eyes.Sclera'):
   ids,inds=reduce_patch(ids,inds,33,69,3,2)
  if name=='Iris':
   # One centre, concentric rings; preserve the same correspondence in every key.
   assert len(ids)==67*133
   rings=ids.reshape(67,133)[6::6,:132:4]
   ids=np.r_[ids[0],rings.ravel()]
   k=rings.shape[1]
   a=np.arange((len(rings)-1)*k)
   b=a-a%k+(a+1)%k
   ts=np.vstack([np.column_stack((np.zeros(k,int),a[:k]+1,b[:k]+1)),
                 np.stack((a,b,a+k),1)+1,np.stack((b,b+k,a+k),1)+1])
   if q[ids[0],0]>0:ts=ts[:,::-1]
   inds=ts
  entry=(o.name,g,name,q[ids],inds.reshape(-1,3),{k:v[ids] for k,v in keys.items()})
  out.append(entry)
  if g=='Foot':
   out.append((o.name,g,name,q[ids]*[-1,1,1],inds.reshape(-1,3)[:,::-1],{}))
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from hand_mesh import hand
for s in [-1,1]:
 part,joints=hand(s)
 hands.update(joints)
 out.append(part)
 print('Connected hand',s,len(part[3]),len(part[4]))
pickle.dump((out,hands),open('work/parts11.bin','wb'))
print(len(out),sum(len(v[3]) for v in out),'vertices',sum(len(v[4]) for v in out),'triangles')
