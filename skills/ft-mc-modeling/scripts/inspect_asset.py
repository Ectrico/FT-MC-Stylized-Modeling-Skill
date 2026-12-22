"""Read-only inspection. Never execute expressions or resolve texture paths from assets."""
import base64
import collections
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

TYPES = ('.bbmodel', '.geo.json', '.animation.json', '.animation_controllers.json',
         '.png', '.jpg', '.jpeg', '.webp', '.mp4', '.mov', '.mkv', '.gma', '.obj', '.glb', '.fbx')

def digest(file):
    h = hashlib.sha256()
    with open(file, 'rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def load(file):
    return json.loads(Path(file).read_text(encoding='utf-8-sig'),
                      parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))

def finite(x, n=3):
    return isinstance(x, list) and len(x) == n and all(
        type(v) in (int, float) and math.isfinite(v) for v in x)

def hierarchy(d):
    """Blockbench 5 stores group definitions separately. 4 embeds them in the outliner."""
    groups = {g['uuid']:g for g in d.get('groups', [])}
    elements = {e['uuid']:e for e in d['elements']}
    if len(elements) != len(d['elements']) or len(groups) != len(d.get('groups', [])):
        raise ValueError('元素或组 UUID 重复')
    if elements.keys() & groups.keys():
        raise ValueError('组与元素 UUID 冲突')
    seen, parents, order = set(), {}, []
    def walk(nodes, parent):
        for node in nodes:
            key = node if isinstance(node, str) else node['uuid']
            if key in seen:
                raise ValueError('大纲重复引用 ' + key)
            seen.add(key)
            parents[key] = parent
            if isinstance(node, str):
                if key not in elements:
                    raise ValueError('大纲缺少元素 ' + key)
            else:
                if key not in groups:
                    if key in elements or 'name' not in node:
                        raise ValueError('无法识别大纲组 ' + key)
                    groups[key] = node
                order.append(key)
                walk(node.get('children', []), key)
    walk(d['outliner'], None)
    if seen != (groups.keys() | elements.keys()):
        raise ValueError('存在未挂接的组或元素')
    return groups, elements, parents, order

def texture(t):
    from PIL import Image
    src = t.get('source', '')
    if not src.startswith('data:image/png;base64,'):
        raise ValueError('需要内嵌 PNG，先在 Blockbench 嵌入贴图')
    data = base64.b64decode(src.partition(',')[2], validate=True)
    im = Image.open(io.BytesIO(data), formats=['PNG'])
    if im.width*im.height > 16777216:
        raise ValueError('单张贴图超过 1600 万像素')
    return im.convert('RGBA')

def keyvalue(key):
    pt = key.get('data_points', [{}])[0]
    try:
        v = tuple(float(pt[c]) for c in 'xyz')
    except (ValueError, KeyError, TypeError):
        return None
    if not all(map(math.isfinite, v)):
        raise ValueError('关键帧值非有限数')
    return v

def tracks(anim):
    for target, a in anim.get('animators', {}).items():
        groups = collections.defaultdict(list)
        for key in a.get('keyframes', []):
            groups[key['channel']].append(key)
        for channel, keys in groups.items():
            yield target, channel, sorted(keys, key=lambda x:x['time'])

