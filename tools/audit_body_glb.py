"""Check the appended GLB body at rest and across baked animation keys."""
import argparse
import json
import mmap
from pathlib import Path
import struct

import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--source',type=Path,required=True)
args = parser.parse_args()
if not args.source.is_file(): raise SystemExit('Missing input')
with args.source.open('rb') as stream, mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as raw:
    _,_,_,size,_ = struct.unpack_from('<4sIIII',raw)
    doc = json.loads(raw[20:20+size]); base = 28+size
    widths = {'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
    types = {5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}
    def read(index):
        a = doc['accessors'][index]; view = doc['bufferViews'][a['bufferView']]
        dtype = np.dtype(types[a['componentType']]); width = widths[a['type']]
        return np.ndarray((a['count'],width),dtype=dtype,buffer=raw,
            offset=base+view.get('byteOffset',0)+a.get('byteOffset',0),
            strides=(view.get('byteStride',width*dtype.itemsize),dtype.itemsize)).copy()
    nodes = doc['nodes']; parent = {child:i for i,n in enumerate(nodes) for child in n.get('children',[])}
    node_id = next(i for i,n in enumerate(nodes) if n.get('name')=='Module_Body_Anatomy')
    node = nodes[node_id]; primitive = doc['meshes'][node['mesh']]['primitives'][0]
    attr = primitive['attributes']; p = read(attr['POSITION']); j = read(attr['JOINTS_0']).astype(int)
    w = read(attr['WEIGHTS_0']); skin = doc['skins'][node['skin']]
    inv = read(skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
    def transform(n, values):
        if 'matrix' in n:
            return np.array(n['matrix']).reshape(4,4).T
        x,y,z,q = values.get('rotation',n.get('rotation',(0,0,0,1)))
        rotation = np.array([[1-2*(y*y+z*z),2*(x*y-z*q),2*(x*z+y*q)],
                             [2*(x*y+z*q),1-2*(x*x+z*z),2*(y*z-x*q)],
                             [2*(x*z-y*q),2*(y*z+x*q),1-2*(x*x+y*y)]])
        m = np.eye(4); m[:3,:3] = rotation @ np.diag(values.get('scale',n.get('scale',(1,1,1))))
        m[:3,3] = values.get('translation',n.get('translation',(0,0,0)))
        return m
    def deform(values):
        cache = {}
        def world(i):
            if i not in cache:
                local = transform(nodes[i],values.get(i,{}))
                cache[i] = world(parent[i]) @ local if i in parent else local
            return cache[i]
        matrices = np.array([world(i) for i in skin['joints']]) @ inv
        homogeneous = np.column_stack((p,np.ones(len(p))))
        return np.einsum('vk,vkij,vj->vi',w,matrices[j],homogeneous)[:,:3]
    rest = deform({}); rest_error = float(abs(rest-p).max())
    report = {'vertices':len(p),'max_weight_sum_error':float(abs(w.sum(axis=1)-1).max()),
              'rest_max_component_error_m':rest_error,'animations':[]}
    for clip in doc.get('animations',[]):
        channels = []
        for channel in clip['channels']:
            target = channel['target']; path = target['path']
            if path not in ('rotation','translation','scale'): continue
            sampler = clip['samplers'][channel['sampler']]
            channels.append((target['node'],path,read(sampler['input'])[:,0],read(sampler['output'])))
        times = channels[0][2]; samples = []
        for t in times[np.linspace(0,len(times)-1,5).astype(int)]:
            values = {}
            for i,path,keys,output in channels:
                k = int(np.argmin(abs(keys-t))); values.setdefault(i,{})[path] = output[k]
            posed = deform(values); distance = np.linalg.norm(posed-rest,axis=1)
            if not np.isfinite(posed).all(): raise SystemExit('Non-finite posed geometry')
            samples.append({'time':float(t),'displacement_p95_m':float(np.quantile(distance,.95)),
                            'displacement_max_m':float(distance.max())})
        report['animations'].append(samples)
print('GLB_BODY_AUDIT',json.dumps(report))
if rest_error>1e-4 or report['max_weight_sum_error']>1e-5: raise SystemExit(1)
