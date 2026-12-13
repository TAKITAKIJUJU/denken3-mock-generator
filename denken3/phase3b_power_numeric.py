"""Bounded, synthetic-only power calculations; checked from the displayed inputs.

The derivation used to generate each option is kept separate from the displayed-
input solver below. No source material, approval or online-distribution path.
"""
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction as F
from random import Random
from math import isqrt
import re
from typing import Callable
from xml.etree import ElementTree as ET

from . import power_revision2, paper_two_power
from .choices import UNITS, normalized, numeric_issue, shown_number
from .circuits import SVG, validate_markup
from .models import Choice, Item, Part
from .subject_candidates import generate, _number
from .theory.figures import Canvas, Branch, network

VERSION = "p3b-power-2"
# Re-use these checked recipes as synthetic C sources. In particular the revised
# storage family distinguishes durations, not just the two efficiencies.
REUSE = {
    "steam-fuel-input": power_revision2.FAMILIES["steam-fuel-input"],
    "pv-constant-voltage": paper_two_power.FAMILIES["pv-constant-voltage"],
    "tap-ratio-choice": paper_two_power.FAMILIES["tap-ratio-choice"],
    "feeder-load-allocation": paper_two_power.FAMILIES["feeder-load-allocation"],
    "material-temperature-calibration": paper_two_power.FAMILIES["material-temperature-calibration"],
    "hydro-pumped-cycle": power_revision2.FAMILIES["hydro-pumped-cycle"],
    "substation-transformer-resistance": power_revision2.FAMILIES["substation-transformer-resistance"],
}
# Ordered finite rows avoid physically implausible cross-products. Row 0 is
# reserved for the C origin, or an alternative setup for D. No retry loop.
ROWS = {
    "steam-fuel-input": ((1200000, 80000, 40), (1600000, 100000, 36), (1800000, 120000, 45)),
    "pv-constant-voltage": ((320, 6, 3, 94), (400, 8, 4, 96), (480, 6, 4, 96)),
    "tap-ratio-choice": ((3300, 200, 230, 100), (6600, 250, 270, 100), (6600, 200, 215, 80)),
    "feeder-load-allocation": ((70, 110, 12), (80, 120, 16), (70, 120, 20)),
    "material-temperature-calibration": ((4, 8, 20, 3), (8, 10, 30, 4), (6, 8, 40, 5)),
    "hydro-pumped-cycle": ((120000, 74, 125, 78, 6000), (160000, 85, 160, 82, 8000), (200000, 80, 200, 90, 6000)),
    "substation-transformer-resistance": ((10, 20, 80, 74), (15, 40, 100, 76), (20, 60, 120, 78)),
}


@dataclass(frozen=True)
class Ask:
    unit: str
    quantity: str
    errors: tuple[str, str, str, str]


@dataclass(frozen=True)
class Recipe:
    topic: str
    skill: str
    stem: str
    rows: tuple[tuple[int, ...], ...]
    asks: tuple[Ask, ...]
    options: Callable
    linked: bool = False
    diagram: bool = False


def _line_figure(p):
    c = Canvas(height=128)
    nodes = {"feed": (22, 58), "tap": (175, 58), "end": (332, 58)}
    network(c, nodes, [Branch("feed", "tap", "resistor", f"{p['r']} Ω", label_at=(78, 29)),
                       Branch("tap", "end", "resistor", f"{p['s']} Ω", label_at=(235, 29))],
            terminals=("feed", "tap", "end"))
    c.text(9, 94, "電源")
    c.text(110, 94, f"中間負荷 {p['a']} A")
    c.text(258, 94, f"末端 {p['b']} A")
    c.text(38, 119, "往復をまとめた等価抵抗・電源から負荷へ")
    return c.svg()


def _radial(r, s, a, b):
    drop = (a+b)*r+b*s
    watts = (a+b)**2*r+b*b*s
    return ((drop, a*r+b*s, (a+b)*(r+s), b*(r+s), 2*drop),
            (watts, a*a*r+b*b*s, (a+b)**2*(r+s), (a+b)**2*r, 2*watts))


