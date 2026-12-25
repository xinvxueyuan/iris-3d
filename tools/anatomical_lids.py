"""Cut orbital apertures and bridge them to articulated eyelid rims."""
import numpy as np


def build_lids(vertices, triangles, normals, uv, morphs, eyes, names, smooth):
    vertices = np.asarray(vertices).copy()
    triangles = np.asarray(triangles)
    centers = vertices[triangles].mean(axis=1)
    remove = np.zeros(len(triangles), bool)
    for c in eyes.values():
        r = ((centers[:, 0]-c[0])/.029)**2+((centers[:, 2]-c[2])/.019)**2
        remove |= (r < 1) & (centers[:, 1] < -.065)
    kept = triangles[~remove]
    # The reference contains an internal fold above each eye. Cutting the
    # orbit can detach that fold, which must not be retained inside the lid.
    parent = list(range(len(vertices)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b, c in kept:
        r = root(a)
        parent[root(b)] = r
        parent[root(c)] = r
    components = np.array([root(a) for a in kept[:, 0]])
    values, counts = np.unique(components, return_counts=True)
    kept = kept[components == values[np.argmax(counts)]]
    directed = np.concatenate((kept[:, [0, 1]], kept[:, [1, 2]], kept[:, [2, 0]]))
    _, inverse, counts = np.unique(np.sort(directed, axis=1), axis=0,
                                    return_inverse=True, return_counts=True)
    boundary = directed[counts[inverse] == 1]
    points, ns, uvs = list(vertices), list(normals), list(uv)
    seams, rim_paths = [], {}
    faces = kept.tolist()
    parts = [morphs]
    for side, c in eyes.items():
        middle = vertices[boundary].mean(axis=1)
        r = ((middle[:, 0]-c[0])/.029)**2+((middle[:, 2]-c[2])/.019)**2
        rim = boundary[(r > .55) & (r < 1.55) & (middle[:, 1] < -.065)]
        following = {int(a):int(b) for a,b in rim}
        if len(following) != len(rim) or not len(rim):
            raise ValueError('Invalid orbital boundary')
        loop = [int(rim[0, 0])]
        while following[loop[-1]] != loop[0]:
            loop.append(following[loop[-1]])
            if len(loop) > len(rim):
                raise ValueError('Open orbital boundary')
        if len(loop) != len(rim):
            raise ValueError('Multiple orbital boundaries')
        seams.extend(loop)
        loop_array = np.asarray(loop)
        outer = vertices[loop_array].copy()
        for _ in range(4):
            outer = .5*outer+.25*(np.roll(outer, 1, axis=0)+np.roll(outer, -1, axis=0))
        vertices[loop_array] = outer
        for i, p in zip(loop, outer):
            points[i] = p
        theta = np.unwrap(np.arctan2((outer[:, 2]-c[2])/.019, (outer[:, 0]-c[0])/.029))
        direction = np.sign(theta[-1]-theta[0])
        uniform = direction*2*np.pi*np.arange(len(theta))/len(theta)
        uniform += np.mean(theta-uniform)
        theta = .15*theta+.85*uniform
        cs, sn = np.cos(theta), np.sin(theta)
        inner_x = c[0]+.0185*cs
        inner_z = c[2]+.0085*sn*abs(sn)**.5-.001*(1-cs*cs)
        closed_z = c[2]-.001*(1-cs*cs)-np.sign(sn)*.00015*(1-cs*cs)
        def surface(x, z):
            q = 1-((x-c[0])/.021)**2-((z-c[2])/.0168)**2
            soft = .5*(q+np.sqrt(q*q+.12**2))
            return c[1]-.0206*np.sqrt(np.maximum(soft, 1e-8))-.0012
        previous = np.array(loop)
        added, deltas = [], []
        for ring in range(1, 7):
            t = ring/6
            blend = t*t*(3-2*t)
            x = (1-t)*outer[:, 0]+t*inner_x
            z = (1-t)*outer[:, 2]+t*inner_z
            y = (1-blend)*outer[:, 1]+blend*surface(inner_x, inner_z)
            # Keep the skin in front of the globe without pulling the outer
            # lid into the recessed part of the sphere.
            limit = surface(x, z)
            y = .5*(y+limit-np.sqrt((y-limit)**2+(.00015*blend)**2))
            base = np.column_stack((x, y, z))
            zc = (1-t)*outer[:, 2]+t*closed_z
            yc = (1-blend)*outer[:, 1]+blend*surface(inner_x, closed_z)
            limit = surface(x, zc)
            yc = .5*(yc+limit-np.sqrt((yc-limit)**2+(.00015*blend)**2))
            closed = np.column_stack((x, yc, zc))
            ids = np.arange(len(points), len(points)+len(loop))
            points.extend(base)
            ns.extend(np.tile([0., -1., 0.], (len(loop), 1)))
            uvs.extend(uv[loop]*(1-t)+np.array([.5, .5])*t)
            for j in range(len(loop)):
                k = (j+1) % len(loop)
                faces.extend([(int(previous[k]), int(previous[j]), int(ids[j])),
                              (int(previous[k]), int(ids[j]), int(ids[k]))])
            previous = ids
            added.append(base)
            deltas.append(closed-base)
        upper = np.flatnonzero(sn > .03)
        rim_paths[side] = previous[upper[np.argsort(inner_x[upper])]]
        displacement = np.concatenate(deltas)
        extra = np.zeros((len(names), len(displacement), 3), np.float32)
        for name, strength in [('Blink', 1.), ('Half_lids', .5),
                               ('Wink_L' if side == 1 else 'Wink_R', 1.)]:
            extra[list(names).index(name)] = strength*displacement
        parts.append(extra)
    points = np.asarray(points, np.float32)
    faces = np.asarray(faces, np.int32)
    # Derive normals from the completed surface, including the orbital seam.
    q = points[faces]
    cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
    n = np.zeros_like(points)
    for j in range(3):
        np.add.at(n, faces[:, j], cross)
    n /= np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)
    original = len(vertices)
    seam_normals = n[seams].copy()
    n[:original] = normals
    n[seams] = seam_normals
    return points, faces, n, np.asarray(uvs, np.float32), np.concatenate(parts, axis=1), rim_paths


def regularize_morphs(vertices, triangles, morphs):
    """Project inverted triangles back toward their rest-facing half-space."""
    f = np.asarray(triangles)
    q = vertices[f]
    rest = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
    area = np.linalg.norm(rest, axis=1)
    normal = rest/np.maximum(area[:, None], 1e-20)
    result = morphs.copy()
    for key, delta in enumerate(morphs):
        p = vertices+delta
        for step in range(32):
            q = p[f]
            cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
            signed = (cross*normal).sum(axis=1)
            if step == 0 and not np.any(signed < 0):
                break
            bad = np.flatnonzero((signed < area*.03) & (area > 1e-10))
            if not len(bad):
                break
            t, n = q[bad], normal[bad]
            g1 = np.cross(t[:, 2]-t[:, 0], n)
            g2 = np.cross(n, t[:, 1]-t[:, 0])
            gradients = (-g1-g2, g1, g2)
            denominator = sum((g*g).sum(axis=1) for g in gradients)
            scale = (area[bad]*.03-signed[bad])/np.maximum(denominator, 1e-20)
            update = np.zeros_like(p)
            counts = np.zeros(len(p))
            for j, g in enumerate(gradients):
                np.add.at(update, f[bad, j], g*scale[:, None])
                np.add.at(counts, f[bad, j], 1)
            p += .7*update/np.maximum(counts[:, None], 1)
        result[key] = p-vertices
    return result


def unfold_orbits(vertices, triangles, normals):
    """Remove small front-facing folds left by the reference's orbital surface."""
    p = vertices.copy()
    q = p[triangles]
    centers = q.mean(axis=1)
    mask = (centers[:, 1] < -.065) & (abs(centers[:, 2]-1.4499) < .022)
    mask &= (abs(centers[:, 0]-.0423) < .032) | (abs(centers[:, 0]+.0513) < .032)
    f = triangles[mask]
    front = np.array((0., -1., 0.))
    for _ in range(16):
        q = p[f]
        signed = (np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])*front).sum(axis=1)
        bad = np.flatnonzero(signed < 1e-8)
        if not len(bad):
            break
        t = q[bad]
        g1 = np.cross(t[:, 2]-t[:, 0], front)
        g2 = np.cross(front, t[:, 1]-t[:, 0])
        gs = (-g1-g2, g1, g2)
        den = sum((g*g).sum(axis=1) for g in gs)
        scale = (1e-8-signed[bad])/np.maximum(den, 1e-20)
        update = np.zeros_like(p)
        count = np.zeros(len(p))
        for j, g in enumerate(gs):
            np.add.at(update, f[bad, j], g*scale[:, None])
            np.add.at(count, f[bad, j], 1)
        p += .7*update/np.maximum(count[:, None], 1)
    def surface_normals(v):
        q = v[triangles]
        cross = np.cross(q[:, 1]-q[:, 0], q[:, 2]-q[:, 0])
        n = np.zeros_like(v)
        for j in range(3):
            np.add.at(n, triangles[:, j], cross)
        return n/np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)
    old = surface_normals(vertices)
    new = surface_normals(p)
    n = normals+new-old
    n /= np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)
    return p, n
