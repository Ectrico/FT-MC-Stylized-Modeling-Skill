"""Construction helpers in Blockbench coordinates (X across, Y up, Z along)."""
from math import asin, atan2, ceil, cos, degrees, hypot, pi, sin, tan

def profile_edge(m,group,name,start,end,z0,z1,thickness,color,pattern='flat',face_styles=None):
    """Extrude one clockwise XY boundary segment along Z. The up face is the outside.

    Both outer corners are on the input segment. Thickness goes to its right.
    Feed shared endpoints to adjacent convex edges. Check the inner envelope
    separately near concave joints and cut-outs.
    """
    x,y=start
    u,v=end
    span=hypot(u-x,v-y)
    if not (span>1e-6 and z1>z0 and thickness>0):
        raise ValueError('检查轮廓端点、纵向范围及厚度')
    half=thickness/(2*span)
    center=((x+u)/2+(v-y)*half,(y+v)/2-(u-x)*half,(z0+z1)/2)
    return m.box(group,name,center,(span,thickness,z1-z0),color,pattern,
                 (0,0,degrees(atan2(v-y,u-x))),face_styles=face_styles)


def strip(m, group, name, points, plane, offset, depth, thickness, color, pattern='flat'):
    """Join a measured polyline, including an open arch or a closed ring.

    In xy, extrude along Z. In zy, extrude along X. Points trace the midline.
    Repeat the first point to close. End caps on open paths are square.
    """
    if plane not in ('xy','zy') or min(depth,thickness)<=0 or len(points)<2:
        raise ValueError('需要 xy 或 zy 平面、正厚度和至少两点')
    edges=[]
    for (x,y),(u,v) in zip(points,points[1:]):
        length=hypot(u-x,v-y)
        if length<1e-5:raise ValueError('轮廓中有重复的相邻点')
        edges.append((length,atan2(v-y,u-x)))
    closed=points[0]==points[-1]
    joins=[0.]*(len(edges)+1)
    for i in range(0 if closed else 1,len(edges)):
        turn=abs((edges[i][1]-edges[i-1][1]+pi)%(2*pi)-pi)
        if turn>pi*.8:raise ValueError('轮廓折返过急，请加过渡点')
        joins[i]=thickness/2*tan(turn/2)
    if closed:joins[-1]=joins[0]
    ids=[]
    for i,(length,a) in enumerate(edges):
        x,y=points[i]
        t=(length+joins[i+1]-joins[i])/2
        p=x+t*cos(a)
        q=y+t*sin(a)
        span=length+joins[i]+joins[i+1]
        # Stagger the end faces slightly where adjacent rectangular strips overlap.
        d=depth*(1-.0005*(i%2))
        if plane=='xy':
            center,size,angle=(p,q,offset),(span,thickness,d),(0,0,degrees(a))
        else:
            center,size,angle=(offset,q,p),(d,thickness,span),(-degrees(a),0,0)
        ids.append(m.box(group,f'{name}_{i}',center,size,color,pattern,angle))
    return ids

def _tilt(a,roll):
    """Local roll followed by a slope along Z, expressed as ZYX Euler angles."""
    return tuple(map(degrees,(
        atan2(sin(a)*cos(roll),cos(a)),
        asin(-sin(a)*sin(roll)),
        atan2(cos(a)*sin(roll),cos(roll)))))

