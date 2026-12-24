"""Read-only UV area audit for the Hair_3 material in a PMX."""
import argparse
import importlib.util
import math
from pathlib import Path
import statistics
from collections import defaultdict

parser = argparse.ArgumentParser()
parser.add_argument('--pmx', type=Path, required=True)
parser.add_argument('--parser', type=Path, required=True)
parser.add_argument('--overlaps', action='store_true', help='Measure positive-area triangle overlaps')
parser.add_argument('--details', action='store_true', help='List overlapping face pairs and UV islands')
args = parser.parse_args()
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(args.pmx))
offset = 0
for mat in model.materials:
    count = mat.vertex_count // 3
    if mat.name_e == 'Hair_3':
        faces = model.faces[offset:offset + count]
        areas = []
        signed = []
        for f in faces:
            a, b, c = (model.vertices[i].uv for i in f)
            area = ((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])) * .5
            signed.append(area)
            areas.append(abs(area))
        positive = [a for a in areas if a > 1e-12]
        ids = {i for f in faces for i in f}
        centers = {}
        for label, sign in (('positive', 1), ('negative', -1)):
            points = []
            for face, area in zip(faces, signed):
                if sign * area <= 1e-12:
                    continue
                points.append(tuple(sum(model.vertices[i].co[k] for i in face) / 3 for k in range(3)))
            centers[label] = [(min(p[k] for p in points), max(p[k] for p in points))
                              for k in range(3)] if points else []
        print({'material': mat.name_e, 'vertices': len(ids), 'triangles': len(faces),
               'unique_uv': len({tuple(model.vertices[i].uv) for i in ids}),
               'zero_uv_faces': len(areas)-len(positive),
               'positive_winding': sum(a > 1e-12 for a in signed),
               'negative_winding': sum(a < -1e-12 for a in signed),
               'winding_centroid_bounds_x_height_depth': centers,
               'median_uv_area': statistics.median(positive) if positive else 0,
               'total_uv_area': sum(areas)})
        if args.overlaps:
            def cross(a, b, p):
                return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])
            def intersection(subject, clip):
                if cross(*clip) < 0:
                    clip = list(reversed(clip))
                for a,b in zip(clip, clip[1:]+clip[:1]):
                    result = []
                    for s,e in zip(subject, subject[1:]+subject[:1]):
                        ds,de = cross(a,b,s),cross(a,b,e)
                        if ds >= 0:
                            result.append(s)
                        if (ds >= 0) != (de >= 0):
                            t = ds/(ds-de)
                            result.append((s[0]+t*(e[0]-s[0]), s[1]+t*(e[1]-s[1])))
                    subject = result
                    if not subject:
                        return 0
                return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(subject, subject[1:]+subject[:1]))) * .5
            triangles = [[tuple(model.vertices[i].uv) for i in f] for f in faces]
            bins = defaultdict(list)
            pairs = set()
            for i, tri in enumerate(triangles):
                cells = [(x,y) for x in range(int(min(p[0] for p in tri)*64), int(max(p[0] for p in tri)*64)+1)
                         for y in range(int(min(p[1] for p in tri)*64), int(max(p[1] for p in tri)*64)+1)]
                for cell in cells:
                    for j in bins[cell]:
                        pairs.add((j,i))
                    bins[cell].append(i)
            hits = [(i,j,intersection(triangles[i],triangles[j])) for i,j in pairs]
            overlaps = [area for _,_,area in hits]
            print({'overlap_pairs': sum(a > 1e-9 for a in overlaps),
                   'pairwise_overlap_area': sum(a for a in overlaps if a > 1e-9)})
            if args.details:
                parent=list(range(len(faces)))
                def root(i):
                    while parent[i]!=i:
                        parent[i]=parent[parent[i]]
                        i=parent[i]
                    return i
                owners={}
                for i,face in enumerate(faces):
                    for v in face:
                        if v in owners: parent[root(i)]=root(owners[v])
                        else: owners[v]=i
                islands=defaultdict(list)
                for i in range(len(faces)): islands[root(i)].append(i)
                print({'island_count':len(islands),'hits':[
                    {'faces':[i,j],'islands':[root(i),root(j)],'area':a,
                     'shared_vertices':len(set(faces[i]) & set(faces[j]))}
                    for i,j,a in hits if a>1e-9]})
    offset += count