def _thermal(m, h, fuel, eff, aux, fixed):
    # Use a mass-weighted heating value (kJ/kg), then net energy in Wh.
    heat = F(m*(h+2*fuel*1000)*1000, 3)
    gross = heat*eff/100
    x = gross*(100-aux)/100
    net = (3*x + x/2)/4 - fixed
    return ((gross, m*(h+fuel*1000)*5*eff, m*h*10*eff, m*fuel*10000*eff,
             F(m*(h+fuel*500)*20*eff,3)),
            (net, x-fixed, 7*x/8, 3*x/4-fixed, 7*x/8-4*fixed))


def _reactor(v,f,c,x):
    il=F(v*1000,x)
    ic=F(628*f*c*v,100000000)
    return ((il, il/1000, il*2, il/2, il*3),
            (abs(ic-il), ic+il, ic, il, abs(ic/2-il)))


def _reactor_figure(p):
    g=Canvas(height=156)
    n={"a":(18,36),"b":(154,36),"c":(277,36),
       "d":(18,121),"e":(154,121),"f":(277,121)}
    network(g,n,[Branch("a","b"),Branch("b","c"),Branch("d","e"),Branch("e","f"),
                 Branch("b","e","capacitor",f"{p['c']} nF",label_at=(74,83)),
                 Branch("c","f","inductor",f"{p['x']} Ω",label_at=(203,83))],
                 terminals=("a","d"),ground=("d",))
    g.text(10,20,f"対地 {p['v']} V　{p['f']} Hz")
    g.text(90,144,"ケーブル　　　分路リアクトル")
    return g.svg()


def _loss_search(core, copper, current):
    # One transformer with time-varying current; independently, choose
    # between one and two equally loaded transformers at constant current.
    square = F(2*core, copper)
    ratio = F(isqrt(square.numerator), isqrt(square.denominator))
    if not 0 < ratio < 1 or ratio**2 != square:
        raise ValueError("inexact changeover")
    return ((core + F(13*copper, 16), core + F(7*copper, 8), core + F(49*copper, 64),
             core + F(7*copper, 16), F(13*(copper+core), 16)),
            (current*ratio, current*square, current, current*ratio/2, current*square/2))


