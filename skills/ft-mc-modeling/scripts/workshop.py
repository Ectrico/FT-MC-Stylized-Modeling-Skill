"""Local production workspace. No network, publishing service or game installation needed."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
from complexity import budget
from inspect_asset import check, digest, inspect, linked, load, scan, TYPES

CONFIG = 'workspace.json'
PROJECTS = '制作项目'
APPROVED = '已验收'
LIBRARY = '素材库'
OUTPUT = '输出'
INPUT = '输入'
DRAFT = '草稿'

def write(path, data):
    with path.open('x', encoding='utf8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write('\n')

def child(root, name):
    if (not re.fullmatch(r'[\w -]{1,64}', name) or name.strip()!=name or
        name.upper() in {'CON','PRN','AUX','NUL',*('COM'+str(i) for i in range(10)),
                         *('LPT'+str(i) for i in range(10))}):
        raise ValueError('名称可用中文、数字、字母、空格、下划线或连字符，不能用系统保留名')
    p = root / name
    if p.is_symlink() or (p.exists() and linked(p)) or p.resolve().parent!=root.resolve():
        raise ValueError('工作区输出不能指向外部目录 '+str(p))
    return p

def start(root, refs):
    roots = [str(Path(x).expanduser().resolve(strict=True)) for x in refs]
    if any(not Path(x).is_dir() for x in roots):
        raise ValueError('--ref 需要目录')
    root.mkdir(parents=True,exist_ok=True)
    if (root/CONFIG).exists():
        raise ValueError('已有工作区，请直接使用或编辑 workspace.json')
    for name in (LIBRARY, PROJECTS, APPROVED):
        child(root,name).mkdir(exist_ok=True)
    write(root/CONFIG, {'version':1,'references':[LIBRARY, *dict.fromkeys(roots)]})
    return {'workspace':str(root),'config':str(root/CONFIG)}

def config(root):
    if not (root/CONFIG).is_file():
        raise ValueError('找不到工作区，请用 -w <目录> init 创建')
    d=load(root/CONFIG)
    if d.get('version')!=1 or not isinstance(d.get('references'),list):
        raise ValueError('不支持的工作区配置')
    return d

def index(root):
    folders=list(dict.fromkeys((root/Path(f).expanduser()).resolve() for f in config(root)['references']))
    entries=scan(folders)
    path=root/'index.json'
    with TemporaryDirectory(dir=root) as d:
        tmp=Path(d)/'index.json'
        write(tmp, entries)
        tmp.replace(path)
    return {'count':len(entries),'index':str(path),'by_type':dict(Counter(
        next(s for s in TYPES if e['file'].lower().endswith(s)) for e in entries))}

def project(root, name):
    p=child(child(root,PROJECTS),name)
    if not (p/'project.json').is_file() or load(p/'project.json').get('name')!=name:
        raise ValueError('找不到项目或项目名大小写不一致 '+name)
    return p

def transfer(src,dst):
    with src.open('rb') as a,dst.open('xb') as b:
        shutil.copyfileobj(a,b)

def limits(root, name):
    return budget(**load(project(root,name)/'project.json').get('budget',{}))

def set_limits(root, name, target=None, maximum=None):
    p=project(root,name)
    data=load(p/'project.json')
    current=limits(root,name)
    if target is None and maximum is None:
        return current
    data['budget']=budget(target if target is not None else current['target'],
                          maximum if maximum is not None else current['maximum'])
    with TemporaryDirectory(dir=p) as t:
        tmp=Path(t)/'project.json'
        write(tmp,data)
        tmp.replace(p/'project.json')
    return data['budget']

def create(root, name, brief='', inputs=(), target=None, maximum=None):
    cap=budget(target,maximum)
    parent=child(root,PROJECTS)
    p=child(parent,name)
    if p.exists(): raise ValueError('项目已存在 '+str(p))
    with TemporaryDirectory(dir=parent) as t:
        new=Path(t)/name
        new.mkdir()
        for sub in (INPUT,DRAFT,OUTPUT):
            (new/sub).mkdir()
        files=[]
        for src in map(Path,inputs):
            if not src.is_file() or not src.name.lower().endswith(TYPES):
                raise ValueError('不存在或不支持的输入文件 '+str(src))
            dst=new/INPUT/src.name
            transfer(src,dst)
            files.append({'file':dst.name, 'sha256':digest(dst)})
        write(new/'project.json',dict(name=name,brief=brief,inputs=files,budget=cap))
        (new/'制作记录.md').write_text('# '+name+'\n\n'+brief+
                '\n\n## 参考与授权\n\n## 比例、风格与活动件\n\n## 版本反馈与验收\n',encoding='utf8')
        new.rename(p)
    return {'project':str(p),'draft':str(p/DRAFT),'inputs':len(files)}

def versions(folder):
    if not folder.exists(): return []
    return sorted(int(x.name[1:]) for x in folder.iterdir() if re.fullmatch(r'v\d{3,}',x.name))

def status(root,name):
    parent=child(root,PROJECTS)
    if not name:
        return {'workspace':str(root),'projects':sorted(x.name for x in parent.iterdir()
                    if x.is_dir() and not linked(x) and (x/'project.json').is_file())}
    p=project(root,name)
    return {'project':str(p),'brief':load(p/'project.json')['brief'],'budget':limits(root,name),
            'inputs':sorted(x.name for x in child(p,INPUT).iterdir() if x.is_file()),
            'versions':versions(child(p,OUTPUT)),
            'accepted':versions(child(child(root,APPROVED),name))}

def feature_review(path,groups):
    if not path:
        raise ValueError('请先查看 audit 的 surfaces.png，按手册填写 --features 部件核对表')
    rows=load(path)
    required={'front','back','profile'}
    if not isinstance(rows,list):raise ValueError('部件核对表需要 JSON 数组')
    for r in rows:
        if (not isinstance(r,dict) or r.get('view') not in ('front','back','profile','oblique')
                or not all(isinstance(r.get(k),str) and r[k].strip() for k in ('feature','decision'))
                or not isinstance(r.get('groups'),list) or not r['groups']
                or any(g not in groups for g in r['groups'])):
            raise ValueError('核对表需填写视角、观察到的结构、对应的真实候选组及取舍说明')
        required.discard(r['view'])
    if required:raise ValueError('缺少视角核对 '+', '.join(sorted(required)))
    return rows

def publish(root,name,source,note,clip=None,features=None,**options):
    from geometry import analyze
    from preview import sheet, motion
    folder=child(project(root,name),OUTPUT)
    number=max(versions(folder),default=0)+1
    version=f'v{number:03}'
    dest=child(folder,version)
    filename=f'{name}_{version}.bbmodel'
    if Path(source).suffix.lower()!='.bbmodel': raise ValueError('需要 .bbmodel 文件')
    with TemporaryDirectory(dir=folder) as t:
        pending=Path(t)/version
        pending.mkdir()
        model=pending/filename
        transfer(Path(source),model)
        d=load(model)
        summary=check(d,True)
        cap=limits(root,name)
        if cap['maximum'] and summary['cubes']>cap['maximum']:
            raise ValueError(f"全工程 {summary['cubes']} 块，超过项目上限 {cap['maximum']}，未生成版本")
        glb=Path(options.get('reference') or '').suffix.lower()=='.glb'
        rows=feature_review(features,summary['groups']) if features or glb else None
        sheet(d).save(pending/'preview.png')
        if clip: motion(d,clip,pending/'motion.gif')
        info,images=analyze(source=model,model=d,limits=cap,**options)
        for filename_png,im in images.items():im.save(pending/filename_png)
        if rows:info['features']=rows
        write(pending/'geometry.json',info)
        summary['complexity']=info['complexity']
        summary['notes'].extend(info['notes'])
        hashes={x.name:digest(x) for x in pending.iterdir()}
        write(pending/'report.json',dict(project=name,version=number,note=note,clip=clip,
                    date=datetime.now(timezone.utc).isoformat(),sha256=hashes,review=summary,
                    geometry=info['verdict'],details='details' in info,surfaces=glb))
        if dest.exists(): raise ValueError('版本已存在')
        pending.rename(dest)
    result={'model':str(dest/filename),'preview':str(dest/'preview.png'),'geometry':str(dest/'geometry.png'),
            'version':number,'cubes':summary['cubes'],'budget':cap,'notes':summary['notes'],'accepted':False}
    if glb:result['surfaces']=str(dest/'surfaces.png')
    if 'details' in info:result['details']=str(dest/'details.png')
    return result

def accept(root,name,number):
    if number<=0: raise ValueError('需要有效版本号')
    version=f'v{number:03}'
    src=child(child(project(root,name),OUTPUT),version)
    parent=child(child(root,APPROVED),name)
    dest=child(parent,version)
    if dest.exists(): raise ValueError('已归档，拒绝覆盖')
    parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=parent) as t:
        pending=Path(t)/version
        pending.mkdir()
        report=pending/'report.json'
        transfer(src/'report.json',report)
        info=load(report)
        expected={name+'_'+version+'.bbmodel','preview.png'}
        if info.get('geometry'):expected.update(('geometry.png','geometry.json'))
        if info.get('surfaces'):expected.add('surfaces.png')
        if info.get('details'):expected.add('details.png')
        if info.get('clip'): expected.add('motion.gif')
        if info['version']!=number or info['project']!=name or set(info['sha256'])!=expected:
            raise ValueError('报告与项目不匹配')
        for file in expected:
            path=src/file
            if linked(path): raise ValueError('禁止归档链接')
            transfer(path,pending/file)
            if digest(pending/file)!=info['sha256'][file]:
                raise ValueError('交付文件有改动，请重新生成版本 '+file)
        pending.rename(dest)
    return {'accepted':str(dest)}

def demo(root,name):
    from demo import build
    p=child(child(root,PROJECTS),name)
    if not p.exists(): create(root,name,'原创手持扫描器，校验方块、纹理与活动件。')
    elif load(project(root,name)/'project.json')['brief']!='原创手持扫描器，校验方块、纹理与活动件。':
        raise ValueError('同名项目已有其他用途，请另选示例名称')
    with TemporaryDirectory(dir=p) as t:
        source=Path(t)/'kite.bbmodel'
        write(source,build())
        return publish(root,name,source,'生成扫描器演示，电芯与遮光板联动。','survey')

def doctor():
    from importlib.metadata import version, PackageNotFoundError
    try: pillow=version('Pillow')
    except PackageNotFoundError: pillow=None
    return {'python':sys.version.split()[0],'python_path':sys.executable,'pillow':pillow,
            'ready':sys.version_info>=(3,10) and bool(pillow) and tuple(map(int,pillow.split('.')[:2]))>=(10,1),
            'ffmpeg':shutil.which('ffmpeg'),'ffprobe':shutil.which('ffprobe')}

def comparison_options(parser,profile=False):
    parser.add_argument('--part',action='extend',nargs='+',default=[],help='GMA 部件或 GLB 网格节点编号')
    parser.add_argument('--geometry-id',help='原型 geo.json 中的几何体标识')
    parser.add_argument('--axes',help='原型的长、宽、高坐标轴')
    parser.add_argument('--group',action='extend',nargs='+',default=[],help='原型骨组，含子组')
    parser.add_argument('--sections',type=float,nargs='+',help='沿全长的截面位置，单位为百分比')
    parser.add_argument('--detail',nargs=2,type=float,action='append',default=[],metavar=('START','END'),
                        help='局部白模对照的起止百分比，可重复')
    parser.add_argument('--angle',nargs=2,type=float,default=(-29,19),help='局部图的水平角和俯角')
    if not profile:
        parser.add_argument('--ref',type=Path,help='三维原型')
        parser.add_argument('--candidate-axes',help='候选的长、宽、高坐标轴')
        parser.add_argument('--candidate-group',action='extend',nargs='+',default=[],help='候选骨组，含子组')

def comparison(a):
    options=dict(parts=a.part,axes=a.axes,geometry_id=a.geometry_id,groups=a.group,details=a.detail,angle=a.angle)
    if a.sections:options['stations']=a.sections
    if a.task=='profile':options['reference']=a.file
    else:options.update(reference=a.ref,candidate_axes=a.candidate_axes,candidate_groups=a.candidate_group)
    return options

def budget_options(parser):
    parser.add_argument('--target-cubes',type=int,help='全工程目标块数，超过时提示')
    parser.add_argument('--max-cubes',type=int,help='全工程硬上限，超过时阻止出稿')

def main(argv=None):
    parser=argparse.ArgumentParser(description='Blockbench 本地制作工坊')
    parser.add_argument('-w','--workspace',type=Path,default=Path.cwd())
    sub=parser.add_subparsers(dest='task',required=True)
    sub.add_parser('doctor',help='诊断环境')
    s=sub.add_parser('intake',help='准备阶段只读清点，可传多个文件或目录')
    for flag,help_text in [('target','原型'),('style','风格样本'),('motion','动作参考')]:
        s.add_argument('--'+flag,nargs='+',action='extend',default=[],type=Path,help=help_text)
    for task,description in [('profile','分析原型轮廓与截面'),('audit','复查方块候选并可与原型对照')]:
        s=sub.add_parser(task,help=description)
        s.add_argument('file',type=Path)
        s.add_argument('--out',type=Path,help='新目录，省略时只读并返回 JSON')
        comparison_options(s,task=='profile')
        if task=='audit': s.add_argument('--project',help='按指定项目的方块预算复查')
    s=sub.add_parser('layout',help='按编辑器原坐标核对方块模型位置、尺寸和轴心')
    s.add_argument('file',type=Path)
    s.add_argument('--group',action='extend',nargs='+',default=[],help='待查组，含子组')
    s.add_argument('--geometry-id',help='待查 geo.json 中的几何体标识')
    s.add_argument('--sample-id',help='参照 geo.json 中的几何体标识')
    s.add_argument('--sample',type=Path,help='同坐标系的参照工程')
    s.add_argument('--sample-group',action='extend',nargs='+',default=[],help='参照组，含子组')
    s.add_argument('--out',type=Path,help='新建等比例叠图 PNG，省略则只读')
    sub.add_parser('init',help='初始化工作区').add_argument('--ref',action='append',default=[])
    sub.add_parser('scan',help='只读索引素材库')
    sub.add_parser('inspect',help='检查单个素材').add_argument('file',type=Path)
    s=sub.add_parser('study',help='汇总选定的方块模型风格')
    s.add_argument('files',type=Path,nargs='+')
    s.add_argument('--group',nargs='+',action='extend',default=[],help='细看指定组及子组的造型与材质')
    s.add_argument('--geometry-id',help='单份 geo.json 中的几何体标识')
    s.add_argument('--texture',type=Path,help='单个 Bedrock 几何体的逐面 UV 配套 PNG')
    s=sub.add_parser('frames',help='按指定秒数从本地视频截取参考帧')
    s.add_argument('file',type=Path)
    s.add_argument('output',type=Path)
    s.add_argument('seconds',nargs='+',type=float)
    sub.add_parser('status',help='查看项目或版本').add_argument('id',nargs='?')
    sub.add_parser('demo',help='制作原创示例').add_argument('id',nargs='?',default='Kite-03')
    s=sub.add_parser('new',help='建立独立项目，可复制多份输入')
    s.add_argument('id')
    s.add_argument('--brief',default='')
    s.add_argument('--input',action='append',default=[])
    budget_options(s)
    s=sub.add_parser('budget',help='查看或调整项目的方块目标与上限')
    s.add_argument('id')
    budget_options(s)
    s=sub.add_parser('publish',help='生成本地候选版本')
    s.add_argument('--features',type=Path,help='部件核对 JSON，GLB 出稿必填')
    s.add_argument('id')
    s.add_argument('file',type=Path)
    s.add_argument('--note',required=True)
    s.add_argument('--clip')
    comparison_options(s)
    s=sub.add_parser('accept',help='按版本号验收归档')
    s.add_argument('id')
    s.add_argument('--version',type=int,required=True)
    s=sub.add_parser('render',help='输出四视图 PNG 或指定片段 GIF')
    s.add_argument('file',type=Path)
    s.add_argument('output',type=Path)
    s.add_argument('--clip')
    s.add_argument('--view',default='hero',choices=['hero','side','top','rear','front'])
    s.add_argument('--start',type=float,default=0)
    s.add_argument('--end',type=float)
    s.add_argument('--fps',type=int,default=18)
    a=parser.parse_args(argv)
    root=a.workspace.expanduser().resolve()
    if a.task=='doctor':return doctor()
    if a.task=='intake':
        from inspect_asset import intake
        return intake(a.target,a.style,a.motion)
    if a.task=='init':return start(root,a.ref)
    if a.task in ('profile','audit'):
        from geometry import report
        cap=limits(root,a.project) if getattr(a,'project',None) else None
        return report(a.out,source=a.file if a.task=='audit' else None,limits=cap,**comparison(a))
    if a.task=='layout':
        from layout import review
        return review(a.file,a.group,a.sample,a.sample_group,a.out,a.geometry_id,a.sample_id)
    if a.task=='inspect':return inspect(a.file)
    if a.task=='study':
        from study import summarize
        return summarize(a.files,a.group,a.texture,a.geometry_id)
    if a.task=='frames':
        from study import frames
        return frames(a.file,a.output,a.seconds)
    if a.task=='render':
        from preview import sheet, motion
        d=load(a.file)
        if a.clip:
            if a.output.suffix.lower()!='.gif': raise ValueError('动画使用 .gif 扩展名')
            motion(d,a.clip,a.output,a.fps,a.view,a.start,a.end)
        else:
            if a.output.suffix.lower()!='.png': raise ValueError('四视图使用 .png 扩展名')
            im=sheet(d)
            with a.output.open('xb') as f: im.save(f,format='PNG')
        return {'output':str(a.output.resolve())}
    config(root)
    if a.task=='scan':return index(root)
    if a.task=='new':return create(root,a.id,a.brief,a.input,a.target_cubes,a.max_cubes)
    if a.task=='budget':return set_limits(root,a.id,a.target_cubes,a.max_cubes)
    if a.task=='status':return status(root,a.id)
    if a.task=='demo':return demo(root,a.id)
    if a.task=='publish':return publish(root,a.id,a.file,a.note,a.clip,features=a.features,**comparison(a))
    if a.task=='accept':return accept(root,a.id,a.version)

if __name__=='__main__':
    try:
        res=main()
        print(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False))
        if res.get('ready') is False: sys.exit(1)
    except (ValueError,OSError,ImportError,KeyError,IndexError,TypeError,AttributeError,
            ArithmeticError,subprocess.SubprocessError) as ex:
        sys.exit('操作未完成，检查输入和环境。'+str(ex))
