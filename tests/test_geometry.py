"""Static geometry regressions use only small, synthetic in-memory fixtures."""
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills'/'minecraft-weapon'/'scripts'))
from craft import Model
import geometry as geo
from inspect_asset import digest,inspect,load
from shapes import taper,strip
from source_mesh import mesh
from study import example
import workshop as w

def archive(path,broken=False):
    """One triangle, an empty alternative, and a translated attachment point."""
    def put(data,p,*ints):
        struct.pack_into('<'+'i'*len(ints),data,p,*ints)
    mdl=bytearray(960)
    mdl[:4]=b'IDST'
    put(mdl,4,48,123)
    put(mdl,156,1,244)
    put(mdl,244,684)
    struct.pack_into('<12f',mdl,244+96,1,0,0,-5,0,1,0,0,0,0,1,0)
    mdl[928:932]=b'tag\0'
    put(mdl,232,1,460)
    put(mdl,460,480,2,0,16)
    mdl[940:944]=b'cap\0'
    put(mdl,476+72,1,296,3,0)
    put(mdl,772+8,3,0)
    vvd=bytearray(220)
    vvd[:4]=b'IDSV'
    put(vvd,4,4,123,1,3)
    put(vvd,48,1,64,76,0)
    put(vvd,64,0,0,3)
    for i,pt in enumerate([(0,0,0),(3,0,1),(0,1,0)]):
        struct.pack_into('<fff',vvd,76+48*i+16,*pt)
    dx=bytearray(168)
    put(dx,0,7)
    put(dx,16,321 if broken else 123)
    put(dx,28,1,36)
    put(dx,36,1,8)
    put(dx,44,1,8)
    put(dx,52,1,12)
    put(dx,64,1,9)
    put(dx,73,3,25,3,52,1,58)
    for i in range(3):struct.pack_into('<H',dx,98+9*i+4,i)
    struct.pack_into('<3H',dx,125,0,1,2)
    put(dx,131,3,0)
    dx[149]=1
    entries=[('prop.mdl',mdl),('prop.vvd',vvd),('prop.dx90.vtx',dx),('../ignore.lua',b'ignored')]
    data=struct.pack('<4sBQQ',b'GMAD',3,0,0)+b'\0Test\0\0\0'+bytes(4)
    for i,(key,block) in enumerate(entries,1):
        data+=struct.pack('<I',i)+key.encode()+b'\0'+struct.pack('<qI',len(block),0)
    path.write_bytes(data+bytes(4)+b''.join(block for _,block in entries))

