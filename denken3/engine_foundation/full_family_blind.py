"""Closed, learner-only independent solver for Theory A-families; no author object/parameters."""
from itertools import combinations
import re

import sympy as s
from .bank_engineering import format_choice, parse_choice, too_close

# Strict syntax intentionally fails closed on missing premises or changed units.
# Literals are checked separately from authoring to keep the verifier honest.
NUM=r'([1-9][0-9]{0,7})'
GRAMMAR=(
 ('series', 'vout',r'無充電のコンデンサ C1＝@ µF、C2＝@ µF を直列にし、両端に直流 @ V を加えた。定常状態で C1 の端子電圧の大きさはいくらか。'),
 ('share','vout',r'C1＝@ µF を @ V に充電して電源を外した後、未充電の C2＝@ µF と並列に接続する。漏れ電流を無視したとき、過渡状態が収まった後の共通端子電圧の大きさはいくらか。'),
 ('dielectric','vout',r'比誘電率 εr1＝@・厚さ d1＝@ mm の層と、比誘電率 εr2＝@・厚さ d2＝@ mm の層を直列に重ねた平行平板コンデンサに直流 @ V を加えた。第 1 層に加わる電圧の大きさはいくらか。'),
 ('cap_sp','vout',r'コンデンサ C1＝@ µF に、C2＝@ µF と C3＝@ µF の並列回路を直列接続し、各コンデンサは初め無充電で、全体に直流 @ V を加えた。定常状態で並列部の端子電圧の大きさはいくらか。'),
 ('cap_ramp','i_rms_a',r'無充電のコンデンサ C1＝@ µF と C2＝@ µF の直列回路に、電圧を 0 から @ V まで @ ms の間に一定速度で上昇させた。この間に流れる充電電流の大きさはいくらか。'),
 ('coil','vout',r'@ 巻のコイルで、各巻を貫く磁束が 0 から @ mWb まで @ ms の間に一定の割合で増加した。誘導起電力の大きさはいくらか。'),
 ('rod','vout',r'一様な磁束密度 B＝@ mT の磁界中で、長さ ℓ＝@ cm の直線導体を速さ v＝@ m/s で平行移動させる。導体・磁界・速度の向きが互いに直角のとき、両端の起電力の大きさはいくらか。'),
 ('solenoid','inductance_h',r'平均磁路長 ℓ＝@ cm、断面積 A＝@ cm²、比透磁率 μr＝@ の環状鉄心に @ 巻のコイルを一様に巻いた。漏れ磁束を無視するとき、このコイルの自己インダクタンスはいくらか。ただし真空の透磁率は μ0＝4π×10⁻⁷ H/m とする。'),
 ('aiding','inductance_h',r'自己インダクタンス L1＝@ mH、L2＝@ mH の二つのコイルを結合係数 @ ％ で磁気結合させ、和動接続（直列）にした。合成インダクタンスはいくらか。'),
 ('mag_ckt','i_rms_a',r'空隙を除く鉄心部の平均磁路長 ℓc＝@ cm、比透磁率 μr＝@ の環状鉄心の一部に幅 ℓg＝@ mm の空隙を設け、@ 巻のコイルを巻いた。空隙の磁束密度を B＝@ mT にするための励磁電流はいくらか。鉄心と空隙の断面積は等しく、漏れ磁束と端効果を無視し、μ0＝4π×10⁻⁷ H/m とする。'),
 ('voltage','vout',r'直流電源 E＝@ V に R1＝@ kΩ、R2＝@ kΩ を直列接続した。R2 と並列に RL＝@ kΩ の負荷を接続したとき、負荷の端子電圧はいくらか。'),
 ('power','p_w',r'起電力 E＝@ V、内部抵抗 r＝@ Ω の直流電源に可変抵抗 RL をつなぐ。RL で消費される電力の最大値はいくらか。'),
 ('millman','vout',r'起電力 E1＝@ V・内部抵抗 R1＝@ Ω の直流電源と、起電力 E2＝@ V・内部抵抗 R2＝@ Ω の直流電源を正極同士・負極同士で並列に接続し、負荷抵抗 RL＝@ Ω に給電した。負荷の端子電圧はいくらか。'),
 ('bridge_in','z_ohm',r'抵抗 R1＝@ Ω、R2＝@ Ω、R3＝@ Ω、R4＝@ Ω で構成されたブリッジ回路の中央に検流計抵抗 Rg＝@ Ω が接続されている。電源端子から見た回路全体の合成抵抗はいくらか。'),
 ('rc_tau','vout',r'直流電源 E＝@ V に抵抗 R＝@ kΩ と無充電のコンデンサ C＝@ µF を直列接続し、時刻 t＝0 でスイッチを閉じた。時定数に等しい時刻 t＝@ ms におけるコンデンサの端子電圧はいくらか。'),
 ('delta','p_w',r'線間電圧が実効値 @ V の対称三相電源に、各辺が R＝@ Ω の抵抗のみからなる平衡Δ負荷を接続した。三相合計の有効電力はいくらか。'),
 ('star','i_rms_a',r'平衡 Y 結線の各相に R＝@ Ω の抵抗がある。線間電圧の実効値が @ V のとき、1 本の線に流れる電流の実効値はいくらか。'),
 ('star_rl_p','p_w',r'線間電圧が実効値 @ V の対称三相電源に、1 相あたり抵抗 R＝@ Ω と誘導性リアクタンス XL＝@ Ω の直列負荷を平衡 Y 結線で接続した。三相合計の有効電力はいくらか。'),
 ('delta_rl_i','i_rms_a',r'各辺が抵抗 R＝@ Ω と誘導性リアクタンス XL＝@ Ω の直列インピーダンスからなる平衡 Δ 負荷を、線間電圧 @ V（実効値）の三相交流電源につないだ。供給線の電流実効値はいくらか。'),
 ('star_rl_q','q_var',r'抵抗 R＝@ Ω と誘導リアクタンス XL＝@ Ω を直列にしたコイル負荷 3 組を星形（Y）結線し、線間実効電圧 @ V の対称三相電源で運転する。負荷全体が吸収する遅れ無効電力はいくらか。'),
 ('shunt','z_ohm',r'内部抵抗 Rg＝@ Ω、最大目盛電流 Ig＝@ mA の直流電流計に分流器 Rs を並列に取り付ける。全電流 @ mA で最大目盛を示すための Rs はいくらか。'),
 ('mult','z_ohm',r'計器の内部抵抗は Rg＝@ Ω、最大目盛電流は Ig＝@ mA である。計器に倍率器 Rm を直列に入れ、@ V で最大目盛を示す電圧計とする。Rm はいくらか。'),
 ('bridge_rx','z_ohm',r'直流ホイートストンブリッジで、電源の＋側につなぐ上辺を R1＝@ Ω・R2＝@ Ω、−側につなぐ下辺を R3＝@ Ω・未知抵抗 Rx としたところ、R1 と R3 の接続点と R2 と Rx の接続点間の検流計電流が 0 になった。Rx はいくらか。'),
 ('two_wm','pf',r'平衡三相遅れ負荷の電力を二電力計法で測定したところ、指示値は W1＝@ W、W2＝@ W（いずれも正の指示）であった。この負荷の力率はいくらか。'),
 ('vm_true','z_ohm',r'未知抵抗 Rx に内部抵抗 Rv＝@ kΩ の電圧計を直接並列に接続し、その電源側に電流計を置いて測定したところ、電圧計は @ V、電流計は @ mA を示した。電圧計の消費電流を補正した Rx の真の値はいくらか。'),
)
_PAT=[(k,t,re.compile(re.escape(pattern).replace('@',NUM))) for k,t,pattern in GRAMMAR]


