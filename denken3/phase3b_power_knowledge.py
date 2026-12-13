"""Finite, typed equipment-role associations (not real catalog approval)."""
from dataclasses import dataclass
from random import Random

from .knowledge.logic import Bindings, Boolean, Signature, prove
from .models import Choice, Item, Part, digest

VERSION="p3b-equipment-1"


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
    "steam-cleaning":Equipment("steam","石炭火力で燃焼排ガス及び燃焼空気を処理する各装置","汚染物質ごとの分離原理",
        (("電気集じん装置","帯電させたばいじんを電界の力で捕集する","微粒子を帯電させ、集じん極へ移動させる。"),
         ("湿式石灰石こう法の脱硫装置","排ガス中の二酸化硫黄を吸収し石こうとして回収する","石灰石由来の成分と反応させ、硫黄分を固定する。"),
         ("アンモニア接触還元式脱硝装置","窒素酸化物を還元して窒素と水にする","触媒と還元剤による化学反応であり、粒子の捕集ではない。"),
         ("押込通風機","燃焼に使う空気を加圧して供給する","気体を動かすための圧力差を与える。"),
         ("空気予熱器","排ガスから熱を回収し燃焼用空気に渡す","排ガスの熱を燃焼側に戻し、燃料の消費を減らす。")),True),
    "bwr-water":Equipment("nuclear","沸騰水型軽水炉で原子炉内に生じた蒸気がタービンを駆動し、復水して炉へ戻る系統","直接サイクルでの気液分離・循環",
        (("気水分離器","炉心から来た気水混合物からまず水の大部分を分ける","二相流から液体を取り除く第一段である。"),
         ("蒸気乾燥器","気水分離器の後段で同伴する細かな水滴をさらに取り除く","同伴水を減らすとタービン翼への水滴の衝突を抑えられる。"),
         ("主タービン","炉から届く蒸気のエネルギーを軸仕事に変える","蒸気を膨張させ、発電機の回転に利用する。"),
         ("復水器","タービンを出た蒸気から熱を奪って水に戻す","蒸気のまま圧縮せず液体で送り戻せる。"),
         ("原子炉給水ポンプ","炉へ戻す給水の圧力を高める","炉内の圧力に打ち勝って給水する。")),True),
    "wire-materials":Equipment("materials","鋼心アルミより線と銅線の機械的・電気的性質を比較する場面","抵抗率・密度・強度の区別",
        (("鋼心","より線の中心で主として機械的強度を分担する","アルミ単独の機械的な弱さを補う。"),
         ("アルミ素線","鋼心の周りで主たる負荷電流を分担する","鋼より導電性が高く、外層の断面を電流の経路に使う。"),
         ("アルミの低い密度","同じ体積の銅と比べて質量を軽くする","質量は密度と体積の積。抵抗率とは別の性質である。"),
         ("銅の低い抵抗率","同じ長さ・断面積・温度のアルミより導体抵抗を小さくする","抵抗率に長さを掛け断面積で割る。形状が同じなら抵抗率で比較できる。"),
         ("導体外径の拡大","単導体のまま相間距離に比べ十分細い範囲で表面の最大電位傾度を緩和する","同じ線間電圧と配置なら、太くするほど表面への電界集中は弱まる。"))),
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
    "steam-cleaning":("ガス状の硫黄成分を電気的に石こうへ変換する","燃焼空気から酸素を除去しすすの生成を抑える",
                      "アンモニアで硫黄酸化物を酸化して酸素を得る","煙突側から排ガスを吸い出して炉圧を下げる",
                      "給水の溶存気体を燃焼空気で追い出す"),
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


def make(key,seed,original=False):
    spec=MODELS[key]
    target=0 if original else 1+seed%4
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
    return item,""


def check(key,item,svg):
    spec=MODELS[key]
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
            raise ValueError("equipment HOLD: "+decision.diagnostic)
        truths[c.id]=decision.truth
        if (decision.truth=="TRUE") != spec.negative:
            selected.append(c.id)
    if len({c.text for c in part.choices})!=5 or selected!=[part.answer]:
        raise ValueError("knowledge polarity or uniqueness")
    return {"method":"controlled-role-knowledge","polarity":"false" if spec.negative else "true",
            "claims":truths,"premises":digest(spec.roles),"technical_sources":"pending"}
