"""Descriptive statistics for assets that the artist explicitly selects."""
from collections import Counter
from math import isfinite,ceil
from pathlib import Path
from statistics import median
import shutil
import subprocess
from tempfile import TemporaryDirectory
from complexity import breakdown
from inspect_asset import check, load, texture, hierarchy

def face_palette(im,logical,uv,local):
    # Sample the assigned UV, including mirrored faces, without counting the full atlas.
    if not im or not all(logical):return
    x,y,u,v=[round(c*im.size[j%2]/logical[j%2]) for j,c in enumerate(uv)]
    x,u=sorted((x,u));y,v=sorted((y,v))
    if not (0<=x<u<=im.width and 0<=y<v<=im.height):return
    shades=[]
    for j in range(y,v,ceil((v-y)/8)):
        for i in range(x,u,ceil((u-x)/8)):
            r,g,b,a=im.getpixel((i,j))
            if a>=128:
                local['swatches']['#%02x%02x%02x'%(r,g,b)]+=1
                shades.append((r*3+g*6+b)/10)
    if shades and min(u-x,v-y)>=3:
        local['contrast'].append(max(shades)-min(shades))

def bedrock_sample(data,atlas,identifier):
    from geometry import bedrock,select_geometry
    from PIL import Image
    source=select_geometry(data,identifier)
    model=bedrock(data,identifier)
    desc=source.get('description',{})
    dims={a:desc.get('texture_'+a,data.get('texture'+a)) for a in ('width','height')}
    model['resolution']=dims
    if not atlas:
        return model,{},['未提供 --texture，仅统计形体']
    if not all(isinstance(n,(float,int)) and isfinite(n) and n>0 for n in dims.values()):
        raise ValueError('缺少有效的逻辑贴图尺寸')
    with Image.open(atlas,formats=['PNG']) as png:
        if png.width*png.height>16777216:
            raise ValueError('单张贴图超过 1600 万像素')
        image=png.convert('RGBA')
    model['textures']=[dict(width=image.width,height=image.height)]
    cubes=(c for g in source['bones'] for c in g.get('cubes',[]))
    missing=0
    for cube,elem in zip(cubes,model['elements'],strict=True):
        faces=elem['faces']={}
        uv=cube.get('uv')
        if isinstance(uv,dict):
            for side,spec in uv.items():
                if side not in ('north','south','east','west','up','down'):continue
                if 'uv' not in spec or 'uv_size' not in spec:continue
                x,y=spec['uv']
                w,h=spec['uv_size']
                faces[side]=dict(texture=0,uv=[x,y,x+w,y+h],rotation=spec.get('uv_rotation',0))
        if not isinstance(uv,dict) or not faces or len(faces)!=len(uv):missing+=1
    if not any(e.get('faces') for e in model['elements']):
        raise ValueError('没有可读的逐面 UV，请提供含 uv_size 的逐面 UV 或已嵌入贴图的 bbmodel')
    notes=[f'{missing} 块缺少部分或全部逐面 UV，材质仅统计可读面'] if missing else []
    return model,{0:image},notes

