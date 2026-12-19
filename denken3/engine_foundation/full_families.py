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
from .practical_working import theory_working
from .theory_bank import _fingerprint, _format_learner_five, PAST_THRESHOLD, PEER_THRESHOLD
from .theory_electronics import _quantity, _si
from .full_family_svg import sketch

# Banks of exact displayed integers; one deterministic draw per field.
SPEC={
 'cap_series_voltage':('electrostatics','vout',((2,3,4),(7,8,9),(18,24,36))),
 'cap_share_voltage':('electrostatics','vout',((3,4,5),(8,9,12),(12,18,24))),
 'cap_dielectric_voltage':('electrostatics','vout',((2,3),(6,8,9),(1,2),(3,4),(120,180,240))),
 'cap_series_parallel_v':('electrostatics','vout',((2,3,4),(3,4,5),(5,6,8),(24,36,48))),
 'cap_charge_current_ramp':('electrostatics','i_rms_a',((3,4,6),(6,8,12),(20,30,40),(2,4,5))),
 'flux_ramp_emf':('magnetism','vout',((80,120,160),(2,4,6),(12,16,24))),
 'motional_emf':('magnetism','vout',((120,240,360),(15,25,40),(3,5,8))),
 'solenoid_inductance':('magnetism','inductance_h',((20,25,40),(4,5,6),(400,500,800),(200,300,400))),
 'series_aiding_inductance':('magnetism','inductance_h',((4,9),(16,25),(40,50,60,80))),
 'magnetic_circuit_current':('magnetism','i_rms_a',((20,30,40),(500,800,1000),(1,2,3),(200,400,500),(400,600,800))),
 'loaded_divider':('dc','vout',((18,24,36),(2,3,4),(8,10,12),(5,6,7))),
 'match_power':('dc','p_w',((12,18,24),(2,3,4))),
 'millman_node_voltage':('dc','vout',((12,18,24),(2,3),(6,9),(4,6),(6,12))),
 'bridge_input_res':('dc','z_ohm',((4,6,8),(6,9,12),(2,3),(5,10,15))),
 'rc_transient_v':('dc','vout',((12,20,30,40),(2,4,5),(3,5,10))),
 'delta_active_power':('three_phase','p_w',((100,200,220),(20,30,50))),
 'star_line_current':('three_phase','i_rms_a',((100,200,220),(10,12,16))),
 'star_rl_active_power':('three_phase','p_w',((100,200,220),(6,12,18),(8,16,24))),
 'delta_rl_line_current':('three_phase','i_rms_a',((100,200,220),(6,12,18),(8,16,24))),
 'star_reactive_power':('three_phase','q_var',((100,200,220),(6,12,18),(8,16,24))),
 'ammeter_shunt':('measurement','z_ohm',((40,50,80),(2,3,4),(15,20,25))),
 'voltmeter_multiplier':('measurement','z_ohm',((100,150,200),(1,2,3),(5,6,9))),
 'bridge_balance_rx':('measurement','z_ohm',((10,20,40),(15,25,35),(60,80,120))),
 'two_wattmeter_pf':('measurement','pf',((600,900,1200),(200,300,400))),
 'voltmeter_true_res':('measurement','z_ohm',((10,20,25),(20,30,40),(12,16,20))),
 'coulomb_equilibrium_dist':('electrostatics','length_m',((2,3,4),(2,3,4),(15,20,30))),
 'plate_cap_voltage_pull':('electrostatics','vout',((40,60,80),(2,3),(6,9,12),(2,3,4))),
 'parallel_wires_current':('magnetism','i_rms_a',((4,8,10),(10,20,40))),
 'mutual_inductance_emf':('magnetism','vout',((4,9),(16,25),(50,60,80),(6,8,10),(4,5,8))),
 'thevenin_load_current':('dc','i_rms_a',((18,24,36),(4,6),(6,12),(2,3),(4,6,8))),
 'rl_transient_current':('dc','i_rms_a',((12,24,36),(4,6,8),(8,12,24))),
 'delta_rl_active_power':('three_phase','p_w',((100,200,220),(6,12,18),(8,16,24))),
 'star_apparent_power':('three_phase','s_va',((100,200,220),(6,12,18),(8,16,24))),
 'ammeter_true_res':('measurement','z_ohm',((20,30,50),(12,18,24),(10,15,20))),
 'ac_bridge_inductance':('measurement','inductance_h',((200,300,400),(150,250,350),(1,2,4))),
}
TEXT={
 'cap_series_voltage':'無充電のコンデンサ C1＝{} µF、C2＝{} µF を直列にし、両端に直流 {} V を加えた。定常状態で C1 の端子電圧の大きさはいくらか。',
 'cap_share_voltage':'C1＝{} µF を {} V に充電して電源を外した後、未充電の C2＝{} µF と並列に接続する。漏れ電流を無視したとき、過渡状態が収まった後の共通端子電圧の大きさはいくらか。',
 'cap_dielectric_voltage':'比誘電率 εr1＝{}・厚さ d1＝{} mm の層と、比誘電率 εr2＝{}・厚さ d2＝{} mm の層を直列に重ねた平行平板コンデンサに直流 {} V を加えた。第 1 層に加わる電圧の大きさはいくらか。',
 'cap_series_parallel_v':'コンデンサ C1＝{} µF に、C2＝{} µF と C3＝{} µF の並列回路を直列接続し、各コンデンサは初め無充電で、全体に直流 {} V を加えた。定常状態で並列部の端子電圧の大きさはいくらか。',
 'cap_charge_current_ramp':'無充電のコンデンサ C1＝{} µF と C2＝{} µF の直列回路に、電圧を 0 から {} V まで {} ms の間に一定速度で上昇させた。この間に流れる充電電流の大きさはいくらか。',
 'flux_ramp_emf':'{} 巻のコイルで、各巻を貫く磁束が 0 から {} mWb まで {} ms の間に一定の割合で増加した。誘導起電力の大きさはいくらか。',
 'motional_emf':'一様な磁束密度 B＝{} mT の磁界中で、長さ ℓ＝{} cm の直線導体を速さ v＝{} m/s で平行移動させる。導体・磁界・速度の向きが互いに直角のとき、両端の起電力の大きさはいくらか。',
 'solenoid_inductance':'平均磁路長 ℓ＝{} cm、断面積 A＝{} cm²、比透磁率 μr＝{} の環状鉄心に {} 巻のコイルを一様に巻いた。漏れ磁束を無視するとき、このコイルの自己インダクタンスはいくらか。ただし真空の透磁率は μ0＝4π×10⁻⁷ H/m とする。',
 'series_aiding_inductance':'自己インダクタンス L1＝{} mH、L2＝{} mH の二つのコイルを結合係数 {} ％ で磁気結合させ、和動接続（直列）にした。合成インダクタンスはいくらか。',
 'magnetic_circuit_current':'空隙を除く鉄心部の平均磁路長 ℓc＝{} cm、比透磁率 μr＝{} の環状鉄心の一部に幅 ℓg＝{} mm の空隙を設け、{} 巻のコイルを巻いた。空隙の磁束密度を B＝{} mT にするための励磁電流はいくらか。鉄心と空隙の断面積は等しく、漏れ磁束と端効果を無視し、μ0＝4π×10⁻⁷ H/m とする。',
 'loaded_divider':'直流電源 E＝{} V に R1＝{} kΩ、R2＝{} kΩ を直列接続した。R2 と並列に RL＝{} kΩ の負荷を接続したとき、負荷の端子電圧はいくらか。',
 'match_power':'起電力 E＝{} V、内部抵抗 r＝{} Ω の直流電源に可変抵抗 RL をつなぐ。RL で消費される電力の最大値はいくらか。',
 'millman_node_voltage':'起電力 E1＝{} V・内部抵抗 R1＝{} Ω の直流電源と、起電力 E2＝{} V・内部抵抗 R2＝{} Ω の直流電源を正極同士・負極同士で並列に接続し、負荷抵抗 RL＝{} Ω に給電した。負荷の端子電圧はいくらか。',
 'bridge_input_res':'抵抗 R1＝{} Ω、R2＝{} Ω、R3＝{} Ω、R4＝{} Ω で構成されたブリッジ回路の中央に検流計抵抗 Rg＝{} Ω が接続されている。電源端子から見た回路全体の合成抵抗はいくらか。',
 'rc_transient_v':'直流電源 E＝{} V に抵抗 R＝{} kΩ と無充電のコンデンサ C＝{} µF を直列接続し、時刻 t＝0 でスイッチを閉じた。時定数に等しい時刻 t＝{} ms におけるコンデンサの端子電圧はいくらか。',
 'delta_active_power':'線間電圧が実効値 {} V の対称三相電源に、各辺が R＝{} Ω の抵抗のみからなる平衡Δ負荷を接続した。三相合計の有効電力はいくらか。',
 'star_line_current':'平衡 Y 結線の各相に R＝{} Ω の抵抗がある。線間電圧の実効値が {} V のとき、1 本の線に流れる電流の実効値はいくらか。',
 'star_rl_active_power':'線間電圧が実効値 {} V の対称三相電源に、1 相あたり抵抗 R＝{} Ω と誘導性リアクタンス XL＝{} Ω の直列負荷を平衡 Y 結線で接続した。三相合計の有効電力はいくらか。',
 'delta_rl_line_current':'各辺が抵抗 R＝{} Ω と誘導性リアクタンス XL＝{} Ω の直列インピーダンスからなる平衡 Δ 負荷を、線間電圧 {} V（実効値）の三相交流電源につないだ。供給線の電流実効値はいくらか。',
 'star_reactive_power':'抵抗 R＝{} Ω と誘導リアクタンス XL＝{} Ω を直列にしたコイル負荷 3 組を星形（Y）結線し、線間実効電圧 {} V の対称三相電源で運転する。負荷全体が吸収する遅れ無効電力はいくらか。',
 'ammeter_shunt':'内部抵抗 Rg＝{} Ω、最大目盛電流 Ig＝{} mA の直流電流計に分流器 Rs を並列に取り付ける。全電流 {} mA で最大目盛を示すための Rs はいくらか。',
 'voltmeter_multiplier':'計器の内部抵抗は Rg＝{} Ω、最大目盛電流は Ig＝{} mA である。計器に倍率器 Rm を直列に入れ、{} V で最大目盛を示す電圧計とする。Rm はいくらか。',
 'bridge_balance_rx':'直流ホイートストンブリッジで、電源の＋側につなぐ上辺を R1＝{} Ω・R2＝{} Ω、−側につなぐ下辺を R3＝{} Ω・未知抵抗 Rx としたところ、R1 と R3 の接続点と R2 と Rx の接続点間の検流計電流が 0 になった。Rx はいくらか。',
 'two_wattmeter_pf':'平衡三相遅れ負荷の電力を二電力計法で測定したところ、指示値は W1＝{} W、W2＝{} W（いずれも正の指示）であった。この負荷の力率はいくらか。',
 'voltmeter_true_res':'未知抵抗 Rx に内部抵抗 Rv＝{} kΩ の電圧計を直接並列に接続し、その電源側に電流計を置いて測定したところ、電圧計は {} V、電流計は {} mA を示した。電圧計の消費電流を補正した Rx の真の値はいくらか。',
 'coulomb_equilibrium_dist':'真空中の一直線上に正の点電荷 q1＝{} µC と q2＝{} µC を距離 d＝{} cm 離して固定した。他に電荷が存在しないとき、2 電荷を結ぶ線分上で電界の大きさが 0 となる点は q1 からどれだけの距離にあるか。',
 'plate_cap_voltage_pull':'極板間隔 d1＝{} mm の空気平行平板コンデンサを直流 {} V に充電した後、電源を切り離して電荷を一定に保った。空気の比誘電率は 1 とし、端効果と漏れ電流を無視し、極板間隔を d2＝{} mm に広げて極板間全体を比誘電率 εr＝{} の一様誘電体で隙間なく満たしたとき、端子電圧はいくらか。',
 'parallel_wires_current':'真空中に十分に長い 2 本の平行直線導体を間隔 r＝{} cm で配置し、同じ向きに等しい大きさの直流電流 I を流したところ、単位長さあたり {} mN/m の吸引力が働いた。電流 I はいくらか。ただし真空の透磁率は μ0＝4π×10⁻⁷ H/m とする。',
 'mutual_inductance_emf':'自己インダクタンス L1＝{} mH、L2＝{} mH の二つのコイルが結合係数 {} ％ で磁気結合している。二次側を開放した状態で一次電流を 0 から {} A まで {} ms の間に一定の割合で増加させたとき、二次コイルに誘起される起電力の大きさはいくらか。',
 'thevenin_load_current':'直流電源 E＝{} V に抵抗 R1＝{} Ω と R2＝{} Ω を直列につなぎ、R2 の両端から直列抵抗 R3＝{} Ω を介して負荷抵抗 RL＝{} Ω を接続した。負荷抵抗 RL に流れる電流はいくらか。',
 'rl_transient_current':'起電力 E＝{} V の直流電源に抵抗 R＝{} Ω と初期電流 0 の理想インダクタ L＝{} mH を直列接続し、時刻 t＝0 でスイッチを閉じた。時定数に等しい時刻における回路電流はいくらか。',
 'delta_rl_active_power':'各辺に抵抗 R＝{} Ω と誘導性リアクタンス XL＝{} Ω を直列につないだ平衡 Δ 負荷へ、線間実効電圧 {} V の対称三相電源を供給した。負荷全体が消費する有効電力はいくらか。',
 'star_apparent_power':'1 相あたり抵抗 R＝{} Ω と誘導性リアクタンス XL＝{} Ω の直列インピーダンスを平衡星形（Y）結線し、線間実効電圧 {} V の三相交流電源に接続した。三相合計の皮相電力はいくらか。',
 'ammeter_true_res':'内部抵抗 Ra＝{} Ω の電流計を未知抵抗 Rx と直接直列に接続し、その両端（電流計と Rx の直列部全体）に内部抵抗が十分大きく消費電流を無視できる電圧計をつないだ。電圧計が {} V、電流計が {} mA を示したとき、Rx の真の値はいくらか。',
 'ac_bridge_inductance':'交流マクスウェルブリッジで、上辺の左に未知コイル（直列抵抗 Rx・自己インダクタンス Lx）、上辺の右に既知抵抗 R2＝{} Ω、下辺の左に既知抵抗 R3＝{} Ω、下辺の右に抵抗 R4 と静電容量 C4＝{} µF の並列枝を接続した。上下の頂点間に交流電源、左右の中点間に零位検出器を接続し、正の周波数で平衡した。未知インダクタンス Lx はいくらか。',
}
KINDS=tuple(SPEC)


