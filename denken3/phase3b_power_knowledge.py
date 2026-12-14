"""Finite, typed equipment-role associations (not real catalog approval)."""
from dataclasses import dataclass
from random import Random
from fractions import Fraction as F
import re

from .knowledge.logic import Bindings, Boolean, ProofUnavailable, Signature, prove
from .models import Choice, Item, Part, digest

VERSION="p3b-equipment-2"


@dataclass(frozen=True)
class Equipment:
    topic: str
    scope: str
    skill: str
    # Device, diagnostic evidence, physical reason. Distractors swap duties,
    # not a stored ordinal correct code. This authored premise still needs review.
    roles: tuple[tuple[str,str,str], ...]
    negative: bool=False


MODELS={
    "steam-path":Equipment("steam","再熱・再生式汽力設備の水蒸気系統","熱源と熱を受け取る流体",
        (("再熱器","高圧段を出た蒸気を燃焼ガスで温め直す","低圧段終端での湿りを減らすため、高圧段と低圧段の間に置く。"),
         ("給水加熱器","タービンからの抽気を利用し、ボイラへ送る水の温度を高める","抽気の熱を給水へ戻すのが再生である。"),
         ("復水器","タービン排気の凝縮熱を循環冷却水へ渡す","排気を水へ戻し、低い排気圧の維持に寄与する。"),
         ("空気予熱器","排ガスで燃焼用空気を温める","受熱するのは空気で、蒸気でも給水でもない。"),
         ("節炭器","排ガスの熱を給水で回収する","給水を温めるが、熱源は抽気でなく排ガスである。"))),
    "pwr-heat-path":Equipment("nuclear","加圧水型軽水炉の通常運転における一次・二次系","熱の受渡しと流体の分離",
        (("蒸気発生器","一次冷却材と二次側の水を混ぜず、熱を渡して蒸気を作る","隔壁の両側を別々の水が通る。一次水をタービンに送らない。"),
         ("加圧器","一次系を高圧に保ち、炉心部でのバルク沸騰を抑える","高い圧力では飽和温度が上がる。二次側の蒸気を作る機器ではない。"),
         ("一次冷却材ポンプ","一次系の圧力損失に打ち勝ち、冷却材を循環させる","熱を運ぶ水の流れを維持することと系の圧力水準の制御は別。"),
         ("タービン","二次側の蒸気の膨張から軸仕事を取り出す","発電機を回す動力を得る。"),
         ("復水器","タービンを出た二次側蒸気の熱を冷却水へ渡して液体に戻す","蒸気発生器と反対に蒸気から熱を奪う。"))),
    "line-hardware":Equipment("transmission","架空送電線の付属設備","送電線の雷害・振動・幾何配置の区別",
        (("架空地線","電力線の上方で直撃雷を受ける機会を増やし電力線への直撃を減らす","上からの雷を遮へいするが、全ての雷害を防ぐものではない。"),
         ("スペーサ","一相の複数の素導体どうしの間隔を保つ","同じ相の中の間隔であり、異相間の離隔とは別。"),
         ("ダンパ","風で生じる電線の微風振動エネルギーを吸収する","振動による疲労の軽減が目的。"),
         ("アークホーン","フラッシオーバ後のアークをがいし表面から離して損傷を抑える","放電の通路を設けるのであって常時の絶縁を短絡するのではない。"),
         ("懸垂がいし連","支持点で充電部を鉄塔から絶縁しつつ機械荷重を受ける","電気的絶縁と機械的支持を両立する。")),True),
    "cable-layers":Equipment("underground","導体・内部半導電層・架橋ポリエチレン絶縁体・金属遮へい層・防護外被を持つ交流電力ケーブル","ケーブル断面と電界",
        (("導体","負荷へ送る主電流を流す","定常に送る負荷電流の経路であり、遮へい層の誘導電流とは別。"),
         ("内部半導電層","より線表面の凹凸による絶縁体内の局所電界集中を緩和する","電位のそろった滑らかな境界を導体の外につくる。"),
         ("架橋ポリエチレン絶縁体","導体側と遮へい側との間の主絶縁を担う","両側の電位差に耐える誘電体である。"),
         ("接地した金属遮へい層","絶縁体外側の電位を大地電位に近づける","接地との接続を介して外側の電位基準を与える。"),
         ("防護外被","水分や外傷などの外部環境から内側の層を保護する","外側での保護を目的とし、主絶縁とは役割が違う。"))),
    # The mechanisms below are checked separately, not inferred from names.
    # https://power.mhi.com/jp/group/ids/business/environmental_equipment
    # https://power.mhi.com/jp/products/aqcs/lineup/flue-gas-desulfurization/
    # https://power.mhi.com/jp/products/aqcs/lineup/flue-gas-denitration/
    "steam-cleaning":Equipment("steam","汽力発電所で採用し得る各排ガス処理方式の基本原理（複合方式は除く）","除去する成分と分離・反応の仕組み",
        (("電気集じん装置","放電で生じたイオンで粒子を帯電させ、集じん極に引き寄せる","放電極はイオンを生み、捕集は主に集じん極で行う。両極を区別する。"),
         ("湿式石灰石・石こう法脱硫装置","石灰石を吸収剤として二酸化硫黄を除き、石こうを得る","吸収剤と生成物を取り違えない。石灰石を供給し、硫黄分を含む石こうを回収する。"),
         ("アンモニア接触還元式脱硝装置","触媒上で窒素酸化物とアンモニアを反応させ、窒素と水を得る","反応で消費される還元剤がアンモニア。反応を進める触媒と区別する。"),
         ("マルチサイクロン","複数の筒内で排ガスを旋回させ、遠心力で粒子を分離する","重力での自然沈降ではなく、旋回による粒子と気流の動きの差を利用する。"),
         ("バグフィルタ","排ガスをろ布に通し、ばいじんを捕集する","ろ布を通す気流と、ろ布に残る粒子を分けて考える。旋回を主に使うサイクロンとは異なる。")),True),
    "bwr-water":Equipment("nuclear","沸騰水型軽水炉で原子炉内に生じた蒸気がタービンを駆動し、復水して炉へ戻る系統","直接サイクルでの気液分離・循環",
        (("気水分離器","炉心から来た気水混合物からまず水の大部分を分ける","二相流から液体を取り除く第一段である。"),
         ("蒸気乾燥器","気水分離器の後段で同伴する細かな水滴をさらに取り除く","同伴水を減らすとタービン翼への水滴の衝突を抑えられる。"),
         ("主タービン","炉から届く蒸気のエネルギーを軸仕事に変える","蒸気を膨張させ、発電機の回転に利用する。"),
         ("復水器","タービンを出た蒸気から熱を奪って水に戻す","蒸気のまま圧縮せず液体で送り戻せる。"),
         ("原子炉給水ポンプ","炉へ戻す給水の圧力を高める","炉内の圧力に打ち勝って給水する。")),True),
    # Quantitative propositions (not a mix of component names and properties).
    "wire-materials":Equipment("materials","直流の一様な導体","導電率と質量密度による置換設計",()),
    "turbine-controls":Equipment("hydro","フランシス水車を用いる水力発電所","水の流れと過渡変化に対する機器の位置",
        (("サージタンク","負荷急変に伴う導水路の流量変動を水位変動で緩和する","長い水柱の流れを急停止させず、余った水を一時的に受け入れられる。"),
         ("案内羽根","ランナ入口で流れの方向と流量を調整する","羽根の開度を変えると水車への流量が変わる。"),
         ("吸出し管","ランナ出口の流速を落とし、速度水頭の一部を圧力水頭に戻す","流路を徐々に広げて運動エネルギーを回収する。"),
         ("ランナ","水のエネルギーを回転軸の機械仕事に変える","流れの角運動量の変化がトルクを生む。"),
         ("除じん機","取水部のスクリーンにたまったごみを取り除く","ごみで通水面積が減るのを防ぐ。"))),
}


