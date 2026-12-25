"""Seamless cylindrical face albedo for the experimental head patch."""
import numpy as np
from iris_texture import png_bytes


def face_uv(points):
    p = np.asarray(points)
    u = .5 + np.arctan2(p[...,0], -(p[...,1]+.01))/(2*np.pi)
    v = np.clip((p[...,2]-1.35)/.26, 0, 1)
    return np.stack((u,v),axis=-1).astype(np.float32)


def make_face(width=2048, height=1024, mouth_z=1.400, mouth_x=-.008):
    rng = np.random.default_rng(82264)
    u = (np.arange(width,dtype=np.float32)+.5)/width
    v = 1-(np.arange(height,dtype=np.float32)+.5)/height
    angle, z = np.meshgrid((u-.5)*2*np.pi, 1.35+.26*v)
    x = .105*np.sin(angle)
    front = np.clip(np.cos(angle)*3,0,1)
    def spot(cx, cz, sx, sz):
        return np.exp(-.5*(((x-cx)/sx)**2+((z-cz)/sz)**2))*front
    cheeks = spot(.054,1.427,.022,.013)+spot(-.054,1.427,.022,.013)
    nose = spot(0,1.425,.014,.014)
    under_eye = spot(.045,1.430,.024,.006)+spot(-.045,1.430,.024,.006)
    forehead = spot(0,1.52,.055,.045)
    # Low-amplitude color variation keeps the neck and back close to the source.
    grain = rng.normal(0,.55,(height,width)).astype(np.float32)
    rgb = np.empty((height,width,3),np.float32)
    for c, base in enumerate((255.,244.,239.)):
        rgb[:,:,c] = (base + (-2.0,-11.,-9.)[c]*cheeks +
                      (-1.5,-8.,-7.)[c]*nose + (-2.,-5.,-4.)[c]*under_eye +
                      (0.,1.,1.)[c]*forehead + grain)
    mouth_u = (x-mouth_x)/.012
    cupid = .0007*np.exp(-(mouth_u/.22)**2)
    upper = np.exp(-mouth_u**4-((z-mouth_z-.0034+cupid)/.0027)**4)
    lower = np.exp(-mouth_u**4-((z-mouth_z+.0035)/.0032)**4)
    lip = np.clip(.28*upper+.24*lower,0,.4)*front
    rgb = rgb*(1-lip[:,:,None])+np.array((184.,105.,111.))*lip[:,:,None]
    # Sparse, low contrast freckles in the central face.
    for _ in range(650):
        angle0 = rng.normal(0,.35)
        z0 = rng.normal(1.426,.009)
        px = int((angle0/(2*np.pi)+.5)*width)
        py = int((1-(z0-1.35)/.26)*height)
        if not (4<px<width-4 and 4<py<height-4):
            continue
        radius = rng.uniform(.5,1.5)
        yy,xx = np.mgrid[-3:4,-3:4]
        mark = np.exp(-(xx*xx+yy*yy)/(2*radius*radius))*rng.uniform(2,8)
        rgb[py-3:py+4,px-3:px+4] -= mark[:,:,None]*np.array((.6,1.,1.1))
    return np.clip(rgb,0,255).astype(np.uint8)


def packed_image(bpy, name, rgb):
    image = bpy.data.images.new(name, width=rgb.shape[1], height=rgb.shape[0])
    rgba = np.ones((*rgb.shape[:2],4),np.float32)
    rgba[:,:,:3] = rgb[::-1].astype(np.float32)/255
    image.pixels.foreach_set(rgba.ravel())
    packed = png_bytes(rgb)
    image.pack(data=packed, data_len=len(packed))
    return image


def apply_blender_face(bpy, mesh, original, slot, rgb):
    mat = mesh.materials[slot].copy()
    mat.name = 'Iris_Face_Skin'
    mesh.materials[slot] = mat
    layer = mesh.uv_layers.new(name='UV_Face_Cyl')
    micro = mesh.uv_layers['UV_Skin_Micro']
    for poly in mesh.polygons:
        if poly.material_index == slot:
            for loop in poly.loop_indices:
                uv = face_uv(original[mesh.loops[loop].vertex_index])
                layer.data[loop].uv = uv
                micro.data[loop].uv = uv*16
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    nodes = mat.node_tree.nodes
    bsdf = next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
    image = nodes.new('ShaderNodeTexImage')
    image.image = packed_image(bpy, 'Original face albedo', rgb)
    uv = nodes.new('ShaderNodeUVMap')
    uv.uv_map = 'UV_Face_Cyl'
    mat.node_tree.links.new(uv.outputs['UV'], image.inputs['Vector'])
    mat.node_tree.links.new(image.outputs['Color'], bsdf.inputs['Base Color'])
    return mat