def _stem(kind,p):
    if kind=='cap_share_voltage': a=(p[0],p[2],p[1])
    elif kind=='star_line_current': a=(p[1],p[0])
    elif kind=='cap_dielectric_voltage': a=(p[0],p[2],p[1],p[3],p[4])
    elif kind=='bridge_input_res': a=(p[0],p[1],int(p[2])*int(p[0]),int(p[2])*int(p[1]),p[3])
    elif kind=='rc_transient_v': a=(p[0],p[1],p[2],int(p[1])*int(p[2]))
    elif kind in ('delta_rl_line_current','star_reactive_power'): a=(p[1],p[2],p[0])
    elif kind=='coulomb_equilibrium_dist': a=(p[0],int(p[0])*int(p[1])**2,p[2])
    elif kind=='plate_cap_voltage_pull': a=(p[1],p[0],p[2],p[3])
    elif kind in ('delta_rl_active_power','star_apparent_power'): a=(p[1],p[2],p[0])
    else: a=p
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
    elif k=='cap_dielectric_voltage':
        er1,er2,d1,d2,e=v
        V=_quantity(e,'V'); t1=_quantity(d1,'mm'); t2=_quantity(d2,'mm')
        ans=_si(V*(t1/er1)/(t1/er1+t2/er2),'V')
        wrong=[('第2層の分担電圧を選ぶ',e-ans),('比誘電率を無視して厚さ比だけで分圧',e*d1/(d1+d2)),
               ('比誘電率と厚さの積で分圧してしまう',e*d1*er1/(d1*er1+d2*er2)),
               ('厚さを無視して比誘電率の逆比だけで分圧',e*er2/(er1+er2)),
               ('電源電圧を均等に二分割',e/2),('全電圧がそのまま加わるとみなす',e)]
        steps=['二層直列では電束密度 D が共通なので、各層の電界は比誘電率に反比例し、電圧は d/εr に比例する。',
               'V1＝V・(d1/εr1)/(d1/εr1＋d2/εr2)＝V・d1 εr2/(d1 εr2＋d2 εr1) から求める。']
    elif k=='cap_series_parallel_v':
        c1,c2,c3,e=v
        C1,C2,C3,V=(_quantity(c1,'uF'),_quantity(c2,'uF'),_quantity(c3,'uF'),_quantity(e,'V'))
        cp=C2+C3; ans=_si(V*C1/(C1+cp),'V')
        wrong=[('C1 側の電圧を選ぶ',e-ans),('C3 を考慮せず C2 だけで分圧',e*c1/(c1+c2)),
               ('並列部を直列合成と取り違える',e*c1/(c1+c2*c3/(c2+c3))),
               ('並列部の比を C2/(C1+C2+C3) と誤認',e*c2/(c1+c2+c3)),
               ('電源電圧を均等に半分とする',e/2),('電源電圧をそのまま選ぶ',e)]
        steps=['並列接続の合成容量は和 Cp＝C2＋C3 である。',
               '直列回路の電圧は容量の逆比に分圧されるので、並列部の電圧は Vp＝E・C1/(C1＋Cp)。']
    elif k=='cap_charge_current_ramp':
        c1,c2,e,dt=v
        C1,C2,V,T=_quantity(c1,'uF'),_quantity(c2,'uF'),_quantity(e,'V'),_quantity(dt,'ms')
        ceq=C1*C2/(C1+C2); ans=_si(ceq*V/T,'A')
        wrong=[('直列を並列合成と取り違える',_si((C1+C2)*V/T,'A')),
               ('C1 だけの容量で計算',_si(C1*V/T,'A')),('C2 だけの容量で計算',_si(C2*V/T,'A')),
               ('平均電圧とみなして半分にする',ans/2),('ms の単位換算を誤る',ans/1000),('2倍してしまう',2*ans)]
        steps=['直列コンデンサの合成容量は Ceq＝C1 C2/(C1＋C2) である。',
               '電圧が一定速度 dV/dt＝V/Δt で増えるため、充電電流は I＝Ceq・V/Δt で一定となる。']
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
    elif k=='solenoid_inductance':
        l_cm,a_cm2,mur,n=v
        mu0=4*S.pi*S.Rational(10)**(-7)
        ans=mu0*mur*n**2*(a_cm2/10**4)/(l_cm/100)
        wrong=[('巻数の2乗を1乗で計算',ans/n),('cm² から m² への換算を100倍誤る',ans*100),
               ('比透磁率 μr を掛け忘れる',ans/mur),('係数 1/2 を誤って掛ける',ans/2),
               ('2倍してしまう',2*ans),('4π を掛け忘れる',ans/(4*S.pi))]
        steps=['磁気抵抗は Rm＝ℓ/(μ0 μr A) であり、自己インダクタンスは L＝N²/Rm＝μ0 μr N² A/ℓ。',
               '断面積は cm²→10⁻⁴ m²、磁路長は cm→10⁻² m に換算して代入する。']
    elif k=='series_aiding_inductance':
        l1,l2,kp=v
        L1,L2=_quantity(l1,'mH'),_quantity(l2,'mH')
        M=_quantity(kp/100*S.sqrt(l1*l2),'mH')
        ans=_si(L1+L2+2*M,'H')
        wrong=[('差動接続の式 L1＋L2−2M を使う',_si(L1+L2-2*M,'H')),
               ('2M の係数2を忘れる',_si(L1+L2+M,'H')),('相互インダクタンスを無視する',_si(L1+L2,'H')),
               ('結合係数 k＝1 として計算',_si(L1+L2+2*_quantity(S.sqrt(l1*l2),'mH'),'H')),
               ('相互インダクタンス M だけを答える',_si(M,'H')),('和の半分にする',ans/2)]
        steps=['相互インダクタンスは M＝k√(L1 L2) で求められる。',
               '和動接続では磁束が強め合うため、合成インダクタンスは L＝L1＋L2＋2M となる。']
    elif k=='magnetic_circuit_current':
        lc_cm,mur,lg_mm,n,b_mt=v
        mu0=4*S.pi*S.Rational(10)**(-7)
        B=b_mt/1000; lc=lc_cm/100; lg=lg_mm/1000
        ans=(B/(n*mu0))*(lc/mur+lg)
        wrong=[('鉄心の磁気抵抗を無視して空隙だけで計算',(B/(n*mu0))*lg),
               ('空隙の磁気抵抗を無視して鉄心だけで計算',(B/(n*mu0))*(lc/mur)),
               ('空隙にも比透磁率 μr を掛けてしまう',(B/(n*mu0*mur))*(lc+lg)),
               ('鉄心の比透磁率 μr を割り忘れる',(B/(n*mu0))*(lc+lg)),
               ('2倍してしまう',2*ans),('半分にしてしまう',ans/2)]
        steps=['アンペールの周回積分より NI＝Hc ℓc＋Hg ℓg＝(B/μ0)(ℓc/μr＋ℓg)。',
               '鉄心の等価空隙長 ℓc/μr と実空隙 ℓg を足し合わせ、N で割って励磁電流 I を求める。']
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
    elif k=='millman_node_voltage':
        e1,r1,e2,r2,rl=v
        ans=(e1/r1+e2/r2)/(1/r1+1/r2+1/rl)
        wrong=[('二電源の単純平均を採る',(e1+e2)/2),
               ('負荷抵抗 RL を分母に入れ忘れる',(e1/r1+e2/r2)/(1/r1+1/r2)),
               ('第2電源を逆極性として引き算する',abs((e1/r1-e2/r2)/(1/r1+1/r2+1/rl))),
               ('第2電源を無視して E1 と RL だけで分圧',e1*rl/(r1+rl)),
               ('第1電源の起電力をそのまま選ぶ',e1),('半分にしてしまう',ans/2)]
        steps=['ミルマンの定理より、並列枝の電圧は各枝の短絡電流の和をコンダクタンスの和で割って求められる。',
               'VL＝(E1/R1＋E2/R2)/(1/R1＋1/R2＋1/RL) に各値を代入する。']
    elif k=='bridge_input_res':
        r1,r2,km,rg=v; r3=km*r1; r4=km*r2
        b1=r1+r2; b2=r3+r4
        ans=b1*b2/(b1+b2)
        wrong=[('検流計抵抗 Rg を直列に加算してしまう',ans+rg),
               ('検流計抵抗 Rg を全体と並列にしてしまう',ans*rg/(ans+rg)),
               ('4抵抗を単純直列和にする',b1+b2),('左枝の直列和だけを選ぶ',b1),
               ('右枝の直列和だけを選ぶ',b2),('合成抵抗を半分にする',ans/2)]
        steps=['R1 R4＝R2 R3 が成り立つためブリッジは平衡し、中央の Rg には電流が流れない。',
               'Rg を開放とみなせるので、全体の合成抵抗は (R1＋R2) と (R3＋R4) の並列合成になる。']
    elif k=='rc_transient_v':
        e,r_k,c_u=v
        ans=e*(1-S.exp(-1))
        wrong=[('抵抗側の電圧 E e⁻¹ と取り違える',e*S.exp(-1)),
               ('時定数でちょうど半分になると誤認',e/2),
               ('時定数 2 倍の電圧 E(1−e⁻²) を選ぶ',e*(1-S.exp(-2))),
               ('定常値 E をそのまま選ぶ',e),('1/3 として概算',e/3),('2/3 として概算',2*e/3)]
        steps=['RC 直列回路のステップ応答は vC(t)＝E(1−e^(−t/RC)) である。',
               '時定数 τ＝RC＝R[kΩ]×C[µF] [ms] なので、t＝τ では vC(τ)＝E(1−e⁻¹)≈0.632 E。']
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
    elif k=='star_rl_active_power':
        e,r,xl=v; z2=r**2+xl**2
        ans=e**2*r/z2
        wrong=[('Δ結線と取り違えて3倍する',3*ans),('無効電力を求めてしまう',e**2*xl/z2),
               ('皮相電力を求めてしまう',e**2/S.sqrt(z2)),('1相分のみ計算する',ans/3),
               ('リアクタンスを無視して V²/R とする',e**2/r),('Z＝R＋XL と誤認',e**2*r/(r+xl)**2)]
        steps=['Y結線の相電圧は V/√3、1相のインピーダンスは Z＝√(R²＋XL²)。相電流は I＝V/(√3 Z)。',
               '三相有効電力は P＝3 I² R＝V² R/(R²＋XL²) となる。']
    elif k=='delta_rl_line_current':
        e,r,xl=v; z=S.sqrt(r**2+xl**2)
        ans=S.sqrt(3)*e/z
        wrong=[('相電流のみを線電流とする',e/z),('Y結線と取り違える',e/(S.sqrt(3)*z)),
               ('相電流を3倍してしまう',3*e/z),('リアクタンスを無視して √3 V/R とする',S.sqrt(3)*e/r),
               ('Z＝R＋XL と誤認',S.sqrt(3)*e/(r+xl)),('波高値として √2 倍する',S.sqrt(2)*ans)]
        steps=['Δ結線では各相に線間電圧 V が加わるため、相電流は Ip＝V/√(R²＋XL²)。',
               '平衡負荷の線電流は相電流の √3 倍なので、IL＝√3 V/√(R²＋XL²)。']
    elif k=='star_reactive_power':
        e,r,xl=v; z2=r**2+xl**2
        ans=e**2*xl/z2
        wrong=[('Δ結線と取り違えて3倍する',3*ans),('有効電力を求めてしまう',e**2*r/z2),
               ('皮相電力を求めてしまう',e**2/S.sqrt(z2)),('1相分のみ計算する',ans/3),
               ('抵抗を無視して V²/XL とする',e**2/xl),('Z＝R＋XL と誤認',e**2*xl/(r+xl)**2)]
        steps=['Y結線の相電流は I＝V/(√3 √(R²＋XL²)) である。',
               '三相無効電力は Q＝3 I² XL＝V² XL/(R²＋XL²) となる。']
    elif k=='bridge_balance_rx':
        r1,r2,r3=v
        ans=r2*r3/r1
        wrong=[('対辺の対応を逆にする',r1*r3/r2),('R1 と R2 の積を R3 で割る',r1*r2/r3),
               ('抵抗の加減で平衡を取ると誤認',r2+r3-r1),('R2 と R3 の平均を採る',(r2+r3)/2),
               ('2倍してしまう',2*ans),('半分にしてしまう',ans/2)]
        steps=['検流計電流が 0 のときブリッジは平衡し、対辺抵抗の積が等しい（R1 Rx＝R2 R3）。',
               'したがって Rx＝R2 R3/R1 で求められる。']
    elif k=='two_wattmeter_pf':
        w1,w2=v
        ans=(w1+w2)/(2*S.sqrt(w1**2-w1*w2+w2**2))
        wrong=[('W2/W1 をそのまま力率とする',w2/w1),('差と和の比 (W1−W2)/(W1+W2) を採る',(w1-w2)/(w1+w2)),
               ('sinθ（無効率）を答えてしまう',S.sqrt(1-ans**2)),
               ('分母の −W1W2 を落としてしまう',(w1+w2)/(2*S.sqrt(w1**2+w2**2))),
               ('W1/(W1+W2) を力率とする',w1/(w1+w2)),('半分にする',ans/2)]
        steps=['二電力計法では有効電力 P＝W1＋W2、無効電力 Q＝√3(W1−W2) である。',
               'tanθ＝√3(W1−W2)/(W1＋W2) より、cosθ＝(W1＋W2)/(2√(W1²−W1W2＋W2²))。']
    elif k=='coulomb_equilibrium_dist':
        q1,km,d_cm=v; q2=q1*km**2; d=_quantity(d_cm,'cm')
        ans=_si(d/(1+km),'m')
        wrong=[('q2 からの距離を選んでしまう',_si(d*km/(1+km),'m')),
               ('電荷比の平方根をとらずに内分してしまう',_si(d/(1+km**2),'m')),
               ('中点を平衡点と誤認',_si(d/2,'m')),
               ('外分点の距離を採ってしまう',_si(d/(km-1),'m')),
               ('cm を m に換算し忘れる',ans*100),('2倍にしてしまう',2*ans)]
        steps=['線分上で両電荷による電界の大きさが等しくなる条件は q1/x²＝q2/(d−x)²。',
               '平方根をとると (d−x)/x＝√(q2/q1) より x＝d/(1＋√(q2/q1))。']
    elif k=='plate_cap_voltage_pull':
        v0,d1,d2,er=v; V0=_quantity(v0,'V')
        ans=_si(V0*d2/(er*d1),'V')
        wrong=[('誘電率 εr を分子に掛けてしまう',_si(V0*er*d2/d1,'V')),
               ('極板間隔の比を逆にしてしまう',_si(V0*d1/(er*d2),'V')),
               ('比誘電率の変化を無視する',_si(V0*d2/d1,'V')),
               ('極板間隔の変化を無視する',_si(V0/er,'V')),
               ('初期電圧のまま変わらないとする',v0),('2倍にしてしまう',2*ans)]
        steps=['電源を切り離しているので電荷 Q＝C1 V0 は一定。',
               '容量は C2＝C1・εr(d1/d2) となるため、電圧は V2＝Q/C2＝V0・d2/(εr d1)。']
    elif k=='parallel_wires_current':
        r_cm,f_mn=v
        r=r_cm/100; f=f_mn/1000
        ans=S.sqrt(f*r/(2*S.Rational(10)**(-7)))
        wrong=[('係数 2×10⁻⁷ の 2 を落とす',ans*S.sqrt(2)),
               ('平方根をとり忘れる',ans**2),
               ('平方根の中で 2π を余分に掛けてしまう',ans*S.sqrt(2*S.pi)),
               ('間隔 r を cm のまま代入する',ans*10),
               ('電流を半分にしてしまう',ans/2),('電流を2倍にしてしまう',2*ans)]
        steps=['平行導体の単位長さあたり電磁力は F/ℓ＝μ0 I²/(2π r)＝2×10⁻⁷ I²/r。',
               'したがって I＝√((F/ℓ)・r/(2×10⁻⁷)) で求められる。']
    elif k=='mutual_inductance_emf':
        l1,l2,kp,i_a,dt_ms=v
        M=_quantity(kp/100*S.sqrt(l1*l2),'mH')
        ans=_si(M*_quantity(i_a,'A')/_quantity(dt_ms,'ms'),'V')
        wrong=[('結合係数 k を掛け忘れる',ans*100/kp),
               ('相互インダクタンスに 2 を掛けてしまう',2*ans),
               ('L1 だけの自己誘導起電力と取り違える',_si(_quantity(l1,'mH')*_quantity(i_a,'A')/_quantity(dt_ms,'ms'),'V')),
               ('L2 だけの値を使ってしまう',_si(_quantity(l2,'mH')*_quantity(i_a,'A')/_quantity(dt_ms,'ms'),'V')),
               ('平均電流とみなして半分にする',ans/2),('ms の換算を誤る',ans/1000)]
        steps=['相互インダクタンスは M＝k√(L1 L2) である。',
               '二次開放の誘導起電力の大きさは e2＝M ΔI/Δt（mH÷ms＝H÷s なのでそのまま V）。']
    elif k=='thevenin_load_current':
        e,r1,r2,r3,rl=v
        vth=e*r2/(r1+r2); rth=r1*r2/(r1+r2)
        ans=vth/(rth+r3+rl)
        wrong=[('テブナン等価抵抗 Rth を入れ忘れる',vth/(r3+rl)),
               ('分圧せず電源電圧 E をそのまま使う',e/(rth+r3+rl)),
               ('R3 を無視して負荷電流を求める',vth/(rth+rl)),
               ('R1・R2 を並列ではなく直列和で Rth とする',vth/(r1+r2+r3+rl)),
               ('全4抵抗の直列電流とみなす',e/(r1+r2+r3+rl)),('2倍にしてしまう',2*ans)]
        steps=['R2 の両端から電源側を見たテブナン等価電圧は Vth＝E R2/(R1＋R2)、等価抵抗は Rth＝R1 R2/(R1＋R2)。',
               '負荷電流は IL＝Vth/(Rth＋R3＋RL) で求められる。']
    elif k=='rl_transient_current':
        e,r,l_mh=v
        ans=(e/r)*(1-S.exp(-1))
        wrong=[('定常電流 E/R をそのまま選ぶ',e/r),
               ('減衰項 E/R・e⁻¹ と取り違える',(e/r)*S.exp(-1)),
               ('時定数でちょうど半分になると誤認',e/(2*r)),
               ('時定数2倍の電流 (E/R)(1−e⁻²) を選ぶ',(e/r)*(1-S.exp(-2))),
               ('1/3 として概算',e/(3*r)),('2/3 として概算',2*e/(3*r))]
        steps=['RL 直列回路のステップ応答は i(t)＝(E/R)(1−e^(−Rt/L)) である。',
               '時定数 τ＝L/R に等しい時刻では i(τ)＝(E/R)(1−e⁻¹)≈0.632(E/R)。']
    elif k=='delta_rl_active_power':
        e,r,xl=v; z2=r**2+xl**2
        ans=3*e**2*r/z2
        wrong=[('Y結線と取り違えて 1/3 にする',ans/3),
               ('無効電力を求めてしまう',3*e**2*xl/z2),
               ('皮相電力を求めてしまう',3*e**2/S.sqrt(z2)),
               ('リアクタンスを無視して 3V²/R とする',3*e**2/r),
               ('Z＝R＋XL と誤認',3*e**2*r/(r+xl)**2),
               ('三相の係数 3 と √3 を取り違える',S.sqrt(3)*e**2*r/z2)]
        steps=['Δ結線では各相に線間電圧 V が加わるため、相電流は Ip＝V/√(R²＋XL²)。',
               '三相合計の有効電力は P＝3 Ip² R＝3 V² R/(R²＋XL²) となる。']
    elif k=='star_apparent_power':
        e,r,xl=v; z=S.sqrt(r**2+xl**2)
        ans=e**2/z
        wrong=[('Δ結線と取り違えて3倍する',3*ans),
               ('有効電力 P を答えてしまう',e**2*r/(r**2+xl**2)),
               ('無効電力 Q を答えてしまう',e**2*xl/(r**2+xl**2)),
               ('1相分のみ計算する',ans/3),
               ('Z＝R＋XL と誤認',e**2/(r+xl)),
               ('√3 倍してしまう',S.sqrt(3)*ans)]
        steps=['Y結線の相電圧は V/√3、相電流は I＝V/(√3 √(R²＋XL²)) である。',
               '三相合計の皮相電力は S＝√3 V I＝V²/√(R²＋XL²) となる。']
    elif k=='ammeter_true_res':
        ra,e,i_m=v
        V=_quantity(e,'V'); I=_quantity(i_m,'mA'); Ra=_quantity(ra,'ohm')
        ans=_si(V/I-Ra,'ohm')
        wrong=[('内部抵抗 Ra を引き忘れる',_si(V/I,'ohm')),
               ('内部抵抗 Ra を足してしまう',_si(V/I+Ra,'ohm')),
               ('Ra を二重に引いてしまう',_si(V/I-2*Ra,'ohm')),
               ('並列補正と取り違える',_si((V/I)*Ra/(V/I+Ra),'ohm')),
               ('半分にする',ans/2),('2倍にする',2*ans)]
        steps=['電圧計は電流計と Rx の直列全体の電圧降下を測っているため、見かけの抵抗 V/I は Ra＋Rx に等しい。',
               'したがって真の抵抗は Rx＝V/I−Ra で求められる。']
    elif k=='ac_bridge_inductance':
        r2,r3,c4_u=v
        ans=_si(_quantity(r2,'ohm')*_quantity(r3,'ohm')*_quantity(c4_u,'uF'),'H')
        wrong=[('R2 と R3 の和を使ってしまう',(r2+r3)*c4_u/10**6),
               ('比 R2/R3 に C4 を掛けてしまう',(r2/r3)*c4_u/10**6),
               ('半分にする',ans/2),('2倍にする',2*ans),
               ('µF の単位換算を10倍誤る',ans*10),('1/10 にしてしまう',ans/10)]
        steps=['マクスウェルブリッジの平衡条件は (Rx＋jωLx)＝R2 R3 (1/R4＋jωC4) である。',
               '虚部を比較すると ω が消え、周波数に依存せず Lx＝R2 R3 C4 となる。']
    elif k=='voltmeter_true_res':
        rv_k,e,i_m=v
        rv=_quantity(rv_k,'kohm'); V=_quantity(e,'V'); I=_quantity(i_m,'mA')
        ans=_si(V/(I-V/rv),'ohm')
        wrong=[('補正せず見かけの抵抗 V/I を選ぶ',_si(V/I,'ohm')),
               ('電圧計電流を足してしまう',_si(V/(I+V/rv),'ohm')),
               ('並列合成の逆算ではなく Rv−V/I とする',_si(rv-V/I,'ohm')),
               ('見かけの抵抗と Rv を並列合成してしまう',_si((V/I)*rv/(V/I+rv),'ohm')),
               ('半分にする',ans/2),('2倍にする',2*ans)]
        steps=['電流計の指示 I には未知抵抗の電流 Ix と電圧計の電流 Iv＝V/Rv の両方が含まれる。',
               '真の電流は Ix＝I−V/Rv なので、Rx＝V/(I−V/Rv) で求められる。']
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
    return ans,wrong,steps+[theory_working(k,p,ans)]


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
    if k=='cap_dielectric_voltage':
        er1,er2,d1,d2,v=p
        c=Circuit(f'V1 1 0 step {v}\nC1 1 2 {{{er1/d1}}} 0\nC2 2 0 {{{er2/d2}}} 0')
        y=c.C1.V.laplace().sympy; s,=y.free_symbols
        return S.limit(s*y,s,0),'lcapy_final_value'
    if k=='cap_series_parallel_v':
        c1,c2,c3,v=p
        c=Circuit(f'V1 1 0 step {v}\nC1 1 2 {{{c1/10**6}}} 0\nC2 2 0 {{{c2/10**6}}} 0\nC3 2 0 {{{c3/10**6}}} 0')
        y=c[2].V.laplace().sympy; s,=y.free_symbols
        return S.limit(s*y,s,0),'lcapy_final_value'
    if k=='cap_charge_current_ramp':
        c1,c2,v,dt=p; t=S.symbols('t')
        ceq=(c1*c2/(c1+c2))/10**6
        q=ceq*(v*t/(dt/1000))
        return S.diff(q,t),tag
    if k=='solenoid_inductance':
        l_cm,a_cm2,mur,n=p; I=S.symbols('I',positive=True)
        mu0=4*S.pi*S.Rational(10)**(-7)
        H=n*I/(l_cm/100); B=mu0*mur*H; flux=B*(a_cm2/10**4)
        return S.simplify(n*flux/I),tag
    if k=='series_aiding_inductance':
        l1,l2,kp=p; I=S.symbols('I',positive=True)
        L1,L2=l1/1000,l2/1000; M=(kp/100)*S.sqrt(L1*L2)
        W=S.Rational(1,2)*L1*I**2+S.Rational(1,2)*L2*I**2+M*I**2
        return S.simplify(2*W/I**2),tag
    if k=='magnetic_circuit_current':
        lc_cm,mur,lg_mm,n,b_mt=p; I=S.symbols('I',positive=True)
        mu0=4*S.pi*S.Rational(10)**(-7); B=b_mt/1000
        mmf=(B/(mu0*mur))*(lc_cm/100)+(B/mu0)*(lg_mm/1000)
        return S.solve(S.Eq(n*I,mmf),I)[0],tag
    if k=='loaded_divider':
        v,a,b,l=p;c=Circuit(f'V1 1 0 dc {v}\nR1 1 2 {a*1000}\nR2 2 0 {b*1000}\nRL 2 0 {l*1000}')
        return c[2].V.dc.sympy,'lcapy_mna'
    if k=='match_power':
        v,r=p;c=Circuit(f'V1 1 0 dc {v}\nR1 1 2 {r}\nRL 2 0 {{Xload}}'); out=c[2].V.dc.sympy*c.RL.I.dc.sympy
        x,=out.free_symbols; points=[z for z in S.solve(S.diff(out,x),x) if z>0 and S.diff(out,x,2).subs(x,z)<0]
        if len(points)!=1:raise ValueError('uncertified peak')
        return out.subs(x,points[0]),'lcapy_mna_derivative'
    if k=='millman_node_voltage':
        e1,r1,e2,r2,rl=p
        c=Circuit(f'V1 1 0 dc {e1}\nR1 1 3 {r1}\nV2 2 0 dc {e2}\nR2 2 3 {r2}\nRL 3 0 {rl}')
        return c[3].V.dc.sympy,'lcapy_mna'
    if k=='bridge_input_res':
        r1,r2,km,rg=p; r3=km*r1; r4=km*r2
        c=Circuit(f'V1 1 0 dc 1\nR1 1 2 {r1}\nR2 2 0 {r2}\nR3 1 3 {r3}\nR4 3 0 {r4}\nRg 2 3 {rg}')
        return S.simplify(-1/c.V1.I.dc.sympy),'lcapy_mna'
    if k=='rc_transient_v':
        e,r_k,c_u=p; t=S.symbols('t',real=True); vc=S.Function('vc')
        tau=r_k*c_u/1000
        sol=S.dsolve(S.Eq(tau*vc(t).diff(t)+vc(t),e),ics={vc(0):0})
        return S.simplify(sol.rhs.subs(t,tau)),tag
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
    if k in ('star_rl_active_power','star_reactive_power'):
        u,r,xl=p; vp=u/S.sqrt(3); z=r+S.I*xl; ip=vp/z; S3=3*vp*S.conjugate(ip)
        return S.simplify(S.re(S3) if k=='star_rl_active_power' else S.im(S3)),tag
    if k=='delta_rl_line_current':
        u,r,xl=p; z=r+S.I*xl; a=-S.Rational(1,2)+S.I*S.sqrt(3)/2
        i_ab=u/z; i_ca=(u*a)/z
        return S.simplify(abs(i_ab-i_ca)),tag
    if k=='bridge_balance_rx':
        r1,r2,r3=p
        c=Circuit(f'V1 1 0 dc 10\nR1 1 2 {r1}\nR2 1 3 {r2}\nR3 2 0 {r3}\nRx 3 0 {{Xload}}')
        diff=c[2].V.dc.sympy-c[3].V.dc.sympy; xx,=diff.free_symbols
        good=[y for y in S.solve(S.Eq(diff,0),xx) if y>0]
        if len(good)!=1:raise ValueError('unresolved bridge balance')
        return good[0],'lcapy_mna'
    if k=='two_wattmeter_pf':
        w1,w2=p; tan_t=S.sqrt(3)*(w1-w2)/(w1+w2)
        return S.simplify(1/S.sqrt(1+tan_t**2)),tag
    if k=='coulomb_equilibrium_dist':
        q1,km,d_cm=p; q2=q1*km**2; d=d_cm/100; x=S.symbols('x',positive=True)
        sol=[z for z in S.solve(S.Eq(q1/x**2,q2/(d-x)**2),x) if 0<z<d]
        return sol[0],tag
    if k=='plate_cap_voltage_pull':
        v0,d1,d2,er=p; eps0,A=S.symbols('eps0 A',positive=True)
        Q=(eps0*A/(d1/1000))*v0; C2=eps0*er*A/(d2/1000)
        return S.simplify(Q/C2),tag
    if k=='parallel_wires_current':
        r_cm,f_mn=p; I=S.symbols('I',positive=True); mu0=4*S.pi*S.Rational(10)**(-7)
        B=mu0*I/(2*S.pi*(r_cm/100))
        return S.solve(S.Eq(I*B,f_mn/1000),I)[0],tag
    if k=='mutual_inductance_emf':
        l1,l2,kp,i_a,dt_ms=p; t=S.symbols('t')
        M=(kp/100)*S.sqrt((l1/1000)*(l2/1000)); flux_link=M*(i_a*t/(dt_ms/1000))
        return abs(S.diff(flux_link,t)),tag
    if k=='thevenin_load_current':
        e,r1,r2,r3,rl=p
        c=Circuit(f'V1 1 0 dc {e}\nR1 1 2 {r1}\nR2 2 0 {r2}\nR3 2 3 {r3}\nRL 3 0 {rl}')
        return c.RL.I.dc.sympy,'lcapy_mna'
    if k=='rl_transient_current':
        e,r,l_mh=p; t=S.symbols('t',real=True); ii=S.Function('ii')
        tau=(l_mh/1000)/r
        sol=S.dsolve(S.Eq((l_mh/1000)*ii(t).diff(t)+r*ii(t),e),ics={ii(0):0})
        return S.simplify(sol.rhs.subs(t,tau)),tag
    if k=='delta_rl_active_power':
        u,r,xl=p; z=r+S.I*xl; ip=u/z; S3=3*u*S.conjugate(ip)
        return S.simplify(S.re(S3)),tag
    if k=='star_apparent_power':
        u,r,xl=p; vp=u/S.sqrt(3); z=r+S.I*xl; ip=vp/z; S3=3*vp*S.conjugate(ip)
        return S.simplify(abs(S3)),tag
    if k=='ammeter_true_res':
        ra,e,i_m=p
        c=Circuit(f'V1 1 0 dc {e}\nRa 1 2 {ra}\nRx 2 0 {{Xload}}')
        itot=c.Ra.I.dc.sympy; xx,=itot.free_symbols
        good=[y for y in S.solve(S.Eq(itot,i_m/1000),xx) if y>0]
        if len(good)!=1:raise ValueError('unresolved ammeter true res')
        return good[0],'lcapy_meter_inverse'
    if k=='ac_bridge_inductance':
        r2,r3,c4_u=p; w,lx,rx,r4=S.symbols('w lx rx r4',positive=True)
        z_eq=S.Eq(rx+S.I*w*lx, r2*r3*(1/r4+S.I*w*(c4_u/10**6)))
        return S.solve(S.Eq(S.im(z_eq.lhs),S.im(z_eq.rhs)),lx)[0],tag
    if k=='voltmeter_true_res':
        rv_k,e,i_m=p
        c=Circuit(f'V1 1 0 dc {e}\nRv 1 0 {rv_k*1000}\nRx 1 0 {{Xload}}')
        itot=-c.V1.I.dc.sympy; xx,=itot.free_symbols
        good=[y for y in S.solve(S.Eq(itot,i_m/1000),xx) if y>0]
        if len(good)!=1:raise ValueError('unresolved voltmeter true res')
        return good[0],'lcapy_meter_inverse'
    rg,ig,x=p;ig/=1000
    if k=='ammeter_shunt':
        # Source convention is explicit: inject positive current into node 1.
        c=Circuit(f'I1 1 0 dc {{{x/1000}}}\nRg 1 0 {rg}\nRx 1 0 {{Xload}}')
    else:c=Circuit(f'V1 1 0 dc {x}\nRx 1 2 {{Xload}}\nRg 2 0 {rg}')
    out=c.Rg.I.dc.sympy;xx,=out.free_symbols
    good=[y for y in S.solve(S.Eq(out,ig),xx) if y>0]
    if len(good)!=1:raise ValueError('unresolved instrument range')
    return good[0],'lcapy_meter_inverse'


def make_extension(kind,seed,corpus,peer_stems=(),*,require_2way=False):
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
        if require_2way:
            stage='explanation2way'
            from .twoway_calculation import project_calculation_2way
            row=project_calculation_2way(row)
            row['gates'][stage]='validated'
    except (ArithmeticError,KeyError,TypeError,ValueError,RuntimeError) as exc:
        if stage=='explanation2way':row.update(status='HOLD',gates_passed=False)
        row['hold']={'stage':stage,'reason':str(exc)};row['gates'][stage]='HOLD'
    return row


def generate_extensions(seed,corpus,peer_stems=(),*,require_2way=False):
    stems=list(peer_stems);out=[]
    for k in KINDS:
        row=make_extension(k,seed,corpus,stems,require_2way=require_2way);out.append(row)
        if row['status']=='candidate':stems.append(row['stem'])
    return out
