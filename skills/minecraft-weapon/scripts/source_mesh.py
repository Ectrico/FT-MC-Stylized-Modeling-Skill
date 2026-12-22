"""Read static LOD0 geometry from selected Source models in an uncompressed GMAD.
No archive entry is extracted. Scripts, animations and embedded instructions are never run.
"""
from pathlib import PurePosixPath
import math
import struct

LIMIT=500_000

def require(ok,what):
    if not ok: raise ValueError('模型数据无效或不支持 '+what)

def at(data,pos,fmt='i'):
    require(0<=pos<=len(data)-struct.calcsize('<'+fmt),'数据偏移')
    return struct.unpack_from('<'+fmt,data,pos)

def number(data,pos):
    return at(data,pos)[0]

def array(data,start,n,step):
    require(0<=n<=LIMIT*3 and 0<=start<=len(data)-step*n,'数组范围')
    return range(start,start+n*step,step)

def string(data,pos):
    require(0<=pos<len(data),'字符串偏移')
    end=data.find(b'\0',pos,pos+1024)
    require(end>=0,'字符串长度')
    return data[pos:end].decode('utf8','replace')

class Archive:
    def __init__(self,source):
        self.source=source
        self.entries={}
        size=source.stat().st_size
        with source.open('rb') as f:
            def take(fmt):
                return at(f.read(struct.calcsize('<'+fmt)),0,fmt)
            def field(cap=4096):
                buf=bytearray()
                while len(buf)<=cap:
                    c=f.read(1)
                    if c==b'\0':return buf.decode('utf8','replace')
                    require(c,'目录截断')
                    buf+=c
                raise ValueError('包内文本过长')
            magic,version,_,_=take('4sBQQ')
            require(magic==b'GMAD' and version in (2,3),'需要 GMAD 2 或 3')
            while field():require(f.tell()<1024*1024,'依赖列表过长')
            self.title=field()
            field(4*1024*1024)
            field()
            take('I')
            end=0
            while take('I')[0]:
                name=field().replace('\\','/').casefold()
                length,_=take('qI')
                require(name and name not in self.entries and len(self.entries)<100000
                        and 0<=length<=size-end,'目录项')
                self.entries[name]=(end,length)
                end+=length
            self.base=f.tell()
            require(self.base+end<=size,'包体截断')
        self.models=sorted(k for k in self.entries if k.endswith('.mdl'))

    def read(self,key):
        require(key in self.entries,'缺少 '+key)
        offset,size=self.entries[key]
        require(0<size<=96*1024*1024,'单个模型文件大小')
        with self.source.open('rb') as f:
            f.seek(self.base+offset)
            block=f.read(size)
            require(len(block)==size,'文件截断')
            return block

    def locate(self,query):
        q=query.casefold().replace('\\','/')
        if q in self.models:return q
        matches=[x for x in self.models if q in (PurePosixPath(x).name,PurePosixPath(x).stem)]
        require(len(matches)==1,'模型不存在或重名，请指定完整包内路径 '+q)
        return matches[0]

def header(d):
    require(at(d,0,'4si')==(b'IDST',48),'仅支持 MDL v48')
    n,start=at(d,232,'ii')
    result={}
    for j,p in enumerate(array(d,start,n,16)):
        off,count,_,index=at(d,p,'4i')
        label=string(d,p+off) or f'group{j}'
        require(label not in result,'部件重名')
        result[label]=(j,list(array(d,p+index,count,148)))
    return result

def bones(d):
    n,start=at(d,156,'ii')
    transforms={}
    for p in array(d,start,n,216):
        name=string(d,p+number(d,p))
        transforms[name]=at(d,p+96,'12f')
    return transforms

def catalog(path):
    arc=Archive(path)
    models=[]
    for k in arc.models[:256]:
        row={'path':k,'paired':all(k[:-4]+s in arc.entries for s in ('.vvd','.dx90.vtx'))}
        try:
            d=arc.read(k)
            row['bodygroups']={key:[number(d,pos+80) for pos in offsets]
                               for key,(_,offsets) in header(d).items()}
            row['bones']=list(bones(d))
        except ValueError as e:row['error']=str(e)
        models.append(row)
    return dict(title=arc.title,count=len(arc.models),models=models,truncated=len(models)<len(arc.models),
                notes=['每个部件列出各版本的顶点数，0 表示空。请选基础模型和配件，清点不等于读取完整几何。'])

