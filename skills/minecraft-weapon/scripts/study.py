"""Descriptive statistics for assets that the artist explicitly selects."""
from collections import Counter
from math import isfinite
from pathlib import Path
from statistics import median
import shutil
import subprocess
from tempfile import TemporaryDirectory
from inspect_asset import check, load, texture

def example(path):
    if path.suffix.lower()!='.bbmodel':
        raise ValueError('study 仅统计 .bbmodel')
    d=load(path)
    info=check(d,study=True)
    palette=Counter()
    for tx in d.get('textures',[]):
        if not tx.get('source','').startswith('data:image/png;base64,'):continue
        im=texture(tx)
        im.thumbnail((256,256),resample=0)
        for count, rgba in im.getcolors(65536):
            if rgba[3]>=128:
                palette['#%02x%02x%02x'%rgba[:3]]+=count
    sizes=[]
    for e in d['elements']:
        if e.get('type','cube')!='cube':continue
        spans=[abs(a-b) for a,b in zip(e['from'],e['to'])]
        for key,face in e.get('faces',{}).items():
            if face.get('texture') is None:continue
            tx=d['textures'][face['texture']]
            uv=face['uv']
            mapping={'north':(0,1),'south':(0,1),'west':(2,1),'east':(2,1),
                     'up':(0,2),'down':(0,2)}[key]
            if face.get('rotation',0)%180: mapping=mapping[::-1]
            for i,axis in enumerate(('width','height')):
                dim=spans[mapping[i]]
                logical=tx.get('uv_'+axis) or d.get('resolution',{}).get(axis)
                if dim>0 and logical:
                    sizes.append(abs(uv[i]-uv[i+2])/dim*(tx.get(axis) or logical)/logical)
    return dict(file=path.name,cubes=info['cubes'],groups=len(info['groups']),
                tilted_ratio=round(info['tilted']/max(1,info['cubes']),3),
                atlas=info['resolution'],median_pixels_per_unit=round(median(sizes),2) if sizes else None,
                atlas_swatches=[c for c,_ in palette.most_common(8)],
                clips={x['name'].split('.')[-1]:x['seconds'] for x in info['clips']},
                notes=info['notes'])

def summarize(files):
    samples,skipped=[],[]
    for p in dict.fromkeys(files):
        try: samples.append(example(p))
        except (ValueError,OSError,TypeError,KeyError,IndexError,ArithmeticError,AttributeError) as exc:
            skipped.append(dict(file=p.name,error=str(exc)))
    if not samples: raise ValueError('无可读取的模型 '+str(skipped[:2]))
    medians={k:median(s[k] for s in samples) for k in ('cubes','groups','tilted_ratio')}
    counts=Counter(n for s in samples for n in s['clips'])
    return dict(samples=samples,skipped=skipped,medians=medians,clip_counts=dict(counts),
                caution='图集颜色包含未使用区域。比例、密度和时长供比较，需结合可见面和实际播放判断。')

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
