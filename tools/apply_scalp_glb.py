"""Apply a compact scalp patch to a new GLB, streaming the binary chunk."""
import argparse
import json
import mmap
from pathlib import Path
import struct
import numpy as np

p=argparse.ArgumentParser()
for n in ('source','patch','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
with np.load(a.patch,allow_pickle=False) as f:
    pos=f['positions'][:,[0,2,1]]*np.array([1,1,-1],np.float32)
    delta=f['delta'][:,[0,2,1]]*np.array([1,1,-1],np.float32)
    nd=f['normal_delta'][:,[0,2,1]]*np.array([1,1,-1],np.float32)
lookup={tuple(v.round(6)):i for i,v in enumerate(pos)}
patches={}
with a.source.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as raw:
    magic,version,total,n,kind=struct.unpack_from('<4sIIII',raw)
    if (magic,version,kind)!=(b'glTF',2,0x4e4f534a):raise ValueError('Invalid GLB')
    doc=json.loads(raw[20:20+n]);size,kind=struct.unpack_from('<II',raw,20+n)
    base=28+n
    if kind!=0x004e4942 or base+size!=total:raise ValueError('Invalid binary')
    def accessor(index,width):
        ac=doc['accessors'][index];v=doc['bufferViews'][ac['bufferView']]
        if ac['componentType']!=5126 or 'sparse' in ac:raise ValueError('Expected float accessor')
        off=v.get('byteOffset',0)+ac.get('byteOffset',0);stride=v.get('byteStride',4*width)
        arr=np.ndarray((ac['count'],width),'<f4',buffer=raw,offset=base+off,
                       strides=(stride,4)).copy()
        return arr,off,stride
    node=next(x for x in doc['nodes'] if x.get('name')=='Module_Face_Expressions')
    mesh=doc['meshes'][node['mesh']];matched=0;matched_keys=set()
    for prim in mesh['primitives']:
        if doc['materials'][prim['material']]['name']!='Complexion_0':continue
        attrs=prim['attributes'];xyz,po,ps=accessor(attrs['POSITION'],3)
        normal,no,ns=accessor(attrs['NORMAL'],3)
        tangent,to,ts=accessor(attrs['TANGENT'],4) if 'TANGENT' in attrs else (None,0,0)
        for i,v in enumerate(xyz):
            j=lookup.get(tuple(v.round(6)))
            if j is None:continue
            matched_keys.add(j)
            if np.linalg.norm(v-pos[j])>2e-6:raise ValueError('Position match failed')
            xyz[i]+=delta[j]
            normal[i]+=nd[j];normal[i]/=max(float(np.linalg.norm(normal[i])),1e-15)
            patches[po+i*ps]=xyz[i].astype('<f4').tobytes()
            patches[no+i*ns]=normal[i].astype('<f4').tobytes()
            if tangent is not None:
                t=tangent[i,:3]-normal[i]*np.dot(normal[i],tangent[i,:3])
                length=np.linalg.norm(t)
                if length<1e-8:
                    t=np.cross(np.eye(3)[np.argmin(abs(normal[i]))],normal[i]);length=np.linalg.norm(t)
                tangent[i,:3]=t/length
                patches[to+i*ts]=tangent[i].astype('<f4').tobytes()
            matched+=1
        ac=doc['accessors'][attrs['POSITION']]
        if 'min' in ac:ac['min']=xyz.min(0).tolist();ac['max']=xyz.max(0).tolist()
    if len(matched_keys)!=len(set(lookup.values())):
        raise ValueError('Incomplete patch coverage; expected the matching V68 source')
print('SCALP_GLB_PATCH',json.dumps({'matched_vertices':matched,'patched_ranges':len(patches)}))
if a.execute:
    encoded=json.dumps(doc,separators=(',',':'),ensure_ascii=False).encode()
    encoded+=b' '*((-len(encoded))%4)
    with a.source.open('rb') as src,a.output.open('xb') as out:
        out.write(struct.pack('<4sIIII',b'glTF',2,28+len(encoded)+size,len(encoded),0x4e4f534a))
        out.write(encoded);out.write(struct.pack('<II',size,0x004e4942));src.seek(base)
        cursor=0
        for offset,data in sorted(patches.items()):
            if offset<cursor:raise ValueError('Overlapping accessors')
            remaining=offset-cursor
            while remaining:
                block=src.read(min(8*1024*1024,remaining))
                if not block:raise EOFError()
                out.write(block);remaining-=len(block)
            src.seek(len(data),1);out.write(data);cursor=offset+len(data)
        remaining=size-cursor
        while remaining:
            block=src.read(min(8*1024*1024,remaining))
            if not block:raise EOFError()
            out.write(block);remaining-=len(block)
