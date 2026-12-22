"""Run with python -m unittest discover -s tests -v (no game, private assets or network)."""
import copy
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'skills'/'ft-mc-modeling'/'scripts')]
import install
from tools import release
from inspect_asset import check, digest, inspect, load
from demo import build
from craft import Model
from preview import motion, sample
from study import summarize
import workshop as w

class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=build()
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'中文 工坊'
        self.external=Path(temp.name)/'外部 参考'
        self.external.mkdir()
        self.src=self.external/'浅蓝.bbmodel'
        w.write(self.src,self.model)
        self.orig=digest(self.src)
        w.start(self.root,[self.external])
    def test_workspace(self):
        self.assertEqual(w.index(self.root)['count'],1)
        with self.assertRaises(ValueError):w.start(self.root,[])
        name='蓝色 01'
        w.create(self.root,name,'初稿',[self.src])
        self.assertEqual(w.status(self.root,None)['projects'],[name])
        self.assertEqual(w.status(self.root,name)['inputs'],[self.src.name])
        self.assertEqual(digest(w.project(self.root,name)/w.INPUT/self.src.name),self.orig)
        with self.assertRaises(ValueError):w.create(self.root,name)
        with self.assertRaises(FileExistsError):w.create(self.root,'重复输入','',[self.src]*2)
        self.assertFalse((self.root/w.PROJECTS/'重复输入').exists())
        self.assertEqual(len(summarize([self.src])['samples']),1)
        self.assertEqual(digest(self.src),self.orig)
    def test_intake_without_workspace(self):
        unused=self.root.parent/'未创建'
        result=w.main(['-w',str(unused),'intake','--target',str(self.src)])
        self.assertEqual(result['stage'],'review')
        self.assertEqual(result['issues'],[])
        self.assertEqual(result['target_models'],[{'id':'M1','path':str(self.src.resolve())}])
        self.assertEqual(digest(self.src),self.orig)
        self.assertFalse(unused.exists())
        self.assertFalse((self.root/'index.json').exists())
        self.assertEqual(w.status(self.root,None)['projects'],[])
    def test_intake_multiple_sources(self):
        dirs=[self.root/x for x in ('左侧 参考','右侧 参考','样本二')]
        for folder in dirs:folder.mkdir()
        for folder in dirs[:2]:(folder/'mesh.OBJ').write_bytes(b'v 1 1 1')
        (dirs[2]/'side.geo.json').write_bytes(b'{}')
        video=dirs[2]/'clip.mp4'
        video.write_bytes(b'')
        result=w.main(['intake','--target',str(dirs[0]),str(dirs[1]),
                       '--target',str(dirs[0]/'mesh.OBJ'),
                       '--style',str(self.external),'--style',str(dirs[2]/'side.geo.json'),
                       '--motion',str(video)])
        self.assertEqual(result['counts'],dict(target=2,style=2,motion=1))
        self.assertEqual(result['sources'][2]['overlap'],1)
        self.assertEqual([x['id'] for x in result['target_models']],['M1','M2'])
        self.assertEqual([Path(x['path']).parent for x in result['target_models']],dirs[:2])
        self.assertEqual(result['stage'],'review')
    def test_intake_nested_and_partial(self):
        child=self.external/'nested'
        child.mkdir()
        (child/'other.glb').write_bytes(b'')
        res=w.main(['intake','--target',str(self.external),str(child),str(self.root/'missing'),
                    '--style',str(self.src),str(self.root/w.LIBRARY)])
        self.assertEqual(res['counts'],dict(target=2,style=1))
        self.assertEqual(len(res['target_models']),2)
        self.assertEqual(res['sources'][1]['overlap'],1)
        self.assertEqual(len(res['issues']),2)
        self.assertEqual(res['stage'],'review')
    def test_intake_photos_only(self):
        image=self.external/'side.png'
        Image.new('RGB',(4,4)).save(image)
        result=w.main(['intake','--target',str(image)])
        self.assertEqual(result['sources'][0]['counts'],dict(image=1))
        self.assertEqual(result['target_models'],[])
        self.assertEqual(result['issues'],[])
        self.assertEqual(result['stage'],'review')
    def test_traversal(self):
        for name in ('','..','../X','a/b','a\\b','AUX','NUL','con','a.','.. ','*','a:b'):
            with self.assertRaises(ValueError):w.create(self.root,name)
    def test_invalid_model(self):
        for mutation in ('hierarchy','texture','time','target','image'):
            d=copy.deepcopy(self.model)
            tr=d['animations'][0]['animators']
            if mutation=='hierarchy':d['outliner'].append('invalid')
            if mutation=='texture':d['elements'][0]['faces']['up']['texture']=100
            if mutation=='time':next(iter(tr.values()))['keyframes'][0]['time']=-1
            if mutation=='target':tr['invalid']=tr.pop(next(iter(tr)))
            if mutation=='image':d['textures'][0]['source']=''
            with self.assertRaises(ValueError):check(d,True)
    def test_existing_input_and_animation(self):
        self.assertGreater(inspect(self.src)['cubes'],50)
        self.assertEqual(check(self.model,True)['notes'],[])
        d=copy.deepcopy(self.model)
        track=next(iter(d['animations'][0]['animators'].values()))['keyframes']
        self.assertEqual(sample(track,0),(0,0,0))
        self.assertEqual(sample(track,.15),(.5,1.5,-1.5))
        track[0]['interpolation']='step'
        self.assertEqual(sample(track,.15),(0,0,0))
        track[0]['data_points'][0]['x']='variable.position'
        with self.assertRaises(ValueError):sample(track,.15)
        gif=self.root/'clip.gif'
        motion(self.model,'survey',gif,fps=10,start=.3,end=.6)
        with Image.open(gif) as result:self.assertEqual(result.n_frames,3)
        with self.assertRaises(ValueError):motion(self.model,'missing',gif)
    def test_authoring(self):
        m=Model('sample')
        g=m.group('body')
        m.box(g,'core',(0,0,0),(2,3,4),'#436789',rotation=(10,0,0))
        dst=self.root/'sample.bbmodel'
        m.save(dst)
        with self.assertRaises(FileExistsError):m.save(dst)
        self.assertEqual(inspect(dst)['tilted'],1)
        self.assertEqual(len(load(dst)['textures']),1)
    def test_versions(self):
        w.create(self.root,'test')
        a=w.publish(self.root,'test',self.src,'first')
        b=w.publish(self.root,'test',self.src,'second')
        self.assertEqual(w.status(self.root,'test')['versions'],[1,2])
        self.assertEqual(w.status(self.root,'test')['accepted'],[])
        self.assertEqual(digest(a['model']),self.orig)
        saved=Path(w.accept(self.root,'test',1)['accepted'])
        self.assertEqual(digest(saved/Path(a['model']).name),self.orig)
        with self.assertRaises(ValueError):w.accept(self.root,'test',1)
        Path(b['model']).write_bytes(b'edited')
        with self.assertRaises(ValueError):w.accept(self.root,'test',2)
        self.assertEqual(w.status(self.root,'test')['accepted'],[1])
        self.assertEqual(digest(self.src),self.orig)
    def test_rollback(self):
        w.create(self.root,'test')
        with patch('preview.sheet',side_effect=ValueError('invalid')):
            with self.assertRaises(ValueError):w.publish(self.root,'test',self.src,'fail')
        self.assertEqual(list((w.project(self.root,'test')/w.OUTPUT).iterdir()),[])
    def test_install(self):
        home=self.root/'home'
        dest=home/'skills'/install.PUBLIC
        install.run(home)
        self.assertTrue((dest/'SKILL.md').exists())
        self.assertIn('已是',install.run(home))
        subprocess.run([sys.executable,str(dest/'scripts'/'workshop.py'),'doctor'],
                       check=True,stdout=subprocess.DEVNULL)
        install.run(home,remove=True)
        self.assertFalse(dest.exists())
        self.assertEqual(len(list((home/'workshop-backups').iterdir())),1)
        install.run(home)
        (dest/'SKILL.md').write_text('edited',encoding='utf8')
        with self.assertRaises(ValueError):install.run(home)
        self.assertEqual((dest/'SKILL.md').read_text(),'edited')
    def test_release_names(self):
        paths=(ROOT/'public-files.txt').read_text(encoding='utf8')
        prefix=f'skills/{install.PUBLIC}/'
        self.assertIn(prefix+'SKILL.md',release.allowed(paths))
        previous=paths.replace(prefix,'skills/minecraft-weapon/')
        with self.assertRaises(ValueError):release.allowed(previous)
        self.assertEqual(release.allowed(previous,legacy=True),set(previous.splitlines()))
        with self.assertRaises(ValueError):release.allowed(paths,legacy=True)
        # Build from a clean, stand-alone repository, including its own manifest.
        repo=self.root/'checkout'
        repo.mkdir()
        for name in release.allowed(paths):
            dst=repo/name
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_bytes((ROOT/name).read_bytes())
        def git(*args):
            subprocess.run(['git','-c','user.name=Example','-c','user.email=example@localhost',*args],
                           cwd=repo,check=True,capture_output=True)
        git('init','-q')
        git('add','.')
        git('commit','-qm','init')
        with patch.object(release,'ROOT',repo),patch('builtins.print'):
            release.archive()
        archive,=(repo/'dist').glob(release.PROJECT+'-*.zip')
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(set(z.namelist()),{release.PROJECT+'/'+p for p in paths.splitlines()})
            z.extractall(self.root/'package')
        home=self.root/'installed'
        source=self.root/'package'/release.PROJECT
        subprocess.run([sys.executable,str(source/'install.py'),'--home',str(home)],
                       check=True,capture_output=True)
        self.assertEqual(install.inventory(home/'skills'/install.PUBLIC),
                         install.inventory(source/'skills'/install.PUBLIC))
    def test_gallery(self):
        paths=(ROOT/'public-files.txt').read_text(encoding='utf8')
        readme=(ROOT/'README.md').read_text(encoding='utf8')
        images={p for p in release.allowed(paths) if p.startswith('gallery/')}
        self.assertTrue(images)
        self.assertEqual(images,set(re.findall(r'!\[[^\]]*\]\((gallery/[^)]+)\)',readme)))
        for path in images:
            with self.subTest(path=path):
                data=(ROOT/path).read_bytes()
                with Image.open(ROOT/path) as image:
                    self.assertEqual(image.format,'PNG')
                    self.assertFalse(image.info)
                    image.verify()
                with patch.object(release,'blob',return_value=data+b'extra'):
                    with self.assertRaises(ValueError):release.verify(path,'tampered')
                with self.assertRaises(ValueError):release.screen('other.md',data)
        for path in ('gallery/extra.png','gallery/raw.bbmodel','gallery/notes.md'):
            with self.assertRaises(ValueError):release.allowed(paths+path+'\n')
    def test_guard(self):
        paths=(ROOT/'public-files.txt').read_text(encoding='utf8')
        self.assertIn('install.py',release.allowed(paths))
        for path in ['private/x.py','skills/other/SKILL.md','tests/raw.bbmodel',
                     'tools/../x.py','skills/ft-mc-modeling/ref.png','tools/private/a.py']:
            with self.assertRaises(ValueError):release.allowed(paths+path+'\n')
        for data in (b'\0', b'a'*500, b'Q'+b':/user/asset', b'ghp_'+b'A'*22):
            with self.assertRaises(ValueError):release.screen('sample',data)
    def test_staged_and_history(self):
        repo=self.root/'isolation'
        repo.mkdir()
        def git(*args):
            return subprocess.check_output(['git','-c','user.name=Example','-c',
                'user.email=example@localhost',*args],cwd=repo,stderr=subprocess.STDOUT)
        git('init','-q')
        (repo/'public-files.txt').write_bytes(b'public-files.txt\n')
        git('add','public-files.txt')
        with patch.object(release,'ROOT',repo):
            self.assertEqual(len(release.audit()),1)
            git('commit','-qm','first')
            (repo/'private').mkdir()
            (repo/'private'/'sample.png').write_bytes(b'placeholder')
            git('add','-f','private/sample.png')
            with self.assertRaises(ValueError):release.audit()
            git('commit','-qm','unwanted')
            git('rm','--cached','private/sample.png')
            git('commit','-qm','removed')
            self.assertEqual(len(release.audit()),1)
            with self.assertRaises(ValueError):release.history()

if __name__=='__main__':
    unittest.main()
