"""Small, unlit, offline multi-view study of base colour and visible structures."""
from math import sin, cos, radians, ceil, floor
from PIL import Image, ImageDraw, ImageFont
from preview import FACES, Scene


def normalized(pos, info):
    axes = [('xyz'.index(s[-1]), -1 if s.startswith('-') else 1)
            for s in info['axes'].lower().split(',')]
    size = info['size'][0] or 1e-6
    center = list(info['origin'])
    center[0] += size/2
    return [tuple((p[i]*sign-c)/size for (i,sign),c in zip(axes,center)) for p in pos]


def source_batches(asset, info):
    for _, pos, indices, attr, material in asset.parts:
        uv, tex, factor = asset.surface(material, attr, len(pos))
        yield (normalized(pos,info), indices, uv, tex, factor,
               material.get('alphaMode','OPAQUE'), material.get('alphaCutoff',.5))


def cube_batches(model, info):
    scene = Scene(dict(model, animations=[]))
    groups = info['groups']
    allowed = set()
    for k in scene.order:
        if scene.groups[k]['name'] in groups or scene.parents[k] in allowed:
            allowed.add(k)
    if groups:
        scene.cubes = [c for c in scene.cubes if c[0] in allowed]
    for pts, faces in scene.vertices(0):
        p = normalized(pts,info)
        for name, ids in FACES.items():
            face = faces.get(name,{})
            ti = face.get('texture')
            if ti is None and scene.maps:
                continue
            tex, uv = None, [(0,0)]*4
            if ti is not None:
                tex, _, sx, sy = scene.maps[ti]
                x,y,u,v = face['uv']
                uv = [(i*sx/tex.width,j*sy/tex.height) for i,j in [(x,y),(u,y),(u,v),(x,v)]]
                r = int(face.get('rotation',0))//90 % 4
                uv = uv[-r:]+uv[:-r] if r else uv
            yield [p[i] for i in ids], (0,1,2,0,2,3), uv, tex, (1,1,1,1), 'BLEND', .5


def view(batches, angle, pitch, width, height, scale):
    a, b = radians(angle), radians(pitch)
    ca, sa, cb, sb = cos(a), sin(a), cos(b), sin(b)
    im = Image.new('RGB',(width,height),(190,201,202))
    pix = im.load()
    depth = [-float('inf')]*(width*height)
    glass = {}
    for pos, idx, uv, tex, factor, mode, cutoff in batches:
        texels = tex.load() if tex else None
        pts = []
        for y,x,z in pos:
            d = sa*x-ca*z
            pts.append((width/2-scale*(ca*x+sa*z),height/2-scale*(cb*y-sb*d),scale*(cb*d+sb*y)))
        for off in range(0,len(idx),3):
            i,j,k = idx[off:off+3]
            x,y,z = pts[i]
            x1,y1,z1 = pts[j]
            x2,y2,z2 = pts[k]
            ax,ay,az = x1-x,y1-y,z1-z
            bx,by,bz = x2-x,y2-y,z2-z
            det = ax*by-bx*ay
            if abs(det) < 1e-8:
                continue
            nx,ny = (ay*bz-az*by)/det,(az*bx-ax*bz)/det
            light = .81+.4*max(0,(.6-.36*nx-.68*ny)/(1+nx*nx+ny*ny)**.5)
            u,v = uv[i]
            du,dv = uv[j][0]-u,uv[j][1]-v
            eu,ev = uv[k][0]-u,uv[k][1]-v
            xs = range(max(0,ceil(min(x,x1,x2))),min(width,1+floor(max(x,x1,x2))))
            for py in range(max(0,ceil(min(y,y1,y2))),min(height,1+floor(max(y,y1,y2)))):
                for px in xs:
                    l = ((px-x)*by-(py-y)*bx)/det
                    m = ((py-y)*ax-(px-x)*ay)/det
                    if l < -1e-7 or m < -1e-7 or l+m > 1.0000001:
                        continue
                    d = z+l*az+m*bz
                    n = py*width+px
                    if d <= depth[n]:
                        continue
                    rgba = (170,178,185,255) if tex is None else texels[
                        floor((u+l*du+m*eu)*tex.width)%tex.width,
                        floor((v+l*dv+m*ev)*tex.height)%tex.height]
                    alpha = rgba[3]/255*factor[3]
                    if mode == 'MASK' and alpha < cutoff:
                        continue
                    rgb = tuple(min(255,max(0,int(c*f*light))) for c,f in zip(rgba[:3],factor))
                    if mode == 'BLEND' and alpha < 1:
                        if alpha > 0 and (n not in glass or d > glass[n][0]):
                            glass[n] = (d,alpha,rgb)
                    else:
                        depth[n] = d
                        pix[px,py] = rgb
    # Only the nearest translucent layer, independent of draw order.
    for n,(d,alpha,rgb) in glass.items():
        if d > depth[n]:
            xy = n%width,n//width
            pix[xy] = tuple(round(x*alpha+y*(1-alpha)) for x,y in zip(rgb,pix[xy]))
    return im


def comparison(asset, left, model=None, right=None):
    items = [('GLB',list(source_batches(asset,left)))]
    if model is not None:
        items.append(('CUBES',list(cube_batches(model,right))))
    largest = max((s['size'][1]**2+s['size'][2]**2)**.5/(s['size'][0] or 1e-6) for s in (left,right) if s)
    w,h = 388,550
    scale = min(h*.86, w*.93/max(.05,largest))
    board = Image.new('RGB',(w*4,(h+38)*len(items)),'#11202b')
    draw = ImageDraw.Draw(board)
    for row,(label,batches) in enumerate(items):
        for col,(name,a,b) in enumerate([('-DEPTH',0,0),('+DEPTH',180,0),('PROFILE',90,0),('OBLIQUE',148,13)]):
            x,y = col*w,row*(h+38)
            draw.text((x+14,y+9),label+'   /   '+name,font=ImageFont.load_default(17),
                      fill='#75efdc' if not row else '#ffbf89')
            board.paste(view(batches,a,b,w-3,h,scale),(x,y+38))
    return board
