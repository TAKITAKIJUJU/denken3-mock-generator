"""Value-free circuit/field sketches for the isolated full Theory candidate bank."""
from functools import lru_cache
from xml.etree import ElementTree as ET

from schemdraw import Drawing, elements as e

NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)


@lru_cache(maxsize=10)
def sketch(kind):
    d=Drawing(canvas='svg', show=False)
    d.config(unit=2, inches_per_unit=.39, fontsize=10, font='sans-serif',
             color='#22354b', lw=1.8, margin=.28)
    def line(a,b): d.add(e.Line().at(a).to(b))
    def arrow(a,b): d.add(e.Arrow().at(a).to(b))
    def text(a,s): d.add(e.Label().at(a).label(s,fontsize=10))
    def res(a,b): d.add(e.ResistorIEC().at(a).to(b))
    def cap(a,b): d.add(e.Capacitor().at(a).to(b))
    def dot(a): d.add(e.Dot(radius=.065).at(a))
    def pin(a): d.add(e.Dot(open=True,radius=.075).at(a))
    def meter(cls,start,end):
        # MeterV/A inherit Source's default vertical orientation. With 0.23,
        # .to() alone can leave a disconnected vertical lead on a horizontal row.
        m=d.add(cls().right().at(start).length(end[0]-start[0]))
        if start[1]!=end[1] or any(abs(x-y)>1e-8 for a,b in ((start,m.start),(end,m.end)) for x,y in zip(a,b)):
            raise ValueError('meter terminals do not meet the horizontal branch')
    if kind=='cap_series_voltage':
        cap((0,0),(2.6,0));cap((2.6,0),(5.2,0));pin((0,0));dot((2.6,0));pin((5.2,0))
        text((1.3,.6),'C1');text((3.9,.6),'C2');text((0,.55),'+');text((5.2,.55),'−')
    elif kind=='cap_share_voltage':
        for x,s in [(0,'C1'),(4.5,'C2')]:
            cap((x,0),(x,2.4));text((x+(.7 if x else -.7),1.2),s)
        line((0,0),(4.5,0));line((0,2.4),(1.9,2.4));line((2.55,2.4),(4.5,2.4))
        pin((2.55,2.4));line((1.9,2.4),(2.52,2.77));text((2.2,3.1),'S')
    elif kind=='flux_ramp_emf':
        # Flux/time graph, not a potentially misleading generic circuit.
        arrow((0,0),(4.7,0));arrow((0,0),(0,2.65));line((0,0),(3.6,1.95))
        text((4.7,-.45),'t');text((-.45,2.65),'Φ');text((-.32,-.56),'0');text((3.6,-.58),'Δt')
        line((3.6,1.95),(3.6,1.85));text((4.0,2.18),'ΔΦ')
    elif kind=='motional_emf':
        for x in (0,2,4):
            for y in (0,1.6):text((x,y),'×')
        line((.6,-.4),(.6,2));pin((.6,-.4));pin((.6,2));text((.12,.8),'ℓ')
        arrow((.75,.8),(2.8,.8));text((1.42,1.18),'v');text((4,.8),'B')
    elif kind in ('loaded_divider','match_power'):
        d.add(e.BatteryCell().at((0,2.6)).to((0,0)));text((-.65,1.35),'E')
        res((0,2.6),(3,2.6));text((1.5,3.2),'R1' if kind=='loaded_divider' else 'r')
        if kind=='loaded_divider':
            res((3,2.6),(3,0));text((2.22,1.25),'R2');dot((3,2.6));dot((3,0))
            line((3,2.6),(5.3,2.6));line((3,0),(5.3,0));x=5.3
        else:x=3
        res((x,2.6),(x,0));text((x+.58,1.3),'RL');line((3,0),(0,0))
    elif kind=='delta_active_power':
        a,b,c=(2,2.8),(0,0),(4,0)
        for x,y in ((a,b),(b,c),(c,a)): res(x,y)
        for pos,offset,name in ((a,(2,3.36),'U'),(b,(-.35,-.28),'V'),(c,(4.5,-.42),'W')):
            dot(pos);text(offset,name)
        for pos in ((.38,1.7),(2,-.65),(3.64,1.7)):text(pos,'R')
    elif kind=='star_line_current':
        for start,end,name in [((0,1),(1.8,1),'U'),((3.6,1),(1.8,1),'V'),((1.8,-1.4),(1.8,1),'W')]:
            res(start,end);pin(start)
            x,y=start;text((x+(0 if name=='W' else (-.5 if name=='U' else .5)), y-.55 if name=='W' else y),name)
        dot((1.8,1));text((.9,1.6),'R');text((2.7,1.6),'R');text((2.57,-.22),'R')
    elif kind=='ammeter_shunt':
        for y in (0,2.4):
            if y: meter(e.MeterA,(0,y),(3,y));text((1.5,3.4),'Rg')
            else: res((0,y),(3,y));text((1.5,-.78),'Rs')
        for x in (0,3):
            line((x,0),(x,2.4));dot((x,1.2));end=(x+(-.85 if x==0 else .85),1.2)
            line((x,1.2),end);pin(end)
    elif kind=='voltmeter_multiplier':
        res((0,0),(2.5,0));meter(e.MeterV,(2.5,0),(5,0))
        text((1.25,.55),'Rm');text((3.75,1.08),'Rg');pin((0,0));pin((5,0))
    else: raise ValueError('unknown sketch')
    root=ET.fromstring(d.get_imagedata('svg'))
    # Native SVG, fixed mobile width; preserve geometrical ratio and actual labels.
    _,_,w,h=map(float, root.attrib['viewBox'].split())
    root.set('width','320');root.set('height',f'{320*h/w:.3f}');root.set('role','img')
    names={'cap_series_voltage':'直列コンデンサ','cap_share_voltage':'電荷再分配',
           'flux_ramp_emf':'磁束の時間変化','motional_emf':'導体の運動と磁界',
           'loaded_divider':'負荷付き分圧器','match_power':'電源と負荷',
           'delta_active_power':'三角結線の平衡抵抗','star_line_current':'星形結線の平衡抵抗',
           'ammeter_shunt':'分流器','voltmeter_multiplier':'倍率器'}
    root.attrib.pop('{http://www.w3.org/XML/1998/namespace}lang', None)
    root.set('aria-label',names[kind])
    return ET.tostring(root,encoding='unicode')
