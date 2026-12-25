"""Shared lookup and weight validation for format-specific wrist patches."""
import numpy as np

from eye_patch_common import SourceLookup


class WristPatch:
    def __init__(self, path, format_name):
        with np.load(path, allow_pickle=False) as data:
            self.subdivision_levels = (int(data['pmx_subdivision_levels'])
                                       if format_name == 'pmx' and 'pmx_subdivision_levels' in data else 0)
            self.color = data[format_name+'_rgb'] if format_name+'_rgb' in data else None
            self.mask = data['core_mask'] if format_name == 'core' and 'core_mask' in data else None
            self.data = {k: data[format_name+'_'+k] for k in
                         ('positions', 'delta', 'normal_delta', 'joint_names', 'joint_ids', 'joint_weights')}
        d = self.data
        n = len(d['positions'])
        if (d['delta'].shape != (n, 3) or d['normal_delta'].shape != (n, 3)
                or d['joint_ids'].shape != (n, 4) or d['joint_weights'].shape != (n, 4)
                or not all(np.isfinite(d[k]).all() for k in ('positions', 'delta', 'normal_delta', 'joint_weights'))
                or abs(d['joint_weights'].sum(axis=1)-1).max() > 1e-6):
            raise ValueError('Invalid wrist patch')
        self.lookup = SourceLookup({'source_positions': d['positions'],
                                    'source_materials': np.full(n, 'Skin_8'),
                                    'corrections': d['delta'][None]})
        self.matched = set()

    def match(self, position):
        if not .44 < abs(position[0]) < .55:
            return None
        i = self.lookup.match('Skin_8', position)
        if i is not None:
            self.matched.add(i)
        return i

    def verify(self):
        self.lookup.verify(self.matched)

    def weights(self, i):
        d = self.data
        return [(str(d['joint_names'][j]), float(w)) for j, w in
                zip(d['joint_ids'][i], d['joint_weights'][i]) if w > 1e-7]


def apply_blender_wrist(path):
    import bpy
    wrist = WristPatch(path, 'core')
    obj = bpy.data.objects['Module_Hands_Skin']
    mesh = obj.data
    if mesh.shape_keys:
        raise ValueError('Unexpected hand shape keys')
    d = wrist.data
    changed = {}
    for v in mesh.vertices:
        j = wrist.match(v.co)
        if j is not None:
            changed[v.index] = j
    wrist.verify()
    corners = np.empty(len(mesh.loops)*3, np.float32)
    mesh.corner_normals.foreach_get('vector', corners)
    corners = corners.reshape(-1, 3)
    for loop in mesh.loops:
        j = changed.get(loop.vertex_index)
        if j is not None:
            corners[loop.index] += d['normal_delta'][j]
    corners /= np.maximum(np.linalg.norm(corners, axis=1)[:, None], 1e-12)
    removals = {}
    for i, j in changed.items():
        v = mesh.vertices[i]
        v.co = tuple(np.array(v.co)+d['delta'][j])
        for group in v.groups:
            removals.setdefault(group.group, []).append(i)
    for index, ids in removals.items():
        obj.vertex_groups[index].remove(ids)
    for i, j in changed.items():
        for name, weight in wrist.weights(j):
            group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
            group.add([i], weight, 'REPLACE')
    mesh.update()
    mesh.normals_split_custom_set(corners.tolist())
    # Keep the authored dual-quaternion finger deformation. Blend to linear
    # skinning only around the wrist, matching the body and interchange formats.
    armatures = [m for m in obj.modifiers if m.type == 'ARMATURE']
    if len(armatures) != 1:
        raise ValueError('Unexpected hand armature modifiers')
    rig = armatures[0].object
    mask = obj.vertex_groups.new(name='Wrist_LBS_Mix')
    frames = []
    for side in ('L', 'R'):
        center = np.array(rig.data.bones['Hand.'+side].head_local)
        axis = center-np.array(rig.data.bones['LowerArm.'+side].head_local)
        frames.append((center, axis/np.linalg.norm(axis)))
    for v in mesh.vertices:
        pos = np.array(v.co)
        weight = 0.
        for center, axis in frames:
            t = np.dot(pos-center, axis)
            radial = np.linalg.norm(pos-center-t*axis)
            if radial < .065:
                lo = np.clip((t+.065)/.025, 0, 1)
                hi = np.clip((t-.008)/.027, 0, 1)
                weight = max(weight, lo*lo*(3-2*lo)*(1-hi*hi*(3-2*hi)))
        if weight > 1e-7:
            mask.add([v.index], float(weight), 'REPLACE')
    linear = obj.modifiers.new('Wrist linear skin', 'ARMATURE')
    linear.object = rig
    linear.use_deform_preserve_volume = False
    linear.use_multi_modifier = True
    linear.vertex_group = mask.name
    if wrist.color is not None:
        from face_texture import packed_image
        for i, mat in enumerate(mesh.materials):
            if mat.name != 'Skin_8':
                continue
            copy = mat.copy()
            copy.name = 'Iris_Wrist_Hand_Skin'
            shader = next(n for n in copy.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
            link = next(iter(shader.inputs['Base Color'].links))
            image = link.from_node.image
            if wrist.mask is not None:
                width, height = image.size
                if wrist.mask.shape != (height, width):
                    raise ValueError('Wrist mask dimensions differ')
                pixels = np.empty(width*height*4, np.float32)
                image.pixels.foreach_get(pixels)
                rgb = np.rint(pixels.reshape(height,width,4)[::-1,:,:3]*255).astype(np.float32)
                mask = wrist.mask.astype(np.float32)[:,:,None]/255
                rgb = np.rint(rgb*(1-mask)+np.array((255.,223.,215.))*mask).clip(0,255).astype(np.uint8)
                image = packed_image(bpy, 'Iris wrist albedo', rgb)
            else:
                image = packed_image(bpy, 'Iris wrist albedo', wrist.color)
            link.from_node.image = image
            mesh.materials[i] = copy
    return len(changed)
