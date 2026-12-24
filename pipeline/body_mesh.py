"""Create the independent body module in the current Iris Blender scene."""
import numpy as np
import bpy

SKIN_SRGB = (1., 223/255, 215/255)

def linear(value):
    return value/12.92 if value <= .04045 else ((value+.055)/1.055)**2.4

def create_body(path):
    with np.load(path, allow_pickle=False) as data:
        arrays = {k:data[k] for k in data.files}
    counts, indices = arrays['polygon_counts'], arrays['loop_vertices']
    faces = []; offset = 0
    for count in counts:
        faces.append(tuple(int(i) for i in indices[offset:offset+count])); offset += count
    mesh = bpy.data.meshes.new('Iris independent body')
    mesh.from_pydata(arrays['vertices'].tolist(), [], faces); mesh.update()
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.normals_split_custom_set_from_vertices(arrays['normals'].tolist())
    for name, values in [('UVMap',arrays['loop_uv']), ('UV_Skin_Micro',arrays['loop_uv']*8)]:
        layer = mesh.uv_layers.new(name=name)
        layer.data.foreach_set('uv', np.asarray(values,np.float32).ravel())
    material = bpy.data.materials['Skin_3'].copy(); material.name = 'Iris_Body_Skin'
    shader = material.node_tree.nodes.get('Principled BSDF')
    base = shader.inputs['Base Color']
    for link in list(base.links):
        material.node_tree.links.remove(link)
    color = tuple(linear(v) for v in SKIN_SRGB) + (1.,)
    base.default_value = color; material.diffuse_color = color
    mesh.materials.append(material)
    collection = bpy.data.collections.new('Module_Body_Anatomy')
    bpy.context.scene.collection.children.link(collection)
    obj = bpy.data.objects.new('Module_Body_Anatomy', mesh); collection.objects.link(obj)
    rig = bpy.data.objects['Iris']; obj.parent = rig
    modifier = obj.modifiers.new('Iris skin', 'ARMATURE'); modifier.object = rig
    names = arrays['joint_names']; ids = arrays['joint_ids']; weights = arrays['joint_weights']
    groups = [obj.vertex_groups.new(name=str(name)) for name in names]
    for i in range(len(ids)):
        for joint, weight in zip(ids[i], weights[i]):
            if weight > 1e-7:
                groups[int(joint)].add([i], float(weight), 'REPLACE')
    return obj
