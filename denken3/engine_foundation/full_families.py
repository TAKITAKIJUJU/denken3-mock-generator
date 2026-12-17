"""Isolated Theory A-item generators: exact unit-bearing authoring and separate oracles.

No source texts are embedded. Figure labels are schematic symbols; all numerical
givens, directions, initial conditions and idealizations needed to solve are in
the learner-facing statement. Each template represents a different operation.
"""
from __future__ import annotations

import hashlib
import random
import sympy as S

from .bank_corpus import max_similarity
from .bank_engineering import format_choice
from .theory_bank import _fingerprint, _format_learner_five, PAST_THRESHOLD, PEER_THRESHOLD
from .theory_electronics import _quantity, _si
from .full_family_svg import sketch

# Banks of exact displayed integers; one deterministic draw per field.
SPEC={
 'cap_series_voltage':('electrostatics','vout',((2,3,4),(7,8,9),(18,24,36))),
 'cap_share_voltage':('electrostatics','vout',((3,4,5),(8,9,12),(12,18,24))),
 'flux_ramp_emf':('magnetism','vout',((80,120,160),(2,4,6),(12,16,24))),
 'motional_emf':('magnetism','vout',((120,240,360),(15,25,40),(3,5,8))),
 'loaded_divider':('dc','vout',((18,24,36),(2,3,4),(8,10,12),(5,6,7))),
 'match_power':('dc','p_w',((12,18,24),(2,3,4))),
 'delta_active_power':('three_phase','p_w',((100,200,220),(20,30,50))),
 'star_line_current':('three_phase','i_rms_a',((100,200,220),(10,12,16))),
 'ammeter_shunt':('measurement','z_ohm',((40,50,80),(2,3,4),(15,20,25))),
 'voltmeter_multiplier':('measurement','z_ohm',((100,150,200),(1,2,3),(5,6,9))),
}
TEXT={
 'cap_series_voltage':'無充電のコンデンサ C1＝{} µF、C2＝{} µF を直列にし、両端に直流 {} V を加えた。定常状態で C1 の端子電圧の大きさはいくらか。',
 'cap_share_voltage':'C1＝{} µF を {} V に充電して電源を外した後、未充電の C2＝{} µF と並列に接続する。漏れ電流を無視したとき、過渡状態が収まった後の共通端子電圧の大きさはいくらか。',
 'flux_ramp_emf':'{} 巻のコイルで、各巻を貫く磁束が 0 から {} mWb まで {} ms の間に一定の割合で増加した。誘導起電力の大きさはいくらか。',
 'motional_emf':'一様な磁束密度 B＝{} mT の磁界中で、長さ ℓ＝{} cm の直線導体を速さ v＝{} m/s で平行移動させる。導体・磁界・速度の向きが互いに直角のとき、両端の起電力の大きさはいくらか。',
 'loaded_divider':'直流電源 E＝{} V に R1＝{} kΩ、R2＝{} kΩ を直列接続した。R2 と並列に RL＝{} kΩ の負荷を接続したとき、負荷の端子電圧はいくらか。',
 'match_power':'起電力 E＝{} V、内部抵抗 r＝{} Ω の直流電源に可変抵抗 RL をつなぐ。RL で消費される電力の最大値はいくらか。',
 'delta_active_power':'線間電圧が実効値 {} V の対称三相電源に、各辺が R＝{} Ω の抵抗のみからなる平衡Δ負荷を接続した。三相合計の有効電力はいくらか。',
 'star_line_current':'平衡 Y 結線の各相に R＝{} Ω の抵抗がある。線間電圧の実効値が {} V のとき、1 本の線に流れる電流の実効値はいくらか。',
 'ammeter_shunt':'内部抵抗 Rg＝{} Ω、最大目盛電流 Ig＝{} mA の直流電流計に分流器 Rs を並列に取り付ける。全電流 {} mA で最大目盛を示すための Rs はいくらか。',
 'voltmeter_multiplier':'計器の内部抵抗は Rg＝{} Ω、最大目盛電流は Ig＝{} mA である。計器に倍率器 Rm を直列に入れ、{} V で最大目盛を示す電圧計とする。Rm はいくらか。',
}
KINDS=tuple(SPEC)


def _stem(kind,p):
    a=p if kind not in ('cap_share_voltage','star_line_current') else (
        (p[0],p[2],p[1]) if kind=='cap_share_voltage' else (p[1],p[0]))
    return TEXT[kind].format(*a)


