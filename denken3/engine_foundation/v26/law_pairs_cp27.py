"""Bounded original-mock design calculations; CP27 draft, not publication approval."""
from dataclasses import dataclass
from random import Random
import sympy as sp
from .explanations import _attach, _projection
from .numeric import display, nearest

DAY = "2026-04-01"
ORDINANCE = "409M50000400052_20230320_504M60000400096"
INTERPRETATION = "20251104保局第2号"
DEMAND = "law_b_demand_diversity_cap"
STAY = "law_b_stay_wire_tension"
Q = sp.Rational

@dataclass(frozen=True)
class Rule:
    locator: str
    formula: str
    scope: str
    inputs: tuple[str, ...]
    targets: tuple[str, str]
    principle: str
    caution: str

    @property
    def version(self):
        if self.locator == "電気施設管理（需要率・不等率・力率改善）":
            return "CP27-2026-04-01"
        return ORDINANCE + "/" + INTERPRETATION

RULES = {
    "cable_test": Rule(
        "省令5条2項・解釈1条1-1表・15条1号、2号及び15-1表",
        "A=23X/22;B=2*(1.5A if A<=7000 else max(1.25A,10500))",
        "標準公称電圧の中性点非接地交流単心ケーブル電路で、最大使用電圧は1-1表で求める。解釈13条各号・16条対象外とし、直流対地試験を連続10分行う。",
        ("公称電圧 V",), ("最大使用電圧 V","直流試験電圧 V"),
        "公称電圧に1.15/1.1を掛け、交流試験電圧を電圧区分から求めて直流はその2倍。",
        "最大使用電圧と公称電圧、交流試験電圧と直流試験電圧を区別する。"),
    "earth_bank": Rule(
        "省令10・11条・解釈17条2項1号17-1表及び2号ロ17-2表",
        "A=max(2,ceil(1+max(0,(X/3300*Y-100)/150)+max(0,(X/3300*Z-1)/2)));B=K/A;K=600(T<=1000),300(1000<T<=2000),150(otherwise)",
        "高低圧変圧器の高圧側は中性点非接地で電気ボイラー等の直接接続はない。示す線路延長は同一母線の該当電路合計。地絡電流は実測せず法定式で計算する。混触で低圧対地電圧が150Vを超えると高圧側を図示時間内に自動遮断する。",
        ("公称電圧 V","非ケーブル延長 km","ケーブル延長 km","遮断時間 ms"),
        ("法定1線地絡電流 A","B種接地抵抗上限 Ω"),
        "公称電圧をkVに直し1.1で割る。負項を個別に0とし合計を切り上げ、法定最小2Aを適用。遮断時間別の分子を用いる。",
        "V'は公称電圧そのものではない。1秒と2秒はそれぞれ以下の区分に含む。"),
    "motor_trunk": Rule(
        "省令63条1項・解釈148条1項2号イ、ロ及び5号イ、ロ、ハ",
        "A=X+Y if X<=Y else 1.25X+Y if X<=50 else 1.1X+Y;B=min(3X+Y,2.5A)",
        "低圧幹線に電動機と電熱器だけを接続し、需要率等の修正なし。幹線許容電流は(a)の下限値で選ぶ。標準定格の切上げ特例は適用しない算式上限を問う。",
        ("電動機定格合計 A","電熱器定格合計 A"),
        ("幹線許容電流下限 A","遮断器定格算式上限 A"),
        "電動機と他負荷の大小、50A境界の順に判定。遮断器は3倍電動機分＋他負荷と幹線許容電流2.5倍の小さい方。",
        "すべての負荷に割増しを掛けず、50Aを超える場合と以下を区別する。"),
    "branch_span": Rule(
        "省令63条1項・解釈149条1項1号ロ",
        "A=0.35X;B=Y-A",
        "低圧幹線と分岐回路の分岐点から分岐用過電流遮断器まで8m。幹線保護遮断器定格の35%以上55%未満の分岐線を用いる。",
        ("幹線遮断器定格 A","分岐線許容電流 A"),
        ("分岐線必要許容電流 A","実際の許容電流余裕 A"),
        "8m以下は35%条件、必要量との差が余裕。",
        "55%条件と35%条件を混同せず、基準は幹線保護器の定格。"),
    "insulation": Rule(
        "省令58条（表）・解釈14条",
        "A=X/Y;B=A/0.4",
        "電気使用場所の400V低圧電路の開閉器で区切れる一区間。対地絶縁抵抗を直流で測り定常電流は抵抗性のみ。絶縁抵抗測定が可能な場合を問う。",
        ("測定電圧 V","測定電流 μA"),
        ("対地絶縁抵抗 MΩ","法定下限に対する抵抗倍率 倍"),
        "V/μAはMΩ。電路使用電圧が300V超なので下限0.4MΩ。",
        "300V以下対地150V以下=0.1MΩ、同その他=0.2MΩ。測定困難時の抵抗性漏れ電流1mA以下条件とは別。"),
    DEMAND: Rule(
        "電気施設管理（需要率・不等率・力率改善）",
        "A=(C1*d1+C2*d2)/D;B=A*(tan(acos(pf1))-tan(acos(pf2)));d1,d2,D,pf1,pf2 dimensionless",
        "二群の負荷設備を合成する。不等率は各群最大需要電力合計を合成最大需要電力で除した値。合成最大需要電力発生時の総合力率は遅れで、補償後も遅れとしコンデンサ損失を無視する。",
        ("群1設備容量 kW","群1需要率 %","群2設備容量 kW","群2需要率 %","不等率の100倍 —","補償前力率 %","補償後力率 %"),
        ("合成最大需要電力 kW","必要進相容量 kvar"),
        "群ごとに設備容量×需要率、合計を不等率で割る。無効電力差P(tanθ1−tanθ2)を補償する。",
        "不等率を掛けない。力率そのものの差ではなくtanθの差を使う。"),
    STAY: Rule(
        "省令6・20・25条2項・解釈61条1項1号、2号・62条・70条3項",
        "A=X*sqrt(Y^2+Z^2)/Z;B=max(10.7,2.5A) general;max(6.46,1.5A) special",
        "図示する水平力を支線1本の水平分力だけで受ける。取付高さと地表水平距離から張力を求める。区分1は一般の支線、区分2は解釈62条又は70条3項の支線。区分に応じた最低引張強さと安全率を適用。",
        ("水平力 kN","取付高さ m","水平距離 m","法定区分 1/2"),
        ("支線張力 kN","必要引張強さ下限 kN"),
        "水平分力が水平力とつり合う。張力に所定安全率を掛け、法定最小引張強さとの大きい方を選ぶ。",
        "一般支線10.7kN・2.5、62条/70条3項支線6.46kN・1.5。角度基準を取り違えない。"),
}


