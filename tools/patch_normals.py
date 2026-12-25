"""Calculate glTF normal morph deltas for the compact patch's deformed surface."""
import numpy as np


def morph_normal_deltas(patch):
    vertices = patch['vertices']
    faces = patch['triangles']
    # UV seam duplicates share a geometric normal.
    _, weld = np.unique(vertices.round(7), axis=0, return_inverse=True)
    count = int(weld.max())+1
    welded_faces = weld[faces]

    def geometric(points):
        q = points[faces]
        cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
        normal = np.zeros((count, 3), np.float32)
        for corner in range(3):
            np.add.at(normal, welded_faces[:, corner], cross)
        normal = normal[weld]
        return normal/np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-12)

    rest = geometric(vertices)
    base = patch['normals']
    result = []
    for delta in patch['morphs']:
        if not np.any(delta):
            result.append(np.zeros_like(base))
            continue
        posed = base+geometric(vertices+delta)-rest
        posed /= np.maximum(np.linalg.norm(posed, axis=1)[:, None], 1e-12)
        result.append(posed-base)
    return np.asarray(result, np.float32)
