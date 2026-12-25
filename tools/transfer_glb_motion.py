"""Transfer verified matching-rig animation channels into the hairless GLB."""
import argparse
import copy
import json
import mmap
from pathlib import Path
import shutil
import struct
import numpy as np

p=argparse.ArgumentParser()
for n in ('base','motion','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not a.base.is_file() or not a.motion.is_file() or a.output.exists():raise SystemExit('Invalid paths')
def header(f):
    magic,version,total,size,kind=struct.unpack('<4sIIII',f.read(20))
    if (magic,version,kind)!=(b'glTF',2,0x4e4f534a):raise ValueError('Invalid GLB')
    d=json.loads(f.read(size));length,kind=struct.unpack('<II',f.read(8))
    if kind!=0x004e4942 or f.tell()+length!=total:raise ValueError('Invalid binary chunk')
    return d,f.tell(),length
with a.base.open('rb') as f:base,base_start,base_size=header(f)
with a.motion.open('rb') as f:src,src_start,src_size=header(f)
nodes={n.get('name'):i for i,n in enumerate(base['nodes'])}
if len(src['animations'])!=1:raise SystemExit('Expected one animation')
clip=copy.deepcopy(src['animations'][0])
for c in clip['channels']:
    target=c['target'];old=src['nodes'][target['node']];name=old.get('name')
    if name not in nodes:raise SystemExit('Missing animation node '+str(name))
    new=base['nodes'][nodes[name]]
    for prop,default in [('translation',[0,0,0]),('rotation',[0,0,0,1]),('scale',[1,1,1])]:
        if not np.allclose(old.get(prop,default),new.get(prop,default),atol=1e-4):
            raise SystemExit('Rest transform differs: '+name)
    if target['path']=='weights':
        x=src['meshes'][old['mesh']]['extras']['targetNames']
        y=base['meshes'][new['mesh']]['extras']['targetNames']
        if x!=y:raise SystemExit('Morph order differs')
    target['node']=nodes[name]
width={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
dtype={5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}
payload=bytearray();mapping={}
with a.motion.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as raw:
    for sampler in clip['samplers']:
        for key in ('input','output'):
            index=sampler[key]
            if index not in mapping:
                acc=copy.deepcopy(src['accessors'][index])
                if 'sparse' in acc:raise SystemExit('Sparse animation accessor unsupported')
                view=src['bufferViews'][acc['bufferView']]
                dt=np.dtype(dtype[acc['componentType']]);n=width[acc['type']]
                arr=np.ndarray((acc['count'],n),dtype=dt,buffer=raw,
                    offset=src_start+view.get('byteOffset',0)+acc.get('byteOffset',0),
                    strides=(view.get('byteStride',n*dt.itemsize),dt.itemsize)).copy()
                payload.extend(bytes((-(base_size+len(payload)))%4))
                vi=len(base['bufferViews']);base['bufferViews'].append({'buffer':0,
                    'byteOffset':base_size+len(payload),'byteLength':arr.nbytes})
                payload.extend(arr.tobytes());acc['bufferView']=vi;acc.pop('byteOffset',None)
                mapping[index]=len(base['accessors']);base['accessors'].append(acc)
            sampler[key]=mapping[index]
    del arr
payload.extend(bytes((-len(payload))%4))
base['animations']=[clip];base['buffers'][0]['byteLength']=base_size+len(payload)
encoded=json.dumps(base,separators=(',',':'),ensure_ascii=False).encode()
encoded+=b' '*((-len(encoded))%4)
print('MOTION_TRANSFER',len(clip['channels']),len(mapping),len(payload))
if a.execute:
    with a.base.open('rb') as srcfile,a.output.open('xb') as out:
        out.write(struct.pack('<4sIIII',b'glTF',2,28+len(encoded)+base_size+len(payload),
                              len(encoded),0x4e4f534a))
        out.write(encoded);out.write(struct.pack('<II',base_size+len(payload),0x004e4942))
        srcfile.seek(base_start)
        remaining=base_size
        while remaining:
            block=srcfile.read(min(8*1024*1024,remaining))
            if not block:raise EOFError()
            out.write(block);remaining-=len(block)
        out.write(payload)
