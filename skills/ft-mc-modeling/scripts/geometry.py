"""Static visual QA. Coordinates are longitudinal, transverse, vertical in % of overall length."""
from pathlib import Path
from math import isfinite, ceil
import re
import json
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw, ImageFont, ImageChops
from complexity import breakdown
from inspect_asset import load, texture, digest, geometries
from preview import Scene, FACES

DEFAULT_CUTS=(5,15,28,37,45,55,65,75,86,95)
CAP=500000

def obj_faces(path):
    """OBJ positions and planar convex polygons. Materials do not affect silhouette."""
    pts=[]
    with path.open(encoding='utf-8-sig',errors='replace') as source:
        for no,line in enumerate(source,1):
            fields=line.partition('#')[0].split()
            if not fields: continue
            if fields[0]=='v':
                point=tuple(map(float,fields[1:4]))
                if len(point)!=3 or not all(map(isfinite,point)) or len(pts)>=1500000:
                    raise ValueError(f'OBJ 顶点错误或过多，第 {no} 行')
                pts.append(point)
            if fields[0]!='f':continue
            face=[]
            for field in fields[1:]:
                n=int(field.split('/')[0])
                if not n or not -len(pts)<=n<=len(pts): raise ValueError(f'OBJ 索引错误，第 {no} 行')
                face.append(pts[n-1 if n>0 else n])
            if len(face)<3:raise ValueError(f'OBJ 面错误，第 {no} 行')
            if len(face)>3:
                # A triangle fan can silently fill notches in concave faces.
                normals=[]
                for i,c in enumerate(face):
                    a,b=face[i-2],face[i-1]
                    x,y,z=(q-p for p,q in zip(a,b))
                    u,v,w=(q-p for p,q in zip(b,c))
                    normals.append((y*w-z*v,z*u-x*w,x*v-y*u))
                axis=max(range(3),key=lambda j:max(abs(n[j]) for n in normals))
                turns=[n[axis] for n in normals]
                if min(turns)<0<max(turns):
                    raise ValueError(f'OBJ 有凹多边形，请先三角化，第 {no} 行')
            for i in range(2,len(face)):yield face[0],face[i-1],face[i]

def select_geometry(data,identifier=None):
    matches=geometries(data)
    if identifier is not None:
        matches=[g for g in matches if g.get('description',{}).get('identifier')==identifier]
    if len(matches)!=1:
        raise ValueError('需唯一几何体，先 inspect 查看标识，再指定 --geometry-id 或 --sample-id')
    return matches[0]

def bedrock(data,identifier=None):
    bones=select_geometry(data,identifier)['bones']
    nodes={b['name']:dict(uuid='bone'+str(i),children=[]) for i,b in enumerate(bones)}
    if len(bones)!=len(nodes):raise ValueError('骨骼重名')
    roots=[];groups=[];elements=[]
    def transform(item):
        x,y,z=item.get('pivot',(0,0,0))
        a,b,c=item.get('rotation',(0,0,0))
        return dict(origin=[-x,y,z],rotation=[-a,-b,c])
    for bone in bones:
        node=nodes[bone['name']]
        if bone.get('poly_mesh'):raise ValueError('含网格，请导出为 OBJ')
        target=nodes[bone['parent']]['children'] if bone.get('parent') else roots
        target.append(node)
        groups.append(dict(name=bone['name'],uuid=node['uuid'],**transform(bone)))
        for cube in bone.get('cubes',[]):
            x,y,z=cube['origin']
            w,h,l=cube['size']
            key='cube'+str(len(elements))
            node['children'].append(key)
            item=dict(uuid=key,to=[-x,y+h,z+l],inflate=cube.get('inflate',bone.get('inflate',0)),**transform(cube))
            item['from']=[-x-w,y,z]
            elements.append(item)
    return dict(elements=elements,groups=groups,outliner=roots)

