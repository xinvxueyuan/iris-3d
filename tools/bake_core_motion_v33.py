"""Embed evaluated V33 MMD motion in a Core GLB without changing its meshes.

Run with Blender Python. The default mode only checks inputs.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

from mathutils import Matrix, Quaternion, Vector

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'pipeline'))
from glb_io import read_glb, write_glb
parser=argparse.ArgumentParser()
for name in ('glb','poses','expressions','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--name',choices=('Check','Reach'),required=True)
parser.add_argument('--execute',action='store_true')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(p.is_file() for p in (args.glb,args.poses,args.expressions)) or args.output.exists():
    raise SystemExit('Missing input or output exists')
if not args.execute:
    print(f'Preview only: embed {args.name} in {args.glb}, create {args.output}. Pass --execute.')
    raise SystemExit(0)
samples=json.loads(args.poses.read_text(encoding='utf-8'))
labels=json.loads(args.expressions.read_text(encoding='utf-8'))
data,binary=read_glb(args.glb)
if data.get('animations'): raise SystemExit('Source already has animations')
nodes=data['nodes']; parents={c:i for i,n in enumerate(nodes) for c in n.get('children',[])}
joints={i for skin in data['skins'] for i in skin['joints']}
by_name={nodes[i]['name']:i for i in joints}
if len(samples)!=133 or not set(samples[0][0])<=set(by_name):
    raise SystemExit('Pose frames or bone names do not match the Core')
def local(i):
    n=nodes[i]
    if 'matrix' in n: raise SystemExit('Matrix nodes are unsupported')
    x,y,z,w=n.get('rotation',(0,0,0,1))
    return Matrix.LocRotScale(Vector(n.get('translation',(0,0,0))),
                              Quaternion((w,x,y,z)),Vector(n.get('scale',(1,1,1))))
bind={}
def rest(i):
    if i not in bind: bind[i]=rest(parents[i]) @ local(i) if i in parents else local(i)
    return bind[i]
for i in range(len(nodes)): rest(i)
basis=Matrix(((1,0,0,0),(0,0,1,0),(0,-1,0,0),(0,0,0,1)))
translations={i:[] for i in joints}; rotations={i:[] for i in joints}
max_error=0.
for pose,_ in samples:
    deltas={}
    def delta(i):
        if i not in deltas:
            name=nodes[i].get('name')
            if name in pose: deltas[i]=basis @ Matrix(pose[name]) @ basis.transposed()
            elif i in parents: deltas[i]=delta(parents[i])
            else: deltas[i]=Matrix.Identity(4)
        return deltas[i]
    world={i:delta(i) @ bind[i] for i in joints}
    for i in joints:
        parent=parents.get(i)
        parent_world=delta(parent) @ bind[parent] if parent is not None else Matrix.Identity(4)
        transform=parent_world.inverted() @ world[i]
        pos,rot,scale=transform.decompose()
        if max(abs(s-1) for s in scale)>1e-4: raise RuntimeError('Unexpected scale')
        if rotations[i] and rot.dot(rotations[i][-1])<0: rot.negate()
        translations[i].append(pos); rotations[i].append(rot)
        reconstructed=parent_world @ Matrix.LocRotScale(pos,rot,Vector((1,1,1)))
        max_error=max(max_error,max(abs(reconstructed[r][c]-world[i][r][c]) for r in range(4) for c in range(4)))
if max_error>1e-4: raise RuntimeError(f'Pose reconstruction error {max_error}')
def accessor(values,components,**extra):
    values=list(values); offset=len(binary)
    binary.extend(struct.pack('<%df'%len(values),*values))
    data['bufferViews'].append({'buffer':0,'byteOffset':offset,'byteLength':len(values)*4})
    data['accessors'].append(dict(bufferView=len(data['bufferViews'])-1,componentType=5126,
        count=len(values)//components,type={1:'SCALAR',3:'VEC3',4:'VEC4'}[components],**extra))
    return len(data['accessors'])-1
clip={'name':'Iris_'+args.name,'channels':[],'samplers':[]}
times=accessor([i/30 for i in range(len(samples))],1,min=[0],max=[(len(samples)-1)/30])
def channel(i,path,values,n):
    clip['channels'].append({'sampler':len(clip['samplers']),'target':{'node':i,'path':path}})
    clip['samplers'].append({'input':times,'output':accessor(values,n),'interpolation':'LINEAR'})
for i in sorted(joints):
    rest_pos,rest_rot,_=local(i).decompose()
    if any((p-rest_pos).length>1e-6 for p in translations[i]):
        channel(i,'translation',(v for p in translations[i] for v in p),3)
    if any(abs(q.dot(rest_rot))<.9999999 for q in rotations[i]):
        channel(i,'rotation',(v for q in rotations[i] for v in (q.x,q.y,q.z,q.w)),4)
faces=[(i,data['meshes'][n['mesh']]['extras']['targetNames']) for i,n in enumerate(nodes)
       if 'mesh' in n and data['meshes'][n['mesh']].get('extras',{}).get('targetNames')]
if len(faces)!=1: raise SystemExit('Expected one morph mesh')
face,targets=faces[0]
if set(targets)!=set(labels): raise SystemExit('Expression names differ')
channel(face,'weights',(facial[labels[n]] for _,facial in samples for n in targets),1)
data['animations']=[clip]; data['buffers'][0]['byteLength']=len(binary)
args.output.parent.mkdir(parents=True,exist_ok=True)
write_glb(args.output,data,binary)
print('CORE_MOTION',json.dumps({'frames':len(samples),'joints':len(joints),
      'channels':len(clip['channels']),'max_matrix_error':max_error,'expressions':len(targets)}))
