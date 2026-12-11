"""Power fixed candidate with revised linked calculations; revision 1 remains frozen."""

import argparse
from dataclasses import replace
from fractions import Fraction as F
import json
import os
from pathlib import Path

from . import power
from .subject_candidates import prepare

FAMILIES = dict(power.FAMILIES)
SLOTS = power.SLOTS


def replace_b(name, *, stem, pools, target, forward, independent, propagated, figure=None):
    base = FAMILIES[name]
    FAMILIES[name] = replace(base, stem=stem, pools=base.pools | pools,
                             targets=(base.targets[0], target), forward=forward,
                             independent=independent, propagated=propagated,
                             figure=figure or base.figure)


def _hydro(a, p, eta, back, factor, aux):
    return a * F(factor*back, 10000) - aux


replace_b("hydro-pumped-cycle",
    stem="揚水時の電気入力は {p} W、位置エネルギーへの変換効率は {eta} %。"
         "発電時間は揚水時間の {factor} %で、水を全量使用する。発電効率は {back} %、"
         "発電時の所内負荷は一定の {aux} W。待機損失を無視する。",
    pools={"factor": (125, 160, 200), "aux": (6000, 8000)},
    target=power.target("return", "W", "発電時に系統へ送る平均電力",
        "揚水時間を基準に蓄えたエネルギーへ発電効率を掛ける。発電時間で割って発電端電力に戻し、所内負荷を引く。", (
            ("揚水と発電の時間が等しいとした値。", lambda p,x:F(p["p"]*p["eta"]*p["back"],10000)-p["aux"]),
            ("所内負荷控除前の発電端電力。", lambda p,x:x+p["aux"]),
            ("発電効率を無視した値。", lambda p,x:F(p["p"]*p["eta"],p["factor"])-p["aux"]),
            ("発電時間比を逆に適用した値。", lambda p,x:_hydro(F(p["p"]*p["eta"],100),**p)),
        )),
    forward=lambda p,eta,back,factor,aux: (F(p*eta,100),F(p*eta*back,100*factor)-aux),
    independent=lambda p,eta,back,factor,aux: (
        p-F(p*(100-eta),100),
        (p-F(p*(100-eta),100)-F(p*eta*(100-back),10000))*F(100,factor)-aux),
    propagated=lambda a,p,eta,back,factor,aux: a*F(back,factor)-aux)


def _terminal_boundary(r, p, i, u, v):
    return F(u-v)/r


replace_b("substation-transformer-resistance",
    stem="単相変圧器を図の二次側換算直列抵抗で近似する。二次電流 {i} Aのとき銅損は {p} W、"
         "無負荷二次電圧は {u} V。励磁電流と漏れリアクタンスを無視し、力率1とする。"
         "負荷を調整しても二次端子電圧を {v} V 以上に保つ。熱容量の制限は別に扱う。",
    pools={"v": (74, 76, 78)},
    target=power.target("maximum-current", "A", "端子電圧条件だけから決まる最大負荷電流",
        "許容電圧降下は無負荷電圧と下限の差。力率1でその差を二次側換算抵抗で割る。", (
            ("銅損測定時の電流をそのまま用いた値。", lambda p,x:p["i"]),
            ("巻線分を重複して抵抗を2倍とした値。", lambda p,x:x/2),
            ("銅損測定時の降下を許容降下に追加した値。", lambda p,x:x+p["i"]),
            ("無負荷電圧を許容降下と見なした値。", lambda p,x:F(p["u"]*p["i"]**2,p["p"])),
        )),
    forward=lambda p,i,u,v: (F(p,i*i),F((u-v)*i*i,p)),
    independent=lambda p,i,u,v: (F(p,i)/i,F(u-v,p)*i*i),
    propagated=_terminal_boundary)


def _export(a, p, q, k, added, available):
    return max(F(0), a + added - available*F(100+k,100))


