"""Offline GLB 2.0 study. Embedded data only, no URI resolution or scene execution."""
from io import BytesIO
import json
from math import isfinite, sqrt
from pathlib import Path
from struct import Struct, unpack_from

from PIL import Image

IDENTITY = tuple(float(i % 5 == 0) for i in range(16))
LIMIT = 500000


def item(seq, index):
    if type(index) is not int or not 0 <= index < len(seq):
        raise ValueError('GLB 索引越界')
    return seq[index]


def local(node):
    if 'matrix' in node:
        m = node['matrix']
        if len(m) != 16 or not all(map(isfinite, m)):
            raise ValueError('GLB 节点矩阵无效')
        return m
    a, b, c = node.get('scale', (1, 1, 1))
    u, v, w = node.get('translation', (0, 0, 0))
    q = node.get('rotation', (0, 0, 0, 1))
    length = sqrt(sum(t*t for t in q))
    if not length:
        raise ValueError('GLB 旋转四元数无效')
    x, y, z, r = [t / length for t in q]
    return (a*(1-2*y*y-2*z*z), 2*a*(x*y+r*z), 2*a*(x*z-r*y), 0,
            2*b*(x*y-r*z), b*(1-2*x*x-2*z*z), 2*b*(y*z+r*x), 0,
            2*c*(x*z+r*y), 2*c*(y*z-r*x), c*(1-2*x*x-2*y*y), 0, u, v, w, 1)


def compose(a, b):
    return tuple(sum(a[i+4*k]*b[4*j+k] for k in range(4))
                 for j in range(4) for i in range(4))


def transform(m, p):
    x, y, z = p
    return tuple(m[i]*x+m[i+4]*y+m[i+8]*z+m[i+12] for i in range(3))