def static_scene(d,groups=()):
    if any(e.get('type')=='mesh' and e.get('visibility',True) for e in d['elements']):
        raise ValueError('含网格元素的工程请先将可见网格导出为 OBJ')
    # Static study also works with external textures and unpreviewable animation tracks.
    scene=Scene(dict(d,animations=[],textures=[],elements=[dict(e,faces={}) for e in d['elements']]))
    if groups:
        nodes={u for u,g in scene.groups.items() if g['name'] in groups}
        names={scene.groups[u]['name'] for u in nodes}
        if names!=set(groups) or len(nodes)!=len(names):raise ValueError('指定的组不存在或重名')
        for u in scene.order:
            if scene.parents[u] in nodes:nodes.add(u)
        scene.cubes=[c for c in scene.cubes if c[0] in nodes]
    return scene

def static_corners(d,groups=(),*,direct=False):
    """World corners by element UUID. Keep identity across hidden parents and repeated names."""
    scene=static_scene(d,groups)
    if direct and groups:
        allowed={u for u,g in scene.groups.items() if g['name'] in groups}
        scene.cubes=[c for c in scene.cubes if c[0] in allowed]
    # static_scene gives every element its own empty face map, retained by Scene.vertices.
    keys={id(e['faces']):key for key,e in scene.elements.items()}
    return {keys[id(faces)]:points for points,faces in scene.vertices(0)}


def profile_report(corners,faces,profile,z0,z1):
    """Check adjacent visible quads against specified XY edges at BOTH world Z planes."""
    from itertools import permutations
    from math import dist
    if not faces or len(profile)!=len(faces)+1 or not z0<z1:
        raise ValueError('每段需指定一个外表面和两个端点，按前后顺序提供端面位置')
    edges=[]
    joins=[]
    previous=None
    for (key,face),a,b in zip(faces,profile,profile[1:]):
        if key not in corners or face not in FACES or a==b:
            raise ValueError('检查可见块、面名和轮廓点')
        expected=[(*p,z) for z in (z0,z1) for p in (a,b)]
        actual=[corners[key][i] for i in FACES[face]]
        def error(order):
            return max(dist(x,y) for x,y in zip(order,expected))
        # Winding and local edge orientation can differ between adjacent cubes.
        order=min(permutations(actual),key=error)
        edges.append(dict(uuid=key,face=face,corner_error=error(order),
                          front_error=max(abs(p[2]-z0) for p in order[:2]),
                          back_error=max(abs(p[2]-z1) for p in order[2:])))
        if previous:
            joins.append(dict(point=a,front_gap=dist(previous[1],order[0]),
                              back_gap=dist(previous[3],order[2])))
        previous=order
    return dict(edges=edges,joins=joins)


def front_hits(corners,x,y):
    """First Z per intersected solid cube, looking along +Z. Ignores UV transparency."""
    hits=[]
    for key,points in corners.items():
        depths=[]
        for i,j,_,k in FACES.values():
            a,b,c=(points[v] for v in (i,j,k))
            ux,uy,uz=(q-p for p,q in zip(a,b))
            vx,vy,vz=(q-p for p,q in zip(a,c))
            det=ux*vy-uy*vx
            if abs(det)<1e-14:continue
            s=((x-a[0])*vy-(y-a[1])*vx)/det
            t=(ux*(y-a[1])-uy*(x-a[0]))/det
            if -1e-9<=s<=1+1e-9 and -1e-9<=t<=1+1e-9:
                depths.append(a[2]+s*uz+t*vz)
        if depths:hits.append((min(depths),key))
    return sorted(hits)


def support_report(d,base,groups,steps=9,tolerance=1e-5):
    """Sample a horizontal bottom face against the upper envelope of its support groups."""
    if not groups or type(steps)!=int or not 2<=steps<=65 or tolerance<0:
        raise ValueError('指定下方承托组、每边 2 至 65 个采样点及非负容差')
    seat=static_corners(d,groups,direct=True)
    corners=static_corners(d).get(base)
    if base in seat or not seat or corners is None:
        raise ValueError('待测底座必须可见，且独立于承托组')
    a,b,_,c=(corners[i] for i in FACES['down'])
    if any(abs(corners[i][1]-a[1])>tolerance for i in FACES['down']) or corners[3][1]<=a[1]:
        raise ValueError('先将底面转至水平且朝下')
    below={k:[(x,z,-y) for x,y,z in pts] for k,pts in seat.items()}
    offsets=[.001+.998*i/(steps-1) for i in range(steps)]
    missing=separated=0
    gap=penetration=0
    for u in offsets:
        for v in offsets:
            x,z=(a[i]+u*(b[i]-a[i])+v*(c[i]-a[i]) for i in (0,2))
            hits=front_hits(below,x,z)
            if not hits:
                missing+=1
                continue
            delta=a[1]+hits[0][0]
            separated+=int(delta>tolerance)
            gap=max(gap,delta)
            penetration=max(penetration,-delta)
    return dict(samples=steps**2,unseated=missing+separated,missing=missing,
                max_gap=gap,max_penetration=penetration)


