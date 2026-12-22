"""Check the Git index, reachable commits, and build a source archive from HEAD only."""
import argparse
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
LIST='public-files.txt'
PROJECT='FT-MC-Stylized-Modeling-Skill'
# Pin each reviewed README render to its path. Keep old digests for history checks.
GALLERY={
    'gallery/comparison.png':{'89d081414319a5360db8bcf936a29cdc75566657f3aac7de6956e76c05e84d45'},
    'gallery/finishes.png':{'b7ef0f274f8291c9becd87397667cb7e9918e6d4d1271ffac052a93c1afabaa5'},
    'gallery/motion.png':{'d590e31b44c0e9cce5db00ba417d2801de860fb5e574893e057f8ff1b399e89f'},
    'gallery/vehicles.png':{'2ece0c00a89d66075f92c8b3d009c34280578fcfb1d14eba68d47c6281510841'},
    'gallery/workshop.png':{'8e740370f0b3aa56f2ad61931334d625674d622af5f1fbe4a6f7408cfcd09fe5'},
}
# Only the pre-rename history is allowed to use the previous Skill directory.
LEGACY_TIP='9d365caa801ba6b8eb5d9f3e13a98a62f2eaf4a3'
RULES=[
    r'(?i)(?<![a-z])[a-z]:[\\/]|/(?:Users|home)/[^/\s]+/|\\\\[\w.-]+\\',
    r'(?i)github_pat_[a-z0-9_]{12,}|gh[pousr]_\w{16,}|sk-[a-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----',
    r'[A-Za-z0-9+/]{400,}={0,2}',
]

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)

@lru_cache(maxsize=1)
def local_rules():
    path=ROOT/'private'/'blocked.local.txt'
    if not path.is_file():return []
    return [re.escape(x.strip()) for x in path.read_text(encoding='utf8').splitlines() if x.strip()]

def screen(name,data):
    if len(data)>512*1024 or b'\x00' in data:raise ValueError('文件超限或非文本 '+name)
    content=data.decode('utf8')
    for pat in RULES+local_rules():
        if re.search(pat,content,re.I):raise ValueError('疑似本地路径、敏感标识或嵌入数据 '+name)
    return content

def allowed(text,*,legacy=False):
    prefix='skills/minecraft-weapon/' if legacy else 'skills/ft-mc-modeling/'
    paths=text.splitlines()
    for path in paths:
        if path in GALLERY:continue
        if not re.fullmatch(r'(?:[a-zA-Z0-9_.-]+/)*[a-zA-Z0-9_.-]+|安装\.cmd',path):
            raise ValueError('清单路径不规范')
        if path.split('/')[0] not in ('.githooks','skills','tools','tests') and '/' in path:
            raise ValueError('禁止额外顶层目录')
        if path.startswith('skills/') and not path.startswith(prefix):
            raise ValueError('扩展包不可进入公开清单')
        if any(x.lower() in ('private','workspaces','.git','..','.') for x in path.split('/')):
            raise ValueError('禁止本地目录')
        if path not in ('.gitattributes','.gitignore','.githooks/pre-commit','.githooks/pre-push',
                        LIST,'安装.cmd') and not path.endswith(('.py','.md','.yaml')):
            raise ValueError('禁止资产或其他文件格式')
    if len(set(x.casefold() for x in paths))!=len(paths) or LIST not in paths:
        raise ValueError('清单有重复或不完整')
    return set(paths)

def entries(rev=None):
    raw=git('ls-tree','-rz',rev) if rev else git('ls-files','--stage','-z')
    items={}
    for line in raw.split(b'\0'):
        if not line:continue
        head,path=line.split(b'\t',1)
        name=path.decode('utf8')
        mode,a,b=head.decode().split()
        if (mode not in ('100644','100755') or (rev and a!='blob') or
            (not rev and b!='0') or name in items):
            raise ValueError('拒绝链接、嵌套仓库或冲突文件 '+name)
        items[name]=b if rev else a
    return items

@lru_cache(maxsize=512)
def blob(oid):
    return git('cat-file','blob',oid)

@lru_cache(maxsize=4096)
def verify(path,oid):
    data=blob(oid)
    if path in GALLERY:
        if sha256(data).hexdigest() not in GALLERY[path]:
            raise ValueError('展示图与审核内容不符 '+path)
    else:
        screen(path,data)

def audit(rev=None,*,legacy=False):
    items=entries(rev)
    if LIST not in items: raise ValueError('缺少公开清单')
    expected=allowed(screen(LIST,blob(items[LIST])),legacy=legacy)
    if set(items)!=expected:
        raise ValueError('公开清单与 Git 不一致 '+str(sorted(expected.symmetric_difference(items))[:6]))
    for name,oid in items.items():verify(name,oid)
    return items

def history(extra=()):
    revs=git('rev-list','--all',*extra).decode().splitlines()
    if not revs:raise ValueError('没有提交')
    legacy=set(git('rev-list',LEGACY_TIP).decode().splitlines()) if LEGACY_TIP in revs else set()
    for rev in revs:
        screen('提交说明 '+rev[:8],git('show','-s','--format=%B',rev))
        audit(rev,legacy=rev in legacy)
    return len(revs)

def archive():
    rev=git('rev-parse','HEAD').decode().strip()
    history([rev])
    items=audit(rev)
    if items!=audit() or git('diff','--name-only'):
        raise ValueError('请先提交或收好未完成的公开修改')
    path=ROOT/'dist'/(PROJECT+'-'+rev[:10]+'.zip')
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED) as out:
        for name,oid in sorted(items.items()):
            data=blob(oid)
            if name.endswith('.cmd'):data=data.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
            out.writestr(PROJECT+'/'+name,data)
    print('已从公开提交生成',path)

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('action',choices=['staged','history','push','zip','hooks'])
    task=args.parse_args().action
    try:
        if task=='staged':print('暂存区通过',len(audit()),'份文件')
        elif task=='hooks':
            git('config','--local','core.hooksPath','.githooks')
            for name in ('pre-commit','pre-push'):(ROOT/'.githooks'/name).chmod(0o755)
            print('已启用当前仓库的本地检查')
        elif task=='zip':archive()
        else:
            extra=[]
            if task=='push':
                for line in sys.stdin:
                    _,oid,dest,_=line.split()
                    if set(oid)=={'0'}: continue
                    if not dest.startswith(('refs/heads/','refs/tags/')) or git(
                            'cat-file','-t',oid).strip()!=b'commit':
                        raise ValueError('公开推送仅接受分支与指向提交的轻量标签')
                    screen('远端引用',dest.encode())
                    extra.append(oid)
            print('历史检查通过',history(extra),'个提交')
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        sys.exit('公开检查失败。'+str(e))