def check(d, portable=False, study=False):
    """Checks file integrity, not artistic approval. Expression channels remain opaque."""
    groups, elements, _, _ = hierarchy(d)
    textures = d.get('textures', [])
    errors, notes, clips = [], [], []
    cubes = tilted = 0
    seen = set(elements) | set(groups)
    def unique(entry):
        key = entry.get('uuid')
        if key:
            if key in seen:
                errors.append('UUID 冲突 '+str(key))
            seen.add(key)
    def issue(msg):
        if msg not in notes:
            notes.append(msg)
    for t in textures:
        unique(t)
        if portable:
            texture(t)
    for g in groups.values():
        if not all(finite(g.get(k, [0]*3)) for k in ('origin','rotation')):
            errors.append('无效组变换 '+g['name'])
    for e in elements.values():
        if e.get('type','cube') != 'cube':
            if e.get('type') != 'camera':
                issue('包含非方块元素，预览只绘制方块')
            continue
        cubes += 1
        if not all(finite(e.get(x)) for x in ('from','to')) or not all(
                finite(e.get(x, [0]*3)) for x in ('origin','rotation')):
            errors.append('方块坐标错误 '+e['uuid'])
            continue
        tilted += int(any(e.get('rotation', [])))
        if any(i >= j for i,j in zip(e['from'],e['to'])):
            issue('有零厚度或反向方块，检查是否为有意制作的平面')
        for face in e.get('faces',{}).values():
            ti = face.get('texture')
            if ti is None:
                continue
            if (type(ti) is not int or not 0 <= ti < len(textures)
                    or not finite(face.get('uv'),4)):
                errors.append('无效纹理引用或 UV '+e['uuid'])
                break
            tex = textures[ti]
            uv = face['uv']
            for j,axis in enumerate(('width','height')):
                size = tex.get('uv_'+axis) or d.get('resolution',{}).get(axis)
                if size and (min(uv[j::2]) < -.001 or max(uv[j::2]) > size+.001):
                    issue('UV 超出逻辑画布，检查是否有意重复采样')
    if not cubes:
        issue('无方块，不能生成方块预览')
    if not textures:
        issue('无贴图，仅适合作为白模')
    for anim in d.get('animations', []):
        unique(anim)
        name = anim['name']
        length = float(anim['length'])
        if not math.isfinite(length) or length < 0 or any(c['name']==name for c in clips):
            errors.append('动画名重复或长度错误 '+name)
        count, review = 0, []
        for target, channel, keys in tracks(anim):
            count += len(keys)
            transform = channel in ('position','rotation','scale')
            if transform and target not in groups and target not in elements:
                errors.append('动画骨骼不存在 '+target)
            prev = None
            for key in keys:
                unique(key)
                t = key['time']
                if not math.isfinite(t) or t < 0 or (length and t > length+1e-5):
                    errors.append('关键帧越界 '+name)
                if prev is not None and t <= prev['time'] and transform:
                    errors.append('同轨关键帧重叠 '+name)
                if transform:
                    v = keyvalue(key)
                    if v is None:
                        issue('包含表达式，无法静态判断实际值')
                    elif prev is not None:
                        p = keyvalue(prev)
                        if p and channel=='rotation' and max(abs(x-y) for x,y in zip(p,v))>180:
                            review.append([target,channel,t])
                prev = key
            if anim.get('loop')=='loop' and transform and keys:
                u,v = keyvalue(keys[0]),keyvalue(keys[-1])
                if u and v and math.dist(u,v)>.01:
                    issue('检查循环首尾 '+name+' '+channel)
        clips.append(dict(name=name,seconds=length,keys=count,rotation_wraps=review))
    if errors:
        if not study: raise ValueError(' / '.join(errors[:5]))
        issue(f'旧工程 {len(errors)} 处异常，动作信息仅供定位。'+' / '.join(errors[:2]))
    return dict(format=d.get('meta',{}).get('format_version'), cubes=cubes, tilted=tilted,
                groups=[g['name'] for g in groups.values()], resolution=d.get('resolution'),
                textures=len(textures), clips=clips, notes=notes)

def geometries(data):
    return data.get('minecraft:geometry') or [
        dict(v,description=dict(identifier=k)) for k,v in data.items() if k.startswith('geometry.')]

