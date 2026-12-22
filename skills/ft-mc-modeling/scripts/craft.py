"""Small authoring API for an original, uncompressed Blockbench free model."""
import base64
from io import BytesIO
import json
from math import ceil
from pathlib import Path
from uuid import uuid4
from PIL import Image, ImageColor
from inspect_asset import check

ZERO=(0,0,0)
def uid():
    return str(uuid4())

def slot_runs(width,height,pitch=5,step=3,margin=2,mirror=False):
    """Whole slanted shadow/highlight pairs only. No clipped first or last groove."""
    if pitch<3 or step<1 or margin<0:
        raise ValueError('斜纹间距、斜率或边距无效')
    rows=height-2*margin
    if rows<=0:return
    span=(rows-1)//step+2
    count=1+(width-2*margin-span)//pitch
    if count<=0:return
    start=(width-span-(count-1)*pitch)//2
    for i in range(count):
        for j in range(rows):
            x=start+i*pitch+j//step
            yield (width-2-x if mirror else x),margin+j


def paint(color, pattern, face, width, height):
    """Use a single-pixel gutter. Detailing is in texels, independent from world size."""
    rgb=ImageColor.getrgb(color)
    tile=Image.new('RGBA',(width+2,height+2))
    shade={'up':14,'down':-20,'north':-8,'south':-12}.get(face,0)
    for j in range(-1,height+1):
        for i in range(-1,width+1):
            x=max(0,min(i,width-1))
            y=max(0,min(j,height-1))
            tone=shade
            if pattern!='flat':
                if y==0 and height>=3: tone+=24
                elif y==height-1 and height>=3: tone-=18
                if width>=5 and x in (0,width-1): tone-=9
                if pattern=='rib' and 0<y<height-1:
                    tone+=(-20,9,0,0)[y%4]
                if pattern=='crosshatch' and 1<x<width-2 and 1<y<height-2:
                    # A recessed border, a staggered high point and two cut directions.
                    u,v=(x+y)%6,(x-y)%6
                    if x in (2,width-3) or y in (2,height-3):tone-=22
                    elif not u or not v:tone-=18
                    elif u==1 or v==1:tone+=10
                if pattern=='metal' and y==1: tone+=11
                if pattern=='panel' and width>9 and height>6:
                    if x in (2,width-3) and y in (2,height-3): tone-=52
                    if y==height-3 and 4<=x<width-4: tone-=14
            tile.putpixel((i+1,j+1),tuple(max(0,min(255,c+tone)) for c in rgb)+(255,))
    if pattern=='slot':
        for x,y in slot_runs(width,height,mirror=face=='west'):
            for i,delta in enumerate((-26,12)):
                tile.putpixel((x+1+i,y+1),tuple(max(0,min(255,c+shade+delta)) for c in rgb)+(255,))
    return tile

class Model:
    def __init__(self,name,density=3):
        self.density=density
        self.data=dict(meta=dict(format_version='5.0',model_format='free',box_uv=False),
                       name=name,model_identifier=name,groups=[],elements=[],outliner=[],
                       textures=[],animations=[])
        self.groups={}
        self.tiles={}

    def group(self,name,origin=ZERO,parent=None):
        if name in self.groups: raise ValueError('重复分组 '+name)
        key=uid()
        node=dict(uuid=key,children=[])
        (self.data['outliner'] if parent is None else self.groups[parent]['children']).append(node)
        self.groups[name]=node
        self.data['groups'].append(dict(uuid=key,name=name,origin=list(origin),rotation=list(ZERO),
            children=[],visibility=True,export=True,locked=False,isOpen=False))
        return name

    def box(self,group,name,center,size,color,pattern='edge',rotation=ZERO,pivot=None,face_styles=None):
        if len(size)!=3 or min(size)<=0: raise ValueError(name)
        key=uid()
        xyz=[max(1,ceil(i*self.density)) for i in size]
        faces={}
        for face,a,b in [('west',2,1),('east',2,1),('north',0,1),('south',0,1),('up',0,2),('down',0,2)]:
            tone,style=(face_styles or {}).get(face,(color,pattern))
            spec=(tone,style,face,xyz[a],xyz[b])
            if spec not in self.tiles: self.tiles[spec]=[]
            item=dict(texture=0)
            self.tiles[spec].append(item)
            faces[face]=item
        item=dict(name=name,uuid=key,type='cube',origin=list(center if pivot is None else pivot),
                  rotation=list(rotation),faces=faces,box_uv=False,autouv=0,visibility=True,export=True)
        for field,sign in [('from',-1),('to',1)]:
            item[field]=[round(c+sign*s/2,6) for c,s in zip(center,size)]
        self.data['elements'].append(item)
        self.groups[group]['children'].append(key)
        return key

    def clip(self,name,seconds,channels,loop='once',fps=60):
        """channels is a list of (group, channel, [(seconds, (x, y, z)), ...])."""
        anim=dict(name='animation.'+self.data['name']+'.'+name,length=seconds,uuid=uid(),
                  snapping=fps,loop=loop,override=False,animators={})
        for group,channel,samples in channels:
            key=self.groups[group]['uuid']
            track=anim['animators'].setdefault(key,dict(name=group,type='bone',keyframes=[]))
            for t,xyz in samples:
                track['keyframes'].append(dict(channel=channel,uuid=uid(),time=t,
                    interpolation='linear',data_points=[dict(zip('xyz',map(str,xyz)))]))
        self.data['animations'].append(anim)

    def finish(self):
        tiles=sorted(self.tiles,key=lambda s:(-s[-1],-s[-2]))
        side=64
        while side<=4096:
            x=y=h=0
            layout=[]
            for spec in tiles:
                w,hh=spec[-2:]
                if x+w+2>side:
                    x=0
                    y+=h
                    h=0
                if w+2>side or y+hh+2>side: break
                layout.append((x,y,spec))
                h=max(h,hh+2)
                x+=w+2
            else: break
            side*=2
        if side>4096: raise ValueError('图集超限，请降低纹理密度或拆分贴图')
        atlas=Image.new('RGBA',(side,side))
        for x,y,spec in layout:
            atlas.paste(paint(*spec),(x,y))
            for item in self.tiles[spec]:
                item['uv']=[x+1,y+1,x+1+spec[-2],y+1+spec[-1]]
        data=BytesIO()
        atlas.save(data,format='PNG')
        self.data['resolution']=dict(width=side,height=side)
        self.data['textures']=[dict(name='surface.png',uuid=uid(),id='0',path='',mode='bitmap',
            internal=True,visible=True,width=side,height=side,uv_width=side,uv_height=side,
            source='data:image/png;base64,'+base64.b64encode(data.getvalue()).decode())]
        check(self.data,True)
        return self.data

    def save(self,path):
        model=self.finish()
        with Path(path).open('x',encoding='utf8') as out:
            json.dump(model,out,ensure_ascii=False,allow_nan=False,separators=(',',':'))
