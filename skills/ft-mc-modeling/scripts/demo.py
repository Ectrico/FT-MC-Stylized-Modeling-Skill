"""Kite 03 • an original fictional survey tool with a removable power cassette."""
from craft import Model

def build():
    m=Model('kite03')
    hull=m.group('frame',(0,8,1))
    head=m.group('scanner',(0,9,-7),hull)
    pack=m.group('cell',(0,6,-2),hull)
    lens=m.group('shutter',(0,10,-10),head)
    stock=m.group('brace',(0,8,7),hull)
    ink='#263443'
    slate='#495e70'
    steel='#82949c'
    deep='#143441'
    teal='#007d83'
    mint='#52e8d6'
    orange='#ff7828'
    bone='#e3ddc8'
    white='#fff4d8'
    def part(g,n,y,z,w,h,d,col,style='edge',angle=0,x=0):
        m.box(g,n,(x,y,z),(w,h,d),col,style,(angle,0,0))
    part(hull,'spine',8.65,0,3.28,3.46,14,ink,'metal')
    part(hull,'top seam',10.54,.15,2.8,.5,12.85,slate)
    part(hull,'shell',9.05,1.62,3.68,2.74,7.9,bone,'panel')
    part(hull,'back cap',9,6.18,3.54,2.93,1.3,teal)
    part(hull,'cell socket',6.95,-2.58,3.36,1.22,4.23,deep)
    part(hull,'underside',6.82,2.65,2.84,.63,5.99,slate)
    part(hull,'handle',4.06,4.68,2.26,5.84,2.95,ink,'rib',-16)
    part(hull,'shoe',1.26,5.48,2.51,.61,3.21,teal,'metal',-9)
    part(hull,'key',5.84,1.52,.8,1.42,.74,orange,'edge',-25)
    part(hull,'guard',4.55,1.68,.86,.38,3.47,slate)
    part(hull,'front guard',5.47,.07,.86,2.03,.43,slate)
    for s in (-1,1):
        part(hull,'stripe',8.99,3.97,.09,2.04,.5,teal,'flat',-20,s*1.85)
        part(hull,'stripe',8.99,3.06,.09,2.04,.28,teal,'flat',-20,s*1.85)
        part(hull,'badge',9.01,.02,.17,1.38,3.42,deep,'flat',0,s*1.89)
        for i in range(3):
            part(hull,'status',9.08,-.94+.88*i,.17,.55,.47,mint if i<2 else orange,'flat',0,s*2)
        part(hull,'grip inset',4.01,4.62,.18,3.7,1.87,slate,'rib',-16,s*1.12)
        part(head,'radiator',8.75,-4.63,.55,2.85,4.16,teal,'slot',0,1.69*s)
    part(head,'front shoe',6.78,-6.53,3.03,.64,3.67,ink)
    part(head,'housing',8.73,-8.64,3.59,3.47,3.98,teal,'panel')
    part(head,'collar',8.74,-10.64,3.91,3.84,.69,orange)
    part(head,'nozzle',8.73,-12.27,2.86,2.86,2.78,slate,'metal')
    for i in range(4):
        part(head,'band',8.73,-11.29-i*.51,3.29,3.29,.22,ink)
    part(head,'rim',8.73,-13.87,3.45,3.48,.74,deep)
    part(head,'light ring',8.73,-14.26,2.64,2.64,.09,mint,'flat')
    part(head,'aperture',8.73,-14.34,1.96,1.96,.13,ink,'flat')
    part(head,'core',8.73,-14.42,.98,.98,.09,mint,'flat')
    part(lens,'shade',10.63,-8.16,3.35,.57,3.5,white)
    for i in range(6):
        part(hull,'fin',10.98,-4.97+i*.69,2.41,.45,.41,ink)
    part(hull,'scope base',10.99,2.42,2.72,.66,3.6,deep)
    for s in (-1,1):
        part(hull,'scope pillar',11.91,2.56,.39,1.86,1.43,orange,'metal',0,1.1*s)
    part(hull,'bridge',12.85,2.56,2.57,.34,1.49,deep)
    part(hull,'marker',11.56,2.53,.28,.42,.45,mint)
    part(pack,'power',4.84,-2.64,2.45,3.53,3.49,orange,'panel')
    part(pack,'power foot',3.05,-2.64,2.8,.65,3.89,deep)
    for s in (-1,1):
        part(pack,'charge line',4.81,-2.67,.11,2.12,1.7,ink,'flat',0,1.23*s)
        for j in range(3):
            part(pack,'meter',4.22+j*.56,-2.67,.15,.31,1.03,mint,'flat',0,1.26*s)
    part(stock,'coupler',8.65,7.21,2.88,2.61,1.3,ink)
    part(stock,'upper strut',9.29,10.34,1.86,.92,6.66,steel,'metal')
    part(stock,'lower strut',7.01,10.21,1.47,.68,6.93,slate,'metal',17)
    part(stock,'rest',9.81,11.51,2.92,1.13,5.18,bone,'panel')
    part(stock,'end',7.75,13.95,3.12,5.38,1.52,teal)
    part(stock,'bumper',7.66,14.92,3.27,5.85,.61,ink,'rib')
    part(stock,'tag',7.58,13.12,3.17,1.05,.36,orange)
    m.clip('survey',2.4,[
        (hull,'rotation',[(0,(0,0,0)),(.3,(1,3,-3)),(.65,(5,11,-12)),(1.2,(6,14,-15)),
                           (1.68,(3,9,-8)),(2.18,(-.7,-1,1.5)),(2.4,(0,0,0))]),
        (pack,'position',[(0,(0,0,0)),(.36,(0,0,0)),(.52,(0,-1.62,0)),(.65,(0,-1.84,0)),
                           (1.3,(0,-1.84,0)),(1.52,(0,-.06,0)),(1.6,(0,0,0))]),
        (lens,'position',[(0,(0,0,0)),(.61,(0,0,0)),(.86,(0,.27,2.25)),(1.4,(0,.27,2.25)),
                           (1.63,(0,0,0))])],loop='loop')
    return m.finish()