def _author(k,p):
    v=list(map(S.Rational,p))
    # Pint checks all physical input dimensions and the derived output dimension.
    if k in ('cap_series_voltage','cap_share_voltage'):
        a,b,e=v;c1,c2,V=(_quantity(a,'uF'),_quantity(b,'uF'),_quantity(e,'V'))
        f=c2 if k=='cap_series_voltage' else c1
        ans=_si(V*f/(c1+c2),'V');rev=e-ans
        wrong=[('二つの容量の役割を交換',rev),('容量差を無視して半分',e/2),
               ('電源電圧をそのまま採用',e),('容量の和でなく差を用いる',e*(b if k=='cap_series_voltage' else a)/(b-a)),
               ('容量の比を反転する',e*e/ans)]
        steps=(['直列では中間電極の正味電荷がゼロなので、両方に同じ大きさの電荷 Q がたまる。',
                'Q＝E/(1/C1＋1/C2)。C1 の電圧は Q/C1＝E C2/(C1＋C2)。'] if k=='cap_series_voltage' else
               ['電源を外した後は電荷の総量が保たれる。初めの電荷は C1 と初期電圧の積である。',
                '最終電圧を U とすると、両コンデンサの電圧は等しく (C1＋C2)U＝C1 V。'])
    elif k=='flux_ramp_emf':
        n,b,t=v; ans=_si(_quantity(b,'mWb')*_quantity(n,'')/_quantity(t,'ms'),'V')
        wrong=[('1巻分だけ計算',ans/n),('変化時間を秒に換算し忘れる',ans/1000),
               ('磁束を Wb に換算し忘れる',ans*1000),('終点値を平均磁束に置換',ans/2),
               ('巻数で割る',ans/n**2)]
        steps=['各巻の起電力の大きさは磁束の変化量を所要時間で割った値である。','全巻が同じ磁束を鎖交するので、この値を巻数倍する。式は |e|＝N ΔΦ/Δt。']
    elif k=='motional_emf':
        b,l,u=v; ans=_si(_quantity(b,'mT')*_quantity(l,'cm')*_quantity(u,'m/s'),'V')
        wrong=[('cm を m に直さない',ans*100),('mT を T に直さない',ans*1000),
               ('cm を mm と読む',ans/10),('導体の中央から端までの電位差を採る',ans/2),
               ('導体を往復2本の直列と取り違える',ans*2),('mT を µT として計算',ans/1000)]
        steps=['互いに直角なので電荷に働く磁気力の大きさは |q|vB。開放端では電気力とつり合う。','導体に沿う電界の大きさは vB。両端の距離 ℓ を掛けると |e|＝Bℓv。']
    elif k=='loaded_divider':
        e,a,b,l=v;E,r1,r2,rl=(_quantity(e,'V'),_quantity(a,'kohm'),_quantity(b,'kohm'),_quantity(l,'kohm'))
        req=r2*rl/(r2+rl);ans=_si(E*req/(r1+req),'V')
        wrong=[('無負荷時の電圧を用いる',e*b/(a+b)),('R2 の枝を開放とみなす',e*l/(a+l)),
               ('R1 の降下を選ぶ',e-ans),('3抵抗を直列と扱う',e*l/(a+b+l)),('電源と直結とみなす',e)]
        steps=['負荷側は R2 と RL の並列回路である。合成抵抗は Rp＝R2 RL/(R2＋RL)。',
               '電源は R1 と Rp に分圧される。負荷の電圧は E Rp/(R1＋Rp)。']
    elif k=='match_power':
        e,r=v;ans=_si(_quantity(e,'V')**2/(4*_quantity(r,'ohm')),'W')
        wrong=[('開放電圧を負荷に加える',4*ans),('負荷と内部抵抗の総消費電力を採る',2*ans),
               ('端子電圧を二重に半減する',ans/4),('短絡で取り出せる電力を採る',0),
               ('抵抗を2倍に合わせると最大と誤認',8*ans/9),
               ('負荷を内部抵抗の3倍としたときの電力を最大として選ぶ',3*ans/4)]
        steps=['負荷電力は P＝E² RL/(r＋RL)²。電流だけを最大にすると負荷の端子電圧が失われる。','(r＋RL)²≧4r RL の等号は RL＝r のとき。したがって最大値は E²/(4r)。']
    elif k in ('delta_active_power','star_line_current'):
        e,r=v;E,R=_quantity(e,'V'),_quantity(r,'ohm')
        if k=='delta_active_power':
            ans=_si(3*E**2/R,'W')
            wrong=[('1相分のみ',ans/3),('Y結線の相電圧を使い1相分のみ計算',ans/9),
                   ('線電流と相電流の比を二重に掛ける',S.sqrt(3)*ans),('線間電圧を波高値と見なす',ans/2)]
            steps=['Δ結線では各相に線間電圧がそのまま加わる。純抵抗の1相あたりの電力は U²/R。',
                   '平衡負荷なので3相合計は P＝3U²/R。実効値を使っているため追加の 1/2 は不要。']
        else:
            ans=_si(E/R,'A')/S.sqrt(3)
            wrong=[('相電圧を線間電圧と同一視',S.sqrt(3)*ans),('電圧比を逆にする',3*ans),
                   ('波高値で回答',S.sqrt(2)*ans),('各線が求めた電流の 1/3 ずつを担うと誤認',ans/3)]
            steps=['Y結線の相電圧は線間電圧の 1/√3。各相の電流はこの電圧を相抵抗で割る。','Y結線では線電流と相電流が等しいので I＝U/(√3 R)。']
    else:
        rg,ig,x=v;R,I=_quantity(rg,'ohm'),_quantity(ig,'mA')
        if k=='ammeter_shunt':
            ans=_si(I*R/(_quantity(x,'mA')-I),'ohm')
            wrong=[('分流器に全電流が流れるとする',rg*ig/x),('電流分担比を逆数にする',rg*(x-ig)/ig),
                   ('計器と同じ抵抗を選ぶ',rg),('分流器電流を加算で求める',rg*ig/(x+ig)),
               ('全電流の半分しか流れない前提で分流器を設計',rg*ig/(x/2-ig)),
               ('最大目盛の半分を基準に抵抗を選ぶ',rg*ig/(2*x-ig))]
            steps=['最大目盛では計器自身に Ig が流れ、分流器の電流は全電流から Ig を引いた値。',
                   '並列なので両端電圧が等しい。Rg Ig＝Rs (I−Ig) から求める。']
        else:
            ans=_si(_quantity(x,'V')/I-R,'ohm');total=1000*x/ig
            wrong=[('内部抵抗を引かない',total),('内部抵抗を加える',total+rg),
                   ('内部抵抗を二度引く',total-2*rg),('倍率器を元の内部抵抗と同じにする',rg),
               ('最大目盛の半分の電流で設計してしまう',2*total-rg),
               ('倍率器両端の電圧でなく最大目盛電圧の半分を使う',total/2-rg),
               ('mA を µA と読み違える',1000*total-rg)]
            steps=['直列回路では計器と倍率器に同じ Ig が流れる。全体の抵抗は V/Ig。',
                   '必要なのは付加する抵抗だけなので Rm＝V/Ig−Rg。']
    return ans,wrong,steps+[f'したがって求める値は {format_choice(ans,SPEC[k][1])}。']