def bb_faces(d,groups=()):
    for points,_ in static_scene(d,groups).vertices(0):
        for a,b,c,e in FACES.values():
            yield points[a],points[b],points[c]
            yield points[c],points[e],points[a]

def geometry(path,axes=None,parts=(),groups=(),model=None,geometry_id=None):
    path=Path(path)
    ext=path.suffix.lower()
    if parts and ext not in ('.gma','.glb'):raise ValueError('--part 仅用于 GMA 或 GLB')
    geo=path.name.lower().endswith('.geo.json')
    if geometry_id is not None and not geo:raise ValueError('--geometry-id 仅用于 geo.json')
    if groups and ext!='.bbmodel' and not geo:raise ValueError('--group 仅用于方块模型')
    if ext=='.bbmodel':faces=bb_faces(model if model is not None else load(path),groups)
    elif geo:faces=bb_faces(bedrock(load(path),geometry_id),groups)
    elif ext=='.obj':faces=obj_faces(path)
    elif ext=='.glb':
        from glb import Asset
        faces=Asset(path,parts).faces()
    elif ext=='.gma':
        from source_mesh import mesh
        faces=mesh(path,parts)
    else:raise ValueError('几何分析需要 GLB、GMA、OBJ、geo.json 或未压缩的方块 bbmodel')
    axes=axes or ('-x,y,z' if ext=='.gma' else 'z,x,y')
    fields=axes.lower().split(',')
    if len(fields)!=3 or not all(re.fullmatch('[+-]?[xyz]',s) for s in fields) or len({s[-1] for s in fields})!=3:
        raise ValueError('请按长、宽、高给出三个不同坐标轴，如 --axes=-x,y,z')
    (a,sa),(b,sb),(c,sc)=[('xyz'.index(s[-1]),-1 if s.startswith('-') else 1) for s in fields]
    triangles=[]
    for tri in faces:
        if len(triangles)>=CAP:raise ValueError('三角面超过 50 万，请选择局部或简化参考')
        triangles.append(tuple((p[a]*sa,p[b]*sb,p[c]*sc) for p in tri))
    if not triangles:raise ValueError('没有可用的三角面，请检查可见性或部件选择')
    bounds=[(min(p[i] for t in triangles for p in t),max(p[i] for t in triangles for p in t)) for i in range(3)]
    sizes=[hi-lo for lo,hi in bounds]
    if not all(map(isfinite,sizes)) or sizes[0]<=1e-8 or max(sizes)>20*sizes[0]:
        raise ValueError('请复查长轴方向、比例或隐藏远离主体的物件')
    x0=bounds[0][0]
    y0,z0=[(lo+hi)/2 for lo,hi in bounds[1:]]
    scale=100/sizes[0]
    norm=[tuple(((x-x0)*scale,(y-y0)*scale,(z-z0)*scale) for x,y,z in t) for t in triangles]
    info=dict(file=path.name,axes=axes,triangles=len(norm),size=[round(x,6) for x in sizes],
              origin=[x0,y0,z0],parts=list(parts),groups=list(groups))
    if geometry_id is not None:info['geometry_id']=geometry_id
    return norm,info

def cut(tris,x):
    lines=[]
    for tri in tris:
        a,b,c=tri
        if x<min(a[0],b[0],c[0]) or x>=max(a[0],b[0],c[0]):continue
        points=[]
        for p,q in ((a,b),(b,c),(c,a)):
            if (p[0]>x)==(q[0]>x):continue
            u=(x-p[0])/(q[0]-p[0])
            points.append((p[1]+(q[1]-p[1])*u,p[2]+(q[2]-p[2])*u))
        if len(points)==2 and points[0]!=points[1]:lines.append(points)
    return lines