def inputs(kind,k):
    if not 2 <= k <= 8:
        raise ValueError("outside reviewed design range")
    return {
        "cable_test": ((6600,22000,33000,6600,22000,33000,6600)[k-2],),
        "earth_bank": (6600,(80,120,150,200,250,40,120)[k-2],(0,0,0,1,2,0,1)[k-2],(1000,1500,2000,500,2500,3000,1500)[k-2]),
        "motor_trunk": ((20,30,50,55,60,40,30)[k-2],(25,15,25,10,15,30,30)[k-2]),
        "branch_span": (100+10*k,50+4*k),
        "insulation": (500,200+50*k),
        DEMAND: (100+20*k,80,80+10*k,75,125,80,95),
        STAY: ((2,3,4,5,4,3,6)[k-2],(6,8,12,8,9,6,8)[k-2],(8,6,5,15,12,8,15)[k-2],1+k%2),
    }[kind]


def ig_raw(v,l,c):
    scale=v/Q(3300)
    return sp.Integer(1)+max(0,(scale*l-100)/150)+max(0,(scale*c-1)/2)


def grounding_ig(v,l,c):
    return sp.Max(2,sp.ceiling(ig_raw(v,l,c)))


def grounding_k(ms):
    return 600 if ms<=1000 else 300 if ms<=2000 else 150