# Explicit competing mechanisms; no odd negative wording or duplicated
# positive text identifies the false proposition.
WRONG={
    "line-hardware":("がいし両端に取り付けてアークを離す","電線の熱膨張による弛度を一定に保つ",
                     "素導体の電界を打ち消してコロナを抑える","磁力で雷電流を限流し鉄塔を保護する",
                     "雷撃時に絶縁破壊させて放電通路を固定する"),
    "steam-cleaning":("集じん極で生じたイオンで粒子を帯電させ、放電極で回収する",
                      "石こうを吸収剤として二酸化硫黄を除き、石灰石を得る",
                      "アンモニアを触媒として窒素酸化物の還元を促進する",
                      "並列の各筒で流れを静め、重力沈降により粒子を分離する",
                      "袋内で気流を旋回させ、主に遠心力で粒子を分離する"),
    "bwr-water":("高圧の一次冷却水から別系統の水へ熱を渡して蒸気を作る","蒸気を圧縮して炉心の圧力を調整する",
                  "軸仕事で蒸気を加圧し、原子炉に循環させる","冷却水から熱を受けて給水を蒸発させる",
                  "炉内の気水混合物から水蒸気を分離する"),
}


def _prompt(spec):
    return "各記述のうち誤っているものはどれか。" if spec.negative else "この働きをするものはどれか。"