def bounds(lines):
    if not lines:return None
    y,z=zip(*(p for line in lines for p in line))
    return min(y),min(z),max(y),max(z)

def dimensions(lines):
    box=bounds(lines)
    if box is None:return None
    a,b,c,d=box
    # Sample both outer walls at five heights. Internal cube boundaries don't enlarge them.
    walls=[]
    for s in (.05,.25,.5,.75,.95):
        z=b+(d-b)*s
        ys=[y0+(y1-y0)*(z-z0)/(z1-z0) for (y0,z0),(y1,z1) in lines if (z0>z)!=(z1>z)]
        walls.append([round(min(ys),4),round(max(ys),4)] if ys else None)
    return dict(width=round(c-a,5),height=round(d-b,5),bounds=[round(v,4) for v in box],walls=walls)

def form(lines):
    """Envelope from both orthogonal scan directions, scaled to isolate shape from size."""
    bb=bounds(lines)
    if not bb:return None
    y0,z0,y1,z1=bb
    if min(y1-y0,z1-z0)<1e-7:return None
    result=[]
    for axis in [0,1]:
        for i in range(20):
            x=bb[axis]+(bb[axis+2]-bb[axis])*(i+.5)/20
            hits=[a[1-axis]+(x-a[axis])/(b[axis]-a[axis])*(b[1-axis]-a[1-axis])
                  for a,b in lines if (a[axis]>x)!=(b[axis]>x)]
            result.append((max(hits)-min(hits))/(bb[3-axis]-bb[1-axis]) if hits else 0)
    return result

def sections(ref,model,stations):
    rows=[];drawings=[]
    for x in stations:
        left=cut(ref,x) if ref else []
        right=cut(model,x) if model else []
        origin,now=dimensions(left),dimensions(right)
        row=dict(at=x,reference=origin,model=now)
        if origin and now:
            for key in ('width','height'):
                if origin[key]>0:row[key+'_change_pct']=round(100*(now[key]/origin[key]-1),1)
            a,b=form(left),form(right)
            if a and b:row['shape_delta']=round(sum(abs(q-r) for q,r in zip(a,b))/len(a),4)
        rows.append(row)
        drawings.append((x,left,right))
    return rows,drawings

def projection(tris,axis,scale,height):
    image=Image.new('L',(int(100*scale)+16,height),0)
    draw=ImageDraw.Draw(image)
    sign=-1 if axis==2 else 1
    for tri in tris:
        draw.polygon([(round(8+p[0]*scale),round(height/2+sign*p[axis]*scale)) for p in tri],fill=255)
    return image

def holes(im,scale):
    """Connected background runs. Ignore the exterior and single-pixel raster noise."""
    w,h=im.size
    records=[];prev=[]
    def find(r):
        while records[r][0]!=r:
            records[r][0]=records[records[r][0]][0]
            r=records[r][0]
        return r
    for y in range(h):
        row=im.crop((0,y,w,y+1)).tobytes()
        cur=[];j=0
        for match in re.finditer(b'\x00+',row):
            l,r=match.span()
            while j<len(prev) and prev[j][1]<=l:j+=1
            k=j
            parents=set()
            while k<len(prev) and prev[k][0]<r:
                parents.add(find(prev[k][2]))
                k+=1
            if parents:
                root=min(parents)
                a=records[root]
                for other in parents-{root}:
                    b=records[other];b[0]=root
                    a[1]=min(a[1],b[1]);a[2]=max(a[2],b[2]);a[3]=min(a[3],b[3]);a[5]+=b[5]
                a[1]=min(a[1],l);a[2]=max(a[2],r);a[4]=y+1;a[5]+=r-l
            else:
                root=len(records)
                if root>100000:raise ValueError('投影噪点过多，请隔离单个模型')
                records.append([root,l,r,y,y+1,r-l])
            cur.append((l,r,root))
        prev=cur
    regions=[]
    for i,(root,l,r,t,b,area) in enumerate(records):
        if root!=i or not l or not t or r==w or b==h or area<10:continue
        regions.append(dict(start=round((l-8)/scale,3),end=round((r-8)/scale,3),
                    area=round(area/scale**2,5),height=round((b-t)/scale,3),
                    center=round(((b+t)-h)/(2*scale),3)))
    return sorted(regions,key=lambda r:r['start'])