def example(path,selection=(),atlas=None,identifier=None):
    is_geo=path.name.lower().endswith('.geo.json')
    if is_geo:
        d,images,notes=bedrock_sample(load(path),atlas,identifier)
    elif path.suffix.lower()=='.bbmodel' and atlas is None and identifier is None:
        d=load(path)
        images={i:texture(t) for i,t in enumerate(d.get('textures',[]))
                if t.get('source','').startswith('data:image/png;base64,')}
        notes=[]
    else:
        raise ValueError('study 支持 bbmodel 和 geo.json，--texture 与 --geometry-id 仅用于后者')
    info=check(d,study=True)
    info['notes'].extend(notes)
    palette=Counter()
    for image in images.values():
        im=image.copy()
        im.thumbnail((256,256),resample=0)
        for count, rgba in im.getcolors(65536):
            if rgba[3]>=128:
                palette['#%02x%02x%02x'%rgba[:3]]+=count
    sizes=[]
    groups,_,parents,order=hierarchy(d)
    selected={}
    if selection:
        for key in order:
            label=groups[key]['name']
            if label in selection:selected[key]=label
            elif parents[key] in selected:selected[key]=selected[parents[key]]
        missing=set(selection)-set(selected.values())
        if missing:info['notes'].append('未找到分组 '+', '.join(sorted(missing)))
    per_group={}

    for e in d['elements']:
        if e.get('type','cube')!='cube':continue
        group=parents[e['uuid']]
        if selection and group not in selected:continue
        label=selected.get(group,groups[group]['name'] if group else '(root)')
        local=per_group.setdefault(label,dict(cubes=0,bevel_45=0,tilt_axes=Counter(),angles=Counter(),thickness=[],
                                              swatches=Counter(),contrast=[],density=[]))
        local['cubes']+=1
        if any(abs(a%90-45)<.1 for a in e.get('rotation',())):
            local['bevel_45']+=1
        for axis,angle in zip('xyz',e.get('rotation',())):
            if abs(angle)%90>.001:
                local['tilt_axes'][axis]+=1
                local['angles'][round(abs(angle),2)]+=1
        spans=[abs(a-b) for a,b in zip(e['from'],e['to'])]
        local['thickness'].append(min(spans))
        for key,face in e.get('faces',{}).items():
            idx=face.get('texture')
            if type(idx)!=int or not 0<=idx<len(d.get('textures',[])) or len(face.get('uv',[]))!=4:continue
            tx=d['textures'][face['texture']]
            uv=face['uv']
            dims=[tx.get('uv_'+axis) or d.get('resolution',{}).get(axis) for axis in ('width','height')]
            face_palette(images.get(idx),dims,uv,local)
            mapping={'north':(0,1),'south':(0,1),'west':(2,1),'east':(2,1),
                     'up':(0,2),'down':(0,2)}[key]
            if face.get('rotation',0)%180: mapping=mapping[::-1]
            for i,axis in enumerate(('width','height')):
                dim=spans[mapping[i]]
                logical=dims[i]
                if dim>0 and logical:
                    sizes.append(abs(uv[i]-uv[i+2])/dim*(tx.get(axis) or logical)/logical)
                    local['density'].append(sizes[-1])
    for local in per_group.values():
        local['swatches']=[color for color,_ in local['swatches'].most_common(5)]
        for key in ('contrast','density'):
            values=local.pop(key)
            local['median_'+key]=round(median(values),2) if values else None
        local['angles']=local['angles'].most_common(6)
        local['median_thickness']=round(median(local.pop('thickness')),4)
    if not selection and len(per_group)>8:
        per_group=dict(sorted(per_group.items(),key=lambda p:-p[1]['cubes'])[:8])
    return dict(file=path.name,geometry_id=identifier,texture=atlas.name if atlas else None,
                selection=list(selection),local_groups=per_group,
                major_parts=breakdown(d)['parts'][:8],cubes=info['cubes'],groups=len(info['groups']),
                tilted_ratio=round(info['tilted']/max(1,info['cubes']),3),
                atlas=info['resolution'],median_pixels_per_unit=round(median(sizes),2) if sizes else None,
                atlas_swatches=[c for c,_ in palette.most_common(8)],
                clips={x['name'].split('.')[-1]:x['seconds'] for x in info['clips']},
                notes=info['notes'])

def summarize(files,selection=(),atlas=None,identifier=None):
    if (atlas is not None or identifier is not None) and len(files)!=1:
        raise ValueError('指定外置贴图或几何体标识时请逐份分析，避免错配')
    samples,skipped=[],[]
    for p in dict.fromkeys(files):
        try: samples.append(example(p,selection,atlas,identifier))
        except (ValueError,OSError,TypeError,KeyError,IndexError,ArithmeticError,AttributeError) as exc:
            skipped.append(dict(file=p.name,error=str(exc)))
    if not samples: raise ValueError('无可读取的模型 '+str(skipped[:2]))
    medians={k:median(s[k] for s in samples) for k in ('cubes','groups','tilted_ratio')}
    counts=Counter(n for s in samples for n in s['clips'])
    return dict(samples=samples,skipped=skipped,medians=medians,clip_counts=dict(counts),
                caution='全图色样包含未使用区域，分组色样采自已分配 UV，也可能有隐藏面。比例、密度和时长供比较，需结合可见面和实际播放判断。')

def frames(file,out,seconds):
    from PIL import Image
    exe=shutil.which('ffmpeg')
    if not exe: raise ValueError('抽帧需要 ffmpeg')
    if not file.is_file() or file.suffix.lower() not in ('.mp4','.mov','.mkv'):
        raise ValueError('需要本地 mp4、mov 或 mkv 视频')
    if not 1<=len(seconds)<=48 or any(not isfinite(x) or x<0 for x in seconds):
        raise ValueError('一次可指定 1 到 48 个非负秒数')
    if out.exists(): raise ValueError('请给参考帧指定新目录')
    with TemporaryDirectory(dir=out.parent) as t:
        folder=Path(t)/'frames'
        folder.mkdir()
        for i,time in enumerate(seconds):
            dst=folder/f'{i+1:02}_{time:.4f}s.png'
            subprocess.run([exe,'-nostdin','-v','error','-ss',str(time),'-protocol_whitelist','file',
                            '-format_whitelist','mov,matroska,webm','-i',str(file.resolve()),
                            '-map','0:v:0','-frames:v','1','-update','1',str(dst)],check=True,timeout=45)
            if not dst.is_file():raise ValueError('没有取得该帧，请检查时长 '+str(time))
            with Image.open(dst) as img:img.verify()
        folder.rename(out)
    return {'folder':str(out.resolve()),'frames':len(seconds)}
