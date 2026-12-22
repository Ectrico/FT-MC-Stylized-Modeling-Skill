"""Static, geometric contact hints for transformed cuboids, independent of their textures."""
from math import sqrt
from preview import dot, sub


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def box(points):
    bounds = [(min(axis),max(axis)) for axis in zip(*points)]
    center = tuple((a+b)/2 for a,b in bounds)
    halves = [tuple(x*.5 for x in sub(points[i],points[0])) for i in (1,2,4)]
    return bounds, center, halves


def touches(a,b,epsilon):
    if any(x > v+epsilon or u > y+epsilon for (x,y),(u,v) in zip(a[0],b[0])):
        return False
    distance = sub(a[1],b[1])
    # Separating axes of two oriented boxes. Half-edges also give projection radii.
    edges = a[2]+b[2]
    for axis in edges+[cross(i,j) for i in a[2] for j in b[2]]:
        if abs(dot(axis,distance)) > sum(abs(dot(axis,h)) for h in edges)+epsilon*sqrt(dot(axis,axis)):
            return False
    return True


def components(scene, epsilon=1e-5):
    transforms = scene.transforms(0)
    labels = [scene.groups[k]['name'] if k is not None else '(root)'
              for k,_,_ in scene.cubes if transforms[k][2]]
    boxes = [box(points) for points,_ in scene.vertices(0)]
    if len(boxes)>5000 or any(dot(h,h)<1e-16 for b in boxes for h in b[2]):
        return dict(skipped='可见方块超出 5000 或存在零厚度面，请分组目检连接')
    parent = list(range(len(boxes)))

    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i

    active = []
    axis = max(range(3),key=lambda k:max((b[0][k][1] for b in boxes),default=0)
               - min((b[0][k][0] for b in boxes),default=0))
    for i in sorted(parent,key=lambda i:boxes[i][0][axis][0]):
        start=boxes[i][0][axis][0]
        active=[j for j in active if boxes[j][0][axis][1]+epsilon>=start]
        for j in active:
            a,b=root(i),root(j)
            if a!=b and touches(boxes[i],boxes[j],epsilon):
                parent[b]=a
        active.append(i)
    parts={}
    for i,label in enumerate(labels):
        parts.setdefault(root(i),[]).append(label)
    groups=sorted(parts.values(),key=len,reverse=True)
    return dict(count=len(groups),tolerance=epsilon,
                components=[dict(cubes=len(g),groups=sorted(set(g))) for g in groups[:64]])