def _stem(spec, n):
    scenario = spec.scope+"について考える。"
    if not spec.negative:
        return scenario+f"着目する働きは「{spec.roles[n][1]}」である。"
    return scenario+"主な働きの対応を判定する。"


# Relative properties are modeling assumptions close to, not exactly, the
# data in JCMA 150, table 1. No ampacity or commercial wire size is implied.
# https://www.jcma2.jp/files/gijutsu/Shiryo/150gaiyou.pdf#page=3
_WIRE = ("温度一定の直流回路で、一様な銅線から一様なアルミ線に替え、全抵抗を同じにする。"
         "銅に対するアルミの導電率を3/5、質量密度を3/10と仮定する。"
         "配線経路の変更で長さは従来の{}倍になる。接続抵抗や被覆は考えない。")
_FIELDS = ["断面積比", "質量比"]
_ASK = "各量の比（新しいアルミ線÷元の銅線）の組合せとして正しいものはどれか。"
_LENGTHS = (F(3, 4), F(4, 5), F(9, 10), F(11, 10), F(6, 5))


def _wire(seed, index):
    length = _LENGTHS[index]
    by_density = F(3, 10)
    area = length * F(5, 3)
    mass = area * length * by_density
    inverted = length * F(3, 5)
    rows = (
        (area, mass, "抵抗をそろえた断面積に、長さと密度の両方の比を掛けている。"),
        (area, by_density * area, "断面積は合うが、質量で経路の長さの変化を落としている。"),
        (inverted, inverted * length * by_density, "導電率と抵抗率を取り違えており、必要な断面積が足りない。"),
        (F(5, 3), by_density * F(5, 3), "長さまで同じとした場合の組合せである。"),
        (length, by_density * length**2, "抵抗率が同じと仮定し、長さの分しか断面積を変えていない。"))
    opts = [Choice(id=f"claim-{j}", text=f"{a}｜{m}", rationale=why)
            for j, (a, m, why) in enumerate(rows)]
    Random(f"wire-materials:{seed}").shuffle(opts)
    part = Part(id="role", prompt=_ASK, points=5, choices=opts, choice_columns=_FIELDS,
                answer="claim-0", explanation=[
                    "導電率は電気の通しやすさ。抵抗率はその逆数なので、比をひっくり返す。",
                    f"抵抗＝抵抗率×長さ÷断面積。抵抗比が1なら断面積比は (5/3)×({length})＝{area}。",
                    f"体積は断面積×長さ。質量は密度×体積なので (3/10)×({area})×({length})＝{mass}。"])
    key = "wire-materials"
    return Item(id=key, subject="power", section="A", topic=MODELS[key].topic, objective=MODELS[key].skill,
                family=key, kind="knowledge", recipe=key, recipe_version=VERSION, seed=seed,
                stem=_WIRE.format(length), parts=[part]), ""