def _solve(k,p):
    x=s.Symbol('x')
    if k=='series':
        c,d,v=p;eq=c*x-d*(v-x)
    elif k=='share':
        c,v,d=p;eq=c*(v-x)-d*x
    elif k=='dielectric':
        er1,d1,er2,d2,v=p;eq=er1*x/d1-er2*(v-x)/d2
    elif k=='cap_sp':
        c1,c2,c3,v=p;eq=(c2+c3)*x-c1*(v-x)
    elif k=='cap_ramp':
        c1,c2,v,dt=p;ceq=s.Rational(c1*c2,c1+c2)/10**6;eq=x-ceq*v/(dt/1000)
    elif k=='coil':
        n,flux,dt=p;eq=x*(dt/1000)-(flux/1000)*n
    elif k=='rod':
        # Swept area in 1 second times perpendicular flux density.
        b,length,v=p;eq=x-(b/1000)*(length/100)*v
    elif k=='solenoid':
        l_cm,a_cm2,mur,n=p;mu0=4*s.pi*s.Rational(10)**(-7)
        eq=x-mu0*mur*n**2*(a_cm2/10**4)/(l_cm/100)
    elif k=='aiding':
        l1,l2,kp=p
        if kp>100:raise ValueError('coupling coefficient above unity')
        eq=x-(l1+l2+2*s.Rational(kp,100)*s.sqrt(l1*l2))/1000
    elif k=='mag_ckt':
        lc_cm,mur,lg_mm,n,b_mt=p;mu0=4*s.pi*s.Rational(10)**(-7)
        eq=n*x-(b_mt/1000)/mu0*(lc_cm/(100*mur)+lg_mm/1000)
    elif k=='voltage':
        v,r1,r2,rl=p;eq=(v-x)/r1-x/r2-x/rl
    elif k=='power':
        v,r=p;i=s.Symbol('i',real=True); power=(v-i*r)*i
        eq=x-power.subs(i,s.solve(s.diff(power,i),i)[0])
    elif k=='millman':
        e1,r1,e2,r2,rl=p;eq=(e1-x)/r1+(e2-x)/r2-x/rl
    elif k=='bridge_in':
        r1,r2,r3,r4,rg=p
        if r1*r4!=r2*r3:raise ValueError('unbalanced bridge outside contract')
        eq=1/x-1/(r1+r2)-1/(r3+r4)
    elif k=='rc_tau':
        e,r_k,c_u,t_ms=p
        if t_ms!=r_k*c_u:raise ValueError('time does not match RC time constant')
        eq=x-e*(1-s.exp(-s.Rational(t_ms,r_k*c_u)))
    elif k=='delta':
        v,r=p
        # At balance the instantaneous total power is constant over a period.
        # The three cosine-square terms sum to 3/2; evaluate them at phase zero.
        eq=x-(2*v*v/r)*(1+s.cos(2*s.pi/3)**2+s.cos(4*s.pi/3)**2)
    elif k=='star':
        r,v=p; phase=s.sqrt(v*v/(2-2*s.cos(2*s.pi/3)));eq=x-phase/r
    elif k=='star_rl_p':
        v,r,xl=p;eq=x-v*v*r/(r*r+xl*xl)
    elif k=='delta_rl_i':
        r,xl,v=p;eq=x-s.sqrt(3)*v/s.sqrt(r*r+xl*xl)
    elif k=='star_rl_q':
        r,xl,v=p;eq=x-v*v*xl/(r*r+xl*xl)
    elif k=='shunt':
        rg,ig,total=p
        if total<=ig:raise ValueError('nonphysical extension')
        eq=x*(total-ig)-rg*ig
    elif k=='mult':
        rg,ig,v=p;eq=(rg+x)*ig/1000-v
    elif k=='bridge_rx':
        r1,r2,r3=p;eq=r1*x-r2*r3
    elif k=='two_wm':
        w1,w2=p;eq=x-(w1+w2)/(2*s.sqrt(w1*w1-w1*w2+w2*w2))
    elif k=='vm_true':
        rv_k,v,i_m=p
        ix=s.Rational(i_m,1000)-s.Rational(v,rv_k*1000)
        if ix<=0:raise ValueError('nonphysical voltmeter current')
        eq=x*ix-v
    else:raise ValueError('unknown physical contract')
    out=s.solve(eq,x)
    if len(out)!=1 or out[0]<=0:raise ValueError('nonunique or nonphysical visible solution')
    return out[0]


