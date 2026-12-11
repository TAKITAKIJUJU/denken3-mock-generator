"""Original electrical power candidates. All families remain under review."""

import argparse
from datetime import date
from fractions import Fraction as F
import json
import os
from pathlib import Path

from .exam_session import POWER
from .knowledge.logic import Signature
from .knowledge.models import Atom, CatalogRef, Citation, Evidence, Period, Ref
from .knowledge.workflow import Registry
from .subject_candidates import KnowledgeFamily, NumericFamily, Target, prepare
from .theory.figures import Branch, Canvas, network

TOPICS = {
    "hydro": "水力発電", "steam": "汽力発電", "nuclear": "原子力発電", "renewables": "新エネルギー",
    "substation": "変電設備", "transmission": "送電", "underground": "地中送電", "distribution": "配電",
    "materials": "電気材料",
}


def target(name, unit, question, explanation, errors):
    return Target(name, unit, question + "として最も近いものはどれか。", explanation, errors)


def _ratio(reason, n, d=1):
    return reason, lambda p, value: value * F(n, d)


def _loss_figure(params):
    drawing = Canvas(height=118)
    nodes = {"source": (28, 64), "load": (330, 64)}
    network(drawing, nodes, [Branch("source", "load", "resistor", f"各線 {params['r']} Ω", label_at=(138, 37))],
            terminals=("source", "load"))
    drawing.text(14, 94, "送電端")
    drawing.text(279, 94, "受電端")
    drawing.text(75, 104, "平衡三相の1線分を表示")
    return drawing.svg()


def _transformer_figure(params):
    drawing = Canvas(height=115)
    nodes = {"p": (22, 61), "a": (125, 61), "b": (225, 61), "q": (336, 61)}
    network(drawing, nodes, [Branch("p", "a"), Branch("a", "b", "resistor", "直列等価抵抗", label_at=(138, 33)),
                             Branch("b", "q")], terminals=("p", "q"))
    drawing.text(13, 91, "無負荷起電力")
    drawing.text(260, 91, "負荷端子電圧")
    return drawing.svg()


def _hydro_output(*, q, h, loss, eta):
    energy_per_cubic_metre = 9800 * h - 9800 * loss
    return (F(energy_per_cubic_metre * q, 100) * eta,)


def _combined_heat(*, p, e):
    fuel = F(p * 100, e)
    return (fuel,)


def _cooling_heat(*, p, e):
    rejected = F((100 - e) * p, e)
    return (p + rejected,)


def _weighted(*, a, b, total):
    return (F(total * (100 - b), a - b),)


def _weighted_independent(*, a, b, total):
    initial = F(total * b, 100)
    improvement = total - initial
    return (improvement / F(a - b, 100),)


def _storage(*, p, eta, back):
    hydraulic = F(p * eta, 100)
    return hydraulic, hydraulic * F(back, 100)


def _storage_independent(*, p, eta, back):
    pump_loss = F(p * (100 - eta), 100)
    available = p - pump_loss
    return available, available - F(available * (100 - back), 100)


def _transformer(*, p, i, u):
    resistance = F(p, i*i)
    return resistance, u - i * resistance


def _transformer_independent(*, p, i, u):
    drop = F(p, i)
    terminal = u - drop
    return F(u - terminal, i), terminal


def _substation(*, p, q, k):
    compensator = q - F(p * k, 100)
    return compensator, q - compensator/2


def _substation_independent(*, p, q, k):
    remaining = F(k, 100) * p
    return q - remaining, (q + remaining)/2