replace_b("substation-export-limit",
    stem=power.FAMILIES["substation-export-limit"].stem +
         "さらに日射により発電可能出力が {added} W 増え、同時に構内需要が {available} W 増える。"
         "この後も上限はその時点の構内負荷に同じ百分率を掛けて決める。",
    pools={"added": (150,200,260), "available": (75,100)},
    target=power.target("new-curtailment", "W", "条件変化後に必要な最小抑制量",
        "発電増加から負荷増加を引くと抑制前の逆潮流の増分。許容逆潮流も増加するので、"
        "前小問の抑制量に前者を加え後者を引く。", (
            ("負荷増加による許容上限の変化を反映しない値。", lambda p,x:x+F(p["available"]*p["k"],100)),
            ("発電増加と負荷増加をともに逆潮流増加と見なした値。", lambda p,x:x+2*p["available"]),
            ("発電増加を反映しない値。", lambda p,x:x-p["added"]),
            ("条件変更をすべて無視した値。", lambda p,x:p["q"]-F(p["p"]*p["k"],100)),
        )),
    forward=lambda p,q,k,added,available: (
        q-F(p*k,100), _export(q-F(p*k,100),p,q,k,added,available)),
    independent=lambda p,q,k,added,available: (
        ((p+q)-p)-F(p*k,100), p+q+added-F((p+available)*(100+k),100)),
    propagated=_export)


steam = FAMILIES["steam-fuel-input"]
FAMILIES["steam-fuel-input"] = replace(steam,
    stem="汽力設備の送電端出力は {p} W、所内電力は {aux} W。発電端熱効率は燃料の低位発熱量基準で {e} %。"
         "発電端と送電端の差は所内電力だけとし、定常状態とする。",
    pools={"p":(1200000,1600000,1800000), "aux":(80000,100000,120000), "e":(36,40,45)},
    targets=(power.target("fuel","W","単位時間あたりに燃料が供給する熱量",
        "発電端出力は送電端出力と所内電力の和。熱効率の分子にはこの発電端出力が入るので、"
        "発電端出力を効率で割る。",(
        ("送電端出力をそのまま効率の分子にした値。", lambda p,x:F(100*p["p"],p["e"])),
        ("所内電力の符号を逆にした値。", lambda p,x:F(100*(p["p"]-p["aux"]),p["e"])),
        ("損失だけを求めた値。", lambda p,x:x-p["p"]-p["aux"]),
        ("投入熱量と発電端電力を同じとした値。", lambda p,x:p["p"]+p["aux"]),
    )),),
    forward=lambda p,aux,e:(F(100*(p+aux),e),),
    independent=lambda p,aux,e:(p+aux+F((100-e)*(p+aux),e),))

wind = FAMILIES["renewable-wind-pitch"]
FAMILIES["renewable-wind-pitch"] = replace(wind, claims=(
    wind.claims[0],
    (1,"最大出力を追従するため、翼角を変えずに風から得る出力を増やす。",
     "定格超過域の目標は捕捉エネルギーの最大化でなく、機器を定格内で運転すること。"),
    (2,"ヨー角だけを常時変化させ、翼角は一定のまま出力を制限する。",
     "ヨーの通常機能は風向への追従であり、設問の制御は翼角を使う。"),
    (3,"翼が受ける空力トルクをさらに増やし、発電機だけで回転数を定格に保つ。",
     "空力入力を増やすことは、翼角によって入力を抑える定格超過時の方針に反する。"),
    (4,"停止風速未満でも直ちに羽根を完全フェザーにし、発電を停止する。",
     "停止を目的とする操作であり、定格運転の維持にはならない。"),
))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=20250831)
    args = parser.parse_args()
    os.umask(0o077)
    rules = power.POWER.model_copy(update={"revision": 2}).model_dump(mode="json")
    print(json.dumps(prepare(args.directory, subject="power", families=FAMILIES, slots=SLOTS,
                             topics=power.TOPICS, seed=args.seed, rules=rules, catalog=args.catalog),
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
