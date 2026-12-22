"""Offline orthographic renderer for textured cubes and numeric animation tracks."""
from bisect import bisect_right
from math import cos, sin, radians, ceil, floor
from PIL import Image, ImageDraw, ImageFont
from inspect_asset import hierarchy, keyvalue, tracks, texture, check

ZERO=(0,0,0)
IDENTITY=((1,0,0),(0,1,0),(0,0,1))
VIEWS={'hero':(-24,15),'side':(0,0),'rear':(138,12),'top':(0,90),'front':(-90,0)}
FACES={'west':(2,3,1,0),'east':(7,6,4,5),'south':(3,7,5,1),'north':(6,2,0,4),
       'up':(2,6,7,3),'down':(1,5,4,0)}

def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def apply(m,v):return tuple(dot(row,v) for row in m)
def mm(a,b):return tuple(apply(tuple(zip(*b)),row) for row in a)
def rot(angles):
    x,y,z=map(radians,angles)
    a,b,c,d,e,f=cos(x),sin(x),cos(y),sin(y),cos(z),sin(z)
    return ((c*e,b*d*e-a*f,a*d*e+b*f),(c*f,b*d*f+a*e,a*d*f-b*e),(-d,c*b,c*a))

def cubic(a,b,c,d,t):
    s=1-t
    return s**3*a+3*t*s*s*b+3*t*t*s*c+t**3*d

def sample(keys,t):
    i=bisect_right([q['time'] for q in keys],t)
    l=keys[max(0,i-1)]
    a=keyvalue(l)
    if a is None or len(l['data_points'])!=1:
        raise ValueError('预览仅支持单值数字关键帧')
    if not i or i==len(keys) or l.get('interpolation')=='step':
        return a
    r=keys[i]
    b=keyvalue(r)
    if b is None: raise ValueError('表达式通道需要在编辑器中复查')
    start,end=l['time'],r['time']
    if 'bezier' in (l.get('interpolation'),r.get('interpolation')):
        out=[]
        for axis in range(3):
            lt=min(end,start+l.get('bezier_right_time',ZERO)[axis])
            rt=max(start,end+r.get('bezier_left_time',ZERO)[axis])
            lo,hi=0,1
            for _ in range(15):
                u=(lo+hi)/2
                if cubic(start,lt,rt,end,u)<t:lo=u
                else:hi=u
            out.append(cubic(a[axis],a[axis]+l.get('bezier_right_value',ZERO)[axis],
                       b[axis]+r.get('bezier_left_value',ZERO)[axis],b[axis],(lo+hi)/2))
        return tuple(out)
    if l.get('interpolation','linear')!='linear':
        raise ValueError('此插值需要在编辑器中复查')
    return tuple(x+(y-x)*(t-start)/(end-start) for x,y in zip(a,b))