def _reference(k,params):
    from lcapy import Circuit
    p=tuple(map(S.Rational,params));tag='sympy_field_integral'
    if k=='flux_ramp_emf':
        n,b,ms=p;t=S.symbols('t'); linkage=n*b/1000*t/(ms/1000)
        return abs(S.diff(linkage,t)),tag
    if k=='motional_emf':
        b,l,v=p;s=S.symbols('s'); B=S.Matrix([0,0,-b/1000]);u=S.Matrix([v,0,0]); dl=S.Matrix([0,1,0])
        return abs(S.integrate(u.cross(B).dot(dl),(s,0,l/100))),tag
    if k in ('cap_series_voltage','cap_share_voltage'):
        a,b,v=p;a/=10**6;b/=10**6
        if k=='cap_series_voltage':
            c=Circuit(f'V1 1 0 step {v}\nC1 1 2 {{{a}}} 0\nC2 2 0 {{{b}}} 0')
            y=c.C1.V.laplace().sympy
        else:
            c=Circuit(f'C1 1 0 {{{a}}} {v}\nR1 1 2 1\nC2 2 0 {{{b}}} 0')
            y=c[2].V.laplace().sympy
        s,=y.free_symbols
        return S.limit(s*y,s,0),'lcapy_final_value'
    if k=='loaded_divider':
        v,a,b,l=p;c=Circuit(f'V1 1 0 dc {v}\nR1 1 2 {a*1000}\nR2 2 0 {b*1000}\nRL 2 0 {l*1000}')
        return c[2].V.dc.sympy,'lcapy_mna'
    if k=='match_power':
        v,r=p;c=Circuit(f'V1 1 0 dc {v}\nR1 1 2 {r}\nRL 2 0 {{Xload}}'); out=c[2].V.dc.sympy*c.RL.I.dc.sympy
        x,=out.free_symbols; points=[z for z in S.solve(S.diff(out,x),x) if z>0 and S.diff(out,x,2).subs(x,z)<0]
        if len(points)!=1:raise ValueError('uncertified peak')
        return out.subs(x,points[0]),'lcapy_mna_derivative'
    if k in ('delta_active_power','star_line_current'):
        u,r=p
        # For purely resistive loads, the 0° and 90° phase samples are DC
        # networks. Their orthogonal RMS phasor components reconstruct total W or A.
        phase=u/S.sqrt(3); ph=[phase,phase*(-1-S.I*S.sqrt(3))/2,phase*(-1+S.I*S.sqrt(3))/2]
        def mna(f):
            pol=[S.simplify(f(x)) for x in ph]
            src=[f'V{i+1} {i+1} 0 dc {{{x}}}' for i,x in enumerate(pol)]
            pairs=[(1,2),(2,3),(3,1)] if k=='delta_active_power' else [(1,4),(2,4),(3,4)]
            c=Circuit('\n'.join(src+[f'R{i+1} {a} {b} {r}' for i,(a,b) in enumerate(pairs)]))
            return [c[f'R{i+1}'].I.dc.sympy for i in range(3)]
        a,b=mna(S.re),mna(S.im)
        ans=r*sum(x*x+y*y for x,y in zip(a,b)) if k=='delta_active_power' else S.sqrt(a[0]**2+b[0]**2)
        return S.simplify(ans),'lcapy_two_quadrature_mna'
    rg,ig,x=p;ig/=1000
    if k=='ammeter_shunt':
        # Source convention is explicit: inject positive current into node 1.
        c=Circuit(f'I1 1 0 dc {{{x/1000}}}\nRg 1 0 {rg}\nRx 1 0 {{Xload}}')
    else:c=Circuit(f'V1 1 0 dc {x}\nRx 1 2 {{Xload}}\nRg 2 0 {rg}')
    out=c.Rg.I.dc.sympy;xx,=out.free_symbols
    good=[y for y in S.solve(S.Eq(out,ig),xx) if y>0]
    if len(good)!=1:raise ValueError('unresolved instrument range')
    return good[0],'lcapy_meter_inverse'