def taper(m,group,name,z0,z1,width,top,bottom,radius,color,steps=3,x=0,pattern='flat',trim=None):
    """Solid shell with two independently sloping edges and segmented round shoulders.

    top and bottom each give heights at z0 and z1. Radius in the section
    normal to the sloped edge. Set trim to a color for flush collars, otherwise conceal open joints in adjacent parts.
    """
    length=z1-z0
    r=radius
    if not 1<=steps<=12 or length<=0 or not 0<2*r<width or len(top)!=2 or len(bottom)!=2:
        raise ValueError('检查长度、圆角半径、上下沿和分段数')
    def slope(edge):
        return -atan2(edge[1]-edge[0],length)
    if max(abs(slope(e)) for e in (top,bottom))>pi/4:
        raise ValueError('斜度过大，请改变主轴')
    rt,rb=(r/cos(slope(edge)) for edge in (top,bottom))
    if min(h-b for h,b in zip(top,bottom))<=1.35*(rt+rb):
        raise ValueError('端部太薄，请减小圆角或分段过渡')
    ids=[]
    def place(label,center,size,rot):
        ids.append(m.box(group,name+'_'+label,center,size,color,pattern,rot))
    # Tilted rectangular ends project along Z. Terminate them inside the
    # end collars, so even the longest corner stays within the input span.
    inset=0
    if trim:
        inset=max(.1*r,1.62*r*max(abs(sin(slope(e))) for e in (top,bottom)))
        if inset*4.2>=length:raise ValueError('端圈过宽，请减小半径或手工收口')
        for index in (0,1):
            end=(z0,z1)[index]
            inside=end+(1-2*index)*inset*2.05
            t=(inside-z0)/length
            upper=max(top[index],top[0]*(1-t)+top[1]*t)+.025*r
            lower=min(bottom[index],bottom[0]*(1-t)+bottom[1]*t)-.025*r
            ids.extend(taper(m,group,f'{name}_end{index}',min(end,inside),max(end,inside),
                             width+.05*r,(upper,upper),(lower,lower),r,trim,steps,x))
    step=pi/2/steps
    half=width/2-r
    for sign,edge,key in [(1,top,'top'),(-1,bottom,'bottom')]:
        a=slope(edge)
        # Each chord covers a whole sector, all the way to the corner center.
        # Its visible face shares the exact two end points with its neighbours.
        def bar(label,u,v,w,h,roll=0,trim=0):
            span=(length-2*inset)/cos(a)-trim
            center=(x+u,sum(edge)/2+v*cos(a),(z0+z1)/2+v*sin(a))
            place(key+'_'+label,center,(w,h,span),_tilt(a,roll))
        bar('cap',0,-sign*.58*r,2*half,1.16*r)
        bar('web',0,-sign*1.3*r,width,.60*r)
        for side,tag in [(-1,'l'),(1,'r')]:
            for j in range(steps):
                mid=(j+.5)*step
                depth=r*cos(step/2)
                u=side*(half+sin(mid)*depth/2)
                v=sign*(-r+cos(mid)*depth/2)
                bar(f'{tag}{j}',u,v,2*r*sin(step/2),depth,-side*sign*mid,
                    min(r,length)*.001*(1+j%2))
    # Hide the stepped ends of the filler bands in the straight web of each
    # shoulder. No exposed staircase on either slope.
    n=max(1,ceil(max(abs(e[1]-e[0]) for e in (top,bottom))/(.4*r)))
    if n>256:raise ValueError('分段过密，请重新拆分长斜面')
    for i in range(n):
        t=(inset+(length-2*inset)*(i+.5)/n)/length
        high=top[0]*(1-t)+top[1]*t-1.30*rt
        low=bottom[0]*(1-t)+bottom[1]*t+1.30*rb
        place('core'+str(i),(x,(high+low)/2,z0+length*t),
              (width-r*.003,high-low,(length-2*inset)/n),(0,0,0))
    return ids


def octagon(m, group, name, center, diameter, length, color, wall=None, pattern='flat'):
    """Z axis, diameter across flats. Four crossed bars or eight wall strips."""
    if min(diameter, length) <= 0 or (wall is not None and not 0 < wall < diameter/2):
        raise ValueError('直径和长度须为正，壁厚须大于零且小于半径')
    x, y, z = center
    width = diameter*tan(pi/8)
    ids = []
    count = 4 if wall is None else 8
    for i in range(count):
        a = i*pi/4
        radial = 0 if wall is None else (diameter-wall)/2
        # Stagger coincident cap faces without moving the outermost extent.
        span = length - min(length, diameter)*.0004*i
        ids.append(m.box(group, f'{name}_{i}', (x-radial*sin(a), y+radial*cos(a), z),
                         (width, wall or diameter, span), color, pattern, (0, 0, 45*i)))
    return ids


def rail_tooth(m, group, name, center, size, color, pattern='flat'):
    """A broad flat with two 45-degree edge pieces. Leave gaps between teeth."""
    x, y, z = center
    width, height, length = size
    if not width >= 2*height > 0 or length <= 0:
        raise ValueError('齿宽至少为齿高两倍，长高须为正')
    core = width-height
    edge = height / (2**.5)
    ids = [m.box(group, name+'_flat', center, (core, height, length), color, pattern)]
    for sign, suffix in [(-1, '_left'), (1, '_right')]:
        ids.append(m.box(group, name+suffix, (x+sign*core/2, y, z),
                         (edge, edge, length*.999), color, pattern, (0, 0, 45)))
    return ids


def simplify_profile(points, tolerance, keep=()):
    """Reduce an open 2D trace by chord error. Pin significant input indices."""
    if len(points) < 2 or tolerance < 0 or points[0] == points[-1]:
        raise ValueError('输入须为开放折线，容差不能为负')
    pins = sorted({0, len(points)-1, *keep})
    if any(type(i) is not int or not 0 <= i < len(points) for i in pins):
        raise ValueError('保留点索引越界')
    selected = set(pins)
    pending = list(zip(pins, pins[1:]))
    while pending:
        start, end = pending.pop()
        x, y = points[start]
        u, v = points[end]
        dx, dy = u-x, v-y
        n = dx*dx+dy*dy
        worst, split = tolerance, None
        for i in range(start+1, end):
            px, py = points[i][0]-x, points[i][1]-y
            t = min(1, max(0, (px*dx+py*dy)/n)) if n else 0
            gap = hypot(px-dx*t, py-dy*t)
            if gap > worst:
                worst, split = gap, i
        if split is not None:
            selected.add(split)
            pending.extend([(start, split), (split, end)])
    return [points[i] for i in sorted(selected)]