def vertex_map(vvd):
    total=number(vvd,16)
    n,fix,start,_=at(vvd,48,'4i')
    offsets=array(vvd,start,total,48)
    if not n:return offsets
    mapped=[]
    for p in array(vvd,fix,n,12):
        _,first,count=at(vvd,p,'3i')
        require(first>=0 and count>=0 and first+count<=total and len(mapped)+count<=total,'顶点修正表')
        mapped.extend(offsets[first:first+count])
    require(len(mapped)==total,'顶点修正数量')
    return mapped

def indices(dx,d,model_pos,group,choice):
    def child(p,index,stride):
        n,off=at(dx,p,'ii')
        require(0<=index<n,'索引分组不匹配')
        return array(dx,p+off,n,stride)[index]
    n,off=at(dx,28,'ii')
    require(0<=group<n,'部件索引')
    b=array(dx,off,n,8)[group]
    model=child(b,choice,8)
    lod=child(model,0,12)
    n,start=at(d,model_pos+72,'ii')
    require(n==number(dx,lod),'子网格数')
    for i,m in enumerate(array(d,model_pos+start,n,116)):
        count,first=at(d,m+8,'ii')
        mesh=child(lod,i,9)
        groups,off=at(dx,mesh,'ii')
        for sg in array(dx,mesh+off,groups,25):
            nv,vo,ni,io,ns,so=at(dx,sg,'6i')
            verts=[at(dx,p+4,'H')[0] for p in array(dx,sg+vo,nv,9)]
            require(all(x<count for x in verts),'网格顶点范围')
            array(dx,sg+io,ni,2)
            for strip in array(dx,sg+so,ns,27):
                num,idx=at(dx,strip,'ii')
                require(at(dx,strip+18,'B')[0]&1 and num%3==0 and
                        0<=idx<=ni and 0<=num<=ni-idx,'仅支持三角面列表')
                for p in array(dx,sg+io+idx*2,num//3,6):
                    ids=at(dx,p,'3H')
                    require(max(ids)<nv,'三角面索引')
                    yield tuple(first+verts[v] for v in ids)

def transform(matrix,pt):
    # poseToBone is an inverse rigid transform. Undo translation and transpose the rotation.
    return tuple(sum(matrix[4*j+i]*(pt[j]-matrix[4*j+3]) for j in range(3)) for i in range(3))

def mesh(path,parts):
    arc=Archive(path)
    if not parts:
        require(len(arc.models)==1,'包内有多个或零个模型，请先 inspect 并用 --part 指定')
        parts=arc.models
    base=None
    included=set()
    total=0
    for spec in parts:
        key,_,joint=spec.partition('@')
        name,sep,selection=key.partition('#')
        k=arc.locate(name)
        require((k,joint) not in included,'重复模型，请在同一选项中合并部件')
        included.add((k,joint))
        d=arc.read(k)
        groups=header(d)
        if base is None:base=bones(d)
        if joint:require(len(included)>1 and joint in base,'基础模型中没有此挂点 '+joint)
        v=arc.read(k[:-4]+'.vvd')
        dx=arc.read(k[:-4]+'.dx90.vtx')
        require(at(v,0,'4si')==(b'IDSV',4) and number(dx,0)==7 and
                d[8:12]==v[8:12]==dx[16:20],'MDL / VVD / VTX 版本或校验标识不一致')
        offsets=vertex_map(v)
        chosen={}
        if sep:
            for entry in selection.split(','):
                label,_,value=entry.partition('=')
                require(label in groups and label not in chosen and value.isdecimal(),'部件选择 '+entry)
                chosen[label]=int(value)
        else: chosen=dict.fromkeys(groups,0)
        before=total
        for label,choice in chosen.items():
            j,models=groups[label]
            require(choice<len(models),'部件版本 '+label)
            m=models[choice]
            count,begin=at(d,m+80,'ii')
            if not count:continue
            require(begin%48==0 and begin>=0 and 0<count<=len(offsets)-begin//48,'顶点地址')
            points=[at(v,p+16,'fff') for p in offsets[begin//48:begin//48+count]]
            if joint:points=[transform(base[joint],pt) for pt in points]
            require(all(math.isfinite(x) for pt in points for x in pt),'非有限坐标')
            for f in indices(dx,d,m,j,choice):
                require(0<=min(f) and max(f)<count,'部件顶点数')
                total+=1
                require(total<=LIMIT,'三角面数量超限')
                yield tuple(points[j] for j in f)
        require(total>before,'所选模型没有非空三角面 '+name)