def make_extension(kind,seed,corpus,peer_stems=()):
    from .full_family_blind import solve_visible
    if kind not in SPEC or type(seed) is not int or not 0<=seed<2**64:raise ValueError('invalid family/seed')
    if not isinstance(corpus,tuple) or len(corpus)!=579:raise ValueError('579 private occurrences required')
    domain,t,grid=SPEC[kind]
    rng=random.Random(int.from_bytes(hashlib.sha256(f'v25/full/1/{seed}/{kind}'.encode()).digest(),'big'))
    p=tuple(rng.choice(z) for z in grid);stem=_stem(kind,p)
    row=dict(id=f'full-{seed:016x}-{kind}',status='HOLD',presentation='learner',domain=domain,kind=kind,
             params={f'x{i}':str(v) for i,v in enumerate(p)},target=t,stem=stem,case_fingerprint=_fingerprint([kind,p]),gates={})
    try:
        stage='independent';answer,wrong,steps=_author(kind,p);other,method=_reference(kind,p)
        if S.simplify(answer-other)!=0:raise ValueError('independent calculation mismatch')
        row['gates'][stage]='exact_match';row['independent_method']=method
        stage='rounded_five'
        # Draw among independently derived, physically explainable misconception models.
        # Never manufacture numerics to put the key in a preferred position.
        rng.shuffle(wrong)
        opts,ix,why,removed=_format_learner_five(answer,wrong,rng,t)
        row.update(choices=opts,answer_index=ix,answer_id=opts[ix]['id'],distractor_reasons=why,rejected_distractors=removed,steps=steps,exact_answer=str(answer))
        row['gates'][stage]='five_distinct_display_labels'
        stage='past_similarity';row['past_score']=max_similarity(stem,corpus)
        if row['past_score']>=PAST_THRESHOLD:raise ValueError('past text threshold')
        row['gates'][stage]='below_threshold'
        stage='peer_similarity';row['peer_score']=max_similarity(stem,tuple(peer_stems)) if peer_stems else 0.0
        if row['peer_score']>=PEER_THRESHOLD:raise ValueError('generated peer text threshold')
        row['gates'][stage]='below_threshold'
        stage='blind'
        if solve_visible({'stem':stem,'choices':opts})!=row['answer_id']:raise ValueError('visible answer mismatch')
        row['gates'][stage]='exactly_one_displayed_choice'
        stage='svg';row['svg']=sketch(kind);row['gates'][stage]='schemdraw_generated'
        row.update(status='candidate',gates_passed=True)
    except (ArithmeticError,KeyError,TypeError,ValueError,RuntimeError) as exc:
        row['hold']={'stage':stage,'reason':str(exc)};row['gates'][stage]='HOLD'
    return row


def generate_extensions(seed,corpus,peer_stems=()):
    stems=list(peer_stems);out=[]
    for k in KINDS:
        row=make_extension(k,seed,corpus,stems);out.append(row)
        if row['status']=='candidate':stems.append(row['stem'])
    return out