NUMERIC_FAMILIES = {
    "hydro-net-head": NumericFamily("hydro", "損失水頭を区別した定常出力",
        "定常運転する水力設備の流量は {q} m³/s、総落差は {h} m、水路損失水頭は {loss} m、"
        "水車と発電機の合成効率は {eta} %である。水の密度を 1000 kg/m³、重力加速度を 9.8 m/s²とする。",
        {"q": (2, 3, 4), "h": (75, 85, 100), "loss": (5, 8, 12), "eta": (80, 85, 90)},
        (target("output", "W", "電気出力", "水路損失を総落差から引いて得た有効落差に流量と水の単位体積当たりの重量を掛け、合成効率を一度だけ適用する。", (
            ("水路損失水頭を無視した値。", lambda p, x: x*p["h"]/(p["h"]-p["loss"])),
            ("機器の損失を無視した値。", lambda p, x: x*100/p["eta"]),
            ("合成された効率を重複して掛けた値。", lambda p, x: x*p["eta"]/100),
            ("損失水頭を有効落差として使った値。", lambda p, x: x*p["loss"]/(p["h"]-p["loss"])),
        )),), lambda q,h,loss,eta: (F(98*q*(h-loss)*eta),), _hydro_output),
    "steam-fuel-input": NumericFamily("steam", "燃料投入熱量の逆算",
        "汽力発電設備の発電端電力は {p} Wである。燃料の低位発熱量基準の発電端熱効率は {e} %で、"
        "発電端からの所内電力控除は考えない。定常状態とする。",
        {"p": (120000, 150000, 180000), "e": (36, 40, 45)},
        (target("fuel", "W", "単位時間あたりの燃料投入熱量", "発電端熱効率は電気出力を燃料投入熱量で割った値。投入熱量について解く。", (
            ("効率を出力に掛けた値。", lambda p,x: F(p["p"]*p["e"],100)),
            ("失われる熱量だけを求めた値。", lambda p,x: x-p["p"]),
            ("効率の代わりに損失側の割合で割った値。", lambda p,x:F(p["p"]*100,100-p["e"])),
            ("発電端電力を投入熱量と同一視した値。", lambda p,x:p["p"]),
        )),), _combined_heat, _cooling_heat),
    "transmission-phase-loss": NumericFamily("transmission", "線路片道抵抗と相数の判定",
        "図は平衡三相3線式送電線の1線分である。送電端と受電端の間の片道抵抗が各線 {r} Ω、"
        "線電流の実効値が {i} Aである。線路の電力損失は抵抗によるものだけとする。",
        {"r": (2, 3, 4), "i": (20, 30, 40, 60)},
        (target("loss", "W", "線路全体の電力損失", "各線に同じ実効電流が流れる。各導体の熱損失を計算して3線分を合計する。", (
            _ratio("往復2線の回路として数えた値。", 2, 3),
            _ratio("図に示した1線分だけの値。", 1, 3),
            _ratio("各線について往復分を重複計上した値。", 2),
            _ratio("線電流を3線全体の値と誤り、各線に3分の1ずつ流れるとした値。", 1, 9),
        )),), lambda r,i: (3*r*i*i,), lambda r,i: (sum((F(r*i)*i for _ in range(3))),),
        figure=_loss_figure),
    "distribution-peak": NumericFamily("distribution", "同時使用条件と設備余力",
        "配電設備に個別最大電力 {p} Wと {q} Wの二つの負荷が接続される。"
        "系統ピーク時に前者は個別最大、後者は個別最大の {f} %となる。"
        "設備容量は力率1の有効電力換算で上限 {limit} Wとし、他の負荷を無視する。",
        {"p": (2400, 2800), "q": (1600, 2000), "f": (40, 60), "limit": (5600, 6000)},
        (target("reserve", "W", "系統ピーク時に残る設備余力", "同じ時点に使われる二負荷の電力を足し、上限から差し引く。", (
            ("二つの個別最大値が同時に出たとした値。", lambda p,x:p["limit"]-p["p"]-p["q"]),
            ("後者の負荷を完全に停止したとした値。", lambda p,x:p["limit"]-p["p"]),
            ("前者の負荷だけに比率を掛けた値。", lambda p,x:p["limit"]-p["q"]-F(p["p"]*p["f"],100)),
            ("両負荷に比率を掛けた値。", lambda p,x:p["limit"]-F((p["p"]+p["q"])*p["f"],100)),
        )),), lambda p,q,f,limit: (limit-p-F(q*f,100),),
        lambda p,q,f,limit: (F(limit-p-q)+F(q*(100-f),100),)),
    "renewable-share": NumericFamily("renewables", "二つの運転状態の発電内訳逆算",
        "再生可能電源と調整用電源で孤立系統の負荷を分担している。通常時の合計出力は {total} Wである。"
        "気象変化後、通常時に比べ再生可能電源の出力は {a} %、調整用電源は {b} %となり、合計は通常時と同じだった。"
        "他の電源と蓄電設備はなく、送配電損失は無視する。",
        {"a": (140, 160, 180), "b": (40, 55, 70), "total": (2400, 3000, 3600)},
        (target("generation", "W", "通常時の再生可能電源出力", "合計出力が一定なので、再生可能電源の増分と調整用電源の減分が等しい。通常時の分担を未知量として解く。", (
            ("減分の割合を調整用電源の変化後の割合と取り違えた値。", lambda p,x:F(p["total"]*p["b"],p["a"]-100+p["b"])),
            ("通常時の調整用電源出力を求めた値。", lambda p,x:p["total"]-x),
            ("変化後の再生可能電源出力を求めた値。", lambda p,x:x*p["a"]/100),
            ("二電源の増減率を同じと考えた値。", lambda p,x:F(p["total"],2)),
        )),), _weighted, _weighted_independent),
    "hydro-pumped-cycle": NumericFamily("hydro", "揚水と発電のエネルギー収支",
        "揚水式発電設備を同じ長さの揚水時間と発電時間で1サイクル運転する。"
        "揚水中の電気入力は {p} Wで、これを位置エネルギーに変える効率は {eta} %である。"
        "貯めた水は全量を発電に利用し、発電時の位置エネルギーから電気への効率は {back} %である。"
        "待機中の損失はない。",
        {"p": (120000, 160000, 200000), "eta": (74, 80, 85), "back": (78, 82, 90)},
        (target("stored-rate", "W", "揚水中の位置エネルギーの増加率", "揚水の電力のうち揚水効率に相当する分が位置エネルギーになる。", (
            ("入出力の向きを逆にして揚水効率で割った値。", lambda p,x:F(p["p"]*100,p["eta"])),
            ("揚水時の損失だけを取り出した値。", lambda p,x:p["p"]-x),
            ("揚水中の電気入力をそのまま使った値。", lambda p,x:p["p"]),
            ("発電側の効率まで適用した値。", lambda p,x:x*p["back"]/100),
        )), target("return", "W", "発電中の電気出力", "揚水時に得たエネルギーを同じ長さの発電時間で使うため、前小問の増加率に発電効率を掛ける。", (
            ("発電時の損失分を求めた値。", lambda p,x:p["p"]*F(p["eta"],100)-x),
            ("発電損失を無視した値。", lambda p,x:F(p["p"]*p["eta"],100)),
            ("揚水側の損失を無視した値。", lambda p,x:F(p["p"]*p["back"],100)),
            ("二つの時間を合算して平均した値。", lambda p,x:x/2),
        ))), _storage, _storage_independent, lambda a,p,eta,back: a*F(back,100)),
    "substation-transformer-resistance": NumericFamily("substation", "銅損から等価回路を同定",
        "変圧器の二次側換算等価回路を図の直列抵抗で近似する。二次電流 {i} Aのときの"
        "銅損は {p} Wである。無負荷時の二次端子電圧は {u} Vで、漏れリアクタンスと励磁電流を無視し、"
        "負荷の力率は1とする。",
        {"i": (10, 15, 20), "p": (20, 40, 60), "u": (80, 100, 120)},
        (target("resistance", "ohm", "二次側換算した等価抵抗", "直列等価抵抗に二次電流全体が流れる。銅損を電流の二乗で割って抵抗を決める。", (
            ("電流を一乗で割った値。", lambda p,x:F(p["p"],p["i"])),
            ("二つの巻線分を重複計上した値。", lambda p,x:2*x),
            ("銅損を巻線ごとに分けて片側分だけを使った値。", lambda p,x:x/2),
            ("一次側と二次側の和にさらに相数を掛けた値。", lambda p,x:3*x),
        )), target("terminal", "V", "同じ負荷電流を流したときの二次端子電圧", "力率1で抵抗性の電圧降下が起電力と同相なので、前小問の抵抗と電流の積を無負荷電圧から引く。", (
            ("負荷電流による降下を無視した値。", lambda p,x:p["u"]),
            ("銅損から求めた降下を加算した値。", lambda p,x:2*p["u"]-x),
            ("巻線分を二重に差し引いた値。", lambda p,x:2*x-p["u"]),
            ("等価抵抗の半分だけを使った値。", lambda p,x:(x+p["u"])/2),
        ))), _transformer, _transformer_independent, lambda a,p,i,u: u-i*a, _transformer_figure),
    "substation-export-limit": NumericFamily("substation", "逆潮流制限の段階的な出力抑制",
        "構内の分散電源が負荷に供給し、負荷を超える出力を変電設備から系統へ送り出している。"
        "構内負荷は {p} W、現在の系統向け出力は {q} Wである。系統への送出上限は構内負荷の {k} %に設定された。"
        "構内負荷と損失は変化しないものとする。",
        {"p": (1600, 1800), "q": (1000, 1100, 1300), "k": (10, 20, 30)},
        (target("curtailment", "W", "上限を満たすために必要な最小の出力抑制量",
                "構内発電を下げた分がそのまま送出量の減少になる。現在の送出量と許容送出量の差を求める。", (
            ("構内負荷と送出量の差を使った値。", lambda p,x:p["p"]-p["q"]),
            ("抑制量と抑制後の送出量を取り違えた値。", lambda p,x:p["q"]-x),
            ("逆潮流が完全になくなるまで出力を下げた値。", lambda p,x:p["q"]),
            ("上限比率を構内負荷の代わりに現在の送出量に適用した値。", lambda p,x:F(p["q"]*(100-p["k"]),100)),
        )), target("export", "W", "抑制量を前小問の半分にした場合の系統向け出力",
                   "前小問で求めた抑制量の半分を、現在の送出量から差し引く。", (
            ("計画どおりの抑制を実施した場合の値。", lambda p,x:2*x-p["q"]),
            ("抑制を考慮しない値。", lambda p,x:p["q"]),
            ("減らした分だけを送出量とした値。", lambda p,x:p["q"]-x),
            ("抑制の向きを逆にして計算した値。", lambda p,x:2*p["q"]-x),
        ))), _substation, _substation_independent, lambda a,p,q,k: q-a/2),
}