def _check_wire(item, svg):
    part, = item.parts
    lengths = [v for v in _LENGTHS if item.stem == _WIRE.format(v)]
    if svg or len(lengths) != 1 or part.prompt != _ASK or part.choice_columns != _FIELDS:
        raise ValueError("unknown wire premise or quantity")
    length, = lengths
    truths = {}
    for option in part.choices:
        # Work backwards from each displayed pair. Equal end-to-end
        # conductance and reconstructed density are independent constraints.
        if not re.fullmatch(r"[1-9]\d{0,3}(?:/[1-9]\d{0,3})?｜[1-9]\d{0,3}(?:/[1-9]\d{0,3})?", option.text or ""):
            raise ValueError("UNKNOWN wire ratio")
        a, m = map(F, option.text.split("｜"))
        ok = 3*a == 5*length and 10*m == 3*a*length
        result = prove(Signature(booleans=["consistent"]), [], Boolean(op="bool", name="consistent"),
                       Bindings(booleans={"consistent": ok}))
        if result.truth == "UNKNOWN":
            raise ProofUnavailable(result.diagnostic, "wire HOLD: ")
        truths[option.id] = result.truth
    if (len({tuple(map(F, c.text.split("｜"))) for c in part.choices}) != 5
            or [k for k, v in truths.items() if v == "TRUE"] != [part.answer]):
        raise ValueError("nonunique or wrong material combination")
    return {"method": "displayed-conductance-and-density", "polarity": "true", "claims": truths,
            "premises": digest([item.stem, _FIELDS]), "technical_sources": "pending"}


def make(key,seed,original=False):
    spec=MODELS[key]
    target=0 if original else 1+seed%4
    if key=="wire-materials":
        return _wire(seed,target)
    mismatch=target
    choices=[]
    for j,(name,duty,why) in enumerate(spec.roles):
        if spec.negative:
            if j==mismatch:
                # A wrong duty drawn from outside the five displayed positive
                # rows, so repeated text cannot reveal the odd one out.
                text=name+"は「"+WRONG[key][j]+"」という働きをする。"
                reason=f"実際は「{duty}」。"+why
            else:
                text=name+"は「"+duty+"」という働きをする。"
                reason=why
        else:
            text=name
            reason=f"{name}の役割は「{duty}」。"+why
        choices.append(Choice(id=f"claim-{j}",text=text,rationale=reason))
    Random(f"{key}:{seed}").shuffle(choices)
    part=Part(id="role",points=5,prompt=_prompt(spec),choices=choices,answer=f"claim-{mismatch}",
              explanation=[spec.skill+"に注目する。",spec.roles[mismatch][2]])
    item=Item(id=key,subject="power",section="A",topic=spec.topic,objective=spec.skill,
              family=key,kind="knowledge",recipe=key,recipe_version=VERSION,seed=seed,
              stem=_stem(spec,target),parts=[part])
    if key!="steam-cleaning":
        item.recipe_version="p3b-equipment-1"
    return item,""


def check(key,item,svg):
    spec=MODELS[key]
    if key=="wire-materials":
        return _check_wire(item,svg)
    part,=item.parts
    match=[n for n in range(5) if item.stem==_stem(spec,n)]
    if svg or len(match)!=(5 if spec.negative else 1) or part.prompt!=_prompt(spec):
        raise ValueError("unknown scope or polarity")
    truths={}; selected=[]
    for c in part.choices:
        if spec.negative:
            facts={name+"は「"+predicate+"」という働きをする。":task==predicate
                   for j,(name,task,_) in enumerate(spec.roles)
                   for predicate in (task,WRONG[key][j])}
        else:
            facts={name:task==spec.roles[match[0]][1] for name,task,_ in spec.roles}
        if c.text not in facts:
            raise ValueError("unmapped assertion: UNKNOWN")
        decision=prove(Signature(booleans=["duty"]),[],Boolean(op="bool",name="duty"),
                       Bindings(booleans={"duty":facts[c.text]}))
        if decision.truth=="UNKNOWN":
            raise ProofUnavailable(decision.diagnostic, "equipment HOLD: ")
        truths[c.id]=decision.truth
        if (decision.truth=="TRUE") != spec.negative:
            selected.append(c.id)
    if len({c.text for c in part.choices})!=5 or selected!=[part.answer]:
        raise ValueError("knowledge polarity or uniqueness")
    return {"method":"controlled-role-knowledge","polarity":"false" if spec.negative else "true",
            "claims":truths,"premises":digest(spec.roles),"technical_sources":"pending"}
