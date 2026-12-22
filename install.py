"""Install a reviewed Skill in the selected local skills directory. No network operations."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

BASE=Path(__file__).resolve().parent
STAMP='.workshop-install'
PUBLIC='ft-mc-modeling'

def plain(path):
    if path.is_symlink() or (path.exists() and getattr(path.lstat(),'st_file_attributes',0)&1024):
        raise ValueError('拒绝操作链接或目录联接 '+str(path))

def inventory(folder):
    result={}
    for path in sorted(folder.rglob('*')):
        plain(path)
        rel=path.relative_to(folder)
        if '__pycache__' in rel.parts or str(rel)==STAMP or path.is_dir(): continue
        if not path.is_file(): raise ValueError('遇到非普通文件 '+str(rel))
        result[rel.as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    return result

def run(home,extra=None,remove=False):
    src=Path(extra).absolute() if extra else BASE/'skills'/PUBLIC
    plain(src)
    name=src.name
    if not re.fullmatch('[a-z0-9]+(-[a-z0-9]+)*',name) or (extra and name==PUBLIC):
        raise ValueError('无效 Skill 目录名')
    skills=home/'skills'
    dest=skills/name
    plain(dest)
    if dest.resolve()==src.resolve() or src.resolve() in dest.resolve().parents:
        raise ValueError('源码与安装位置不能重叠')
    old=None
    if dest.exists():
        marker=dest/STAMP
        plain(marker)
        if not marker.is_file(): raise ValueError('已有同名目录，未覆盖 '+str(dest))
        old=json.loads(marker.read_text(encoding='utf8'))
        if old!=inventory(dest): raise ValueError('安装目录已有手动修改，未覆盖 '+str(dest))
    if remove and old is None:return '尚未安装 '+name
    if not remove:
        files=inventory(src)
        if not extra:
            prefix='skills/'+name+'/'
            expected={x[len(prefix):] for x in (BASE/'public-files.txt').read_text(
                encoding='utf8').splitlines() if x.startswith(prefix)}
            if set(files)!=expected: raise ValueError('通用 Skill 文件与发行清单不匹配')
        if not re.search(r'^name: '+re.escape(name)+r'$',(src/'SKILL.md').read_text(
                encoding='utf8'),re.MULTILINE):
            raise ValueError('目录与 Skill 名不匹配')
        if files==old:return '已是当前版本 '+str(dest)
    skills.mkdir(parents=True,exist_ok=True)
    backup=home/'workshop-backups'/(name+'-'+uuid4().hex[:12])
    with TemporaryDirectory(dir=home) as tmp:
        pending=Path(tmp)/name
        if not remove:
            for file in files:
                target=pending/file
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src/file,target)
            if inventory(pending)!=files: raise ValueError('复制校验失败')
            (pending/STAMP).write_text(json.dumps(files,indent=2),encoding='utf8')
        if old is not None:
            backup.parent.mkdir(exist_ok=True)
            dest.rename(backup)
        if remove:return '已移至备份 '+str(backup)
        try:
            pending.rename(dest)
        except OSError:
            if old is not None:backup.rename(dest)
            raise
    return '已安装 '+str(dest)+('，原版备份在 '+str(backup) if old is not None else '')

if __name__=='__main__':
    p=argparse.ArgumentParser(description='安装或更新 FT Minecraft 风格化建模 Skill')
    p.add_argument('--home',type=Path,default=Path(os.getenv('CODEX_HOME') or Path.home()/'.codex'))
    p.add_argument('--extra',type=Path,help='仅安装指定的受信任本地扩展目录')
    p.add_argument('--remove',action='store_true',help='移出技能目录并保留备份')
    args=p.parse_args()
    try:
        if sys.version_info<(3,10):raise ValueError('需要 Python 3.10 或更新版本')
        print(run(args.home.expanduser().resolve(),args.extra,args.remove))
        if not args.remove:
            print('重新打开所用的 AI 客户端后使用。渲染需要 Pillow 10.1 或更新版本。')
    except (OSError,ValueError) as e:
        sys.exit('安装操作未完成。'+str(e))
