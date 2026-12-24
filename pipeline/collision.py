"""Check the posed leg surface against the main skirt, piping and petticoat."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


def prepare_collision(body, skirt=None):
    sets = []
    for mesh, prefix in ((body, 'Tights_'), (skirt or body, 'Skirt_')):
        slots = {i for i, m in enumerate(mesh.data.materials) if m.name.startswith(prefix)}
        assert slots, (prefix, [m.name for m in mesh.data.materials])
        faces = np.array([tuple(p.vertices) for p in mesh.data.polygons
                          if p.material_index in slots], dtype=np.int32)
        ids, triangles = np.unique(faces.ravel(), return_inverse=True)
        sets.append((mesh, ids, triangles.reshape(-1, 3).tolist()))

    def check():
        deps = bpy.context.evaluated_depsgraph_get()
        coords = {}
        bvhs = []
        for mesh, ids, faces in sets:
            if mesh not in coords:
                evaluated = mesh.evaluated_get(deps)
                raw = np.empty(3 * len(evaluated.data.vertices), dtype='f')
                evaluated.data.vertices.foreach_get('co', raw)
                coords[mesh] = raw.reshape(-1, 3), np.asarray(evaluated.matrix_world)
            pts, transform = coords[mesh]
            world = pts[ids] @ transform[:3, :3].T + transform[:3, 3]
            bvhs.append(BVHTree.FromPolygons(world.tolist(), faces, all_triangles=True))
        return len(bvhs[0].overlap(bvhs[1]))

    return check

def hand_intersections(mesh):
    """Non-adjacent triangle crossings in the two hand surfaces."""
    slots={i for i,m in enumerate(mesh.data.materials) if m.name.startswith('Skin_8')}
    assert slots, [m.name for m in mesh.data.materials]
    faces=np.array([p.vertices[:] for p in mesh.data.polygons if p.material_index in slots],dtype=np.int32)
    ids,tris=np.unique(faces.ravel(),return_inverse=True)
    assert len(faces)==2664
    tris=tris.reshape(-1,3).tolist()
    def check():
        dg=bpy.context.evaluated_depsgraph_get()
        evaluated=mesh.evaluated_get(dg).data
        coords=np.empty(3*len(evaluated.vertices),dtype='f')
        evaluated.vertices.foreach_get('co',coords)
        tree=BVHTree.FromPolygons(coords.reshape(-1,3)[ids].tolist(),tris,all_triangles=True)
        return sum(i<j and not set(tris[i]).intersection(tris[j]) for i,j in tree.overlap(tree))
    return check
