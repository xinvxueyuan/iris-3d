"""Procedural texture assets shared by the PMX and glTF targets."""
import numpy as np


def rgb(h):
    return np.array(list(bytes.fromhex(h)), dtype=np.float32)/255


def mix(a, h, weight):
    return a + (rgb(h)-a)*np.clip(weight, 0, 1)[..., None]


def grid(width, height):
    return np.meshgrid(np.linspace(0,1,width,dtype='f'), np.linspace(0,1,height,dtype='f'))


def stroke(d, width):
    return np.exp(-(d/width)**2)


def iris():
    u,v = grid(512,512)
    x,y = u*2-1,v*2-1
    r = np.hypot(x,y)
    a = np.arctan2(y,x)
    base = mix(rgb('302f56'), '7485c1', (y+.85)*1.03)
    base = mix(base,'c4d7ff', (y+.11)*1.3)
    base = mix(base,'f9e4f9', stroke(y-.67+.2*x*x,.2)*.54)
    fibres = .045*np.sin(36*a+5*r)+.034*np.cos(67*a-3*r)+.02*np.cos(118*a+r)
    base *= 1+(fibres*stroke(r-.64,.26))[...,None]
    base = mix(base,'3d3864', (r-.83)*6.4)
    base = mix(base,'1f203d', .46*stroke(y+.78,.24))
    pupil = np.hypot(x, (y+.025)*.77)
    base = mix(base,'383757', (.29-pupil)*26)
    base = mix(base,'ac99ce', .88*stroke(np.hypot(x-.045,y-.13),.154))
    base = mix(base,'e2d6ff', .55*stroke(pupil-.26,.023)*np.clip(y*4,0,1))
    base = mix(base,'c9f9ff', stroke(r-.74,.06)*np.clip(y*3,0,1)*.4)
    for cx,cy,rx,ry,k in [(-.40,-.43,.145,.136,1),(-.19,-.57,.047,.047,1),
                           (.48,.39,.079,.068,.98),(.34,.51,.034,.035,1),
                           (-.49,.52,.106,.053,.78),(.53,-.16,.028,.024,.86),
                           (-.13,.74,.086,.042,.85),(.67,.19,.034,.03,1)]:
        d = np.hypot((x-cx)/rx,(y-cy)/ry)
        base = mix(base,'fffbff', k*(.23*stroke(d,1.6)+np.clip((1-d)*8,0,1)))
    return base


def porcelain():
    u,v = grid(1024,1024)
    x,y = u*300-150,v*360
    f = mix(rgb('fff4ef'),'f3c6c2', np.clip((np.abs(x)-65)/58,0,1)*.52)
    for cx,cy,w,h,c,s in [(-67,265,28,14,'ff989d',.44),(56,265,28,14,'ff989d',.44),
                          (-6,270,9,7,'ed9d9c',.34),(-7,266,3,1.1,'ffffff',1),
                          (-9,296,17,6,'edabb1',.38),(-9,299,4,1,'fffaf4',.75),
                          (-57,222,33,18,'c68499',.32),(47,222,33,18,'c68499',.32)]:
        f = mix(f,c,s*stroke(x-cx,w)*stroke(y-cy,h))
    for cx in (-67,56):
        for j in range(-4,5):
            f = mix(f,'e17f91',.29*stroke(x-cx-j*2.5+.48*(y-266),.36)*stroke(y-266,3))
    return f


def strands():
    x,y = grid(512,1024)
    u = x+.018*np.sin(y*7+4*x)
    light = .79-.55*(2*x-1)**4+.095*np.cos(12*u+y*5)
    light += .046*np.sin(63*u+2*y)+.035*np.cos(109*u)+.021*np.cos(235*u+y)
    base = mix(rgb('b1accd'),'fff9f5',light)
    base = mix(base,'c6bee3',.24*stroke(y-.39,.108)+.27*stroke(y-.85,.12))
    glint = stroke(y-.17-.05*(x-.5)**2-.009*np.sin(x*23),.018)
    return mix(base,'ffffff',glint*(.45+.28*np.cos(87*u))+.34*stroke(y-.67,.044))


def flyaway():
    x,y = grid(256,1024)
    alpha = np.zeros_like(y)
    tint = mix(rgb('d2cce2'),'fff9f9',.7+.3*np.cos(12*x+3*y))
    for j in [0,2,3,5,6,8]:
        mid = .5+(j-4)*(.044+.048*y)+.06*np.sin(7*y+j*.61)
        width = (.012+.006*(j%3))*np.clip((1-y)*4,.05,1)
        alpha = np.maximum(alpha,stroke(x-mid,width)*(.43+.14*(j%3)))
    alpha *= np.clip(np.minimum(y*6,(1-y)*5),0,1)
    return np.dstack((tint,alpha))


def voile():
    # UV spans the front and back half of the skirt separately, from waist to hem.
    u,t = grid(1536,768)
    folds = .5+.5*np.cos(15*np.pi*u+.51*np.sin(4*np.pi*u))
    cloth = mix(rgb('d5d3ef'),'fffcfc',.68+.24*folds+.08*np.cos(12*t+u*6))
    cloth = mix(cloth,'aaa6cc',.42*stroke(t,.14))
    wave = np.cos(56*np.pi*u)
    cloth = mix(cloth,'969cc7',.87*stroke(t-.883,.0033)+.44*stroke(t-.89,.002))
    cloth = mix(cloth,'aeb2db',.84*stroke(t-.857-.011*wave,.0023))
    for j in range(1,14):
        centre = j/14
        local = np.abs(u-centre)<.034
        x = (u[local]-centre)*1420
        y = (t[local]-.847)*570
        art = cloth[local]
        tilt = (-1)**j
        stem = x-tilt*(.27*y+.004*y*y)
        art = mix(art,'9297c0',.87*stroke(stem,1.2)*np.clip(-y,0,1)*np.clip(y+47,0,1))
        for k in range(3):
            s = (-1)**k
            dy = y+12+9*k
            dx = stem-s*6
            leaf = ((dx*s-dy)/10)**2+((dx*s+dy)/4.4)**2
            art = mix(art,'969fcb',.83*np.clip((1-leaf)*4,0,1))
        for dx,dy,size in [(4*tilt,-46,11),(-15*tilt,-35,7),(14*tilt,-27,5)]:
            r = np.hypot(x-dx,y-dy)
            a = np.arctan2(y-dy,x-dx)
            petal = size*(.79+.21*np.cos(5*a+1))
            art = mix(art,'7b82b1',np.clip((petal-r)*2,0,1))
            art = mix(art,'e2e4fa',np.clip((petal-1.7-r)*2,0,1))
            art = mix(art,'e3b183',np.clip((size*.26-r)*2,0,1))
        cloth[local] = art
    return cloth


def fringe():
    x,y=grid(1024,768)
    u=(x-.5)*2
    s=u/(.52+y)+.061*np.sin(5*y+4*u)
    direction=.024*np.cos(82*s)+.035*np.sin(37*s+4*u)
    root = .72+.1*np.cos(3*u)+direction-.12*stroke(y-.52,.12)
    col = mix(rgb('afa7ca'),'fffaf5',root)
    glint = stroke(y-.31-.112*u*u-.009*np.cos(34*u), .033)
    glint *= np.clip(.83+.28*np.cos(34*s)+.19*np.cos(57*s),0,1)
    col = mix(col,'ffffff',glint+.28*stroke(y-.29-.11*u*u,.096))
    return mix(col,'c7c0db',.44*np.maximum(0,(y-.51)*2))