def motor_w(i,h):
    return i+h if i<=h else Q(5,4)*i+h if i<=50 else Q(11,10)*i+h


def tangent(percent):
    p=Q(percent,100)
    return sp.sqrt(1-p*p)/p


def solve(kind,*values):
    v=tuple(map(sp.sympify,values))
    if any(x.is_finite is not True or x.is_real is not True or x.has(sp.Float) for x in v):
        raise ValueError("exact quantities required")
    if kind=="cable_test":
        x,=v
        if x not in (6600,22000,33000): raise ValueError("unsupported cable scope")
        a=x*Q(23,22)
        f=lambda a: 3*a if a<=7000 else 2*max(Q(5,4)*a,10500)
        b=3*x*Q(23,22) if x==6600 else 2*max(Q(5,4)*Q(23,22)*x,10500)
        return a,f,b,f"{x} × 1.15 ÷ 1.1",("2 × 1.5 × A" if a<=7000 else "2 × max(1.25 × A, 10500)")
    if kind=="earth_bank":
        x,y,z,t=v
        if not (x==6600 and min(y,z)>=0 and t>0): raise ValueError("unsupported grounding scope")
        raw=ig_raw(x,y,z); a=grounding_ig(x,y,z); K=grounding_k(t)
        return a,lambda a: K/a,Q(K,a),f"max(2, ceil(1 + max(0, ({x}/3300 × {y} − 100)/150) + max(0, ({x}/3300 × {z} − 1)/2)))",f"{K} ÷ A"
    if kind=="motor_trunk":
        x,y=v
        if min(x,y)<=0: raise ValueError("positive motor/load currents required")
        a=motor_w(x,y)
        if a>100: raise ValueError("outside bounded rating scope")
        f=lambda a:min(3*x+y,Q(5,2)*a)
        expr=f"{x} + {y}" if x<=y else f"{x} × {'1.25' if x<=50 else '1.1'} + {y}"
        b=min((x*3+y),Q(5,2)*motor_w(x,y))
        return a,f,b,expr,f"min(3 × {x} + {y}, 2.5 × A)"
    if kind=="branch_span":
        x,y=v
        if not 0<Q(35,100)*x<y<Q(55,100)*x: raise ValueError("outside 35% exception scope")
        return Q(35,100)*x,lambda a:y-a,(20*y-7*x)/20,f"{x} × 35 ÷ 100",f"{y} − A"
    if kind=="insulation":
        x,y=v
        if min(x,y)<=0: raise ValueError("positive measurement required")
        return x/y,lambda a:a/Q(2,5),5*x/(2*y),f"{x} ÷ {y}","A ÷ 0.4"
    if kind==DEMAND:
        x,y,z,t,d,p,q=v
        if min(x,z)<=0 or not (0<y<=100 and 0<t<=100 and d>=100 and 0<p<q<=100): raise ValueError("outside demand scope")
        a=(x*y+z*t)/d
        dlt=tangent(p)-tangent(q)
        b=(x*y/d+z*t/d)*dlt
        return a,lambda a:a*dlt,b,f"({x} × {y}/100 + {z} × {t}/100) ÷ ({d}/100)",f"A × (√(1 − ({p}/100)²) ÷ ({p}/100) − √(1 − ({q}/100)²) ÷ ({q}/100))"
    if kind==STAY:
        x,y,z,t=v
        if min(x,y,z)<=0 or t not in (1,2): raise ValueError("unsupported stay scope")
        a=x*sp.sqrt(y*y+z*z)/z
        factor=Q(5,2) if t==1 else Q(3,2); minimum=Q(107,10) if t==1 else Q(646,100)
        return a,lambda a:max(minimum,factor*a),max(minimum,factor*x*sp.sqrt(1+(y/z)**2)),f"{x} × √({y}² + {z}²) ÷ {z}",f"max({float(minimum):.2f}, {float(factor):.1f} × A)"
    raise ValueError("unsupported design rule")