NEW = {
    "cable-charge-current": Recipe("underground", "地中線の相電圧と充電電流",
        "無負荷の単心ケーブルは1 km 当たりの対地静電容量が {c} nF、長さ {l} km、"
        "導体の対地電圧は実効値 {v} V。周波数 {f} Hz、π＝3.14とし、"
        "電圧は全長で同じとみなす。導体抵抗と絶縁漏れを無視する。",
        ((200, 4, 3800, 50), (240, 5, 3800, 60), (180, 8, 3800, 50)),
        (Ask("mA", "この1本の充電電流の実効値",
             ("1 km分の容量だけを使った。", "他の2相分まで算術加算した。",
              "角周波数の係数2を忘れた。", "対地容量を往復分として二重に数えた。")),),
        lambda c,l,v,f: (tuple(F(628*f*c*l*v, 100000000)*q for q in (1, F(1,l), 3, F(1,2), 2)),)),
    "radial-split": Recipe("distribution", "放射状線路での分岐前後の電流",
        "図の直流二線式配電線は往復をまとめた回路である。"
        "電源から分岐点まで {r} Ω、そこから末端まで {s} Ω。"
        "中間負荷 {a} A、末端負荷 {b} A は一定。ほかに負荷・電源はない。",
        ((1, 2, 5, 8), (2, 1, 6, 9), (1, 3, 8, 5)),
        (Ask("V", "電源端と末端との電圧の差", ("上流の末端分を落とした。", "分岐後も全電流とした。",
                "中間負荷を除いた。", "往復分の抵抗をさらに倍にした。")),
         Ask("W", "各区間の抵抗と電流から直接求める線路の合計抵抗損",
             ("上流に中間負荷分しか流さなかった。", "分岐後も全電流とした。",
              "下流分を除いた。", "往復分を二重計上した。"))), _radial, diagram=True),
    "wind-limit": Recipe("renewables", "風の運動エネルギーと出力上限",
        "ある風車は風速 {a} m/sで {p} W 発電する。制限前の発電出力は空気密度・掃引面積・"
        "変換係数が一定で風速の3乗に比例する。風速 {b} m/sに変化し、"
        "運転を継続できるが、定格 {cap} W を超える分は出力制御により抑える。",
        ((6, 60000, 9, 180000), (5, 50000, 8, 170000), (6, 82000, 9, 210000)),
        (Ask("W", "制御によって抑えられる電力", ("制御前の全量を求めた。", "制御後の出力を求めた。",
             "風速上昇による制御前の増分を使った。", "基準出力から定格までの余裕を求めた。")),),
        lambda a,p,b,cap: ((F(p*b**3,a**3)-cap, F(p*b**3,a**3), cap, F(p*b**3,a**3)-p, cap-p),)),
    "line-parallel": Recipe("transmission", "並列回線の電流分担と一回線停止",
        "直流送電の並列2回線の往復抵抗は {r} Ω と {s} Ω。受電負荷は合計 {i} A の定電流。"
        "大きい抵抗の回線を切り離しても残りの回線は全電流を送れる。抵抗は不変とする。",
        ((1, 2, 90), (2, 3, 100), (1, 4, 150)),
        (Ask("W", "切離し前に比べた線路全体の損失増加量",
             ("停止後の総損失を使った。", "停止前の総損失を使った。",
              "大きい抵抗の回線が残るとした。", "二回線の抵抗を等しいと仮定した。")),),
        lambda r,s,i: ((F(i*i*r*r,r+s), i*i*r, F(i*i*r*s,r+s), F(i*i*s*s,r+s), F(i*i*r,2)),)),
    "rod-stretch": Recipe("materials", "体積一定の導線と寸法変化",
        "長さ {l} m、抵抗 {r} Ωの一様な導線を長さ {m} mまで均一に引き延ばす。"
        "体積・温度・抵抗率は変化しないと仮定する。",
        ((100, 4, 150), (80, 2, 120), (100, 5, 125)),
        (Ask("ohm", "加工後の導線の抵抗", ("断面積を固定した。", "抵抗が長さに反比例するとした。",
            "抵抗率が変わらないことを抵抗不変とした。", "比を逆にしてから二乗した。")),),
        lambda l,r,m: ((F(r*m*m,l*l), F(r*m,l), F(r*l,m), r, F(r*l*l,m*m)),)),
    "steam-extraction": Recipe("steam", "抽気による低圧段の流量変化",
        "定常運転の抽気タービンへ毎秒 {m} kg の蒸気が入り、高圧段出口でその {x} %を抜く。"
        "低圧段の実際の比エンタルピー降下は {h} kJ/kg。断熱で、速度と高さの変化は無視する。",
        ((8, 20, 400), (12, 25, 300), (10, 15, 500)),
        (Ask("W", "低圧段で蒸気から得る軸出力", ("抽気を無視した。", "抽気分だけが低圧段を通るとした。",
             "kWの値をそのままWにした。", "流量の減少を逆算して足した。")),),
        lambda m,x,h: ((10*m*(100-x)*h, 1000*m*h, 10*m*x*h, F(m*(100-x)*h,100), 10*m*(100+x)*h),)),
    "cable-insulation": Recipe("underground", "ケーブル二分割と絶縁抵抗の並列和",
        "同じ一様なケーブルから長さ {a} km と {b} km の区間を切り出した。"
        "直流 {v} V で測ると短い区間の漏れ電流は {i} mA。定常の絶縁漏れは長さに比例し、"
        "接続部と端末からの漏れはない。両区間を縦に接続して導体全体を同じ対地電圧とする。",
        ((2, 3, 500, 1), (2, 5, 1000, 2), (3, 5, 500, 1)),
        (Ask("mA", "全区間の漏れ電流", ("長い区間だけを使った。", "長さに反比例させた。",
            "区間の長さが同じとした。", "短い区間だけを使った。")),),
        lambda a,b,v,i: ((F(i*(a+b),a), F(i*b,a), F(i*a,a+b), 2*i, i),)),
    "hydro-sharing": Recipe("hydro", "並列水車の流量上限と優先配分",
        "有効落差は一定で、使える総流量は {q} m³/s。水車Xは最大 {x} m³/s、"
        "Yは最大 {y} m³/s。両機は停止又は上限まで任意に調整でき、流量1 m³/s 当たりの"
        "電気出力はそれぞれ {p} W と {s} W で一定。余水は捨てられる。",
        ((10, 6, 7, 85000, 70000), (12, 8, 7, 90000, 75000), (15, 7, 9, 96000, 80000)),
        (Ask("W", "発電端の合計最大出力", ("流量制限を無視して2機とも最大にした。",
              "単位流量当たり出力の低いYを優先した。", "全量をXに入れた。", "Xのみを最大で運転した。")),),
        lambda q,x,y,p,s: ((x*p+(q-x)*s, x*p+y*s, y*s+(q-y)*p, q*p, x*p),)),
    # https://www.occto.or.jp/assets/kyoukei/teishutsu/files/2019_sankoushiryou.pdf#page=70
    "steam-net": Recipe("steam", "混焼熱流率と時間帯別の送電端収支",
        "汽力発電所が4時間連続運転する。初めの3時間は燃料を合計 {m} kg/s 使用し、"
        "甲が質量の1/3、乙が2/3。低位発熱量は甲 {h} kJ/kg、乙 {fuel} MJ/kg。"
        "最後の1時間は混合比を保ったまま燃料流量を半減する。低位発熱量基準の発電端熱効率は"
        "常に {eff} %。所内電力は各時点の発電端電力の {aux} %に固定分 {fixed} Wを加えた値。"
        "各時間帯で定常とし、切替過程と所内電力以外の発電端から送電端までの損失を無視する。",
        ((3, 20000, 26, 38, 5, 240000), (3, 24000, 21, 40, 6, 320000),
         (3, 22000, 25, 36, 4, 360000)),
        (Ask("W", "初めの3時間の発電端電力", ("質量比を無視し、発熱量を単純平均した。", "すべて甲とした。",
            "すべて乙とした。", "混合比を甲と乙で逆にした。")),
         Ask("W", "この4時間を通じた平均送電端電力", ("前半の出力で4時間運転した。",
            "所内の固定分を引かなかった。", "二つの時間帯を同じ長さとして単純平均した。", "4時間分の固定電力量を時間で割らずに差し引いた。"))),
        _thermal, True),
    "cable-reactor": Recipe("underground","一相等価回路での並列補償",
        "図は無負荷の交流地中線の一相分。対地電圧の実効値 {v} V、周波数 {f} Hz。"
        "対地静電容量は全長で {c} nF、この周波数でリアクタンス {x} Ω の分路リアクトルを"
        "並列に接続する。抵抗・漏れ・線路での電圧変化を無視しπ＝3.14とする。",
        ((3800,50,1800,2500),(3800,60,2000,2000),(3800,50,2200,2400)),
        (Ask("mA","リアクトルの電流実効値",("AをmAとした。","両端で電流を二重計上した。",
                 "各枝に電圧を半分ずつ割り振った。","3相分にした。")),
         Ask("mA","リアクトル接続後に電源から流れ込む電流の実効値",
             ("進みと遅れを加算した。","リアクトルを無視した。","容量を無視した。","静電容量を半減した。"))),
        _reactor,True,True),
    # https://www.jema-net.or.jp/engineering/transformer/evefa20000001a7s-att/seminarhandout_20250522.pdf#page=32
    # Equal sharing is an ideal assumption, not actual operating guidance.
    "loss-budget": Recipe("substation", "時間帯別の平均損失と並列運転の損益分岐",
        "同一の単相変圧器が2台ある。1台ごとに、通電中の鉄損は {core} W 一定、定格二次電流"
        " {current} Aでの銅損は {copper} W。銅損は二次電流の二乗に比例する。"
        "2台並列時は負荷電流を同位相で等分し、循環電流はない。停止機は両側とも切り離し、"
        "鉄損も生じない。その他の損失は無視し、電流は実効値で示す。",
        ((256, 200, 800), (225, 240, 800), (180, 180, 1000)),
        (Ask("W", "1台だけで、6時間は定格電流の半分、続く18時間は定格電流を流した1日の平均損失電力",
             ("銅損を電流に比例させた。", "電流を時間平均してから二乗した。",
              "定格電流の時間帯と半分の時間帯を逆にした。", "鉄損も電流の二乗に比例させた。")),
         Ask("A", "別の日に一定負荷を送る。1台運転と2台並列運転とで全損失が等しくなる負荷の合計電流",
             ("電流比の二乗から平方根を取らなかった。", "定格電流で切り替えると仮定した。",
              "並列時の1台あたりの電流を選んだ。", "1台分の鉄損と定格銅損の比を電流比とした。"))),
        lambda core,current,copper:_loss_search(core,copper,current)),
}