def inspect(path):
    path = Path(path)
    name = path.name.lower()
    if name.endswith('.glb'):
        from glb import Asset
        return Asset(path).info
    if name.endswith('.gma'):
        from source_mesh import catalog
        return catalog(path)
    if name.endswith('.bbmodel'):
        return check(load(path))
    if name.endswith('.geo.json'):
        d = load(path)
        return {'geometry':[dict(id=g.get('description',{}).get('identifier'),
             groups=[b['name'] for b in g.get('bones',[])],
             cubes=sum(len(b.get('cubes',[])) for b in g.get('bones',[]))) for g in geometries(d)]}
    if name.endswith('.json'):
        d = load(path)
        return dict(animations=list(d.get('animations',{})),controllers=list(d.get('animation_controllers',{})))
    if name.endswith(('.png','.jpg','.jpeg','.webp')):
        from PIL import Image
        with Image.open(path) as im:
            return {'size': im.size}
    if name.endswith(('.mp4','.mov','.mkv')) and shutil.which('ffprobe'):
        raw = subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file',
              '-select_streams','v:0','-show_entries','stream=width,height,avg_frame_rate,duration',
              '-of','json',str(path.resolve())],timeout=20,stderr=subprocess.DEVNULL)
        return json.loads(raw)
    if name.endswith('.obj'):
        bounds = [[math.inf]*3,[-math.inf]*3]
        count=0
        with path.open(encoding='utf8',errors='replace') as stream:
            for line in stream:
                if not line.startswith('v '):
                    continue
                point=list(map(float,line.split()[1:4]))
                if not finite(point):
                    raise ValueError('OBJ 顶点无效')
                count+=1
                bounds=[list(map(f,b,point)) for f,b in zip((min,max),bounds)]
        return dict(vertices=count,bounds=bounds if count else None)
    return {'bytes':path.stat().st_size,'notes':['仅登记文件，未解析内部结构']}

def linked(p):
    return p.is_symlink() or bool(getattr(p.lstat(),'st_file_attributes',0)&1024)

def scan(roots, onerror=None):
    result=[]
    for folder in roots:
        if not folder.is_dir():
            raise ValueError('目录已失效 '+str(folder))
        for here, dirs, files in os.walk(folder, onerror=onerror):
            dirs[:] = sorted(x for x in dirs if not x.startswith('.') and x!='node_modules'
                             and not linked(Path(here)/x))
            for filename in sorted(files):
                path=Path(here)/filename
                if linked(path) or not filename.lower().endswith(TYPES):
                    continue
                result.append(dict(root=str(folder),file=path.relative_to(folder).as_posix(),
                                   bytes=path.stat().st_size,mtime=path.stat().st_mtime_ns))
    return result

# Discovery lists paths only. A folder can contain partial views, LODs or several models.
MODEL_TYPES=('.bbmodel','.geo.json','.gma','.obj','.fbx','.glb')
IMAGE_TYPES=('.jpg','.jpeg','.png','.webp')
VIDEO_TYPES=('.mp4','.mkv','.mov')

def intake(targets=(), styles=(), motions=()):
    """Read-only selection, independent of any workspace or persistent library."""
    sources=[]
    counts=collections.Counter()
    candidates=[]
    seen=set()
    issues=[]
    for role,paths in [('target',targets),('style',styles),('motion',motions)]:
        for raw in paths:
            original=Path(raw).expanduser().absolute()
            row=dict(role=role,path=str(original),counts={},overlap=0)
            sources.append(row)
            def error(exc):
                issues.append(dict(path=exc.filename or str(original),reason=str(exc)))
            try:
                if not original.exists():
                    raise ValueError('路径不存在')
                if any(linked(x) for x in (original,*original.parents)):
                    raise ValueError('请提供实际文件或目录路径，跳过链接')
                path=original.resolve(strict=True)
                if path.is_dir():
                    if path.parent==path:
                        raise ValueError('请提供具体素材目录')
                    entries=[path/e['file'] for e in scan([path],onerror=error)]
                elif path.is_file() and path.name.lower().endswith(TYPES):
                    entries=[path]
                else:
                    raise ValueError('暂不支持此文件类型')
                if not entries:
                    raise ValueError('未找到支持的素材')
            except (OSError, ValueError) as exc:
                issues.append(dict(path=str(original),reason=str(exc)))
                continue
            kinds=collections.Counter()
            for item in entries:
                if (role,item) in seen:
                    row['overlap']+=1
                    continue
                seen.add((role,item))
                name=item.name.lower()
                kind=('model' if name.endswith(MODEL_TYPES) else
                      'image' if name.endswith(IMAGE_TYPES) else
                      'video' if name.endswith(VIDEO_TYPES) else 'animation')
                kinds[kind]+=1
                counts[role]+=1
                if role=='target' and kind=='model':
                    candidates.append(dict(id='M'+str(len(candidates)+1),path=str(item)))
            row['counts']=dict(kinds)
    if not sources:
        raise ValueError('请指定原型、风格样本或动作参考路径')
    return dict(sources=sources,counts=dict(counts),target_models=candidates,
                issues=issues,stage='review')