class Asset:
    def __init__(self, path, parts=()):
        path = Path(path)
        if not 28 <= path.stat().st_size <= 256*1024**2:
            raise ValueError('GLB 长度无效或超过 256 MiB')
        buf = path.read_bytes()
        magic, version, size, count, tag = unpack_from('<4sIII4s', buf)
        if (magic, version, size, tag) != (b'glTF', 2, len(buf), b'JSON') or count+28 > size:
            raise ValueError('需要 GLB 2.0 和内嵌 BIN')
        d = self.doc = json.loads(buf[20:20+count].decode('utf8'))
        length, kind = unpack_from('<I4s', buf, 20+count)
        if kind != b'BIN\0' or length+count+28 != size or d['asset']['version'] != '2.0':
            raise ValueError('GLB 数据块无效')
        if d.get('extensionsRequired') or len(d['buffers']) != 1 or 'uri' in d['buffers'][0]:
            raise ValueError('不支持必需扩展、外部缓冲区或压缩，请先在可信工具中展开')
        n = d['buffers'][0]['byteLength']
        if not 0 <= length-n <= 3:
            raise ValueError('GLB 缓冲区长度无效')
        self.data = memoryview(buf)[28+count:28+count+n]
        self.images = {}
        self.pixels = 0
        self.parts = []
        self.notes = []
        nodes = d['nodes']
        roots = item(d['scenes'], d.get('scene', 0)).get('nodes', [])
        queue = [(i, IDENTITY) for i in reversed(roots)]
        seen, wanted, used = set(), set(parts), set()
        triangles = vertices = 0
        modes = set()
        while queue:
            i, parent = queue.pop()
            node = item(nodes, i)
            if i in seen:
                raise ValueError('GLB 节点循环或重复引用')
            seen.add(i)
            world = compose(parent, local(node))
            queue.extend((j, world) for j in reversed(node.get('children', [])))
            if 'mesh' not in node or (wanted and str(i) not in wanted):
                continue
            used.add(str(i))
            mesh = item(d['meshes'], node['mesh'])
            skinned = 'skin' in node
            modes.add(skinned)
            for j, p in enumerate(mesh['primitives']):
                if p.get('mode', 4) != 4 or p.get('targets') or p.get('extensions'):
                    raise ValueError('只支持普通三角面，请先烘焙形变并展开压缩')
                attr = p['attributes']
                acc = item(d['accessors'], attr['POSITION'])
                vertices += acc['count']
                if vertices > LIMIT*3 or acc['componentType'] != 5126:
                    raise ValueError('GLB 顶点超限或位置格式不支持')
                pos = self.read(attr['POSITION'], 'VEC3')
                if not skinned:
                    pos = [transform(world, v) for v in pos]
                if not all(isfinite(x) for v in pos for x in v):
                    raise ValueError('GLB 非有限坐标')
                idx = ([k for k, in self.read(p['indices'], 'SCALAR')]
                       if 'indices' in p else range(len(pos)))
                triangles += len(idx)//3
                if len(idx) % 3 or triangles > LIMIT or min(idx) < 0 or max(idx) >= len(pos):
                    raise ValueError('GLB 面索引无效或超过 50 万面')
                material = item(d['materials'], p['material']) if 'material' in p else {}
                info = dict(node=i, primitive=j, name=node.get('name', mesh.get('name', '')),
                            triangles=len(idx)//3, material=material.get('name', p.get('material')),
                            alpha=material.get('alphaMode', 'OPAQUE'), skinned=skinned,
                            bounds=[[op(col) for col in zip(*pos)] for op in (min, max)])
                self.parts.append((info, pos, idx, attr, material))
        if not self.parts or wanted-used:
            raise ValueError('指定的 GLB 网格节点不存在，请用 inspect 核对 --part 编号')
        self.mixed = len(modes) > 1
        if self.mixed:
            self.notes.append('混合蒙皮与刚性节点，按节点编号分开分析或先烘焙到同一坐标系。')
        if True in modes:
            self.notes.append('蒙皮仅分析网格绑定空间，未应用骨骼动画与场景变换，核对多件装配和实际单位。')
        self.info = dict(triangles=triangles, parts=[p[0] for p in self.parts], notes=self.notes)

    def view(self, index):
        v = item(self.doc['bufferViews'], index)
        start, n = v.get('byteOffset', 0), v['byteLength']
        if v['buffer'] != 0 or start < 0 or n < 1 or start+n > len(self.data):
            raise ValueError('GLB 视图越界')
        return self.data[start:start+n], v.get('byteStride')

    def read(self, index, kind):
        a = item(self.doc['accessors'], index)
        code = a['componentType']
        if a['type'] != kind or 'sparse' in a or code not in (5121, 5123, 5125, 5126):
            raise ValueError('GLB 属性格式不支持')
        if kind == 'SCALAR' and (code == 5126 or a.get('normalized')):
            raise ValueError('GLB 索引必须为无符号整数')
        fmt = Struct('<'+{5121:'B', 5123:'H', 5125:'I', 5126:'f'}[code] *
                     {'SCALAR':1, 'VEC2':2, 'VEC3':3}[kind])
        data, stride = self.view(a['bufferView'])
        stride = fmt.size if stride is None else stride
        off, n = a.get('byteOffset', 0), a['count']
        if (off < 0 or not 1 <= n <= LIMIT*3 or stride < fmt.size
                or off+(n-1)*stride+fmt.size > len(data)):
            raise ValueError('GLB 属性越界')
        values = [fmt.unpack_from(data, off+i*stride) for i in range(n)]
        if a.get('normalized'):
            top = {5121:255, 5123:65535}[code]
            return [tuple(c/top for c in v) for v in values]
        return values

    def faces(self):
        if self.mixed:
            raise ValueError('混合蒙皮与刚性节点，请用 --part 单独选取或先烘焙到同一坐标系')
        for _, pos, idx, _, _ in self.parts:
            for i in range(0, len(idx), 3):
                yield pos[idx[i]], pos[idx[i+1]], pos[idx[i+2]]

    def surface(self, material, attr, size):
        pbr = material.get('pbrMetallicRoughness', {})
        rgba = pbr.get('baseColorFactor', (1, 1, 1, 1))
        tex = pbr.get('baseColorTexture')
        if not tex:
            return [(0, 0)]*size, None, rgba
        if tex.get('extensions'):
            raise ValueError('请先烘焙贴图坐标变换')
        index = item(self.doc['textures'], tex['index'])['source']
        if index not in self.images:
            source = item(self.doc['images'], index)
            if 'uri' in source or 'bufferView' not in source:
                raise ValueError('仅预览内嵌 PNG/JPEG，不读取外部地址')
            with Image.open(BytesIO(self.view(source['bufferView'])[0]), formats=['PNG','JPEG']) as im:
                self.pixels += im.width*im.height
                if self.pixels > 64*1024**2:
                    raise ValueError('GLB 贴图总像素超限')
                self.images[index] = im.convert('RGBA')
        uv = self.read(attr['TEXCOORD_'+str(tex.get('texCoord', 0))], 'VEC2')
        if len(uv) != size or not all(isfinite(v) for pair in uv for v in pair):
            raise ValueError('GLB 贴图坐标无效')
        return uv, self.images[index], rgba