def unmatched(old,new,changed=None):
    # Match by longitudinal overlap and vertical proximity. A possible match is not proof.
    remaining=list(new)
    lost=[]
    for a in sorted(old,key=lambda r:-r['area']):
        def score(b):
            overlap=min(a['end'],b['end'])-max(a['start'],b['start'])
            if overlap<0 or abs(a['center']-b['center'])>max(a['height'],b['height'])/2+.5:return 0
            return overlap/max(a['end']-a['start'],b['end']-b['start'],.01)
        best=max(remaining,key=score,default=None)
        if best and score(best)>.25:
            remaining.remove(best)
            if changed is not None and a['area']>=.5:
                delta=100*(best['area']/a['area']-1)
                if abs(delta)>=25:
                    changed.append(dict(start=a['start'],end=a['end'],area_change_pct=round(delta,2),
                                        reference_area=a['area'],model_area=best['area']))
        else:lost.append(a)
    return lost,remaining

def open_notches(reference,candidate,scale):
    """Flag new narrow recesses connected to the exterior on either long edge."""
    width,height=candidate.size
    def profiles(image):
        transposed=image.transpose(Image.Transpose.TRANSPOSE)
        limits=[transposed.crop((0,x,height,x+1)).getbbox() for x in range(width)]
        # Depth is positive toward the interior on both sides of the silhouette.
        return [[(b[0] if side==0 else height-b[2]) if b else None
                 for b in limits] for side in (0,1)]
    result=[]
    jump=max(2,ceil(.35*scale))
    depth=max(3,ceil(.6*scale))
    span=max(2,round(1.25*scale))
    margin=max(1,round(.5*scale))
    for side,(old,new) in enumerate(zip(profiles(reference),profiles(candidate))):
        stop=0
        for start in range(1,width-1):
            left=new[start-1]
            if start<stop or left is None or new[start] is None or new[start]-left<jump:
                continue
            peak=new[start]
            best=None
            for end in range(start+1,min(width,start+span+1)):
                if new[end] is None:break
                if best and new[end]-new[end-1]>=jump:break
                peak=max(peak,new[end])
                base=max(left,new[end])
                if new[end-1]-new[end]<jump or peak-base<depth:continue
                # Ignore a similar feature in the reference even if shifted a little.
                region=old[max(0,start-margin):end+margin]
                if None in region or peak-max(region)<depth/2:break
                if not best or peak-base>best[0]:best=(peak-base,end,base)
            if best:
                distance,stop,base=best
                center=(base+distance/2-height/2)/scale
                result.append(dict(start=round((start-8)/scale,3),end=round((stop-8)/scale,3),
                                   depth=round(distance/scale,3),
                                   center=round(-center if side else center,3)))
    return sorted(result,key=lambda x:x['start'])

def measure(ref,model,axis):
    extent=max(abs(p[axis]) for geo in (ref,model) for t in geo for p in t)
    k=min(48,3200/max(1,2*extent))
    h=ceil(2*k*extent)+16
    l=projection(ref,axis,k,h);r=projection(model,axis,k,h)
    old=holes(l,k) if ref else []
    new=holes(r,k) if model else []
    item={'pixels_per_pct':round(k,3),'reference_openings':old,'model_openings':new}
    if ref and model:
        union=ImageChops.lighter(l,r).histogram()[255]
        item['overlap']=round(ImageChops.darker(l,r).histogram()[255]/max(1,union),4)
        item['changed_openings']=[]
        lost,added=unmatched(old,new,item['changed_openings'])
        item.update(missing_openings=lost,extra_openings=added,open_notches=open_notches(l,r,k))
    return item,(l,r)