def _roles(topic, objective, stem, reasoning, options):
    return KnowledgeFamily(topic, objective, stem, reasoning, "effect", 0,
                           tuple((code, text, reason) for code, (text, reason) in enumerate(options)))


KNOWLEDGE_FAMILIES = {
    "steam-reheat": _roles("steam", "汽力再熱器の系統上の働き",
        "再熱式汽力発電設備の蒸気系統を点検する。高圧タービン出口と低圧側タービン入口の間にある再熱器は、"
        "ボイラの燃焼ガスから熱を受け取る。この機器の直後で期待される変化を考える。",
        "高圧側で膨張した蒸気を再び加熱して低圧側へ送る。低圧タービン終段での湿り低減にもつながる。",
        (("蒸気温度が上昇し、低圧側に再加熱蒸気が供給される。", "燃焼ガスから受けた熱を蒸気の再加熱に使う。"),
         ("蒸気が液化し、復水ポンプの入口になる。", "蒸気を凝縮するのはタービン排気側の復水器である。"),
         ("給水の溶存ガスを除き、給水ポンプへ送る。", "給水の脱気は給水系の処理である。"),
         ("蒸気圧力が上がり、高圧タービンの入口へ戻る。", "再熱器は圧縮機として働かず、再熱蒸気は低圧側へ進む。"),
         ("冷却水の温度が下がり、復水器へ戻る。", "冷却水循環系の作用を蒸気系に当てはめている。"))),
    "nuclear-moderation": _roles("nuclear", "熱中性子炉の減速材と制御材",
        "核分裂で生じた高速中性子を熱中性子として利用する原子炉を考える。"
        "燃料近傍の減速材の主な働きを選ぶ。",
        "減速材は中性子との散乱により中性子の運動エネルギーを低下させる。",
        (("散乱によって中性子の平均運動エネルギーを下げる。", "散乱のたびに運動エネルギーの一部が媒質へ移る。"),
         ("炉心に挿入して中性子を強く吸収し、出力を調整する。", "主に制御棒などの吸収材が担う。"),
         ("放射線が建屋外へ到達するのを減らす。", "主に遮蔽構造の目的である。"),
         ("二次系へ熱を移しタービンを駆動する蒸気を作る。", "間接サイクルの蒸気発生器の役割である。"),
         ("一次系の圧力を調整し冷却材の沸騰を抑える。", "加圧水型の加圧器の役割である。"))),
    "renewable-wind-pitch": _roles("renewables", "強風時の風車の出力制御",
        "可変ピッチ方式の風車が定格風速を超えたが、停止風速には達していない。"
        "定格運転を維持するためのピッチ制御の主な作用を考える。",
        "翼角調整により風から得る空力トルクを制限し、定格出力付近を保つ。",
        (("翼の角度を調整し、ロータに加わる空力トルクを抑える。", "翼角調整で流れとの関係を変え、受け取る機械出力を抑える。"),
         ("ナセルを後方へ旋回させ、翼の回転面を常に風と平行にする。", "ナセルの向きはヨー制御の対象である。"),
         ("変圧器のタップを変更して翼にかかる力を直接下げる。", "タップは電圧比を調整する。"),
         ("風速に応じて増速機の歯数を運転中に変更する。", "ピッチ機構は翼角を調整し、歯数を変更しない。"),
         ("交流出力の位相を反転し、ブレードの揚力を直接打ち消す。", "交流位相の変更は空気力を直接打ち消さない。"))),
    "substation-breaker": _roles("substation", "変電設備での事故電流遮断",
        "受電設備の保護継電器が短絡を検出し、故障区間を系統から切り離す指令を出した。"
        "受電設備内の機器とここで必要な機能の組合せを選ぶ。",
        "短絡電流の遮断には、規定の遮断容量を有し、事故電流を遮断できる遮断器を用いる。",
        (("遮断器を開き、規定の遮断容量内で事故電流を遮断する。", "保護指令を受けた遮断器が事故電流を切る。"),
         ("断路器を開き、負荷電流の遮断能力で短絡電流を切る。", "断路器は開路の隔離が主目的で、事故電流を遮断する機器ではない。"),
         ("計器用変流器で二次回路を開き、一次短絡電流を遮断する。", "変流器は測定用で、一次回路の開閉機器ではない。"),
         ("分路リアクトルを開き、地絡の有無に関係なく受電回路を隔離する。", "分路リアクトルの開放で受電主回路全体は切れない。"),
         ("電力用コンデンサで力率を改善して事故点を切り離す。", "力率改善で事故経路を開くことはできない。"))),
    "transmission-corona": _roles("transmission", "架空送電線のコロナ対策",
        "架空送電線の送電電圧を維持したまま、導体表面の電界集中を緩和したい。"
        "鉄塔間の配置条件を同じとし、各相を構成する導体側で行う対策を考える。",
        "同じ電圧で導体の見かけの半径を増やすと表面電界の緩和に寄与する。",
        (("素導体を複数配置し、相の見かけの半径を大きくする。", "適切な複導体配置で表面電界を緩和できる。"),
         ("相導体の外径を小さくして同じ電圧で運用する。", "同じ条件では小径化が電界集中を緩和するとはいえない。"),
         ("導体表面に鋭い突起を設けて電界ピークを分散する。", "尖端は局所電界を集中させる。"),
         ("支持金具で導体表面を粗くし、空気の電離を抑える。", "粗さは電界集中の原因になり得る。"),
         ("支持がいしの個数だけを増やし、導体表面の半径を増す。", "がいしの個数は導体半径を変えない。"))),
    "underground-screen": _roles("underground", "高圧ケーブルの遮へいの役割",
        "単心ケーブルの絶縁層の外側に半導電層と金属遮へいがあり、金属遮へいを所定の方法で接地する。"
        "健全な定常運転を想定し、電界の制御に関わる働きを考える。",
        "絶縁体の外側に定電位に近い境界を置き、絶縁体内の電界を管理する。",
        (("絶縁層の外側に基準電位を与え、電界を管理する。", "外周の電位境界を定められる。"),
         ("中心導体に代わって通常の負荷電流を送り出す。", "通常の負荷電流を担うのは中心の導体である。"),
         ("ケーブル終端を開閉して負荷側を切り離す。", "遮へい層は開閉機器ではない。"),
         ("絶縁材料の熱膨張をなくす。", "電位境界は熱膨張を消さない。"),
         ("絶縁層を不要にして中心導体と大地を同電位に保つ。", "電界の制御には両者間の絶縁が必要である。"))),
    "underground-charging": _roles("underground", "無負荷長距離ケーブルの充電電流",
        "交流で運用する長距離地中ケーブルの受電端を開放する。"
        "絶縁漏れと導体抵抗を無視し、ケーブルの対地静電容量を無視できないときの送電端を考える。",
        "受電端の実負荷がなくても、対地静電容量への交流充放電に伴う進み電流がある。",
        (("有効負荷がなくても、対地静電容量による進み電流が流れる。", "対地静電容量が交流の充電電流の経路を作る。"),
         ("開放した受電端が唯一の経路なので、送電端電流も常にゼロとなる。", "分布した対地静電容量が経路を作る。"),
         ("絶縁漏れを無視できる場合でも、常に電圧と同相の損失電流だけが流れる。", "静電容量の理想電流は電圧と同相でない。"),
         ("対地静電容量の作用で、送電端電流が純粋な遅れ電流となる。", "容量性の無効電流は進みである。"),
         ("充電電流は電源投入直後だけに現れ、正弦波定常運転では消える。", "交流では定常的に電圧が変化する。"))),
    "distribution-sectionalize": _roles("distribution", "配電事故の切離しと健全区間の復旧",
        "放射状配電線の中間区間に恒久故障が生じた。隣接配電線との連系開閉器は通常開放である。"
        "事故区間を両側から切り離せること、隣接配電線の容量と保護条件を満たすことを確認済みとする。",
        "事故区間を隔離した後、健全な下流区間への別経路を形成できる。",
        (("事故区間を両側から隔離し、連系を閉じて健全な下流区間に給電する。", "事故区間を充電しない状態で健全部分への経路を作る。"),
         ("事故区間を隔離する前に連系を閉じ、隣接配電線で事故区間を支える。", "恒久故障に隣接側からも給電することになる。"),
         ("事故区間の上流端だけを開き、連系を閉じて事故区間ごと供給する。", "下流側からの再送電経路を断つ必要がある。"),
         ("隣接配電線の電源を開いてから連系を閉じ、下流区間を復旧する。", "電源を開いた隣接線からは給電できない。"),
         ("隔離後も連系を開放したまま、下流区間の電圧が復旧する。", "下流へ電力を届ける別経路が成立しない。"))),
    "materials-core-lamination": _roles("materials", "鉄心積層と損失の対応",
        "商用交流用の鉄心を、表面を絶縁した薄い電磁鋼板から構成する。"
        "主磁束が板面に沿うように積層したとき、特に抑えられる損失を考える。",
        "板間を絶縁して大きな渦電流ループを分断すると、誘導電流による加熱が減る。",
        (("鉄心内の渦電流損を低減する。", "板厚方向の導電経路が細分化される。"),
         ("巻線抵抗の銅損を低減する。", "巻線の抵抗は鉄心の板間絶縁では下がらない。"),
         ("絶縁油の誘電損を低減する。", "鉄心内部の循環電流への対策で、絶縁油の電界損とは異なる。"),
         ("端子の接触抵抗損を低減する。", "端子接触部の抵抗を変える処置ではない。"),
         ("鉄心のヒステリシス損を、磁化特性にかかわらずなくす。", "ヒステリシス損は材料の磁化履歴に依存する。"))),
}

