"""Compare exported head morph positions against the edited Blender surface."""
import argparse
import json
import mmap
from pathlib import Path
import struct
import numpy as np

p=argparse.ArgumentParser()
for n in ('glb','head'):p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args()
if not a.glb.is_file() or not a.head.is_file():raise SystemExit('Missing input')
with np.load(a.head,allow_pickle=False) as f:h={k:f[k] for k in f.files}
def gltf(v):return v[..., [0,2,1]]*np.array([1,1,-1],np.float32)
pos=gltf(h['vertices']);delta=gltf(h['morph_delta'])
lookup={tuple(v.round(6)):i for i,v in enumerate(pos)}
types={5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}
with a.glb.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as raw:
    _,_,_,n,_=struct.unpack_from('<4sIIII',raw)
    doc=json.loads(raw[20:20+n]);base=28+n
    def read_view(index,dtype,count,width,offset=0):
        v=doc['bufferViews'][index];dt=np.dtype(dtype)
        return np.ndarray((count,width),dt,buffer=raw,offset=base+v.get('byteOffset',0)+offset,
                          strides=(v.get('byteStride',dt.itemsize*width),dt.itemsize)).copy()
    def accessor(i):
        x=doc['accessors'][i];width={'SCALAR':1,'VEC3':3}[x['type']]
        dt=types[x['componentType']]
        arr=(read_view(x['bufferView'],dt,x['count'],width,x.get('byteOffset',0))
             if 'bufferView' in x else np.zeros((x['count'],width),dt))
        if 'sparse' in x:
            s=x['sparse'];idx=s['indices'];val=s['values']
            ids=read_view(idx['bufferView'],types[idx['componentType']],s['count'],1,
                          idx.get('byteOffset',0))[:,0]
            arr[ids]=read_view(val['bufferView'],dt,s['count'],width,val.get('byteOffset',0))
        return arr
    node=next(x for x in doc['nodes'] if x.get('name')=='Module_Face_Expressions')
    mesh=doc['meshes'][node['mesh']]
    names=mesh['extras']['targetNames']
    if names!=list(h['morph_names']):raise SystemExit('Morph order differs')
    error=0.;position_error=0.;vertices=0;unmatched=0
    for prim in mesh['primitives']:
        xyz=accessor(prim['attributes']['POSITION']);vertices+=len(xyz)
        ids=[]
        for v in xyz:
            idx=lookup.get(tuple(v.round(6)))
            if idx is None:unmatched+=1;idx=0
            ids.append(idx)
        ids=np.array(ids);position_error=max(position_error,float(abs(xyz-pos[ids]).max()))
        if len(prim['targets'])!=len(names):raise SystemExit('Missing morph targets')
        for j,target in enumerate(prim['targets']):
            actual=accessor(target['POSITION'])
            error=max(error,float(abs(actual-delta[j,ids]).max()))
    del raw
report={'vertices':vertices,'morphs':len(names),'unmatched_vertices':unmatched,
        'position_max_error_m':position_error,'morph_max_error_m':error,
        'hair_nodes':[n.get('name') for n in doc['nodes'] if n.get('name','').startswith(
            ('Module_Hair','Module_Wisps','Module_Flowers','Module_Ribbons'))]}
print('HEAD_GLB_AUDIT',json.dumps(report))
if unmatched or position_error>2e-6 or error>2e-6 or report['hair_nodes']:raise SystemExit(1)