class Geometry(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.file=self.folder/'样本.bbmodel'
        self.pack=self.folder/'样本.gma'
        self.m=Model('specimen',density=7)
        self.group=self.m.group('case')

    def test_package(self):
        archive(self.pack)
        self.assertEqual(inspect(self.pack)['models'][0]['bodygroups'],{'cap':[3,0]})
        self.assertEqual(len(w.main(['intake','--target',str(self.pack)])['target_models']),1)
        self.assertEqual(list(mesh(self.pack,[]))[0][1],(3,0,1))
        self.assertEqual(list(mesh(self.pack,['prop','prop#cap=0@tag']))[1][1],(8,0,1))
        for args in [['prop#cap=1'],['prop@unknown'],['prop#bad=0'],['prop','prop']]:
            with self.assertRaises(ValueError):list(mesh(self.pack,args))
        self.assertEqual(list(self.folder.iterdir()),[self.pack])
        archive(self.pack,True)
        with self.assertRaises(ValueError):list(mesh(self.pack,[]))
        self.pack.write_bytes(b'GMAD')
        with self.assertRaises(ValueError):inspect(self.pack)

    def test_obj_axis_and_read_only(self):
        obj=self.folder/'a.obj'
        obj.write_text('v 0 0 0\nv 10 0 0\nv 10 1 1\nv 0 1 1\nf -4/1 -3 -2 -1\n')
        profile=w.main(['profile',str(obj),'--axes=-x,y,z','--sections','35'])
        self.assertEqual(profile['reference']['triangles'],2)
        self.assertEqual(profile['sections'][0]['reference']['width'],10)
        self.assertEqual(list(self.folder.iterdir()),[obj])
        with self.assertRaises(ValueError):geo.geometry(obj,'x,x,z')
        with self.assertRaises(ValueError):geo.report(None,reference=obj,stations=[0])
        obj.write_text('v 10 1 1\nf 1 0 2')
        with self.assertRaises(ValueError):geo.geometry(obj)

    def test_concave_obj_is_not_filled(self):
        f=self.folder/'notch.obj'
        f.write_text('v 0 0 0\nv 4 0 0\nv 4 3 0\nv 2 1 0\nv 0 3 0\nf 1 2 3 4 5')
        with self.assertRaisesRegex(ValueError,'三角化'):geo.geometry(f,'x,z,y')

    def test_study_selected_subtree(self):
        panel=self.m.group('inset',parent=self.group)
        self.m.box(panel,'plate',(0,0,0),(2,2,6),'#006633','flat')
        self.m.box(self.m.group('extra'),'spare',(0,1,0),(2,1,18),'#990000')
        self.m.save(self.file)
        sample=w.main(['study',str(self.file),'--group','case'])['samples'][0]
        local=sample['local_groups']['case']
        self.assertEqual(local['cubes'],1)
        self.assertIn('#006633',local['swatches'])
        self.assertEqual(local['median_density'],7)
        self.assertNotIn('extra',sample['local_groups'])
        info=w.main(['profile',str(self.file),'--group','case'])['reference']
        self.assertEqual(info['size'],[6,2,2])

    def test_bone_selection(self):
        f=self.folder/'sample.geo.json'
        bones=[dict(name='parent',pivot=[0,0,0],rotation=[0,0,90]),
               dict(name='child',parent='parent',cubes=[dict(origin=[1,0,0],size=[1,2,8])]),
               dict(name='other',cubes=[dict(origin=[4,0,0],size=[1,2,6])])]
        f.write_text(json.dumps({'minecraft:geometry':[dict(bones=bones)]}))
        _,info=geo.geometry(f,groups=['parent'])
        self.assertEqual(info['size'],[8,2,1])
        self.assertAlmostEqual(info['origin'][2],-1.5)
        with self.assertRaises(ValueError):geo.geometry(f,groups=['wrong'])

    def test_rounded_profile_and_material(self):
        taper(self.m,self.group,'shell',0,16,4,(2,2),(-2,-2),1.4,'#35738d',steps=4)
        self.m.save(self.file)
        box=Model('box',density=5)
        box.box(box.group('case'),'core',(0,0,8),(4,4,16),'#674624','flat',
                face_styles={'east':('#574624','crosshatch')})
        info=geo.report(None,reference=self.file,source=self.file,model=box.finish(),stations=[42])
        row=info['sections'][0]
        self.assertEqual(row['width_change_pct'],0)
        self.assertEqual(row['height_change_pct'],0)
        self.assertGreater(row['shape_delta'],.08)
        self.assertEqual(info['material']['flat'],5)
        self.assertIn('z',example(self.file)['local_groups']['case']['tilt_axes'])

    def test_closed_and_open_strips(self):
        strip(self.m,self.group,'outline',[(0,0),(2,2),(6,2),(8,0),(0,0)],
              'zy',0,1,.18,'#265565')
        triangles,_=geo.geometry(self.file,model=self.m.finish())
        view,_=geo.measure([],triangles,2)
        self.assertEqual(len(view['model_openings']),1)
        self.assertEqual(geo.unmatched(view['model_openings'],view['model_openings']),([],[]))
        with self.assertRaises(ValueError):
            strip(self.m,self.group,'line',[(0,0),(0,0)],'xy',0,1,.2,'#456789')

    def test_taper_no_slits(self):
        taper(self.m,self.group,'cover',0,18,3,(1.5,1),(-1,-3),.55,'#36748a',trim='#184657')
        triangles,info=geo.geometry(self.file,model=self.m.finish())
        self.assertAlmostEqual(info['size'][0],18,places=4)
        for axis in (1,2):
            view,_=geo.measure([],triangles,axis)
            self.assertFalse(view['model_openings'])
        for x in (8,32,55,89):
            a=geo.dimensions(geo.cut(triangles,x))
            self.assertAlmostEqual(a['width'],3/18*100,places=3)
            self.assertAlmostEqual(a['height'],(2.5+x*.015)/18*100,places=3)

    def test_hole_runs(self):
        im=Image.new('L',(150,50))
        draw=ImageDraw.Draw(im)
        draw.rectangle((6,5,140,45),fill=255)
        for x in range(10,131,10):draw.rectangle((x,20,x+2,24),fill=0)
        draw.point((10,10),fill=0)
        draw.rectangle((40,5,54,11),fill=0)
        openings=geo.holes(im,10)
        self.assertEqual(len(openings),13)
        view={'missing_openings':[],'extra_openings':openings,'model_openings':openings}
        self.assertIn('13 个',geo.review(True,True,[],dict(side=view),None)[0])

    def test_compare_publish_and_archive(self):
        self.m.box(self.group,'body',(0,0,0),(1,1,10),'#224466')
        self.m.save(self.file)
        archive(self.pack)
        root=self.folder/'work'
        w.start(root,[])
        w.create(root,'sample')
        opts=['--ref',str(self.pack),'--part','prop#cap=0','prop@tag','--detail','1','65']
        cli=['-w',str(root),'publish','sample',str(self.file),'--note','review']
        res=w.main(cli+opts)
        p=Path(res['model']).parent
        self.assertEqual(load(p/'geometry.json')['reference']['triangles'],2)
        for png in ('geometry.png','details.png'):
            with Image.open(p/png) as im:im.verify()
        (p/'details.png').write_bytes(b'changed')
        with self.assertRaises(ValueError):w.accept(root,'sample',1)
        with self.assertRaises(ValueError):w.main(cli+opts+['--detail','100','0'])
        self.assertEqual(w.status(root,'sample')['versions'],[1])
        report=load(p/'report.json')
        for item in ('geometry','details'):report.pop(item)
        for item in ('geometry.json','geometry.png','details.png'):report['sha256'].pop(item)
        (p/'report.json').write_text(json.dumps(report),encoding='utf8')
        self.assertTrue(w.accept(root,'sample',1)['accepted'])

    def test_audit_out_is_new(self):
        self.m.box(self.group,'body',(0,0,0),(2,2,12),'#336699')
        self.m.save(self.file)
        sha=digest(self.file)
        out=self.folder/'新'/'复查'
        args=['audit',str(self.file),'--out',str(out)]
        self.assertEqual(w.main(args)['verdict'],'manual_review')
        with self.assertRaises(ValueError):w.main(args)
        self.assertEqual(digest(self.file),sha)
        self.assertIn('没有原型',load(out/'geometry.json')['notes'][0])
