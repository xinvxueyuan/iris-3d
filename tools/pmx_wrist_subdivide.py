"""Conforming local subdivision of PMX hand triangles before wrist fitting."""
import copy
import numpy as np


def subdivide_wrist(model, pmx, mapping, levels=2):
    bones = {mapping[b.name]: np.array(b.location)[[0, 2, 1]]*.1
             for b in model.bones if b.name in mapping}
    frames = []
    for side in ('L', 'R'):
        c = bones['Hand.'+side]
        axis = c-bones['LowerArm.'+side]
        frames.append((c, axis/np.linalg.norm(axis)))

    def weights(w):
        if w.type == pmx.BoneWeight.BDEF1:
            return [(w.bones[0], 1.)]
        if w.type == pmx.BoneWeight.BDEF2:
            return list(zip(w.bones, (w.weights[0], 1-w.weights[0])))
        if w.type == pmx.BoneWeight.BDEF4:
            return list(zip(w.bones, w.weights))
        raise ValueError('Unsupported wrist subdivision weight type')

    def midpoint(a, b):
        left, right = model.vertices[a], model.vertices[b]
        v = copy.deepcopy(left)
        for name in ('co', 'normal', 'uv'):
            x = (np.array(getattr(left, name))+np.array(getattr(right, name)))*.5
            if name == 'normal':
                x /= max(np.linalg.norm(x), 1e-12)
            setattr(v, name, tuple(x))
        if len(left.additional_uvs) != len(right.additional_uvs):
            raise ValueError('Inconsistent additional UVs')
        v.additional_uvs = [tuple((np.array(x)+np.array(y))*.5)
                            for x,y in zip(left.additional_uvs,right.additional_uvs)]
        v.edge_scale = (left.edge_scale+right.edge_scale)*.5
        row = {}
        for vertex in (left, right):
            for bone, weight in weights(vertex.weight):
                row[bone] = row.get(bone, 0.)+.5*weight
        row = sorted(((b,w) for b,w in row.items() if w>1e-7), key=lambda x:-x[1])[:4]
        total = sum(w for _,w in row)
        row = [(b,w/total) for b,w in row]
        w = pmx.BoneWeight()
        if len(row) == 1:
            w.type, w.bones = pmx.BoneWeight.BDEF1, [row[0][0]]
        elif len(row) == 2:
            w.type, w.bones, w.weights = pmx.BoneWeight.BDEF2, [b for b,_ in row], [row[0][1]]
        else:
            row += [(row[0][0],0.)]*(4-len(row))
            w.type, w.bones, w.weights = pmx.BoneWeight.BDEF4, [b for b,_ in row], [x for _,x in row]
        v.weight = w
        index = len(model.vertices)
        model.vertices.append(v)
        return index

    offset = 0
    for mat in model.materials:
        count = mat.vertex_count//3
        if mat.name_e != 'Skin_8':
            offset += count
            continue
        faces = list(model.faces[offset:offset+count])
        for _ in range(levels):
            points = np.array([v.co for v in model.vertices])[:, [0,2,1]]*.1
            selected = np.zeros(len(points), bool)
            for c, axis in frames:
                t = (points-c)@axis
                radial = np.linalg.norm(points-c-t[:,None]*axis, axis=1)
                selected |= (t > -.045) & (t < .025) & (radial < .06)
            edges = set()
            for face in faces:
                if any(selected[i] for i in face):
                    edges.update(tuple(sorted((face[j], face[(j+1)%3]))) for j in range(3))
            mids = {edge: midpoint(*edge) for edge in sorted(edges)}
            rebuilt = []
            for face in faces:
                a,b,c = face
                ab,bc,ca = (mids.get(tuple(sorted(e))) for e in ((a,b),(b,c),(c,a)))
                count_split = sum(x is not None for x in (ab,bc,ca))
                if count_split == 0:
                    rebuilt.append(face)
                elif count_split == 3:
                    rebuilt.extend(((a,ab,ca),(ab,b,bc),(ca,bc,c),(ab,bc,ca)))
                elif count_split == 1:
                    while ab is None:
                        a,b,c,ab,bc,ca = b,c,a,bc,ca,ab
                    rebuilt.extend(((a,ab,c),(ab,b,c)))
                else:
                    while ca is not None:
                        a,b,c,ab,bc,ca = b,c,a,bc,ca,ab
                    rebuilt.extend(((b,bc,ab),(a,ab,c),(ab,bc,c)))
            faces = rebuilt
        model.faces[offset:offset+count] = faces
        mat.vertex_count = 3*len(faces)
        return
    raise ValueError('Missing PMX hand material')