def misconception_values(kind,idx,values,a,b):
    """Explicit alternate computations, never generic relative-to-answer templates."""
    v=tuple(map(sp.sympify,values)); x=v[0]; y=v[1] if len(v)>1 else None
    if kind=="transformer":
        low,high,h=v
        energy=low*(24-h)+high*h
        if not idx:
            return [(low,"低負荷値のみ平均と誤認"),(high,"最大負荷値のみ平均と誤認"),((low+high)/2,"時間が異なる二値を単純平均"),(energy/12,"24時間を12時間と誤る"),(low*h/24+high*(24-h)/24,"高低負荷時間を逆に割当て"),(high*h/24,"低負荷分を省略"),(low*(24-h)/24,"高負荷分を省略"),(energy/h,"一日の電力量を高負荷時間だけで割る")]
        return [(100*a/low,"最大負荷でなく低負荷で除算"),(100*low/high,"低負荷だけを最大値で割る"),(100*h/24,"高負荷の時間割合だけを負荷率とする"),(100*(24-h)/24,"低負荷の時間割合だけを負荷率とする"),(100*(low+high)/2/high,"平均負荷を時間加重せず求める"),(100*high/a,"最大値/平均値と逆比"),(100*(a-low)/high,"低負荷を平均値から余分に引く"),(100*(a+low)/high,"低負荷を平均値に二重加算")]
    if kind=="loss":
        i,r,t=v
        if not idx:
            return [(i*r/1000,"電流を二乗せず電圧降下を求める"),(i*i*r,"mΩをΩに直さない"),(i*i*r/1000000,"mΩをμΩと誤認"),(i*r*r/1000,"抵抗を二乗し電流を二乗しない"),(i*i*r*t/1000,"電力でなく指定時間の電力量を求める"),((2*i)**2*r/1000,"線路電流を二重計上してから二乗"),(i*i*r/(2*1000),"図の抵抗を半分と誤認"),(2*i*i*r/1000,"図の一抵抗分を二重計上"),(i*i*r/(1000*t),"電力を運転時間で不必要に除算")]
        return [(a,"時間を掛け忘れる"),(a/t,"掛けるべき時間で割る"),(a*t*3600,"WhでなくJを求める"),(a*t/1000,"WhでなくkWhを求める"),(i*r*t/1000,"損失電力の電流二乗を忘れる"),(a*(t+1),"運転時間を1時間長く読み取る"),(a*(t-1),"運転時間を1時間短く読み取る"),(a*2*t,"一抵抗分を二重計上")]
    if kind=="cable_test":
        if not idx: return [(x,"公称電圧を最大使用電圧と同一視"),(x/Q(11,10),"1.15の乗算を省略"),(x/Q(23,20),"1.15で除算"),(x*Q(22,23),"換算係数を逆転"),(x*Q(23,20),"1.1の除算を省略"),(x*Q(11,10),"逆の係数1.1のみ乗算"),(x*Q(253,200),"1.15と1.1をともに乗算"),(x*Q(3,2),"最大使用電圧に試験倍率を混同")]
        return [(b/2,"交流試験値のまま、直流2倍を省略"),(2*a,"交流試験区分倍率を省略"),(2*x,"公称電圧に直流2倍だけ適用"),(x,"公称電圧を試験電圧と誤認"),(3*a if a>7000 else Q(5,2)*a,"電圧区分の交流倍率を取り違え"),(4*a,"交流倍率の代わりに2倍を適用"),(3*b/2,"交流試験倍率1.5を二重適用"),(2*b,"直流への2倍を二重適用")]
    if kind=="earth_bank":
        _,l,c,t=v; raw=ig_raw(x,l,c); K=grounding_k(t)
        if not idx:
            wrong=1+max(0,(x/3000*l-100)/150)+max(0,(x/3000*c-1)/2)
            return [(sp.ceiling(wrong),"公称電圧を1.1で割らない"),(raw,"小数点以下を切り上げない"),(sp.floor(raw),"切上げでなく切捨て"),(max(2,sp.ceiling(1+max(0,(x/3300*l-100)/150))),"ケーブル延長寄与を無視"),(a-1,"基礎電流1A加算又は最小値を忘れる"),(a-Q(1,2),"法定整数電流でなく途中値を採る"),(a+1,"既に含めた基礎電流1Aを二重加算"),(a+2,"最小2Aを下限ではなく加算項にする"),(a*2,"1線地絡を2線分として合算"),(a/3,"3で割る換算を地絡電流全体に適用")]
        return [(Q(k,a),"遮断時間区分を誤り分子"+str(k)+"Vを採る") for k in (150,300,600)]+[(K*raw,"除算ではなく途中電流を掛ける"),(Q(K,1)/raw,"法定切上げ前の地絡電流を用いる"),(K/(a+1),"基礎電流1Aを二重加算"),(K/(a-1),"基礎電流1Aまたは下限を忘れる"),(K*a,"抵抗は電流で割るべきところ掛ける"),(K,"地絡電流1Aとみなす"),(K/(2*a),"地絡電流を二線分の2倍として計算"),(K/(3*a),"地絡電流を三線合計として計算"),(K*sp.sqrt(3)/a,"対地電圧を線間電圧に換算してしまう"),(K/(sp.sqrt(3)*a),"対地電圧を誤って√3で割る")]
    if kind=="motor_trunk":
        if not idx: return [(x+y,"必要な電動機割増しを省略"),(Q(5,4)*x+y,"50A以下の係数を誤適用"),(Q(11,10)*x+y,"50A超の係数を誤適用"),(Q(5,4)*(x+y),"熱器も25%増す"),(Q(11,10)*(x+y),"熱器も10%増す"),(x,"熱器分を無視"),(y,"電動機分を無視"),(x+y*Q(5,4),"電動機でなく熱器分を増す"),(3*x+y,"幹線でなく遮断器上限式を使用"),(x+y+x/2,"電動機を50%増しにする")]
        return [(3*x+y,"電動機定格3倍式だけを採用し幹線側上限を無視"),(Q(5,2)*a,"幹線側上限だけを採用し負荷側上限を無視"),(3*a,"幹線許容電流を3倍"),(Q(5,2)*(x+y),"補正前電流を幹線許容電流として使用"),(a,"電動機接続時の遮断器特例を無視"),(3*x,"熱器分を省略"),(Q(5,2)*x,"電動機電流だけに2.5倍"),(3*(x+y),"熱器分にも3倍"),(2*a,"2.5を2と取り違え"),(3*x+2*y,"熱器分を二重加算")]
    if kind=="branch_span":
        if not idx: return [(x*Q(55,100),"55%条件を採る"),(x*Q(1,2),"35%を50%と誤認"),(y*Q(35,100),"分岐線の許容電流を基準とする"),(x*Q(3,10),"35%を30%と誤認"),(x*Q(65,100),"35%の補数を採る"),(x,"幹線定格そのものを要求"),(y,"実際値を必要下限と混同"),(x*Q(1,4),"35%を25%と誤認")]
        return [(y-x*Q(3,10),"必要量を30%として差を求める"),(y-x*Q(1,4),"必要量を25%として差を求める"),(y-x*Q(4,10),"必要量を40%として差を求める"),(y-x*Q(45,100),"必要量を45%として差を求める"),(a,"必要量を余裕と誤認"),(y,"必要量を引かない"),(y+a,"差でなく和を求める"),(x-y,"幹線定格と分岐許容の差"),(b/2,"片側分だけを余裕と誤認")]
    if kind=="insulation":
        if not idx:return [(y/x,"電圧と電流の分子分母を逆転"),(x/y/1000,"μAをmAの換算で扱う"),(1000*x/y,"μAとmAの換算を余計に適用"),(400/y,"使用電圧を測定電圧として代入"),(x/400,"使用電圧を測定電流と誤用"),(x/(2*y),"測定電流を二重計上"),(2*x/y,"測定電圧を2倍"),(x/Q(1,2)/y,"測定電流を半分と誤読")]
        return [(a/Q(1,10),"300V以下対地150V以下の区分を採用"),(a/Q(1,5),"300V以下のその他区分を採用"),(a,"基準との比を求めない"),(Q(2,5)/a,"測定値と下限の比を逆転"),(a*Q(2,5),"除算でなく乗算"),(a/Q(1,2),"下限を誤って0.5MΩとする"),(a/Q(1,1),"1MΩを下限と誤認"),(2*b,"0.4MΩを半分と誤認")]
    if kind==DEMAND:
        x,y,z,t,d,p,q=v; total=(x*y+z*t)/100
        if not idx:return [(total,"不等率を適用しない"),(total*d/100,"不等率で割らず掛ける"),((x+z)*100/d,"需要率を適用しない"),(x*y/d,"群2を計上しない"),(z*t/d,"群1を計上しない"),((x*y+z*y)/d,"両群に群1需要率を適用"),((x*t+z*t)/d,"両群に群2需要率を適用"),((x*y+z*t)/100*100/(d+100),"不等率に100%を二重加算")]
        return [(a*(q-p)/100,"力率値の差をtanの差として扱う"),(a*tangent(p),"補償後の無効電力を引かない"),(a*tangent(q),"補償後の無効電力そのものを選ぶ"),(total*(tangent(p)-tangent(q)),"不等率未適用の需要電力を使う"),(a*(tangent(p)+tangent(q)),"無効電力の差でなく和を求める"),(a*(tangent(p)-tangent(q))*d/100,"不等率で割った効果を打ち消す"),(a*(sp.sqrt(1-Q(p,100)**2)-sp.sqrt(1-Q(q,100)**2)),"tanでなくsinを使用"),(a/Q(p,100)-a/Q(q,100),"皮相電力の差を必要無効電力と誤認")]
    if kind==STAY:
        x,y,z,t=v
        if not idx:return [(x,"水平分力を支線張力と同一視"),(x*sp.sqrt(y*y+z*z)/y,"高さと水平距離を取り違える"),(x*z/sp.sqrt(y*y+z*z),"水平分力から求める際に逆にcosを掛ける"),(x*y/z,"支線張力でなく垂直分力を求める"),(x*(y+z)/z,"斜辺を高さ＋水平距離とする"),(x*sp.sqrt(y*y+z*z),"水平距離での除算を忘れる"),(a*Q(3,2),"張力算出に安全率1.5を先に掛ける"),(a*Q(5,2),"張力算出に安全率2.5を先に掛ける")]
        return [(a,"安全率・最低値を適用しない"),(a*Q(3,2),"安全率1.5のみを適用"),(a*Q(5,2),"安全率2.5のみを適用"),(Q(107,10),"一般支線の最低値だけを使用"),(Q(646,100),"特例区分の最低値だけを使用"),(Q(107,25),"法定最低値を安全率2.5で割り、許容荷重と最低引張強さを混同"),(max(Q(107,10),Q(5,2)*a),"一般支線の区分を適用"),(max(Q(646,100),Q(3,2)*a),"62条・70条3項区分を適用"),(a*3,"安全率3を誤適用"),(a*2,"安全率2を誤適用"),(a+Q(107,10),"安全率との積でなく法定最低値を加える")]
    raise ValueError(kind)