def _variables(key):
    return tuple(re.findall(r"\{([a-z_]+)\}", (REUSE.get(key) or NEW[key]).stem))


def _extract(key, stem):
    names = _variables(key)
    pattern = re.escape((REUSE.get(key) or NEW[key]).stem)
    for n in names:
        pattern = pattern.replace(re.escape("{"+n+"}"), rf"(?P<{n}>[1-9][0-9]{{0,7}})")
    record = re.fullmatch(pattern, stem)
    if not record:
        raise ValueError("power displayed units or conditions")
    args = tuple(map(int, record.groups()))
    if args not in (ROWS.get(key) or NEW[key].rows):
        raise ValueError("outside finite physical domain")
    return dict(zip(names,args,strict=True))


def _solve(key, p):
    """Independent balance / inverse / limiting equations (no option or key inputs).

    The third return, if any, is monotonic over the displayed first-answer
    rounding envelope. It is not the generator's propagated expression.
    """
    t = tuple(p.values())
    if key == "steam-fuel-input":
        out,aux,e = t
        gross = out+aux
        waste = F(gross*(100-e), e)
        return (gross+waste,), (f"発電端は {out}＋{aux}＝{gross} W。燃料100に対して電気が{e}、"
                                f"廃熱等が{100-e}なので、投入は {gross}×100/{e} W。",), None
    if key == "pv-constant-voltage":
        u,a,b,e = t
        total = (a*UNITS.A*u*UNITS.V + b*UNITS.A*u*UNITS.V).to("W").magnitude
        return (F(total)*F(e,100),), (f"並列なので電流は {a}＋{b}＝{a+b} A。"
               f"入力 {u}×{a+b}＝{total} W のうち {e}/100 が交流側に出る。",), None
    if key == "tap-ratio-choice":
        primary,u,v,n = t
        per = F(u,n)
        return (v/per,), (f"一巻当たり {u}÷{n}＝{per} V。巻数は目標電圧 {v} V をこの値で割る。"
                           f"一次側の {primary} V は変更前後で同じなので比から消える。",), None
    if key == "feeder-load-allocation":
        a,b,d = t
        total = F((a+b)**2+(b-a-2*d)**2,2)
        return (total,), (f"移した後は {a+d} A と {b-d} A。発熱場所が別なので"
                            f"和の二乗でなく、各1 Ωでの損失の和 {a+d}²＋{b-d}² W。",), None
    if key == "material-temperature-calibration":
        r,i,dt,k = t
        delta = F(r*k*dt,1000)
        return ((r+delta)*i*i-r*i*i,), (f"‰は千分率。増えた抵抗だけで {r}×{k}×{dt}/1000＝"
                        f"{delta} Ω。電流不変なので二乗した {i*i} を掛けると損失の差になる。",), None
    if key == "hydro-pumped-cycle":
        w,e,tau,g,aux = t
        # Take a 100 s pumping window and count joules instead of exploiting the rate ratio.
        joules = w*e
        net = (F(joules*g,100)-aux*tau)/tau
        return (F(joules,100), net), (f"100秒で電気 {100*w} J のうち {joules} J が蓄えられる。"
                f"これを100秒で割る。", f"発電時間は {tau} 秒。電気に戻る {joules}×{g}/100 J を"
                f"{tau} で割ってWに直し、最後に {aux} W を引く。"), lambda y:y*g/tau-aux
    if key == "substation-transformer-resistance":
        i,w,u,v = t
        drop = F(w,i)
        return (drop/i,(u-v)*i/drop), (f"銅損＝電流×降下電圧。降下は {w}÷{i}＝{drop} V。"
                f"これをさらに電流 {i} A で割る。", f"電圧降下は電流に比例。許されるのは"
                f" {u}−{v}＝{u-v} V なので、測定時電流を {u-v}÷({drop}) 倍できる。"), lambda y:F(u-v)/y
    if key=="cable-reactor":
        v,f,c,x=t
        il=F(v*1000,x)
        bc=F(628*f*c,100_000_000_000)
        net=abs(bc-1/F(x))*v*1000
        return (il,net),(f"並列なので両枝とも {v} V。端子電圧÷リアクタンス＝{v}/{x} A。"
                   "電流の実効値をmAにするには1000倍する。",
                   f"コンデンサは90°進み、コイルは90°遅れ。同一直線上で逆向きなので大きさは差の絶対値。"
                   f"充電電流は 2×3.14×{f}×{c}×10⁻⁹×{v}×1000 mA。ここから(a)の電流を引く。"),lambda y:abs(bc*v*1000-y)
    if key=="cable-charge-current":
        c,l,v,f = (p[k] for k in ("c","l","v","f"))
        # SI conversion via Pint; Xc before I.
        total = (c*UNITS.nF/UNITS.km*(l*UNITS.km)).to('F')
        x = 1/(Decimal('6.28')*f*UNITS.Hz*total)
        ma = F((v*UNITS.V/x).to('mA').magnitude).limit_denominator(10**8)
        text = (f"各区間は同じ対地電圧を受けるので容量を足す。{c}×{l}＝{c*l} nF。"
                f"容量リアクタンスの逆数は 2×3.14×{f}×{c*l}×10⁻⁹ S。"
                f"{v} V を掛け、AからmAへ1000倍する。")
        return (ma,), (text,), None
    if key == "radial-split":
        r,s,a,b = t
        j = a+b
        first,second = j*r,b*s
        # Balance source power minus that delivered to two current sinks.
        return (first+second,a*first+b*(first+second)), (
            f"図の左の区間には下流へ行く両方の電流が流れる。左で({a}＋{b})×{r}＝{first} V、"
            f"右で {b}×{s}＝{second} V の降下。末端まで両方を足す。",
            f"前問の答えは不要。分岐の手前で {j} A、後で {b} A。区間ごとに I²R を作り、"
            f"{j}²×{r}＋{b}²×{s} W。往復抵抗なので2倍しない。"), None
    if key == "wind-limit":
        a,w,b,cap = t
        increase = F(w*(b-a)*(b*b+a*b+a*a),a**3)
        return (max(0,increase-(cap-w)),), (f"単位時間の空気量は風速に比例し、単位質量の運動"
              f"エネルギーはその二乗に比例する。制御前は {w}×({b}/{a})³ W。"
              f"制御前の電力から定格 {cap} W を引いた量が抑制分。",), None
    if key == "line-parallel":
        r,s,i=t
        a,b=F(i*s,r+s),F(i*r,r+s)
        return (i*i*r-(a*a*r+b*b*s),), (f"並列なら端子電圧が共通。電流は抵抗の逆比 {s}：{r}、"
                f"計 {i} A だから {a} A と {b} A。切離し後は全電流が {r} Ω 側に集まる。"
                f"損失の増分は {i}²×{r}−〔({a})²×{r}＋({b})²×{s}〕W。",), None
    if key=="rod-stretch":
        l,r,m=t
        area=F(l,m)
        return (F(r*m,l)/area,), (f"抵抗は長さに比例、断面積に反比例。体積を保つため、長さが"
                    f" {m}/{l} 倍なら面積は逆に {l}/{m} 倍。{r}×({m}/{l})÷({l}/{m}) Ω。",), None
    if key=="steam-extraction":
        m,x,h=t
        flow=F(m)-F(m*x,100)
        return (flow*h*1000,), (f"抜いた蒸気は低圧段の仕事をしない。流量 {m}×(1−{x}/100)＝"
              f"{flow} kg/s に {h} kJ/kg を掛ける。kgが消えてkJ/s＝kW。Wには1000倍。",), None
    if key=="cable-insulation":
        a,b,v,i=t
        r=F(v,i)
        conductance=1/r+F(b,a)/r
        return (v*conductance,), (f"縦につないでも対地の漏れ経路同士は並列。短い方は {i} mA、"
              f"長い方は {i}×{b}/{a} mA。同じ対地電圧のままなので足す。",), None
    if key=="hydro-sharing":
        q,x,y,a,b=t
        used=min(q,x+y)
        return (used*b+min(used,x)*(a-b),), (f"YからXへ1 m³/s移すと {a-b} W 増える。"
              f"先にXへ上限 {x} m³/s、残り {q-x} m³/s はYの上限 {y} 以内。"
              f"{a}×{x}＋{b}×{q-x} W。",), None
    if key=="steam-net":
        m,h,fuel,e,a,fixed=t
        # Feed in kg/s split first. Carry net over the actual 4-hour window.
        first = F(m,3)*h
        second = (m-F(m,3))*fuel*1000
        gross = (first+second)*10*e
        def carried(y):
            total = 3*y+y/2
            consumed = total*a/100+4*fixed
            return (total-consumed)/4
        if carried(gross)<=0 or gross*(100-a)/200<=fixed:
            raise ValueError("station auxiliary draw infeasible")
        return (gross,carried(gross)), (
            f"発熱量の単位をそろえる。乙の {fuel} MJ/kg は {fuel*1000} kJ/kg。"
            f"甲は毎秒 {m}/3 kg、乙はその2倍。熱入力は {first}＋{second}＝{first+second} kJ/s。"
            f"1 kJ/s＝1000 W なので1000倍し、発電端熱効率 {e}/100 を掛ける。",
            f"発電端をPとすると、後半は同じ効率で燃料半分だからP/2。Whで足すと3P＋P/2。"
            f"4時間で割った平均は7P/8。比例分を除くと(7/8)×{gross}×{100-a}/100 W。"
            f"固定分は半減しない。4時間の消費は4×{fixed} Whなので、平均から {fixed} W を引く。"), carried
    if key=="loss-budget":
        core,i,w=t
        # Invert measured rated loss to resistance and solve directly in A.
        resistance=F(w,i*i)
        avg=core + (6*F(i,2)**2+18*i**2)*resistance/24
        amps_sq=2*core/resistance
        amps=isqrt(amps_sq.numerator//amps_sq.denominator)
        if not (0 < amps < i and amps**2 == amps_sq
                and core+resistance*amps**2 == 2*(core+resistance*F(amps,2)**2)):
            raise ValueError("unverified parallel-load threshold")
        return (avg,F(amps)), (
            f"6時間の銅損は定格時の(1/2)²、18時間は定格時と同じ。"
            f"銅損の平均は (6×{w}/4＋18×{w})÷24 W。電流を先に平均すると二乗の効果を失う。"
            f"通電は終日なので鉄損 {core} W を加える。",
            f"合計電流を定格のx倍と置く。1台なら {core}＋{w}x² W。2台では1台あたりx/2倍だから"
            f"全体は 2×{core}＋{w}x²/2 W。鉄損の増加と銅損の減少が等しいとき {w}x²/2＝{core}。"
            f"x²＝{2*core}/{w}、正の平方根を取って x＝{F(amps,i)}。合計電流なので {i} A にxを掛ける。"), None
    raise ValueError("unsupported power calculation")


def _worked(text, value, unit):
    label={"ohm":"Ω","turn":"回"}.get(unit,unit)
    decimal=f"{float(value):,.6f}".rstrip("0").rstrip(".")
    return text + f" 計算値は約 {decimal} {label}。最後に選択肢と比較する。"


def make(key, seed, original=False):
    rows = ROWS.get(key) or NEW[key].rows
    values = rows[0 if original else 1+seed%(len(rows)-1)]
    names = _variables(key)
    p = dict(zip(names,values,strict=True))
    if key in REUSE:
        if any(v not in REUSE[key].pools[k] for k,v in p.items()):
            raise ValueError("C origin outside recipe")
        family = replace(REUSE[key],pools={k:(v,) for k,v in p.items()})
        item = generate("power",key,family,seed,(5,)*len(family.targets))
        svg = family.figure(item.parameters) if family.figure else ""
    else:
        recipe = NEW[key]
        parts=[]
        for i,(ask,options) in enumerate(zip(recipe.asks,recipe.options(*values),strict=True)):
            reasons = ("与えられた条件を式に反映した値。",)+ask.errors
            choices=[Choice(id=f"p-{j}",unit=ask.unit,value=_number(value),
                            model_id=f"error-{j}" if j else None,rationale=reason)
                     for j,(value,reason) in enumerate(zip(options,reasons,strict=True))]
            Random(f"{key}:{seed}:{i}").shuffle(choices)
            parts.append(Part(id="ab"[i],prompt=ask.quantity+"として最も近いものはどれか。",
                         points=5,explanation=[recipe.skill],answer="p-0",choices=choices,unit=ask.unit,
                         mode="nearest",significant=3,expected=_number(options[0]),
                         depends_on="a" if i and recipe.linked else None))
        item=Item(id=key,subject="power",section="B" if len(parts)>1 else "A",topic=recipe.topic,
                  kind="numeric",objective=recipe.skill,stem=recipe.stem.format(**p),
                  family=key,recipe=key,seed=seed,parameters={k:str(v) for k,v in p.items()},parts=parts)
        svg=_reactor_figure(p) if key=="cable-reactor" else _line_figure(p) if recipe.diagram else ""
    if key=="substation-transformer-resistance":
        for choice in item.parts[0].choices:
            if choice.rationale=="一次側と二次側の和にさらに相数を掛けた値。":
                choice.rationale="単相なのに三相分の係数3を掛けた値。"
    item.recipe_version=VERSION if key in ("steam-net", "loss-budget") else "p3b-power-1"
    independent,details,_=_solve(key,_extract(key,item.stem))
    for part,v,detail in zip(item.parts,independent,details,strict=True):
        part.explanation.append(_worked(detail,v,part.unit))
    return item,svg


def _check_figure(key,p,svg):
    expected=(_reactor_figure(p) if key=="cable-reactor" else _line_figure(p) if key=="radial-split" else
              REUSE[key].figure(p) if key in REUSE and REUSE[key].figure else "")
    if expected:
        root=validate_markup(svg,SVG,"svg")
        labels=[el.text for el in root.iter(f"{{{SVG}}}text")]
        if key=="radial-split":
            if labels[:2]!=[f"{p['r']} Ω",f"{p['s']} Ω"] or labels[2:5]!=[
                  "電源",f"中間負荷 {p['a']} A",f"末端 {p['b']} A"]:
                raise ValueError("feeder labels")
            terminals={(float(n.attrib["cx"]),float(n.attrib["cy"])) for n in root.iter(f"{{{SVG}}}circle")}
            if terminals!={(22.,58.),(175.,58.),(332.,58.)}:
                raise ValueError("feeder terminals")
        elif key=="cable-reactor":
            if labels[:3]!=[f"{p['c']} nF",f"{p['x']} Ω",f"対地 {p['v']} V　{p['f']} Hz"]:
                raise ValueError("reactor labels")
            dots={(float(n.attrib["cx"]),float(n.attrib["cy"])) for n in root.iter(f"{{{SVG}}}circle")}
            if dots!={(18.,36.),(154.,36.),(18.,121.),(154.,121.)}:
                raise ValueError("reactor endpoints")
        elif labels!=["直列等価抵抗","無負荷起電力","負荷端子電圧"]:
            raise ValueError("transformer endpoints")
    if svg!=expected:
        raise ValueError("power topology or schematic changed")


def check(key,item,svg):
    p=_extract(key,item.stem)
    if {k:str(v) for k,v in p.items()}!=item.parameters:
        raise ValueError("display and parameters differ")
    _check_figure(key,p,svg)
    exact,steps,carry=_solve(key,p)
    targets=REUSE[key].targets if key in REUSE else NEW[key].asks
    proof=[]
    first=None
    for i,(part,x,note,ask) in enumerate(zip(item.parts,exact,steps,targets,strict=True)):
        prompt=ask.prompt if key in REUSE else ask.quantity+"として最も近いものはどれか。"
        if (part.unit!=ask.unit or part.prompt!=prompt or part.significant!=3 or part.mode!="nearest"
                or part.depends_on!=(item.parts[0].id if i and carry else None)
                or part.expected!=_number(x) or part.explanation[-1]!=_worked(note,x,part.unit)
                or numeric_issue(part)):
            raise ValueError("power value, dependency, printed unit, worked step or nearest")
        values=[normalized(shown_number(c,part.places,part.significant),c.unit,ask.unit) for c in part.choices]
        candidates=[F(x)]
        if i and carry:
            if carry(F(exact[0]))!=x:
                raise ValueError("incorrect B carry relation")
            candidates.extend(carry(y) for y in first)
        for trial in candidates:
            distances=[abs(v-trial) for v in values]
            nearest=distances.index(min(distances))
            if distances.count(min(distances))!=1 or part.choices[nearest].id!=part.answer:
                raise ValueError("displayed rounding envelope crosses choice boundary")
        if i==0 and carry:
            center=values[nearest]
            half=F(10)**(Decimal(_number(center)).adjusted()-2)/2
            first=(center-half,center,center+half)
            if first[0]<=0 or not first[0]<=x<=first[2]:
                raise ValueError("nonpositive or inconsistent B interval")
        proof.append({"SI_or_given_unit":ask.unit,"solved":str(x),"display":list(map(str,values)),
                      "carry_checks":list(map(str,candidates[1:]))})
    return {"method":"displayed-balance-or-inversion","detail":proof,
            "dependency":"linked" if carry else "independent" if len(proof)==2 else "single"}