def materials(d):
    images=[texture(t) for t in d.get('textures',[])]
    count=solid=0
    sample=[]
    for e in d['elements']:
        if not e.get('visibility',True) or e.get('type','cube')!='cube':continue
        for key,f in e.get('faces',{}).items():
            i=f.get('texture')
            if i is None:continue
            im=images[i];tx=d['textures'][i]
            axes=[tx.get('uv_'+axis) or d['resolution'][axis] for axis in ('width','height')]
            x,y,u,v=[round(c*im.size[j%2]/axes[j%2]) for j,c in enumerate(f['uv'])]
            x,u=sorted((x,u));y,v=sorted((y,v))
            if not (0<=x<u<=im.width and 0<=y<v<=im.height):continue
            if min(u-x,v-y)<3 or (u-x)*(v-y)<64:continue
            span=im.crop((x,y,u,v)).getextrema()
            if span[-1][0]<255:continue
            count+=1
            if all(a==b for a,b in span):
                solid+=1
                sample.append(((u-x)*(v-y),e.get('name','')+'.'+key))
    return dict(opaque_large_faces=count,flat=solid,examples=[name for _,name in sorted(sample,reverse=True)[:8]])

def review(ref,model,rows,views,paint):
    notes=[]
    if not ref:notes.append('没有原型对照，仅检查候选自身')
    for row in rows:
        if not ref or not model:continue
        x=row['at']
        for key,label in [('width_change_pct','宽度'),('height_change_pct','高度')]:
            d=row.get(key)
            if d is not None and abs(d)>12:notes.append(f'{x:g}% 处{label}变化 {d:+.1f}%')
        if row.get('shape_delta',0)>.08:notes.append(f'{x:g}% 处外轮廓截面形状差异明显')
        if bool(row['reference'])!=bool(row['model']):notes.append(f'{x:g}% 处仅有一侧截面')
    if not model:return notes
    for name,v in views.items():
        axis={'side':'侧视','top':'俯视'}[name]
        if 'overlap' in v and v['overlap']<.9:notes.append(f"{axis}轮廓重合率 {v['overlap']:.1%}，复核对齐与外形")
        for key,word in [('missing_openings','原型未匹配的开口'),('extra_openings','候选新增开口')]:
            for hole in v.get(key,[]):
                if hole['area']>=(.08 if key=='missing_openings' else .5):
                    notes.append(f"{axis}{word}，位置 {hole['start']:g}–{hole['end']:g}%")
        for hole in v.get('changed_openings',[]):
            notes.append(f"{axis} {hole['start']:g}–{hole['end']:g}% 处匹配开口的投影面积变化 {hole['area_change_pct']:+.1f}%，复查间隙连通、壁厚及转角")
        for gap in v.get('open_notches',[]):
            notes.append(f"{axis}外缘窄缺口 {gap['start']:g}–{gap['end']:g}%，核对接缝或设计留空")
        small=[a for a in v.get('extra_openings',v['model_openings']) if a['area']<.5]
        if len(small)>=3:
            notes.append(f"{axis}有 {len(small)} 个小开口，检查 {small[0]['start']:g}–{small[-1]['end']:g}% 的斜面接缝")
        elif small:notes.append(f"{axis}有 {len(small)} 个小开口，请核对是否有意镂空")
    if paint and paint['opaque_large_faces']>=5 and paint['flat']>.6*paint['opaque_large_faces']:
        notes.append('大面 UV 中纯色比例较高，复查材质层次、分色与重复图案')
    return notes

def opening_windows(views):
    """Prioritize narrow notches, then small enclosed openings. Limit repeats."""
    candidates=[]
    for index,name in enumerate(('side','top')):
        for record in views[name].get('extra_openings',[]):
            if record['area']<.5:
                x=(record['start']+record['end'])/2
                candidates.append((record['area'],index,x,record['center']))
        for record in views[name].get('open_notches',[]):
            x=(record['start']+record['end'])/2
            candidates.append((record['depth'],index,x,record['center']))
    selected=[]
    for _,i,x,y in sorted(candidates,reverse=True):
        if not any(i==k and abs(x-u)<2.4 and abs(y-v)<1.25 for k,u,v in selected):
            selected.append((i,x,y))
            if len(selected)==8:break
    return sorted(selected)