def solve_visible(view):
    if type(view)!=dict or set(view)!={'stem','choices'}:raise ValueError('learner fields only')
    stem,choices=view['stem'],view['choices']
    if type(stem)!=str or not 0<len(stem)<=1000 or type(choices)!=list or len(choices)!=5:raise ValueError('invalid displayed problem')
    match=[(k,t,m.groups()) for k,t,rule in _PAT if (m:=rule.fullmatch(stem))]
    if len(match)!=1:raise ValueError('missing or ambiguous physical premise')
    k,t,p=match[0];answer=_solve(k,tuple(map(s.Integer,p)))
    if not all(type(c)==dict and set(c)=={'id','text'} and isinstance(c['id'],str) for c in choices) or len({c['id'] for c in choices})!=5:
        raise ValueError('duplicate or malformed displayed IDs')
    labels=[c['text'] for c in choices]
    if any(parse_choice(label,t).is_real is not True for label in labels):raise ValueError('expected real choices')
    if any(too_close(a,b,t) for a,b in combinations(labels,2)):raise ValueError('display spacing')
    expected=parse_choice(format_choice(answer,t),t)
    keys=[c['id'] for c in choices if parse_choice(c['text'],t)==expected and format_choice(parse_choice(c['text'],t),t)==c['text']]
    if len(keys)!=1 or any(format_choice(parse_choice(c['text'],t),t)!=c['text'] for c in choices):
        raise ValueError('no unique canonical display')
    return keys[0]
