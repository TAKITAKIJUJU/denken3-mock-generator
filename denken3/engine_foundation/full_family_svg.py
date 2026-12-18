"""Value-free circuit/field sketches for the isolated full Theory candidate bank."""
from functools import lru_cache
from xml.etree import ElementTree as ET

from schemdraw import Drawing, elements as e

NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)


@lru_cache(maxsize=64)
def sketch(kind):
    d=Drawing(canvas='svg', show=False)
    d.config(unit=2, inches_per_unit=.39, fontsize=10, font='sans-serif',
             color='#22354b', lw=1.8, margin=.28)
    def line(a,b): d.add(e.Line().at(a).to(b))
    def arrow(a,b): d.add(e.Arrow().at(a).to(b))
    def text(a,s): d.add(e.Label().at(a).label(s,fontsize=10))
    def res(a,b): d.add(e.ResistorIEC().at(a).to(b))
    def cap(a,b): d.add(e.Capacitor().at(a).to(b))
    def ind(a,b): d.add(e.Inductor2().at(a).to(b))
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
    elif kind=='cap_dielectric_voltage':
        # Cross-section: only the top/bottom plates conduct. The dashed
        # internal material boundary is not a third electrode or a wire.
        line((0,0),(4.2,0));line((0,2.6),(4.2,2.6))
        d.add(e.Line().at((0,1.2)).to((4.2,1.2)).linestyle('--').color('#68758a'))
        text((2.1,1.9),'εr1, d1');text((2.1,.6),'εr2, d2')
        line((2.1,2.6),(2.1,3.2));pin((2.1,3.2));text((2.5,3.2),'+')
        line((2.1,0),(2.1,-.6));pin((2.1,-.6));text((2.5,-.6),'−')
    elif kind=='cap_series_parallel_v':
        cap((0,1.2),(2.4,1.2));text((1.2,1.8),'C1');pin((0,1.2));dot((2.4,1.2))
        line((2.4,1.2),(2.4,2.2));line((2.4,1.2),(2.4,.2))
        cap((2.4,2.2),(5.0,2.2));text((3.7,2.8),'C2')
        cap((2.4,.2),(5.0,.2));text((3.7,-.4),'C3')
        line((5.0,2.2),(5.0,.2));dot((5.0,1.2));line((5.0,1.2),(5.8,1.2));pin((5.8,1.2))
    elif kind=='cap_charge_current_ramp':
        cap((0,0),(2.5,0));cap((2.5,0),(5.0,0));pin((0,0));dot((2.5,0));pin((5.0,0))
        text((1.25,.6),'C1');text((3.75,.6),'C2');arrow((.4,-.7),(2.1,-.7));text((1.25,-1.15),'I')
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
    elif kind in ('solenoid_inductance','magnetic_circuit_current'):
        # Schematic rectangular ring core (with optional air gap on right leg).
        line((0,0),(4.4,0));line((0,2.4),(4.4,2.4));line((0,0),(0,2.4))
        if kind=='solenoid_inductance':
            line((4.4,0),(4.4,2.4));text((2.2,1.2),'μr, ℓ, A')
        else:
            line((4.4,0),(4.4,.9));line((4.4,1.5),(4.4,2.4))
            text((5.05,1.2),'ℓg');text((2.2,1.2),'μr, ℓc')
        ind((-.4,2.0),(-.4,.4));text((-1.05,1.2),'N')
    elif kind=='series_aiding_inductance':
        ind((0,0),(2.4,0));ind((2.8,0),(5.2,0));line((2.4,0),(2.8,0))
        pin((0,0));pin((5.2,0));dot((.3,.55));dot((3.1,.55))
        text((1.2,.85),'L1');text((4.0,.85),'L2');text((2.6,-.65),'M (k)')
    elif kind in ('loaded_divider','match_power'):
        d.add(e.BatteryCell().at((0,2.6)).to((0,0)));text((-.65,1.35),'E')
        res((0,2.6),(3,2.6));text((1.5,3.2),'R1' if kind=='loaded_divider' else 'r')
        if kind=='loaded_divider':
            res((3,2.6),(3,0));text((2.22,1.25),'R2');dot((3,2.6));dot((3,0))
            line((3,2.6),(5.3,2.6));line((3,0),(5.3,0));x=5.3
        else:x=3
        res((x,2.6),(x,0));text((x+.58,1.3),'RL');line((3,0),(0,0))
    elif kind=='millman_node_voltage':
        for x,en,rn in ((0,'E1','R1'),(2.4,'E2','R2')):
            d.add(e.BatteryCell().at((x,1.3)).to((x,0)));text((x-.55,.65),en)
            res((x,2.8),(x,1.3));text((x-.55,2.05),rn);dot((x,2.8));dot((x,0))
        res((4.8,2.8),(4.8,0));text((5.4,1.4),'RL')
        line((0,2.8),(4.8,2.8));line((0,0),(4.8,0))
    elif kind in ('bridge_input_res','bridge_balance_rx'):
        top,left,right,bot=(2.2,3.0),(0,1.5),(4.4,1.5),(2.2,0)
        res(top,left);res(top,right);res(left,bot);res(right,bot)
        if kind=='bridge_input_res':
            res(left,right);text((2.2,1.95),'Rg');text((3.99,.15),'R4')
        else:
            meter(e.MeterA,left,right);text((2.2,2.35),'G');text((3.99,.15),'Rx')
        for pt in (top,left,right,bot): dot(pt)
        # Input resistance: R1/R2 form the left arm (series),
        # R3/R4 the right. The measurement problem uses different labels.
        upper_right,lower_left=('R3','R2') if kind=='bridge_input_res' else ('R2','R3')
        text((.41,2.82),'R1');text((3.99,2.82),upper_right);text((.41,.15),lower_left)
        pin((2.2,3.5));line((2.2,3.5),top);pin((2.2,-.5));line(bot,(2.2,-.5))
    elif kind=='rc_transient_v':
        d.add(e.BatteryCell().at((0,2.4)).to((0,0)));text((-.6,1.2),'E')
        line((0,2.4),(1.0,2.4));line((1.0,2.4),(1.7,2.8));pin((1.7,2.4));text((1.35,3.1),'S')
        res((1.7,2.4),(4.2,2.4));text((2.95,3.0),'R')
        cap((4.2,2.4),(4.2,0));text((4.9,1.2),'C');line((4.2,0),(0,0))
    elif kind in ('delta_active_power','delta_rl_line_current'):
        a,b,c=(2,2.8),(0,0),(4,0)
        for x,y in ((a,b),(b,c),(c,a)): res(x,y)
        for pos,offset,name in ((a,(2,3.36),'U'),(b,(-.35,-.28),'V'),(c,(4.5,-.42),'W')):
            dot(pos);text(offset,name)
        lbl='R' if kind=='delta_active_power' else 'R+jXL'
        for pos in ((.2,1.7),(2,-.65),(3.8,1.7)):text(pos,lbl)
    elif kind in ('star_line_current','star_rl_active_power','star_reactive_power'):
        for start,end,name in [((0,1),(1.8,1),'U'),((3.6,1),(1.8,1),'V'),((1.8,-1.4),(1.8,1),'W')]:
            res(start,end);pin(start)
            x,y=start;text((x+(0 if name=='W' else (-.5 if name=='U' else .5)), y-.55 if name=='W' else y),name)
        dot((1.8,1))
        lbl='R' if kind=='star_line_current' else 'R+jXL'
        text((.8,1.6),lbl);text((2.8,1.6),lbl);text((2.75,-.22),lbl)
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
    elif kind=='two_wattmeter_pf':
        # Aron connection: W1 senses Ic,Vcb; W2 senses Ia,Vab.
        # Each wattmeter has a series current coil and a distinct potential
        # coil across designated phases. A text label is not a circuit element.
        for y,name,w,x in ((3.0,'a','W2',3.0),(-3.0,'c','W1',4.2)):
            pin((0,y));text((-.5,y),name)
            ind((0,y),(2.25,y));text((1.1,y+(.63 if y>0 else -.63)),w+' I')
            line((2.25,y),(x,y));dot((x,y));line((x,y),(5.8,y));pin((5.8,y))
            ind((x,y),(x,0));dot((x,0));text((x+.85,y/2),w+' U')
        pin((0,0));text((-.5,0),'b');pin((5.8,0))
        line((0,0),(3,0));line((3,0),(4.2,0));line((4.2,0),(5.8,0))
        text((6.65,0),'負荷')
    elif kind=='voltmeter_true_res':
        # A precedes the split; V and Rx span exactly the same two nodes.
        pin((0,1.8));meter(e.MeterA,(0,1.8),(2.1,1.8));dot((2.1,1.8))
        meter(e.MeterV,(2.1,1.8),(5.3,1.8));text((3.7,2.5),'Rv')
        line((2.1,1.8),(2.1,0));res((2.1,0),(5.3,0));text((3.7,-.6),'Rx')
        line((5.3,1.8),(5.3,0));dot((5.3,0));line((5.3,0),(6.1,0));pin((6.1,0))
    elif kind=='coulomb_equilibrium_dist':
        # A geometric axis, not a conductor. P's position is schematic, not to scale.
        d.add(e.Line().at((0,0)).to((5,0)).linestyle('--').color('#68758a'))
        dot((0,0));dot((5,0));pin((1.7,0))
        text((0,.55),'q1 (+)');text((5,.55),'q2 (+)');text((1.7,.55),'P')
        for h,end,label in ((-.65,1.7,'x'),(-1.35,5,'d')):
            d.add(e.Line(arrow='<->').at((0,h)).to((end,h)))
            text((end/2,h-.29),label)
        text((4.2,-.68),'模式図')
    elif kind=='plate_cap_voltage_pull':
        line((0,2.2),(3.6,2.2));line((0,0),(3.6,0))
        line((1.8,2.2),(1.8,2.9));pin((1.8,2.9));text((2.2,2.9),'+')
        line((1.8,0),(1.8,-.7));pin((1.8,-.7));text((2.2,-.7),'−')
        text((1.8,1.1),'d1→d2, εr')
    elif kind=='parallel_wires_current':
        for x in (.8,3.4):
            line((x,-.2),(x,2.9));arrow((x,1.65),(x,2.65))
        text((.3,2.2),'I');text((3.9,2.2),'I')
        d.add(e.Line(arrow='<->').at((.88,.65)).to((3.32,.65)))
        text((2.1,1.02),'r')
    elif kind=='mutual_inductance_emf':
        # The primary is driven; only the secondary is open circuit.
        d.add(e.SourceI().up().at((-1.65,0)).length(2.6))
        line((-1.65,2.6),(0,2.6));line((-1.65,0),(0,0))
        ind((0,2.6),(0,0));ind((2.8,2.6),(2.8,0))
        pin((2.8,2.6));pin((2.8,0))
        text((-.78,1.95),'L1');text((3.5,1.95),'L2')
        text((1.38,1.25),'M (k)');text((3.55,.75),'|e2|')
    elif kind=='thevenin_load_current':
        d.add(e.BatteryCell().at((0,2.6)).to((0,0)));text((-.6,1.3),'E')
        res((0,2.6),(2.4,2.6));text((1.2,3.2),'R1');dot((2.4,2.6));dot((2.4,0))
        res((2.4,2.6),(2.4,0));text((1.75,1.3),'R2')
        res((2.4,2.6),(4.8,2.6));text((3.6,3.2),'R3')
        res((4.8,2.6),(4.8,0));text((5.4,1.3),'RL');line((4.8,0),(0,0))
    elif kind=='rl_transient_current':
        d.add(e.BatteryCell().at((0,2.4)).to((0,0)));text((-.6,1.2),'E')
        line((0,2.4),(.9,2.4));line((.9,2.4),(1.55,2.8));pin((1.55,2.4));text((1.25,3.1),'S')
        res((1.55,2.4),(3.8,2.4));text((2.65,3.0),'R')
        ind((3.8,2.4),(3.8,0));text((4.5,1.2),'L');line((3.8,0),(0,0))
    elif kind in ('delta_rl_active_power','star_apparent_power'):
        # Explicit R and L in every branch (not resistor-only symbols labelled as Z).
        def series_rl(a,b):
            mid=((a[0]+b[0])/2,(a[1]+b[1])/2)
            res(a,mid);ind(mid,b)
        if kind=='delta_rl_active_power':
            u,v,w=(3.1,4.4),(0,0),(6.2,0)
            for a,b in ((u,v),(v,w),(w,u)): series_rl(a,b)
            for pt,offset,name in ((u,(3.1,5.0),'U'),(v,(-.4,-.35),'V'),(w,(6.65,-.35),'W')):
                pin(pt);text(offset,name)
            text((1.55,-.65),'R');text((4.65,-.65),'XL')
        else:
            n=(3.7,1.7);u,v,w=(0,1.7),(7.4,1.7),(3.7,-2.1)
            for pt,offset,name in ((u,(-.45,1.7),'U'),(v,(7.88,1.7),'V'),(w,(3.7,-2.65),'W')):
                series_rl(pt,n);pin(pt);text(offset,name)
            dot(n);text((.95,2.35),'R');text((2.75,2.35),'XL')
    elif kind=='ammeter_true_res':
        pin((0,2.4));pin((0,0));dot((1.2,2.4));dot((1.2,0))
        line((0,2.4),(2.2,2.4));line((0,0),(4.8,0))
        d.add(e.MeterV().down().at((1.2,2.4)).length(2.4))
        meter(e.MeterA,(2.2,2.4),(4.8,2.4));text((3.5,3.3),'Ra')
        res((4.8,2.4),(4.8,0));text((5.45,1.2),'Rx')
    elif kind=='ac_bridge_inductance':
        # Bridge in ladder projection: the AC source spans top/bottom rails;
        # the null detector spans the separate midpoints with no bypass.
        d.add(e.SourceSin().up().at((-2.0,0)).length(5.7))
        line((-2.0,5.7),(0,5.7));line((0,5.7),(3.4,5.7))
        line((-2.0,0),(0,0));line((0,0),(3.4,0))
        res((0,5.7),(0,4.1));ind((0,4.1),(0,2.5))
        text((.62,4.9),'Rx');text((.62,3.65),'Lx')
        res((3.4,5.7),(3.4,2.5));text((4.02,4.1),'R2')
        meter(e.Source,(0,2.5),(3.4,2.5));text((1.7,2.5),'G')
        res((0,2.5),(0,0));text((.62,1.2),'R3')
        res((3.4,2.5),(3.4,0));text((2.8,1.2),'R4')
        line((3.4,2.5),(5.15,2.5));cap((5.15,2.5),(5.15,0))
        line((3.4,0),(5.15,0));text((5.72,1.2),'C4')
        for pt in ((0,0),(0,2.5),(0,5.7),(3.4,2.5),(3.4,0)): dot(pt)
    else: raise ValueError('unknown sketch')
    root=ET.fromstring(d.get_imagedata('svg'))
    # Native SVG, fixed mobile width; preserve geometrical ratio and actual labels.
    _,_,w,h=map(float, root.attrib['viewBox'].split())
    root.set('width','320');root.set('height',f'{320*h/w:.3f}');root.set('role','img')
    names={'cap_series_voltage':'直列コンデンサ','cap_share_voltage':'電荷再分配',
           'cap_dielectric_voltage':'二層誘電体コンデンサ','cap_series_parallel_v':'直並列コンデンサ',
           'cap_charge_current_ramp':'直列コンデンサの定電流充電',
           'flux_ramp_emf':'磁束の時間変化','motional_emf':'導体の運動と磁界',
           'solenoid_inductance':'環状ソレノイド','series_aiding_inductance':'和動接続コイル',
           'magnetic_circuit_current':'空隙付き磁気回路',
           'loaded_divider':'負荷付き分圧器','match_power':'電源と負荷',
           'millman_node_voltage':'並列電源と負荷','bridge_input_res':'平衡ブリッジの合成抵抗',
           'rc_transient_v':'RC直列過渡回路',
           'delta_active_power':'三角結線の平衡抵抗','star_line_current':'星形結線の平衡抵抗',
           'star_rl_active_power':'星形結線のRL負荷','delta_rl_line_current':'三角結線のRL負荷',
           'star_reactive_power':'星形結線の無効電力',
           'ammeter_shunt':'分流器','voltmeter_multiplier':'倍率器',
           'bridge_balance_rx':'ホイートストンブリッジ','two_wattmeter_pf':'二電力計法',
           'voltmeter_true_res':'電圧計電流補正の抵抗測定',
           'coulomb_equilibrium_dist':'2点電荷の電界零点','plate_cap_voltage_pull':'平行平板コンデンサの極板移動と誘電体',
           'parallel_wires_current':'平行直線導体の電磁力','mutual_inductance_emf':'相互誘導起電力',
           'thevenin_load_current':'テブナンの定理と負荷電流','rl_transient_current':'RL直列過渡回路',
           'delta_rl_active_power':'三角結線RL負荷の有効電力','star_apparent_power':'星形結線RL負荷の皮相電力',
           'ammeter_true_res':'電流計内側接続の抵抗測定','ac_bridge_inductance':'交流マクスウェルブリッジ'}
    root.attrib.pop('{http://www.w3.org/XML/1998/namespace}lang', None)
    root.set('aria-label',names[kind])
    return ET.tostring(root,encoding='unicode')
