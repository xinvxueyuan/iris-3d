"""Build a continuous hand from a palm grid and five shared-index finger sockets.

Local coordinates: t along the arm, k from thumb to little finger, h toward
the palm. The same landmark rows drive rest bones, skin weights and nail UVs.
"""
from collections import defaultdict
from math import cos, sin, pi, exp
import numpy as np


def color_map():
    u, v = np.meshgrid(np.linspace(0, 1, 512), np.linspace(0, 1, 512))
    color = np.zeros((*u.shape, 3)) + [1, .884, .85]

    def wash(tone, amount):
        color[:] += (np.array(tone) - color) * np.clip(amount, 0, 1)[..., None]

    # u=0 is the back of the finger, u=1 the finger pad.
    wash([1, .68, .67], .59 * v**4)
    wash([1, .73, .71], .34 * np.exp(-((v-.39)/.052)**2))
    wash([.99, .67, .65], .26 * np.exp(-((v-.68)/.042)**2))
    for crease in (.38,.41,.69):
        wash([.82,.49,.46], .3 * np.exp(-((v-crease+.021*(u-1)**2)/.005)**2-((u-1)/.21)**2))
    radius=(u/.273)**2.8 + np.abs((v-.852)/.093)**3
    wash([.87,.48,.5],(1.17-radius)*3)
    wash([1,.819,.815],(1-radius)*4)
    wash([1,.964,.939], (1-radius)*6*np.clip((v-.91)*77,0,1))
    wash([1,.976,.962], .94*np.exp(-((u-.137)/.039)**2-((v-.847)/.041)**2))
    return color


def orient(points, faces):
    """Check two-manifold edge use, orient neighbors and reject disconnected parts."""
    edges=defaultdict(list)
    for i,(a,b,c) in enumerate(faces):
        for u,v in ((a,b),(b,c),(c,a)):
            edges[min(u,v),max(u,v)].append((i,1 if u<v else -1))
    neighbors=defaultdict(list)
    for edge,pair in edges.items():
        assert len(pair)==2,(edge,pair)
        (i,k),(j,l)=pair
        neighbors[i].append((j,-k*l))
        neighbors[j].append((i,-k*l))
    sign={0:1}
    todo=[0]
    while todo:
        i=todo.pop()
        for j,s in neighbors[i]:
            if j not in sign:
                sign[j]=s*sign[i]
                todo.append(j)
            assert sign[j]==s*sign[i]
    assert len(sign)==len(faces) and len(points)-len(edges)+len(faces)==2
    tri=np.array([f if sign[i]>0 else f[::-1] for i,f in enumerate(faces)])
    a,b,c=points[tri].transpose(1,0,2)
    assert np.min(np.linalg.norm(np.cross(b-a,c-a),axis=1))>.001
    # Source frame is left handed relative to Blender.
    return tri if np.sum(np.cross(a,b)*c)<0 else tri[:,::-1]


