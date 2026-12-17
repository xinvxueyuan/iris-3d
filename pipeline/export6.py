import os,sys,importlib.util,pickle,struct,zlib
from math import *
import numpy as np
def module(name):
 spec=importlib.util.spec_from_file_location(name,'work/mmd/mmd_tools/core/'+name+'/__init__.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
pm=module('pmx')
parts,hands=pickle.load(open('work/parts.bin','rb'))
root='outputs/Iris-V6/MMD/'
os.makedirs(root+'tex',exist_ok=True)
S=.009
def co(p):return [p[0]*S,(1880-p[1])*S,-p[2]*S]
def move(p):return [p[0]*S,-p[1]*S,-p[2]*S]
M=pm.Model();M.name='イリス';M.name_e='Iris'
M.comment='イリス / A-pose / V6 • 2026.12\r\nモーション確認用モデル'
M.comment_e='Iris V6 | A stance | Motion workprint. Use the bundled VMD for a motion check.'
frames={};B={}
def bone(n,e,p,parent,group='体',mov=False,end=(0,-55,0),order=0):
 b=pm.Bone();b.name=n;b.name_e=e;b.parent=B.get(parent);b.location=co(p);b.displayConnection=move(end);b.isMovable=mov;b.transform_order=order
 assert n not in B and (not parent or parent in B)
 B[n]=len(M.bones);M.bones.append(b);frames.setdefault(group,[]).append((0,B[n]));return b
def link(a,b):M.bones[B[a]].displayConnection=B[b]
bone('全ての親','Root',(0,1880,0),None,'Root',True,(0,0,130))
bone('センター','Center',(0,955,0),'全ての親','操作',True,(0,-120,0))
bone('グルーブ','Groove',(0,908,0),'センター','操作',True)
bone('腰','Waist',(0,820,0),'グルーブ')
bone('下半身','Lower body',(0,784,0),'腰',end=(0,100,0))
bone('上半身','Upper body',(0,752,0),'腰')
bone('上半身2','Chest',(0,558,0),'上半身')
bone('首','Neck',(0,384,0),'上半身2')
bone('頭','Head',(0,341,0),'首',end=(0,-180,0))
for a,b in [('上半身','上半身2'),('上半身2','首'),('首','頭')]:link(a,b)
bone('両目','Eyes',(0,167,225),'頭','表情操作',end=(0,0,56))
def arm(s,t):return (s*(125+t*.8),427+t*.6,6)
def ik(n,target,chain):
 b=M.bones[B[n]];b.isIK=True;b.loopCount=42;b.rotationConstraint=.7;b.target=B[target]
 for name in chain:
  L=pm.IKLink();L.target=B[name]
  if 'ひざ' in name:L.minimumAngle=[-pi*.97,0,0];L.maximumAngle=[-.002,0,0]
  b.ik_links.append(L)
digits=['人指','中指','薬指','小指','親指']
for s,p,e in [(-1,'右','.R'),(1,'左','.L')]:
 eye=bone(p+'目','Eye'+e,(47 if s>0 else -57,269,92),'頭','表情操作',end=(0,0,32),order=1)
 eye.hasAdditionalRotate=True;eye.additionalTransform=(B['両目'],1.)
 bone(p+'肩','Shoulder'+e,(s*47,404,0),'上半身2','腕')
 bone(p+'腕','Arm'+e,arm(s,0),p+'肩','腕')
 ab=bone(p+'腕捩','Twist'+e,arm(s,178),p+'腕','腕',end=(.8*s*50,30,0))
 ab.axis=[.8*s,-.6,0]
 bone(p+'ひじ','Elbow'+e,arm(s,264),p+'腕捩','腕')
 wb=bone(p+'手捩','Wrist twist'+e,arm(s,427),p+'ひじ','腕',end=(.8*s*50,30,0))
 wb.axis=[.8*s,-.6,0]
 bone(p+'手首','Wrist'+e,arm(s,526),p+'手捩','腕',end=(s*38,30,0))
 for a,b in [('肩','腕'),('腕','ひじ'),('ひじ','手首')]:link(p+a,p+b)
 for j,d in enumerate(digits):
  parent=p+'手首'
  for i in range(3):
   v=np.array(hands[s,j][i])-[675,0,0];dv=np.array(hands[s,j][i+1])-[675,0,0]-v
   name=p+d+'０１２３'[i+(j!=4)]
   bone(name,['Index','Middle','Ring','Little','Thumb'][j]+str(i+1)+e,v,parent,p+'指',end=dv)
   if i:link(parent,name)
   parent=name
 bone(p+'足','Leg'+e,(78*s,872,0),'下半身','足')
 bone(p+'ひざ','Knee'+e,(79*s,1310,22),p+'足','足')
 bone(p+'足首','Ankle'+e,(85*s,1787,-3),p+'ひざ','足')
 bone(p+'つま先','Toe'+e,(85*s,1860,146),p+'足首','足',end=(0,0,30))
 for a,b in [('足','ひざ'),('ひざ','足首'),('足首','つま先')]:link(p+a,p+b)
 bone(p+'足IK親','IK master'+e,(85*s,1880,-3),'全ての親','ＩＫ',True,(0,-53,0))
 bone(p+'足ＩＫ','Foot IK'+e,(85*s,1787,-3),p+'足IK親','ＩＫ',True,(0,0,-81),1)
 ik(p+'足ＩＫ',p+'足首',[p+'ひざ',p+'足'])
 bone(p+'つま先ＩＫ','Toe IK'+e,(85*s,1860,146),p+'足ＩＫ','ＩＫ',True,(0,48,0),2)
 ik(p+'つま先ＩＫ',p+'つま先',[p+'足首'])
 for i,(x,y,z) in enumerate([(123,262,-96),(205,495,-199),(235,717,-219)]):
  bone(p+'髪'+str(i+1),'Locks'+str(i+1)+e,(x*s,y,z),'頭' if not i else p+'髪'+str(i),'髪',end=(0,170,0))
  if i:link(p+'髪'+str(i),p+'髪'+str(i+1))
for i in range(12):
 a=tau*i/12
 b=bone('スカート'+str(i),'Pleat '+str(i),(128*sin(a),696,101*cos(a)),'下半身','スカート',end=(160*sin(a),318,115*cos(a)),order=1)
for label,items in frames.items():
 if label=='Root':M.display[0].data=items;continue
 d=pm.Display();d.name=label;d.name_e={'操作':'Center','体':'Body','腕':'Arms','足':'Legs','髪':'Hair','スカート':'Skirt','表情操作':'Look','ＩＫ':'IK','左指':'Fingers L','右指':'Fingers R'}[label]
 d.data=items;M.display.append(d)

def png(name,arr):
 data=(np.clip(arr,0,1)*255+.5).astype('uint8')
 def chunk(tag,b):return struct.pack('>I',len(b))+tag+b+struct.pack('>I',zlib.crc32(tag+b))
 with open(root+'tex/'+name+'.png','wb') as f:
  f.write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',data.shape[1],data.shape[0],8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(b'\0'+r.tobytes() for r in data)))+chunk(b'IEND',b''))
 t=pm.Texture();t.path='tex/'+name+'.png';M.textures.append(t)
def rgb(h):return np.array(list(bytes.fromhex(h)))/255
Y,X=np.mgrid[0:512,0:512]/511
def blend(a,b,t):return a+(rgb(b)-a)*np.clip(t,0,1)[...,None]
x=X*300-150;y=Y*360
f=np.zeros((512,512,3))+rgb('fff0ec')
for u,v,w,h,c,k in [(-67,265,28,14,'ff9097',.57),(56,265,28,14,'ff9097',.57),(-6,270,8,8,'ffaba2',.32),(-9,296,16,6,'ed8892',.42),(-57,224,35,16,'ed9e99',.28),(47,224,35,16,'ed9e99',.28)]:
 f=blend(f,c,k*np.exp(-((x-u)/w)**2-((y-v)/h)**2))
png('face',f)
x=X*2-1;y=Y*2-1;r=np.hypot(x,y);a=np.arctan2(y,x)
col=blend(rgb('28244e'),'9daff6',(y+.73)/1.25)
col=blend(col,'d5f6ff',(y-.28)*1.62)
col*=(1+(.065*np.sin(41*a+3*r)+.03*np.cos(79*a-4*r))*np.clip((r-.3)*4,0,1))[...,None]
col=blend(col,'383762',(r-.85)*7)
col=blend(col,'343559',(.32-np.hypot(x*1.1,y*.77))*19)
col=blend(col,'9e9adc',.84*np.exp(-((x-.04)**2+(y-.14)**2)/.017))
for X1,Y1,R1 in [(-.38,-.41,.154),(-.15,-.54,.052),(.41,.44,.072),(.28,.54,.043),(-.43,.58,.09),(.46,-.12,.048)]:
 col=blend(col,'ffffff',(R1-np.hypot(x-X1,y-Y1)+.025)/.04)
png('iris',col)
png('pearl',blend(blend(rgb('ded8f0'),'fffaf9',.45+.5*np.cos((Y-.15)*4)),'ffffff',.18*np.cos(49*X+Y*2)**4))
# garment palette material UV
palette=sorted(set(c for n,g,c,*_ in parts if c!='Iris'))
atlas=np.zeros((512,512,3))
for i,c in enumerate(palette):
 u=(i%5)*100;v=(i//5)*100
 atlas[v:v+100,u:u+100]=rgb(c)
png('swatches',atlas)
def trans(p):
 return np.column_stack((p[:,0],1880-p[:,1],-p[:,2]))*S
def weights(n,g,P):
 x,y,d=P.T;side='左' if x.mean()>0 else '右'
 def one(name):return [(B[name],)]*len(P)
 def two(a,b,t):
  t=np.clip(t,0,1);t=t*t*(3-2*t)
  return [(B[a],) if v<.001 else (B[b],) if v>.999 else (B[a],B[b],1-v) for v in t]
 if g=='Head':return one('頭')
 if g=='Neck':return two('頭','首',(y-331)/46)
 if g=='Hair':
  if y.max()<305:return one('頭')
  return two('頭',side+'髪1',(y-245)/134) if y.max()<450 else [a if v<402 else b if v<614 else c for v,a,b,c in zip(y,two('頭',side+'髪1',(y-246)/160),two(side+'髪1',side+'髪2',(y-415)/160),two(side+'髪2',side+'髪3',(y-614)/177))]
 if g=='Top':return two('上半身2','上半身',(y-470)/160)
 if g=='Waist':return one('上半身')
 if g=='Inner':return one('下半身')
 if g=='Foot':return one(side+'足首')
 if g=='Leg':
  return [a if v<1040 else b if v<1560 else c for v,a,b,c in zip(y,two('下半身',side+'足',(y-857)/130),two(side+'足',side+'ひざ',(y-1249)/122),two(side+'ひざ',side+'足首',(y-1738)/62))]
 if g=='Skirt':
  r=np.arctan2(x*.76,d)*12/tau%12
  W=[]
  for u,v in zip(r,np.clip((y-691)/105,0,1)):
   i=int(u);t=u-i
   ids=[B['スカート'+str(i%12)],B['スカート'+str((i+1)%12)],B['下半身'],B['上半身']]
   W.append((ids,[v*(1-t),v*t,1-v,0]))
  return W
 if g=='Palm':return one(side+'手首')
 if g.startswith('Digit'):
  j=int(g[-1]);k=digits[j]
  a=np.array(hands[1 if side=='左' else -1,j])-[675,0,0]
  t=(P-a[0])@(a[-1]-a[0])/np.linalg.norm(a[-1]-a[0])**2
  names=[side+k+'０１２３'[i+(j!=4)] for i in range(3)]
  return [u if z<.54 else v for z,u,v in zip(t,two(names[0],names[1],(t-.31)/.18),two(names[1],names[2],(t-.6)/.19))]
 t=(np.abs(x)-125)*.8+(y-427)*.6
 return [a if v<80 else b if v<209 else c if v<325 else f for v,a,b,c,f in zip(t,two(side+'肩',side+'腕',(t+26)/70),two(side+'腕',side+'腕捩',(t-80)/129),two(side+'腕捩',side+'ひじ',(t-209)/106),two(side+'ひじ',side+'手捩',(t-325)/152))]

png('toon',blend(rgb('ffffff'),'c5c5dc',np.clip((Y-.53)*15,0,1)))
png('silk',blend(rgb('ffffff'),'f5eef3',np.clip((Y-.52)*9,0,1)))

from collections import defaultdict
faces=defaultdict(list);morphs={}
def addmor(n,e,cat,ids,delta):
 if n not in morphs:morphs[n]=pm.VertexMorph(n,e,cat)
 for i in np.flatnonzero((delta**2).sum(axis=1)>.0000001):
  m=pm.VertexMorphOffset();m.index=int(ids[i]);m.offset=move(delta[i]);morphs[n].offsets.append(m)
for n,g,c,P,T,K in parts:
 if g=='Waist' and n.startswith('Flora') and P[:,1].mean()>840:
  g='Skirt';P[:,0]+=26;P[:,1]-=.108*(P[:,0]-650)
 if g=='Head' and n.startswith(('Ribbons','Flora')):
  sign=np.sign(P[:,0].mean())
  P[:,0]-=sign*22
  P[:,1]-=sign*22
  P[:,2]+=9
 if g=='Head' and n=='Face.Porcelain':idx=0;uv=np.column_stack(((P[:,0]+150)/300,P[:,1]/360))
 elif c=='Iris':
  idx=1;uv=(P[:,:2]-[47 if P[:,0].mean()>0 else -57,241])/np.array([37.6,37])+0.5
 elif g=='Hair' and c in ['fffafa','fff6f4','f9f7ff']:
  idx=2;uv=np.column_stack((P[:,0]/960+.5,P[:,1]/1100))
 else:
  idx=3;j=palette.index(c);uv=np.tile([(50+100*(j%5))/512,(50+100*(j//5))/512],(len(P),1))
 if g=='Neck':
  rings=[(310,41,40,0),(323,39,39,1),(336,37,37,2),(345,36,36,2),(354,36,36,1),(363,37,36,0),(372,40,39,0),(381,47,42,1),(390,60,47,1),(404,78,53,0),(423,90,55,0)]
  k=48
  P=np.array([(a*sin(tau*i/k),y,d+b*cos(tau*i/k)) for y,a,b,d in rings for i in range(k)])
  tris=[]
  for j in range(len(rings)-1):
   for i in range(k):
    a=j*k+i;b=j*k+(i+1)%k
    tris.extend([[a,a+k,b],[b,a+k,b+k]])
  T=np.array(tris);uv=np.tile(uv[0],(len(P),1))
 if g=='Head':P[:,1]+=28
 if g=='Hair':
  z=np.clip((P[:,1]-318)/335,0,1)
  P[:,1]+=28*(1-z*z*(3-2*z))
 # PMX coordinates swap Y and Z relative to Blender
 V=trans(P);norm=np.zeros_like(V)
 U=V[T];fn=np.cross(U[:,1]-U[:,0],U[:,2]-U[:,0])
 ok=(fn*fn).sum(axis=1)>1e-22;T=T[ok];fn=fn[ok]
 for i in range(3):np.add.at(norm,T[:,i],-fn)
 lens=np.linalg.norm(norm,axis=1);norm[lens<1e-12]=[0,1,0];norm/=np.linalg.norm(norm,axis=1)[:,None]
 W=weights(n,g,P)
 if idx==1:W=[(B['左目' if P[:,0].mean()>0 else '右目'],)]*len(P)
 group={'Hair':'Hair','Head':'Face','Skirt':'Skirt','Foot':'Shoes','Neck':'Skin','Leg':'Tights','Palm':'Skin','Top':'Blouse','Waist':'Belt','Inner':'Lining'}.get(g,'Skin' if g.startswith('Digit') else 'Sleeves')
 if c in ['424d86','636da7','a1a6cf'] and group not in ['Shoes','Tights']:group='Ribbon'
 if n.startswith('Flora'):group='Flowers'
 if n=='Expressions':group='Eyes' if c!='bd686f' else 'Mouth'
 if idx==0:group='Complexion'
 if idx==1:group='Iris'
 start=len(M.vertices)
 for pos,nor,tex,w in zip(V.tolist(),norm.tolist(),uv.tolist(),W):
  v=pm.Vertex();v.co=pos;v.normal=nor;v.uv=tex;v.edge_scale=.36
  bw=pm.BoneWeight()
  if len(w)==1:bw.bones=[w[0]]
  elif len(w)==3:bw.type=1;bw.bones=w[:2];bw.weights=[w[2]]
  else:bw.type=2;bw.bones=w[0];bw.weights=w[1]
  v.weight=bw;M.vertices.append(v)
 faces[group,idx].extend((T+start).tolist())
 ids=np.arange(start,start+len(P))
 if K:
  for key,nm,en,cat in [('Close.L','ウィンク','Wink L',2),('Close.R','ウィンク２','Wink R',2),('Smile','にやり','Smile',3),('Left','視線左','Look left',2),('Right','視線右','Look right',2),('Up','視線上','Look up',2),('Down','視線下','Look down',2)]:
   addmor(nm,en,cat,ids,K[key])
  close=K['Close.L']+K['Close.R']
  addmor('まばたき','Blink',2,ids,close)
  addmor('笑い','Happy',2,ids,close+K['Smile'])
  if c=='bd686f':
   x,y,d=P.T
   u=(x+9)/8
   for nm,en,width,opening,smile in [('あ','A',1.25,11,1),('い','I',1.54,3,2),('う','U',.53,4,0),('え','E',1.34,7,1.5),('お','O',.74,10,0)]:
    yy=(y-(324+.78*np.cos(u*pi/2)))/1.33
    v=np.column_stack((8*u*(width-1),opening*yy+opening*.16-smile*u*u,np.ones(len(u))*.65+opening*yy*(-.52)))
    addmor(nm,en,3,ids,v)
 if n.startswith('Eyes.Brow'):
  for nm,en,sign in [('上','Brow up',1),('下','Brow down',-1),('困る','Concern',2)]:
   addmor(nm,en,1,ids,np.column_stack((P[:,0]*0,sign*((np.abs(P[:,0])-53)*.09 if sign==2 else P[:,0]*0-4),P[:,0]*0+.6)))
for (group,idx),ts in faces.items():
 if not ts:continue
 mat=pm.Material();mat.name=mat.name_e=group+'_'+str(idx);mat.texture=idx
 mat.diffuse=[.81,.81,.81,1];mat.ambient=[.48,.48,.48];mat.specular=[.04]*3;mat.shininess=12
 mat.edge_color=[.23,.18,.35,.48];mat.edge_size=.38;mat.enabled_toon_edge=group in ['Blouse','Sleeves','Shoes','Tights','Ribbon']
 mat.is_shared_toon_texture=False;mat.toon_texture=5 if group in ("Mouth","Face","Eyes","Iris","Complexion","Skin","Tights") else 4;mat.vertex_count=len(ts)*3
 M.materials.append(mat);M.faces.extend(ts)
M.morphs=[m for m in morphs.values() if m.offsets]
M.display[1].data=[(1,i) for i in range(len(M.morphs))]

vm=module('vmd')
clip=vm.File();clip.header=vm.Header();clip.header.model_name=M.name
clip.boneAnimation=vm.BoneAnimation();clip.shapeKeyAnimation=vm.ShapeKeyAnimation()
def key(n,f,ang=0,axis=2,loc=(0,0,0)):
 assert n in B
 k=vm.BoneFrameKey();k.frame_number=f;k.location=loc
 k.rotation=[0.,0.,0.,cos(radians(ang/2))];k.rotation[axis]=sin(radians(ang/2))
 line=[20]*8+[107]*8
 k.interp=sum([line[j:]+[0]*j for j in range(4)],[])
 clip.boneAnimation[n].append(k)
for f,w in [(0,0),(21,.65),(40,1),(61,.66),(83,1),(110,0),(132,0)]:
 key('センター',f,loc=(.3*w,-.19*w,0))
 key('右足ＩＫ',f,loc=(-.19*w,.54*w,-.49*w))
 key('左足ＩＫ',f)
 key('頭',f,10*w)
 key('上半身2',f,6*w,1)
 key('右腕',f,-54*w)
 key('右ひじ',f,-52*w)
 key('右手首',f,(24 if f==61 else -9)*w)
 key('左腕',f,-29*w)
 key('左ひじ',f,14*w,0)
 for j in range(4):
  key('左'+digits[j]+'１',f,18*w,0)
for name,points in [('まばたき',[(0,0),(15,0),(18,1),(21,0),(104,0),(107,1),(110,0)]),('ウィンク',[(0,0),(70,0),(78,1),(87,1),(94,0)]),('にやり',[(0,0),(66,0),(77,1),(92,1),(102,0)])]+[(n,[(0,0),(23+9*i,0),(27+9*i,.94),(32+9*i,0)]) for i,n in enumerate('あいうえお')]:
 for f,w in points:
  k=vm.ShapeKeyFrameKey();k.frame_number=f;k.weight=w;clip.shapeKeyAnimation[name].append(k)
clip.save(filepath=root+'Check.vmd')

mapping={i:j for j,i in enumerate(sorted(set(i for f in M.faces for i in f)))}
M.vertices=[M.vertices[i] for i in mapping]
M.faces=[tuple(mapping[i] for i in f) for f in M.faces]
for m in M.morphs:
 m.offsets=[v for v in m.offsets if v.index in mapping]
 for v in m.offsets:v.index=mapping[v.index]
print('saving',len(M.vertices),len(M.faces),len(M.materials),len(M.bones),len(M.morphs),flush=True)
pm.save(root+'Iris.pmx',M)

def rigid(n,bn,loc,size,typ,mode,group,mask,mass):
 b=pm.Rigid();b.name=n;b.name_e='body_'+str(len(M.rigids));b.bone=B[bn]
 b.location=co(loc);b.rotation=[0,0,0];b.size=[x*S for x in size]
 b.type=typ;b.mode=mode;b.collision_group_number=group;b.collision_group_mask=65535^mask
 b.mass=mass;b.velocity_attenuation=.73;b.rotation_attenuation=.84;b.friction=.42;b.bounce=0
 M.rigids.append(b);return len(M.rigids)-1
def joint(a,b,pos,angles,spring):
 j=pm.Joint();j.name=M.rigids[b].name;j.name_e='spring_'+str(len(M.joints));j.src_rigid=a;j.dest_rigid=b
 j.location=co(pos);j.rotation=[0]*3;j.minimum_location=j.maximum_location=[0]*3;j.minimum_rotation=[-radians(v) for v in angles];j.maximum_rotation=[radians(v) for v in angles]
 j.spring_constant=[0]*3;j.spring_rotation_constant=[spring]*3
 M.joints.append(j)
head=rigid('頭','頭',(0,207,1),(121,0,0),0,0,0,0,1)
waist=rigid('腰','下半身',(0,790,0),(124,90,86),1,0,0,0,1)
rigid('胸','上半身2',(0,523,0),(100,105,0),2,0,0,2,1)
for s,p in [(-1,'右'),(1,'左')]:
 rigid(p+'太腿',p+'足',(s*77,1060,9),(68,240,0),2,0,3,4,1)
 a=head
 for i,(x,y,z) in enumerate([(123,262,-96),(205,495,-199),(235,717,-219)]):
  n=p+'髪'+str(i+1)
  b=rigid(n,n,(s*(x+15),y+108,z-27),(46,109,0),2,2,1,1,[.55,.37,.22][i])
  joint(a,b,(s*x,y,z),[(9,6,9),(14,9,13),(20,12,18)][i],[38,24,16][i]);a=b
for i in range(12):
 u=tau*i/12;n='スカート'+str(i)
 b=rigid(n,n,(220*sin(u),893,162*cos(u)),(47,68,0),2,2,2,8,.25)
 joint(waist,b,(128*sin(u),696,101*cos(u)),(28,4,24),30)
pm.save(root+'Iris_Physics.pmx',M)
