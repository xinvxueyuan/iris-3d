"""Deterministic, original radial iris texture for the eye patch."""
import struct
import zlib

import numpy as np


def make_iris(size=1024):
    rng = np.random.default_rng(71321)
    axis = (np.arange(size, dtype=np.float32)+.5)/size*2-1
    x, y = np.meshgrid(axis, -axis)
    radius = np.sqrt(x*x+y*y)
    angle = (np.arctan2(y, x)/(2*np.pi)+.5) % 1
    def smooth(lo, hi, v):
        t = np.clip((v-lo)/(hi-lo), 0, 1)
        return t*t*(3-2*t)
    def noise(around, radial):
        grid = rng.random((radial+1, around), dtype=np.float32)
        u = angle*around
        v = np.clip(radius, 0, 1)*(radial-1e-5)
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        a, b = u-i, v-j
        a, b = a*a*(3-2*a), b*b*(3-2*b)
        return ((1-b)*((1-a)*grid[j,i%around]+a*grid[j,(i+1)%around]) +
                b*((1-a)*grid[j+1,i%around]+a*grid[j+1,(i+1)%around]))
    coarse, fiber, fine = noise(85, 5), noise(280, 11), noise(620, 19)
    strands = .42*coarse+.38*fiber+.20*fine
    collarette = np.exp(-((radius-(.43+.09*(coarse-.5)))/.065)**2)
    limbal = smooth(.82, .99, radius)
    pupil = 1-smooth(.275, .305, radius+.008*(fiber-.5))
    lower = np.clip(.5-.5*y, 0, 1)
    rgb = np.empty((size,size,3), np.float32)
    for c, (base, lift, gold, dark) in enumerate([
            (25, 27, 24, 16), (49, 57, 14, 28), (84, 79, 2, 48)]):
        value = base + lift*lower + (strands-.5)*(32 if c==0 else 55) + gold*collarette
        value = value*(1-limbal*.78)+dark*limbal*.78
        value = value*(1-pupil) + (8,15,24)[c]*pupil
        rgb[:,:,c] = value
    return np.clip(rgb, 0, 255).astype(np.uint8)


def png_bytes(rgb):
    h, w, channels = rgb.shape
    if channels != 3 or rgb.dtype != np.uint8:
        raise ValueError('Expected RGB uint8')
    def chunk(kind, data):
        return struct.pack('>I', len(data))+kind+data+struct.pack('>I', zlib.crc32(kind+data)&0xffffffff)
    scan = b''.join(b'\0'+row.tobytes() for row in rgb)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
            + chunk(b'IDAT', zlib.compress(scan, 9)) + chunk(b'IEND', b''))


def iris_uv(position):
    x, _, z = position
    cx = .0408 if x > 0 else -.0498
    return np.array((.5+(x-cx)/.0338, .5+(z-1.4501)/.0333), np.float32)
