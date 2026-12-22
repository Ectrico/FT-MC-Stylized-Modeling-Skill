"""Matched clay views for localized inspection of static meshes and block models."""
from math import sin,cos,radians,ceil,floor
from PIL import Image, ImageDraw, ImageFont

def window(triangles,lo,hi):
    """Clip exactly at both stations without stretching the part or sealing the cuts."""
    for points in triangles:
        if max(p[0] for p in points)<lo or min(p[0] for p in points)>hi:continue
        for edge,sign in ((lo,1),(hi,-1)):
            out=[]
            a=points[-1]
            for b in points:
                ia=sign*(a[0]-edge)>=0
                ib=sign*(b[0]-edge)>=0
                if ia!=ib:
                    t=(edge-a[0])/(b[0]-a[0])
                    out.append((edge,a[1]+t*(b[1]-a[1]),a[2]+t*(b[2]-a[2])))
                if ib:out.append(b)
                a=b
            points=out
            if not points:break
        for i in range(2,len(points)):yield points[0],points[i-1],points[i]

def project(pt,angle):
    ca,sa,ce,se=angle
    u,v,h=pt
    z=sa*u-ca*v
    return ca*u+sa*v,se*z-ce*h,ce*z+se*h

def draw_mesh(faces,fit,wh):
    w,h=wh
    origin_x,origin_y,k=fit
    image=Image.new('RGB',wh,'#152536')
    depth=[-float('inf')]*(w*h)
    pixels=image.load()
    for tri in faces:
        (x,y,z),(a,b,c),(d,e,f)=[((u-origin_x)*k+w/2,(v-origin_y)*k+h/2,r*k) for u,v,r in tri]
        ux,uy,uz=a-x,b-y,c-z
        vx,vy,vz=d-x,e-y,f-z
        det=ux*vy-uy*vx
        if abs(det)<1e-8:continue
        nx=(uy*vz-uz*vy)/det
        ny=(uz*vx-ux*vz)/det
        length=(nx*nx+ny*ny+1)**.5
        light=max(0,(-.43*nx-.72*ny+.54)/length)
        rim=max(0,(.9*nx-.2*ny-.1)/length)
        tone=int(48+144*light+42*light**12+50*rim)
        color=(min(255,tone),min(255,tone+10),min(255,tone+17))
        left=max(0,floor(min(x,a,d)))
        right=min(w,ceil(max(x,a,d)))
        for j in range(max(0,floor(min(y,b,e))),min(h,ceil(max(y,b,e)))):
            row=w*j
            dy=j+.5-y
            for i in range(left,right):
                dx=i+.5-x
                u=(dx*vy-dy*vx)/det
                if not -1e-8<=u<=1.00000001:continue
                v=(dy*ux-dx*uy)/det
                if v< -1e-8 or u+v>1.00000001:continue
                zz=z+u*uz+v*vz
                if depth[row+i]<zz:
                    depth[row+i]=zz
                    pixels[i,j]=color
    return image

def plate(ref,candidate,details,azimuth=-29,elevation=19):
    az,el=map(radians,(azimuth,elevation))
    angle=cos(az),sin(az),cos(el),sin(el)
    cols=[(label,tris,color) for label,tris,color in
          [('REFERENCE',ref,'#59e1c8'),('CANDIDATE',candidate,'#ff9f6b')] if tris]
    w,h=720,300
    image=Image.new('RGB',((w+16)*len(cols)+16,(h+50)*len(details)+16),'#0c1723')
    draw=ImageDraw.Draw(image)
    font=ImageFont.load_default(18)
    for row,(lo,hi) in enumerate(details):
        parts=[]
        xmin=ymin=float('inf')
        xmax=ymax=-xmin
        for _,geo,_ in cols:
            faces=[]
            for tri in window(geo,lo,hi):
                face=[project(pt,angle) for pt in tri]
                for x,y,_ in face:
                    xmin=min(x,xmin);xmax=max(x,xmax)
                    ymin=min(y,ymin);ymax=max(y,ymax)
                faces.append(face)
            parts.append(faces)
        if xmin>xmax:raise ValueError('局部范围内没有几何体')
        fit=((xmin+xmax)/2,(ymin+ymax)/2,.9*min(w/max(.01,xmax-xmin),h/max(.01,ymax-ymin)))
        for i,((label,_,color),faces) in enumerate(zip(cols,parts)):
            x=16+i*(w+16);y=16+row*(h+50)
            draw.text((x+5,y+3),f'{label}    /    {lo:g} - {hi:g}%    /    {azimuth:g}, {elevation:g} deg',
                      fill=color,font=font)
            image.paste(draw_mesh(faces,fit,(w,h)),(x,y+34))
    return image
