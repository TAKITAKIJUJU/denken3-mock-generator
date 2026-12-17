"""Closed, learner-only independent solver for ten families; no author object/parameters."""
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
 ('coil','vout',r'@ 巻のコイルで、各巻を貫く磁束が 0 から @ mWb まで @ ms の間に一定の割合で増加した。誘導起電力の大きさはいくらか。'),
 ('rod','vout',r'一様な磁束密度 B＝@ mT の磁界中で、長さ ℓ＝@ cm の直線導体を速さ v＝@ m/s で平行移動させる。導体・磁界・速度の向きが互いに直角のとき、両端の起電力の大きさはいくらか。'),
 ('voltage','vout',r'直流電源 E＝@ V に R1＝@ kΩ、R2＝@ kΩ を直列接続した。R2 と並列に RL＝@ kΩ の負荷を接続したとき、負荷の端子電圧はいくらか。'),
 ('power','p_w',r'起電力 E＝@ V、内部抵抗 r＝@ Ω の直流電源に可変抵抗 RL をつなぐ。RL で消費される電力の最大値はいくらか。'),
 ('delta','p_w',r'線間電圧が実効値 @ V の対称三相電源に、各辺が R＝@ Ω の抵抗のみからなる平衡Δ負荷を接続した。三相合計の有効電力はいくらか。'),
 ('star','i_rms_a',r'平衡 Y 結線の各相に R＝@ Ω の抵抗がある。線間電圧の実効値が @ V のとき、1 本の線に流れる電流の実効値はいくらか。'),
 ('shunt','z_ohm',r'内部抵抗 Rg＝@ Ω、最大目盛電流 Ig＝@ mA の直流電流計に分流器 Rs を並列に取り付ける。全電流 @ mA で最大目盛を示すための Rs はいくらか。'),
 ('mult','z_ohm',r'計器の内部抵抗は Rg＝@ Ω、最大目盛電流は Ig＝@ mA である。計器に倍率器 Rm を直列に入れ、@ V で最大目盛を示す電圧計とする。Rm はいくらか。'),
)
_PAT=[(k,t,re.compile(re.escape(pattern).replace('@',NUM))) for k,t,pattern in GRAMMAR]


def _solve(k,p):
    x=s.Symbol('x')
    if k=='series':
        c,d,v=p;eq=c*x-d*(v-x)
    elif k=='share':
        c,v,d=p;eq=c*(v-x)-d*x
    elif k=='coil':
        n,flux,dt=p;eq=x*(dt/1000)-(flux/1000)*n
    elif k=='rod':
        # Swept area in 1 second times perpendicular flux density.
        b,length,v=p;eq=x-(b/1000)*(length/100)*v
    elif k=='voltage':
        v,r1,r2,rl=p;eq=(v-x)/r1-x/r2-x/rl
    elif k=='power':
        v,r=p;i=s.Symbol('i',real=True); power=(v-i*r)*i
        eq=x-power.subs(i,s.solve(s.diff(power,i),i)[0])
    elif k=='delta':
        v,r=p
        # At balance the instantaneous total power is constant over a period.
        # The three cosine-square terms sum to 3/2; evaluate them at phase zero.
        eq=x-(2*v*v/r)*(1+s.cos(2*s.pi/3)**2+s.cos(4*s.pi/3)**2)
    elif k=='star':
        r,v=p; phase=s.sqrt(v*v/(2-2*s.cos(2*s.pi/3)));eq=x-phase/r
    elif k=='shunt':
        rg,ig,total=p
        if total<=ig:raise ValueError('nonphysical extension')
        eq=x*(total-ig)-rg*ig
    elif k=='mult':
        rg,ig,v=p;eq=(rg+x)*ig/1000-v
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
