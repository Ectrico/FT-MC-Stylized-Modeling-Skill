"""Static geometry regressions use only small, synthetic in-memory fixtures."""
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills'/'ft-mc-modeling'/'scripts'))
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

    def test_profile_endpoints_front_back_and_inner_clearance(self):
        from shapes import profile_edge
        shell=self.m
        profile=[(-3,0),(-2,1),(2,1),(3,0)]
        faces=[(profile_edge(shell,self.group,'beam',a,b,-2,4,.25,'#343758'),'up')
               for a,b in zip(profile,profile[1:])]
        liner=shell.box(self.group,'liner',(0,0,2),(1,1,.2),'#111111')
        hidden=shell.group('hidden')
        shell.box(hidden,'plug',(0,0,-2),(1,1,.2),'#111111')
        model=shell.finish()
        model['groups'][-1]['visibility']=False
        def probe():
            return geo.profile_report(geo.static_corners(model),faces,profile,-2,4)
        report=probe()
        for edge in report['edges']:self.assertLess(edge['corner_error'],1e-5)
        for join in report['joins']:
            self.assertLess(max(join['front_gap'],join['back_gap']),1e-5)
        corners=geo.static_corners(model)
        self.assertEqual(geo.front_hits(corners,0,0),[(1.9,liner)])
        self.assertFalse(geo.front_hits(corners,1,0))
        self.assertEqual(geo.front_hits(corners,2.5,.4)[0][1],faces[-1][0])
        model['groups'][-1]['visibility']=True
        self.assertLess(geo.front_hits(geo.static_corners(model),0,0)[0][0],-2)
        # Same slope, but only one end plane has slipped.
        model['elements'][0]['from'][2]+=.15
        gap=probe()['joins'][0]
        self.assertAlmostEqual(gap['front_gap'],.15,places=5)
        self.assertLess(gap['back_gap'],1e-5)
        model['groups'][0]['rotation']=[0,0,5]
        self.assertGreater(probe()['edges'][1]['corner_error'],.1)
        with self.assertRaises(ValueError):
            profile_edge(shell,self.group,'bad',(0,0),(0,0),-1,1,.2,'#222222')

    def test_supported_center_does_not_hide_overhang(self):
        m=self.m
        m.box(self.group,'foot',(0,0,0),(2,1,2),'#222222')
        base=m.box(m.group('lid',parent=self.group),'plate',(0,1,0),(4,1,2),'#555555')
        body=m.finish()
        report=geo.support_report(body,base,['case'],5)
        self.assertEqual((report['unseated'],report['missing']),(10,10))
        with self.assertRaises(ValueError):geo.support_report(body,base,['lid'])
        m.box(self.group,'shelf',(0,-.5,0),(4,1,2),'#333333')
        report=geo.support_report(m.finish(),base,['case'],5)
        self.assertEqual((report['missing'],report['unseated'],report['max_gap']),(0,10,.5))
        m.box(self.group,'skin',(0,.25,0),(4,.5,2),'#666666')
        self.assertEqual(geo.support_report(m.finish(),base,['case'],5)['unseated'],0)

    def test_matched_opening_area(self):
        original=dict(start=20,end=40,center=5,height=10,area=8)
        for area,expected in ((6,-25),(9,None),(12,50)):
            changes=[]
            self.assertEqual(geo.unmatched([original],[dict(original,area=area)],changes),([],[]))
            self.assertEqual([c['area_change_pct'] for c in changes],[] if expected is None else [expected])

    def test_whole_slot_ends_and_mirrored_pairs(self):
        from craft import slot_runs,paint
        self.assertEqual(list(slot_runs(3,16)),[])
        self.assertEqual(list(slot_runs(18,2)),[])
        for width in range(7,28):
            height=13
            runs=list(slot_runs(width,height))
            self.assertEqual(list(slot_runs(width,height,mirror=True)),[(width-2-x,y) for x,y in runs])
            tile=paint('#888888','slot','east',width,height)
            for x,y in runs:
                self.assertTrue(2<=x<width-3)
                self.assertEqual(tile.getpixel((x+1,y+1))[0],110)
                self.assertEqual(tile.getpixel((x+2,y+1))[0],148)
            self.assertEqual(len({sum(y==j for _,y in runs) for j in range(2,height-2)}),1)

    def test_compact_primitives(self):
        from shapes import octagon,rail_tooth,simplify_profile
        from complexity import breakdown
        from preview import Scene
        body=self.m
        self.assertEqual(len(octagon(body,self.group,'pipe',(0,0,0),2,9,'#225577')),4)
        from math import cos,sin,pi
        pts=[p for corners,_ in Scene(body.finish()).vertices(0) for p in corners]
        for i in range(8):
            a=i*pi/4
            self.assertAlmostEqual(max(p[0]*cos(a)+p[1]*sin(a) for p in pts),1,places=4)
        ring=Model('ring')
        self.assertEqual(len(octagon(ring,ring.group('rim'),'end',(0,0,0),2,1,'#225577',.12)),8)
        for i,(_,corners,_) in enumerate(Scene(ring.finish()).cubes):
            a=i*pi/4
            projections=[-p[0]*sin(a)+p[1]*cos(a) for p in corners]
            self.assertAlmostEqual(min(projections),.88,places=4)
            self.assertAlmostEqual(max(projections),1,places=4)
        with self.assertRaises(ValueError):octagon(ring,'rim','end',(0,0,0),2,1,'#225577',1)
        rail=ring.group('rail')
        for i in range(3):
            self.assertEqual(len(rail_tooth(ring,rail,str(i),(0,2,i),(2,.4,.6),'#225577')),3)
        ring.save(self.file)
        self.assertEqual(example(self.file,['rail'])['local_groups']['rail']['bevel_45'],6)
        self.assertFalse(breakdown(load(self.file))['notes'])
        curve=[(0,0),(1,.01),(2,0),(3,0),(4,2),(5,2)]
        self.assertEqual(simplify_profile(curve,.1,[2]),[curve[i] for i in (0,2,3,4,5)])
        with self.assertRaises(ValueError):simplify_profile(curve,.1,[6])

    def test_budget_and_filtered_audit(self):
        root=self.folder/'work'
        w.start(root,[])
        cli=['-w',str(root)]
        with self.assertRaises(ValueError):
            w.main(cli+['new','test','--target-cubes','5','--max-cubes','4'])
        w.main(cli+['new','test','--target-cubes','2','--max-cubes','3'])
        child=self.m.group('slot',parent=self.group)
        for i in range(3):
            self.m.box(child,str(i),(0,0,i),(1,1,1),'#345678')
        self.m.box(self.m.group('other'),'hidden',(1,0,0),(1,1,4),'#345678')
        self.m.data['elements'][-1]['visibility']=False
        self.m.save(self.file)
        audit=w.main(cli+['audit',str(self.file),'--project','test','--candidate-group','slot'])
        info=audit['complexity']
        self.assertEqual(sum(p['cubes'] for p in info['parts']),4)
        self.assertTrue(info['over_maximum'])
        publish=cli+['publish','test',str(self.file),'--note','draft']
        with self.assertRaisesRegex(ValueError,'上限'):w.main(publish)
        self.assertEqual(w.status(root,'test')['versions'],[])
        with self.assertRaises(ValueError):w.main(cli+['budget','test','--max-cubes','0'])
        self.assertEqual(w.status(root,'test')['budget']['maximum'],3)
        w.main(cli+['budget','test','--max-cubes','4'])
        self.assertEqual(w.main(cli+['budget','test']),dict(target=2,maximum=4))
        result=w.main(publish)
        self.assertTrue(any('高于目标' in note for note in result['notes']))
        self.assertEqual(load(Path(result['model']).parent/'report.json')['review']['complexity']['cubes'],4)

    def test_unset_limits_and_style_flags(self):
        from complexity import breakdown
        for i in range(16):
            self.m.box(self.group,str(i),(0,1,0),(.2,.1,4),'#112233',rotation=(0,0,i*22.5))
        rail=self.m.group('顶部导轨')
        for i in range(5):self.m.box(rail,str(i),(0,2,i),(1,.1,.5),'#112233')
        cost=breakdown(self.m.data)
        self.assertIsNone(cost['maximum'])
        self.assertFalse(cost['over_maximum'])
        self.assertTrue(any('斜面' in n for n in cost['notes']))
        self.assertTrue(any('八面' in n for n in cost['notes']))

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

    def test_vehicle_railing_is_not_a_track_tooth(self):
        from complexity import breakdown
        g=self.m.group('deck_railings')
        self.m.box(g,'bar',(0,1,2),(1,1,5),'#123456')
        self.assertFalse(breakdown(self.m.finish())['notes'])

    def test_original_coordinates_and_shared_grid(self):
        self.m.box(self.group,'body',(0,2,3),(2,4,10),'#123456')
        self.m.save(self.file)
        other=self.folder/'offset.bbmodel'
        other_data=load(self.file)
        for field in ('from','to','origin'):
            other_data['elements'][0][field][1]+=2
        other.write_text(json.dumps(other_data),encoding='utf8')
        # A translation is invisible to a normalized silhouette check.
        self.assertEqual(geo.geometry(self.file)[0],geo.geometry(other)[0])
        opts=['layout',str(other),'--sample',str(self.file)]
        raw=w.main(opts)
        self.assertEqual(raw['model']['min_xyz'],[-1,2,-2])
        self.assertEqual(raw['model']['size_xyz'],[2,4,10])
        self.assertEqual(raw['sample']['min_xyz'],[-1,0,-2])
        self.assertEqual(len(list(self.folder.iterdir())),2)
        pic=self.folder/'coords.png'
        w.main(opts+['--out',str(pic)])
        with Image.open(pic) as im:
            colors={rgb for _,rgb in im.getcolors(4096)}
            self.assertTrue({(9,125,121),(207,93,40),(37,61,85)}<=colors)
        with self.assertRaises(FileExistsError):w.main(opts+['--out',str(pic)])
        with self.assertRaises(ValueError):w.main(['layout',str(other),'--sample-group','body'])

    def test_layout_transformed_pivot_and_hidden_groups(self):
        child=self.m.group('wheel',origin=(2,0,0),parent=self.group)
        self.m.box(child,'rim',(2,0,0),(2,4,6),'#123456')
        ghost=self.m.group('unused')
        self.m.box(ghost,'helper',(60,0,0),(1,1,1),'#445566')
        data=self.m.finish()
        data['groups'][0]['rotation']=[0,0,90]
        data['groups'][2]['visibility']=False
        self.file.write_text(json.dumps(data),encoding='utf8')
        self.assertEqual(w.main(['layout',str(self.file)])['model']['cubes'],1)
        part=w.main(['layout',str(self.file),'--group','wheel'])['model']
        for got,want in zip(part['pivots'][0]['xyz'],[0,2,0]):self.assertAlmostEqual(got,want)
        for got,want in zip(part['size_xyz'],[4,2,6]):self.assertAlmostEqual(got,want)
        with self.assertRaises(ValueError):w.main(['layout',str(self.file),'--group','unused'])

    def test_select_bedrock_body_and_sample_uv(self):
        body=dict(description=dict(identifier='geometry.cart',texture_width=8,texture_height=8),
                  bones=[dict(name='cabin',pivot=[2,1,3],cubes=[
                      dict(origin=[1,0,-3],size=[2,2,8],uv=dict(north=dict(uv=[4,0],uv_size=[-4,4])))])])
        spare=dict(description=dict(identifier='geometry.wheel',texture_width=8,texture_height=8),
                   bones=[dict(name='spare',cubes=[dict(origin=[10,0,0],size=[2,2,2],uv=[0,0])])])
        f=self.folder/'cart.geo.json'
        f.write_text(json.dumps({'minecraft:geometry':[spare,body]}))
        tex=self.folder/'paint.png'
        im=Image.new('RGB',(16,16),'#cc1122')
        im.paste('#113355',(0,0,8,8))
        im.save(tex)
        before=[digest(f),digest(tex)]
        self.assertEqual(inspect(f)['geometry'][1]['id'],'geometry.cart')
        args=[str(f),'--geometry-id','geometry.cart']
        profile=w.main(['profile',*args])['reference']
        self.assertEqual(profile['geometry_id'],'geometry.cart')
        self.assertEqual(profile['size'],[8,2,2])
        layout=w.main(['layout',*args,'--sample',str(f),'--sample-id','geometry.wheel'])
        self.assertEqual(layout['model']['pivots'][0]['xyz'],[-2,1,3])
        self.assertEqual(layout['sample']['min_xyz'],[-12,0,0])
        info=w.main(['study',*args,'--texture',str(tex),'--group','cabin'])['samples'][0]
        panel=info['local_groups']['cabin']
        self.assertEqual(panel['median_density'],4)
        self.assertEqual(panel['swatches'],['#113355'])
        self.assertFalse(w.main(['study',*args])['samples'][0]['atlas_swatches'])
        for opts in (['layout',str(f)],['profile',str(f),'--geometry-id','missing'],
                     ['study',str(f),'--geometry-id','geometry.wheel','--texture',str(tex)],
                     ['study',str(f),str(f),'--texture',str(tex)]):
            with self.assertRaises(ValueError):w.main(opts)
        self.m.box(self.group,'cab',(-2,1,1),(2,2,8),'#113355')
        self.m.save(self.file)
        cmd=['-w',str(self.folder/'ws')]
        w.main(cmd+['init'])
        w.main(cmd+['new','cart'])
        opt=['--ref',*args]
        audit=w.main(['audit',str(self.file),*opt])
        version=w.main(cmd+['publish','cart',str(self.file),'--note','cart',*opt])
        report=load(Path(version['model']).with_name('geometry.json'))
        self.assertEqual(report['reference'],audit['reference'])
        self.assertEqual(report['reference']['geometry_id'],'geometry.cart')
        self.assertEqual([digest(f),digest(tex)],before)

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

    def test_open_notches(self):
        reference=Image.new('L',(1016,120))
        ImageDraw.Draw(reference).rectangle((8,13,1008,103),fill=255)
        current=reference.copy()
        draw=ImageDraw.Draw(current)
        draw.rectangle((450,86,452,103),fill=0)
        draw.rectangle((453,94,454,103),fill=0)  # two-step return
        draw.rectangle((655,13,657,35),fill=0)
        draw.rectangle((225,13,330,39),fill=0)  # broad recess
        draw.rectangle((409,13,410,14),fill=0)  # shallow
        draw.rectangle((155,56,157,70),fill=0)  # enclosed
        draw.rectangle((995,72,1008,103),fill=0)  # open end
        found=geo.open_notches(reference,current,10)
        self.assertEqual([(e['start'],e['end']) for e in found],[(44.2,44.7),(64.7,65.)])
        self.assertAlmostEqual(found[0]['depth'],1.8)
        self.assertGreater(found[0]['center'],0)
        self.assertLess(found[1]['center'],0)
        self.assertEqual(len(geo.holes(current,10)),1)
        self.assertFalse(geo.open_notches(current,current,10))
        ImageDraw.Draw(reference).rectangle((447,86,451,103),fill=0)
        self.assertEqual(len(geo.open_notches(reference,current,10)),1)
        windows=geo.opening_windows({'side':dict(open_notches=found),'top':{}})
        self.assertEqual(len(windows),2)

    def test_opening_windows(self):
        def slit(x,y,area=.1):
            return dict(start=x-.1,end=x+.1,area=area,center=y)
        views={'side':dict(extra_openings=[slit(1,0),slit(1.1,.1,.02),slit(20,5,1)]),
               'top':dict(extra_openings=[slit(1,0)])}
        self.assertEqual(geo.opening_windows(views),[(0,1.,0),(1,1.,0)])
        views['side']['extra_openings']=[slit(i*4,1) for i in range(15)]
        self.assertEqual(len(geo.opening_windows(views)),8)
        self.assertFalse(geo.opening_windows({'side':{},'top':{}}))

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
