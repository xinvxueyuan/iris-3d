"""Read back a baked GLB and compare its joint transforms and morph weights."""
import argparse
import json
from pathlib import Path
import struct
import sys

from mathutils import Matrix, Quaternion, Vector
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'pipeline'))
from glb_io import read_glb
parser=argparse.ArgumentParser()
for n in ('glb','poses','expressions'): parser.add_argument('--'+n,type=Path,required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
data,binary=read_glb(args.glb)
poses=json.loads(args.poses.read_text(encoding='utf-8'))
labels=json.loads(args.expressions.read_text(encoding='utf-8'))
nodes=data['nodes']; parents={c:i for i,n in enumerate(nodes) for c in n.get('children',[])}
joints={i for skin in data['skins'] for i in skin['joints']}
def matrix(i,values):
    n=nodes[i]; v=values.get(i,{})
    x,y,z,w=v.get('rotation',n.get('rotation',(0,0,0,1)))
    return Matrix.LocRotScale(Vector(v.get('translation',n.get('translation',(0,0,0)))),
        Quaternion((w,x,y,z)),Vector(n.get('scale',(1,1,1))))
def worlds(values):
    result={}
    def world(i):
        if i not in result:
            result[i]=world(parents[i]) @ matrix(i,values) if i in parents else matrix(i,values)
        return result[i]
    return {i:world(i) for i in joints}
bind=worlds({})
def read_accessor(index):
    a=data['accessors'][index]; view=data['bufferViews'][a['bufferView']]
    if a['componentType']!=5126 or 'byteStride' in view: raise SystemExit('Unexpected accessor layout')
    width={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]
    start=view.get('byteOffset',0)+a.get('byteOffset',0)
    flat=struct.unpack_from('<%df'%(a['count']*width),binary,start)
    return [flat[i:i+width] for i in range(0,len(flat),width)]
clip=data['animations'][0]; channels=[]
for channel in clip['channels']:
    sampler=clip['samplers'][channel['sampler']]
    times=read_accessor(sampler['input'])
    if len(times)!=len(poses): raise SystemExit('Unexpected frame count')
    values=read_accessor(sampler['output'])
    target=channel['target']
    if target['path']=='weights':
        mesh=data['meshes'][nodes[target['node']]['mesh']]
        names=mesh['extras']['targetNames']
        flat=[x[0] for x in values]
        values=[flat[i:i+len(names)] for i in range(0,len(flat),len(names))]
    channels.append((target['node'],target['path'],values))
basis=Matrix(((1,0,0,0),(0,0,1,0),(0,-1,0,0),(0,0,0,1)))
max_matrix=0.; max_weight=0.
for frame,(pose,facial) in enumerate(poses):
    values={}
    for i,path,keys in channels:
        if path=='weights':
            for n,v in zip(names,keys[frame]): max_weight=max(max_weight,abs(v-facial[labels[n]]))
        else: values.setdefault(i,{})[path]=keys[frame]
    actual=worlds(values)
    for i in joints:
        name=nodes[i].get('name')
        if name not in pose: continue
        expected=basis @ Matrix(pose[name]) @ basis.transposed() @ bind[i]
        max_matrix=max(max_matrix,max(abs(actual[i][r][c]-expected[r][c]) for r in range(4) for c in range(4)))
print('CORE_MOTION_AUDIT',json.dumps({'frames':len(poses),'joints':len(joints),
      'max_world_matrix_error':max_matrix,'max_expression_error':max_weight}))
if max_matrix>1e-4 or max_weight>1e-5: raise SystemExit(1)