def part(kind, stem,image,values,a,b,index,seed,position):
    result=(a,b)[index]
    target=display(result)
    distinct={}
    for alt,reason in misconception_values(kind,index,values,a,b):
        if alt>0 and display(alt)!=target:
            distinct.setdefault(display(alt),reason)
    lo=[s for s in distinct if Q(s)<Q(target)]; hi=[s for s in distinct if Q(s)>Q(target)]
    # Preserve the requested position whenever real misconception-derived options permit.
    pos=max(4-len(hi),min(position,len(lo)))
    if not 0<=pos<=4 or len(lo)+len(hi)<4: raise ValueError(f"insufficient misconception options {kind}/{index}")
    rng=Random(seed); labels=sorted(rng.sample(lo,pos)+[target]+rng.sample(hi,4-pos),key=Q)
    answer=nearest(result,labels)
    if answer!=pos or labels[answer]!=target: raise ValueError("key mismatch")
    choices=[dict(id=str(i+1),text=t) for i,t in enumerate(labels)]
    reasons={t:distinct[t] for t in labels if t!=target}
    return dict(stem=stem,svg=image,choices=choices,answer_index=answer),reasons


def explain(kind,part,index,values,a,b,expr_a,expr_b,reasons):
    rule=RULES[kind]
    label,unit=rule.targets[index].rsplit(" ",1)
    result=(a,b)[index]; aunit=rule.targets[0].rsplit(" ",1)[1]
    working=[("図の入力を確認。","、".join(f"{name}={v}{u}" for (name,u),v in zip((s.rsplit(" ",1) for s in rule.inputs),values)))]
    if kind=="earth_bank":
        x,y,z,t=values
        working += [("公称電圧をkVに直し1.1で割る。",f"V' = {x} ÷ 1000 ÷ 1.1 = 6 kV"),
                    ("非ケーブル・ケーブルの各寄与は負なら0。",f"I' = 1 + max(0, (2 × {y} − 100)/150) + max(0, (2 × {z} − 1)/2) = {ig_raw(x,y,z)} A"),
                    ("小数点以下切上げと2A下限を適用。",f"Ig = {a} A")]
        if index: working.append(("遮断時間から分子を選ぶ。",f"t = {t} ms → {grounding_k(t)} V"))
    if kind==DEMAND:
        x,y,z,t,d,p,q=values
        working += [("最大需要電力を群ごとに求める。",f"P1={x}×{y}/100, P2={z}×{t}/100 kW"),
                    ("合成最大需要は個別最大値合計を不等率で割る。",f"d={d}/100")]
        if index: working.append(("力率からtanθを求める（遅れ）。","tanθ = √(1−cos²θ) / cosθ"))
    if kind==STAY:
        x,y,z,t=values
        working += [("高さと水平距離で直角三角形の斜辺を求める。",f"L = √({y}²+{z}²) m")]
        if index: working.append(("区分に従い安全率と最低値を選ぶ。","Tmin = 10.7 kN, SF = 2.5" if t==1 else "Tmin = 6.46 kN, SF = 1.5"))
    working.append(("基準の式に代入し、途中値を丸めない。",f"A = {expr_a} ≈ {display(a)} {aunit}"))
    if index: working.append(("求めた(a)を用い次の式で計算。",f"B = {expr_b} ≈ {display(b)} {unit}"))
    out=_attach(part,result=result,unit=unit,look=f"{rule.locator} と図の適用条件を確認。",
        steps=[f"{label}: {expr_b if index else expr_a}"],shortcut=rule.principle,conditions=rule.scope,
        pitfalls=rule.caution,intuition={
            "cable_test":"運転中に電路にかかり得る電圧以上のストレスを試験で印加し、絶縁の余裕を確かめる。",
            "earth_bank":"混触時の地絡電流による電位上昇は抵抗が小さいほど抑えられ、早く遮断する条件ほど許容抵抗の上限が高くなる。",
            "motor_trunk":"始動電流の大きい電動機と他負荷を分けて幹線を選び、過電流時は幹線を保護できる上限を確保する。",
            "branch_span":"幹線遮断器が分岐線を保護できる範囲を、線の長さと許容電流の組合せで評価する。",
            "insulation":"絶縁物を流れるわずかな電流を、抵抗とみなして電圧との比で評価する。",
            DEMAND:"各群が同時に最大負荷をとらないので、個別最大値の和より実際の合成最大需要は小さい。進相コンデンサは負荷の遅れ無効電力を相殺する。",
            STAY:"支線の斜め方向に生じる力の水平分力が、電柱に加わる横力を打ち消す。破断を避けるには荷重と材料強さに余裕が要る。",
        }[kind],
        symbols=list(zip("AB"[:index+1],rule.targets)),working=working)
    rationales=[f"正答。{expr_b if index else expr_a} = {display(result)} {unit}。" if i==part["answer_index"] else f"{reasons[ch['text']]}と {ch['text']} {unit} になるが、{rule.caution} 正しくは {display(result)} {unit}。"
                for i,ch in enumerate(part["choices"])]
    return _projection(part,out["explanation2way"],rationales)
