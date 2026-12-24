"""Bake the solved MMD pose into a second GLB without reskinning the mesh."""
import json
import struct
from pathlib import Path
import sys
motion = sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'Check'
assert motion in ('Check','Reach','Hands')


import importlib.util
from mathutils import Matrix, Quaternion, Vector

folder = Path("outputs/Iris-V11/Universal")
samples = json.loads(Path(f"work/{motion}-pose.json").read_text(encoding="utf8"))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from glb_io import read_glb, write_glb
data, binary = read_glb(folder/"Iris.glb")

nodes = data["nodes"]
parents = {child: i for i,node in enumerate(nodes) for child in node.get("children", [])}
joints = set(data["skins"][0]["joints"])
assert {nodes[i]["name"] for i in joints} == set(samples[0][0])
assert len(samples) == 133 and "animations" not in data

def rest_matrix(i):
    node = nodes[i]
    assert "matrix" not in node
    x,y,z,w = node.get("rotation", (0,0,0,1))
    local = Matrix.LocRotScale(Vector(node.get("translation",(0,0,0))),
                               Quaternion((w,x,y,z)), Vector(node.get("scale",(1,1,1))))
    return rest_matrix(parents[i]) @ local if i in parents else local

bind = {i:rest_matrix(i) for i in joints}
basis = Matrix(((1,0,0,0),(0,0,1,0),(0,-1,0,0),(0,0,0,1)))
positions = {i:[] for i in joints}
rotations = {i:[] for i in joints}
for pose, facial in samples:
    world = {i:basis @ Matrix(pose[nodes[i]["name"]]) @ basis.transposed() @ bind[i]
             for i in joints}
    for i in joints:
        parent = parents[i]
        local = world[parent].inverted() @ world[i] if parent in joints else world[i]
        pos, rot, scale = local.decompose()
        assert max(abs(v-1) for v in scale)<.0001
        if rotations[i] and rot.dot(rotations[i][-1])<0:
            rot.negate()
        rotations[i].append(rot)
        positions[i].append(pos)

def accessor(values, components, **extra):
    values = list(values)
    size = len(values)*4
    view = {"buffer":0, "byteOffset":len(binary), "byteLength":size}
    binary.extend(struct.pack("<%df"%len(values),*values))
    data["bufferViews"].append(view)
    data["accessors"].append(dict(bufferView=len(data["bufferViews"])-1, componentType=5126,
                                 count=len(values)//components, type={1:"SCALAR",3:"VEC3",4:"VEC4"}[components], **extra))
    return len(data["accessors"])-1

clip = dict(name="Iris_"+motion, channels=[], samplers=[])
times = accessor([i/30 for i in range(len(samples))],1,min=[0],max=[(len(samples)-1)/30])
def channel(i, path, values, components):
    target = {"node":i,"path":path}
    clip["channels"].append({"sampler":len(clip["samplers"]),"target":target})
    clip["samplers"].append({"input":times,"output":accessor(values,components),"interpolation":"LINEAR"})

for i in sorted(joints):
    if any((v-positions[i][0]).length>1e-6 for v in positions[i]):
        channel(i,"translation",(c for p in positions[i] for c in p),3)
    if any(abs(q.dot(rotations[i][0]))<.9999999 for q in rotations[i]):
        channel(i,"rotation",(c for q in rotations[i] for c in (q.x,q.y,q.z,q.w)),4)
face = next(i for i,node in enumerate(nodes) if node["name"]=="Expressions")
targets = data["meshes"][nodes[face]["mesh"]]["extras"]["targetNames"]
spec = importlib.util.spec_from_file_location("pmx","work/mmd/mmd_tools/core/pmx/__init__.py")
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
source = pmx.load(str(folder.parent/"MMD/Iris.pmx"))
labels = {m.name_e.replace(" ","_"):m.name for m in source.morphs}
order = [labels[name] for name in targets]
assert set(order)==set(samples[0][1])
assert len(targets)==len(order)==22
channel(face,"weights",(keys[n] for pose,keys in samples for n in order),1)
data["animations"]=[clip]
data["buffers"][0]["byteLength"]=len(binary)
write_glb(folder/f"Iris-{motion}.glb",data,binary)
Path("work/expressions.json").write_text(json.dumps(labels),encoding="utf8")
print("Baked channels",len(clip["channels"]))
