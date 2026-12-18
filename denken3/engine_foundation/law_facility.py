"""Isolated, date-neutral electrical facility management calculations for Law.

Author equations are SI/dimension checked with Pint. The blind assessor uses only
the complete visible Japanese stem and five labels, independently solves balance
equations, and certifies the rounded label. No legal threshold is inferred.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import itertools
import random
import re
import string

import sympy as s
from pint import UnitRegistry

from .bank_corpus import max_similarity
from .bank_engineering import format_choice, parse_choice, too_close
from .theory_bank import (_fingerprint, _format_learner_five, PAST_THRESHOLD, PEER_THRESHOLD, STAGES)
from .theory_full_exam import _group

U = UnitRegistry()
R = s.Rational

@dataclass(frozen=True)
class Scene:
    display: str
    fields: tuple
    questions: tuple
    variant: str

# key, displayed sample values, actual SI-compatible physical unit
def F(key, values, unit): return key, tuple(values), unit

SCENES = {
"b_ground": Scene("2026年4月1日基準の電技解釈による。高圧と低圧を結ぶ変圧器で、高低圧混触により低圧側の対地電圧が150 Vを超えると高圧側を自動的に {t} 秒で遮断する。高圧側の実測一線地絡電流は {i} A であり、他の条項による代替の施設方法は用いない。",(F("t",["0.8","1","1.5","2","2.2"],"s"),F("i",[10,12,20],"A")),(("第17条の表17-1によるB種接地抵抗の上限を求めよ。","z_ohm"),),"B種接地の条件区分"),
"dielectric": Scene("2026年4月1日基準の電技解釈を用いる。交流高圧架空電路の最大使用電圧は {u} V である。第13条各号・第16条の対象外で、電車線でなく、特例もない。",(F("u",[3300,6600,6900,7000],"V"),),(("第15条第一号により、電路と大地の間に連続10分間加える交流試験電圧を求めよ。","vout"),),"高圧電路の交流耐電圧"),
"demand": Scene("設備容量 {cap} kW の需要家で、同じ月の最大需要電力は {peak} kW であった。", (F("cap",[500,600],"kW"),F("peak",[240,270],"kW")), (("需要率を小数で表した値はどれか。","pf"),),"需要率"),
"diversity": Scene("二つの需要家の最大需要は個別には {a} kW と {b} kW、合成した負荷曲線の最大値は {peak} kW である。", (F("a",[140,160],"kW"),F("b",[80,100],"kW"),F("peak",[185,190],"kW")), (("この二者の不等率はいくらか。","pf"),),"不等率"),
"load": Scene("一日の積算電力量は {e} kWh、同じ日の最大需要電力は {p} kW であった。", (F("e",[7200,8400],"kWh"),F("p",[550,650],"kW")), (("この日の負荷率を小数で示したものはどれか。","pf"),),"日負荷率"),
"meter": Scene("電力量計に {pulse} パルス/kWh と記されている。一定負荷を {t} 分間測ったところ {n} パルスを数えた。変成器倍率は1とする。", (F("pulse",[400,500],"1/kWh"),F("t",[10,15],"minute"),F("n",[1200,1800],"dimensionless")), (("負荷の有効電力に最も近い値はどれか。","p_w"),),"電力量計"),
"bank_voltage": Scene("一定周波数で、静電容量を変えずに進相コンデンサの端子電圧を {before} V から {after} V に下げた。変更前の供給無効電力の大きさは {q} kvar である。", (F("before",[240,250],"V"),F("after",[180,190],"V"),F("q",[30,40],"kVA")), (("変更後の供給無効電力の大きさを求めよ。","q_var"),),"コンデンサ容量"),
"sag": Scene("同じ高さの支持点間に電線を張る。径間 {span} m、水平張力 {t} kN、水平長さ当たりの一様な鉛直荷重 {w} N/m とし、風荷重を無視した放物線近似を用いる。", (F("span",[100,120],"m"),F("t",[8,10],"kN"),F("w",[8,10],"N/m")), (("径間中央のたるみはいくらか。","length_m"),),"電線たるみ"),
"capacity": Scene("効率 {eff} %、遅れ力率 {pf} の三相電動機が軸出力 {p} kW で連続運転している。", (F("eff",[88,91],"dimensionless"),F("pf",["0.72","0.78"],"dimensionless"),F("p",[55,75],"kW")), (("電源に必要な皮相電力を求めよ。","s_va"),),"受電容量"),
"peak_shift": Scene("蓄電池を設ける前の受電電力は、ピークの {t} 時間を通して {peak} kW である。この間、満充電の電池の使用可能な蓄積エネルギー {e} kWh を使い切り、一定出力で放電する。蓄電池から交流側までの効率を {eff} % とし、他の供給はない。", (F("t",[3,4],"h"),F("peak",[180,200],"kW"),F("e",[180,240],"kWh"),F("eff",[80,85],"dimensionless")), (("放電中の系統からの受電電力はどれか。","p_w"),),"蓄電池ピーク削減"),
"bank_size": Scene("有効電力 {p} kW、遅れ力率 {pf} の一定負荷に、損失を無視できる進相コンデンサを並列に取り付ける。", (F("p",[120,150],"kW"),F("pf",["0.6","0.8"],"dimensionless")), (("受電点の力率を1とするのに必要なコンデンサの無効電力の大きさはいくらか。","q_var"),),"力率改善量"),
"distribution": Scene("直流二線式の往復線路で、片道の導体抵抗は {r} Ω、送電端電圧は {v} V、負荷電流は {i} A である。両線の導体抵抗は等しく、漏れ電流はない。", (F("r",["0.35","0.45"],"ohm"),F("v",[240,260],"V"),F("i",[35,40],"A")), (("往復線路全体での電圧降下はどれか。","vout"),("送電端と受電端の電圧差を考慮し、受電端で負荷が消費する電力を求めよ。","p_w")),"電圧降下と受電電力"),
"coincidence": Scene("受電設備の二つの負荷群は、単独最大がそれぞれ {a} kW と {b} kW である。両群の不等率は {d}、受電契約の上限は {cap} kW である。", (F("a",[145,165],"kW"),F("b",[110,125],"kW"),F("d",["1.25","1.35"],"dimensionless"),F("cap",[290,310],"kW")), (("二群を合わせた最大需要電力はいくらか。","p_w"),("既存二群のピークと同時に一定の新負荷が加わる。契約上限まで追加できる有効電力はどれか。","p_w")),"最大需要と増設余力"),
"compensation": Scene("一定負荷の受電点で有効電力 {p} kW、遅れ無効電力 {q} kvar を測定した。同じ点に {c} kvar の進相コンデンサを投入する。端子電圧は変わらず、損失は無視できる。", (F("p",[160,180],"kW"),F("q",[140,155],"kVA"),F("c",[60,75],"kVA")), (("投入後も系統から供給する遅れ無効電力の大きさを求めよ。","q_var"),("補償後に受電設備が負担する皮相電力はどれか。","s_va")),"補償と受電容量"),
"transformer": Scene("変圧器の鉄損は {fe} W、定格電流時の銅損は {cu} W である。定格と同じ電圧・周波数で電流を定格の {k} % とし、有効出力は {out} kW である。巻線抵抗を一定とし、他の損失を無視する。", (F("fe",[420,500],"W"),F("cu",[1200,1650],"W"),F("k",[55,65],"dimensionless"),F("out",[40,55],"kW")), (("この運転点における銅損はどれか。","p_w"),("このとき入力電力のうち負荷へ供給される割合、すなわち変圧器効率を小数で選べ。","pf")),"銅損と効率"),
}

# Each quantity retains dimensions up to the final SI conversion.
OUT = {"pf":"dimensionless","p_w":"W","q_var":"VA","s_va":"VA","length_m":"m","vout":"V","z_ohm":"ohm"}
def _govern(k, j, v, hour=U.hour, volt=U.volt):
    # Pint calculation with exact SymPy rational magnitudes.
    if k=="b_ground":
        sec=v["t"].to("s").magnitude if hasattr(v["t"],"to") else v["t"]
        return (600 if sec<=1 else 300 if sec<=2 else 150)*volt/v["i"]
    if k=="dielectric":return 3*v["u"]/2
    if k=="demand": return v["peak"]/v["cap"]
    if k=="diversity": return (v["a"]+v["b"])/v["peak"]
    if k=="load": return v["e"]/(24*hour*v["p"])
    if k=="meter": return v["n"]/v["pulse"]/v["t"]
    if k=="bank_voltage": return v["q"]*(v["after"]/v["before"])**2
    if k=="sag": return v["w"]*v["span"]**2/(8*v["t"])
    if k=="capacity":return v["p"]/(v["eff"]/100*v["pf"])
    if k=="peak_shift":return v["peak"]-v["e"]*(v["eff"]/100)/v["t"]
    if k=="bank_size":return v["p"]*(1/v["pf"]**2-1)**s.Rational(1,2)
    if k=="distribution":
        drop=2*v["r"]*v["i"]
        return drop if not j else (v["v"]-drop)*v["i"]
    if k=="coincidence":
        mx=(v["a"]+v["b"])/v["d"]
        return mx if not j else v["cap"]-mx
    if k=="compensation":
        q=v["q"]-v["c"]
        return q if not j else (v["p"]**2+q**2)**R(1,2)
    if k=="transformer":
        loss=v["cu"]*(v["k"]/100)**2
        return loss if not j else v["out"]/(v["out"]+loss+v["fe"])
    raise ValueError("unsupported quantity")

# Derivations and alternatives use displayed numbers only (not author values or key).
# Return only dimension-normalized results, all energy/power units converted to SI.
def _relations(k,j,x):
    if k=="b_ground":
        t,i=x; coeff=150
        if 1<t<=2: coeff=300
        elif 0<t<=1: coeff=600
        z=R(coeff)/i
        return z,[(R(c)/i,"遮断時間に対応しない係数を用いた") for c in (150,300,600) if c!=coeff]+[(i*coeff,"一線地絡電流を掛けた"),(R(coeff),"地絡電流で割らなかった"),(i/coeff,"分子と分母を逆転した")],"実測一線地絡電流を用いる。混触時の自動遮断時間から表17-1の係数を選び、電流で割る。"
    if k=="dielectric":
        u,=x
        if not 600<u<=7000:raise ValueError("out of verified AC high-voltage row")
        return u+u/2,[(u,"最大使用電圧をそのまま選んだ"),(2*u,"交流とケーブルの直流代替試験を混同"),(3*u,"ケーブルの代替直流試験倍率を重ねた"),(5*u/4,"別電圧区分の係数を適用した"),(R(23,25)*u,"特定の中性点接地方式の係数を適用した")],"対象は最大使用電圧7000 V以下の交流高圧電路である。15-1表の交流試験電圧は最大使用電圧の1.5倍。"
    if k=="demand":
        a,b=x; return b/a,[(a/b,"最大需要と設備容量を逆にした"),(1-b/a,"未使用分の割合を選んだ"),(b/(a+b),"設備容量に最大需要を加算した"),((a-b)/b,"余裕を実需要基準で評価した"), (b/(2*a),"二重に容量を計上した")],"最大需要電力を設備容量で割る。"
    if k=="diversity":
        a,b,c=x; return a/c+b/c,[(c/(a+b),"同時率を答えた"),(a/c,"一方の最大需要だけを使った"),(b/c,"もう一方の最大需要だけを使った"),(c/a,"合成最大を大きい側の単独最大で割った"),((a+b)/(2*c),"二群の平均を使った")],"個別最大の合計と合成最大の比を取る。"
    if k=="load":
        e,p=x; return (e/p)/24,[(e/p,"日間の時間数で割らなかった"),(24*p/e,"平均と最大の比を逆にした"),(1-e/(24*p),"最大との差の割合を答えた"),(e/(12*p),"一日を12時間として計算した"),(e/(48*p),"集計期間を二日とした")],"電力量を24時間で割り、平均電力を求めてから最大需要で割る。"
    if k=="meter":
        f,t,n=x; return 60000*n/(f*t),[(1000*n/f,"電力量の数値をそのまま電力とした"),(1000*n/f/t,"分を時間に換算しなかった"),(1000*n/f*t/60,"時間を掛けた"),(1000*f/n*60/t,"パルス定数を逆に用いた"),(1000*f/n*t/60,"積算値と時間をともに逆にした")],"パルス数を定数で割るとkWhになる。これを測定時間（h）で割る。"
    if k=="bank_voltage":
        v,u,q=x; return 1000*q*(u/v)**2,[(1000*q*u/v,"無効電力を電圧に比例させた"),(1000*q,"容量が一定なので無効電力も一定とした"),(1000*q*v/u,"電圧の比を逆にした"),(1000*q*(v/u)**2,"二乗の電圧比を逆にした"),(1000*q*(1-u/v),"低下率をそのまま用いた")],"同一周波数・容量では Q=ωCV²。電圧比の二乗で変化する。"
    if k=="sag":
        l,t,w=x
        if w*l/(8*1000*t)>R(1,20): raise ValueError("HOLD: large-deflection approximation")
        # y''=w/H on [0,L], y(0)=y(L)=0: integrate once on a half-span.
        z=(w/(t*1000))*(l/2)**2/2
        return z,[(2*z,"半径間の三角形の面積を長方形にした"),(4*z,"中央までの距離に全径間を用いた"),(z/2,"両支持点で再度二分した"),(z/4,"径間をもう一度半分にした"),(z*1000,"kNをNに換算しなかった")],"中央からの傾きが距離に比例する。半径間にわたる傾きの積分は wL²/(8H) となる。"
    if k=="capacity":
        e,f,p=x; p*=1000; return (100*p/f)/e,[(p/f,"機械損失を無視した"),(100*p/e,"皮相電力でなく入力有効電力を選んだ"),(p*f,"力率の適用方向が逆"),(p*e/100,"効率を掛けて入力を小さくした"),(100*p*f/e,"電気入力に力率を掛けた")],"軸出力から効率で割り電気入力を求め、力率で割って皮相電力を得る。"
    if k=="peak_shift":
        t,p,e,n=x; return 1000*(p*t-e*n/100)/t,[(1000*(p-e/t),"変換損を無視した"),(1000*(p-e/t/(n/100)),"変換効率を逆に掛けた"),(1000*e*n/(100*t),"放電出力だけを答えた"),(1000*(p+e*n/(100*t)),"放電分を受電に加えた"),(p*1000,"放電による削減を無視した")],"交流側へ渡るエネルギーを放電時間で割り、その出力を元の受電電力から引く。"
    if k=="bank_size":
        p,f=x;p*=1000; z=s.sqrt((p/f)**2-p**2);return z,[(p/f,"皮相電力の全量を答えた"),(p*(1-f),"力率の不足分を有効電力に掛けた"),(p/f-p,"三平方でなく単純差を取った"),(p*f,"力率を掛けた"),(p,"有効電力を補償量とした")],"力率を1にするには遅れ無効電力の全量を相殺する。S=P/力率より Q=√(S²−P²)。"
    if k=="distribution":
        r,v,i=x;p_loss=2*r*i**2
        if v*i<=p_loss: raise ValueError("nonpositive receiving power")
        if not j: return p_loss/i,[(r*i,"片道分のみ"),(4*r*i,"往復を二重算入"),(v-2*r*i,"受電端電圧と混同"),(v-r*i,"片道降下後の電圧を選んだ"),(v,"送電端電圧と混同")],"両導体の抵抗を加え、電流を掛けてループ全体の降下を求める。"
        return v*i-p_loss,[(v*i,"線路損失を無視した"),(p_loss,"損失を負荷電力とした"),(v*i-r*i**2,"片側の損失しか引いていない"),(v*i+p_loss,"損失を加えた"),(v*i-2*p_loss,"両線の損失を二重に引いた")],"受電端電圧は送電端電圧から往復の降下を引いた値。これに電流を掛ける。"
    if k=="coincidence":
        a,b,d,c=x;a*=1000;b*=1000;c*=1000;m=a/d+b/d
        if not max(a,b)<=m<=a+b or m>=c:raise ValueError("unphysical combined demand")
        if not j:return m,[(a+b,"全負荷が同時に最大と仮定"),((a+b)*d,"不等率を掛けた"),(a,"大きい側だけを採用"),(b,"小さい側だけを採用"),((a+b)/2,"個別最大の平均を採用")],"個別最大の合計を不等率で割って同時最大需要を得る。"
        return c-m,[(c-a,"一方の需要だけを差し引いた"),(c-b,"他方だけを差し引いた"),(c-(a+b),"最大発生時刻の違いを無視"),(m,"追加余力でなく同時最大"),(c,"既存需要を差し引かなかった")],"契約上限から既存二群の同時最大を引く。"
    if k=="compensation":
        p,q,c=x;p*=1000;q*=1000;c*=1000
        if q<=c:raise ValueError("lagging premise no longer holds")
        if not j:return q-c,[(q+c,"進相分を加算"),(q,"投入前を採用"),(c,"投入容量だけを答えた"),(p,"有効と無効を混同"),(s.sqrt(q*q-c*c),"反対向きの無効成分を直交成分とした")],"進相無効電力は遅れ無効電力を同じ軸上で相殺する。"
        return abs(p+s.I*(q-c)),[(p+q-c,"有効・無効を算術加算"),(abs(p+s.I*q),"補償前の皮相電力"),(q-c,"残留無効電力のみ"),(p,"補償後の残留無効電力を無視"),(abs(p+s.I*(q+c)),"進相分を遅れとして加算")],"有効電力は変わらない。補償後の直交する有効・無効成分から皮相電力を求める。"
    if k=="transformer":
        fe,cu,k100,p=x; p*=1000;k=k100/100
        if not j:return cu/(1/k)**2,[(cu*k,"電流に比例させた"),(cu,"定格時のまま"),(fe,"鉄損と混同"),((fe+cu)*k*k,"鉄損まで二乗で変化させた"),(cu/k**2,"負荷率を逆にした")],"銅損は巻線電流の二乗に比例するので、定格銅損に電流比の二乗を掛ける。"
        z=1/(1+fe/p+cu*k**2/p)
        return z,[(1-z,"損失率を効率とした"),(p/(p+cu+fe),"定格銅損で得た効率"),(1/z,"入出力比を逆にした"),(k,"電流比を効率とした"),((cu*k*k)/(fe+cu*k*k),"銅損の構成割合を効率とした"),(fe/(fe+cu*k*k),"鉄損の構成割合を効率とした")],"運転点の銅損と鉄損を出力に加えると入力。効率は出力をその入力で割る。"
    raise ValueError("no blind route")

def _read(stem):
    # Closed grammar: missing givens, extra clauses or changed units/signs never default.
    for k,sc in SCENES.items():
        pat="".join(re.escape(txt)+(r"([1-9][0-9]{0,5}(?:\.[0-9]{1,4})?|0\.[0-9]{1,4})" if key else "") for txt,key,_,_ in string.Formatter().parse(sc.display))
        for j,(q,tg) in enumerate(sc.questions):
            m=re.fullmatch(pat+"\n"+re.escape(q),stem)
            if m:
                x=tuple(map(R,m.groups()))
                if min(x)<=0:raise ValueError("nonpositive given")
                for i,(key,_,unit) in enumerate(sc.fields):
                    if (key=="pf" and x[i]>1) or (key in {"eff","k"} and x[i]>100):raise ValueError("invalid efficiency/factor")
                if k=="demand" and x[1]>x[0]:raise ValueError("demand exceeds installation")
                if k=="diversity" and not max(x[:2])<=x[2]<=sum(x[:2]):raise ValueError("invalid combined peak")
                if k=="load" and x[0]>24*x[1]:raise ValueError("day average exceeds maximum")
                if k=="bank_voltage" and x[1]>=x[0]:raise ValueError("voltage not reduced")
                if k=="peak_shift" and x[2]*x[3]/100>=x[1]*x[0]:raise ValueError("nonpositive import")
                return k,j,tg,x
    raise ValueError("HOLD: unsupported or inconsistent learner statement")

def _alternative(k,j,x):
    z,d,why=_relations(k,j,x)
    return s.simplify(z), [(reason,s.simplify(a)) for a,reason in d], why

def solve_blind(view):
    if set(view)!={"stem","choices"}:raise ValueError("unexpected blind fields")
    k,j,t,x=_read(view["stem"])
    answer,d,_=_alternative(k,j,x)
    rows=view["choices"]
    if not isinstance(rows,list) or len(rows)!=5 or any(set(c)!={"id","text"} for c in rows):raise ValueError("invalid five")
    ids=[c["id"] for c in rows];labels=[c["text"] for c in rows]
    if len(set(ids))!=5 or any(not isinstance(i,str) or not i for i in ids):raise ValueError("duplicate option ID")
    if any(too_close(a,b,t) for a,b in itertools.combinations(labels,2)):raise ValueError("near option collision")
    expected=parse_choice(format_choice(answer,t),t)
    hits=[c["id"] for c in rows if parse_choice(c["text"],t)==expected]
    if len(hits)!=1:raise ValueError("no unique learner choice")
    return hits[0]

def _author(k,j,sc,raw,t):
    v={key:U.Quantity(R(raw[key]),unit) for key,_,unit in sc.fields}
    val=_govern(k,j,v).to(OUT[t]).magnitude
    # Pint has exact dimensions but float conversion factors depending on its version:
    # recompute in SI via prefix powers, never mystically infer rationals from floats.
    canonical={"kW":(1000,"W"),"kVA":(1000,"VA"),"kN":(1000,"N"),
               "kWh":(3600000,"joule"),"1/kWh":(R(1,3600000),"1/joule"),
               "h":(3600,"second"),"minute":(60,"second")}
    vv={}
    for key,_,unit in sc.fields:
        factor,_=canonical.get(unit,(1,unit))
        vv[key]=R(raw[key])*factor
    exact=_govern(k,j,vv,hour=3600,volt=1)
    if isinstance(exact,s.Expr) and exact.has(s.Float):
        raise ValueError("HOLD: inexact conversion")
    if abs(float(val)-float(exact))>1e-11*max(1.,abs(float(exact))):
        raise ValueError("HOLD: unit conversion mismatch")
    return s.simplify(exact)

def _dep(k,x,a):
    if k=="distribution":return (x[1]-a)*x[2]
    if k=="coincidence":return x[3]*1000-a
    if k=="compensation":return s.sqrt((1000*x[0])**2+a**2)
    if k=="transformer":return 1000*x[3]/(1000*x[3]+x[0]+a)
    raise ValueError("missing dependency")

def _num(a):
    from .practical_working import number
    return number(a)

def _working(k,j,x):
    a,*tail=map(_num,x)
    b,c,d=(tail+["","",""])[:3]
    if k=="b_ground":
        coeff=600 if x[0]<=1 else 300 if x[0]<=2 else 150
        return f"遮断時間 {a} s では係数は {coeff}。上限は {coeff} / {b} Ω。"
    if k=="dielectric":return f"交流の試験では {a} V × 1.5。ケーブルの代替直流試験電圧ではない。"
    if k=="demand":return f"需要率 = {b} kW / {a} kW。分子は同じ期間に実際に記録した最大値。"
    if k=="diversity":return f"個別の最大需要の合計は {a} + {b} = {_num(x[0]+x[1])} kW。これを {c} kW で割る。"
    if k=="load":return f"日平均は {a} kWh / 24 h = {_num(x[0]/24)} kW。これを {b} kW で割る。"
    if k=="meter":return f"測定電力量は {c} / {a} = {_num(x[2]/x[0])} kWh、測定時間は {b}/60 h。"
    if k=="bank_voltage":return f"変更後 Q = {c} × ({b}/{a})² kvar。"
    if k=="sag":return f"水平張力を {b} × 1000 N として、たるみは {c} × {a}² / (8 × {b} × 1000) m。"
    if k=="capacity":return f"電気入力は {c}/({a}/100) kW。皮相電力はさらに力率 {b} で割る。"
    if k=="peak_shift":return f"設備から供給する平均電力は {c} × ({d}/100) / {a} kW。これを {b} kW から差し引く。"
    if k=="bank_size":return f"補償前 S = {a}/{b} kVA。補償量は √[({a}/{b})² − {a}²] kvar。"
    if k=="distribution":
        return f"線路電圧降下は 2 × {a} Ω × {c} A。" if j==0 else f"負荷電力は ({b} − 2 × {a} × {c}) V × {c} A。"
    if k=="coincidence":
        return f"合成最大は ({a} + {b}) / {c} kW。" if j==0 else f"余力は {d} − ({a} + {b}) / {c} kW。中間値は丸めない。"
    if k=="compensation":
        return f"残留無効電力は {b} − {c} kvar。" if j==0 else f"受電容量は √[{a}² + ({b} − {c})²] kVA。"
    if k=="transformer":
        return f"負荷時銅損は {b} × ({c}/100)² W。" if j==0 else f"鉄損と定格銅損を kW にそろえる。効率 = {d} ÷ [{d} + {_num(x[0]/1000)} + {_num(x[1]/1000)} × ({c}/100)²]。"
    raise ValueError("no worked step")

def _one(k,sc,seed,corpus):
    rng=random.Random(_fingerprint(["facility/v1",k,seed]))
    raw={n:str(rng.choice(values)) for n,values,_ in sc.fields}
    common=sc.display.format(**raw)
    parts=[];exacts=[]
    for j,(q,t) in enumerate(sc.questions):
        stem=common+"\n"+q
        rk,rj,rt,x=_read(stem)
        a=_author(k,j,sc,raw,t)
        ref,mutants,why=_alternative(rk,rj,x)
        if rt!=t or s.simplify(ref-a)!=0:raise ValueError("separate physical solver mismatch")
        rows,idx,reasons,removed=_format_learner_five(a,mutants,rng,t)
        rid="facility-"+_fingerprint([stem,seed])[:20]
        p=dict(id=rid,kind="facility_"+k,domain="facility_management",skill=sc.variant,
               params=raw.copy(),target=k+"_"+str(j),quantity=t,stem=stem,choices=rows,answer_index=idx,
               answer_id=rows[idx]["id"],distractor_reasons=reasons,removed_distractors=removed,
               exact_answer=str(a),steps=[why,_working(k,j,x),"有効数字3桁で "+format_choice(a,t)+"。"],
               svg="",status="candidate",gates_passed=True,case_fingerprint=_fingerprint([k,raw,q]))
        if solve_blind({"stem":stem,"choices":rows})!=p["answer_id"]:raise ValueError("blind disagrees")
        past=max_similarity(stem,corpus)
        if past>=PAST_THRESHOLD:raise ValueError("past text similarity threshold")
        p.update(past_score=past,peer_score=0.,gates=dict(zip(STAGES,("dimension_and_exact_match","five_separated_3sf","below_threshold","pending_cross_pool","exactly_one_displayed_choice","no_diagram_required"))))
        parts.append(p);exacts.append(a)
    g=_group("B" if len(parts)==2 else "A",parts)
    if len(parts)==2:
        if s.simplify(_dep(k,x,exacts[0])-exacts[1])!=0:raise ValueError("shared case dependency")
        g["dependency"]={"from":"a","to":"b","basis":"exact_unrounded","verified":True}
    return g

# The pinned documentation is never redistributed. The local bytes are checked against
# the independently inspected official publication, not merely a provider name/ID.
METI_DATE="2026-04-01"
METI_SHA="a470841001c4d01e8d7dd31f9ba5a661f987b701c4d505d4891a254af30d14aa"
METI_URL="https://www.meti.go.jp/policy/safety_security/industrial_safety/law/files/dengikaishaku.pdf"
SCOPED={"b_ground":("17-1",32),"dielectric":("15-1",25)}

def statutory_row(stem):
    """Apply the bounded law decision table to *visible* conditions, including endpoints."""
    from .rules import DecisionTable, evaluate_decision_table
    k,_,_,x=_read(stem)
    if k not in SCOPED:raise ValueError("HOLD: outside the scoped legal profiles")
    if k=="dielectric":
        # Matching _read's full, closed grammar has verified the AC overhead profile
        # and the exclusions (including Art.13,16 and non-traction).
        if not x[0].is_Integer:raise ValueError("HOLD: whole-volt profile only")
        facts={"maximum_v":int(x[0]),"equipment":"ac_overhead_scope_checked"}
        specs=[("hv_ac",(("equipment","eq","ac_overhead_scope_checked"),("maximum_v","gt",600),("maximum_v","lte",7000)))]
    else:
        milliseconds=x[0]*1000
        if not milliseconds.is_Integer:raise ValueError("HOLD: finer than millisecond timing")
        # Closed wording specifies measured positive Ig and operation on >150 V
        # mixed contact in an HV/LV transformer. Never extend to all faults.
        facts={"ms":int(milliseconds),"equipment":"hv_lv_measured_ig_mixed_contact"}
        equip=("equipment","eq","hv_lv_measured_ig_mixed_contact")
        specs=[("fast",(equip,("ms","gt",0),("ms","lte",1000))),
               ("intermediate",(equip,("ms","gt",1000),("ms","lte",2000))),
               ("base",(equip,("ms","gt",2000)))]
    dt=DecisionTable.model_validate({"schema_version":"denken3-decision-table/1","subject":"law",
       "rules":[{"id":name,"decision":"candidate","source_ref":"METI 20251104保局第2号 表"+SCOPED[k][0],
                 "conditions":[{"field":f,"op":op,"value":v} for f,op,v in cs]} for name,cs in specs]})
    match=evaluate_decision_table(dt,facts)
    if match.decision!="candidate" or len(match.rule_ids)!=1:raise ValueError("HOLD: statutory row not uniquely determined")
    return match.rule_ids[0]

def scope_gate(k,path,cutoff):
    from .rules import DecisionTable,evaluate_decision_table
    table,page=SCOPED[k]
    if not path or not Path(path).is_file():raise ValueError("HOLD: primary-source PDF unavailable")
    fp=Path(path)
    if fp.stat().st_size>16*1024*1024:raise ValueError("HOLD: unexpected primary size")
    dig=hashlib.sha256(fp.read_bytes()).hexdigest()
    # Structural eligibility of the row is established from the exact visible
    # stem by _read, separately from this source reference and date check.
    gate=DecisionTable.model_validate({"schema_version":"denken3-decision-table/1","subject":"law",
        "rules":[{"id":"applicable_source","decision":"candidate",
        "source_ref":"METI 20251104保局第2号 table "+table,
        "conditions":[{"field":"digest","op":"eq","value":METI_SHA},
                      {"field":"cutoff","op":"eq","value":METI_DATE}]}]})
    r=evaluate_decision_table(gate,{"digest":dig,"cutoff":cutoff})
    if r.decision!="candidate":raise ValueError("HOLD: primary bytes/date unverified")
    return {"url":METI_URL,"pdf_page":page,"table":table,"amendment":"20251104保局第2号",
            "effective":"2025-11-20","exam_cutoff":cutoff,"sha256":dig,"decision":r.decision}

def candidates(seed,corpus,*,meti_pdf=None,cutoff=METI_DATE):
    if not isinstance(corpus,tuple) or len(corpus)!=310:raise ValueError("law requires a 310-occurrence corpus")
    groups=[];holds=[]
    for k,scene in SCENES.items():
        try:
            pin=scope_gate(k,meti_pdf or os.environ.get("V25_METI_PDF"),cutoff) if k in SCOPED else None
        except (ValueError,OSError) as e:
            holds.append({"kind":"facility_"+k,"reason":str(e)});continue
        for try_no in range(8):
            try:
                g=_one(k,scene,(seed,try_no),corpus)
                for p in g["parts"]:
                    refs=tuple(prev["stem"] for old in groups for prev in old["parts"])
                    score=max_similarity(p["stem"],refs) if refs else 0.
                    if score>=PEER_THRESHOLD:raise ValueError("HOLD: cross-case similarity threshold")
                    p["peer_score"]=score;p["gates"]["peer_similarity"]="below_threshold"
                    if pin:p["legal_evidence"]={**pin,"matched_row":statutory_row(p["stem"])}
                if len(g["parts"])==2:
                    a,b=g["parts"]
                    # Shared B stems are intentional. Check the two prompts separately.
                    intra=max_similarity(a["stem"].split("\n",1)[1],(b["stem"].split("\n",1)[1],))
                    if intra>=PEER_THRESHOLD:raise ValueError("HOLD: duplicate B prompt")
                    for p in g["parts"]:p["peer_score"]=max(intra,p["peer_score"])
                groups.append(g);break
            except (ArithmeticError,TypeError,ValueError) as e: reason=str(e)
        else:holds.append({"kind":"facility_"+k,"reason":reason})
    return groups,holds
