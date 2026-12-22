"""Offline scenes are synthetic, including the checker and all assembly coordinates."""
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills'/'ft-mc-modeling'/'scripts'))
from contacts import components
from craft import Model
from geometry import static_scene, geometry
from glb import Asset
from inspect_asset import inspect, load
from preview import Scene
import workshop as w


def fixture(path, mutate=None):
    data=bytearray()
    for x,y,z,u,v in [(0,0,0,0,0),(1,0,1,255,0),(.5,1,0,0,255)]:
        data.extend(struct.pack('<3fBBxx',x,y,z,u,v))
    data.extend(struct.pack('<3Hxx',0,1,2))
    png=BytesIO()
    Image.new('RGB',(2,2),'#aa2200').save(png,format='PNG')
    data.extend(png.getvalue())
    d=dict(asset={'version':'2.0'},scene=0,scenes=[{'nodes':[0]}],
           nodes=[dict(children=[1],translation=[3,2,1],scale=[2,2,2]),
                  dict(name='shell',mesh=0,translation=[1,0,0]),dict(mesh=0)],
           meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,TEXCOORD_0=2),
                                         indices=1,material=0)])],
           materials=[dict(name='brick',pbrMetallicRoughness=dict(baseColorTexture={'index':0}))],
           textures=[dict(source=0)],images=[dict(bufferView=2,mimeType='image/png')],
           buffers=[dict(byteLength=len(data))],
           bufferViews=[dict(buffer=0,byteLength=48,byteStride=16),
                        dict(buffer=0,byteOffset=48,byteLength=6),
                        dict(buffer=0,byteOffset=56,byteLength=len(png.getvalue()))],
           accessors=[dict(bufferView=0,componentType=5126,type='VEC3',count=3),
                      dict(bufferView=1,componentType=5123,type='SCALAR',count=3),
                      dict(bufferView=0,componentType=5121,type='VEC2',byteOffset=12,
                           normalized=True,count=3)])
    if mutate:
        mutate(d)
    meta=json.dumps(d).encode()
    meta+=b' '*(-len(meta)%4)
    data+=b'\x00'*(-len(data)%4)
    path.write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(meta)+len(data),len(meta),b'JSON')
                     +meta+struct.pack('<I4s',len(data),b'BIN\0')+data)


class GlbTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.ref=self.root/'case.glb'
        fixture(self.ref)

    def test_assembly_and_texture(self):
        raw=inspect(self.ref)
        self.assertEqual(raw['triangles'],1)
        self.assertEqual(raw['parts'][0]['bounds'],[[5,2,1],[7,4,3]])
        oriented,info=geometry(self.ref,'y,-z,x',['1'])
        self.assertEqual(info['size'],[2,2,2])
        self.assertEqual(oriented[0][1],(0,-50,50))
        data=Asset(self.ref)
        _,pos,_,attr,mat=data.parts[0]
        uv,tex,_=data.surface(mat,attr,len(pos))
        self.assertEqual(uv[2],(0,1))
        self.assertEqual(tex.getpixel((0,0)),(170,34,0,255))
        with self.assertRaises(ValueError):Asset(self.ref,['2'])
        fixture(self.ref,lambda d:d['nodes'][1].update(skin=0))
        self.assertEqual(inspect(self.ref)['parts'][0]['bounds'],[[0,0,0],[1,1,1]])
        self.assertTrue(inspect(self.ref)['notes'])

    def test_reject_invalid_data(self):
        for change in [lambda d:d['nodes'][1].update(children=[0]),
                       lambda d:d['accessors'][0].update(byteOffset=10000),
                       lambda d:d['buffers'][0].update(uri='external.bin'),
                       lambda d:d['meshes'][0]['primitives'][0].update(mode=1),
                       lambda d:d['accessors'][0].update(count=9)]:
            fixture(self.ref,change)
            with self.assertRaises(ValueError):Asset(self.ref)
        fixture(self.ref,lambda d:d['images'][0].update(uri='unknown.png'))
        data=Asset(self.ref)
        _,pos,_,attr,mat=data.parts[0]
        with self.assertRaises(ValueError):data.surface(mat,attr,len(pos))
        self.ref.write_bytes(self.ref.read_bytes()[:-1])
        with self.assertRaises(ValueError):Asset(self.ref)

    def test_contact_rotation(self):
        m=Model('trial')
        g=m.group('frame')
        m.box(g,'ramp',(0,0,0),(4,.2,.3),'#eeeeee',rotation=(0,0,45))
        m.box(g,'connected',(1.3,1.3,0),(.2,.2,.2),'#333333')
        m.box(g,'free',(1,-1,0),(.2,.2,.2),'#777777')
        parts=components(static_scene(m.finish()))
        self.assertEqual([x['cubes'] for x in parts['components']],[2,1])

    def test_front_back_alpha(self):
        m=Model('layers')
        g=m.group('pane')
        m.box(g,'glass',(0,0,-1),(2,2,.1),'#00ff00')
        m.box(g,'body',(0,0,0),(2,2,.1),'#ff0000')
        scene=Scene(m.finish())
        im=scene.maps[0][0]
        for x in range(im.width):
            for y in range(im.height):
                r,g,b,a=im.getpixel((x,y))
                if g>r:im.putpixel((x,y),(r,g,b,72))
        rgb=scene.render('front',80,80)[0].getpixel((40,40))
        self.assertTrue(rgb[0]>rgb[1]>20,rgb)

    def test_review_publish_and_accept(self):
        home=self.root/'work'
        w.start(home,[])
        w.create(home,'case','case')
        m=Model('case')
        m.group('fixture')
        m.box('fixture','shell',(1,1,1),(1,2,1),'#ae8a77')
        src=self.root/'cube.bbmodel'
        m.save(src)
        path=self.root/'features.json'
        rows=[dict(view=v,groups=['fixture'],feature='shell',decision='one solid')
              for v in ['front','back','profile']]
        for data in [None,rows[:2],[*rows,dict(rows[0],groups=['missing'])]]:
            if data is not None:w.write(path,data)
            with self.assertRaises(ValueError):
                w.publish(home,'case',src,'study',reference=self.ref,features=path if data else None)
            if data is not None:path.unlink()
        w.write(path,rows)
        args=['-w',str(home),'publish','case',str(src),'--note','study','--ref',str(self.ref),
              '--features',str(path),'--axes','y,x,z','--candidate-axes','y,x,z']
        result=w.main(args)
        self.assertEqual(result['version'],1)
        self.assertTrue(Path(result['surfaces']).is_file())
        target=Path(w.accept(home,'case',1)['accepted'])
        self.assertTrue((target/'surfaces.png').is_file())
        self.assertEqual(load(target/'geometry.json')['features'],rows)