FAMILIES = NUMERIC_FAMILIES | KNOWLEDGE_FAMILIES
ORDER = ("hydro-net-head", "steam-fuel-input", "steam-reheat", "nuclear-moderation",
         "renewable-wind-pitch", "substation-breaker", "renewable-share", "transmission-phase-loss",
         "transmission-corona", "underground-screen", "distribution-peak", "underground-charging",
         "distribution-sectionalize", "materials-core-lamination", "hydro-pumped-cycle",
         "substation-transformer-resistance", "substation-export-limit")
SLOTS = tuple(zip(ORDER, (*((points,) for points in POWER.a), *POWER.required_b), strict=True))


def record_catalog_leads(directory, catalog):
    workspace = json.loads((directory / "workspace.json").read_bytes())
    registry = Registry(directory / "power-preview.sqlite3", catalog=catalog)
    for name, lead in workspace["leads"].items():
        family = FAMILIES[name]
        pointer = CatalogRef(document=lead["document"], revision=lead["document_revision"],
                             input_sha256=lead["input_sha256"], item=lead["item"],
                             item_revision=lead["item_revision"], item_content_sha256=lead["item_content_sha256"])
        source = Ref(id=f"evidence-{name}", revision=1)
        registry.register_evidence(source, Evidence(origin="catalog", title=f"{lead['topic']}の参照候補",
                                                    sha256=pointer.input_sha256, catalog=pointer))
        description = (family.premise if isinstance(family, KnowledgeFamily) else
                       " ".join(part.reasoning for part in family.targets))
        registry.register_atom(Ref(id=f"atom-{name}", revision=1), Atom(
            origin="ai_analysis", author="Power candidate preparation",
            effective=Period(start=date(2026, 12, 11)), citations=[Citation(evidence=source, locator=lead["occurrence"])],
            signature=Signature(), rule={"type": "numeric_rule", "description": description,
                                         "proposition": {"op": "truth", "value": "UNKNOWN"}},
        ))
    return len(workspace["leads"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20250831)
    args = parser.parse_args()
    os.umask(0o077)
    summary = prepare(args.directory, subject="power", families=FAMILIES, slots=SLOTS, topics=TOPICS,
                      seed=args.seed, rules=POWER.model_dump(mode="json"), catalog=args.catalog)
    summary["pending_atoms"] = record_catalog_leads(args.directory, args.catalog)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