def diagram(info,masks,cuts):
    dark='#0c1723'
    panel='#152536'
    white='#edf4fc'
    gray='#a6bbcc'
    ref='#59e1c8'
    cur='#ff9f6b'
    shared='#95aab9'
    width=1500
    projection_height=[max(85,round(1340*min(0.45,r.height/r.width))) for l,r in masks]
    start=162+sum(projection_height)
    windows=opening_windows(info['views'])
    height=start+ceil(len(cuts)/4)*266+56
    if windows:height+=46+ceil(len(windows)/4)*202
    im=Image.new('RGB',(width,height),dark)
    draw=ImageDraw.Draw(im)
    def text(x,y,msg,size=18,color=gray):
        draw.text((int(x),int(y)),msg,fill=color,font=ImageFont.load_default(size))
    text(28,20,'GEOMETRY    /    STATIC REVIEW',27,white)
    for i,(label,c) in enumerate([('REFERENCE',ref),('CANDIDATE',cur),('BOTH',shared)]):
        x=900+i*202
        draw.rectangle((x,27,x+16,43),fill=c);text(x+26,25,label,17,white)
    text(28,62,'Length = 100     |     Equal scale on both axes     |     Station numbers run from front to rear')
    yy=103
    for (left,right),h,label in zip(masks,projection_height,('SIDE','TOP')):
        draw.rounded_rectangle((24,yy,1476,yy+h+12),9,fill=panel)
        text(42,yy+h/2-8,label)
        w=min(1340,round(left.width*h/left.height))
        ph=round(w/left.width*left.height)
        x=122+(1340-w)//2
        y=yy+6+(h-ph)//2
        layer=Image.new('RGB',left.size,panel)
        for m,c in [(left,ref),(right,cur),(ImageChops.darker(left,right),shared)]:
            layer.paste(c,(0,0,*m.size),m)
        im.paste(layer.resize((w,ph),Image.Resampling.LANCZOS),(x,y))
        for pos,_,_ in cuts:
            u=x+w*(8+pos*(left.width-16)/100)/left.width
            for j in range(yy+6,yy+h+4,8):draw.line((u,j,u,j+3),fill='#dce4ea')
        yy+=h+22
    for i,(pos,a,b) in enumerate(cuts):
        x=24+i%4*366;y=start+i//4*266
        draw.rounded_rectangle((x,y,x+354,y+254),10,fill=panel)
        text(x+16,y+13,f'{pos:g}%',19,white)
        row=info['sections'][i]
        if 'width_change_pct' in row:
            w=row['width_change_pct']
            change=row.get('height_change_pct',0)
            shape=row.get('shape_delta',0)
            color=cur if max(abs(w),abs(change))>12 or shape>.08 else gray
            text(x+69,y+16,f'W {w:+.1f}%    H {change:+.1f}%    FORM {shape:.2f}',14,color)
        if not (a or b):continue
        y0,z0,y1,z1=bounds(a+b)
        k=min(138/max(.01,y1-y0),164/max(.01,z1-z0))
        for offset,lines,c in [(90,a,ref),(263,b,cur)]:
            for line in lines:
                coords=[(x+offset+(u-(y0+y1)/2)*k,y+131-(v-(z0+z1)/2)*k) for u,v in line]
                draw.line(coords,fill=c,width=2)
            if lines:
                d=dimensions(lines)
                text(x+offset-54,y+221,f"{d['width']:.2f} x {d['height']:.2f}",16,c)
    if windows:
        base=start+ceil(len(cuts)/4)*266
        text(28,base+10,'EDGE NOTCHES AND OPENINGS    /    Candidate silhouette. Check each marked area before and after editing.',17,white)
        for j,(index,u,v) in enumerate(windows):
            mask=masks[index][1]
            x=24+j%4*366
            y=base+46+j//4*202
            name=('side','top')[index]
            k=info['views'][name]['pixels_per_pct']
            a,b=round(8+u*k),round(mask.height/2+v*k)
            # Constant pixel scale keeps one-pixel slits visible, including at the margins.
            crop=mask.crop((a-88,b-38,a+88,b+38))
            tile=Image.new('RGB',crop.size,panel)
            tile.paste(shared,(0,0,*crop.size),crop)
            im.paste(tile.resize((352,152),Image.Resampling.NEAREST),(x,y+30))
            draw.rectangle((x+148,y+86,x+204,y+126),outline=cur,width=2)
            text(x+4,y+2,f'{name.upper()}    {u:.2f}%     offset {v:+.2f}',16,cur)
    text(28,height-40,'Sections include internal edges. FORM measures normalized envelope differences. Inspect openings in context.',17)
    return im

