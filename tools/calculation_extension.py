"""Generate four private, fixed, independently checked computation sets."""
import json
import os
from pathlib import Path
from random import Random
import sys

from denken3.engine_foundation.v26.scalars import Recipe, a, b, c, d, x, sp


def recipes():
    topic = "transmission"
    yield Recipe("line_drop", topic, (3,40),
        "直流二線式送電線の片道抵抗は {0} Ω、負荷電流は {1} A である。", "往復の電圧降下","V",
        2*a*b, x/b-a-a, "片道抵抗を二倍して電流を掛ける。","往路と復路には同じ電流が流れ、両方の電圧降下が加算される。","片道だけを計算しない。")
    yield Recipe("three_wire_heat", topic, (2,50),
        "平衡三相三線式送電線の各線の抵抗が {0} Ω、線電流が {1} A である。","三線の合計電力損失","kW",
        3*a*b**2/1000, 1000*x/3-b*(a*b),"一線の抵抗損を三倍する。","一本の電線での抵抗による電圧降下と電流の積が発熱量の時間率になる。","線電流を相電流に換算しない。")
    yield Recipe("transfer_eff", topic, (480,20),
        "受電端で {0} MW を受け取る際の送電損失が {1} MW である。","送電効率","%",
        100*a/(a+b),x*(a+b)/100-a,"出力を出力と損失の和で割る。","電力収支から、送電端で送り出す量は受電分と線路で失われる分の合計になる。","損失率の分母を受電電力にしない。")
    yield Recipe("voltage_ratio_loss", topic, (24,3),
        "線路損失が {0} kW の平衡三相送電線で受電端電圧を {1} 倍にする。受電電力、力率、抵抗は一定で充電電流は無視する。","変更後の抵抗損","kW",
        a/b**2,x*b*b-a,"電圧倍率の二乗で元の損失を割る。","等しい有効電力を運ぶ電流は電圧に反比例し、発熱は電流の二乗に比例する。","電圧倍率だけで割らない。")
    yield Recipe("line_reactance", topic, (60,5),
        "周波数 {0} Hz の送電線の一相当たりのインダクタンスは {1} mH である。","一相の誘導リアクタンス","Ω",
        2*sp.pi*a*b/1000, x/(2*sp.pi*a)-b/1000,"角周波数にヘンリー単位の値を掛ける。","正弦波では電流の変化率の振幅が電流振幅の角周波数倍になる。","ミリをヘンリーに換算する。")

    topic = "substation"
    yield Recipe("turns_secondary",topic,(6600,1200,40),
        "理想変圧器の一次電圧が {0} V、一次巻数が {1} 回、二次巻数が {2} 回である。","二次電圧","V",
        a*c/b,x/c-a/b,"一次電圧に二次対一次の巻数比を掛ける。","鉄心の磁束が共通なので一巻当たりの誘導起電力は両巻線で等しい。","電流比と巻数比は逆になる。")
    yield Recipe("transformer_eff",topic,(100,80,2),
        "変圧器が負荷に {0} kVA を力率 {1} % で供給し、全損失は {2} kW である。","効率","%",
        100*a*b/(a*b+100*c),x*(a*b/100+c)-a*b,"皮相電力を有効電力に直して入出力比を取る。","損失を負荷の有効電力に加えると一次側の有効電力になる。","皮相電力に損失を直接足さない。")
    yield Recipe("secondary_regulation",topic,(216,200),
        "一次電圧一定で二次電圧が無負荷時 {0} V、定格負荷時 {1} V である。","定格負荷時の電圧変動率","%",
        100*(a-b)/b,b*(1+x/100)-a,"無負荷と負荷時の差を負荷時電圧で割る。","負荷を外したときの電圧上昇を負荷時の値に対する割合で表す。","無負荷時の電圧を基準にしない。")
    yield Recipe("impedance_fault",topic,(800,5),
        "変圧器二次定格電流は {0} A、自己容量基準の百分率インピーダンスは {1} % である。一次側を無限大母線とする。","二次端三相短絡電流の対称実効値","kA",
        a/(10*b),1000*x*b/100-a,"定格電流を単位法のインピーダンスで割る。","短絡時は定格電圧が全て変圧器内部のインピーダンスにかかる。","百分率から小数への換算を忘れない。")
    yield Recipe("parallel_share",topic,(600,4,8),
        "同一容量で変圧比とインピーダンス角が等しい変圧器二台が並列で {0} kVA を供給する。百分率インピーダンスは甲 {1} %、乙 {2} % である。","甲の分担容量","kVA",
        a*c/(b+c),x*b-(a-x)*c,"相手側のインピーダンスを分子に置く。","並列の両枝で内部電圧降下が等しくなるよう電流が分かれる。","自機の値を分子にすると乙の容量になる。")

    topic = "demand_control"
    yield Recipe("contract_demand",topic,(900,540),
        "需要設備の設備容量は {0} kW、年間最大需要電力は {1} kW である。","需要率","%",
        100*b/a,x*a/100-b,"最大需要を設備容量で割る。","設置された設備の何割がピーク時に使われたかを表す。","平均電力を使う負荷率と区別する。")
    yield Recipe("remaining_interval_limit", topic, (480, 18, 162),
        "30分の需要計量区間の平均電力を {0} kW 以下に抑えたい。区間の開始から {1} 分が経過し、その間に {2} kWh を使用した。",
        "残り時間の許容平均電力の上限", "kW",
        (30*a-60*c)/(30-b), x*(30-b)/60+c-a/2,
        "区間全体で使える電力量から使用済み電力量を差し引き、残り時間で割る。",
        "区間の平均電力が上限に達するとき、経過時間と残り時間の電力量の和が区間全体の許容電力量に等しい。",
        "分母には、残り時間を時間単位に換算した値を使う。")
    yield Recipe("billing_peak",topic,(135,30),
        "需要計の最大記録区間で使用電力量は {0} kWh、計量時間は {1} 分であった。","この区間の平均需要電力","kW",
        60*a/b,x*b/60-a,"区間の電力量を時間単位の長さで割る。","区間内で一定の電力を使ったと考えたとき同じ電力量を生じる値が平均電力である。","分をそのまま時間として使わない。")
    yield Recipe("annual_usage",topic,(1752,400),
        "一年の消費電力量が {0} MWh、最大需要電力が {1} kW である。","年間最大電力利用時間","h",
        1000*a/b,x*b-1000*a,"年間電力量を最大電力で割る。","最大需要が一定で続いたと仮定して年間電力量に達する時間を求める。","電力量と電力の接頭語をそろえる。")
    yield Recipe("reserve_rate",topic,(850,680),
        "供給力が {0} kW、最大需要が {1} kW の独立系統を管理する。","最大需要を基準とした供給予備率","%",
        100*(a-b)/b,x*b/100+b-a,"余力を需要で割る。","供給力のうち需要を超える部分が急な需要増加に備えられる量になる。","供給力全体を分母にしない。")

    topic = "facility_efficiency"
    yield Recipe("daily_eff",topic,(960,1,3,8),
        "終日受電する変圧器の日出力電力量は {0} kWh、鉄損は一定で {1} kW、銅損は負荷時 {2} kW で {3} 時間、残りは無負荷である。","全日効率","%",
        100*a/(a+24*b+c*d),x*(a+b*24+c*d)-100*a,"一日の出力を鉄損量と銅損量を含む入力で割る。","鉄心の励磁は無負荷時も続く一方、巻線の負荷損は通電した負荷時間だけ発生する。","鉄損を負荷時間だけに限定しない。")
    yield Recipe("power_factor_compensation",topic,(120,90,30),
        "一定の有効電力 {0} kW の負荷の遅れ無効電力を {1} kvar から {2} kvar まで減らす。","必要な進相コンデンサ容量","kvar",
        b-c,x+c-b,"改善前後の無効電力の差を取る。","コンデンサは負荷の遅れ無効電力の一部を相殺し、供給側の無効電力を減らす。","有効電力から引かない。")
    yield Recipe("released_capacity",topic,(240,80),
        "有効電力 {0} kW、力率 {1} % の設備を有効電力一定のまま力率1に改善する。","変圧器の負担が軽減される皮相電力","kVA",
        100*a/b-a,(x+a)*b/100-a,"改善前の皮相電力から有効電力を引く。","力率が一になると電源が供給する皮相電力は有効電力と数値が等しい。","コンデンサの無効電力と混同しない。")
    yield Recipe("optimal_loading",topic,(2,8),
        "一定鉄損が {0} kW、定格時の銅損が {1} kW の変圧器を一定電圧・一定力率で運転する。銅損は電流の二乗に比例する。","効率最大となる電流の定格電流に対する割合","%",
        100*sp.sqrt(a/b),b*(x/100)**2-a,"鉄損と定格銅損の比の平方根を取る。","単位出力当たりの損失は電流に反比例する項と比例する項の和で、両項が等しいとき最小となる。","二乗に比例するので比をそのまま使わない。")
    yield Recipe("energy_saving",topic,(90,95,1710),
        "電動機の効率を {0} % から {1} % に改善し、年間の軸出力エネルギーを {2} kWh に保つ。","年間の入力電力量削減量","kWh",
        100*c/a-100*c/b,(100*c/a-x)*b-100*c,"軸出力を各効率で割って差を取る。","機械側で同じ仕事をする場合、効率が高いほど必要な電気入力は小さくなる。","効率の差を出力に掛けるだけでは求まらない。")


def extension():
    result = {}
    rng = Random(20270213)
    for i, recipe in enumerate(recipes()):
        law = i >= 10
        points = 6 if law else 5
        domain = recipe.domain
        doc = result.setdefault(domain, dict(schema="v25-sector-set/1", presentation="learner",
            approval="isolated_only", mode="practice", subject="law" if law else "power", field=domain,
            law_date="2026-04-01" if law else None, max_points=5*points, items=[]))
        if i%5 == 0:
            positions = rng.sample(range(5),5)
        part = recipe.build(100+i, positions[i%5])
        doc["items"].append(dict(id=part["id"], kind=recipe.family, domain=domain, section="A",
            source_type="calculation", number=i%5+1, parts=[dict(part, points=points)]))
    return list(result.values())


if __name__ == "__main__":
    try:
        os.umask(0o077)
        path = Path(sys.argv[1]).resolve()
        if any((p/".git").exists() for p in path.parents):
            raise ValueError()
        payload = json.dumps(extension(), ensure_ascii=False)
        with path.open("x") as f:
            f.write(payload)
    except Exception:
        sys.exit("HOLD calculation extension")
