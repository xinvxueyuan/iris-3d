"""Promote skinned nodes and repair tangents in one streaming GLB copy.

Without --execute this only inspects the input. --compare checks the planned
result against an existing GLB without creating another large file.
"""
import argparse
import hashlib
import json
import mmap
from pathlib import Path
import struct

import numpy as np

p=argparse.ArgumentParser()
p.add_argument('--source',type=Path,required=True)
p.add_argument('--output',type=Path)
p.add_argument('--compare',type=Path)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not a.source.is_file() or (a.execute and (not a.output or a.output.exists())):
    raise SystemExit('Missing source or output already exists')
if a.compare and (not a.compare.is_file() or a.execute):
    raise SystemExit('Compare requires an existing file and read-only mode')

def header(f):
    magic,version,total,n,kind=struct.unpack('<4sIIII',f.read(20))
    if (magic,version,kind)!=(b'glTF',2,0x4e4f534a):raise ValueError('Invalid GLB')
    doc=json.loads(f.read(n));size,kind=struct.unpack('<II',f.read(8))
    if kind!=0x004e4942 or f.tell()+size!=total:raise ValueError('Invalid binary chunk')
    return doc,f.tell(),size

with a.source.open('rb') as f:doc,start,size=header(f)
if len(doc['scenes'])!=1:raise ValueError('Expected one scene')
nodes=doc['nodes'];roots=doc['scenes'][0]['nodes'];promoted=0
for parent in list(roots):
    node=nodes[parent]
    for child in list(node.get('children',[])):
        if 'skin' not in nodes[child]:continue
        if set(node)&{'matrix','rotation','translation','scale'}:raise ValueError('Transformed parent')
        node['children'].remove(child);roots.append(child);promoted+=1
    if not node.get('children'):node.pop('children',None)
if any(i not in roots for i,n in enumerate(nodes) if 'skin' in n):
    raise ValueError('Skinned node has non-root ancestor')

patches={}
with a.source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as raw:
    def view(index,width):
        acc=doc['accessors'][index]
        if acc['componentType']!=5126 or acc['type']!=f'VEC{width}' or 'sparse' in acc:
            raise ValueError('Expected dense float vectors')
        v=doc['bufferViews'][acc['bufferView']]
        offset=v.get('byteOffset',0)+acc.get('byteOffset',0)
        stride=v.get('byteStride',width*4);n=acc['count']
        if n and offset+(n-1)*stride+width*4>size:raise ValueError('Invalid accessor')
        return np.ndarray((n,width),'<f4',buffer=raw,offset=start+offset,strides=(stride,4)),offset,stride
    pairs={}
    for mesh in doc['meshes']:
        for prim in mesh['primitives']:
            attrs=prim['attributes']
            if 'TANGENT' not in attrs:continue
            ti,ni=attrs['TANGENT'],attrs['NORMAL']
            if ti in pairs and pairs[ti]!=ni:raise ValueError('Conflicting tangent accessor')
            pairs[ti]=ni
    for ti,ni in pairs.items():
        tang,offset,stride=view(ti,4);normal,_,_=view(ni,3)
        if len(tang)!=len(normal):raise ValueError('Accessor size mismatch')
        for begin in range(0,len(tang),200000):
            t=tang[begin:begin+200000];n=normal[begin:begin+200000]
            lengths=np.linalg.norm(t[:,:3],axis=1)
            bad=np.flatnonzero(~np.isfinite(lengths)|(abs(lengths-1)>1e-4))
            for j in bad:
                v=n[j].astype(float);length=np.linalg.norm(v)
                if not np.isfinite(length) or length<1e-8:raise ValueError('Invalid normal')
                v/=length;axis=np.eye(3)[np.argmin(abs(v))]
                tangent=np.cross(axis,v);tangent/=np.linalg.norm(tangent)
                sign=-1. if t[j,3]==-1 else 1.
                patches[offset+(begin+int(j))*stride]=struct.pack('<4f',*tangent,sign)
    del tang,normal,t,n
patches=sorted(patches.items())
print('GLB_FINALIZE',json.dumps({'promoted':promoted,'tangents_repaired':len(patches)}))

def binary_chunks(stream):
    stream.seek(start);cursor=0
    for offset,replacement in patches:
        if offset<cursor:raise ValueError('Overlapping patches')
        remaining=offset-cursor
        while remaining:
            block=stream.read(min(8*1024*1024,remaining))
            if not block:raise EOFError()
            yield block;remaining-=len(block)
        stream.seek(len(replacement),1);yield replacement;cursor=offset+len(replacement)
    remaining=size-cursor
    while remaining:
        block=stream.read(min(8*1024*1024,remaining))
        if not block:raise EOFError()
        yield block;remaining-=len(block)

if a.compare:
    with a.compare.open('rb') as f:other,other_start,other_size=header(f)
    if doc!=other or size!=other_size:raise SystemExit('JSON or binary size differs')
    expected=hashlib.sha256();actual=hashlib.sha256()
    with a.source.open('rb') as f:
        for block in binary_chunks(f):expected.update(block)
    with a.compare.open('rb') as f:
        f.seek(other_start)
        while block:=f.read(8*1024*1024):actual.update(block)
    if expected.digest()!=actual.digest():raise SystemExit('Binary content differs')
    print('GLB_FINALIZE_COMPARE identical')
if a.execute:
    encoded=json.dumps(doc,separators=(',',':')).encode()
    encoded+=b' '*((-len(encoded))%4)
    with a.source.open('rb') as src,a.output.open('xb') as out:
        out.write(struct.pack('<4sIIII',b'glTF',2,28+len(encoded)+size,len(encoded),0x4e4f534a))
        out.write(encoded);out.write(struct.pack('<II',size,0x004e4942))
        for block in binary_chunks(src):out.write(block)
