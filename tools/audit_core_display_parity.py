"""Read-only comparison of crown geometry and display UVs across Core files."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

parser=argparse.ArgumentParser()
parser.add_argument('--sources',type=Path,nargs='+',required=True)
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
def digest(mesh, collection, attribute, size, dtype):
    values=np.empty(len(collection)*size,dtype)
    collection.foreach_get(attribute,values)
    return hashlib.sha256(values.tobytes()).hexdigest()
records=[]
for path in args.sources:
    if not path.is_file(): raise SystemExit(f'Missing {path}')
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()))
    mesh=bpy.data.objects['Module_Hair_Hair'].data
    result={'source':str(path),'vertices':len(mesh.vertices),'polygons':len(mesh.polygons),
            'positions':digest(mesh,mesh.vertices,'co',3,np.float32),
            'loop_indices':digest(mesh,mesh.loops,'vertex_index',1,np.int32),
            'materials':digest(mesh,mesh.polygons,'material_index',1,np.int32)}
    for name in ('UVMap','UV_PBR'):
        result[name]=digest(mesh,mesh.uv_layers[name].data,'uv',2,np.float32)
    result['active_uv']=mesh.uv_layers.active.name
    records.append(result)
reference={k:v for k,v in records[0].items() if k!='source'}
print('CORE_DISPLAY_PARITY',json.dumps({'records':records,
      'identical':all({k:v for k,v in r.items() if k!='source'}==reference for r in records)}))