def hand(side):
    pts,uv,weights,faces=[],[],[],[]
    bones={}

    def at(t,k,h):
        return (side*(125+.8*t-.6*k),427+.6*t+.8*k,h)

    def point(t,k,h,bind,tex=(.42,.06)):
        pts.append(at(t,k,h))
        uv.append(tex)
        weights.append(bind)
        return len(pts)-1

    def bridge(a,b):
        for i in range(len(a)):
            faces.extend(((a[i-1],b[i-1],b[i]),(a[i-1],b[i],a[i])))

    def cap(ring,p):
        for i in range(len(ring)):
            faces.append((ring[i-1],ring[i],p))

    # Each cross-section has nine samples on the palm and on the dorsum.
    profiles=[(508,16,13),(526,18,13.5),(540,20.5,14),(552,23,14.5),
              (564,25,13.5),(575,26,11),(584,26,8.8)]
    top,back,edge=[],[],[]
    for j,(t,w,r) in enumerate(profiles):
        row=[[],[]]
        for i in range(9):
            k=(i-4)/4
            arch=1.4-3.8*k*k
            for h,sg in enumerate((1,-1)):
                rise=r*(1-.38*abs(k)**3)
                if j==6:
                    rise=(6.25 if i%2 else 4.2)*(1-.09*k)
                if sg==1:
                    rise+=2.5*exp(-((t-551)/16)**2-((k+.57)/.36)**2)
                else:
                    rise+=1.5*(i%2)*exp(-((t-575)/9)**2)
                bind=(-1,0,0 if j==0 else .68 if j==1 else 1)
                row[h].append(point(t+(arch if j>=5 else 0),k*w+1.5,5+sg*rise+.9*k,bind))
        top.append(row[0])
        back.append(row[1])
        edge.append([point(t+(-2.4 if j>=5 else 0),k*(w+1)+1.5,5,(-1,0,min(1,j*.76))) if not(j==3 and k==-1) else None for k in (-1,1)])
        if j:
            for grid in (top,back):
                for i in range(8):
                    a,b=grid[j-1][i:i+2];c,d=grid[j][i:i+2]
                    faces.extend(((a,b,d),(a,d,c)))
            for column in (0,-1):
                if column==0 and j in (3,4):continue
                for grid in (top,back):
                    a,b=grid[j-1][column],grid[j][column]
                    c,d=edge[j-1][column],edge[j][column]
                    faces.extend(((a,b,d),(a,d,c)))
    cap([edge[0][0],*top[0],edge[0][1],*reversed(back[0])],point(508,1.5,5,(-1,0,0)))
    web=[edge[-1][0]]+[point(584,1.5+13*i,5,(-1,0,1)) for i in (-1,0,1)]+[edge[-1][1]]
    for finger in range(5):
        thumb=finger==4
        if thumb:
            ring=[edge[2][0],top[2][0],top[3][0],top[4][0],edge[4][0],back[4][0],back[3][0],back[2][0]]
            base=np.array([550.,-27.,9.])
            vec=np.array([.741,-.672])
            length,radius=50,8.5
        else:
            a=2*finger
            ring=[web[finger],*top[-1][a:a+3],web[finger+1],*reversed(back[-1][a:a+3])]
            k=-18+13*finger
            base=np.array([585.+[0,1,0,-1][finger],k,5.+finger*.35])
            slope=[-.145,-.035,.07,.175][finger]
            vec=np.array([1.,slope])/np.hypot(1,slope)
            length=[58,64,60,47][finger]
            radius=[6.3,6.25,5.97,5.26][finger]

        def center(u):
            pos=base.copy()
            pos[:2]+=vec*(length*u)
            pos[2]+= (7*u if thumb else 5*u*u-1.7*sin(pi*u))
            return pos

        pivots=[center(u) for u in (0,.39,.695,1)]
        pivots[0]+=[-3.0,0,2.6] if not thumb else [0,4,0]
        pivots[1][2]+=1.15
        pivots[2][2]+=.62
        bones[side,finger]=[tuple(np.array(at(*p))+[675,0,0]) for p in pivots]
        # Tight loops flank both interphalangeal pivots.
        for u,w in [(.105,.98),(.21,.96),(.308,.89),(.39,.90),(.478,.88),
                    (.593,.82),(.65,.81),(.695,.845),(.75,.79),(.855,.80),
                    (.919,.73),(.965,.56),(.992,.31)]:
            c=center(u)
            if u<.24: bind=(finger,0,min(1,u/.202))
            elif u<.55: bind=(finger,1,float(np.clip((u-.315)/.15,0,1)))
            else: bind=(finger,2,float(np.clip((u-.632)/.128,0,1)))
            next_ring=[]
            for j in range(8):
                angle=j*pi/4
                lateral=-cos(angle)*radius*w
                h=sin(angle)*radius*w*(.91 if u<.75 else .858)
                if thumb:h*=1.04
                if u>.74 and h<0:h=max(h,-radius*w*.71)
                tex=(min(abs(j-6),8-abs(j-6))*.25,u)
                next_ring.append(point(c[0]-vec[1]*lateral,c[1]+vec[0]*lateral,c[2]+h,bind,tex))
            bridge(ring,next_ring)
            ring=next_ring
        cap(ring,point(*center(1.004),(finger,2,1),(.5,1)))
    vertices=np.array(pts)
    mesh=('Hands','Palm','ffded5',vertices,orient(vertices,faces),
          {'UV':np.array(uv),'skin':weights})
    return mesh,bones
