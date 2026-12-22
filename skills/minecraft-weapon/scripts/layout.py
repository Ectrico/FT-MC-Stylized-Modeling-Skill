"""Unnormalized rest-pose comparison. One grid for both files and both projections."""
from math import floor, ceil, log10, isfinite
from PIL import Image, ImageChops, ImageDraw, ImageFont

from geometry import static_scene, bedrock
from inspect_asset import load
from preview import apply, add, FACES, ZERO


def measure(path, groups, identifier):
    if path.name.lower().endswith('.geo.json'):
        d = bedrock(load(path),identifier)
    elif path.suffix.lower() == '.bbmodel':
        if identifier is not None:
            raise ValueError('只有 geo.json 可选择几何体标识')
        d = load(path)
    else:
        raise ValueError('layout 需要方块 bbmodel 或单个 Bedrock geo.json')
    scene = static_scene(d, groups)
    boxes = [pts for pts, _ in scene.vertices(0)]
    if not boxes:
        raise ValueError('选择范围内没有可见方块')
    fields = list(zip(*(p for box in boxes for p in box)))
    if not all(isfinite(x) for column in fields for x in column):
        raise ValueError('坐标非有限数')
    low, high = [min(v) for v in fields], [max(v) for v in fields]
    pivots = []
    matrices = scene.transforms(0)
    for key in scene.order:
        g = scene.groups[key]
        selected = g['name'] in groups if groups else scene.parents[key] is None
        if selected:
            m, offset, visible = matrices[key]
            pivot = add(apply(m, g.get('origin', ZERO)), offset)
            pivots.append(dict(group=g['name'], xyz=list(pivot), visible=visible))
    return dict(file=path.name, geometry_id=identifier, groups=list(groups), cubes=len(boxes), min_xyz=low, max_xyz=high,
                size_xyz=[b-a for a,b in zip(low,high)], pivots=pivots), boxes


def diagram(items):
    # Include the origin. Independent fitting would hide position and scale errors.
    lo = [min([0]+[m['min_xyz'][i] for m,_ in items]) for i in range(3)]
    hi = [max([0]+[m['max_xyz'][i] for m,_ in items]) for i in range(3)]
    dx, dy, dz = [b-a for a,b in zip(lo,hi)]
    if not 0 < max(dx,dy,dz) < float('inf'):
        raise ValueError('模型范围无效')
    width = 1280
    scale = min(1140/max(.001,dz), 610/max(.001,dx,dy))
    height = max(220,ceil(max(dx,dy)*scale)+72)
    tick = 10**floor(log10(80/scale))
    step = next(k*tick for k in (1,2,5,10) if k*tick*scale >= 65)
    art = Image.new('RGB',(width,2*height+174),'#f6f8fa')
    pen = ImageDraw.Draw(art)
    ink, gray = '#18344a','#587082'
    colors = ['#097d79','#cf5d28','#253d55']
    def text(x,y,msg,size=16,color=ink,anchor='lm'):
        pen.text((x,y),msg,font=ImageFont.load_default(size),fill=color,anchor=anchor)
    text(36,33,'REST POSE    /    BLOCKBENCH',23)
    text(width-36,33,f'GRID   {step:g}     /     SAME SCALE',17,gray,'rm')
    for i,label in enumerate(['MODEL','SAMPLE','OVERLAP'] if len(items)==2 else ['MODEL']):
        x = (36,235,440)[i]
        pen.rectangle((x,63,x+20,81),colors[i])
        text(x+32,72,label)
    text(width-36,72,'ORIGIN    (0, 0, 0)',16,gray,'rm')
    for j,axis in enumerate((1,0)):
        y = 124+j*(height+36)
        u = width/2-(lo[2]*scale+hi[2]*scale)/2
        v = height/2+(lo[axis]*scale+hi[axis]*scale)/2
        text(36,y-15,('SIDE     +Y','TOP      +X')[j],17)
        text(width-36,y-15,'+Z  >',17,gray,'rm')
        pen.rectangle((36,y,width-36,y+height),fill='#e9eff4')
        for i in range(ceil((70-u)/(scale*step)),floor((width-70-u)/(scale*step))+1):
            x = round(u+i*step*scale)
            pen.line((x,y,x,y+height-23),fill='#ccd7e0')
            text(x,y+height-13,f'{i*step:g}',14,gray,'mm')
        for i in range(ceil((v-height+25)/(scale*step)),floor((v-8)/(scale*step))+1):
            h = y+round(v-i*step*scale)
            pen.line((63,h,width-36,h),fill='#ccd7e0')
            text(58,h,f'{i*step:g}',14,gray,'rm')
        masks = []
        for i,(_,boxes) in enumerate(items):
            mask = Image.new('1',(width,height))
            draw = ImageDraw.Draw(mask)
            for box in boxes:
                pts = [(round(u+p[2]*scale),round(v-p[axis]*scale)) for p in box]
                for face in FACES.values():
                    draw.polygon([pts[k] for k in face],fill=1)
            art.paste(colors[i],(0,y,width,y+height),mask)
            masks.append(mask)
        if len(masks)==2:
            art.paste(colors[2],(0,y,width,y+height),ImageChops.logical_and(*masks))
        for x in range(66,width-40,10):
            pen.line((x,y+v,x+5,y+v),fill='#92a7b7')
        for h in range(y+2,y+height-24,10):
            pen.line((u,h,u,h+5),fill='#92a7b7')
        pen.ellipse((u-5,y+v-5,u+5,y+v+5),fill='#ffcb59',outline=ink,width=2)
    return art


def review(file, groups=(), sample=None, sample_groups=(), out=None, geometry_id=None, sample_id=None):
    if (sample_groups or sample_id is not None) and not sample:
        raise ValueError('--sample-group 或 --sample-id 需要 --sample')
    items = [measure(file,groups,geometry_id)]
    result = dict(frame='Blockbench XYZ, static, original units',model=items[0][0])
    if sample:
        items.append(measure(sample,sample_groups,sample_id))
        result['sample'] = items[1][0]
    if out:
        if out.suffix.lower()!='.png':
            raise ValueError('坐标对照图使用 .png 扩展名')
        image = diagram(items)
        with out.open('xb') as f:
            image.save(f,format='PNG')
        result['overlay'] = str(out.resolve())
    return result