def analyze(source=None,reference=None,parts=(),axes=None,stations=DEFAULT_CUTS,groups=(),
            candidate_axes=None,candidate_groups=(),model=None,details=(),angle=(-29,19),limits=None,geometry_id=None):
    if len(details)>6 or any(not 0<=lo<hi<=100 for lo,hi in details):
        raise ValueError('最多六个局部范围，起止位置在 0 到 100 之间且递增')
    if not all(map(isfinite,angle)):raise ValueError('观察角度有误')
    if not stations or len(stations)>24 or any(not 0<x<100 for x in stations):
        raise ValueError('需要 1 至 24 个截面位置，每项大于 0 小于 100')
    if not reference and (parts or axes or groups or geometry_id is not None):raise ValueError('需指定原型 --ref')
    stations=sorted(set(stations))
    a,left=geometry(reference,axes,parts,groups,geometry_id=geometry_id) if reference else ([],None)
    if left:left['sha256']=digest(reference)
    if source and Path(source).suffix.lower()!='.bbmodel':raise ValueError('候选必须为 bbmodel')
    if source and model is None:model=load(source)
    b,right=geometry(source,candidate_axes,groups=candidate_groups,model=model) if source else ([],None)
    if not (a or b):raise ValueError('需要原型或候选工程')
    if right and Path(source).is_file():right['sha256']=digest(source)
    rows,cuts=sections(a,b,stations)
    views={};masks=[]
    for name,axis in [('side',2),('top',1)]:
        views[name],pair=measure(a,b,axis)
        masks.append(pair)
    paint=None
    if model is not None:
        try:paint=materials(model)
        except (ValueError,IndexError,KeyError,TypeError,OSError):pass
    notes=review(a,b,rows,views,paint)
    for obj in [left,right]:
        if obj and max(obj['size'])>obj['size'][0]*1.2:
            notes.append(obj['file']+' 的主轴短于其他方向，请复核坐标轴或组选择')
    if source and paint is None:notes.append('无法读取候选贴图，未统计材质')
    info=dict(reference=left,model=right,units='percent of length, centered on bounds',
              sections=rows,views=views,material=paint,notes=notes,verdict='manual_review')
    if source:
        from contacts import components
        joins=info['contacts']=components(static_scene(model,candidate_groups))
        if 'skipped' in joins:notes.append(joins['skipped'])
        elif joins['count']>1:
            names=sorted({g for p in joins['components'][1:] for g in p['groups']})
            notes.append(f"静态可见方块分为 {joins['count']} 个未相接的整体，确认是否有悬空件或独立附件。检查 "+'、'.join(names[:6]))
        info['complexity']=breakdown(model,limits)
        notes.extend(info['complexity']['notes'])
    images={'geometry.png':diagram(info,masks,cuts)}
    if reference and Path(reference).suffix.lower()=='.glb':
        from glb import Asset
        from surfaces import comparison
        asset=Asset(reference,parts)
        left['assembly']=asset.info
        notes.extend(asset.notes)
        images['surfaces.png']=comparison(asset,left,model,right)
        notes.append('检查 surfaces.png 的两个相对面、厚度与斜视，逐项核对识别件、数量、留空和材料。')
    if details:
        from details import plate
        info['details']=dict(ranges=details,angle=angle)
        images['details.png']=plate(a,b,details,*angle)
    return info,images

def report(folder,**params):
    if folder is not None and folder.exists():raise ValueError('复查目录已存在，请换新路径')
    info,images=analyze(**params)
    if folder is None:return info
    folder.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=folder.parent) as temp:
        dest=Path(temp)/'review'
        dest.mkdir()
        for name,im in images.items():im.save(dest/name)
        (dest/'geometry.json').write_text(json.dumps(info,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
        dest.rename(folder)
    result=dict(review=str(folder.resolve()),notes=info['notes'],verdict=info['verdict'])
    if 'complexity' in info:
        cost=info['complexity']
        result['complexity']={**cost,'parts':cost['parts'][:5]}
    return result