class Scene:
    def __init__(self,d,clip=None):
        check(d,True)
        self.groups,self.elements,self.parents,self.order=hierarchy(d)
        self.maps=[]
        for tx in d.get('textures',[]):
            im=texture(tx)
            axes=[tx.get('uv_'+axis) or d['resolution'][axis] for axis in ('width','height')]
            self.maps.append((im,im.load(),im.width/axes[0],im.height/axes[1]))
        self.keys=[]
        self.duration=0
        if clip:
            found=[a for a in d.get('animations',[]) if a['name']==clip or a['name'].endswith('.'+clip)]
            if len(found)!=1:raise ValueError('动画不存在或名称不唯一 '+clip)
            self.keys=list(tracks(found[0]))
            self.duration=found[0]['length']
            if any(a.get('rotation_global') for a in found[0]['animators'].values()):
                raise ValueError('世界旋转轨道请在编辑器复查')
        self.cubes=[]
        for key,e in self.elements.items():
            if e.get('type','cube')!='cube' or not e.get('visibility',True):continue
            o=e.get('origin',ZERO)
            r=rot(e.get('rotation',ZERO))
            pad=e.get('inflate',0)
            span=[(a-pad,b+pad) for a,b in zip(e['from'],e['to'])]
            points=[(x,y,z) for x in span[0] for y in span[1] for z in span[2]]
            self.cubes.append((self.parents[key],[add(o,apply(r,sub(q,o))) for q in points],e.get('faces',{})))
        if not self.cubes:raise ValueError('没有可见方块')

    def transforms(self,t):
        local={}
        for key,ch,keys in self.keys:
            if ch in ('position','rotation','scale'):
                if key not in self.groups: raise ValueError('仅支持分组轨道')
                local[key,ch]=sample(keys,t)
        transforms={None:(IDENTITY,ZERO,True)}
        for key in self.order:
            g=self.groups[key]
            m,p,vis=transforms[self.parents[key]]
            origin=g.get('origin',ZERO)
            shift=local.get((key,'position'),ZERO)
            spin=add(g.get('rotation',ZERO),local.get((key,'rotation'),ZERO))
            size=local.get((key,'scale'),(1,1,1))
            r=mm(m,rot(spin))
            r=tuple(tuple(x*y for x,y in zip(row,size)) for row in r)
            pos=add(p,sub(apply(m,add(origin,shift)),apply(r,origin)))
            transforms[key]=(r,pos,vis and g.get('visibility',True) and max(map(abs,size))>1e-6)
        return transforms

    def vertices(self,t):
        transforms=self.transforms(t)
        for key,points,faces in self.cubes:
            m,p,vis=transforms[key]
            if vis:yield [add(apply(m,q),p) for q in points],faces

    def render(self,view='hero',width=1000,height=500,t=0,fit=None):
        az,el=map(radians,VIEWS[view])
        basis=((sin(az),0,cos(az)),(-cos(az)*sin(el),-cos(el),sin(az)*sin(el)),
               (-cos(az)*cos(el),sin(el),sin(az)*cos(el)))
        boxes=[([apply(basis,q) for q in vs],fs) for vs,fs in self.vertices(t)]
        if not boxes:raise ValueError('当前帧没有可见方块')
        if fit is None:
            x,y,_=zip(*(p for pts,_ in boxes for p in pts))
            fit=((max(x)+min(x))/2,(max(y)+min(y))/2,
                 .86*min(width/max(.01,max(x)-min(x)),height/max(.01,max(y)-min(y))))
        cx,cy,s=fit
        im=Image.new('RGB',(width,height))
        draw=ImageDraw.Draw(im)
        for j in range(height):
            a=int(15*(1-j/height))
            draw.line((0,j,width,j),fill=(21+a,31+a,44+a))
        pixels=im.load()
        depth=[-float('inf')]*(width*height)
        glass={}
        for points,fs in boxes:
            pts=[((x-cx)*s+width/2,(y-cy)*s+height/2,z*s) for x,y,z in points]
            for side,idx in FACES.items():
                f=fs.get(side,{})
                ti=f.get('texture')
                if ti is None and self.maps:continue
                a,b,_,d=[pts[i] for i in idx]
                ux,uy,uz=sub(b,a)
                vx,vy,vz=sub(d,a)
                area=ux*vy-uy*vx
                # The face vertex order can differ for top and bottom.
                if abs(area)<1e-7:continue
                x,y,z=a
                nx=(uy*vz-uz*vy)/area
                ny=(uz*vx-ux*vz)/area
                light=.79+.34*max(0,(.66-.34*nx-.65*ny)/(1+nx*nx+ny*ny)**.5)
                if ti is not None:
                    tex,bitmap,sx,sy=self.maps[ti]
                    x0,y0,x1,y1=f['uv']
                    turns=(int(f.get('rotation',0))//90)%4
                for j in range(max(0,floor(min(y,y+vy,y+uy,y+uy+vy))),
                               min(height,ceil(max(y,y+vy,y+uy,y+uy+vy)))):
                    row=j*width
                    for i in range(max(0,floor(min(x,x+ux,x+vx,x+ux+vx))),
                                   min(width,ceil(max(x,x+ux,x+vx,x+ux+vx)))):
                        u=((i+.5-x)*vy-(j+.5-y)*vx)/area
                        if not 0<=u<=1:continue
                        v=((j+.5-y)*ux-(i+.5-x)*uy)/area
                        if not 0<=v<=1:continue
                        zz=z+uz*u+vz*v
                        if zz<=depth[row+i]:continue
                        color=(188,200,205,255)
                        if ti is not None:
                            for _ in range(turns):u,v=v,1-u
                            tx=int((x0+u*(x1-x0))*sx)
                            ty=int((y0+v*(y1-y0))*sy)
                            color=bitmap[tx%tex.width,ty%tex.height]
                            if not color[3]:continue
                        rgb=tuple(min(255,int(c*light)) for c in color[:3])
                        if color[3]<255:
                            if row+i not in glass or zz>glass[row+i][0]:
                                glass[row+i]=zz,color[3]/255,rgb
                        else:
                            depth[row+i]=zz
                            pixels[i,j]=rgb
        for n,(z,alpha,rgb) in glass.items():
            if z>depth[n]:
                xy=n%width,n//width
                pixels[xy]=tuple(round(a*alpha+b*(1-alpha)) for a,b in zip(rgb,pixels[xy]))
        return im,fit

def sheet(d):
    scene=Scene(d)
    result=Image.new('RGB',(1440,920),'#101923')
    draw=ImageDraw.Draw(result)
    draw.text((38,22),'BLOCKBENCH   /   MODEL STUDY',fill='#6de3d2',font=ImageFont.load_default(23))
    draw.text((1402,22),'%d CUBES    /    %d GROUPS'%(len(scene.cubes),len(scene.groups)),
              anchor='rt',fill='#cbd4de',font=ImageFont.load_default(19))
    for view,x,y,w,h in [('hero',24,76,912,490),('front',948,76,468,490),
                         ('side',24,578,690,318),('top',726,578,690,318)]:
        result.paste(scene.render(view,w,h)[0],(x,y))
        draw.text((x+15,y+12),view.upper(),fill='#adbbc9',font=ImageFont.load_default(16))
    return result

def motion(d,clip,path,fps=18,view='hero',start=0,end=None):
    scene=Scene(d,clip)
    end=scene.duration if end is None else end
    if not 0<=start<end<=scene.duration or not 1<=fps<=60:
        raise ValueError('请检查动画区间与帧率')
    count=ceil((end-start)*fps)
    if count>360:raise ValueError('超过 360 帧，请分段预览')
    _,fit=scene.render(view,640,360,start)
    fit=(*fit[:2],fit[2]*.88)
    frames=[]
    for i in range(count):
        t=start+i/fps
        img,_=scene.render(view,640,360,t,fit)
        draw=ImageDraw.Draw(img)
        draw.text((18,14),f'{t:.3f} s',font=ImageFont.load_default(18),fill='#73e3d5')
        draw.rectangle((0,356,round(640*(i+1)/count),359),fill='#73e3d5')
        frames.append(img.quantize(colors=128))
    with path.open('xb') as f:
        frames[0].save(f,format='GIF',save_all=True,append_images=frames[1:],loop=0,
                       duration=[10*(round((i+1)*100/fps)-round(i*100/fps)) for i in range(count)])
